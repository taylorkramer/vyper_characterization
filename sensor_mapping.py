"""
SENSOR STACK COORDINATE MAPPING (48 sensors)
============================================
Purpose:
    Record the printer X/Y coordinates of each numbered sensor for future
    automated testing. XYZ jogging is allowed; no homing or load application.

Before running:
    1. Ensure the printer is already homed and physically referenced.
       Establish the post-calibration position X130.5, Y125.8, Z120.0.
       After your clearance confirmation, the printer descends to Z78.
       No rehoming occurs.
    2. Keep the sensor stack secured against the same repeatable reference.
    3. Confirm the impactor clears the fixture throughout the configured
       travel envelope. Close other programs using COM9.
    4. Run in a Windows VS Code terminal: python sensor_mapping.py.
    5. Fixed fixture limits below are based on the operator's verified
       setup: X0–248, Y0–263, Z78–120 (245 x 260 mm bed).
       Mapping and XY jogging take place at Z78 or above.
       These do not override the printer's own travel limits.
       Confirm the descent path and XY clearance across ALL sensors at Z78.
       Do not lower into contact: the spring must stay unloaded.

Keyboard controls:
    Up / Down     : Increase / decrease Y
    Left / Right  : Decrease / increase X (arrows default to 1 mm)
    I / K         : Increase / decrease Y by 5 mm, always.
    J / L         : Decrease / increase X by 5 mm, always.
    Page Up/Down  : Raise / lower Z (also W / S).
    H             : Raise to Z120 at the current XY.
    M             : Lower to Z78 at the current XY (mapping height).
    1 / 2 / 3     : Set arrow/Z jog increment to 0.1 / 1 / 10 mm (default 1 mm)
    ENTER         : Save current coordinates; enter sensor ID (1-48),
                    or press ENTER again for the next unmapped sensor.
    U             : Undo the last saved change in this session.
    P             : Display current printer coordinates.
    R             : Raise to Z120, then return to X130.5, Y125.8.
    Q             : Quit without moving the printer.

Mapping procedure:
    At startup, the head descends to Z78 after the safety confirmation.
    Jog XY at this mapping height without raising between sensors.
    Use arrows for 1 mm moves, I/J/K/L for 5 mm moves, and press 1
    for finer 0.1 mm arrow alignment (2 restores 1 mm).
    If the fixture moved, choose NEW to back up the old map before remapping.
    W/S allow Z jogging within Z78–120; M returns to Z78.
    Use small increments and never allow the impactor to contact the stack.
    Save the sensor ID with ENTER at Z78 only. Only XY is recorded.
    Map the UNLOADED, pre-XY-correction impactor position.
    Repeat for all 48 sensors in any order. To remap a sensor, enter its
    existing ID and confirm replacement. Keep the stack fixed throughout.

Output and resuming:
    sensor_coordinates.csv is created beside this script and updated after
    every save or undo. Columns: sensor_id, x_mm, y_mm.
    Press R before Q if it is safe to return to the setup position.
    To resume, retain the same physical stack alignment and homed reference,
    then return safely to the setup position and rerun. Existing coordinates load.
    On interruption or error, no automatic recovery motion is attempted.
    Check physical position before restarting. A coordinate report alone
    cannot establish that the printer has retained its physical reference.
"""
import csv
import math
import re
import time
import shutil
from datetime import datetime
from fixture_config import X_MIN, X_MAX, Y_MIN, Y_MAX, START, MAPPING_Z
from fixture_motion import command, position
from pathlib import Path

# Fixed fixture configuration (mm), supplied by the operator.
MIN_X, MAX_X = X_MIN, X_MAX
MIN_Y, MAX_Y = Y_MIN, Y_MAX
XY_FEEDRATE = 1200  # mm/min (20 mm/s)
COARSE_XY_STEP = 5.0  # I/J/K/L
MIN_Z = MAPPING_Z
XY_CLEARANCE_Z = MAPPING_Z
from fixture_config import PRINTER_PORT as PORT, BAUD_RATE as BAUD
MAP = Path(__file__).resolve().with_name('sensor_coordinates.csv')


def load_map():
    result = {}
    if MAP.exists():
        with MAP.open(newline='') as f:
            for row in csv.DictReader(f):
                i = int(row['sensor_id'])
                xy = (float(row['x_mm']), float(row['y_mm']))
                if not 1 <= i <= 48 or i in result or not all(map(math.isfinite, xy)) or not MIN_X <= xy[0] <= MAX_X or not MIN_Y <= xy[1] <= MAX_Y:
                    raise ValueError('Invalid existing coordinate map.')
                result[i] = xy
    return result


def save_map(data):
    tmp = MAP.with_suffix('.tmp')
    with tmp.open('w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['sensor_id', 'x_mm', 'y_mm'])
        for i, (x, y) in sorted(data.items()):
            w.writerow([i, f'{x:.3f}', f'{y:.3f}'])
    tmp.replace(MAP)


def main():
    import msvcrt
    import serial
    data = load_map()
    if MAP.exists():
        action = input("Existing map found. Type RESUME only if its physical reference is unchanged, NEW to back it up and remap, or anything else to cancel: ").strip().upper()
        if action == "NEW":
            backup = MAP.with_name(f"sensor_coordinates_backup_{datetime.now():%Y%m%d_%H%M%S_%f}.csv")
            shutil.copy2(MAP,backup)
            data = {}
            save_map(data)
            print("Old map backed up:",backup)
        elif action != "RESUME":
            raise RuntimeError("Mapping cancelled.")
    history = []
    print(f'{len(data)}/48 sensors mapped. File: {MAP}')
    xmin, xmax, ymin, ymax = MIN_X, MAX_X, MIN_Y, MAX_Y
    zmin, xy_clearance = MIN_Z, XY_CLEARANCE_Z

    def inside(x, y):
        return xmin <= x <= xmax and ymin <= y <= ymax

    if not all(map(math.isfinite, (xmin,xmax,ymin,ymax,zmin,xy_clearance))) or not xmin < xmax or not ymin < ymax or not inside(*START[:2]) or not 0 <= zmin <= xy_clearance <= START[2]:
        raise ValueError('Invalid fixed fixture settings.')
    print(f'Fixed fixture limits: X{xmin:g}–{xmax:g}, Y{ymin:g}–{ymax:g}, Z{zmin:g}–{START[2]:g}.')
    print(f'XY allowed at Z{xy_clearance:g} and above.')
    print('Keep the same secured stack alignment and confirmed homed reference.')
    with serial.Serial(PORT, BAUD, timeout=1) as printer:
        time.sleep(2)
        printer.reset_input_buffer()
        command(printer, 'M400')
        p = position(printer)
        print(f'Current printer position: X{p[0]:.3f}, Y{p[1]:.3f}, Z{p[2]:.3f}')
        if not inside(*p[:2]) or not zmin <= p[2] <= START[2]:
            raise RuntimeError(f'Reported position {p} is outside the configured fixture limits. No movement started.')
        if any(abs(a-b) > .05 for a,b in zip(p, START)):
            raise RuntimeError(f'Expected {START}, reported {p}. No movement started.')
        print(f'After confirmation, the printhead will lower from Z{START[2]:g} to Z{MAPPING_Z:g}.')
        if input('Confirm homed reference, unloaded descent path, and clearance across the entire fixture at Z78. Type YES: ') != 'YES':
            return
        print('Starting position verified.')
        command(printer, 'G90')
        def move(x, y, z):
            current = position(printer)
            if not inside(*current[:2]) or not zmin <= current[2] <= START[2]:
                raise RuntimeError('Current position is outside fixture limits.')
            if not inside(x,y) or not zmin <= z <= START[2]:
                print('Move rejected: outside confirmed travel limits.')
                return
            horizontal = abs(x-current[0]) > .001 or abs(y-current[1]) > .001
            vertical = abs(z-current[2]) > .001
            if horizontal and vertical:
                raise RuntimeError('Combined XY/Z motion is not allowed.')
            if horizontal and current[2] < xy_clearance - .001:
                print(f'XY locked below Z{xy_clearance:g}. Raise Z first (Page Up or H).')
                return
            if horizontal:
                command(printer, f'G1 X{x:.3f} Y{y:.3f} F{XY_FEEDRATE}')
            elif vertical:
                command(printer, f'G1 Z{z:.3f} F180')
            else:
                return
            command(printer, 'M400')
            actual = position(printer)
            if any(abs(a-b) > .05 for a,b in zip(actual,(x,y,z))):
                raise RuntimeError('Reported position differs from requested position.')
            print(f'X={actual[0]:.3f}, Y={actual[1]:.3f}, Z={actual[2]:.3f}')

        def jog_z(direction, step):
            x,y,z = position(printer)
            target = min(START[2], max(zmin, round(z + direction*step, 3)))
            if abs(target-z) <= .001:
                print('Z limit reached.')
                return
            move(x,y,target)

        def raise_clearance():
            x,y,z = position(printer)
            move(x,y,START[2])

        def lower_to_mapping_height():
            x,y,z = position(printer)
            move(x,y,MAPPING_Z)

        print(f'Lowering to mapping height Z{MAPPING_Z:g}...')
        lower_to_mapping_height()
        print('Ready to map sensors using XY arrows.')
        step = 1.0
        print('Arrows: XY (default 1 mm) | I/J/K/L: coarse XY (always 5 mm)')
        print('PgUp/PgDn or W/S: Z | 1/2/3: arrow/Z increment 0.1/1/10 mm')
        print('H: raise to Z120 | M: lower to Z78 | Enter: save XY | U: undo | P: position | R: return | Q: quit')
        while True:
            key = msvcrt.getwch()
            if key in ('\x00','\xe0'):
                direction = msvcrt.getwch()
                delta = {'H':(0,1),'P':(0,-1),'K':(-1,0),'M':(1,0)}.get(direction)
                if delta:
                    x,y,z = position(printer)
                    move(round(x+step*delta[0],3), round(y+step*delta[1],3), z)
                elif direction in ('I','Q'):
                    jog_z(1 if direction == 'I' else -1, step)
            elif key.lower() in ('i','j','k','l'):
                dx,dy = {'i':(0,COARSE_XY_STEP),'j':(-COARSE_XY_STEP,0),'k':(0,-COARSE_XY_STEP),'l':(COARSE_XY_STEP,0)}[key.lower()]
                x,y,z = position(printer)
                move(round(x+dx,3), round(y+dy,3), z)
            elif key.lower() in ('w','s'):
                jog_z(1 if key.lower() == 'w' else -1, step)
            elif key.lower() == 'h':
                raise_clearance()
            elif key.lower() == 'm':
                lower_to_mapping_height()
            elif key in '123':
                step = {'1':.1,'2':1.,'3':10.}[key]
                print(f'Arrow/Z jog increment: {step} mm; I/J/K/L remain 5 mm.')
            elif key == '\r':
                default = next((i for i in range(1,49) if i not in data), None)
                raw = input(f'Sensor ID 1–48 [default {default}]: ').strip()
                try:
                    i = int(raw) if raw else default
                    if i is None or not 1 <= i <= 48:
                        raise ValueError
                except ValueError:
                    print('Invalid sensor ID.')
                    continue
                if i in data and input(f'Replace sensor {i}? [y/N]: ').lower() != 'y':
                    continue
                x,y,z = position(printer)
                if abs(z-MAPPING_Z) > .05:
                    print("Save rejected: use M to return to Z78 and visually center the unloaded impactor before saving.")
                    continue
                history.append((i,data.get(i)))
                data[i] = (x,y)
                save_map(data)
                print(f'Saved sensor {i}: X{x:.3f}, Y{y:.3f}. {len(data)}/48 complete.')
            elif key.lower() == 'u':
                if history:
                    i,old = history.pop()
                    if old is None: data.pop(i)
                    else: data[i] = old
                    save_map(data)
                    print(f'Undid last change to sensor {i}.')
                else: print('No changes to undo this session.')
            elif key.lower() == 'p':
                print(position(printer))
            elif key.lower() == 'r':
                raise_clearance()
                move(*START)
            elif key.lower() == 'q':
                print(f'{len(data)}/48 saved. No automatic return motion.')
                return
            elif key == '\x03':
                raise KeyboardInterrupt

if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        print(f'Mapping stopped: {exc}. Check physical position before restarting. No automatic recovery motion.')
        raise SystemExit(1)
