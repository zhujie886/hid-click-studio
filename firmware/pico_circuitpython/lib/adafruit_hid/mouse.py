class Mouse:
    LEFT_BUTTON = 1
    RIGHT_BUTTON = 2
    MIDDLE_BUTTON = 4

    def __init__(self, devices):
        self._mouse_device = None
        for device in devices:
            if getattr(device, "usage_page", None) == 0x1 and getattr(device, "usage", None) == 0x2:
                self._mouse_device = device
                break
        if self._mouse_device is None:
            raise RuntimeError("No USB HID mouse device")
        self._buttons = 0
        self._report = bytearray(4)

    @staticmethod
    def _limit(value):
        if value > 127:
            return 127
        if value < -127:
            return -127
        return int(value)

    @staticmethod
    def _to_byte(value):
        return int(value) & 0xFF

    def _send(self, x=0, y=0, wheel=0):
        self._report[0] = self._buttons
        self._report[1] = self._to_byte(self._limit(x))
        self._report[2] = self._to_byte(self._limit(y))
        self._report[3] = self._to_byte(self._limit(wheel))
        self._mouse_device.send_report(self._report)

    def press(self, buttons):
        self._buttons |= int(buttons)
        self._send()

    def release(self, buttons):
        self._buttons &= ~int(buttons)
        self._send()

    def click(self, buttons, duration=0):
        import time

        self.press(buttons)
        if duration:
            time.sleep(duration)
        self.release(buttons)

    def move(self, x=0, y=0, wheel=0):
        self._send(x, y, wheel)
