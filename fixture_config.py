"""Single source of truth for the operator's verified fixture limits."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PRINTER_PORT, ARDUINO_PORT = "COM9", "COM8"
BAUD_RATE = 115200
X_MIN, X_MAX = 0.0, 248.0
Y_MIN, Y_MAX = 0.0, 263.0
MAX_FORCE_N = 100.0
START = (130.5, 125.8, 120.0)
MAPPING_Z = 85.0
NUDGE_X, NUDGE_Y = -2.5, 4.2
CALIBRATION_CONTACT_Z = 105.5
CALIBRATION_Z = (103.5, 101.0, 98.5, 96.0, 94.5)
VALIDATION_Z = 100.0
MIN_R_SQUARED = 0.90
# Proposed screening tolerances, NOT a traceable metrology specification.
MAX_REL_ERROR = 0.05
ZERO_FRACTION_OF_SPAN = 0.01
GRAVITY = 9.81
POSITION_TOLERANCE_MM = 0.05
MAX_LOADING_STEP_MM = 1.0
COEFFICIENTS = ROOT / "calibration_coefficients.py"

def in_xy(x, y):
    return X_MIN <= x <= X_MAX and Y_MIN <= y <= Y_MAX
