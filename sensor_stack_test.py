"""
SENSOR STACK CHARACTERIZATION — 48 numbered sensors
==================================================
Run from master_control.py (option 4 uses an existing calibration,
options 1/3 calibrate first, option 8 performs an unloaded visual alignment check at Z78).
Alternatively: python sensor_stack_test.py [--dry-run]

Before testing:
  1. Calibrate the load cell using the existing calibration routine.
     Reuse it only if valid for the current, unchanged load-cell setup.
  2. Return to X130.5, Y125.8, Z120 using the existing workflow.
     Ensure the printer remains physically referenced and homed.
  3. Install the stack at the SAME physical reference as during mapping.
     sensor_coordinates.csv must contain sensor_id,x_mm,y_mm.
     Coordinates refer to the unloaded impactor, BEFORE XY correction.
  4. For a first trial, run a dry run and select one sensor. Then test
     one sensor under observation, verify loading heights and alignment,
     and test two consecutive sensors before attempting all 48.
  5. Fixed XY bounds and 100 N absolute force limit are in fixture_config.py.
     Software checks only at stopped positions: it is NOT an emergency
     stop or real-time force limiter. Keep the machine attended.

Each sensor:
  Move at Z120 to mapped X/Y, inspect at Z78, then descend to Z76.5
  and Z69 in small increments with stopped force checks. Apply
  X-2.5/Y+4.2 mm once, and measure 5 levels separated by 2 mm.
  At each level average three fresh load-cell readings and enter voltage.
  After level 5, raise to preload Z, undo XY correction, raise to Z120,
  then visit the next absolute coordinate. Verify this release sequence
  physically before testing; do not assume it clears an angled spring.
  Confirm between levels and sensors; manual voltage acquisition
  lives in sensor_voltage.py for later electronic ADC integration.

Output:
  sensor_stack_results/<sample>_<timestamp>/ contains a combined CSV,
  per-sensor CSV/PNG, and copies of mapping and calibration coefficients.
  Each completed load is flushed to disk before the next movement.
  After interruption, check the machine manually. No automatic motion
  is attempted on error. Restore the setup safely, then select remaining
  sensors in a new run folder; partial sensor data is never overwritten.
  All settings below are provisional until validated on this fixture.
"""
import argparse
import csv
import math
import os
import re
import shutil
import time
from datetime import datetime
from pathlib import Path
from fixture_config import (START, MAPPING_Z, NUDGE_X, NUDGE_Y, MAX_FORCE_N,
                            X_MIN, X_MAX, Y_MIN, Y_MAX, GRAVITY, in_xy)
from fixture_motion import command, position, verify as verify_position, move, confirm
from force_checks import load_calibration, sample, verify_unloaded, descend_checked

ROOT = Path(__file__).resolve().parent
START_X, START_Y, START_Z = START
FIRST_DESCENT = 43.5
SECOND_DESCENT = 7.5
NUMBER_OF_LOAD_LEVELS = 5
Z_INCREMENT = 2.0
READINGS_PER_LEVEL = 3
TRAVEL_FEEDRATE = 3000
# Conservative first trial: raise only after verifying geometry and clearance.
INITIAL_DESCENT_FEEDRATE = 300
LOADING_FEEDRATE = 300
ALIGNMENT_FEEDRATE = 300
from fixture_config import PRINTER_PORT, ARDUINO_PORT, BAUD_RATE
MAP = ROOT / "sensor_coordinates.csv"
COEFFICIENTS = ROOT / "calibration_coefficients.py"
FIELDS = ["sample_name", "timestamp", "sensor_id", "mapped_x_mm",
          "mapped_y_mm", "measurement_point", "z_position_mm",
          "adc_reading_1", "grams_reading_1", "adc_reading_2",
          "grams_reading_2", "adc_reading_3", "grams_reading_3",
          "average_adc", "average_grams", "average_newtons", "output_voltage", "corrected_x_mm", "corrected_y_mm"]


def load_map():
    result = {}
    with MAP.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            i = int(row["sensor_id"])
            xy = float(row["x_mm"]), float(row["y_mm"])
            if i in result or not 1 <= i <= 48 or not all(map(math.isfinite, xy)) or not in_xy(*xy):
                raise ValueError("Invalid or duplicate sensor coordinates.")
            result[i] = xy
    if not result:
        raise ValueError("The coordinate map is empty.")
    return result


def select_sensors(mapped):
    print("Mapped sensor IDs:", ", ".join(map(str, sorted(mapped))))
    raw = input("Sensor IDs (e.g. 1, 3-5), or ALL for 1-48: ").strip().lower()
    if raw == "all":
        ids = list(range(1, 49))
    else:
        ids = []
        for part in raw.split(","):
            match = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+)\s*)?", part)
            if not match:
                raise ValueError("Use IDs or ascending ranges, e.g. 1,3-5.")
            a = int(match[1]); b = int(match[2] or a)
            if not 1 <= a <= b <= 48:
                raise ValueError("IDs must be 1–48 in ascending ranges.")
            ids.extend(range(a,b+1))
        ids = list(dict.fromkeys(ids))
    missing = set(ids)-mapped.keys()
    if missing:
        raise ValueError(f"Unmapped sensors: {sorted(missing)}")
    return ids


def save_row(path, row):
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            writer.writeheader()
        writer.writerow(row)
        f.flush()
        os.fsync(f.fileno())


def graph(path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    fig, ax = plt.subplots(figsize=(8,5))
    try:
        ax.plot([float(r["average_newtons"]) for r in rows],
                [float(r["output_voltage"]) for r in rows], "o-")
        ax.set(xlabel="Applied load (N)", ylabel="Output voltage (V)", title=path.stem)
        ax.grid(alpha=.3)
        fig.tight_layout()
        fig.savefig(path.with_suffix(".png"), dpi=300)
    finally:
        plt.close(fig)


def main(dry_run=False):
    import serial
    mapped = load_map()
    ids = select_sensors(mapped)
    print("Selected:", ids)
    xmin, xmax, ymin, ymax = X_MIN, X_MAX, Y_MIN, Y_MAX
    print(f"Fixed travel limits: X{xmin:g}–{xmax:g}, Y{ymin:g}–{ymax:g} mm; absolute load {MAX_FORCE_N:g} N.")
    points = [(START_X,START_Y)] + [mapped[i] for i in ids]
    corrected = [(i,mapped[i][0]+NUDGE_X,mapped[i][1]+NUDGE_Y) for i in ids]
    invalid_corrected = [(i,x,y) for i,x,y in corrected if not in_xy(x,y)]
    if invalid_corrected:
        if not dry_run:
            raise ValueError(f"Corrected coordinates outside limits: {invalid_corrected}")
        print("WARNING: These corrected coordinates are outside limits (dry check remains unloaded):", invalid_corrected)
    boundary = [(i,x,y) for i,x,y in corrected if min(x-xmin,xmax-x,y-ymin,ymax-y) < 1 and in_xy(x,y)]
    if boundary:
        print("WARNING: Corrected coordinates within 1 mm of a configured edge:", boundary)
    if not dry_run:
        points += [(x,y) for _,x,y in corrected]
    if not xmin < xmax or not ymin < ymax or any(not (xmin <= x <= xmax and ymin <= y <= ymax) for x,y in points):
        raise ValueError("Setup, mapped or corrected coordinates outside confirmed XY limits.")
    first_z = START_Z-FIRST_DESCENT
    preload_z = first_z-SECOND_DESCENT
    lowest_z = preload_z-(NUMBER_OF_LOAD_LEVELS-1)*Z_INCREMENT
    if NUMBER_OF_LOAD_LEVELS != 5 or READINGS_PER_LEVEL != 3 or not 0 <= lowest_z < preload_z < first_z < START_Z:
        raise ValueError("Invalid configured loading sequence.")
    out = None
    if not dry_run:
        from sensor_voltage import read_voltage
        if not COEFFICIENTS.is_file():
            raise FileNotFoundError("Run calibration first.")
        print("Calibration last modified:", datetime.fromtimestamp(COEFFICIENTS.stat().st_mtime))
        convert, zero_tolerance = load_calibration()
        limit = MAX_FORCE_N
        name = input("Sample name (letters, digits, underscores, hyphens): ").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", name):
            raise ValueError("Invalid sample name.")
        print(f"Descent sequence: Z{first_z:g}, preload Z{preload_z:g}, lowest Z{lowest_z:g}.")
        print(f"Each sensor gets XY correction ({NUDGE_X}, {NUDGE_Y}) at preload.")
        print("Release: raise to preload Z, undo XY correction, raise to Z120.")
        print("Force checks occur only AFTER motion; stop externally if anything looks unsafe.")
        print("Use the existing calibration only if valid for this unchanged setup.")
    print("Confirm homed physical reference, fixed stack, correct coordinates, safe travel")
    print(f"at Z120; every sensor will be inspected unloaded at Z{MAPPING_Z:g} (mapping height).")
    print("Do not proceed if the fixture moved, the head was knocked, or the physical reference is uncertain.")
    print("For loading, verify every descent/release path and keep cutoff accessible.")
    confirm("Confirm the planned motion is safe.")
    arduino = None
    printer = None
    try:
        printer = serial.Serial(PRINTER_PORT, BAUD_RATE, timeout=1)
        time.sleep(2)
        printer.reset_input_buffer()
        command(printer, "G90")
        command(printer, "M400")
        verify_position(printer, START)
        if not dry_run:
            arduino = serial.Serial(ARDUINO_PORT, BAUD_RATE, timeout=1)
            time.sleep(2)
            verify_unloaded(arduino, convert, zero_tolerance)
            out = ROOT/"sensor_stack_results"/f"{name}_{datetime.now():%Y-%m-%d_%H-%M-%S_%f}"
            out.mkdir(parents=True, exist_ok=False)
            shutil.copy2(MAP, out/MAP.name)
            shutil.copy2(COEFFICIENTS, out/COEFFICIENTS.name)
            shutil.copy2(ROOT/"fixture_config.py", out/"fixture_config.py")
            (out/"run_settings.txt").write_text(f"IDs={ids}\nForce limit N={limit}\nZ={first_z},{preload_z},{lowest_z}\nXY correction={NUDGE_X},{NUDGE_Y}\n")
            print("Results:", out)
        misaligned = []
        aligned = []
        for index,i in enumerate(ids,1):
            x,y = mapped[i]
            print(f"\nSensor {i} ({index}/{len(ids)}) at X{x:g}, Y{y:g}")
            move(printer,x,y,START_Z,TRAVEL_FEEDRATE)
            confirm(f"Confirm vertical descent to unloaded mapping height Z{MAPPING_Z:g} is clear.")
            move(printer,x,y,MAPPING_Z,INITIAL_DESCENT_FEEDRATE)
            if dry_run:
                answer = input("At Z78, is impactor aligned? ENTER=correct | N=off | Q=stop: ").strip().lower()
                while answer not in ("","n","q"):
                    answer = input("ENTER=correct | N=off | Q=stop: ").strip().lower()
                if answer == "n":
                    misaligned.append(i)
                elif answer == "":
                    aligned.append(i)
                if answer == "q":
                    move(printer,x,y,START_Z,LOADING_FEEDRATE)
                    break
                move(printer,x,y,START_Z,LOADING_FEEDRATE)
                continue
            confirm(f"Sensor {i}: visually confirm unloaded impactor centered on this exact mapped sensor at Z{MAPPING_Z:g}. If not centered, decline and remap.")
            verify_unloaded(arduino,convert,zero_tolerance)
            cx,cy = x+NUDGE_X,y+NUDGE_Y
            descend_checked(printer,arduino,convert,first_z,INITIAL_DESCENT_FEEDRATE)
            confirm("Verify initial contact and safe further preload.")
            descend_checked(printer,arduino,convert,preload_z,LOADING_FEEDRATE)
            confirm(f"Confirm spring preload and XY alignment correction to X{cx:.3f}, Y{cy:.3f} are safe.")
            move(printer,cx,cy,preload_z,ALIGNMENT_FEEDRATE)
            sample(arduino,convert,n=1)
            confirm("Verify spring is straight and the impactor still loads the intended sensor centrally. Stop if it shifted off the sensor.")
            sensor_dir = out/f"sensor_{i:02d}"
            sensor_dir.mkdir()
            sensor_csv = sensor_dir/f"sensor_{i:02d}.csv"
            for level in range(1, NUMBER_OF_LOAD_LEVELS+1):
                z = preload_z-(level-1)*Z_INCREMENT
                if level > 1:
                    descend_checked(printer,arduino,convert,z,LOADING_FEEDRATE)
                print(f"Level {level}/{NUMBER_OF_LOAD_LEVELS}, Z{z:g}")
                adc,g = sample(arduino,convert)
                avg_adc,avg_g = sum(adc)/len(adc),sum(g)/len(g)
                print(f"Average applied force: {avg_g*9.81/1000:.3f} N")
                voltage = read_voltage(i,level)
                row = dict(zip(FIELDS, [name,datetime.now().isoformat(timespec="seconds"),i,x,y,level,z,
                         adc[0],g[0],adc[1],g[1],adc[2],g[2],avg_adc,avg_g,avg_g*9.81/1000,voltage,cx,cy]))
                save_row(out/"all_sensor_results.csv",row)
                save_row(sensor_csv,row)
                if level < NUMBER_OF_LOAD_LEVELS:
                    confirm("Saved. Confirm safe next load.")
            confirm("Sensor complete. Verify release path is clear before retracting.")
            move(printer,cx,cy,preload_z,LOADING_FEEDRATE)
            sample(arduino,convert,n=1)
            confirm("Confirm reversing the XY correction at preload is physically safe.")
            move(printer,x,y,preload_z,ALIGNMENT_FEEDRATE)
            sample(arduino,convert,n=1)
            move(printer,x,y,START_Z,LOADING_FEEDRATE)
            verify_unloaded(arduino,convert,zero_tolerance)
            try:
                graph(sensor_csv)
            except Exception as exc:
                print(f"Graph failed ({exc}); measurements are saved in CSV.")
            print(f"Sensor {i} complete; Z120 reached.")
        move(printer,START_X,START_Y,START_Z,TRAVEL_FEEDRATE)
        print("Returned to setup position.")
        if dry_run:
            print("Aligned sensor IDs:", aligned)
            print("Misaligned sensor IDs:", misaligned)
            print("Unchecked selected IDs:", [i for i in ids if i not in aligned+misaligned])
            print("No loading, XY correction, or file modification performed.")
        if out:
            print(f"Results saved in {out}")
    finally:
        if arduino is not None:
            arduino.close()
        if printer is not None:
            printer.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fixed-displacement sensor stack test.")
    parser.add_argument("--dry-run", action="store_true", help="unloaded mapping-height visual verification")
    try:
        main(parser.parse_args().dry_run)
    except (Exception, KeyboardInterrupt) as exc:
        print(f"STOPPED: {exc}. No automatic recovery motion. Inspect the physical machine before restarting.")
        raise SystemExit(1)
