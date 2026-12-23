"""Operator-reviewed calibration loading and stopped-position force checks."""
import math
import runpy
import time
from fixture_config import (COEFFICIENTS, GRAVITY, MAX_FORCE_N,
                            MAX_LOADING_STEP_MM, ZERO_FRACTION_OF_SPAN)
from fixture_motion import position, move_z

def read_adc(arduino, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        text = arduino.readline().decode(errors="ignore").strip()
        try:
            count = int(text)
        except ValueError:
            continue
        if not -8388608 < count < 8388607:
            raise RuntimeError("HX711 reading saturated/outside signed 24-bit range.")
        return count
    raise TimeoutError("No valid HX711 reading.")

def fresh_adc(arduino, n=3, settle=1):
    time.sleep(settle)
    arduino.reset_input_buffer()
    read_adc(arduino)  # discard first complete sample after flushing
    return [read_adc(arduino) for _ in range(n)]

def load_calibration(path=COEFFICIENTS):
    if not path.exists():
        raise FileNotFoundError("Calibration coefficients missing; run calibration first.")
    d=runpy.run_path(str(path))
    required=("SLOPE","INTERCEPT","R_SQUARED","CAL_MIN_G","CAL_MAX_G","ZERO_TOL_G")
    reviewed=d.get("OPERATOR_ACCEPTED") is True
    legacy=d.get("VALIDATED") is True
    if any(k not in d for k in required) or not (reviewed or legacy):
        raise RuntimeError("Existing coefficients lack a recorded calibration range. Calibrate or review a saved CSV first.")
    slope,intercept,r2,lo,hi,tol=[float(d[k]) for k in required]
    # No R-squared, residual, independent-check or zero-fit acceptance gate.
    # Enforce only numerical validity and the configured reference-force limit.
    if (not all(map(math.isfinite,(slope,intercept,r2,lo,hi,tol))) or
            abs(slope)<1e-12 or lo!=0 or not lo<hi or
            not 0<tol<=hi*ZERO_FRACTION_OF_SPAN+1e-6 or hi*GRAVITY/1000>=MAX_FORCE_N):
        raise ValueError("Invalid coefficients or calibration range.")
    adc_bounds=None
    if reviewed:
        keys=("CAL_ADC_MIN","CAL_ADC_MAX","CAL_ADC_TOL")
        if any(k not in d for k in keys):
            raise ValueError("Missing actual ADC range in operator-reviewed coefficients.")
        amin,amax,atol=[float(d[k]) for k in keys]
        if (not all(map(math.isfinite,(amin,amax,atol))) or not amin<amax or
                not 0<=atol<=.01*(amax-amin)+1e-9):
            raise ValueError("Invalid actual ADC range.")
        adc_bounds=(amin,amax,atol)
    print(f"Calibrated reference range: {lo:g}–{hi:g} g ({hi*GRAVITY/1000:.2f} N); R²={r2:.5f}")
    if reviewed:
        print("Operator-reviewed fit. Estimated forces may have calibration error; observe the physical apparatus.")
    def convert(adc):
        grams=(adc-intercept)/slope
        force=grams*GRAVITY/1000
        if not math.isfinite(force) or abs(force)>=MAX_FORCE_N:
            raise RuntimeError(f"Estimated absolute force limit reached: {force:.3f} N. Stop and inspect.")
        # Observed raw ADC range prevents rejecting the fit's own observed
        # data merely because the predicted masses differ from reference.
        if adc_bounds is not None:
            amin,amax,atol=adc_bounds
            if not amin-atol <= adc <= amax+atol:
                raise RuntimeError(f"ADC {adc} outside observed calibration range {amin:g}–{amax:g}. Stop and inspect.")
        elif not lo-tol<=grams<=hi:
            raise RuntimeError(f"Estimated {grams:.2f} g outside saved calibration range. Stop and inspect.")
        return grams
    convert.unloaded_warning_shown=False
    return convert,tol


def sample(arduino, convert, n=3, settle=1):
    adc, grams = [], []
    # Discard the first numeric line after flushing (it may be truncated).
    # Check every subsequent complete sample; not real-time monitoring.
    time.sleep(settle)
    arduino.reset_input_buffer()
    read_adc(arduino)
    for _ in range(n):
        a = read_adc(arduino)
        g = convert(a)
        print(f"  {a} ADC | {g:.2f} g | {g*GRAVITY/1000:.3f} N")
        adc.append(a)
        grams.append(g)
    return adc,grams

def verify_unloaded(arduino, convert, tolerance_g):
    _,gs=sample(arduino,convert,n=3)
    if any(abs(g)>tolerance_g for g in gs) and not getattr(convert,"unloaded_warning_shown",False):
        print("WARNING: Fitted unloaded force does not agree with zero. "
              "Check physical clearance, zero drift and fit accuracy. "
              "The estimate is not an independent overload safeguard.")
        convert.unloaded_warning_shown=True


def descend_checked(printer, arduino, convert, target_z, speed=300):
    """Split loading descent into <=1 mm moves; check only at stopped positions."""
    _,_,z = position(printer)
    if target_z > z+.05:
        raise ValueError("descend_checked is for downward motion only.")
    sample(arduino,convert,n=1,settle=.2)
    while z > target_z+.05:
        z = max(target_z, round(z-MAX_LOADING_STEP_MM,3))
        move_z(printer,z,speed)
        sample(arduino,convert,n=1,settle=.2)
