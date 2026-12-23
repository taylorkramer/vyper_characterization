"""Shared calibration procedure for both entry points."""
import csv
import math
import shutil
from datetime import datetime
from pathlib import Path
from statistics import mean, stdev

import numpy as np
import matplotlib.pyplot as plt
from fixture_config import (ROOT, START, NUDGE_X, NUDGE_Y, CALIBRATION_CONTACT_Z,
    CALIBRATION_Z, PRINTER_PORT, ARDUINO_PORT, BAUD_RATE,
    MAX_FORCE_N, GRAVITY, COEFFICIENTS,
    ZERO_FRACTION_OF_SPAN, Y_MIN, POSITION_TOLERANCE_MM)
from fixture_motion import (command, position, verify, move_z, move_xy,
                            require_setup)
from force_checks import fresh_adc

CAL_SAMPLES = 10

def press_enter(message):
    """One Enter to confirm a physical checkpoint; Q/Ctrl+C stops."""
    answer = input(message + " Press ENTER to continue (Q to stop): ").strip()
    if answer and answer.lower() != "yes":
        raise RuntimeError("Calibration stopped by operator. No further motion.")


def reference_mass(prompt):
    """One reference-scale entry, with the original absolute load limit."""
    while True:
        value = input(prompt + " (g, Q to stop): ").strip()
        if value.lower() == "q":
            raise RuntimeError("Calibration stopped by operator.")
        try:
            grams = float(value)
        except ValueError:
            print("Enter a numeric scale reading in grams, or Q to stop.")
            continue
        if not math.isfinite(grams) or not 0 <= grams*GRAVITY/1000 < MAX_FORCE_N:
            raise RuntimeError(f"Invalid reference mass or {MAX_FORCE_N:g} N limit reached. Stop and inspect.")
        return grams


def collect(arduino, label, z, reference_g=None):
    # The operator enters the stabilized scale reading only once.
    # Keep watching the scale through ADC acquisition. The ADC standard
    # deviation is reported to the operator.
    if reference_g is None:
        reference_g = reference_mass(f"{label} | Enter stabilized scale reading")
    if not math.isfinite(reference_g) or not 0 <= reference_g*GRAVITY/1000 < MAX_FORCE_N:
        raise RuntimeError("Invalid reference mass or force limit reached.")
    raw = fresh_adc(arduino,n=CAL_SAMPLES,settle=2)
    row = dict(label=label,z_mm=z,mass_g=reference_g,adc_mean=mean(raw),
               adc_sd=stdev(raw),adc_min=min(raw),adc_max=max(raw),raw_adc=";".join(map(str,raw)))
    print(f"{label}: {reference_g:.2f} g | ADC mean {mean(raw):.2f}, SD {stdev(raw):.2f}")
    return row

def fit_calibration(rows, validation=None, zero_end=None):
    masses = np.array([r["mass_g"] for r in rows],dtype=float)
    adc = np.array([r["adc_mean"] for r in rows],dtype=float)
    # These are mathematical/data validity checks, not fit acceptance criteria.
    if (len(masses)<2 or len(np.unique(masses))<2 or
            not np.all(np.isfinite(masses)) or not np.all(np.isfinite(adc)) or
            np.any(masses<0) or np.any(masses*GRAVITY/1000>=MAX_FORCE_N)):
        raise ValueError("Cannot fit calibration: invalid reference readings, insufficient distinct loads, or force limit exceeded.")
    if not np.all(np.diff(masses)>0):
        print("NOTE: Reference masses did not increase strictly. Review the data.")
    slope,intercept=map(float,np.polyfit(masses,adc,1))
    if abs(slope)<1e-12 or not math.isfinite(slope) or not math.isfinite(intercept):
        raise ValueError("Calibration equation is undefined or has zero slope.")
    fitted=slope*masses+intercept
    total=float(np.sum((adc-adc.mean())**2))
    if total<=0:
        raise ValueError("ADC did not change with load; no usable conversion equation.")
    r2=float(1-np.sum((adc-fitted)**2)/total)
    if not math.isfinite(r2):
        raise ValueError("Could not calculate R squared.")
    span=float(max(masses))
    zero_tol=span*ZERO_FRACTION_OF_SPAN
    predicted=(adc-intercept)/slope
    residuals=predicted-masses
    print("\nReference (g) | Predicted (g) | Error (g) | ADC SD (g equivalent)")
    for row,est,err in zip(rows,predicted,residuals):
        print(f'{row["mass_g"]:12.2f} | {est:13.2f} | {err:9.2f} | {row["adc_sd"]/abs(slope):12.2f}')
        row["predicted_g"]=float(est)
        row["error_g"]=float(err)
    print(f"R²: {r2:.6f} (for operator review; no automatic cutoff)")
    if validation is not None:
        vactual=validation["mass_g"]
        vest=(validation["adc_mean"]-intercept)/slope
        validation.update(predicted_g=vest,error_g=vest-vactual)
        print(f"Independent unloading point (diagnostic): {vactual:.2f} g reference, {vest:.2f} g predicted, {vest-vactual:+.2f} g error")
    if zero_end is not None:
        zend=(zero_end["adc_mean"]-intercept)/slope
        zero_end.update(predicted_g=zend,error_g=zend)
        print(f"Final unloaded estimate (diagnostic): {zend:+.2f} g")
        print(f"Change in unloaded ADC, expressed using slope: {(zero_end['adc_mean']-rows[0]['adc_mean'])/slope:+.2f} g")
    print("Review these error values and graph. R² alone is not force accuracy.")
    return slope,intercept,r2,span,zero_tol


def report_and_save(rows, validation=None, zero_end=None):
    results=ROOT/"measurement_results"
    results.mkdir(exist_ok=True)
    stamp=datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
    base=results/f"{stamp}_calibration"
    all_rows=rows+[r for r in (validation,zero_end) if r is not None]
    fields=["label","z_mm","mass_g","adc_mean","adc_sd","adc_min","adc_max","raw_adc","predicted_g","error_g"]
    def write_csv():
        with base.with_suffix(".csv").open("w",newline="",encoding="utf-8") as f:
            writer=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore")
            writer.writeheader()
            writer.writerows(all_rows)
    write_csv()
    slope,intercept,r2,span,zero_tol=fit_calibration(rows,validation,zero_end)
    write_csv()
    masses=[r["mass_g"] for r in rows]
    adc=[r["adc_mean"] for r in rows]
    fig,ax=plt.subplots(figsize=(9,6))
    ax.errorbar(masses,adc,yerr=[r["adc_sd"] for r in rows],fmt="o",label="Calibration points (±1 SD)")
    xs=sorted(masses)
    ax.plot(xs,[slope*x+intercept for x in xs],label="Linear fit")
    if validation is not None:
        ax.scatter([validation["mass_g"]],[validation["adc_mean"]],marker="D",label="Independent check (not fitted)")
    if zero_end is not None:
        ax.scatter([0],[zero_end["adc_mean"]],marker="x",label="Unloaded return (not fitted)")
    ax.set(xlabel="Reference scale reading (g)",ylabel="Mean HX711 ADC",
           title=f"Load cell calibration | R² = {r2:.5f}")
    ax.grid(alpha=.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(base.with_suffix(".png"),dpi=300)
    print(f"Calibration data and plot: {base}.csv / .png")
    plt.show()
    plt.close(fig)
    if input("Save these calibration coefficients? [y/N]: ").strip().lower()!="y":
        print("Previous coefficients preserved.")
        return False
    # Store the actual observed ADC range, rather than requiring the fitted
    # line to predict exactly zero and the maximum reference load.
    # The unloaded return is a measured raw value, not a fitted load point.
    range_rows=rows+([zero_end] if zero_end is not None else [])
    adc_min=min(float(r["adc_min"]) for r in range_rows)
    adc_max=max(float(r["adc_max"]) for r in range_rows)
    if not math.isfinite(adc_min) or not math.isfinite(adc_max) or adc_min>=adc_max:
        raise ValueError("Invalid measured ADC range.")
    # Small ADC noise allowance bounded to 1% of the observed range.
    adc_tol=min(max(1.0,3.0*max(float(r["adc_sd"]) for r in range_rows)),
                .01*(adc_max-adc_min))
    source=f"""# Generated by calibration_common.py after operator review.
SLOPE = {slope!r}
INTERCEPT = {intercept!r}
R_SQUARED = {r2!r}
CAL_MIN_G = 0.0
CAL_MAX_G = {span!r}
ZERO_TOL_G = {zero_tol!r}
CAL_ADC_MIN = {adc_min!r}
CAL_ADC_MAX = {adc_max!r}
CAL_ADC_TOL = {adc_tol!r}
OPERATOR_ACCEPTED = True
CALIBRATION_TIMESTAMP = {datetime.now().isoformat()!r}

def reading_to_grams(reading):
    return (reading - INTERCEPT) / SLOPE

def grams_to_reading(grams):
    return SLOPE * grams + INTERCEPT
"""
    if COEFFICIENTS.exists():
        backup=results/f"{stamp}_previous_coefficients.py"
        shutil.copy2(COEFFICIENTS,backup)
        print("Previous coefficients backed up:",backup)
    temporary=COEFFICIENTS.with_suffix(".tmp")
    temporary.write_text(source,encoding="utf-8")
    temporary.replace(COEFFICIENTS)
    print("Operator-reviewed calibration saved:",COEFFICIENTS)
    return True


def recover_calibration(path=None):
    """Review a previously saved calibration CSV. No serial ports or motion."""
    if path is None:
        candidates=list((ROOT/"measurement_results").glob("*_calibration.csv"))
        if not candidates:
            raise FileNotFoundError("No calibration CSV found in measurement_results.")
        path=max(candidates,key=lambda p:p.stat().st_mtime_ns)
    else:
        path=Path(path)
    print("Reviewing saved calibration (NO printer movement):",path)
    with path.open(newline="",encoding="utf-8-sig") as f:
        loaded=[]
        for row in csv.DictReader(f):
            for key in ("z_mm","mass_g","adc_mean","adc_sd","adc_min","adc_max"):
                row[key]=float(row[key])
                if not math.isfinite(row[key]):
                    raise ValueError(f"Invalid calibration CSV value: {key}")
            if row["adc_sd"]<0 or not row["adc_min"]<=row["adc_mean"]<=row["adc_max"]:
                raise ValueError("Invalid calibration CSV ADC statistics.")
            # Discard previous derived fit columns; recompute from raw means.
            row.pop("predicted_g",None)
            row.pop("error_g",None)
            loaded.append(row)
    by_label={}
    for row in loaded:
        if row["label"] in by_label:
            raise ValueError("Duplicate calibration row in CSV.")
        by_label[row["label"]]=row
    expected=["zero_before"]+[f"load_{i}" for i in range(1,len(CALIBRATION_Z)+1)]
    if not all(k in by_label for k in expected):
        raise ValueError("CSV is missing the unloaded baseline or a calibration point.")
    rows=[by_label[k] for k in expected]
    return report_and_save(rows,by_label.get("independent_unloading"),by_label.get("zero_after"))


def calibration_run(printer,arduino):
    require_setup(printer)
    print("\nLOAD CELL CALIBRATION")
    print(f"Maximum absolute reference load: {MAX_FORCE_N:g} N; respect any lower equipment limit.")
    print("Watch the scale, spring and impactor throughout. Keep the power cutoff accessible.")
    print("The printer advances automatically after each valid scale entry and ADC collection.")
    print("If the scale drifts during sampling, contact is off-center, or any motion is unsafe, stop.")

    # One combined setup/tare/clearance prompt (also on a repeat or setup-only run).
    press_enter("Attach/secure the apparatus if needed, position and tare the scale, "
                "verify the unloaded impactor and physical reference, and check full calibration "
                "travel and scale capacity are safe.")
    rows=[collect(arduino,"zero_before",START[2],reference_g=0.0)]

    move_z(printer,CALIBRATION_CONTACT_Z,300)
    # The numeric entries double as the essential physical checkpoints.
    reference_mass("Check light contact and safe XY correction. If correct, enter current scale reading")
    cx,cy=START[0]+NUDGE_X,START[1]+NUDGE_Y
    move_xy(printer,cx,cy,300)
    verify(printer,(cx,cy,CALIBRATION_CONTACT_Z))
    reference_mass("Check spring straight, impactor centered, and no rubbing. If correct and safe to load, enter current scale reading")

    previous=0.0
    for i,z in enumerate(CALIBRATION_Z,1):
        print(f"\nCalibration point {i}/{len(CALIBRATION_Z)} | Z{z:g}")
        move_z(printer,z,180)
        # The next motion follows automatically after this one reference entry
        # and ten fresh ADC samples. No duplicate YES or scale-reading prompts.
        row=collect(arduino,f"Point {i}/{len(CALIBRATION_Z)}",z)
        row["label"]=f"load_{i}"
        if row["mass_g"]<=previous:
            print("NOTE: Reference reading did not increase; inspect the contact and load path.")
        previous=row["mass_g"]
        rows.append(row)

    press_enter("Confirm the vertical retract to Z120 and XY return are clear.")
    move_z(printer,START[2])
    move_xy(printer,*START[:2])
    verify(printer,START)
    print("Recording unloaded ADC after return (diagnostic only; not included in fit).")
    zero_end=collect(arduino,"zero_after",START[2],reference_g=0.0)
    return report_and_save(rows,zero_end=zero_end)


def home_to_setup(printer):
    """Home the cleared printer and handle the Vyper's post-home Y clamp."""
    command(printer,"G90")
    command(printer,"G28",timeout=120)
    command(printer,"M400",timeout=120)
    command(printer,"G90")
    hx,hy,hz = position(printer)

    # With the apparatus and obstructions removed, raise at the homed
    # position. The observed Vyper firmware may clamp its negative homed
    # Y coordinate (-4.2 mm) to the minimum Y (0 mm) on this first move.
    command(printer,f"G1 Z{START[2]:g} F300")
    command(printer,"M400",timeout=120)
    ax,ay,az = position(printer)
    tol = POSITION_TOLERANCE_MM
    y_unchanged = abs(ay-hy) <= tol
    y_clamped = hy < Y_MIN and abs(ay-Y_MIN) <= tol
    if (not all(math.isfinite(v) for v in (hx,hy,hz,ax,ay,az))
            or abs(ax-hx)>tol or abs(az-START[2])>tol
            or not (y_unchanged or y_clamped)):
        raise RuntimeError(
            f"Unexpected post-home lift position: home {(hx,hy,hz)}, "
            f"reported {(ax,ay,az)}. Inspect physical reference."
        )
    if y_clamped and not y_unchanged:
        print(f"Observed post-home Y clamp: {hy:g} -> {ay:g} mm.")
    # The helper reads actual current coordinates before moving XY.
    # All subsequent checks continue to require exact target coordinates.
    move_xy(printer,*START[:2],speed=1200)
    require_setup(printer)


def main(home):
    import serial
    with serial.Serial(PRINTER_PORT,BAUD_RATE,timeout=1) as printer, serial.Serial(ARDUINO_PORT,BAUD_RATE,timeout=1) as arduino:
        import time
        time.sleep(2)
        printer.reset_input_buffer()
        if home:
            press_enter("Remove the apparatus, scale and obstructing fixture. Confirm homing and setup travel are clear.")
            home_to_setup(printer)

        else:
            print("No homing will be performed; verify the retained physical reference.")
            require_setup(printer)
        accepted=False
        while True:
            accepted=calibration_run(printer,arduino)
            if input("Repeat calibration? [y/N]: ").strip().lower()!="y":
                break

        if not accepted:
            raise RuntimeError("Final calibration was not accepted; measurement must not start.")
        press_enter("Remove the reference scale safely; keep apparatus mounted if proceeding to testing.")
        require_setup(printer)

def entry(home):
    try:
        main(home)
    except (Exception,KeyboardInterrupt) as exc:
        print(f"CALIBRATION STOPPED: {exc}. No automatic recovery motion. Inspect physical setup before restarting.")
        raise SystemExit(1)


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser(description="Review a saved calibration CSV without printer movement.")
    parser.add_argument("--recover",nargs="?",const="",metavar="CSV",required=True,
                        help="Review most recent calibration CSV, or specify its path.")
    args=parser.parse_args()
    try:
        recover_calibration(args.recover or None)
    except (Exception,KeyboardInterrupt) as exc:
        print(f"Calibration review stopped: {exc}")
        raise SystemExit(1)
