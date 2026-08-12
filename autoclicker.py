# -*- coding: utf-8 -*-
"""
Windows auto clicker and lightweight macro recorder.

This program intentionally uses only Python's standard library. It sends
mouse/keyboard events through the Windows API and provides a Tkinter UI.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass, asdict
import base64
import json
import os
from pathlib import Path
import queue
import random
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Iterable

import driver_mouse


if os.name != "nt":
    raise SystemExit("This auto clicker currently supports Windows only.")


user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)


INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800

SRCCOPY = 0x00CC0020
BI_RGB = 0
DIB_RGB_COLORS = 0
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

KEYEVENTF_KEYUP = 0x0002

WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14
HC_ACTION = 0

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MOUSEWHEEL = 0x020A
WM_MBUTTONDOWN = 0x0207
WM_MBUTTONUP = 0x0208
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105

VK_F6 = 0x75
VK_F7 = 0x76
VK_F8 = 0x77
VK_F10 = 0x79
VK_F11 = 0x7A

LLKHF_INJECTED = 0x10
LLMHF_INJECTED = 0x01

if ctypes.sizeof(ctypes.c_void_p) == 8:
    ULONG_PTR = ctypes.c_ulonglong
else:
    ULONG_PTR = ctypes.c_ulong


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class INPUTUNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", INPUTUNION)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", POINT),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class RGBQUAD(ctypes.Structure):
    _fields_ = [
        ("rgbBlue", wintypes.BYTE),
        ("rgbGreen", wintypes.BYTE),
        ("rgbRed", wintypes.BYTE),
        ("rgbReserved", wintypes.BYTE),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", RGBQUAD * 1)]


HOOKPROC = ctypes.WINFUNCTYPE(wintypes.LPARAM, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
user32.SetCursorPos.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = (ctypes.POINTER(POINT),)
user32.GetCursorPos.restype = wintypes.BOOL
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = wintypes.SHORT
user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
user32.GetSystemMetrics.restype = ctypes.c_int
user32.GetDC.argtypes = (wintypes.HWND,)
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = (wintypes.HWND, wintypes.HDC)
user32.ReleaseDC.restype = ctypes.c_int
user32.SetWindowsHookExW.argtypes = (
    ctypes.c_int,
    HOOKPROC,
    wintypes.HINSTANCE,
    wintypes.DWORD,
)
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.CallNextHookEx.argtypes = (wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.CallNextHookEx.restype = wintypes.LPARAM
user32.UnhookWindowsHookEx.argtypes = (wintypes.HHOOK,)
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
user32.UnregisterHotKey.restype = wintypes.BOOL
user32.GetMessageW.argtypes = (ctypes.POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT)
user32.GetMessageW.restype = wintypes.BOOL
user32.PeekMessageW.argtypes = (
    ctypes.POINTER(MSG),
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
    wintypes.UINT,
)
user32.PeekMessageW.restype = wintypes.BOOL
user32.TranslateMessage.argtypes = (ctypes.POINTER(MSG),)
user32.DispatchMessageW.argtypes = (ctypes.POINTER(MSG),)
user32.PostThreadMessageW.argtypes = (
    wintypes.DWORD,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
)
user32.PostThreadMessageW.restype = wintypes.BOOL
kernel32.GetCurrentThreadId.restype = wintypes.DWORD
kernel32.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
gdi32.CreateCompatibleDC.argtypes = (wintypes.HDC,)
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleBitmap.argtypes = (wintypes.HDC, ctypes.c_int, ctypes.c_int)
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = (wintypes.HDC, wintypes.HGDIOBJ)
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.BitBlt.argtypes = (
    wintypes.HDC,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HDC,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.DWORD,
)
gdi32.BitBlt.restype = wintypes.BOOL
gdi32.GetDIBits.argtypes = (
    wintypes.HDC,
    wintypes.HBITMAP,
    wintypes.UINT,
    wintypes.UINT,
    wintypes.LPVOID,
    ctypes.POINTER(BITMAPINFO),
    wintypes.UINT,
)
gdi32.GetDIBits.restype = ctypes.c_int
gdi32.DeleteObject.argtypes = (wintypes.HGDIOBJ,)
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.DeleteDC.argtypes = (wintypes.HDC,)
gdi32.DeleteDC.restype = wintypes.BOOL


BUTTON_FLAGS = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}

BUTTON_PROTOCOL_NAMES = {
    "left": "left",
    "right": "right",
    "middle": "middle",
}

BUTTON_LABELS = {
    "left": "左键",
    "right": "右键",
    "middle": "中键",
}

BUTTON_VALUES = {label: key for key, label in BUTTON_LABELS.items()}

COLORS = {
    "page": "#fff0f7",
    "page_2": "#ffe4f0",
    "glass": "#fff8fc",
    "glass_2": "#ffeef7",
    "line": "#f5b9d4",
    "accent": "#ff62ad",
    "accent_dark": "#cb2f7e",
    "accent_soft": "#ffd4e8",
    "danger": "#ef5d83",
    "danger_dark": "#c93865",
    "text": "#4a1730",
    "muted": "#8f5870",
    "white": "#ffffff",
}


def get_last_error_message() -> str:
    return f"WinError {ctypes.get_last_error()}"


def normalize_serial_port(port: str) -> str:
    text = str(port or "").strip()
    if os.name == "nt" and text.upper().startswith("COM") and not text.startswith("\\\\.\\"):
        return "\\\\.\\" + text
    return text


def canonical_serial_port(port: str) -> str:
    text = str(port or "").strip()
    if text.startswith("\\\\.\\"):
        return text
    upper = text.upper()
    if upper.startswith("COM"):
        digits = []
        for char in text[3:]:
            if not char.isdigit():
                break
            digits.append(char)
        if digits:
            return "COM" + "".join(digits)
    return text


def serial_port_sort_key(port: str) -> tuple[int, str]:
    upper = port.upper()
    if upper.startswith("COM") and upper[3:].isdigit():
        return int(upper[3:]), upper
    return 9999, upper


def list_serial_ports() -> list[str]:
    return [item["port"] for item in list_serial_port_details()]


def list_serial_port_details() -> list[dict]:
    ports: set[str] = set()
    details: dict[str, dict] = {}

    def remember(port: str, description: str = "", manufacturer: str = "", hwid: str = "") -> None:
        normalized = canonical_serial_port(port)
        if not normalized:
            return
        combined = f"{description} {manufacturer} {hwid}".lower()
        is_bluetooth = "bluetooth" in combined or "蓝牙" in combined or "bthenum" in combined
        ports.add(normalized)
        current = details.setdefault(
            normalized,
            {"port": normalized, "description": "", "manufacturer": "", "hwid": "", "kind": "", "usable": True},
        )
        if description and not current["description"]:
            current["description"] = description
        if manufacturer and not current["manufacturer"]:
            current["manufacturer"] = manufacturer
        if hwid and not current["hwid"]:
            current["hwid"] = hwid
        if is_bluetooth:
            current["kind"] = "bluetooth"
            current["usable"] = False
        elif not current["kind"]:
            current["kind"] = "serial"
            current["usable"] = True

    try:
        from serial.tools import list_ports

        for item in list_ports.comports():
            if item.device:
                remember(
                    item.device,
                    getattr(item, "description", "") or "",
                    getattr(item, "manufacturer", "") or "",
                    getattr(item, "hwid", "") or "",
                )
    except Exception:
        pass
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM") as key:
            index = 0
            while True:
                try:
                    _name, value, _kind = winreg.EnumValue(key, index)
                except OSError:
                    break
                if isinstance(value, str) and value.strip():
                    remember(value)
                index += 1
    except Exception:
        pass
    return [details[port] for port in sorted(ports, key=serial_port_sort_key)]


MOUSE_BACKEND_SETTINGS_PATH = Path(
    os.environ.get("CLICKER_MOUSE_SETTINGS", str(Path(__file__).resolve().with_name("mouse_backend_settings.json")))
)


def read_mouse_backend_settings() -> dict:
    try:
        payload = json.loads(MOUSE_BACKEND_SETTINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def write_mouse_backend_settings(settings: dict) -> None:
    try:
        MOUSE_BACKEND_SETTINGS_PATH.write_text(
            json.dumps(settings, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


def serial_port_detail(port: str) -> dict | None:
    target = canonical_serial_port(port)
    for item in list_serial_port_details():
        if item["port"] == target:
            return item
    return None


class SerialHidMouse:
    def __init__(self) -> None:
        settings = read_mouse_backend_settings()
        self.lock = threading.RLock()
        self.mode = str(os.environ.get("CLICKER_MOUSE_BACKEND", settings.get("mode", "software"))).strip().lower() or "software"
        if self.mode not in {"software", "driver", "hardware"}:
            self.mode = "software"
        self.port = canonical_serial_port(os.environ.get("CLICKER_HID_PORT", settings.get("port", "")))
        self.baud = self._read_int_env("CLICKER_HID_BAUD", self._read_int_setting(settings, "baud", 115200))
        self.reset_delay_ms = self._read_int_env(
            "CLICKER_HID_RESET_DELAY_MS",
            self._read_int_setting(settings, "resetDelayMs", 1200),
        )
        self.stream: object | None = None
        self.driver: driver_mouse.DriverMouseAdapter | None = None
        self.transport = "closed"
        self.protocol_ready = False
        self.last_response = ""
        self.last_error = ""

    @staticmethod
    def _read_int_env(name: str, default: int) -> int:
        try:
            return int(os.environ.get(name, str(default)).strip())
        except ValueError:
            return default

    @staticmethod
    def _read_int_setting(settings: dict, name: str, default: int) -> int:
        try:
            return int(str(settings.get(name, default)).strip())
        except (TypeError, ValueError):
            return default

    @property
    def enabled(self) -> bool:
        return self.mode in {"driver", "hardware"}

    @property
    def driver_enabled(self) -> bool:
        return self.mode == "driver"

    @property
    def hardware_enabled(self) -> bool:
        return self.mode == "hardware"

    def status(self) -> dict:
        with self.lock:
            driver_status = driver_mouse.driver_mouse_status()
            if self.hardware_enabled:
                connected = self.stream is not None
                transport = self.transport if connected else "closed"
                mouse_signal = "usb-hid-via-microcontroller"
            elif self.driver_enabled:
                connected = self.driver is not None and self.protocol_ready
                transport = self.transport if connected else "closed"
                mouse_signal = "windows-driver-interception"
            else:
                connected = False
                transport = "closed"
                mouse_signal = "windows-sendinput"
            return {
                "mode": self.mode if self.mode in {"software", "driver", "hardware"} else "software",
                "port": self.port,
                "baud": self.baud,
                "resetDelayMs": self.reset_delay_ms,
                "connected": connected,
                "transport": transport,
                "protocolReady": self.protocol_ready,
                "lastResponse": self.last_response,
                "mouseSignal": mouse_signal,
                "lastError": self.last_error,
                "driverAvailable": driver_status["available"],
                "driverDetail": driver_status["detail"],
            }

    def configure(self, mode: str, port: str = "", baud: int = 115200, reset_delay_ms: int = 1200) -> dict:
        selected_mode = str(mode or "software").strip().lower()
        if selected_mode not in {"software", "driver", "hardware"}:
            raise ValueError("鼠标输出模式必须是 software、driver 或 hardware")
        with self.lock:
            self._close_locked()
            self.mode = selected_mode
            self.port = canonical_serial_port(port)
            self.baud = int(baud)
            self.reset_delay_ms = max(0, int(reset_delay_ms))
            self.protocol_ready = False
            self.last_response = ""
            self.last_error = ""
            if self.driver_enabled:
                try:
                    self._ensure_driver_locked()
                except Exception:
                    self.mode = "software"
                    if not self.last_error:
                        self.last_error = "驱动级鼠标启用失败"
                    self._close_locked()
                    self._save_settings_locked()
                    raise
            elif self.hardware_enabled:
                try:
                    self._validate_hardware_port_locked()
                    self._ensure_open_locked()
                    self._ping_locked(require_response=self._can_read_response_locked())
                except Exception:
                    self.mode = "software"
                    if not self.last_error:
                        self.last_error = "硬件鼠标启用失败"
                    self._close_locked()
                    self._save_settings_locked()
                    raise
            self._save_settings_locked()
        return self.status()

    def _validate_hardware_port_locked(self) -> None:
        detail = serial_port_detail(self.port)
        if detail and detail.get("kind") == "bluetooth":
            self.last_error = (
                f"{self.port} 是蓝牙串口，不是 USB HID 硬件鼠标端口；"
                "请插入已烧录固件的 Arduino Leonardo/Pro Micro/Pico 后刷新端口"
            )
            raise RuntimeError(self.last_error)

    def test(self) -> dict:
        with self.lock:
            if not self.enabled:
                self.last_error = "当前是软件模式，请先启用驱动级鼠标或硬件鼠标"
                raise RuntimeError(self.last_error)
            if self.driver_enabled:
                self._ensure_driver_locked()
            else:
                self._ensure_open_locked()
                self._ping_locked(require_response=self._can_read_response_locked())
                self._write_line_locked("MOVE 1 0")
                self._write_line_locked("MOVE -1 0")
        return self.status()

    def close(self) -> None:
        with self.lock:
            self._close_locked()

    def send_mouse(self, flags: int, data: int = 0) -> None:
        if self.driver_enabled:
            with self.lock:
                self._ensure_driver_locked()
                if self.driver is None:
                    self.last_error = "驱动级鼠标未连接"
                    raise RuntimeError(self.last_error)
                self.driver.send_mouse(flags, data, BUTTON_FLAGS)
                self.last_error = ""
            return

        commands: list[str] = []
        known_flags = 0
        for button, (down_flag, up_flag) in BUTTON_FLAGS.items():
            protocol_button = BUTTON_PROTOCOL_NAMES[button]
            if flags & down_flag:
                commands.append(f"BTN {protocol_button} 1")
                known_flags |= down_flag
            if flags & up_flag:
                commands.append(f"BTN {protocol_button} 0")
                known_flags |= up_flag
        if flags & MOUSEEVENTF_WHEEL:
            commands.append(f"WHEEL {int(data)}")
            known_flags |= MOUSEEVENTF_WHEEL

        unsupported = int(flags) & ~known_flags
        if unsupported:
            raise RuntimeError(f"硬件鼠标暂不支持鼠标标志 0x{unsupported:x}")

        with self.lock:
            self._ensure_open_locked()
            for command in commands:
                self._write_line_locked(command)

    def move_relative(self, dx: int, dy: int) -> None:
        if self.driver_enabled:
            with self.lock:
                self._ensure_driver_locked()
                if self.driver is None:
                    self.last_error = "驱动级鼠标未连接"
                    raise RuntimeError(self.last_error)
                self.driver.move_relative(int(dx), int(dy))
                self.last_error = ""
            return

        with self.lock:
            self._ensure_open_locked()
            self._write_line_locked(f"MOVE {int(dx)} {int(dy)}")

    def _ensure_driver_locked(self) -> None:
        if not self.driver_enabled:
            self.last_error = "驱动级鼠标未启用"
            raise RuntimeError(self.last_error)
        if self.driver is not None and self.protocol_ready:
            return
        adapter: driver_mouse.DriverMouseAdapter | None = None
        try:
            adapter = driver_mouse.DriverMouseAdapter()
            adapter.open()
            self.driver = adapter
            self.transport = adapter.transport
            self.protocol_ready = True
            self.last_response = driver_mouse.driver_mouse_status()["detail"]
            self.last_error = ""
        except Exception as exc:
            if adapter is not None:
                try:
                    adapter.close()
                except Exception:
                    pass
            self.driver = None
            self.transport = "closed"
            self.protocol_ready = False
            self.last_error = str(exc)
            raise RuntimeError(f"无法启用驱动级鼠标: {exc}") from exc

    def _ensure_open_locked(self) -> None:
        if not self.hardware_enabled:
            self.last_error = "硬件鼠标未启用"
            raise RuntimeError(self.last_error)
        if not self.port:
            self.last_error = "请先填写硬件鼠标的 COM 端口"
            raise RuntimeError(self.last_error)
        if self.stream is not None:
            return
        try:
            try:
                import serial
            except Exception:
                serial = None
            if serial is not None:
                self.stream = serial.Serial(self.port, baudrate=self.baud, timeout=0.15, write_timeout=1)
                self.transport = "pyserial"
            else:
                self.stream = open(normalize_serial_port(self.port), "wb", buffering=0)
                self.transport = "win32-file"
            if self.reset_delay_ms > 0:
                time.sleep(self.reset_delay_ms / 1000)
            reset_input = getattr(self.stream, "reset_input_buffer", None)
            if reset_input:
                reset_input()
            self.last_error = ""
        except Exception as exc:
            self.stream = None
            self.transport = "closed"
            self.protocol_ready = False
            self.last_error = str(exc)
            raise RuntimeError(f"无法打开硬件鼠标串口 {self.port}: {exc}") from exc

    def _can_read_response_locked(self) -> bool:
        return self.transport == "pyserial" and self.stream is not None and hasattr(self.stream, "readline")

    def _read_line_locked(self, timeout: float) -> str | None:
        if not self._can_read_response_locked():
            return None
        stream = self.stream
        previous_timeout = getattr(stream, "timeout", None)
        try:
            try:
                setattr(stream, "timeout", max(0.05, timeout))
            except Exception:
                pass
            raw = stream.readline()
        finally:
            try:
                setattr(stream, "timeout", previous_timeout)
            except Exception:
                pass
        if not raw:
            return ""
        if isinstance(raw, bytes):
            return raw.decode("utf-8", errors="replace").strip()
        return str(raw).strip()

    def _read_response_locked(self, timeout: float = 1.2) -> str | None:
        if not self._can_read_response_locked():
            return None
        deadline = time.perf_counter() + max(0.05, timeout)
        while time.perf_counter() < deadline:
            line = self._read_line_locked(min(0.2, max(0.05, deadline - time.perf_counter())))
            if line is None:
                return None
            if line:
                return line
        return ""

    def _ping_locked(self, require_response: bool = True) -> None:
        self.protocol_ready = False
        self.last_response = ""
        attempts = 3 if require_response else 1
        for attempt in range(attempts):
            self._write_line_locked("PING")
            response = self._read_response_locked()
            if response is None:
                self.last_response = "串口已打开，当前通道无法读取固件回应"
                self.protocol_ready = False
                return
            if response:
                self.last_response = response
                if response.startswith("OK HID_MOUSE") or response == "OK":
                    self.protocol_ready = True
                    self.last_error = ""
                    return
                if response.startswith("ERR"):
                    self.last_error = f"硬件鼠标固件返回错误: {response}"
                    raise RuntimeError(self.last_error)
            if attempt + 1 < attempts:
                time.sleep(0.35)
        self.last_error = "串口已打开，但没有收到 HID 固件回应；请确认 COM 口、波特率和固件"
        raise RuntimeError(self.last_error)

    def _write_line_locked(self, command: str) -> None:
        if self.stream is None:
            self.last_error = "硬件鼠标串口未连接"
            raise RuntimeError(self.last_error)
        try:
            self.stream.write((command.strip() + "\n").encode("ascii"))
            flush = getattr(self.stream, "flush", None)
            if flush:
                flush()
            self.last_error = ""
        except Exception as exc:
            self.last_error = str(exc)
            self._close_locked()
            raise RuntimeError(f"硬件鼠标写入失败: {exc}") from exc

    def _close_locked(self) -> None:
        if self.stream is not None:
            try:
                self.stream.close()
            finally:
                self.stream = None
        if self.driver is not None:
            try:
                self.driver.close()
            finally:
                self.driver = None
        self.transport = "closed"
        self.protocol_ready = False

    def _save_settings_locked(self) -> None:
        write_mouse_backend_settings(
            {
                "mode": self.mode if self.mode in {"software", "driver", "hardware"} else "software",
                "port": self.port,
                "baud": self.baud,
                "resetDelayMs": self.reset_delay_ms,
            }
        )


MOUSE_BACKEND = SerialHidMouse()


def mouse_backend_status() -> dict:
    return MOUSE_BACKEND.status()


def configure_mouse_backend(mode: str, port: str = "", baud: int = 115200, reset_delay_ms: int = 1200) -> dict:
    return MOUSE_BACKEND.configure(mode, port, baud, reset_delay_ms)


def test_mouse_backend() -> dict:
    status = MOUSE_BACKEND.test()
    mode_label = "驱动级鼠标" if MOUSE_BACKEND.driver_enabled else "USB HID 鼠标"
    start_x, start_y = get_cursor_pos()
    for dx, dy in ((16, 0), (-16, 0), (0, 16), (0, -16)):
        MOUSE_BACKEND.move_relative(dx, dy)
        time.sleep(0.04)
        current_x, current_y = get_cursor_pos()
        if (current_x, current_y) != (start_x, start_y):
            set_cursor_pos_hardware(start_x, start_y)
            status = MOUSE_BACKEND.status()
            status["verifiedMotion"] = True
            status["verifiedMessage"] = f"{mode_label}位移已验证"
            return status
    raise RuntimeError(f"{mode_label}已启用，但没有检测到鼠标位移")


def close_mouse_backend() -> None:
    MOUSE_BACKEND.close()


def get_cursor_pos() -> tuple[int, int]:
    point = POINT()
    if not user32.GetCursorPos(ctypes.byref(point)):
        raise OSError(get_last_error_message())
    return int(point.x), int(point.y)


def set_cursor_pos_software(x: int, y: int) -> None:
    if not user32.SetCursorPos(int(x), int(y)):
        raise OSError(get_last_error_message())


def set_cursor_pos_hardware(x: int, y: int) -> None:
    target_x = int(x)
    target_y = int(y)
    max_step = max(1, MOUSE_BACKEND._read_int_env("CLICKER_HID_MOVE_STEP", 120))
    max_iterations = max(1, MOUSE_BACKEND._read_int_env("CLICKER_HID_MOVE_ITERATIONS", 300))

    last_position: tuple[int, int] | None = None
    stalled = 0
    for _ in range(max_iterations):
        current_x, current_y = get_cursor_pos()
        dx = target_x - current_x
        dy = target_y - current_y
        if dx == 0 and dy == 0:
            return

        step_x = max(-max_step, min(max_step, dx))
        step_y = max(-max_step, min(max_step, dy))
        if step_x == 0 and dx != 0:
            step_x = 1 if dx > 0 else -1
        if step_y == 0 and dy != 0:
            step_y = 1 if dy > 0 else -1

        MOUSE_BACKEND.move_relative(step_x, step_y)
        time.sleep(0.006)

        new_position = get_cursor_pos()
        if new_position == last_position:
            stalled += 1
            if stalled >= 8:
                break
        else:
            stalled = 0
            last_position = new_position

    current_x, current_y = get_cursor_pos()
    if current_x != target_x or current_y != target_y:
        mode_label = "驱动级鼠标" if MOUSE_BACKEND.driver_enabled else "硬件鼠标"
        raise RuntimeError(f"{mode_label}未能移动到目标坐标：当前 {current_x},{current_y}，目标 {target_x},{target_y}")


def set_cursor_pos(x: int, y: int) -> None:
    if MOUSE_BACKEND.enabled:
        set_cursor_pos_hardware(x, y)
    else:
        set_cursor_pos_software(x, y)


def get_virtual_screen_rect() -> tuple[int, int, int, int]:
    return (
        int(user32.GetSystemMetrics(SM_XVIRTUALSCREEN)),
        int(user32.GetSystemMetrics(SM_YVIRTUALSCREEN)),
        int(user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)),
        int(user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)),
    )


def capture_screen_pixels(x: int | None = None, y: int | None = None, width: int | None = None, height: int | None = None) -> dict:
    screen_x, screen_y, screen_width, screen_height = get_virtual_screen_rect()
    if x is None:
        x = screen_x
    if y is None:
        y = screen_y
    if width is None:
        width = screen_width
    if height is None:
        height = screen_height

    x = max(screen_x, int(x))
    y = max(screen_y, int(y))
    width = max(1, min(int(width), screen_x + screen_width - x))
    height = max(1, min(int(height), screen_y + screen_height - y))

    screen_dc = user32.GetDC(None)
    if not screen_dc:
        raise OSError(get_last_error_message())
    mem_dc = gdi32.CreateCompatibleDC(screen_dc)
    if not mem_dc:
        user32.ReleaseDC(None, screen_dc)
        raise OSError(get_last_error_message())
    bitmap = gdi32.CreateCompatibleBitmap(screen_dc, width, height)
    if not bitmap:
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(None, screen_dc)
        raise OSError(get_last_error_message())

    old_bitmap = gdi32.SelectObject(mem_dc, bitmap)
    try:
        if not gdi32.BitBlt(mem_dc, 0, 0, width, height, screen_dc, x, y, SRCCOPY):
            raise OSError(get_last_error_message())

        info = BITMAPINFO()
        info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        info.bmiHeader.biWidth = width
        info.bmiHeader.biHeight = -height
        info.bmiHeader.biPlanes = 1
        info.bmiHeader.biBitCount = 32
        info.bmiHeader.biCompression = BI_RGB
        raw = (ctypes.c_ubyte * (width * height * 4))()
        if gdi32.GetDIBits(mem_dc, bitmap, 0, height, raw, ctypes.byref(info), DIB_RGB_COLORS) == 0:
            raise OSError(get_last_error_message())

        pixels = bytearray(width * height * 3)
        for index in range(width * height):
            source = index * 4
            target = index * 3
            pixels[target] = raw[source + 2]
            pixels[target + 1] = raw[source + 1]
            pixels[target + 2] = raw[source]

        return {"x": x, "y": y, "width": width, "height": height, "pixels": bytes(pixels)}
    finally:
        if old_bitmap:
            gdi32.SelectObject(mem_dc, old_bitmap)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(None, screen_dc)


def rgb_to_bmp_bytes(width: int, height: int, pixels: bytes) -> bytes:
    row_size = ((width * 3 + 3) // 4) * 4
    pixel_size = row_size * height
    header_size = 14 + 40
    file_size = header_size + pixel_size
    header = bytearray()
    header.extend(b"BM")
    header.extend(file_size.to_bytes(4, "little"))
    header.extend((0).to_bytes(4, "little"))
    header.extend(header_size.to_bytes(4, "little"))
    header.extend((40).to_bytes(4, "little"))
    header.extend(width.to_bytes(4, "little", signed=True))
    header.extend(height.to_bytes(4, "little", signed=True))
    header.extend((1).to_bytes(2, "little"))
    header.extend((24).to_bytes(2, "little"))
    header.extend((0).to_bytes(4, "little"))
    header.extend(pixel_size.to_bytes(4, "little"))
    header.extend((0).to_bytes(4, "little"))
    header.extend((0).to_bytes(4, "little"))
    header.extend((0).to_bytes(4, "little"))
    header.extend((0).to_bytes(4, "little"))

    body = bytearray(pixel_size)
    for row in range(height):
        source_row = height - 1 - row
        for col in range(width):
            source = (source_row * width + col) * 3
            target = row * row_size + col * 3
            body[target] = pixels[source + 2]
            body[target + 1] = pixels[source + 1]
            body[target + 2] = pixels[source]
    return bytes(header + body)


def rgb_to_bmp_data_url(width: int, height: int, pixels: bytes) -> str:
    data = base64.b64encode(rgb_to_bmp_bytes(width, height, pixels)).decode("ascii")
    return f"data:image/bmp;base64,{data}"


def send_mouse_software(flags: int, data: int = 0) -> None:
    event = INPUT(
        type=INPUT_MOUSE,
        union=INPUTUNION(
            mi=MOUSEINPUT(
                dx=0,
                dy=0,
                mouseData=int(data),
                dwFlags=int(flags),
                time=0,
                dwExtraInfo=0,
            )
        ),
    )
    sent = user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT))
    if sent != 1:
        raise OSError(get_last_error_message())


def send_mouse(flags: int, data: int = 0) -> None:
    if MOUSE_BACKEND.enabled:
        MOUSE_BACKEND.send_mouse(flags, data)
    else:
        send_mouse_software(flags, data)


def send_key(vk_code: int, is_down: bool) -> None:
    event = INPUT(
        type=INPUT_KEYBOARD,
        union=INPUTUNION(
            ki=KEYBDINPUT(
                wVk=int(vk_code),
                wScan=0,
                dwFlags=0 if is_down else KEYEVENTF_KEYUP,
                time=0,
                dwExtraInfo=0,
            )
        ),
    )
    sent = user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT))
    if sent != 1:
        raise OSError(get_last_error_message())


def send_key_click(vk_code: int, hold_ms: int, stop_event: threading.Event | None = None) -> None:
    send_key(vk_code, True)
    try:
        if hold_ms > 0:
            if stop_event is None:
                time.sleep(hold_ms / 1000)
            else:
                sleep_until_stop(stop_event, hold_ms / 1000)
    finally:
        send_key(vk_code, False)


def send_button(button: str, is_down: bool) -> None:
    down_flag, up_flag = BUTTON_FLAGS[button]
    send_mouse(down_flag if is_down else up_flag)


def release_all_mouse_buttons() -> None:
    for button in BUTTON_FLAGS:
        send_button(button, False)


def safe_release_all_mouse_buttons() -> None:
    try:
        release_all_mouse_buttons()
    except Exception:
        pass


def send_click(button: str, hold_ms: int, stop_event: threading.Event | None = None) -> None:
    send_button(button, True)
    try:
        if hold_ms > 0:
            if stop_event is None:
                time.sleep(hold_ms / 1000)
            else:
                sleep_until_stop(stop_event, hold_ms / 1000)
    finally:
        send_button(button, False)


def run_at_position(x: int, y: int, action: Callable[[], None], restore_cursor: bool = True) -> None:
    restore_position: tuple[int, int] | None = None
    if restore_cursor:
        restore_position = get_cursor_pos()
    try:
        set_cursor_pos(x, y)
        action()
    finally:
        if restore_position is not None:
            set_cursor_pos(*restore_position)


def send_button_at(button: str, is_down: bool, x: int, y: int, restore_cursor: bool = True) -> None:
    run_at_position(x, y, lambda: send_button(button, is_down), restore_cursor)


def send_click_at(
    button: str,
    hold_ms: int,
    x: int,
    y: int,
    restore_cursor: bool = True,
    stop_event: threading.Event | None = None,
) -> None:
    run_at_position(x, y, lambda: send_click(button, hold_ms, stop_event), restore_cursor)


def send_wheel_at(delta: int, x: int, y: int, restore_cursor: bool = True) -> None:
    run_at_position(x, y, lambda: send_mouse(MOUSEEVENTF_WHEEL, delta), restore_cursor)


def sleep_until_stop(stop_event: threading.Event, seconds: float) -> bool:
    end_time = time.perf_counter() + max(0.0, seconds)
    while not stop_event.is_set():
        remaining = end_time - time.perf_counter()
        if remaining <= 0:
            return True
        stop_event.wait(min(remaining, 0.05))
    return False


def signed_word(value: int) -> int:
    value &= 0xFFFF
    return value - 0x10000 if value & 0x8000 else value


@dataclass
class ClickStep:
    x: int
    y: int
    button: str = "left"
    interval_ms: int = 100
    hold_ms: int = 20
    repeats: int = 1
    jitter_px: int = 0


class GlobalHotkeys:
    def __init__(self, callback: Callable[[str], None], status_callback: Callable[[str], None]):
        self.callback = callback
        self.status_callback = status_callback
        self.running = threading.Event()
        self.thread_id = 0
        self.thread: threading.Thread | None = None
        self.last_hotkey_at: dict[str, float] = {}
        self.hotkeys = {
            1: ("toggle_clicker", VK_F6),
            2: ("play_macro", VK_F7),
            3: ("toggle_record", VK_F8),
            4: ("stop_all", VK_F10),
            5: ("capture_position", VK_F11),
        }

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self.running.set()
        self.thread = threading.Thread(target=self._run, name="global-hotkeys", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.running.clear()
        if self.thread_id:
            user32.PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1)

    def _run(self) -> None:
        self.thread_id = int(kernel32.GetCurrentThreadId())
        registered: list[int] = []
        for hotkey_id, (_, vk_code) in self.hotkeys.items():
            if user32.RegisterHotKey(None, hotkey_id, 0, vk_code):
                registered.append(hotkey_id)
            else:
                self.status_callback(f"热键 F{vk_code - 0x6F} 注册失败，可能已被其他程序占用")

        msg = MSG()
        while self.running.is_set():
            result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if not result:
                break
            if msg.message == WM_HOTKEY:
                name, vk_code = self.hotkeys.get(int(msg.wParam), ("", 0))
                if name and self._accept_hotkey(name):
                    self.callback(name)
                    self._wait_for_release(vk_code)
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        for hotkey_id in registered:
            user32.UnregisterHotKey(None, hotkey_id)

    def _accept_hotkey(self, name: str) -> bool:
        now = time.perf_counter()
        debounce = 0.08 if name == "stop_all" else 0.9
        previous = self.last_hotkey_at.get(name, 0.0)
        if now - previous < debounce:
            return False
        self.last_hotkey_at[name] = now
        return True

    def _wait_for_release(self, vk_code: int) -> None:
        if vk_code <= 0:
            return
        deadline = time.perf_counter() + 1.2
        while self.running.is_set() and time.perf_counter() < deadline:
            if not (user32.GetAsyncKeyState(vk_code) & 0x8000):
                break
            time.sleep(0.02)


class MacroRecorder:
    def __init__(self, on_event: Callable[[int], None], status_callback: Callable[[str], None]):
        self.on_event = on_event
        self.status_callback = status_callback
        self.events: list[dict] = []
        self.lock = threading.Lock()
        self.running = threading.Event()
        self.thread: threading.Thread | None = None
        self.mouse_hook = None
        self.keyboard_hook = None
        self.mouse_proc = None
        self.keyboard_proc = None
        self.start_time = 0.0
        self.last_move_time = 0.0
        self.last_move_pos: tuple[int, int] | None = None

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        with self.lock:
            self.events = []
        self.running.set()
        self.start_time = time.perf_counter()
        self.last_move_time = 0.0
        self.last_move_pos = None
        self.thread = threading.Thread(target=self._run, name="macro-recorder", daemon=True)
        self.thread.start()

    def stop(self) -> list[dict]:
        self.running.clear()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1)
        with self.lock:
            return list(self.events)

    def get_events(self) -> list[dict]:
        with self.lock:
            return list(self.events)

    def set_events(self, events: Iterable[dict]) -> None:
        with self.lock:
            self.events = list(events)
        self.on_event(len(self.events))

    def clear(self) -> None:
        self.set_events([])

    def _add_event(self, event: dict) -> None:
        with self.lock:
            self.events.append(event)
            count = len(self.events)
        self.on_event(count)

    def _timestamp(self) -> float:
        return round(time.perf_counter() - self.start_time, 4)

    def _run(self) -> None:
        module = kernel32.GetModuleHandleW(None)

        def mouse_callback(code, wparam, lparam):
            if code == HC_ACTION and self.running.is_set():
                info = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                message = int(wparam)
                if not (info.flags & LLMHF_INJECTED):
                    self._handle_mouse(message, info)
            return user32.CallNextHookEx(self.mouse_hook, code, wparam, lparam)

        def keyboard_callback(code, wparam, lparam):
            if code == HC_ACTION and self.running.is_set():
                info = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                message = int(wparam)
                if not (info.flags & LLKHF_INJECTED):
                    self._handle_keyboard(message, info)
            return user32.CallNextHookEx(self.keyboard_hook, code, wparam, lparam)

        self.mouse_proc = HOOKPROC(mouse_callback)
        self.keyboard_proc = HOOKPROC(keyboard_callback)
        self.mouse_hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self.mouse_proc, module, 0)
        self.keyboard_hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self.keyboard_proc, module, 0)

        if not self.mouse_hook or not self.keyboard_hook:
            self.status_callback(f"宏录制钩子启动失败：{get_last_error_message()}")
            self.running.clear()

        msg = MSG()
        while self.running.is_set():
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            time.sleep(0.01)

        if self.mouse_hook:
            user32.UnhookWindowsHookEx(self.mouse_hook)
            self.mouse_hook = None
        if self.keyboard_hook:
            user32.UnhookWindowsHookEx(self.keyboard_hook)
            self.keyboard_hook = None

    def _handle_mouse(self, message: int, info: MSLLHOOKSTRUCT) -> None:
        x, y = int(info.pt.x), int(info.pt.y)
        timestamp = self._timestamp()

        if message == WM_MOUSEMOVE:
            now = time.perf_counter()
            if self.last_move_pos is not None:
                dx = abs(x - self.last_move_pos[0])
                dy = abs(y - self.last_move_pos[1])
                if (dx + dy) < 6 or (now - self.last_move_time) < 0.03:
                    return
            self.last_move_time = now
            self.last_move_pos = (x, y)
            self._add_event({"t": timestamp, "kind": "mouse_move", "x": x, "y": y})
            return

        mapping = {
            WM_LBUTTONDOWN: ("mouse_down", "left"),
            WM_LBUTTONUP: ("mouse_up", "left"),
            WM_RBUTTONDOWN: ("mouse_down", "right"),
            WM_RBUTTONUP: ("mouse_up", "right"),
            WM_MBUTTONDOWN: ("mouse_down", "middle"),
            WM_MBUTTONUP: ("mouse_up", "middle"),
        }
        if message in mapping:
            kind, button = mapping[message]
            self._add_event({"t": timestamp, "kind": kind, "button": button, "x": x, "y": y})
        elif message == WM_MOUSEWHEEL:
            delta = signed_word(int(info.mouseData) >> 16)
            self._add_event({"t": timestamp, "kind": "wheel", "delta": delta, "x": x, "y": y})

    def _handle_keyboard(self, message: int, info: KBDLLHOOKSTRUCT) -> None:
        vk_code = int(info.vkCode)
        if vk_code in {VK_F6, VK_F7, VK_F8, VK_F10, VK_F11}:
            return
        if message in {WM_KEYDOWN, WM_SYSKEYDOWN}:
            self._add_event({"t": self._timestamp(), "kind": "key_down", "vk": vk_code})
        elif message in {WM_KEYUP, WM_SYSKEYUP}:
            self._add_event({"t": self._timestamp(), "kind": "key_up", "vk": vk_code})


class AutoClickerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("粉色玻璃连点器 / 鼠标宏")
        self.root.geometry("960x680")
        self.root.minsize(860, 600)
        self.root.configure(bg=COLORS["page"])
        self._apply_window_effects()

        self.ui_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.click_stop_event = threading.Event()
        self.macro_stop_event = threading.Event()
        self.click_thread: threading.Thread | None = None
        self.macro_thread: threading.Thread | None = None
        self.click_running = False
        self.macro_playing = False

        self.recorder = MacroRecorder(
            on_event=lambda count: self.ui_queue.put(("macro_count", count)),
            status_callback=lambda text: self.ui_queue.put(("status", text)),
        )
        self.hotkeys = GlobalHotkeys(
            callback=lambda name: self.ui_queue.put(("hotkey", name)),
            status_callback=lambda text: self.ui_queue.put(("status", text)),
        )

        self._build_vars()
        self._configure_style()
        self._build_ui()
        self.hotkeys.start()
        self._poll_queue()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _apply_window_effects(self) -> None:
        try:
            self.root.attributes("-alpha", 0.985)
        except tk.TclError:
            pass

        try:
            self.root.update_idletasks()
            dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
            hwnd = wintypes.HWND(self.root.winfo_id())
            backdrop = ctypes.c_int(3)
            dwmapi.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(backdrop), ctypes.sizeof(backdrop))
        except Exception:
            pass

    def _configure_style(self) -> None:
        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")

        base_font = ("Microsoft YaHei UI", 10)
        title_font = ("Microsoft YaHei UI", 18, "bold")
        section_font = ("Microsoft YaHei UI", 10, "bold")
        button_font = ("Microsoft YaHei UI", 10, "bold")

        style.configure(".", font=base_font, foreground=COLORS["text"])
        style.configure("TFrame", background=COLORS["glass"])
        style.configure("Page.TFrame", background=COLORS["page"])
        style.configure("Header.TFrame", background=COLORS["page"])
        style.configure("Status.TFrame", background=COLORS["glass_2"])

        style.configure("TLabel", background=COLORS["glass"], foreground=COLORS["text"])
        style.configure("Title.TLabel", background=COLORS["page"], foreground=COLORS["accent_dark"], font=title_font)
        style.configure("Subtle.TLabel", background=COLORS["page"], foreground=COLORS["muted"])
        style.configure(
            "Pill.TLabel",
            background=COLORS["accent_soft"],
            foreground=COLORS["accent_dark"],
            padding=(12, 5),
            font=section_font,
        )
        style.configure("Status.TLabel", background=COLORS["glass_2"], foreground=COLORS["muted"])

        style.configure(
            "Glass.TLabelframe",
            background=COLORS["glass"],
            bordercolor=COLORS["white"],
            lightcolor=COLORS["white"],
            darkcolor=COLORS["line"],
            relief="solid",
            borderwidth=1,
        )
        style.configure(
            "Glass.TLabelframe.Label",
            background=COLORS["glass"],
            foreground=COLORS["accent_dark"],
            font=section_font,
        )

        style.configure("TNotebook", background=COLORS["page"], borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background=COLORS["accent_soft"],
            foreground=COLORS["accent_dark"],
            padding=(18, 8),
            borderwidth=0,
            font=section_font,
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", COLORS["glass"]), ("active", "#ffe8f3")],
            foreground=[("selected", COLORS["accent_dark"]), ("active", COLORS["accent_dark"])],
        )

        style.configure(
            "TButton",
            background=COLORS["glass_2"],
            foreground=COLORS["accent_dark"],
            bordercolor=COLORS["line"],
            focusthickness=0,
            padding=(10, 6),
        )
        style.map(
            "TButton",
            background=[("active", COLORS["accent_soft"]), ("pressed", "#ffc0de")],
            foreground=[("active", COLORS["accent_dark"])],
        )
        style.configure(
            "Pink.TButton",
            background=COLORS["accent"],
            foreground=COLORS["white"],
            bordercolor=COLORS["accent"],
            padding=(12, 7),
            font=button_font,
        )
        style.map(
            "Pink.TButton",
            background=[("active", "#ff7dbc"), ("pressed", COLORS["accent_dark"])],
            foreground=[("active", COLORS["white"]), ("pressed", COLORS["white"])],
        )
        style.configure(
            "Danger.TButton",
            background=COLORS["danger"],
            foreground=COLORS["white"],
            bordercolor=COLORS["danger"],
            padding=(12, 7),
            font=button_font,
        )
        style.map(
            "Danger.TButton",
            background=[("active", "#f27999"), ("pressed", COLORS["danger_dark"])],
            foreground=[("active", COLORS["white"]), ("pressed", COLORS["white"])],
        )

        style.configure(
            "TEntry",
            fieldbackground=COLORS["white"],
            foreground=COLORS["text"],
            bordercolor=COLORS["line"],
            lightcolor=COLORS["white"],
            darkcolor=COLORS["line"],
            insertcolor=COLORS["accent_dark"],
            padding=4,
        )
        style.configure(
            "TCombobox",
            fieldbackground=COLORS["white"],
            foreground=COLORS["text"],
            background=COLORS["white"],
            bordercolor=COLORS["line"],
            arrowcolor=COLORS["accent_dark"],
            padding=4,
        )
        style.map("TCombobox", fieldbackground=[("readonly", COLORS["white"])])

        style.configure("TCheckbutton", background=COLORS["glass"], foreground=COLORS["text"])
        style.map(
            "TCheckbutton",
            background=[("active", COLORS["glass"])],
            foreground=[("active", COLORS["accent_dark"])],
        )
        style.configure("TSeparator", background=COLORS["line"])

        style.configure(
            "Treeview",
            background=COLORS["white"],
            fieldbackground=COLORS["white"],
            foreground=COLORS["text"],
            bordercolor=COLORS["line"],
            rowheight=28,
        )
        style.configure(
            "Treeview.Heading",
            background=COLORS["accent_soft"],
            foreground=COLORS["accent_dark"],
            font=section_font,
            relief="flat",
        )
        style.map(
            "Treeview",
            background=[("selected", COLORS["accent"])],
            foreground=[("selected", COLORS["white"])],
        )

    def _build_vars(self) -> None:
        self.button_var = tk.StringVar(value="左键")
        self.interval_var = tk.StringVar(value="100")
        self.hold_var = tk.StringVar(value="20")
        self.count_var = tk.StringVar(value="0")
        self.start_delay_var = tk.StringVar(value="1000")
        self.fixed_pos_var = tk.BooleanVar(value=False)
        self.x_var = tk.StringVar(value="0")
        self.y_var = tk.StringVar(value="0")
        self.jitter_var = tk.StringVar(value="0")

        self.use_sequence_var = tk.BooleanVar(value=False)
        self.sequence_cycles_var = tk.StringVar(value="0")
        self.step_button_var = tk.StringVar(value="左键")
        self.step_interval_var = tk.StringVar(value="100")
        self.step_hold_var = tk.StringVar(value="20")
        self.step_repeats_var = tk.StringVar(value="1")
        self.step_jitter_var = tk.StringVar(value="0")

        self.macro_loop_var = tk.StringVar(value="1")
        self.macro_speed_var = tk.StringVar(value="1.0")
        self.play_moves_var = tk.BooleanVar(value=True)

        self.status_var = tk.StringVar(value="F6 开始/停止连点，F8 录制/停止宏，F7 回放宏，F10 全部停止")
        self.click_state_var = tk.StringVar(value="未运行")
        self.macro_count_var = tk.StringVar(value="0 个事件")

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        header = ttk.Frame(self.root, style="Header.TFrame", padding=(18, 14, 18, 6))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="粉色玻璃连点器", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(header, textvariable=self.click_state_var, style="Pill.TLabel").grid(row=0, column=1, sticky="e")
        ttk.Label(
            header,
            text="Auto Clicker / Macro Recorder",
            style="Subtle.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        notebook = ttk.Notebook(self.root)
        notebook.grid(row=1, column=0, sticky="nsew", padx=14, pady=10)

        click_tab = ttk.Frame(notebook, padding=14, style="Page.TFrame")
        macro_tab = ttk.Frame(notebook, padding=14, style="Page.TFrame")
        notebook.add(click_tab, text="连点")
        notebook.add(macro_tab, text="宏")

        self._build_click_tab(click_tab)
        self._build_macro_tab(macro_tab)

        status_frame = ttk.Frame(self.root, style="Status.TFrame", padding=(14, 8))
        status_frame.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 10))
        status_frame.columnconfigure(0, weight=1)
        status = ttk.Label(status_frame, textvariable=self.status_var, anchor="w", style="Status.TLabel")
        status.grid(row=0, column=0, sticky="ew")

    def _build_click_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=0)
        parent.columnconfigure(1, weight=1)
        parent.rowconfigure(0, weight=1)

        settings = ttk.LabelFrame(parent, text="基础点击", padding=14, style="Glass.TLabelframe")
        settings.grid(row=0, column=0, sticky="nsw", padx=(0, 10))

        row = 0
        self._label(settings, "按钮", row, 0)
        ttk.Combobox(
            settings,
            textvariable=self.button_var,
            values=list(BUTTON_VALUES.keys()),
            state="readonly",
            width=10,
        ).grid(row=row, column=1, sticky="ew", pady=4)

        row += 1
        self._label(settings, "间隔 ms", row, 0)
        ttk.Entry(settings, textvariable=self.interval_var, width=12).grid(row=row, column=1, sticky="ew", pady=4)

        row += 1
        self._label(settings, "按住 ms", row, 0)
        ttk.Entry(settings, textvariable=self.hold_var, width=12).grid(row=row, column=1, sticky="ew", pady=4)

        row += 1
        self._label(settings, "次数 0=无限", row, 0)
        ttk.Entry(settings, textvariable=self.count_var, width=12).grid(row=row, column=1, sticky="ew", pady=4)

        row += 1
        self._label(settings, "启动延迟 ms", row, 0)
        ttk.Entry(settings, textvariable=self.start_delay_var, width=12).grid(row=row, column=1, sticky="ew", pady=4)

        row += 1
        self._label(settings, "随机抖动 px", row, 0)
        ttk.Entry(settings, textvariable=self.jitter_var, width=12).grid(row=row, column=1, sticky="ew", pady=4)

        row += 1
        ttk.Checkbutton(settings, text="固定坐标", variable=self.fixed_pos_var).grid(
            row=row, column=0, columnspan=2, sticky="w", pady=(8, 4)
        )

        row += 1
        coord_frame = ttk.Frame(settings)
        coord_frame.grid(row=row, column=0, columnspan=2, sticky="ew", pady=4)
        coord_frame.columnconfigure(1, weight=1)
        coord_frame.columnconfigure(3, weight=1)
        ttk.Label(coord_frame, text="X").grid(row=0, column=0, padx=(0, 4))
        ttk.Entry(coord_frame, textvariable=self.x_var, width=7).grid(row=0, column=1, sticky="ew")
        ttk.Label(coord_frame, text="Y").grid(row=0, column=2, padx=(8, 4))
        ttk.Entry(coord_frame, textvariable=self.y_var, width=7).grid(row=0, column=3, sticky="ew")

        row += 1
        ttk.Button(settings, text="取当前坐标", command=self.capture_position).grid(
            row=row, column=0, columnspan=2, sticky="ew", pady=(4, 10)
        )

        row += 1
        ttk.Checkbutton(settings, text="使用多点序列", variable=self.use_sequence_var).grid(
            row=row, column=0, columnspan=2, sticky="w", pady=(4, 4)
        )

        row += 1
        self._label(settings, "序列循环 0=无限", row, 0)
        ttk.Entry(settings, textvariable=self.sequence_cycles_var, width=12).grid(
            row=row, column=1, sticky="ew", pady=4
        )

        row += 1
        ttk.Separator(settings).grid(row=row, column=0, columnspan=2, sticky="ew", pady=12)

        row += 1
        ttk.Label(settings, textvariable=self.click_state_var).grid(row=row, column=0, columnspan=2, sticky="ew")

        row += 1
        controls = ttk.Frame(settings)
        controls.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        controls.columnconfigure(0, weight=1)
        controls.columnconfigure(1, weight=1)
        ttk.Button(controls, text="开始 F6", command=self.toggle_clicking, style="Pink.TButton").grid(
            row=0, column=0, sticky="ew", padx=(0, 4)
        )
        ttk.Button(controls, text="停止 F10", command=self.stop_all, style="Danger.TButton").grid(
            row=0, column=1, sticky="ew", padx=(4, 0)
        )

        sequence = ttk.LabelFrame(parent, text="多点序列", padding=14, style="Glass.TLabelframe")
        sequence.grid(row=0, column=1, sticky="nsew")
        sequence.columnconfigure(0, weight=1)
        sequence.rowconfigure(1, weight=1)

        form = ttk.Frame(sequence)
        form.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        for col in range(10):
            form.columnconfigure(col, weight=1 if col in {1, 3, 5, 7, 9} else 0)

        ttk.Label(form, text="按钮").grid(row=0, column=0, sticky="w", padx=(0, 4))
        ttk.Combobox(
            form,
            textvariable=self.step_button_var,
            values=list(BUTTON_VALUES.keys()),
            state="readonly",
            width=7,
        ).grid(row=0, column=1, sticky="ew", padx=(0, 8))
        ttk.Label(form, text="间隔").grid(row=0, column=2, sticky="w", padx=(0, 4))
        ttk.Entry(form, textvariable=self.step_interval_var, width=7).grid(row=0, column=3, sticky="ew", padx=(0, 8))
        ttk.Label(form, text="按住").grid(row=0, column=4, sticky="w", padx=(0, 4))
        ttk.Entry(form, textvariable=self.step_hold_var, width=7).grid(row=0, column=5, sticky="ew", padx=(0, 8))
        ttk.Label(form, text="重复").grid(row=0, column=6, sticky="w", padx=(0, 4))
        ttk.Entry(form, textvariable=self.step_repeats_var, width=7).grid(row=0, column=7, sticky="ew", padx=(0, 8))
        ttk.Label(form, text="抖动").grid(row=0, column=8, sticky="w", padx=(0, 4))
        ttk.Entry(form, textvariable=self.step_jitter_var, width=7).grid(row=0, column=9, sticky="ew")

        columns = ("x", "y", "button", "interval", "hold", "repeats", "jitter")
        self.sequence_tree = ttk.Treeview(sequence, columns=columns, show="headings", height=12)
        headings = {
            "x": "X",
            "y": "Y",
            "button": "按钮",
            "interval": "间隔 ms",
            "hold": "按住 ms",
            "repeats": "重复",
            "jitter": "抖动 px",
        }
        widths = {"x": 80, "y": 80, "button": 70, "interval": 90, "hold": 90, "repeats": 70, "jitter": 80}
        for col in columns:
            self.sequence_tree.heading(col, text=headings[col])
            self.sequence_tree.column(col, width=widths[col], anchor="center")
        self.sequence_tree.grid(row=1, column=0, sticky="nsew")

        scroll = ttk.Scrollbar(sequence, orient="vertical", command=self.sequence_tree.yview)
        self.sequence_tree.configure(yscrollcommand=scroll.set)
        scroll.grid(row=1, column=1, sticky="ns")

        buttons = ttk.Frame(sequence)
        buttons.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        for col in range(5):
            buttons.columnconfigure(col, weight=1)
        ttk.Button(buttons, text="添加当前点", command=self.add_current_step, style="Pink.TButton").grid(
            row=0, column=0, sticky="ew", padx=(0, 4)
        )
        ttk.Button(buttons, text="添加坐标点", command=self.add_fixed_step).grid(
            row=0, column=1, sticky="ew", padx=4
        )
        ttk.Button(buttons, text="更新选中", command=self.update_selected_step).grid(
            row=0, column=2, sticky="ew", padx=4
        )
        ttk.Button(buttons, text="删除选中", command=self.delete_selected_steps).grid(
            row=0, column=3, sticky="ew", padx=4
        )
        ttk.Button(buttons, text="清空", command=self.clear_steps, style="Danger.TButton").grid(
            row=0, column=4, sticky="ew", padx=(4, 0)
        )

    def _build_macro_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        top = ttk.LabelFrame(parent, text="宏控制", padding=14, style="Glass.TLabelframe")
        top.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        for col in range(8):
            top.columnconfigure(col, weight=1 if col in {1, 3, 5, 7} else 0)

        ttk.Label(top, text="循环 0=无限").grid(row=0, column=0, sticky="w", padx=(0, 4))
        ttk.Entry(top, textvariable=self.macro_loop_var, width=8).grid(row=0, column=1, sticky="ew", padx=(0, 12))
        ttk.Label(top, text="速度").grid(row=0, column=2, sticky="w", padx=(0, 4))
        ttk.Entry(top, textvariable=self.macro_speed_var, width=8).grid(row=0, column=3, sticky="ew", padx=(0, 12))
        ttk.Checkbutton(top, text="回放移动路径", variable=self.play_moves_var).grid(
            row=0, column=4, sticky="w", padx=(0, 12)
        )
        ttk.Label(top, textvariable=self.macro_count_var).grid(row=0, column=5, sticky="w")

        buttons = ttk.Frame(top)
        buttons.grid(row=1, column=0, columnspan=8, sticky="ew", pady=(10, 0))
        for col in range(6):
            buttons.columnconfigure(col, weight=1)
        ttk.Button(buttons, text="录制/停止 F8", command=self.toggle_recording, style="Pink.TButton").grid(
            row=0, column=0, sticky="ew", padx=(0, 4)
        )
        ttk.Button(buttons, text="回放 F7", command=self.play_macro, style="Pink.TButton").grid(
            row=0, column=1, sticky="ew", padx=4
        )
        ttk.Button(buttons, text="停止 F10", command=self.stop_all, style="Danger.TButton").grid(
            row=0, column=2, sticky="ew", padx=4
        )
        ttk.Button(buttons, text="保存", command=self.save_macro).grid(row=0, column=3, sticky="ew", padx=4)
        ttk.Button(buttons, text="加载", command=self.load_macro).grid(row=0, column=4, sticky="ew", padx=4)
        ttk.Button(buttons, text="清空", command=self.clear_macro, style="Danger.TButton").grid(
            row=0, column=5, sticky="ew", padx=(4, 0)
        )

        table_frame = ttk.LabelFrame(parent, text="事件", padding=14, style="Glass.TLabelframe")
        table_frame.grid(row=1, column=0, sticky="nsew")
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)

        columns = ("time", "kind", "detail")
        self.macro_tree = ttk.Treeview(table_frame, columns=columns, show="headings")
        self.macro_tree.heading("time", text="时间 s")
        self.macro_tree.heading("kind", text="类型")
        self.macro_tree.heading("detail", text="内容")
        self.macro_tree.column("time", width=90, anchor="center")
        self.macro_tree.column("kind", width=120, anchor="center")
        self.macro_tree.column("detail", width=560, anchor="w")
        self.macro_tree.grid(row=0, column=0, sticky="nsew")

        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.macro_tree.yview)
        self.macro_tree.configure(yscrollcommand=scroll.set)
        scroll.grid(row=0, column=1, sticky="ns")

    @staticmethod
    def _label(parent: ttk.Frame, text: str, row: int, col: int) -> None:
        ttk.Label(parent, text=text).grid(row=row, column=col, sticky="w", padx=(0, 8), pady=4)

    def _poll_queue(self) -> None:
        while True:
            try:
                kind, payload = self.ui_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "status":
                self.set_status(str(payload))
            elif kind == "hotkey":
                self._handle_hotkey(str(payload))
            elif kind == "macro_count":
                self.macro_count_var.set(f"{payload} 个事件")
                self.refresh_macro_table(limit=400)
            elif kind == "click_done":
                self.click_state_var.set(str(payload))
            elif kind == "click_finished":
                self.click_running = False
                self.click_state_var.set(str(payload))
            elif kind == "macro_finished":
                self.macro_playing = False
                self.set_status(str(payload))
        self.root.after(100, self._poll_queue)

    def _handle_hotkey(self, name: str) -> None:
        if name == "toggle_clicker":
            self.toggle_clicking()
        elif name == "toggle_record":
            self.toggle_recording()
        elif name == "play_macro":
            self.play_macro()
        elif name == "stop_all":
            self.stop_all()

    def set_status(self, text: str) -> None:
        self.status_var.set(text)

    def parse_int(self, value: str, name: str, minimum: int = 0) -> int:
        try:
            parsed = int(value.strip())
        except ValueError as exc:
            raise ValueError(f"{name} 必须是整数") from exc
        if parsed < minimum:
            raise ValueError(f"{name} 不能小于 {minimum}")
        return parsed

    def parse_float(self, value: str, name: str, minimum: float = 0.01) -> float:
        try:
            parsed = float(value.strip())
        except ValueError as exc:
            raise ValueError(f"{name} 必须是数字") from exc
        if parsed < minimum:
            raise ValueError(f"{name} 不能小于 {minimum}")
        return parsed

    def capture_position(self) -> None:
        try:
            x, y = get_cursor_pos()
        except OSError as exc:
            messagebox.showerror("取坐标失败", str(exc))
            return
        self.x_var.set(str(x))
        self.y_var.set(str(y))
        self.fixed_pos_var.set(True)
        self.set_status(f"已取当前坐标：{x}, {y}")

    def make_step_from_values(self, x: int, y: int) -> ClickStep:
        return ClickStep(
            x=x,
            y=y,
            button=BUTTON_VALUES[self.step_button_var.get()],
            interval_ms=self.parse_int(self.step_interval_var.get(), "序列间隔", 1),
            hold_ms=self.parse_int(self.step_hold_var.get(), "序列按住时间", 0),
            repeats=self.parse_int(self.step_repeats_var.get(), "序列重复次数", 1),
            jitter_px=self.parse_int(self.step_jitter_var.get(), "序列抖动", 0),
        )

    def insert_step(self, step: ClickStep) -> None:
        self.sequence_tree.insert(
            "",
            "end",
            values=(
                step.x,
                step.y,
                BUTTON_LABELS[step.button],
                step.interval_ms,
                step.hold_ms,
                step.repeats,
                step.jitter_px,
            ),
        )

    def add_current_step(self) -> None:
        try:
            x, y = get_cursor_pos()
            self.insert_step(self.make_step_from_values(x, y))
        except (OSError, ValueError) as exc:
            messagebox.showerror("添加失败", str(exc))

    def add_fixed_step(self) -> None:
        try:
            x = self.parse_int(self.x_var.get(), "X 坐标", -100000)
            y = self.parse_int(self.y_var.get(), "Y 坐标", -100000)
            self.insert_step(self.make_step_from_values(x, y))
        except ValueError as exc:
            messagebox.showerror("添加失败", str(exc))

    def update_selected_step(self) -> None:
        selected = self.sequence_tree.selection()
        if not selected:
            self.set_status("没有选中的序列点")
            return
        try:
            x = self.parse_int(self.x_var.get(), "X 坐标", -100000)
            y = self.parse_int(self.y_var.get(), "Y 坐标", -100000)
            step = self.make_step_from_values(x, y)
        except ValueError as exc:
            messagebox.showerror("更新失败", str(exc))
            return
        self.sequence_tree.item(
            selected[0],
            values=(
                step.x,
                step.y,
                BUTTON_LABELS[step.button],
                step.interval_ms,
                step.hold_ms,
                step.repeats,
                step.jitter_px,
            ),
        )

    def delete_selected_steps(self) -> None:
        for item_id in self.sequence_tree.selection():
            self.sequence_tree.delete(item_id)

    def clear_steps(self) -> None:
        for item_id in self.sequence_tree.get_children():
            self.sequence_tree.delete(item_id)

    def read_steps(self) -> list[ClickStep]:
        steps = []
        for item_id in self.sequence_tree.get_children():
            x, y, button_label, interval, hold, repeats, jitter = self.sequence_tree.item(item_id, "values")
            steps.append(
                ClickStep(
                    x=int(x),
                    y=int(y),
                    button=BUTTON_VALUES[str(button_label)],
                    interval_ms=int(interval),
                    hold_ms=int(hold),
                    repeats=int(repeats),
                    jitter_px=int(jitter),
                )
            )
        return steps

    def toggle_clicking(self) -> None:
        if self.click_running:
            self.stop_clicking()
        else:
            self.start_clicking()

    def start_clicking(self) -> None:
        if self.click_running:
            return
        try:
            config = self.read_click_config()
        except ValueError as exc:
            messagebox.showerror("参数错误", str(exc))
            return

        self.click_stop_event.clear()
        self.click_running = True
        self.click_state_var.set("准备启动")
        self.click_thread = threading.Thread(target=self._click_worker, args=(config,), daemon=True)
        self.click_thread.start()
        self.set_status("连点运行中")

    def stop_clicking(self) -> None:
        self.click_stop_event.set()
        self.click_state_var.set("正在停止")

    def read_click_config(self) -> dict:
        start_delay_ms = self.parse_int(self.start_delay_var.get(), "启动延迟", 0)
        if self.use_sequence_var.get():
            steps = self.read_steps()
            if not steps:
                raise ValueError("使用多点序列时至少需要添加一个点")
            return {
                "mode": "sequence",
                "steps": steps,
                "cycles": self.parse_int(self.sequence_cycles_var.get(), "序列循环次数", 0),
                "start_delay_ms": start_delay_ms,
            }

        fixed = self.fixed_pos_var.get()
        x = self.parse_int(self.x_var.get(), "X 坐标", -100000) if fixed else None
        y = self.parse_int(self.y_var.get(), "Y 坐标", -100000) if fixed else None
        return {
            "mode": "single",
            "button": BUTTON_VALUES[self.button_var.get()],
            "interval_ms": self.parse_int(self.interval_var.get(), "间隔", 1),
            "hold_ms": self.parse_int(self.hold_var.get(), "按住时间", 0),
            "count": self.parse_int(self.count_var.get(), "次数", 0),
            "fixed": fixed,
            "x": x,
            "y": y,
            "jitter_px": self.parse_int(self.jitter_var.get(), "随机抖动", 0),
            "start_delay_ms": start_delay_ms,
        }

    def _click_worker(self, config: dict) -> None:
        try:
            start_delay = config["start_delay_ms"] / 1000
            if not sleep_until_stop(self.click_stop_event, start_delay):
                self.ui_queue.put(("click_finished", "已停止"))
                return
            if config["mode"] == "sequence":
                self._run_sequence(config)
            else:
                self._run_single(config)
        except Exception as exc:  # The UI should surface worker failures.
            self.ui_queue.put(("status", f"连点失败：{exc}"))
        finally:
            self.click_stop_event.set()
            self.ui_queue.put(("click_finished", "未运行"))

    def _run_single(self, config: dict) -> None:
        done = 0
        total = int(config["count"])
        while not self.click_stop_event.is_set() and (total == 0 or done < total):
            if config["fixed"]:
                x, y = self.apply_jitter(int(config["x"]), int(config["y"]), int(config["jitter_px"]))
                send_click_at(str(config["button"]), int(config["hold_ms"]), x, y)
            else:
                send_click(str(config["button"]), int(config["hold_ms"]))
            done += 1
            if done % 10 == 0 or total != 0:
                self.ui_queue.put(("click_done", f"已点击 {done}" + ("" if total == 0 else f" / {total}")))
            if not sleep_until_stop(self.click_stop_event, int(config["interval_ms"]) / 1000):
                break

    def _run_sequence(self, config: dict) -> None:
        steps: list[ClickStep] = config["steps"]
        cycles = int(config["cycles"])
        cycle_index = 0
        total_clicks = 0
        while not self.click_stop_event.is_set() and (cycles == 0 or cycle_index < cycles):
            cycle_index += 1
            for step in steps:
                for _ in range(step.repeats):
                    if self.click_stop_event.is_set():
                        break
                    x, y = self.apply_jitter(step.x, step.y, step.jitter_px)
                    send_click_at(step.button, step.hold_ms, x, y)
                    total_clicks += 1
                    self.ui_queue.put(("click_done", f"第 {cycle_index} 轮，已点击 {total_clicks}"))
                    if not sleep_until_stop(self.click_stop_event, step.interval_ms / 1000):
                        break

    @staticmethod
    def apply_jitter(x: int, y: int, jitter_px: int) -> tuple[int, int]:
        if jitter_px <= 0:
            return x, y
        return x + random.randint(-jitter_px, jitter_px), y + random.randint(-jitter_px, jitter_px)

    def toggle_recording(self) -> None:
        if self.recorder.running.is_set():
            events = self.recorder.stop()
            self.macro_count_var.set(f"{len(events)} 个事件")
            self.refresh_macro_table()
            self.set_status("宏录制已停止")
        else:
            if self.macro_playing:
                self.set_status("宏回放中，不能同时录制")
                return
            self.recorder.start()
            self.refresh_macro_table()
            self.set_status("宏录制中")

    def play_macro(self) -> None:
        if self.macro_playing:
            self.stop_all()
            return
        events = self.recorder.get_events()
        if not events:
            self.set_status("没有可回放的宏")
            return
        try:
            loops = self.parse_int(self.macro_loop_var.get(), "宏循环次数", 0)
            speed = self.parse_float(self.macro_speed_var.get(), "宏速度", 0.01)
        except ValueError as exc:
            messagebox.showerror("参数错误", str(exc))
            return

        if self.recorder.running.is_set():
            self.recorder.stop()

        self.macro_stop_event.clear()
        self.macro_playing = True
        self.macro_thread = threading.Thread(
            target=self._macro_worker,
            args=(events, loops, speed, self.play_moves_var.get()),
            daemon=True,
        )
        self.macro_thread.start()
        self.set_status("宏回放中")

    def _macro_worker(self, events: list[dict], loops: int, speed: float, play_moves: bool) -> None:
        try:
            loop_index = 0
            while not self.macro_stop_event.is_set() and (loops == 0 or loop_index < loops):
                loop_index += 1
                last_t = 0.0
                for event in events:
                    if self.macro_stop_event.is_set():
                        break
                    if event.get("kind") == "mouse_move" and not play_moves:
                        continue
                    timestamp = float(event.get("t", 0.0))
                    delay = max(0.0, (timestamp - last_t) / speed)
                    if not sleep_until_stop(self.macro_stop_event, delay):
                        break
                    self.execute_macro_event(event, restore_cursor=not play_moves)
                    last_t = timestamp
            self.ui_queue.put(("macro_finished", "宏回放结束"))
        except Exception as exc:
            self.ui_queue.put(("macro_finished", f"宏回放失败：{exc}"))
        finally:
            self.macro_stop_event.set()

    @staticmethod
    def execute_macro_event(event: dict, restore_cursor: bool = False) -> None:
        kind = event.get("kind")
        if kind == "mouse_move":
            if not restore_cursor:
                set_cursor_pos(int(event["x"]), int(event["y"]))
        elif kind in {"mouse_down", "mouse_up"}:
            if restore_cursor:
                send_button_at(str(event["button"]), kind == "mouse_down", int(event["x"]), int(event["y"]))
            else:
                set_cursor_pos(int(event["x"]), int(event["y"]))
                send_button(str(event["button"]), kind == "mouse_down")
        elif kind == "wheel":
            if restore_cursor:
                send_wheel_at(int(event["delta"]), int(event["x"]), int(event["y"]))
            else:
                set_cursor_pos(int(event["x"]), int(event["y"]))
                send_mouse(MOUSEEVENTF_WHEEL, int(event["delta"]))
        elif kind == "key_down":
            send_key(int(event["vk"]), True)
        elif kind == "key_up":
            send_key(int(event["vk"]), False)

    def refresh_macro_table(self, limit: int | None = None) -> None:
        events = self.recorder.get_events()
        if limit is not None and len(events) > limit:
            events = events[-limit:]
        self.macro_tree.delete(*self.macro_tree.get_children())
        for event in events:
            self.macro_tree.insert(
                "",
                "end",
                values=(event.get("t", 0), event.get("kind", ""), self.describe_event(event)),
            )

    @staticmethod
    def describe_event(event: dict) -> str:
        kind = event.get("kind")
        if kind in {"mouse_move", "mouse_down", "mouse_up"}:
            button = event.get("button")
            suffix = f", {BUTTON_LABELS.get(str(button), button)}" if button else ""
            return f"x={event.get('x')}, y={event.get('y')}{suffix}"
        if kind == "wheel":
            return f"delta={event.get('delta')}, x={event.get('x')}, y={event.get('y')}"
        if kind in {"key_down", "key_up"}:
            return f"vk={event.get('vk')}"
        return json.dumps(event, ensure_ascii=False)

    def save_macro(self) -> None:
        events = self.recorder.get_events()
        if not events:
            self.set_status("没有可保存的宏")
            return
        path = filedialog.asksaveasfilename(
            title="保存宏",
            defaultextension=".json",
            filetypes=[("JSON", "*.json")],
            initialfile="macro.json",
        )
        if not path:
            return
        payload = {"version": 1, "events": events}
        Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        self.set_status(f"已保存宏：{path}")

    def load_macro(self) -> None:
        path = filedialog.askopenfilename(title="加载宏", filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
            events = payload["events"] if isinstance(payload, dict) else payload
            if not isinstance(events, list):
                raise ValueError("宏文件格式不正确")
            self.recorder.set_events(events)
            self.refresh_macro_table()
            self.set_status(f"已加载宏：{path}")
        except Exception as exc:
            messagebox.showerror("加载失败", str(exc))

    def clear_macro(self) -> None:
        if self.recorder.running.is_set():
            self.recorder.stop()
        self.recorder.clear()
        self.refresh_macro_table()
        self.macro_count_var.set("0 个事件")
        self.set_status("宏已清空")

    def stop_all(self) -> None:
        self.click_stop_event.set()
        self.macro_stop_event.set()
        if self.recorder.running.is_set():
            self.recorder.stop()
        self.click_running = False
        self.macro_playing = False
        self.click_state_var.set("未运行")
        self.set_status("已停止")

    def on_close(self) -> None:
        self.stop_all()
        self.hotkeys.stop()
        self.root.destroy()


def main() -> int:
    root = tk.Tk()
    app = AutoClickerApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
