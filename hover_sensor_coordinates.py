"""Hover over all 48 mapped sensors, unloaded, without recalibrating.

Place beside master_control.py, sensor_coordinates.csv and fixture_config.py.
Start at the post-calibration position (master menu option 5).
"""
import csv
import math
import time
from pathlib import Path

from fixture_config import START, MAPPING_Z, PRINTER_PORT, BAUD_RATE, in_xy
from fixture_motion import command, move, verify

# Default to Z85 even if the old fixture_config still says Z78.
# Honour any higher mapping height configured by the operator.
HOVER_Z = max(85.0, MAPPING_Z)
PAUSE_SECONDS = 2.0
XY_FEEDRATE = 1200  # mm/min
Z_FEEDRATE = 300    # mm/min
MAP = Path(__file__).resolve().with_name("sensor_coordinates.csv")


def load_map():
    mapped = {}
    with MAP.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            i = int(row["sensor_id"])
            x, y = float(row["x_mm"]), float(row["y_mm"])
            if not 1 <= i <= 48 or i in mapped:
                raise ValueError(f"Invalid or duplicate sensor ID: {i}")
            if not all(map(math.isfinite, (x, y))) or not in_xy(x, y):
                raise ValueError(f"Sensor {i}: coordinate outside safe XY limits.")
            mapped[i] = (x, y)
    missing = set(range(1, 49)) - mapped.keys()
    if missing:
        raise ValueError(f"Missing mapped sensors: {sorted(missing)}")
    return mapped


def hover(printer, mapped):
    # Travel to the first sensor at setup height; descend once.
    x, y = mapped[1]
    move(printer, x, y, START[2], XY_FEEDRATE)
    move(printer, x, y, HOVER_Z, Z_FEEDRATE)
    for i in range(1, 49):
        x, y = mapped[i]
        if i != 1:
            move(printer, x, y, HOVER_Z, XY_FEEDRATE)
        print(f"Sensor {i:02d}/48 | X{x:.3f} Y{y:.3f} Z{HOVER_Z:g}")
        time.sleep(PAUSE_SECONDS)

    # Retract vertically before returning to setup XY.
    move(printer, x, y, START[2], Z_FEEDRATE)
    move(printer, *START, XY_FEEDRATE)
    verify(printer, START)
    print("Finished visiting all 48 coordinates. Back at setup.")
    print("No calibration or sensor coordinates were modified.")


def main():
    import serial

    mapped = load_map()
    if not math.isfinite(HOVER_Z) or not 85 <= HOVER_Z <= START[2]:
        raise ValueError("Hover height must be between Z85 and setup Z.")
    if not math.isfinite(PAUSE_SECONDS) or PAUSE_SECONDS < 0:
        raise ValueError("Invalid hover pause.")
    print(f"48 sensors loaded. Unloaded hover at Z{HOVER_Z:g}.")
    print(f"Pause: {PAUSE_SECONDS:g} seconds per sensor.")
    with serial.Serial(PRINTER_PORT, BAUD_RATE, timeout=1) as printer:
        time.sleep(2)
        printer.reset_input_buffer()
        command(printer, "G90")
        command(printer, "M400")
        verify(printer, START)
        print("Setup coordinates verified.")
        print("Confirm the physical reference and unloaded state, and clearance")
        print(f"for ALL straight-line XY travel between sensors at Z{HOVER_Z:g}.")
        print("Keep the fixture attended and hardware stop accessible.")
        if input("Press ENTER to start, or Q to cancel: ").strip():
            print("Cancelled. No motion.")
            return
        hover(printer, mapped)


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        print(f"STOPPED: {exc}. No automatic recovery motion.")
        print("Inspect physical position before restarting or using option 5.")
        raise SystemExit(1)
