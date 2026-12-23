"""Serial motion helpers. Reported coordinates are NOT physical feedback."""
import math
import re
import time
from fixture_config import START, POSITION_TOLERANCE_MM, in_xy

POSITION_QUERY_TIMEOUT = 45
POSITION_QUERY_ATTEMPTS = 2
ACK_RE = re.compile(r"^ok(?:\s|$)", re.IGNORECASE)
XYZ_RE = re.compile(
    r"^(?:ok\s+)?X:\s*(-?\d+(?:\.\d+)?)"
    r"\s+Y:\s*(-?\d+(?:\.\d+)?)"
    r"\s+Z:\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE
)


def _send(printer, cmd):
    print("Sending:", cmd)
    printer.write((cmd + "\n").encode())
    printer.flush()


def _read_line(printer):
    line = printer.readline().decode(errors="replace").strip()
    if line:
        print("Printer:", line)
        low = line.lower()
        if (low.startswith(("error", "!!", "resend:", "rs "))
                or "unknown command" in low or low.startswith("start")):
            raise RuntimeError("Printer error or reset: " + line)
    return line


def command(printer, cmd, timeout=60):
    # Motion/control commands are NEVER automatically resent.
    _send(printer, cmd)
    lines = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        line = _read_line(printer)
        if not line:
            continue
        lines.append(line)
        if ACK_RE.match(line):
            return "\n".join(lines)
    raise TimeoutError(f"No acknowledgement for {cmd}")


def _positions_match(a, b):
    return all(abs(x-y) <= POSITION_TOLERANCE_MM for x,y in zip(a,b))


def _fence_after_position_recovery(printer, expected):
    """Read-only M115 response boundary after an ambiguous M114 exchange.

    A retry may have queued a second coordinate report. Consume pending
    query replies before the next motion; do not accept a different position.
    M115 is supported by this Vyper (also used by master_control).
    """
    print("Confirming serial synchronization after position-query recovery...")
    _send(printer, "M115")
    deadline = time.monotonic() + 20
    firmware_seen = False
    while time.monotonic() < deadline:
        line = _read_line(printer)
        if not line:
            continue
        match = XYZ_RE.match(line)
        if match:
            other = tuple(map(float,match.groups()))
            if not _positions_match(other,expected):
                raise RuntimeError(f"Conflicting coordinate reports: {expected}, {other}. No further motion.")
        if "FIRMWARE_NAME:" in line.upper():
            firmware_seen = True
        if firmware_seen and ACK_RE.match(line):
            return
    raise TimeoutError("Could not confirm printer serial synchronization. No further motion.")


def position(printer):
    """Require a real XYZ report and its trailing acknowledgement.

    This Vyper may inject a settings-save message and an unrelated 'ok'
    after homing. Do not mistake that acknowledgement for the M114 reply.
    Only read-only position queries may be retried, and only if no
    coordinate report arrived. Never guess coordinates or retry a move.
    """
    recovered = False
    for attempt in range(POSITION_QUERY_ATTEMPTS):
        _send(printer, "M114")
        deadline = time.monotonic() + POSITION_QUERY_TIMEOUT
        coords = None
        while time.monotonic() < deadline:
            line = _read_line(printer)
            if not line:
                continue
            match = XYZ_RE.match(line)
            if match:
                report = tuple(map(float,match.groups()))
                if not all(math.isfinite(v) for v in report):
                    raise RuntimeError("Invalid coordinate report. No further motion.")
                if coords is not None and not _positions_match(coords,report):
                    raise RuntimeError(f"Conflicting coordinate reports: {coords}, {report}. No further motion.")
                coords = report
            if ACK_RE.match(line):
                # Also supports a combined "ok X:... Y:... Z:..." reply.
                if coords is not None:
                    if recovered:
                        _fence_after_position_recovery(printer,coords)
                    return coords
                if not recovered:
                    print("Ignoring unrelated acknowledgement; waiting for XYZ coordinates...")
                recovered = True
        if coords is not None:
            # A report without its acknowledgement is still ambiguous.
            raise TimeoutError("Received XYZ but no trailing acknowledgement. No further motion.")
        if attempt + 1 < POSITION_QUERY_ATTEMPTS:
            print("No XYZ response; retrying read-only M114 once (no motion).")
            recovered = True
    raise TimeoutError("No valid XYZ report after M114 retry. No further motion.")


def verify(printer, expected):
    p = position(printer)
    if not all(math.isfinite(v) for v in p) or any(abs(a-b) > POSITION_TOLERANCE_MM for a,b in zip(p, expected)):
        raise RuntimeError(f"Expected {expected}, got {p}. Inspect physical reference.")
    return p

def move(printer, x, y, z, speed):
    target = (x, y, z)
    if not all(math.isfinite(v) for v in target) or not in_xy(x,y) or not 0 <= z <= START[2]:
        raise ValueError(f"Target outside configured travel limits: {target}")
    old = position(printer)
    # Separate XY/Z motion, even for returns.
    changed = [abs(a-b) > POSITION_TOLERANCE_MM+1e-9 for a,b in zip(target, old)]
    # Do not command tiny nonmoving-axis differences within reported tolerance.
    if changed[2] and any(changed[:2]):
        raise RuntimeError(f"Combined XY/Z motion prohibited: {old} -> {target}")
    if any(changed):
        command(printer, "G90")
        axes = " ".join(f"{k}{v:.3f}" for k,v,c in zip("XYZ",target,changed) if c)
        command(printer, f"G1 {axes} F{speed}")
        command(printer, "M400", timeout=120)
    verify(printer, target)

def move_z(printer, z, speed=300):
    x,y,_ = position(printer)
    move(printer,x,y,z,speed)

def move_xy(printer, x, y, speed=1200):
    _,_,z = position(printer)
    move(printer,x,y,z,speed)

def require_setup(printer):
    command(printer,"G90")
    command(printer,"M400")
    verify(printer,START)
    print("Reported setup position verified; confirm physical reference separately.")

def confirm(prompt):
    if input(prompt + " Type YES to continue: ").strip().upper() != "YES":
        raise RuntimeError("Operator did not confirm. No further motion.")

def return_to_setup(printer):
    confirm("Confirm a vertical retract to Z120 and then XY return are physically clear.")
    move_z(printer,START[2])
    move_xy(printer,*START[:2])
    verify(printer,START)
