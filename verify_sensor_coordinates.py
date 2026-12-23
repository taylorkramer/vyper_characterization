"""Unloaded coordinate verification, same Z78 inspection as master option 8."""
from sensor_stack_test import main
if __name__ == "__main__":
    try:
        main(dry_run=True)
    except (Exception,KeyboardInterrupt) as exc:
        print(f"STOPPED: {exc}. No automatic recovery motion; inspect physical reference.")
        raise SystemExit(1)
