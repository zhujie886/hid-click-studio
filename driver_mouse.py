# -*- coding: utf-8 -*-
"""Driver-level mouse output adapters for Windows.

This module does not install a kernel driver. It only uses an already installed
Interception-compatible Python binding or interception.dll.
"""

from __future__ import annotations

import ctypes
import importlib
import importlib.util
import os
from pathlib import Path


class DriverMouseError(RuntimeError):
    pass


INTERCEPTION_MOUSE_LEFT_BUTTON_DOWN = 0x001
INTERCEPTION_MOUSE_LEFT_BUTTON_UP = 0x002
INTERCEPTION_MOUSE_RIGHT_BUTTON_DOWN = 0x004
INTERCEPTION_MOUSE_RIGHT_BUTTON_UP = 0x008
INTERCEPTION_MOUSE_MIDDLE_BUTTON_DOWN = 0x010
INTERCEPTION_MOUSE_MIDDLE_BUTTON_UP = 0x020
INTERCEPTION_MOUSE_WHEEL = 0x400
INTERCEPTION_MOUSE_MOVE_RELATIVE = 0x000
INTERCEPTION_MOUSE_DEVICE_START = 11
INTERCEPTION_MOUSE_DEVICE_END = 20


BUTTON_STATE_BITS = {
    "left": (INTERCEPTION_MOUSE_LEFT_BUTTON_DOWN, INTERCEPTION_MOUSE_LEFT_BUTTON_UP),
    "right": (INTERCEPTION_MOUSE_RIGHT_BUTTON_DOWN, INTERCEPTION_MOUSE_RIGHT_BUTTON_UP),
    "middle": (INTERCEPTION_MOUSE_MIDDLE_BUTTON_DOWN, INTERCEPTION_MOUSE_MIDDLE_BUTTON_UP),
}


class InterceptionMouseStroke(ctypes.Structure):
    _fields_ = [
        ("state", ctypes.c_ushort),
        ("flags", ctypes.c_ushort),
        ("rolling", ctypes.c_short),
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("information", ctypes.c_uint),
    ]


def clamp_short(value: int) -> int:
    return max(-32768, min(32767, int(value)))


def _script_dir() -> Path:
    return Path(__file__).resolve().parent


def _dll_candidates() -> list[Path]:
    paths: list[Path] = []
    env_path = os.environ.get("CLICKER_INTERCEPTION_DLL", "").strip()
    if env_path:
        paths.append(Path(env_path))
    paths.extend(
        [
            Path.cwd() / "interception.dll",
            _script_dir() / "interception.dll",
            Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "interception.dll",
            Path(os.environ.get("WINDIR", r"C:\Windows")) / "SysWOW64" / "interception.dll",
        ]
    )
    for item in os.environ.get("PATH", "").split(os.pathsep):
        if item.strip():
            paths.append(Path(item) / "interception.dll")

    seen: set[str] = set()
    unique: list[Path] = []
    for path in paths:
        key = str(path).lower()
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def _find_existing_dll() -> Path | None:
    for path in _dll_candidates():
        try:
            if path.exists():
                return path
        except OSError:
            continue
    return None


def driver_mouse_status() -> dict:
    python_binding = ""
    for name in ("interception", "pyinterception"):
        if importlib.util.find_spec(name) is not None:
            python_binding = name
            break
    dll_path = _find_existing_dll()
    available = bool(python_binding or dll_path)
    if python_binding:
        detail = f"Python 绑定 {python_binding}"
    elif dll_path:
        detail = f"DLL {dll_path}"
    else:
        detail = "未检测到 interception/pyinterception 绑定或 interception.dll"
    return {
        "available": available,
        "pythonBinding": python_binding,
        "dll": str(dll_path) if dll_path else "",
        "detail": detail,
    }


class PythonInterceptionAdapter:
    def __init__(self, module_name: str) -> None:
        self.module_name = module_name
        self.module = importlib.import_module(module_name)
        self.transport = f"python-{module_name}"
        self.ready = False

    def open(self) -> None:
        for name in ("auto_capture_devices", "capture_devices"):
            method = getattr(self.module, name, None)
            if callable(method):
                method()
                break
        self.ready = True

    def close(self) -> None:
        self.ready = False

    def send_button(self, button: str, is_down: bool) -> None:
        action = "down" if is_down else "up"
        candidates = [
            (f"{button}_{action}", (), {}),
            (f"mouse_{button}_{action}", (), {}),
            (f"{action}_{button}", (), {}),
            (f"mouse_{action}", (button,), {}),
            (f"mouse_{action}", (), {"button": button}),
            (action, (button,), {}),
            (action, (), {"button": button}),
        ]
        self._call_first(candidates, f"鼠标{button} {action}")

    def move_relative(self, dx: int, dy: int) -> None:
        candidates = [
            ("move_relative", (int(dx), int(dy)), {}),
            ("move_relative", (), {"x": int(dx), "y": int(dy)}),
            ("move", (int(dx), int(dy)), {}),
            ("move", (), {"x": int(dx), "y": int(dy)}),
        ]
        self._call_first(candidates, "相对移动")

    def wheel(self, delta: int) -> None:
        clicks = int(delta / 120) if abs(int(delta)) >= 120 else int(delta)
        scroll = getattr(self.module, "scroll", None)
        if callable(scroll):
            direction = "up" if int(delta) > 0 else "down"
            steps = max(1, abs(clicks))
            try:
                for _ in range(steps):
                    scroll(direction)
                return
            except TypeError:
                pass
            except Exception as exc:
                raise DriverMouseError(f"驱动级鼠标滚轮失败: {exc}") from exc
        candidates = [
            ("scroll", (clicks,), {}),
            ("scroll", (), {"clicks": clicks}),
            ("mouse_scroll", (clicks,), {}),
            ("mouse_scroll", (), {"clicks": clicks}),
            ("wheel", (int(delta),), {}),
            ("wheel", (), {"delta": int(delta)}),
        ]
        self._call_first(candidates, "滚轮")

    def _call_first(self, candidates: list[tuple[str, tuple, dict]], label: str) -> None:
        type_errors = []
        for name, args, kwargs in candidates:
            method = getattr(self.module, name, None)
            if not callable(method):
                continue
            try:
                method(*args, **kwargs)
                return
            except TypeError as exc:
                type_errors.append(f"{name}: {exc}")
            except Exception as exc:
                raise DriverMouseError(f"驱动级鼠标{label}失败: {exc}") from exc
        hint = "; ".join(type_errors[-2:]) if type_errors else "未找到兼容函数"
        raise DriverMouseError(f"当前 Python Interception 绑定不支持{label}: {hint}")


class InterceptionDllAdapter:
    def __init__(self, dll_path: Path | None = None) -> None:
        self.dll_path = dll_path
        self.dll = self._load_dll(dll_path)
        self.context: int | None = None
        self.device = INTERCEPTION_MOUSE_DEVICE_START
        self.transport = "interception-dll"
        if dll_path:
            self.transport = f"interception-dll:{dll_path.name}"
        self._configure_api()

    @staticmethod
    def _load_dll(dll_path: Path | None):
        try:
            if dll_path is not None:
                return ctypes.WinDLL(str(dll_path))
            return ctypes.WinDLL("interception.dll")
        except Exception as exc:
            raise DriverMouseError(f"无法加载 interception.dll: {exc}") from exc

    def _configure_api(self) -> None:
        self.dll.interception_create_context.argtypes = ()
        self.dll.interception_create_context.restype = ctypes.c_void_p
        self.dll.interception_destroy_context.argtypes = (ctypes.c_void_p,)
        self.dll.interception_destroy_context.restype = None
        self.dll.interception_is_mouse.argtypes = (ctypes.c_int,)
        self.dll.interception_is_mouse.restype = ctypes.c_int
        self.dll.interception_send.argtypes = (
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.POINTER(InterceptionMouseStroke),
            ctypes.c_uint,
        )
        self.dll.interception_send.restype = ctypes.c_int

    def open(self) -> None:
        if self.context:
            return
        context = self.dll.interception_create_context()
        if not context:
            raise DriverMouseError("Interception 驱动上下文创建失败；请确认驱动已安装并重启")
        self.context = context
        for device in range(INTERCEPTION_MOUSE_DEVICE_START, INTERCEPTION_MOUSE_DEVICE_END + 1):
            try:
                if self.dll.interception_is_mouse(device):
                    self.device = device
                    break
            except Exception:
                continue

    def close(self) -> None:
        if self.context:
            self.dll.interception_destroy_context(self.context)
            self.context = None

    def send_button(self, button: str, is_down: bool) -> None:
        down_bit, up_bit = BUTTON_STATE_BITS[button]
        self._send(InterceptionMouseStroke(down_bit if is_down else up_bit, 0, 0, 0, 0, 0))

    def move_relative(self, dx: int, dy: int) -> None:
        self._send(InterceptionMouseStroke(0, INTERCEPTION_MOUSE_MOVE_RELATIVE, 0, int(dx), int(dy), 0))

    def wheel(self, delta: int) -> None:
        self._send(InterceptionMouseStroke(INTERCEPTION_MOUSE_WHEEL, 0, clamp_short(delta), 0, 0, 0))

    def _send(self, stroke: InterceptionMouseStroke) -> None:
        if not self.context:
            self.open()
        sent = self.dll.interception_send(self.context, self.device, ctypes.byref(stroke), 1)
        if sent != 1:
            raise DriverMouseError("Interception 驱动发送失败；请确认驱动已安装、已重启，并以管理员身份运行")


class DriverMouseAdapter:
    def __init__(self) -> None:
        self.adapter = create_driver_mouse_adapter()

    @property
    def transport(self) -> str:
        return getattr(self.adapter, "transport", "driver")

    def open(self) -> None:
        self.adapter.open()

    def close(self) -> None:
        close = getattr(self.adapter, "close", None)
        if callable(close):
            close()

    def send_mouse(self, flags: int, data: int, button_flags: dict[str, tuple[int, int]]) -> None:
        known_flags = 0
        for button, (down_flag, up_flag) in button_flags.items():
            if flags & down_flag:
                self.adapter.send_button(button, True)
                known_flags |= down_flag
            if flags & up_flag:
                self.adapter.send_button(button, False)
                known_flags |= up_flag
        if flags & 0x0800:
            self.adapter.wheel(int(data))
            known_flags |= 0x0800
        unsupported = int(flags) & ~known_flags
        if unsupported:
            raise DriverMouseError(f"驱动级鼠标暂不支持鼠标标志 0x{unsupported:x}")

    def move_relative(self, dx: int, dy: int) -> None:
        self.adapter.move_relative(dx, dy)


def create_driver_mouse_adapter():
    errors: list[str] = []
    for name in ("interception", "pyinterception"):
        if importlib.util.find_spec(name) is None:
            continue
        try:
            return PythonInterceptionAdapter(name)
        except Exception as exc:
            errors.append(f"{name}: {exc}")

    dll_path = _find_existing_dll()
    if dll_path:
        try:
            return InterceptionDllAdapter(dll_path)
        except Exception as exc:
            errors.append(f"{dll_path}: {exc}")
    else:
        try:
            return InterceptionDllAdapter(None)
        except Exception as exc:
            errors.append(str(exc))

    detail = "; ".join(errors[-3:]) if errors else "未检测到驱动接口"
    raise DriverMouseError(
        "驱动级鼠标不可用：需要先安装 Interception 驱动，并安装 interception/pyinterception Python 绑定或放置 interception.dll。"
        f" 当前检测结果：{detail}"
    )
