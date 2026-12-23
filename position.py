"""Option 5: return to setup, optionally re-home Y. No load-cell calibration."""
import math
import time
from fixture_config import PRINTER_PORT, BAUD_RATE, START, in_xy
from fixture_motion import command, position, verify, move_xy

# Observed Anycubic Vyper firmware homing offsets.
HOME_X, HOME_Y, HOME_Z = 0.5, -4.2, -4.0
TOL = 0.05

def near(a, b):
    return abs(a - b) <= TOL + 1e-9

def allowed_y(x, y):
    return in_xy(x, y) or (in_xy(x, 0.0) and near(y, HOME_Y))

def recover(printer, rehome_y, p):
    x, y, z = p
    if not all(math.isfinite(v) for v in p):
        raise RuntimeError("Invalid position report.")
    at_full_home = (near(x, HOME_X) and near(y, HOME_Y)
                    and near(z, HOME_Z))
    if not allowed_y(x, y) or not (0 <= z <= START[2] or at_full_home):
        raise RuntimeError("Unexpected reported position; inspect and restore home reference.")

    # Always lift before travelling across the bed. The known home offset is
    # permitted only for this unloaded lift, not for measurement motions.
    command(printer, "G90")
    if not near(z, START[2]):
        command(printer, f"G1 Z{START[2]:.3f} F300")
        command(printer, "M400", timeout=120)
        q = position(printer)
        # This Vyper has previously clamped reported Y=-4.2 to Y=0 on lift.
        y_ok = near(q[1], y) or (near(y, HOME_Y) and near(q[1], 0))
        if not (near(q[0], x) and y_ok and near(q[2], START[2])):
            raise RuntimeError(f"Unexpected position after lift: {q}")
        x, y, z = q

    if rehome_y:
        print("Restoring bed (Y) reference only...")
        command(printer, "G28 Y", timeout=120)
        command(printer, "M400", timeout=120)
        q = position(printer)
        if not (near(q[0], x) and near(q[2], START[2]) and
                (near(q[1], HOME_Y) or near(q[1], 0))):
            raise RuntimeError(f"Unexpected position after Y homing: {q}")

    command(printer, "G90")
    move_xy(printer, *START[:2], speed=1200)
    verify(printer, START)
    print(f"Setup position restored: X{START[0]} Y{START[1]} Z{START[2]}")
    print("Load-cell calibration and sensor coordinate files unchanged.")

def main():
    import serial
    with serial.Serial(PRINTER_PORT, BAUD_RATE, timeout=1) as printer:
        time.sleep(2)
        printer.reset_input_buffer()
        command(printer, "M400")
        p = position(printer)
        print("Reported current position:", p)
        print("Remove any load. Ensure vertical lift, bed travel and XY return are clear.")
        print("X and Z must still be physically referenced. If unsure, stop and home")
        print("with any obstructing apparatus removed before using this option.")
        choice = input("ENTER = already homed/referenced; Y = bed moved, re-home Y; Q = stop: ").strip().upper()
        if choice not in ("", "Y"):
            print("Cancelled. No motion.")
            return
        recover(printer, choice == "Y", p)

if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        print(f"STOPPED: {exc}. No automatic recovery motion.")
        raise SystemExit(1)
