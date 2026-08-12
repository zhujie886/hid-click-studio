import sys
import time

import usb_hid
from adafruit_hid.mouse import Mouse


mouse = Mouse(usb_hid.devices)

BUTTONS = {
    "left": Mouse.LEFT_BUTTON,
    "l": Mouse.LEFT_BUTTON,
    "right": Mouse.RIGHT_BUTTON,
    "r": Mouse.RIGHT_BUTTON,
    "middle": Mouse.MIDDLE_BUTTON,
    "m": Mouse.MIDDLE_BUTTON,
}


def write_line(text):
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def parse_int(parts, index, default=0):
    try:
        return int(parts[index])
    except (IndexError, ValueError):
        return default


def chunk(value):
    if value > 127:
        return 127
    if value < -127:
        return -127
    return value


def move_chunked(dx, dy, wheel):
    while dx or dy or wheel:
        sx = chunk(dx)
        sy = chunk(dy)
        sw = chunk(wheel)
        mouse.move(x=sx, y=sy, wheel=sw)
        dx -= sx
        dy -= sy
        wheel -= sw
        time.sleep(0.001)


def handle_command(line):
    parts = line.strip().split()
    if not parts:
        return

    command = parts[0].upper()
    if command == "PING":
        write_line("OK HID_MOUSE 1")
        return

    if command == "BTN":
        button = BUTTONS.get(parts[1].lower() if len(parts) > 1 else "")
        if not button:
            write_line("ERR button")
            return
        if parse_int(parts, 2, 0):
            mouse.press(button)
        else:
            mouse.release(button)
        write_line("OK")
        return

    if command == "CLICK":
        button = BUTTONS.get(parts[1].lower() if len(parts) > 1 else "")
        if not button:
            write_line("ERR button")
            return
        hold_ms = max(0, parse_int(parts, 2, 20))
        mouse.press(button)
        if hold_ms:
            time.sleep(hold_ms / 1000)
        mouse.release(button)
        write_line("OK")
        return

    if command == "WHEEL":
        move_chunked(0, 0, parse_int(parts, 1, 0))
        write_line("OK")
        return

    if command == "MOVE":
        move_chunked(parse_int(parts, 1, 0), parse_int(parts, 2, 0), 0)
        write_line("OK")
        return

    write_line("ERR command")


while True:
    line = sys.stdin.readline()
    if line:
        handle_command(line)
    else:
        time.sleep(0.01)
