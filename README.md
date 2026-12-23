# Anycubic Vyper — force application and sensor characterization fixture
**Operator handover | December 23, 2026**

This guide explains how to set up, calibrate, position, map, verify, and operate the fixture without its original developer present. Keep it in the `vyper_characterization/python` folder beside the scripts. Open it in VS Code (Ctrl+Shift+V for Markdown preview) or any text editor. Use **Ctrl+F** to find an error message, menu option, file name, or specific procedure.

The guide describes the December 23 operator-reviewed calibration workflow, the revised position recovery script, and the new hover script. The original fixture was operated with a mapping height of Z78; the recommended updated setting is **Z85**. Do not overwrite the current calibration or coordinate map with older files from a download.

---

## 1. Quick reference — I just want to run a test

### Recommended workflow for an already calibrated and mapped fixture

1. Check that the load-cell apparatus is mounted securely, the spring is straight when appropriately loaded, and the wiring is intact.
2. Seat the removable magnetic PEI plate squarely on the printer bed: **all four corners must align**, with the same plate/fixture orientation used to create the coordinate map. Secure the sensor stack on its original reference.
3. Confirm that the printer's physical X, Y and Z reference has not been lost. If it has, follow [Section 5: homing and position recovery](#5-homing-and-position-recovery).
4. Launch `master_control.py`, select **2 — Full sensor stack**.
5. Select **option 5 — Return to post-calibration position**. Press ENTER if the printer is already physically homed/referenced and travel is clear.
6. Verify **X130.5, Y125.8, Z120.0**. Select **option 8** or run the standalone hover program to check alignment with no force applied (if using hover, exit the menu, run hover, then restart master control).
7. If alignment is correct and the saved load-cell calibration is valid, select **option 4 — Run measurement only**. Start with one sensor, then a second consecutive sensor, before testing the full stack.
8. Follow the load and voltage prompts. At completion, check the results folder and confirm the printhead returned to setup.

**You do not need to recalibrate the load cell just because the bed moved, the printer was re-homed, or sensor coordinates were remapped.** These are separate operations. Verify the physical mounting and force calibration before reusing them.

### What do I do now?

| Situation | What to do |
|---|---|
| Printer already correctly referenced; simply want to return to setup | Option 5 → ENTER. |
| Accidentally pushed the printer bed (only Y axis moved; X/Z still referenced) | Option 5 → Y, provided the unloaded lift and bed travel are clear. Inspect alignment afterwards. |
| Printer power cycled, motors released, X/Z knocked, origin uncertain | Remove apparatus, scale and obstructing fixture; full home (G28); option 5 → ENTER. Reinstall and verify. |
| PEI plate or stack shifted relative to the bed | Re-seat at original reference, verify coordinates; remap if not aligned. Homing alone will not fix a shifted plate/stack. |
| New sensor stack or changed sensor layout | Map with option 7; verify with option 8 or hover. |
| Load-cell/ADC conversion is valid, just want sensor data | Option 4. |
| Load-cell calibration is missing, suspect, or hardware changed | Option 2, or option 3 if already safely at setup. |
| Want to check all sensor positions quickly | Standalone `hover_sensor_coordinates.py`, at Z85 or higher. |
| Want to change clearance from Z78 to Z85 | Edit `MAPPING_Z` in `fixture_config.py`. |
| Motion, force, alignment, or communication error | Stop; inspect physical position and load state. Do not blindly retry. See FAQ in Section 12. |

### Find a topic (Ctrl+F)

- **Purpose / operating principle:** Section 2
- **Hardware, wiring, software, COM ports, PowerShell:** Section 3
- **Magnetic PEI plate, fixture alignment, reference corner, scale:** Section 4
- **G28, bed moved, option 5, M114, home offsets:** Section 5
- **Load cell calibration, R², scale readings, recovery:** Section 6
- **Mapping, 48/48, arrow keys, I/J/K/L, R, M, undo:** Section 7
- **Hover, option 8, verify coordinates, Z85:** Section 8
- **Measurement, option 4, voltage, spring correction:** Section 9
- **CSV, graphs, results locations, interrupted runs:** Section 10
- **Configuration variables and positions:** Section 11
- **FAQ / error messages / troubleshooting:** Section 12
- **File-by-file reference and handover checklist:** Sections 13–14

---

## 2. What the fixture can be used for

The Anycubic Vyper is being used as a **programmable displacement-controlled test actuator**, rather than as a conventional 3D printer. A spring-loaded impactor mounted to the printhead applies a compressive load to a sensor. The load cell is read by an HX711 ADC and ESP32, and Python coordinates the motion with the measured load and the sensor's electrical output.

### Supported testing

- Load-cell calibration against an independent reference scale.
- Force-versus-output-voltage characterization of an individual force sensor (the individual-sensor fixture).
- Characterization of the complete **48-sensor stack**, measuring several applied loads at each mapped sensor.
- Repeatable sensor-by-sensor positioning using a saved XY coordinate map.
- Unloaded visual verification, mapping, and hover checks with no applied load.
- Comparison of sensor response curves across sensors or samples, using the exported CSV data and plots.

### What the fixture does not do

It is **not** a closed-loop force-control machine. Z is commanded to a series of positions; actual force depends on spring compression, sensor stack height, compliance, alignment and other mechanical factors. Each sensor's actual applied force is measured rather than assumed to equal the force on the previous sensor at the same Z.

The software does not automatically acquire the sensor under test's voltage: the current voltage interface prompts the operator to enter the measured value in volts. The HX711 is measuring the fixture's load cell, not the electrical output of the sensor under test. The fixture is not an independently certified force standard or a substitute for an approved verification protocol.

### Operating principle

1. The printer moves the impactor to a known unloaded position.
2. It approaches the sensor or reference scale along Z.
3. The spring is compressed slightly; the programmed XY correction compensates for the spring tending to lean during initial loading.
4. The load cell reading is converted from ADC counts to grams-equivalent and newtons using the saved calibration.
5. At each test level, the operator measures the target sensor's output voltage and enters it into the program.
6. The printer retracts, reverses the spring correction as specified by the test sequence, and moves to the next sensor.

```text
Printer (XYZ motion) ── spring + impactor ── reference scale OR sensor under test
                               │
                          Load cell
                               │
                            HX711
                               │
                           ESP32 USB ── Python ── CSV and plots
                              
Sensor electrical output ── external voltage measurement ── manual voltage entry
```

### Important safety and test-quality rules

- Keep the printer attended, with the physical motion/power stop accessible. Stay clear of the moving bed, printhead, spring, and pinch points. Do not touch or push the bed during a scripted move.
- The configured maximum absolute load is **100 N**. This is the apparatus limit supplied by the fixture owner, not a target load, and not proof that every sensor, spring, scale or mount can tolerate it. Respect the lowest allowable limit for the actual equipment and sample.
- The software checks load **after** stopped loading movements and when samples are acquired. It cannot prevent all overloads, collisions or spring failures between those readings. The force estimate itself can contain calibration error.
- Keep calibration and measurement contact centered, with no binding, leaning spring, rubbing, or side-loading. Stop if any geometry changes unexpectedly.
- Never execute a full home (G28) with the load-cell apparatus, scale or an obstructing test fixture installed. Remove obstructions first. Do not assume a numeric position report proves physical clearance or home reference.
- A rejected prompt, exception or Ctrl+C normally stops further scripted motion, but a movement already in the printer's queue may still complete. These are not safety-rated emergency stops. In a hazardous situation use the appropriate independent stop/power isolation and follow the site's safety procedure.
- Do not send heating/extrusion/print commands for this test. The printer is used for mechanical motion only.
- Before changing motion heights, spring geometry, fixtures, force limits, or load paths, verify the setup with the appropriate engineering owner. Run a supervised unloaded check before loading.

---

## 3. Hardware, connections and launching the program

### Equipment

| Component | Function / notes |
|---|---|
| Anycubic Vyper, Marlin-based firmware | X/Z printhead and moving Y bed. Printer USB serial connection. |
| Removable magnetic PEI plate | Physical positioning reference for the sensor fixture. All corners must align with the underlying magnetic bed. |
| Load-cell apparatus, spring and impactor | Attaches to the printhead, applies compressive load and senses reaction force. Remove for full homing. |
| HX711 ADC + ESP32 WROOM | Reads the load cell and sends numeric raw ADC counts over USB. |
| Independent digital reference scale | Used **only during load-cell calibration** or an intentional reference check; use an adequately rated scale that reports stable mass in grams. |
| Individual-sensor fixture or 48-sensor stack fixture | Holds the specimen in the correct alignment. |
| Suitable voltage measurement instrument / sensor acquisition setup | Measures the electrical output of the sensor under test (operator enters volts). |
| Windows laptop with Python, USB cables and project folder | Runs the master menu and records results. |

### Known serial connections

These are the COM numbers on the original Windows laptop. A different computer or USB port may assign different numbers.

| Device | Port | Baud rate |
|---|---|---|
| Anycubic Vyper / CH340 USB serial | COM9 | 115200 |
| ESP32 WROOM / CP210x USB serial | COM8 | 115200 |

Edit `PRINTER_PORT` and `ARDUINO_PORT` in `fixture_config.py` if Device Manager → Ports (COM & LPT) lists different ports. Close PlatformIO Serial Monitor, Arduino Serial Monitor, printer-control programs, and other Python scripts that may be holding either COM port.

The previous ESP32 setup uses HX711 DOUT → GPIO32 and SCK → GPIO33, a 3.3 V module supply and common ground. Verify the actual board and wiring before changing connections; load cell bridge wiring varies by cell and board. Do not infer E+/E− or A+/A− connections from colour alone. The ESP32 firmware is expected to continuously send numeric HX711 counts; status messages such as `HX711 detected!` and `RAW LOAD CELL READINGS:` may also appear.

### Software and dependencies

The original computer used Python 3.15 and PySerial. The scripts require `pyserial`, `numpy`, and `matplotlib`. Use the interpreter already set up for the project. Install missing packages only if necessary.

In VS Code, open the project folder and a PowerShell terminal. The Python scripts are in:

```text
C:\Users\TaylorKramerPROVA\Desktop\vyper_characterization\python
```

On the original computer, run:

```powershell
cd "$HOME\Desktop\vyper_characterization\python"
& "$env:LOCALAPPDATA\Python\pythoncore-3.15-64\python.exe" master_control.py
```

If a different computer has Python correctly on its PATH, `python master_control.py` or `py master_control.py` may work after changing into the correct directory. You can also use the VS Code selected interpreter.

If dependencies are missing on the original computer:

```powershell
& "$env:LOCALAPPDATA\Python\pythoncore-3.15-64\python.exe" -m pip install pyserial numpy matplotlib
```

### Master control menus

First choose testing mode:

- **1 — Individual sensor**
- **2 — Full sensor stack**
- **0 — Exit**

Then choose an operation. The common menu items are identical in both modes; options 7 and 8 appear only in full-stack mode.

| Option | Action | Requirements / use |
|---|---|---|
| 1 | Run calibration, then measurement | Full homing and load-cell calibration first. Clear printer, remove apparatus, have scale available; then install correct testing fixture. |
| 2 | Run calibration only | Full homing and load-cell calibration. Does not measure the test sensor afterwards. |
| 3 | Run calibration from existing setup position, then measurement | Already correctly homed and at X130.5 Y125.8 Z120. No new G28. Scale required for calibration. |
| 4 | Run measurement only (reuse existing calibration) | Current valid coefficients, correct setup position, secure aligned specimen, voltage measurement setup. No reference scale under the impactor. |
| 5 | Return to post-calibration position | Revised position script. ENTER for trusted reference, Y if only bed reference was lost, Q to cancel. No calibration. |
| 6 | Exit | Returns to PowerShell. Does not automatically reposition the machine. |
| 7 | Map sensor stack coordinates | Full-stack mode only. Starts at setup; unloaded alignment and manual XY jogging. |
| 8 | Verify sensor coordinates (unloaded) | Full-stack mode only. Select sensors and check alignment. No force application. |
| 0 | Change testing mode | Returns to individual/stack mode selection. |

Options 1–5 run communication checks before the selected operation. Option 5 skips the load-cell test because it is a printer positioning operation. Mapping and verification open the printer serial connection directly and do not require a valid load-cell calibration.

**Prompt styles:** The calibration procedure uses ENTER for physical confirmation and single scale-reading entries. Several measurement, mapping and inspection prompts still ask for **YES**; type uppercase YES when requested. Do not treat every prompt as an ENTER prompt. Read the current instruction.

### Running standalone scripts

If the terminal says `Choose an option:`, Python's menu is still running. Type **6**, press ENTER, and wait for the PowerShell prompt beginning with `PS`. Only then enter a PowerShell command for another script. Make sure you are in the `python` folder (not its parent).

---

## 4. Physical setup — magnetic PEI plate, fixture alignment, scale

### 4.1 Repeatable bed and fixture alignment (critical)

The saved coordinates are **absolute printer X/Y coordinates**, not coordinates relative to a sensor or to the edge of the removable PEI plate. Correct physical registration matters every time the assembly is installed.

1. Start with the printer stopped and the impactor safely clear. Do not push the printer's Y carriage inadvertently while handling the plate.
2. Seat the magnetic PEI plate on the magnetic base in the **same orientation** as when mapping was completed. Align **all four corners** of the PEI plate to the corresponding corners of the bed. The plate should sit flat, square, and fully seated, with no shift, overhang, trapped debris or rotation.
3. Reproduce the stack fixture's original corner/edge registration on the plate and its orientation, including placement of sensor 1 and the numbering direction. If the fixture is mounted to the removable plate, keep that relationship unchanged. Do not flip or rotate the assembly. Secure the fixture so it cannot translate or rotate as the bed moves or the impactor loads it.
4. The printer must have a known physical homing reference. Check more than one sensor (preferably near opposite ends and in the middle of the stack) before trusting the map. A consistent offset across all sensors often indicates shifted physical registration or lost printer origin rather than 48 separately incorrect entries.
5. If the alignment is different, first fix the PEI plate or stack placement. Only remap if the old map no longer corresponds to the actual sensor centers after restoring the reference.

**Handover recommendation:** Keep a labelled photo of the correctly seated plate and fixture in the project folder, showing all four corners, fixture orientation, the sensor numbering convention, the spring assembly, and the reference scale position. This document specifies the registration method; it does not invent an unverified front/rear/left/right fixture corner or a sensor numbering layout.

### 4.2 When to remove the load cell (apparatus) and when to use the scale

| Operation | Load-cell apparatus | Reference scale | Sensor fixture / plate |
|---|---|---|---|
| Full home (G28), including fresh calibration options 1/2 at start | **Remove** the complete load-cell/spring/impactor attachment before homing. | **Remove** from the travel/homing path. | Remove any obstructing fixture; bare printer must be able to home safely. PEI plate correctly seated for normal printer homing. |
| Return to setup after full home, option 5 → ENTER | Keep apparatus off until safely at setup unless clearance is independently confirmed. | Not needed. | Clear travel path. |
| Correct only bed/Y reference (option 5 → Y) | May stay installed only if X/Z reference is trusted, impactor unloaded, and the whole lift/homing path is clear. Remove if uncertain or obstructing. | Not needed. Remove from path. | Clear all Y travel; re-seat plate/fixture if shifted. |
| Load-cell calibration (after homing or from existing setup) | **Install securely** once at setup. | **Required**; position below impactor, tare while unloaded, read grams at each calibration point. | Use calibration setup, not an unintended sensor fixture under the scale. |
| Mapping, hover and unloaded inspection | Installed in the same geometry used for measurement. Keep it completely unloaded. | Not needed; remove scale. | Secure stack at original reference. |
| Individual or full-stack loaded measurement | Installed, calibrated, mechanically secure. | **Remove** scale; measure the sensor under test directly in its intended fixture. | Install the correct specimen fixture and repeatable sensor alignment. |
| Remove/reinstall apparatus for access or home | Remove safely while unloaded and stopped. | Only needed if checking/recalibrating force conversion. | Preserve physical registration; check unloaded zero and known reference response when reinstalling. |

Never lower into or homing-probe through the load cell attachment to establish the printer's ordinary Z home. Do not try to use the scale as an alignment spacer during normal measurement.

---

## 5. Homing and position recovery

### 5.1 Three independent things to understand

| Operation | What it establishes | What it does NOT establish |
|---|---|---|
| **Printer homing** (G28, or Y-only home) | The machine's XYZ coordinate reference relative to its endstops/probe. | Load-cell force conversion, or whether the specimen is correctly seated on the PEI plate. |
| **Load-cell calibration** | Relationship between raw HX711 ADC counts and the reference mass/force. | Sensor XY positions or the printer home reference. |
| **Sensor coordinate mapping** | XY location of each numbered sensor relative to the established printer reference. | Force conversion or loaded spring alignment. |

The recommended parked/setup point is **X130.50, Y125.80, Z120.00 mm**. All mapping, verification, hover and measurement routines expect this position at the start. It is not the same as home (G28) and is not the contact position.

### 5.2 Normal return to setup — option 5

1. Select option 5 in either testing mode. It reports the current firmware position, for example:
   `Reported current position: (130.5, 125.8, 120.0)`.
2. If the printer is physically referenced, unloaded, and the vertical lift and XY travel are clear, press **ENTER** at:

   ```text
   ENTER = already homed/referenced; Y = bed moved, re-home Y; Q = stop:
   ```

3. The script lifts to Z120 if required, then returns to X130.5 Y125.8. It verifies the final reported position. It does not use the scale, alter `calibration_coefficients.py`, or edit `sensor_coordinates.csv`.
4. Wait for `Setup position restored: X130.5 Y125.8 Z120.0`. Confirm the physical position and clearance before continuing.

If you only want to check reported coordinates, option 5 prints the current position *before* the prompt. Choose **Q** to exit without moving. In mapping mode, key **P** reports position without movement.

### 5.3 Accidentally pushed the bed — option 5 → Y

The bed is the Y axis. If it has been moved by hand while the printer was not tracking the movement, the reported Y position may no longer correspond to the real bed position even when it looks correct in software.

1. Stop the running test or mapping routine. Do not attempt to correct a still-loaded or moving assembly.
2. Verify that **only Y** lost its reference, X and Z are still physically trustworthy, the impactor is unloaded, and both the lift and the entire Y homing/return travel are clear. If uncertain, use full homing in Section 5.4 instead.
3. Select option 5 and enter **Y**. The revised script raises the printhead to Z120, requests Y-axis homing (`G28 Y`), checks the reported axes, and returns to the setup coordinates.
4. Check that the PEI plate and fixture have not shifted relative to the bed. If a plate/fixture shifted, square it up again.
5. Verify alignment using option 8 or hover. Resume mapping with RESUME only if the map's physical reference is still the same; otherwise remap.
6. Reuse the load-cell calibration if the force-measurement setup is unchanged and its reference response is valid.

**Do not choose ENTER instead of Y just because the position report looks right.** ENTER is for a retained physical home reference.

### 5.4 Lost X/Z reference, power cycle, full home (G28) without recalibrating

If the machine has been powered down, a motor has released and the machine may have been moved, X or Z has been disturbed, or the physical reference is uncertain:

1. Stop the test. Ensure the assembly is unloaded and safely accessible.
2. Remove the **entire removable load-cell/spring/impactor apparatus**, reference scale, and any fixture obstructing homing or subsequent travel.
3. Confirm that the PEI plate is correctly seated for the printer's normal homing mechanism and that the full home sequence is clear.
4. Perform normal full homing using the printer's Home/Auto Home control or `G28` from an appropriate printer G-code console. A raw G-code command is **not** a PowerShell command and should not be pasted into a running master menu. Avoid opening a second serial connection while the master menu's script is using COM9.
5. When homing has completed, run option 5 → **ENTER**. The latest position script handles the observed Vyper home offsets and raises to Z120 before returning to X130.5 Y125.8.
6. Reattach the apparatus at the setup position, check the mounting, load path and unloaded response, and install/verify the sensor fixture reference.
7. If the saved force calibration is still representative, verify map alignment and use option 4. There is no requirement to redo scale calibration solely because the printer was homed or the apparatus was temporarily removed. If mounting, wiring, zero/span or spring/load path changed, check against the scale and recalibrate when necessary.

### 5.5 Known Vyper home offsets and G-code reference

This specific printer has previously reported the following immediately after full home:

```text
X:0.50 Y:-4.20 Z:-4.00
```

The negative coordinates are observed firmware/home offsets, not the nominal work area. During the first lift to Z120, Y has also been observed to change from -4.20 to 0.00. The revised calibration and position scripts handle this specific behaviour. They do not accept arbitrary unexpected position changes.

| Command | Meaning in this workflow |
|---|---|
| G28 | Home all axes; clear the printer first. |
| G28 Y | Request Y-axis homing; use the revised option 5 procedure when only Y was disturbed. |
| G90 | Set absolute positioning. |
| G1 X… Y… Z… F… | Command movement; scripts separate vertical lifts and XY traverses. F is feed rate in mm/min in the configured metric mode. |
| M400 | Wait for queued movements to finish before subsequent checks. |
| M114 | Report the firmware's current/projected position. Not independent physical feedback. |
| M115 | Query firmware information; used by the communication check and position-query recovery. |

The old option 5 script stopped with `Current reported position outside return envelope` immediately after homing because of those offsets. Use the revised `position.py` with ENTER/Y/Q instead of changing the safe XY boundaries or manually forcing coordinates.

If an unexpected home report is returned or a move stops at another position, inspect the machine and stop rather than passing a motion check by changing the code's tolerances.

---

## 6. Load-cell calibration — when, why and how

### 6.1 When calibration is needed

Recalibrate when the ADC-to-force relationship is unknown, unreliable, or has changed. For example:

- New/replaced load cell, HX711, amplifier, ADC/electronic channel, or meaningful firmware gain/averaging change.
- Wiring/component repair, damage, or unexpected saturation/zero/span drift.
- Mechanical change to the load-cell assembly, mount, load path or spring arrangement that changes how force reaches the cell.
- A known reference load is no longer measured within the test's required accuracy, the fitted curve has unacceptable errors, or calibration data/range is missing.
- The intended force range exceeds the range actually demonstrated during the saved calibration (only extend the range within all equipment and specimen limits, after checking the application geometry).

You need **not automatically recalibrate** merely to home the printer, restore a bumped bed's Y reference, return to setup, remap the sensor coordinates, change Z85 inspection height, or temporarily remove and reinstall the same load-cell apparatus. The last case still requires checking repeatable assembly, unloaded response and reference-load agreement. Do not assume stored coefficients remain correct after a physical change.

### 6.2 Calibration preparation

1. Ensure the printer and ESP32 are connected; the hardware check should report both OK.
2. Have the reference scale ready. It must be suitable for the forces used, correctly supported, and display mass in grams (convert kg to g yourself if needed). Use a straight, stable contact path that does not mechanically bypass the load cell.
3. Choose **option 2** (calibration only) for a fresh homing sequence, or **option 1** if you want to measure immediately afterwards.
4. If already at the verified setup position and the printer remains physically referenced, option 3 performs calibration *without* homing and then measurement. If you only want to calibrate without homing or measuring, you may run `calibration_from_setup.py` directly after exiting the menu.
5. For a full homing calibration, remove the apparatus, scale and obstructing fixture at the first prompt. Press ENTER only after verifying clearance.
6. The script homes and returns to X130.5 Y125.8 Z120. **Only now attach the load cell assembly.** Place the scale under the unloaded impactor at the intended calibration location. Tare/zero the scale without the impactor pressing on it. Do not tare during a loaded reading.

### 6.3 Actual calibration sequence

All values below are millimetres (absolute Z coordinates) in the current supplied configuration.

| Step | Position / action | Operator action |
|---|---|---|
| Unloaded baseline | Z120, nominal setup XY | Scale tared and apparatus unloaded; confirm. ADC baseline recorded automatically as reference 0 g. |
| Light contact | Z105.5 | Check light contact and safe alignment; enter present stabilized scale reading when prompted. |
| Spring correction | X = 128.0, Y = 130.0, Z105.5 | Program adds **X −2.5 mm, Y +4.2 mm** to setup XY. Check that the spring is now straight, impactor still centered, no rubbing; enter scale reading to confirm. |
| Point 1 | Z103.5 | Enter stabilized scale mass in grams. |
| Point 2 | Z101.0 | Enter stabilized scale mass in grams. |
| Point 3 | Z98.5 | Enter stabilized scale mass in grams. |
| Point 4 | Z96.0 | Enter stabilized scale mass in grams. |
| Point 5 | Z94.5 | Enter stabilized scale mass in grams. |
| Return | Retract vertically to Z120; return to nominal X130.5 Y125.8 | Confirm that the release/retract path is clear, observe the spring throughout. |
| Unloaded return diagnostic | Z120 | ADC sampled again. Used to show drift; not a fitted calibration point. |

**Important:** The numeric scale entries at the light-contact and spring-straightening checkpoints are confirmation values, not additional fitted load points. The fit includes the initial unloaded ADC point and five actual reference load points above. Ten fresh ADC readings are collected per calibration point. The final unloaded reading is a diagnostic.

Wait for the scale to settle, then enter the value in **grams**, not ADC counts, kilograms or newtons. Example: a scale showing 1.718 kg should be entered as `1718` grams. The next descent happens automatically after the entry and ADC acquisition, so watch the physical setup and scale continuously. The calibration script recognizes Q at its input prompts to stop; it does not control the actual applied force continuously.

### 6.4 Spring correction — why it is necessary

The spring initially tends to lean/deflect sideways as the impactor makes contact. The established mechanical correction is an **absolute offset relative to the current nominal XY target**:

```python
NUDGE_X = -2.5
NUDGE_Y = 4.2
```

At nominal setup X130.5 Y125.8, this results in X128.0 Y130.0. During calibration, the correction is applied at Z105.5 after light contact. During sensor measurements, it is applied after the appropriate preload (Z69 for the stack, Z68 for an individual sensor). The aim is to straighten the spring, not to deliberately move the impactor away from the target sensor.

**Map all sensor coordinates BEFORE applying this correction**, while the spring is unloaded. The measurement software adds the offset itself, once per sensor/load sequence. Do not build the offset into the CSV or manually add it again during mapping. Inspect the impactor both before and after correction. If the spring still bows, rubs, or the impactor shifts off-center, stop and investigate rather than assuming the prescribed correction is suitable.

At the end of stack/individual testing, the code raises to preload, reverses the correction to the nominal XY, and then raises to Z120. The operator must verify that this reverse correction and release are mechanically safe. Calibration uses its separate vertical retract then XY return sequence.

### 6.5 Interpreting and saving the calibration

The model is linear:

```text
ADC = SLOPE × mass_g + INTERCEPT
mass_g = (ADC − INTERCEPT) / SLOPE
force_N = mass_g × 9.81 / 1000
```

The program reports R², each reference mass, fitted mass, error and ADC noise; it saves a CSV and plots the fitted relationship. Review the plot and error table, then close the plot window if needed to return to the terminal.

- The preferred practical **linearity target is R² > 0.90** (90% explained variation), not 0.99.
- The latest calibration script deliberately has **no automatic R²/residual/independent-point/zero-return pass/fail gate**. The operator decides whether the fit is useful and types Y to save it. Mathematical validity checks, the configured force limit and measured ADC-range checks remain.
- R² is a measure of fit, **not** a percent accuracy guarantee. A high R² can coexist with large absolute errors, a non-zero unloaded estimate, hysteresis or drift. Consider the actual accuracy requirements of the sensor study and reference/load range.
- As an example from troubleshooting, one run gave R² = 0.910864 but predicted approximately 679 g at the 0 g reference; the final unloaded estimate was approximately −444 g. That is substantial error despite exceeding 0.90. Do not assume a curve of that quality is suitable for quantitative verification simply because the software permits saving it. Check the mounting and independent reference response and repeat if needed.

When asked `Save these calibration coefficients? [y/N]:`, type **y** only if you accept the curve for the intended use. Otherwise press ENTER or N to retain the previous coefficients. The program backs up the previous coefficient file before saving a newly accepted fit.

If prompted to repeat calibration, Y repeats at the setup position; ENTER/N finishes. Remove the reference scale when the calibration procedure asks, keep the apparatus mounted for sensor measurement, and install the correct test fixture.

### 6.6 Recover a previously saved calibration CSV without motion

If an old version rejected a calibration on overly strict legacy criteria but saved usable raw data, or you need to review an existing calibration without repeating the motions, use the latest `calibration_common.py`:

```powershell
cd "$HOME\Desktop\vyper_characterization\python"
& "$env:LOCALAPPDATA\Python\pythoncore-3.15-64\python.exe" calibration_common.py --recover
```

This reviews the most recently modified `*_calibration.csv` in `measurement_results`. Alternatively, specify the exact CSV after `--recover` in quotes. Check the printed file path carefully; it must be the run for the actual current apparatus and desired range. No serial ports or printer movement are involved.

Review the new graph and table, save only if appropriate. Previous coefficients are backed up. This is not a substitute for a valid physical reference measurement, and recovery cannot repair biased raw data.

---

## 7. Mapping sensor coordinates — option 7

### 7.1 When to map or remap

Mapping teaches the software where each of the 48 sensor centers is located on the physical stack. It stores XY only in `sensor_coordinates.csv`. An experienced operator can remap all 48 points in approximately **10 minutes** once the fixture is seated and the starting position is correct (allow longer for the first time or detailed checking). This is **coordinate mapping**, not force calibration.

You should remap if sensor locations/layout change, the stack cannot be put back in its original reference, or visual inspection shows incorrect alignment after checking the PEI plate and homing reference.

If only the printer origin was lost, restore it and verify existing coordinates first. There is no reason to re-enter all 48 if the physical map still matches.

### 7.2 Starting the mapping routine

1. Install the unloaded impactor and align/secure the stack and magnetic PEI plate as explained in Section 4. Remove the scale.
2. Return to X130.5 Y125.8 Z120 using option 5, with a trusted physical reference.
3. Select full-stack testing mode (2), then option 7.
4. If an existing map is found, choose:
   - **RESUME** to continue or edit the map at the same physical reference.
   - **NEW** to back up the previous CSV and start a completely new empty map.
   - Anything else to cancel.
5. The program displays the number of mapped sensors and current reported position. It lowers to `MAPPING_Z` once after the clearance confirmation. Recommended: **Z85**; older scripts may still label this height Z78.
6. Confirm the entire travel area is clear at the configured height and type **YES** in uppercase. The mapping head must remain unloaded.

### 7.3 Mapping controls — keyboard reference

These controls are used in the Windows terminal while the mapping routine is active. They are not PowerShell commands.

| Key | Action |
|---|---|
| ↑ / ↓ | Increase/decrease Y by current fine step (bed moves). |
| ← / → | Decrease/increase X by current fine step. |
| I / K | Increase/decrease Y by 5 mm (coarse). |
| J / L | Decrease/increase X by 5 mm (coarse). |
| 1 | Set fine arrow/Z step to 0.1 mm. |
| 2 | Set fine arrow/Z step to 1 mm (default). |
| 3 | Set fine arrow/Z step to 10 mm. |
| W / Page Up | Raise Z by current step. |
| S / Page Down | Lower Z by current step, not below mapping minimum. |
| H | Raise to Z120 at current XY. |
| M | Lower to configured mapping height (Z85 recommended; originally Z78). |
| P | Print current XYZ coordinates. No motion. |
| ENTER | Start saving the current XY coordinate; choose the sensor ID, or press ENTER again for next unmapped ID. |
| U | Undo the most recent saved coordinate change in this mapping session. |
| R | Raise to Z120 and return to X130.5 Y125.8. Does not delete anything. |
| Q | Quit mapping without repositioning the printer. |

The 5 mm I/J/K/L moves do not change with the fine step selection. On this moving-bed printer, physical bed motion may feel counterintuitive; use short jogs to learn which direction the impactor moves relative to the sensor. The script rejects out-of-bounds targets and limits XY jogging to the configured clearance height or above. Verify actual clearance yourself.

### 7.4 Mapping efficiently

1. Use coarse I/J/K/L moves (or 10 mm arrow steps when well clear) to reach the next sensor region.
2. Use arrows with step 1 mm, then 0.1 mm for fine alignment, until the center of the unloaded impactor aligns directly with the desired sensor center.
3. Keep the head at the exact mapping height. The program will only save if Z is within the mapping-height tolerance. If you raised it, press **M** when safe.
4. Press ENTER. Type the sensor's actual ID (1–48), or press ENTER again to use the next unmapped ID shown. Follow the fixture's physical numbering convention rather than assuming the order of rows or columns.
5. Confirm the terminal shows the intended sensor ID and coordinates, e.g. `Saved sensor 48: X55.500, Y244.800. 48/48 complete.` That example is a previously observed confirmation, not a replacement map.
6. Repeat for all sensors. To correct a saved sensor, enter its existing number and confirm replacement with y. The updated X/Y is saved immediately. Press U if you need to undo the most recent save within the session.
7. When `48/48 complete` is shown, press **R** (check clearance first), wait for setup, then **Q** to exit. Saved progress survives exiting.

### 7.5 Map file format, backups and interruptions

```csv
sensor_id,x_mm,y_mm
48,55.500,244.800
```

This illustrates the column format using the previously observed sensor 48 record; it is not the complete map. Use the actual 48-row map generated by the operator, and never replace it with example or old values.

- The mapping script writes/updates `sensor_coordinates.csv` beside the scripts after each saved change (and undo). A complete map has 48 unique IDs, valid XY values, and correct physical alignment.
- NEW backs up the old map using a timestamped name such as `sensor_coordinates_backup_20261223_111355_746060.csv`. The new map starts empty.
- RESUME reuses the active map and continues with next unmapped sensor. If the plate/fixture moved irreversibly relative to the original map, do not combine inconsistent coordinate references; restore the reference or start NEW.
- If a run was interrupted or stopped partway through, check the physical reference and machine clearance, return safely to setup (option 5), then option 7 → RESUME.
- If you accidentally press R while mapping, wait until the return finishes. Press M to lower back to the mapping height if that descent is clear; then continue jogging. R does not erase the CSV.
- If you accidentally press Q, run option 5 from a known reference to return to setup and resume.
- Map at an unloaded height. **Never map while the spring is compressed or after applying the measurement XY correction.**

---

## 8. Verify coordinates and hover at Z85

### 8.1 Option 8 — detailed unloaded sensor inspection

Use when you want to record a visual judgement sensor-by-sensor.

1. Ensure the assembly and PEI plate are registered, the apparatus is unloaded, scale removed, and the printer is at setup.
2. In full-stack mode select **option 8**.
3. Enter specific sensor IDs (e.g. `1,24,48`), ranges (e.g. `1-5`), or `ALL` for all 48.
4. Confirm travel and unloaded descent clearance. The printer travels to each nominal XY at Z120 and lowers to `MAPPING_Z`. It does not load the sensor or apply the spring correction.
5. At each inspection: **ENTER** if aligned, **N** if off, **Q** to stop the check and retract. The program reports aligned, misaligned and unchecked IDs at the end. The map is not edited.
6. If any location is wrong, inspect bed/PEI/fixture reference first. Use option 7 → RESUME to adjust only the wrong entries when the rest of the reference is correct.
7. At normal completion the script returns to setup.

The standalone `verify_sensor_coordinates.py` runs the same dry-run logic. Some prompts still say Z78 even when `MAPPING_Z` is 85; the actual commanded height comes from the configuration. Do not trust wording alone: check the requested/reported Z.

### 8.2 Fast unloaded hover pass — standalone hover_sensor_coordinates.py

Use when you want to watch the printhead continuously traverse all 48 nominal sensor coordinates without individual confirmation prompts or raising/lowering at every sensor.

1. Option 5 → ENTER (if already physically referenced), wait until X130.5 Y125.8 Z120.
2. Exit the master menu with option 6.
3. In the original computer's VS Code PowerShell terminal, run:

   ```powershell
   cd "$HOME\Desktop\vyper_characterization\python"
   & "$env:LOCALAPPDATA\Python\pythoncore-3.15-64\python.exe" hover_sensor_coordinates.py
   ```

4. The script validates the map has all 48 unique IDs within configured limits and verifies setup coordinates.
5. Confirm that the unloaded impactor has clearance along **all straight-line XY routes between sensors** at the chosen hover height. Press ENTER after checking; Q cancels.
6. It travels to sensor 1 at Z120, lowers once to hover height, visits sensors 1–48 in ID order at constant height, pauses for 2 seconds at each, then retracts and returns to setup.
7. Observe centering at each sensor. Stop if any path is unsafe. There is no force application, scale reading, ADC acquisition, calibration update or map modification.

The default hover height is Z85 or the configured mapping height if higher. To change the observation time, edit `PAUSE_SECONDS = 2.0` in the hover script. The hover file is a standalone helper; it does not add another master menu item.

### 8.3 Change mapping height from Z78 to Z85 (7 mm more clearance)

In `fixture_config.py`, change:

```python
MAPPING_Z = 78.0
```

to:

```python
MAPPING_Z = 85.0
```

Save the file, exit and restart any running routine. This is the common mapping/inspection/unloaded approach-height setting. It raises the minimum Z used for mapping and the initial unloaded inspection height in the measurement routines; it does **not** change the configured fixed contact, preload, and recorded load heights.

The CSV stores only X/Y, so changing the unloaded viewing height does not automatically require remapping, provided the physical reference and vertical alignment of the impactor are unchanged. Verify the coordinates at the new height, particularly if the spring/impactor assembly hangs at an angle. Z85 is the recommended increase from the original Z78, not a measured guarantee of clearance for every fixture. Confirm the whole path unloaded.

---

## 9. Measuring individual sensors or the full sensor stack

### 9.1 Before any loaded test

- Printer physically referenced and at **X130.5, Y125.8, Z120**.
- Correct individual fixture or full stack installed, aligned and secure.
- Load-cell assembly mounted, spring and impactor secure, reference scale removed.
- Saved calibration verified to be valid for the specific setup and intended range; review its date and observed reference/ADC range.
- Correct mapped XY positions (full stack); verify unloaded with option 8 or hover.
- Suitable sensor voltage measurement/acquisition setup ready, including identification of the actual sensor channel. The code cannot choose the correct external channel for you.
- Confirm approach, preload, spring correction and release paths are safe for the specimen. Verify expected loads using a supervised first specimen, not just Z values.

Select option 4. It checks/loads the current saved calibration, displays its last-modified time, and asks for confirmation that it is valid for the unchanged setup and the printer is at the option 5 position. Type **YES** when requested.

Options 1 and 3 run calibration and then launch the equivalent measurement workflow, with an additional fixture restoration prompt between calibration and measurement. Use option 4 if calibration is already valid.

### 9.2 Full sensor stack (mode 2)

1. Select option 4. Choose sensor IDs, e.g. `1`, `1,3,5-8`, or `ALL`.
2. Enter a sample name when prompted. Use letters, digits, underscores or hyphens, e.g. `insoleA_2026-12-23`.
3. The program checks both mapped positions and the corrected XY positions against the fixed travel bounds before loading. Inspect any corrected coordinate near an edge.
4. The printer travels to each mapped XY at Z120, then lowers to unloaded inspection height (Z85 if updated).
5. Visually confirm the unloaded impactor is centered on the correct sensor and unloaded.
6. It approaches Z76.5 and then preloads at Z69 with incremental loading and stopped-position force checks. Confirm the actual contact and preload are suitable; do not rely blindly on the nominal geometry.
7. The code adds **X −2.5 mm, Y +4.2 mm** at preload. Confirm the spring straightens and the impactor remains centered. No manual extra correction should be applied.
8. It records five load levels:
   - Point 1: Z69
   - Point 2: Z67
   - Point 3: Z65
   - Point 4: Z63
   - Point 5: Z61
9. At each level, the program reads three fresh load-cell samples, converts them to force, and prompts for the sensor output voltage. Read the correct sensor channel while the current load is held steady and enter **volts** (e.g. `1.25`, not 1250 mV). Confirm the next load only if safe.
10. After each sensor, verify the release path. The code retracts to preload, reverses the XY correction back to mapped XY, raises to Z120 and verifies the unloaded response. Then it continues to the next selected sensor. Confirm this sequence is mechanically appropriate and stop if the spring binds.
11. It saves the completed measurements and generates a plot per sensor. It returns to setup at the end of a normal run.

Start with **one sensor**, then test two consecutive selections to confirm transition/release logic before doing ALL. Five levels × 48 sensors means 240 recorded load/voltage points for a full stack, with additional force checks during approach and release. Plan sufficient operator time.

### 9.3 Individual sensor (mode 1)

This is a separate fixture mode; it does not traverse a 48-sensor map. The individual sensor is located relative to the nominal setup coordinates. Install the individual specimen using its correct physical alignment.

1. Select individual sensor mode and option 4.
2. Provide sample name in `sample_YYYY-MM-DD` format, e.g. `insoleA_2026-12-23`. Use a new name if a CSV or PNG already exists.
3. Confirm the unloaded approach (configured mapping/inspection Z).
4. Approach Z75.5, then preload at Z68. Confirm alignment and the same spring correction (X −2.5, Y +4.2).
5. The individual script records **six** load levels: Z68, 66, 64, 62, 60, 58. Three fresh ADC readings are averaged per level; provide measured voltage at each.
6. Confirm release back to preload, reversal of the spring correction, and return to setup. The output is a single CSV and load-vs-voltage PNG.

### 9.4 How loading is checked (and what the checks mean)

- Descent during measurement is split into increments of at most 1 mm (`MAX_LOADING_STEP_MM`). The software checks fresh readings at stopped positions, including during incremental approach and loading. It checks the estimated absolute force against the hard-coded 100 N limit and (for operator-reviewed calibration coefficients) the actual observed ADC range, with a small noise allowance.
- A force-range failure can occur well below 100 N if the saved calibration covered only a smaller load span. This is intentional; avoid extrapolating past measured data. Review actual range, sensor geometry and calibration. Do not disable the range check or increase the limit simply to continue.
- A warning about the fitted unloaded force not agreeing with zero is a diagnostic in the latest operator-reviewed version, not automatic permission to ignore a non-zero load. Physically confirm clearance, baseline stability and calibration quality; stop if necessary.
- Five or six Z levels are fixed displacement points, not exactly equidistant force points. The applied force reported for each level is the value used for sensor characterization.
- Never leave the machine unattended. The scale is unavailable under the impactor during ordinary measurement; the calibration must be trustworthy and the physical assembly must be appropriate for the intended loads.

---

## 10. Results, backups and interrupted tests

All output locations are relative to the directory containing the scripts.

| File/folder | Contents |
|---|---|
| `calibration_coefficients.py` | Current saved load-cell conversion, range metadata, R² and calibration timestamp. Written only when accepted by operator. |
| `measurement_results/*_calibration.csv` | Timestamped calibration reference masses, Z, ADC means, raw readings, noise, fitted values and errors (including return-zero diagnostic). |
| `measurement_results/*_calibration.png` | Calibration fit plot. |
| `measurement_results/*_previous_coefficients.py` | Backup of prior coefficient file, made when accepting a new calibration. |
| `sensor_coordinates.csv` | Current nominal unloaded XY map. |
| `sensor_coordinates_backup_*.csv` | Previous coordinate map backups made when starting NEW. |
| `measurement_results/<sample_YYYY-MM-DD>.csv` | Individual sensor recorded load/voltage points. |
| `measurement_results/<sample_YYYY-MM-DD>.png` | Individual sensor load versus voltage plot. |
| `sensor_stack_results/<sample>_<timestamp>/all_sensor_results.csv` | All captured stack load/voltage points for that run, including sensor IDs. |
| `sensor_stack_results/<sample>_<timestamp>/sensor_XX/sensor_XX.csv` and `.png` | Per-sensor data and load-vs-voltage plot. |
| `sensor_stack_results/<sample>_<timestamp>/sensor_coordinates.csv`, `calibration_coefficients.py`, `fixture_config.py`, `run_settings.txt` | Copies/record of mapping, calibration, configuration and chosen IDs/loading settings for that run. |

### Understanding columns

The measurement CSVs include sample name/time, measurement point, Z, three raw ADC readings and their corresponding gram estimates, average ADC, average grams, average newtons, the manually entered sensor output voltage, and corrected XY. Stack tests also identify the sensor ID and nominal mapped X/Y.

To analyze the response, plot **average_newtons** (x-axis) against **output_voltage** (y-axis). The supplied graphs use these values. Preserve the raw CSV data, not just the screenshots or plots.

### If a measurement stops partway through

1. Stop further motion and inspect the load state and physical position. The scripts intentionally do not automatically retract after an exception, because the release path may no longer be safe. A queued move could still complete; use the independent stop when necessary.
2. Safely unload and re-establish the printer reference/setup position as needed (Section 5). Do not pull a loaded attachment off or blindly jump the XY position.
3. Find the output already written. The stack script writes, flushes and syncs each completed load row; individual rows are flushed as recorded. Partial data can remain after a stop. A missing PNG does not necessarily mean the CSV was lost.
4. Determine the last **fully completed sensor** and inspect the partial sensor's rows. Preserve that run, record why it stopped, and repeat any incomplete sensor from a safe starting state in a new run. Use the remaining sensor IDs in a new option 4 run. Do not combine partial points as though they came from a single uninterrupted loading sequence without documenting the difference.
5. Retain the correct map, calibration, configuration copies and sample identification for traceability. If calibration/fixture geometry changed, the new results may not be directly comparable.

Back up the whole test project before replacing code. In particular, preserve the live `calibration_coefficients.py`, `sensor_coordinates.csv`, all backups, the results folders, and the exact scripts used. **Do not extract an older ZIP over the live map or accepted coefficients.**

---

## 11. Configuration and key positions

### 11.1 Settings in fixture_config.py

| Name | Value / purpose |
|---|---|
| `PRINTER_PORT` | COM9 on original laptop. |
| `ARDUINO_PORT` | COM8 on original laptop. |
| `BAUD_RATE` | 115200. |
| `X_MIN, X_MAX` | 0, 248 mm. |
| `Y_MIN, Y_MAX` | 0, 263 mm. |
| `MAX_FORCE_N` | 100 N, hard-coded apparatus maximum absolute load. Not a user prompt. |
| `START` | (130.5, 125.8, 120.0), nominal post-calibration position. |
| `MAPPING_Z` | Originally 78.0; recommended 85.0 (7 mm higher). |
| `NUDGE_X, NUDGE_Y` | −2.5 mm, +4.2 mm spring-straightening correction. |
| `CALIBRATION_CONTACT_Z` | 105.5 mm. |
| `CALIBRATION_Z` | (103.5, 101.0, 98.5, 96.0, 94.5) mm. |
| `MIN_R_SQUARED` | 0.90 in the threshold-update configuration. Historical target; the latest manual-review calibration code does not use it as a pass/fail gate. |
| `GRAVITY` | 9.81 m/s². |
| `POSITION_TOLERANCE_MM` | 0.05 mm reported position comparison tolerance; not evidence of physical positioning accuracy. |
| `MAX_LOADING_STEP_MM` | 1.0 mm for incrementally checked measurement descents. |

Some older settings such as `VALIDATION_Z` and `MAX_REL_ERROR` were used by previous calibration screening routines. They may still appear in the configuration file; the latest operator-reviewed fresh calibration no longer requires independent unloading-point entry or a hard residual cutoff.

### 11.2 Useful positions at a glance

| Function | Z (mm) | XY |
|---|---:|---|
| Observed full home | −4.0 | X0.5 Y−4.2 (firmware offset; not a work point) |
| Return/park/travel | 120.0 | X130.5 Y125.8 at setup; mapped XY for elevated travel |
| Mapping / inspection / hover | 85.0 recommended (formerly 78) | Nominal sensor center, before correction |
| Scale calibration contact | 105.5 | Nominal setup XY, then corrected X128.0 Y130.0 |
| Scale calibration points | 103.5, 101, 98.5, 96, 94.5 | Corrected setup XY |
| Stack contact approach | 76.5 | Nominal mapped XY |
| Stack preload + first recorded level | 69.0 | Apply −2.5/+4.2 correction after reaching preload |
| Stack remaining recorded levels | 67, 65, 63, 61 | Corrected mapped XY |
| Individual contact approach | 75.5 | Nominal setup XY |
| Individual preload + first level | 68.0 | Apply −2.5/+4.2 correction after reaching preload |
| Individual remaining levels | 66, 64, 62, 60, 58 | Corrected setup XY |

Do not use the same contact or load heights for calibration, individual testing and stack testing interchangeably. They were chosen for different fixture geometries. A change to the spring, impactor length, load cell, specimen thickness, plate or scale arrangement may require engineering review and new validated approach/loading heights. Increasing mapping height only changes the unloaded approach, not these load heights.

---

## 12. FAQ — expected problems and exact error messages

### Q: Python was not found; run without arguments to install from the Microsoft Store

Windows could not find Python on PATH or invoked an app execution alias. Use the installed interpreter explicitly on the original computer:

```powershell
& "$env:LOCALAPPDATA\Python\pythoncore-3.15-64\python.exe" master_control.py
```

If that executable is not present on another computer, locate the actual Python interpreter in VS Code or install/configure the required environment. Do not change printer settings to solve a Python PATH error.

### Q: can't open file ... [Errno 2] No such file or directory

The terminal is likely in the parent `vyper_characterization` folder, but the script is in its `python` subfolder. At a PowerShell prompt, use:

```powershell
cd "$HOME\Desktop\vyper_characterization\python"
Get-ChildItem *.py
```

Check exact filenames, including extension (downloaded filename may include `(1)` or `(3)`). Rename a downloaded replacement to the exact script name if required by master control, then run it.

### Q: The terminal only says "Choose an option:" — where do I run a command?

You are inside the master menu. Choose 6 to exit, then enter the command at the PowerShell prompt. Do not paste PowerShell or G-code into a menu choice.

### Q: PermissionError / Access is denied / cannot open COM8 or COM9

Close PlatformIO Serial Monitor, Arduino Serial Monitor, printer control/serial-console programs, other instances of the scripts and any stale serial connection. Check Windows Device Manager and USB cables. Update the port names in `fixture_config.py` if necessary. If reconnecting or powering off affects motion reference, re-establish it safely before moving.

### Q: Printer communication failed / no acknowledgement for M115

Verify printer power, correct USB-to-serial device/COM9 (or newly assigned port), cable and baud 115200. Confirm no other software controls the port. Retry the communication check only after verifying the physical state. Firmware output beginning with `FIRMWARE_NAME:Marlin...` and a final `ok` was normal on this machine.

### Q: HX711 reading missing, only blank lines, or "No valid HX711 reading"

Check ESP32 port and USB connection, whether correct firmware is running, stable power, HX711-to-ESP32 DOUT/SCK pins and common ground, load-cell/bridge connections and solder/crimp integrity. Inspect suspected damaged sensor wires or board; power off before adjusting connections. Startup text is allowed, but the script needs actual numeric readings. `test_loadcell.py` is a read-only communication helper. If ADC does not respond to known applied load, do not proceed; investigate wiring/mechanics and recalibrate after repair as appropriate.

### Q: "Calibration stopped: Expected (0.5, -4.2, 120.0), got (0.5, 0.0, 120.0)"

This was the Vyper's observed post-home Y clamp during the first lift. The revised `calibration_common.py` handles that particular change. The latest `position.py` also recognizes the known home offsets. Confirm you have the updated files (not the old ones) and the physical clearance before restarting. Do not increase the XY limits to include arbitrary negative travel.

### Q: "Unable to parse printer position ... Settings Stored ... ok"

The Vyper has sometimes emitted an injected settings-save acknowledgement, e.g. `line: 208 func: process_injected_command_P` and `echo:Settings Stored`, instead of an immediate XYZ response.

Use the latest `fixture_motion.py`. It waits for a genuine M114 X/Y/Z response and acknowledgement, ignores unrelated acknowledgements, and can retry the read-only position query once (not a motion command). A recovery may take roughly 45 seconds or more if a response was missed. It checks serial synchronization before the next move. If the error persists, stop, inspect current position/reference and troubleshoot communications. Do not blindly resend a movement.

### Q: "Current reported position outside return envelope" after homing

The earlier `position.py` did not accept X0.5 Y−4.2 Z−4.0 immediately after G28. Use the revised option 5 script with the ENTER/Y/Q prompt. With the apparatus and obstructions removed, verified full home and travel clear, option 5 → ENTER can lift to Z120 and return to setup. Do not run calibration just to move the printer.

### Q: I pushed the bed. The coordinates in the terminal still look correct!

A firmware position can remain unchanged when the real machine is moved externally. If only the Y bed moved and X/Z are physically trusted, use **option 5 → Y** after checking unload and clearance. If the reference is uncertain on any other axis, remove the apparatus, scale and obstructions and home the bare printer, then option 5 → ENTER. Verify the PEI and stack registration afterwards.

### Q: The printer was powered down or someone moved the printhead. Do I need a new force calibration?

Not just because printer coordinates were lost. Restore the physical reference safely (full home if uncertain), return to setup, reinstall the apparatus and confirm that the load response/physical mounting remains representative of the saved calibration. Recalibrate if the force-measurement relationship changed or is unreliable. Remap only if the XY reference no longer matches after restoring alignment.

### Q: All sensor coordinates are off by approximately the same amount

First inspect the PEI plate seating (all four corners), fixture position/orientation, and actual printer home reference. Restore the original physical reference, then inspect several well-separated sensors. If still wrong, remap (option 7 → NEW for a genuinely different reference). Do not try to fix global alignment by changing spring correction or rewriting the force calibration.

### Q: I typed "yes" and mapping immediately finished without lowering

Certain mapping prompts check uppercase `YES` exactly. Restart option 7, choose RESUME if the current map is empty/partial and the physical reference is unchanged, then type **YES** at the clearance prompt. If you selected NEW, check the automatically backed-up old CSV and the new map count before proceeding.

### Q: I accidentally hit R during mapping

R lifts to Z120 and returns to setup. It does not reset or delete mapped sensors. Wait for the movement to finish. If the descent is clear, press M to return to mapping height and continue.

### Q: "Save rejected: use M to return to Z78"

The saved XY must be captured at the configured mapping height. The old message may still say Z78. Press M (only when the descent is clear); it uses `MAPPING_Z`, which should be 85.0 if updated. Verify position, recenter and save again.

### Q: The impactor looks too close to the bed during mapping or verification

Increase `MAPPING_Z` from 78.0 to 85.0 in `fixture_config.py`, restart the script and verify unloaded clearance. The hover helper already defaults to at least Z85. The CSV normally remains valid because it stores XY only, but confirm that impactor alignment matches the mapped points at the new height.

### Q: "Corrected coordinates outside limits"

The mapped XY is nominal, but the loaded test adds −2.5 mm to X and +4.2 mm to Y. A nominal edge coordinate can therefore be within limits while its corrected target is outside. Check the actual sensor/fixture placement, physical travel margins, and necessity of the spring correction. If a change of fixture registration is needed, remap. Do not change the safe boundaries or bypass the error to force an outside move. An unloaded hover/inspection may still be possible at the nominal coordinates if the path is physically clear.

### Q: The spring is angled when it touches the scale/bed/sensor

This is why the programmed correction exists. Check that the assembly is mounted consistently, the spring has made appropriate light contact/preload, and the programmed −2.5/+4.2 mm move straightens the spring without translating the impactor off the intended contact. Calibration applies correction at Z105.5; stack and individual tests do it at preload. If it still leans or rubs, stop; examine geometry before changing the offset. Do not apply the correction while mapping.

### Q: R² exceeded 0.90 but the code rejected the calibration anyway

An earlier script included residual, independent unloading and zero-return screening in addition to R². The latest `calibration_common.py` and `force_checks.py` (from the manual-review update) no longer enforce those as automatic pass/fail criteria. Use the operator review version rather than the earlier screening version. If a raw CSV was saved, Section 6.6 explains review/recovery without motion. Review actual errors and zero drift—not R² alone—before accepting any result.

### Q: "Existing coefficients lack a recorded calibration range" / missing coefficients

An old or incomplete coefficient file may not contain the metadata needed by the revised measurement scripts. Run fresh valid calibration or use the CSV review/recovery procedure. Do not manually invent a calibration range, force conversion, or acceptance flag to bypass this.

### Q: "ADC ... outside observed calibration range" / estimated absolute force limit reached

Stop and inspect the actual load, spring, contact geometry, ADC readings, calibration span and intended test load. A run calibrated only to, for example, 4,940 g (~48.5 N) has a demonstrated reference span well below the 100 N apparatus ceiling. Do not assume loading up to 100 N is valid just because that ceiling is configured. Check for premature contact/overload and review/recalibrate the required safe range if appropriate. Do not bypass these checks.

### Q: Warning that fitted unloaded force does not agree with zero

Inspect whether the impactor is truly unloaded, whether the spring is binding, whether connections are stable, and whether the saved fit has a large intercept/zero-return discrepancy. A non-zero estimated mass can be calibration error even if physically unloaded. Verify against an independent reference before relying on the result; repeat calibration if needed. The latest script makes this fit/zero mismatch a warning, but real overload and ADC-range checks still apply.

### Q: Calibration graph is showing but the terminal is waiting

The calibration plot may block until you close its window. Review the graph and then close it to see `Save these calibration coefficients? [y/N]:`. Type y only if the curve is acceptable for the intended measurement. Otherwise N/ENTER preserves the prior coefficients.

### Q: Can I run option 4 after calibrating and mapping without repeating calibration?

Yes, if the current calibration remains valid for the unchanged load-cell setup, the printer is physically referenced and at setup, the scale is removed, and the mapped fixture is aligned. Verify an unloaded pass first and test a single sensor.

### Q: How do I change the number of loads or the Z load levels?

The individual geometry is set in `measure_weights.py` (FIRST_DESCENT, SECOND_DESCENT, NUMBER_OF_DESCENTS, Z_INCREMENT). The full stack geometry is set in `sensor_stack_test.py` (FIRST_DESCENT, SECOND_DESCENT, NUMBER_OF_LOAD_LEVELS, Z_INCREMENT). Calibration heights are in `fixture_config.py`. Some scripts enforce the intended number of levels. These are engineering settings, not routine operator settings: changes require review of fixture geometry, load range, clearance and safe release. Raising MAPPING_Z does not change them.

### Q: Does option 8 or hover change my calibration or map?

No. Both use existing XY data and visit unloaded coordinates. Option 8 asks for visual judgements; hover runs automatically through all 48 at a constant clearance height. Neither changes calibration, maps or measurement results. Use option 7 to modify the map and calibration options to change force coefficients.

---

## 13. File-by-file summary

All executable scripts, shared Python modules, calibration coefficients and the live CSV map should be in the same `python` folder. Launch the top-level entry points; shared helper modules are normally imported by those scripts.

| File | Purpose / when to use |
|---|---|
| `master_control.py` | Main program. Select individual/stack mode, communication checks, then start calibration, measurement, positioning, mapping or verification. |
| `fixture_config.py` | Shared configuration: COM ports, baud, travel limits, 100 N maximum, setup XYZ, mapping height, spring correction, calibration heights. Edit MAPPING_Z here for Z85; retain current coefficients/map. |
| `fixture_motion.py` | Shared printer serial/motion helper. G-code commands, synchronized M114 queries, verified absolute moves, acknowledgements, setup checks. Latest version handles injected firmware messages and read-only query retry. |
| `position.py` | Option 5. Return to setup or recover Y reference, with ENTER/Y/Q options. Handles observed full-home offsets. Does not calibrate. |
| `calibration.py` | Full-home calibration entry point (options 1/2); calls shared calibration code with homing enabled. |
| `calibration_from_setup.py` | Calibration entry point without homing, for a known setup position (option 3 or direct execution). |
| `calibration_common.py` | Shared load-cell calibration procedure, scale input, linear fitting, diagnostics, plot, operator-reviewed coefficient save and backup; standalone `--recover` reviews saved CSV without motion. |
| `calibration_coefficients.py` | Automatically generated live load-cell conversion/range/timestamp. Keep and back up; do not hand-edit or overwrite with an older example. |
| `force_checks.py` | Reads fresh HX711 values, loads saved calibration, converts raw readings, checks estimated absolute load and observed ADC range, and performs incrementally checked measurement descent. |
| `measure_weights.py` | Individual-sensor mode. Six measurement levels (including preload), reads three load-cell samples per level, manual voltage entry, CSV and plot. |
| `sensor_stack_test.py` | Full-stack mode. Selects mapped sensor IDs, checks corrected coordinates, loads and measures five levels per sensor, saves data/plots. Dry-run mode powers option 8. |
| `sensor_mapping.py` | Option 7. Manual keyboard jogging, 48-sensor mapping, incremental CSV save, resume/new map backup, coordinate undo. |
| `sensor_coordinates.csv` | Live 48-sensor nominal XY map. No Z or spring correction is stored. This must be the map generated using the actual fixture, not a sample map. |
| `verify_sensor_coordinates.py` | Standalone unloaded visual check; calls the same dry-run logic as option 8. |
| `hover_sensor_coordinates.py` | Standalone continuous visual sweep of all 48 sensors, constant Z85 or higher, pause at each sensor, then return to setup. Run after option 5 and exiting master control. |
| `sensor_voltage.py` | Manual voltage acquisition interface. Prompts sensor ID/load level and validates a numeric voltage value. Future automated voltage acquisition should be integrated here. |
| `test_loadcell.py` | Read-only ESP32/HX711 serial diagnostic; useful to inspect raw readings without initiating printer motions. |
| `README.md` | This operator handover guide. |

---

## 14. Handover checklist and maintaining the fixture

Before a new operator begins, confirm the following against the actual hardware and the current local project:

- [ ] The operator knows the difference between home, setup, mapping and load-cell calibration.
- [ ] The full-home procedure is demonstrated with the load-cell assembly and obstructions removed.
- [ ] The four corners of the magnetic PEI plate align and the original fixture orientation/registration is known. A labelled photo or physical reference marking is available.
- [ ] Sensor identification/numbering and the voltage channel mapping are known.
- [ ] The current live map contains 48 sensors and passes the unloaded inspection/hover check.
- [ ] Mapping clearance is set to Z85 (or a separately verified appropriate clearance); older labels may still display Z78.
- [ ] The current load-cell calibration CSV/plot, accepted coefficients and actual usable load range are identified; independent reference agreement is adequate for the intended test.
- [ ] The 100 N apparatus limit and lower sample/scale/component limits are understood; the hardware stop is accessible.
- [ ] The operator observes light contact, preload, and the −2.5/+4.2 mm spring correction, verifies central contact, and understands the release sequence.
- [ ] At least one loaded sensor and a two-sensor transition are supervised on the current geometry before running ALL.
- [ ] The operator knows how to stop safely, restore reference with option 5, resume a map, and locate partial results.
- [ ] The project, live coefficients, live coordinate map, scripts, and result files are backed up. Record any changes to hardware/configuration and maintain traceability.

### Useful documentation

The G-code definitions in Section 5 can be cross-checked against official Marlin documentation. This printer runs a 2021 Marlin-based firmware build; newer documentation describes general command semantics, not a guarantee that every optional feature is enabled on the Vyper:

- Homing (G28): https://marlinfw.org/docs/gcode/G028.html
- Linear movement (G0/G1): https://marlinfw.org/docs/gcode/G000-G001.html
- Position report (M114): https://marlinfw.org/docs/gcode/M114.html
- Wait for queued movements (M400): https://marlinfw.org/docs/gcode/M400.html
- Control shutdown and its limitations (M112): https://marlinfw.org/docs/gcode/M112.html

This README describes the supplied scripts and the operating history through December 23, 2026. The operator reported that the 48-point mapping and hover traversal completed successfully. The documentation does not independently certify the actual calibration accuracy, fixture load rating, specimen geometry, or the physical position of an individual sensor. Verify those items for each installed configuration and applicable test protocol.
