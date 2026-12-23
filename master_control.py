"""
VYPER MASTER CONTROL — individual sensors and full sensor stack
Run: python master_control.py (Windows VS Code terminal).
First select the fixture: 1 for individual sensor, 2 for full stack.
The selected fixture has its own menu. Options 1–5 retain their original
meanings; 0 returns to fixture selection and 6 exits the program.
Stack mode adds option 7 (mapping) and 8 (unloaded Z78 alignment check).
Option 4 reuses saved calibration; confirm it is valid for the current
unchanged setup. The stack script verifies the reported setup position.
Mapping and dry runs require only printer communication, not calibration.
Install sensor_mapping.py, sensor_voltage.py and sensor_stack_test.py
alongside the existing scripts. Confirm physical clearance and reference
before any motion or homing of the installed fixture.
"""
import sys
import time
import subprocess
from datetime import datetime
from pathlib import Path
from force_checks import load_calibration

import serial

# Connections
from fixture_config import ARDUINO_PORT, PRINTER_PORT, BAUD_RATE

# Script locations
SCRIPT_FOLDER = Path(__file__).resolve().parent
CALIBRATION_SCRIPT = SCRIPT_FOLDER / "calibration.py"
SETUP_CALIBRATION_SCRIPT = SCRIPT_FOLDER / "calibration_from_setup.py"
MEASUREMENT_SCRIPT = SCRIPT_FOLDER / "measure_weights.py"
POSITION_SCRIPT = SCRIPT_FOLDER / "position.py"
STACK_SCRIPT = SCRIPT_FOLDER / "sensor_stack_test.py"
MAPPING_SCRIPT = SCRIPT_FOLDER / "sensor_mapping.py"
COEFFICIENTS = SCRIPT_FOLDER / "calibration_coefficients.py"

# Hardware test settings
LOAD_CELL_TEST_TIMEOUT = 8
PRINTER_TEST_TIMEOUT = 10


def test_load_cell():
    print("\nTesting ESP32 / HX711 communication...")
    arduino = None

    try:
        arduino = serial.Serial(
            ARDUINO_PORT,
            BAUD_RATE,
            timeout=1
        )

        # Allow the ESP32 serial connection to initialize
        time.sleep(2)
        arduino.reset_input_buffer()

        valid_readings = []

        start_time = time.time()

        while time.time() - start_time < LOAD_CELL_TEST_TIMEOUT:
            line = arduino.readline().decode(
                "utf-8",
                errors="ignore"
            ).strip()

            if not line:
                continue

            try:
                reading = int(line)
                valid_readings.append(reading)
                print(f"  HX711 reading: {reading}")

                if len(valid_readings) >= 3:
                    print("Load cell communication: OK")
                    return True

            except ValueError:
                # Ignore startup messages such as READY
                print(f"  ESP32 message: {line}")

        print("\nERROR: The ESP32 connected, but valid numeric HX711 readings")
        print("were not received.")

        print("\nCheck the following connections:")
        print("  HX711 DOUT / Data  -> ESP32 GPIO32")
        print("  HX711 SCK / Clock  -> ESP32 GPIO33")
        print("  HX711 VCC          -> correct power supply")
        print("  HX711 GND          -> ESP32 GND")
        print("  Load cell wires    -> HX711 load-cell terminals")
        print("\nAlso check that:")
        print("  - The HX711 board is powered.")
        print("  - The load-cell wires and connectors are secure.")
        print("  - The ESP32 firmware is uploaded and running.")
        print("  - COM8 is the correct ESP32 port.")
        return False

    except serial.SerialException as error:
        print(f"\nERROR: Could not open ESP32 port {ARDUINO_PORT}.")
        print(f"Details: {error}")
        print("Close PlatformIO Serial Monitor or any other program using COM8.")
        return False

    finally:
        if arduino is not None:
            arduino.close()


def test_printer():
    print("\nTesting Anycubic Vyper communication...")
    printer = None

    try:
        printer = serial.Serial(
            PRINTER_PORT,
            BAUD_RATE,
            timeout=1
        )

        time.sleep(2)
        printer.reset_input_buffer()

        print("  Sending firmware query: M115")
        printer.write(b"M115\n")
        printer.flush()

        start_time = time.time()
        received_ok = False
        received_response = False

        while time.time() - start_time < PRINTER_TEST_TIMEOUT:
            line = printer.readline().decode(
                "utf-8",
                errors="ignore"
            ).strip()

            if not line:
                continue

            print(f"  Printer: {line}")
            received_response = True

            if line.lower().startswith("ok"):
                received_ok = True
                break

        if received_ok:
            print("Printer communication: OK")
            return True

        if received_response:
            print("\nERROR: The printer responded but did not acknowledge M115.")
        else:
            print("\nERROR: No response received from the printer.")

        print("Check that:")
        print("  - The printer is powered on.")
        print("  - The USB cable is connected.")
        print("  - COM9 is the correct printer port.")
        print("  - No other program is using COM9.")
        return False

    except serial.SerialException as error:
        print(f"\nERROR: Could not open printer port {PRINTER_PORT}.")
        print(f"Details: {error}")
        print("Close any other program using COM9.")
        return False

    finally:
        if printer is not None:
            printer.close()


def hardware_check(require_load_cell=True):
    print("\n" + "=" * 48)
    print("HARDWARE COMMUNICATION CHECK")
    print("=" * 48)

    printer_ok = test_printer()

    if require_load_cell:
        load_cell_ok = test_load_cell()
    else:
        load_cell_ok = True
        print("\nLoad-cell test skipped for printer positioning.")

    print("\nHardware check summary:")
    print(f"  Printer:  {'OK' if printer_ok else 'FAILED'}")

    if require_load_cell:
        print(f"  Load cell: {'OK' if load_cell_ok else 'FAILED'}")

    if printer_ok and load_cell_ok:
        print("\nAll required hardware is responding.")
        return True

    print("\nHardware check failed. No experiment will be started.")
    return False


def run_script(script_path, description, *args):
    if not script_path.exists():
        print(f"\nERROR: Could not find {script_path.name}.")
        print(f"Expected location: {script_path}")
        return False

    print("\n" + "=" * 48)
    print(f"Starting: {description}")
    print("=" * 48)

    result = subprocess.run(
        [sys.executable, str(script_path), *args],
        cwd=str(SCRIPT_FOLDER)
    )

    if result.returncode == 0:
        print(f"\n{description} finished.")
        return True

    print(f"\n{description} stopped or returned an error.")
    print(f"Process exit code: {result.returncode}")
    return False


def test_with_calibration(mode, target):
    if not target.is_file():
        print(f"Missing {target.name}. No movement started.")
        return
    if target == STACK_SCRIPT:
        if not (SCRIPT_FOLDER / "sensor_coordinates.csv").is_file():
            print("Map sensors first using option 7. No calibration or motion started.")
            return
        print("Calibration may require removing the stack/apparatus. Follow its prompts.")
    if not hardware_check(require_load_cell=True):
        return
    previous = COEFFICIENTS.stat().st_mtime_ns if COEFFICIENTS.exists() else None
    script = CALIBRATION_SCRIPT if mode == "full" else SETUP_CALIBRATION_SCRIPT
    if not run_script(script, "Calibration"):
        return
    if not COEFFICIENTS.exists() or COEFFICIENTS.stat().st_mtime_ns == previous:
        print("No new calibration coefficients saved; test cancelled.")
        return
    input("Calibration complete. Restore the correct testing fixture safely. Press ENTER when ready...")
    if hardware_check(require_load_cell=True):
        run_script(target, "Sensor measurement")


def calibration_only():
    if hardware_check(require_load_cell=True):
        run_script(CALIBRATION_SCRIPT, "Calibration")


def measurement_only(target):
    if not target.is_file():
        print(f"Missing {target.name}. No movement started.")
        return
    if target == STACK_SCRIPT and not (SCRIPT_FOLDER / "sensor_coordinates.csv").is_file():
        print("Map sensors first using option 7. No movement started.")
        return
    if not COEFFICIENTS.is_file():
        print("Calibration coefficients missing. Run calibration first.")
        return
    try:
        load_calibration()
    except (RuntimeError, ValueError, KeyError, FileNotFoundError) as exc:
        print(f"Measurement cancelled: {exc}")
        return
    modified = datetime.fromtimestamp(COEFFICIENTS.stat().st_mtime)
    print(f"Saved calibration last modified: {modified:%Y-%m-%d %H:%M:%S}")
    if input("Confirm calibration is valid for this unchanged setup and printer is at option 5 position. Type YES: ") != "YES":
        return
    if hardware_check(require_load_cell=True):
        run_script(target, "Sensor measurement")


def return_to_post_calibration_position():
    if hardware_check(require_load_cell=False):
        run_script(
            POSITION_SCRIPT,
            "Return to post-calibration position"
        )


def select_fixture():
    while True:
        print("\n" + "=" * 48)
        print("VYPER LOAD CELL TESTING - MASTER CONTROL")
        print("=" * 48)
        print("1. Individual sensor")
        print("2. Full sensor stack")
        print("0. Exit")
        selection = input("\nWhat are you testing? ").strip()
        if selection == "1":
            return MEASUREMENT_SCRIPT
        if selection == "2":
            return STACK_SCRIPT
        if selection == "0":
            return None
        print("Invalid selection. Please enter 1, 2, or 0.")


def show_menu(target):
    stack_mode = target == STACK_SCRIPT
    label = "FULL SENSOR STACK" if stack_mode else "INDIVIDUAL SENSOR"
    print("\n" + "=" * 48)
    print(label)
    print("=" * 48)
    print("1. Run calibration, then measurement")
    print("2. Run calibration only")
    print("3. Run calibration from existing setup position, then measurement")
    print("4. Run measurement only (reuse existing calibration)")
    print("5. Return to post-calibration position")
    print("6. Exit")
    if stack_mode:
        print("7. Map sensor stack coordinates")
        print("8. Verify sensor coordinates (unloaded at Z78)")
    print("0. Change testing mode")
    print("=" * 48)


def main():
    while True:
        target = select_fixture()
        if target is None:
            print("\nExiting master control program.")
            return
        stack_mode = target == STACK_SCRIPT
        while True:
            show_menu(target)
            choice = input("\nChoose an option: ").strip()

            if choice == "0":
                break
            elif choice == "1":
                test_with_calibration("full", target)
            elif choice == "2":
                calibration_only()
            elif choice == "3":
                test_with_calibration("setup", target)
            elif choice == "4":
                measurement_only(target)
            elif choice == "5":
                return_to_post_calibration_position()
            elif choice == "6":
                print("\nExiting master control program.")
                return
            elif choice == "7" and stack_mode:
                run_script(MAPPING_SCRIPT, "Sensor stack mapping")
            elif choice == "8" and stack_mode:
                run_script(STACK_SCRIPT, "Sensor stack coordinate verification", "--dry-run")
            else:
                print("\nInvalid selection for this testing mode.")
                continue
            input("\nPress ENTER to return to the testing menu...")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nMaster control program interrupted.")
