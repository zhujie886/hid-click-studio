from __future__ import annotations

import sys
import threading
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import autoclicker  # noqa: E402
import glass_server  # noqa: E402


class AlwaysAliveThread:
    def __init__(self) -> None:
        self.join_timeout: float | None = None

    def is_alive(self) -> bool:
        return True

    def join(self, timeout: float | None = None) -> None:
        self.join_timeout = timeout


def visual_anchor() -> dict:
    return {"centerX": 10, "centerY": 10, "x": 0, "y": 0, "width": 12, "height": 12}


def test_invalid_click_config_does_not_mark_running() -> None:
    state = glass_server.APP_STATE
    state.click_thread = None
    state.click_stop.set()
    state.clicks = 9
    state.state = "Ready"
    state.message = "idle"
    original_payload = dict(state.last_click_payload)

    try:
        state.start_click({"mode": "single", "button": "bad-button"})
    except ValueError:
        pass
    else:
        raise AssertionError("invalid button should fail before starting")

    assert state.state == "Ready"
    assert state.message == "idle"
    assert state.last_click_payload == original_payload


def test_string_booleans_are_parsed_explicitly() -> None:
    state = glass_server.APP_STATE

    single = state.read_single_config({"fixed": "false", "button": "left"})
    assert single["fixed"] is False

    batch = state.read_visual_batch_config(
        {
            "scrollAfterItem": "false",
            "steps": [{"label": "target", "anchor": visual_anchor(), "button": "left"}],
        }
    )
    assert batch["scroll_after_item"] is False

    dynamic_play_moves = glass_server.parse_bool("false", "执行移动轨迹", True)
    assert dynamic_play_moves is False


def test_unstopped_click_thread_blocks_new_task() -> None:
    state = glass_server.APP_STATE
    fake_thread = AlwaysAliveThread()
    state.click_thread = fake_thread
    state.click_stop.clear()

    try:
        state.start_click({"mode": "single", "button": "left", "count": 1})
    except ValueError as exc:
        assert "仍在停止中" in str(exc)
    else:
        raise AssertionError("new task should wait until the previous task is stopped")

    assert fake_thread.join_timeout == 1.0
    assert state.click_stop.is_set()
    state.click_thread = None


def test_failed_hardware_config_falls_back_to_software() -> None:
    backend = autoclicker.MOUSE_BACKEND
    original_ensure = backend._ensure_open_locked

    def fail_open() -> None:
        backend.last_error = "simulated open failure"
        raise RuntimeError("simulated open failure")

    backend.configure("software")
    backend._ensure_open_locked = fail_open
    try:
        try:
            backend.configure("hardware", "COM_TEST", 115200, 0)
        except RuntimeError:
            pass
        else:
            raise AssertionError("hardware configure should fail in this test")

        status = backend.status()
        assert status["mode"] == "software"
        assert status["connected"] is False
        assert status["lastError"] == "simulated open failure"
    finally:
        backend._ensure_open_locked = original_ensure
        backend.configure("software")


def test_blank_hardware_port_reports_error() -> None:
    backend = autoclicker.MOUSE_BACKEND
    backend.configure("software")
    try:
        try:
            backend.configure("hardware", "", 115200, 0)
        except RuntimeError as exc:
            assert "COM 端口" in str(exc)
        else:
            raise AssertionError("hardware configure should require a COM port")

        status = backend.status()
        assert status["mode"] == "software"
        assert status["connected"] is False
        assert "COM 端口" in status["lastError"]
    finally:
        backend.configure("software")


def test_bluetooth_serial_port_is_rejected_before_open() -> None:
    backend = autoclicker.MOUSE_BACKEND
    original_detail = autoclicker.serial_port_detail
    original_ensure = backend._ensure_open_locked

    def bluetooth_detail(port: str) -> dict:
        return {"port": port, "kind": "bluetooth", "usable": False}

    def fail_if_opened() -> None:
        raise AssertionError("bluetooth port should be rejected before opening")

    autoclicker.serial_port_detail = bluetooth_detail
    backend._ensure_open_locked = fail_if_opened
    backend.configure("software")
    try:
        try:
            backend.configure("hardware", "COM3", 115200, 0)
        except RuntimeError as exc:
            assert "蓝牙串口" in str(exc)
            assert "USB HID" in str(exc)
        else:
            raise AssertionError("bluetooth serial port should not be accepted as HID hardware")

        status = backend.status()
        assert status["mode"] == "software"
        assert status["connected"] is False
        assert "蓝牙串口" in status["lastError"]
    finally:
        autoclicker.serial_port_detail = original_detail
        backend._ensure_open_locked = original_ensure
        backend.configure("software")


def test_driver_mode_uses_driver_adapter() -> None:
    backend = autoclicker.MOUSE_BACKEND
    original_factory = autoclicker.driver_mouse.create_driver_mouse_adapter

    class FakeDriverAdapter:
        transport = "fake-driver"

        def __init__(self) -> None:
            self.opened = False
            self.closed = False
            self.buttons: list[tuple[str, bool]] = []
            self.moves: list[tuple[int, int]] = []

        def open(self) -> None:
            self.opened = True

        def close(self) -> None:
            self.closed = True

        def send_button(self, button: str, is_down: bool) -> None:
            self.buttons.append((button, is_down))

        def move_relative(self, dx: int, dy: int) -> None:
            self.moves.append((dx, dy))

        def wheel(self, delta: int) -> None:
            self.moves.append((0, delta))

    fake_adapter = FakeDriverAdapter()
    autoclicker.driver_mouse.create_driver_mouse_adapter = lambda: fake_adapter
    backend.configure("software")
    try:
        status = backend.configure("driver")
        assert status["mode"] == "driver"
        assert status["connected"] is True
        assert status["protocolReady"] is True
        assert status["transport"] == "fake-driver"
        assert fake_adapter.opened is True

        backend.send_mouse(autoclicker.MOUSEEVENTF_LEFTDOWN)
        backend.send_mouse(autoclicker.MOUSEEVENTF_LEFTUP)
        backend.move_relative(7, -4)

        assert fake_adapter.buttons == [("left", True), ("left", False)]
        assert fake_adapter.moves == [(7, -4)]
    finally:
        autoclicker.driver_mouse.create_driver_mouse_adapter = original_factory
        backend.configure("software")


def test_stop_event_interrupts_key_hold_and_releases_key() -> None:
    original_send_key = autoclicker.send_key
    events: list[tuple[int, bool]] = []
    stop_event = threading.Event()
    stop_event.set()

    autoclicker.send_key = lambda vk_code, is_down: events.append((vk_code, is_down))
    try:
        start = time.perf_counter()
        autoclicker.send_key_click(65, 10_000, stop_event=stop_event)
        elapsed = time.perf_counter() - start

        assert elapsed < 0.5
        assert events == [(65, True), (65, False)]
    finally:
        autoclicker.send_key = original_send_key


def main() -> int:
    original_release = glass_server.core.safe_release_all_mouse_buttons
    glass_server.core.safe_release_all_mouse_buttons = lambda: None
    try:
        test_invalid_click_config_does_not_mark_running()
        test_string_booleans_are_parsed_explicitly()
        test_unstopped_click_thread_blocks_new_task()
        test_failed_hardware_config_falls_back_to_software()
        test_blank_hardware_port_reports_error()
        test_bluetooth_serial_port_is_rejected_before_open()
        test_driver_mode_uses_driver_adapter()
        test_stop_event_interrupts_key_hold_and_releases_key()
        print("HARDENING PASS")
        return 0
    finally:
        glass_server.core.safe_release_all_mouse_buttons = original_release
        glass_server.APP_STATE.close()


if __name__ == "__main__":
    raise SystemExit(main())
