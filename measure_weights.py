
import time
import csv
import math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import re
from pathlib import Path
from datetime import datetime

from fixture_config import (START, MAPPING_Z, NUDGE_X, NUDGE_Y, MAX_FORCE_N, GRAVITY)
from fixture_motion import command, require_setup, move_z, move_xy, confirm, verify
from force_checks import load_calibration, sample, verify_unloaded, descend_checked
from sensor_voltage import read_voltage

# Connections
from fixture_config import ARDUINO_PORT, PRINTER_PORT, BAUD_RATE

# Printer positions
START_X, START_Y, START_Z = START

FIRST_DESCENT = 44.5
SECOND_DESCENT = 7.5

# XY correction

# Measurement settings
NUMBER_OF_DESCENTS = 5
READINGS_PER_LEVEL = 3
Z_INCREMENT = 2.0
FEEDRATE = 300

# Serial settings
ARDUINO_READ_TIMEOUT = 10
PRINTER_COMMAND_TIMEOUT = 60


def get_sample_filename():
    while True:
        name = input(
            "\nEnter sample name in sample_date format "
            "(example: insoleA_2026-12-21): "
        ).strip()

        match = re.fullmatch(r"(.+)_(\d{4}-\d{2}-\d{2})", name)

        if not match:
            print("Please use the format sample_YYYY-MM-DD.")
            continue

        try:
            datetime.strptime(match.group(2), "%Y-%m-%d")
        except ValueError:
            print("That date is not valid. Please try again.")
            continue

        return name


def save_load_voltage_graph(output_file):
    loads, voltages = [], []
    with output_file.open(newline="") as csvfile:
        for row in csv.DictReader(csvfile):
            try:
                load = float(row["average_grams"]) / 1000 * 9.81
                voltage = float(row["output_voltage"])
            except (ValueError, TypeError):
                continue
            if math.isfinite(load) and math.isfinite(voltage):
                loads.append(load)
                voltages.append(voltage)
    fig, ax = plt.subplots(figsize=(8, 5))
    try:
        ax.plot(loads, voltages, "o-")
        ax.set_xlabel("Applied load (N)")
        ax.set_ylabel("Output voltage (V)")
        ax.set_title(f"Load vs. Output Voltage — {output_file.stem}")
        ax.grid(True, alpha=0.3)
        if not loads:
            ax.text(0.5, 0.5, "No valid voltage measurements", transform=ax.transAxes, ha="center")
        fig.tight_layout()
        graph_file = output_file.with_suffix(".png")
        fig.savefig(graph_file, dpi=300)
        print(f"Graph saved to: {graph_file}")
    finally:
        plt.close(fig)


def run_measurement():
    import serial
    # Preserve the original individual-sensor geometry and six load levels.
    convert, zero_tolerance = load_calibration()
    sample_name = get_sample_filename()
    if not re.fullmatch(r"[A-Za-z0-9_-]+_\d{4}-\d{2}-\d{2}",sample_name):
        raise ValueError("Use only letters, digits, underscores and hyphens in the sample name.")
    results_folder = Path(__file__).resolve().parent / "measurement_results"
    results_folder.mkdir(exist_ok=True)
    output_file = results_folder / f"{sample_name}.csv"
    if output_file.exists() or output_file.with_suffix(".png").exists():
        raise FileExistsError("A result with this name already exists.")
    first_z = START_Z - FIRST_DESCENT
    preload_z = first_z - SECOND_DESCENT
    lowest_z = preload_z - NUMBER_OF_DESCENTS*Z_INCREMENT
    cx,cy = START_X+NUDGE_X,START_Y+NUDGE_Y
    print(f"Fixed maximum absolute force: {MAX_FORCE_N:g} N. Checks only at stopped positions.")
    print(f"Individual fixture: contact Z{first_z:g}, preload Z{preload_z:g}, lowest Z{lowest_z:g}; {NUMBER_OF_DESCENTS+1} levels.")
    confirm("Confirm apparatus is secure, calibration is valid for this unchanged setup, printer remains physically homed, and full path is safe.")
    with serial.Serial(PRINTER_PORT,BAUD_RATE,timeout=1) as printer, serial.Serial(ARDUINO_PORT,BAUD_RATE,timeout=1) as arduino:
        time.sleep(2)
        printer.reset_input_buffer()
        require_setup(printer)
        verify_unloaded(arduino,convert,zero_tolerance)
        confirm("Confirm unloaded approach to Z78 is clear and stop if there is premature contact.")
        move_z(printer,MAPPING_Z,300)
        verify_unloaded(arduino,convert,zero_tolerance)
        confirm("Check impactor alignment with individual sensor and confirm initial contact approach.")
        descend_checked(printer,arduino,convert,first_z,FEEDRATE)
        confirm("Confirm further preload is safe.")
        descend_checked(printer,arduino,convert,preload_z,FEEDRATE)
        confirm("Confirm the spring alignment XY correction is safe.")
        move_xy(printer,cx,cy,300)
        sample(arduino,convert,n=1)
        confirm("Confirm the spring is straight and still centered on the sensor.")
        with output_file.open("x",newline="",encoding="utf-8") as csvfile:
            writer=csv.writer(csvfile)
            writer.writerow(["sample_name","timestamp","measurement_point","z_position_mm",
                "adc_reading_1","grams_reading_1","adc_reading_2","grams_reading_2",
                "adc_reading_3","grams_reading_3","average_adc","average_grams",
                "average_newtons","output_voltage","corrected_x_mm","corrected_y_mm"])
            for point in range(NUMBER_OF_DESCENTS+1):
                z = preload_z-point*Z_INCREMENT
                if point:
                    descend_checked(printer,arduino,convert,z,FEEDRATE)
                adc,grams = sample(arduino,convert,n=READINGS_PER_LEVEL)
                avg_adc,avg_g = sum(adc)/len(adc),sum(grams)/len(grams)
                print(f"Measurement {point+1}/{NUMBER_OF_DESCENTS+1}: {avg_g:.2f} g | {avg_g*GRAVITY/1000:.3f} N")
                voltage = read_voltage("individual",point+1)
                writer.writerow([sample_name,datetime.now().isoformat(timespec="seconds"),point+1,z,
                    adc[0],grams[0],adc[1],grams[1],adc[2],grams[2],avg_adc,avg_g,
                    avg_g*GRAVITY/1000,voltage,cx,cy])
                csvfile.flush()
                if point<NUMBER_OF_DESCENTS:
                    confirm("Measurement saved. Confirm safe next load.")
        confirm("Confirm clear release path back to preload height.")
        move_z(printer,preload_z,300)
        sample(arduino,convert,n=1)
        confirm("Confirm releasing XY correction at preload is safe.")
        move_xy(printer,START_X,START_Y,300)
        sample(arduino,convert,n=1)
        move_z(printer,START_Z,300)
        verify(printer,START)
        verify_unloaded(arduino,convert,zero_tolerance)
    print(f"Results saved: {output_file}")
    try:
        save_load_voltage_graph(output_file)
    except Exception as exc:
        print(f"Graph failed ({exc}); CSV preserved.")

if __name__=="__main__":
    try:
        run_measurement()
    except (Exception,KeyboardInterrupt) as exc:
        print(f"STOPPED: {exc}. No automatic recovery motion. Inspect physical position.")
        raise SystemExit(1)
