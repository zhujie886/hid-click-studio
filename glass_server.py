# -*- coding: utf-8 -*-
"""Local UI/API server for the desktop auto clicker."""

from __future__ import annotations

import base64
import ctypes
import json
import mimetypes
import random
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import autoclicker as core
import hid_setup


ROOT = Path(__file__).resolve().parent
DIST = ROOT / "ui_app" / "dist"
HOST = "127.0.0.1"
PORT_START = 8765


def is_admin_user() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False

KEY_ALIASES = {
    "BACKSPACE": 0x08,
    "退格": 0x08,
    "TAB": 0x09,
    "制表": 0x09,
    "ENTER": 0x0D,
    "RETURN": 0x0D,
    "回车": 0x0D,
    "SHIFT": 0x10,
    "CTRL": 0x11,
    "CONTROL": 0x11,
    "ALT": 0x12,
    "ESC": 0x1B,
    "ESCAPE": 0x1B,
    "空格": 0x20,
    "SPACE": 0x20,
    "PAGEUP": 0x21,
    "PAGEDOWN": 0x22,
    "END": 0x23,
    "HOME": 0x24,
    "LEFT": 0x25,
    "左": 0x25,
    "UP": 0x26,
    "上": 0x26,
    "RIGHT": 0x27,
    "右": 0x27,
    "DOWN": 0x28,
    "下": 0x28,
    "INSERT": 0x2D,
    "DELETE": 0x2E,
    "DEL": 0x2E,
}


def parse_int(value, label: str, minimum: int = 0) -> int:
    try:
        result = int(str(value).strip())
    except ValueError as exc:
        raise ValueError(f"{label} 必须是整数") from exc
    if result < minimum:
        raise ValueError(f"{label} 不能小于 {minimum}")
    return result


def parse_key_code(value, label: str = "按键") -> int:
    text = str(value or "").strip()
    if not text:
        raise ValueError(f"{label} 不能为空")

    upper = text.upper()
    if upper in KEY_ALIASES:
        return KEY_ALIASES[upper]
    if len(upper) == 1 and ("A" <= upper <= "Z" or "0" <= upper <= "9"):
        return ord(upper)
    if upper.startswith("F") and upper[1:].isdigit():
        number = int(upper[1:])
        if 1 <= number <= 24:
            return 0x70 + number - 1
    if upper.startswith("VK") and upper[2:].isdigit():
        number = int(upper[2:])
        if 1 <= number <= 255:
            return number

    raise ValueError(f"{label} 不支持：{text}")


def parse_bool(value, label: str, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y", "on", "启用", "是"}:
        return True
    if text in {"0", "false", "no", "n", "off", "禁用", "否", ""}:
        return False
    raise ValueError(f"{label} 必须是布尔值")


def parse_button(value, label: str = "鼠标按钮") -> str:
    text = str(value or "left").strip().lower()
    aliases = {
        "左键": "left",
        "左": "left",
        "right button": "right",
        "右键": "right",
        "右": "right",
        "middle button": "middle",
        "中键": "middle",
        "中": "middle",
    }
    button = aliases.get(text, text)
    if button not in core.BUTTON_FLAGS:
        raise ValueError(f"{label} 不支持：{value}")
    return button


def interval_seconds(interval_ms: int, variance_ms: int = 0) -> float:
    if variance_ms <= 0:
        return interval_ms / 1000
    return max(0.001, (interval_ms + random.randint(-variance_ms, variance_ms)) / 1000)


def encode_pixels(pixels: bytes) -> str:
    return base64.b64encode(pixels).decode("ascii")


def decode_pixels(value: str) -> bytes:
    return base64.b64decode(str(value).encode("ascii"), validate=True)


def make_visual_anchor(patch_size: int) -> dict:
    size = max(12, min(96, int(patch_size)))
    cursor_x, cursor_y = core.get_cursor_pos()
    region = core.capture_screen_pixels(cursor_x - size // 2, cursor_y - size // 2, size, size)
    return {
        "centerX": cursor_x,
        "centerY": cursor_y,
        "x": region["x"],
        "y": region["y"],
        "width": region["width"],
        "height": region["height"],
        "pixels": encode_pixels(region["pixels"]),
        "preview": core.rgb_to_bmp_data_url(region["width"], region["height"], region["pixels"]),
    }


def make_screen_snapshot() -> dict:
    region = core.capture_screen_pixels()
    cursor_x, cursor_y = core.get_cursor_pos()
    return {
        "x": region["x"],
        "y": region["y"],
        "width": region["width"],
        "height": region["height"],
        "cursor": {"x": cursor_x, "y": cursor_y},
        "image": core.rgb_to_bmp_data_url(region["width"], region["height"], region["pixels"]),
    }


def downsample_pixels(width: int, height: int, pixels: bytes, max_width: int) -> tuple[int, int, bytes]:
    target_width = max(160, min(int(max_width), width))
    if width <= target_width:
        return width, height, pixels
    target_height = max(1, int(height * (target_width / width)))
    output = bytearray(target_width * target_height * 3)
    for y in range(target_height):
        source_y = min(height - 1, int(y * height / target_height))
        for x in range(target_width):
            source_x = min(width - 1, int(x * width / target_width))
            source = (source_y * width + source_x) * 3
            target = (y * target_width + x) * 3
            output[target : target + 3] = pixels[source : source + 3]
    return target_width, target_height, bytes(output)


def make_screen_preview(max_width: int = 320) -> dict:
    region = core.capture_screen_pixels()
    cursor_x, cursor_y = core.get_cursor_pos()
    width, height, pixels = downsample_pixels(region["width"], region["height"], region["pixels"], max_width)
    return {
        "source": {"x": region["x"], "y": region["y"], "width": region["width"], "height": region["height"]},
        "width": width,
        "height": height,
        "cursor": {"x": cursor_x, "y": cursor_y},
        "image": core.rgb_to_bmp_data_url(width, height, pixels),
    }


def visual_anchor_match(anchor: dict, search_radius: int, min_confidence: float) -> dict:
    width = parse_int(anchor.get("width", 0), "锚点宽度", 1)
    height = parse_int(anchor.get("height", 0), "锚点高度", 1)
    center_x = parse_int(anchor.get("centerX", anchor.get("x", 0)), "锚点 X", -100000)
    center_y = parse_int(anchor.get("centerY", anchor.get("y", 0)), "锚点 Y", -100000)
    template = decode_pixels(str(anchor.get("pixels", "")))
    if len(template) != width * height * 3:
        raise ValueError("视觉锚点数据不完整")

    radius = max(20, min(1600, int(search_radius)))
    region = core.capture_screen_pixels(
        center_x - radius - width // 2,
        center_y - radius - height // 2,
        radius * 2 + width,
        radius * 2 + height,
    )
    screen_width = region["width"]
    screen_height = region["height"]
    screen = region["pixels"]
    if screen_width < width or screen_height < height:
        raise ValueError("搜索区域太小")

    sample_step = max(1, min(width, height) // 8)
    sample_points = [(px, py) for py in range(0, height, sample_step) for px in range(0, width, sample_step)]
    if (width - 1, height - 1) not in sample_points:
        sample_points.append((width - 1, height - 1))

    def difference_at(candidate_x: int, candidate_y: int) -> int:
        total = 0
        for px, py in sample_points:
            screen_index = ((candidate_y + py) * screen_width + candidate_x + px) * 3
            template_index = (py * width + px) * 3
            total += abs(screen[screen_index] - template[template_index])
            total += abs(screen[screen_index + 1] - template[template_index + 1])
            total += abs(screen[screen_index + 2] - template[template_index + 2])
        return total

    max_x = screen_width - width
    max_y = screen_height - height
    coarse_step = 4 if radius > 240 else 3 if radius > 80 else 2
    best_x = 0
    best_y = 0
    best_diff: int | None = None
    best_distance: int | None = None
    for candidate_y in range(0, max_y + 1, coarse_step):
        for candidate_x in range(0, max_x + 1, coarse_step):
            current = difference_at(candidate_x, candidate_y)
            match_x = region["x"] + candidate_x + width // 2
            match_y = region["y"] + candidate_y + height // 2
            distance = (match_x - center_x) ** 2 + (match_y - center_y) ** 2
            if best_diff is None or current < best_diff or (current == best_diff and (best_distance is None or distance < best_distance)):
                best_diff = current
                best_distance = distance
                best_x = candidate_x
                best_y = candidate_y

    refine_left = max(0, best_x - coarse_step * 2)
    refine_top = max(0, best_y - coarse_step * 2)
    refine_right = min(max_x, best_x + coarse_step * 2)
    refine_bottom = min(max_y, best_y + coarse_step * 2)
    for candidate_y in range(refine_top, refine_bottom + 1):
        for candidate_x in range(refine_left, refine_right + 1):
            current = difference_at(candidate_x, candidate_y)
            match_x = region["x"] + candidate_x + width // 2
            match_y = region["y"] + candidate_y + height // 2
            distance = (match_x - center_x) ** 2 + (match_y - center_y) ** 2
            if best_diff is None or current < best_diff or (current == best_diff and (best_distance is None or distance < best_distance)):
                best_diff = current
                best_distance = distance
                best_x = candidate_x
                best_y = candidate_y

    max_diff = len(sample_points) * 3 * 255
    confidence = 1.0 - ((best_diff or 0) / max_diff)
    matched_x = region["x"] + best_x + width // 2
    matched_y = region["y"] + best_y + height // 2
    return {
        "found": confidence >= min_confidence,
        "confidence": round(confidence, 4),
        "x": matched_x,
        "y": matched_y,
        "region": {"x": region["x"], "y": region["y"], "width": screen_width, "height": screen_height},
    }


def parse_float(value, label: str, minimum: float = 0.01) -> float:
    try:
        result = float(str(value).strip())
    except ValueError as exc:
        raise ValueError(f"{label} 必须是数字") from exc
    if result < minimum:
        raise ValueError(f"{label} 不能小于 {minimum}")
    return result


class ClickerState:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.click_stop = threading.Event()
        self.macro_stop = threading.Event()
        self.click_thread: threading.Thread | None = None
        self.macro_thread: threading.Thread | None = None
        self.dynamic_thread: threading.Thread | None = None
        self.dynamic_stop = threading.Event()
        self.dynamic_frames: list[dict] = []
        self.dynamic_started_at = 0.0
        self.macro_restore_position: tuple[int, int] | None = None
        self.clicks = 0
        self.state = "Ready"
        self.message = "F6 / F8 / F7 / F10 / F11"
        self.capture_id = 0
        self.captured_position: dict[str, int] | None = None
        self.last_click_payload = self.default_click_payload()
        self.last_macro_payload = {
            "loops": "1",
            "speed": "1.0",
            "playMoves": True,
            "variance": "0",
            "nudge": False,
            "nudgePx": "0",
        }
        self.recorder = core.MacroRecorder(self.on_macro_event, self.set_message)
        self.hotkeys = core.GlobalHotkeys(self.handle_hotkey, self.set_message)
        self.hotkeys.start()

    @staticmethod
    def default_click_payload() -> dict:
        return {
            "mode": "single",
            "button": "left",
            "interval": "120",
            "count": "0",
            "hold": "20",
            "jitter": "0",
            "variance": "0",
            "fixed": False,
            "x": "0",
            "y": "0",
        }

    def status(self) -> dict:
        with self.lock:
            return {
                "state": self.state,
                "message": self.message,
                "clicks": self.clicks,
                "macroEvents": len(self.recorder.get_events()),
                "recording": self.recorder.running.is_set(),
                "dynamicRecording": self.dynamic_thread is not None and self.dynamic_thread.is_alive(),
                "playingMacro": self.macro_thread is not None and self.macro_thread.is_alive(),
                "admin": is_admin_user(),
                "captureId": self.capture_id,
                "capturedPosition": self.captured_position,
                "mouseBackend": core.mouse_backend_status(),
            }

    def set_message(self, text: str) -> None:
        with self.lock:
            self.message = text

    def on_macro_event(self, count: int) -> None:
        with self.lock:
            self.message = f"宏事件 {count}"

    def handle_hotkey(self, name: str) -> None:
        try:
            if name == "toggle_clicker":
                if self.click_thread and self.click_thread.is_alive():
                    self.stop_all()
                else:
                    self.start_click(self.last_click_payload)
            elif name == "toggle_record":
                if self.recorder.running.is_set():
                    self.stop_record()
                else:
                    self.start_record()
            elif name == "play_macro":
                self.play_macro(self.last_macro_payload)
            elif name == "stop_all":
                self.stop_all()
            elif name == "capture_position":
                self.capture_position()
        except Exception as exc:
            self.set_message(str(exc))

    def capture_position(self) -> dict:
        x, y = core.get_cursor_pos()
        with self.lock:
            self.capture_id += 1
            self.captured_position = {"x": x, "y": y}
            self.message = f"F11 坐标 {x}, {y}"
        return self.status()

    def configure_hardware_mouse(self, payload: dict) -> dict:
        if self.click_thread and self.click_thread.is_alive():
            raise ValueError("请先停止当前连点任务")
        if self.macro_thread and self.macro_thread.is_alive():
            raise ValueError("请先停止当前宏任务")
        if self.dynamic_thread and self.dynamic_thread.is_alive():
            raise ValueError("请先停止动态捕捉")
        if self.recorder.running.is_set():
            raise ValueError("请先停止录制")

        if "mode" in payload:
            mode = str(payload.get("mode", "software")).strip().lower()
        elif "enabled" in payload:
            mode = "hardware" if parse_bool(payload.get("enabled"), "硬件鼠标", False) else "software"
        else:
            mode = "software"
        port = str(payload.get("port", "")).strip()
        baud = parse_int(payload.get("baud", 115200), "波特率", 1)
        reset_delay = parse_int(payload.get("resetDelayMs", 1200), "复位等待", 0)
        backend = core.configure_mouse_backend(mode, port, baud, reset_delay)
        with self.lock:
            if backend["mode"] == "hardware":
                self.message = "硬件鼠标已连接" if backend.get("protocolReady") else "硬件鼠标已打开，等待测试"
            elif backend["mode"] == "driver":
                self.message = "驱动级鼠标已启用"
            else:
                self.message = "已切回软件鼠标"
        return self.status()

    def test_hardware_mouse(self) -> dict:
        backend = core.test_mouse_backend()
        with self.lock:
            self.message = str(backend.get("verifiedMessage") or "鼠标位移已验证")
        return self.status()

    def deploy_hardware_firmware(self) -> dict:
        result = hid_setup.deploy_pico_firmware()
        with self.lock:
            self.message = str(result.get("message", ""))
        result["status"] = self.status()
        return result

    def start_click(self, payload: dict) -> dict:
        self.stop_click(require_stopped=True)
        mode = payload.get("mode")
        if mode == "sequence":
            config = self.read_sequence_config(payload)
            target = self.sequence_worker
        elif mode == "key_single":
            config = self.read_key_single_config(payload)
            target = self.key_single_worker
        elif mode == "key_sequence":
            config = self.read_key_sequence_config(payload)
            target = self.key_sequence_worker
        else:
            config = self.read_single_config(payload)
            target = self.single_worker

        self.last_click_payload = dict(payload)
        self.click_stop.clear()
        with self.lock:
            self.clicks = 0
            self.state = "Run"
            self.message = "连点运行中"

        self.click_thread = threading.Thread(target=target, args=(config,), daemon=True)
        self.click_thread.start()
        return self.status()

    def read_single_config(self, payload: dict) -> dict:
        return {
            "button": parse_button(payload.get("button", "left")),
            "interval": parse_int(payload.get("interval", 120), "间隔", 1),
            "count": parse_int(payload.get("count", 0), "次数", 0),
            "hold": parse_int(payload.get("hold", 20), "按住", 0),
            "jitter": parse_int(payload.get("jitter", 0), "抖动", 0),
            "variance": parse_int(payload.get("variance", 0), "间隔浮动", 0),
            "fixed": parse_bool(payload.get("fixed", False), "固定坐标"),
            "x": parse_int(payload.get("x", 0), "X", -100000),
            "y": parse_int(payload.get("y", 0), "Y", -100000),
        }

    def read_sequence_config(self, payload: dict) -> dict:
        raw_steps = payload.get("steps")
        if not isinstance(raw_steps, list) or not raw_steps:
            raise ValueError("连续多点队列为空")

        steps = []
        for item in raw_steps:
            steps.append(
                {
                    "x": parse_int(item.get("x", 0), "X", -100000),
                    "y": parse_int(item.get("y", 0), "Y", -100000),
                    "button": parse_button(item.get("button", "left")),
                    "interval": parse_int(item.get("interval", 150), "间隔", 1),
                    "hold": parse_int(item.get("hold", 20), "按住", 0),
                    "repeats": parse_int(item.get("repeats", 1), "重复", 1),
                    "jitter": parse_int(item.get("jitter", 0), "抖动", 0),
                    "variance": parse_int(item.get("variance", 0), "间隔浮动", 0),
                }
            )
        return {
            "cycles": parse_int(payload.get("cycles", 1), "循环", 0),
            "steps": steps,
        }

    def read_key_single_config(self, payload: dict) -> dict:
        return {
            "key": str(payload.get("key", "")).strip(),
            "vk": parse_key_code(payload.get("key", ""), "按键"),
            "interval": parse_int(payload.get("interval", 120), "间隔", 1),
            "count": parse_int(payload.get("count", 0), "次数", 0),
            "hold": parse_int(payload.get("hold", 20), "按住", 0),
            "variance": parse_int(payload.get("variance", 0), "间隔浮动", 0),
        }

    def read_key_sequence_config(self, payload: dict) -> dict:
        raw_steps = payload.get("steps")
        if not isinstance(raw_steps, list) or not raw_steps:
            raise ValueError("按键队列为空")

        steps = []
        for item in raw_steps:
            key = str(item.get("key", "")).strip()
            steps.append(
                {
                    "key": key,
                    "vk": parse_key_code(key, "按键"),
                    "interval": parse_int(item.get("interval", 150), "间隔", 1),
                    "hold": parse_int(item.get("hold", 20), "按住", 0),
                    "repeats": parse_int(item.get("repeats", 1), "重复", 1),
                    "variance": parse_int(item.get("variance", 0), "间隔浮动", 0),
                }
            )
        return {
            "cycles": parse_int(payload.get("cycles", 1), "循环", 0),
            "steps": steps,
        }

    def single_worker(self, config: dict) -> None:
        done = 0
        try:
            while not self.click_stop.is_set() and (config["count"] == 0 or done < config["count"]):
                if config["fixed"]:
                    x, y = self.apply_jitter(config["x"], config["y"], config["jitter"])
                    core.send_click_at(config["button"], config["hold"], x, y, stop_event=self.click_stop)
                else:
                    core.send_click(config["button"], config["hold"], stop_event=self.click_stop)
                done += 1
                with self.lock:
                    self.clicks = done
                    self.message = (
                        f"已点击 {done}" if config["count"] == 0 else f"已点击 {done}/{config['count']}"
                    )
                if not core.sleep_until_stop(self.click_stop, interval_seconds(config["interval"], config["variance"])):
                    break
        except Exception as exc:
            self.set_message(str(exc))
        finally:
            self.finish_click()

    def sequence_worker(self, config: dict) -> None:
        done = 0
        cycle = 0
        try:
            while not self.click_stop.is_set() and (config["cycles"] == 0 or cycle < config["cycles"]):
                cycle += 1
                for step in config["steps"]:
                    for _ in range(step["repeats"]):
                        if self.click_stop.is_set():
                            break
                        x, y = self.apply_jitter(step["x"], step["y"], step["jitter"])
                        core.send_click_at(step["button"], step["hold"], x, y, stop_event=self.click_stop)
                        done += 1
                        with self.lock:
                            self.clicks = done
                            self.message = f"第 {cycle} 轮 · {done}"
                        if not core.sleep_until_stop(
                            self.click_stop,
                            interval_seconds(step["interval"], step["variance"]),
                        ):
                            break
        except Exception as exc:
            self.set_message(str(exc))
        finally:
            self.finish_click()

    def key_single_worker(self, config: dict) -> None:
        done = 0
        try:
            while not self.click_stop.is_set() and (config["count"] == 0 or done < config["count"]):
                core.send_key_click(config["vk"], config["hold"], stop_event=self.click_stop)
                done += 1
                with self.lock:
                    self.clicks = done
                    self.message = (
                        f"按键 {config['key']} · {done}"
                        if config["count"] == 0
                        else f"按键 {config['key']} · {done}/{config['count']}"
                    )
                if not core.sleep_until_stop(self.click_stop, interval_seconds(config["interval"], config["variance"])):
                    break
        except Exception as exc:
            self.set_message(str(exc))
        finally:
            self.finish_click()

    def key_sequence_worker(self, config: dict) -> None:
        done = 0
        cycle = 0
        try:
            while not self.click_stop.is_set() and (config["cycles"] == 0 or cycle < config["cycles"]):
                cycle += 1
                for step in config["steps"]:
                    for _ in range(step["repeats"]):
                        if self.click_stop.is_set():
                            break
                        core.send_key_click(step["vk"], step["hold"], stop_event=self.click_stop)
                        done += 1
                        with self.lock:
                            self.clicks = done
                            self.message = f"按键第 {cycle} 轮 · {done}"
                        if not core.sleep_until_stop(
                            self.click_stop,
                            interval_seconds(step["interval"], step["variance"]),
                        ):
                            break
        except Exception as exc:
            self.set_message(str(exc))
        finally:
            self.finish_click()

    def capture_visual_anchor(self, payload: dict) -> dict:
        patch_size = parse_int(payload.get("patchSize", 44), "捕捉尺寸", 12)
        anchor = make_visual_anchor(patch_size)
        with self.lock:
            self.message = f"视觉锚点 {anchor['centerX']}, {anchor['centerY']}"
        return {"anchor": anchor, "status": self.status()}

    def test_visual_anchor(self, payload: dict) -> dict:
        anchor = payload.get("anchor")
        if not isinstance(anchor, dict):
            raise ValueError("缺少视觉锚点")
        radius = parse_int(payload.get("searchRadius", 220), "搜索范围", 20)
        confidence = parse_float(payload.get("confidence", 0.72), "匹配阈值", 0.1)
        result = visual_anchor_match(anchor, radius, confidence)
        with self.lock:
            self.message = f"视觉匹配 {result['confidence']}"
        return {"match": result, "status": self.status()}

    def read_visual_config(self, payload: dict) -> dict:
        raw_steps = payload.get("steps")
        if not isinstance(raw_steps, list) or not raw_steps:
            raise ValueError("视觉流程为空")

        steps = []
        for item in raw_steps:
            anchor = item.get("anchor")
            if not isinstance(anchor, dict):
                raise ValueError("视觉步骤缺少锚点")
            steps.append(
                {
                    "label": str(item.get("label", "视觉步骤")).strip() or "视觉步骤",
                    "purpose": str(item.get("purpose", "")).strip(),
                    "button": parse_button(item.get("button", "left")),
                    "interval": parse_int(item.get("interval", 500), "间隔", 1),
                    "hold": parse_int(item.get("hold", 20), "按住", 0),
                    "variance": parse_int(item.get("variance", 0), "间隔浮动", 0),
                    "search_radius": parse_int(item.get("searchRadius", 220), "搜索范围", 20),
                    "confidence": parse_float(item.get("confidence", 0.72), "匹配阈值", 0.1),
                    "anchor": anchor,
                }
            )
        return {
            "cycles": parse_int(payload.get("cycles", 1), "循环", 0),
            "steps": steps,
        }

    @staticmethod
    def read_visual_batch_step(item: dict, default_label: str) -> dict:
        anchor = item.get("anchor")
        if not isinstance(anchor, dict):
            raise ValueError(f"{default_label}缺少视觉锚点")
        return {
            "label": str(item.get("label", default_label)).strip() or default_label,
            "purpose": str(item.get("purpose", "")).strip(),
            "button": parse_button(item.get("button", "left")),
            "interval": parse_int(item.get("interval", 500), "间隔", 1),
            "hold": parse_int(item.get("hold", 20), "按住", 0),
            "variance": parse_int(item.get("variance", 0), "间隔浮动", 0),
            "search_radius": parse_int(item.get("searchRadius", 260), "搜索范围", 20),
            "confidence": parse_float(item.get("confidence", 0.72), "匹配阈值", 0.1),
            "anchor": anchor,
        }

    def read_visual_batch_config(self, payload: dict) -> dict:
        raw_steps = payload.get("steps")
        if not isinstance(raw_steps, list) or len(raw_steps) < 1:
            raise ValueError("视觉批处理至少需要 1 个目标锚点")

        target = self.read_visual_batch_step(raw_steps[0], "目标项")
        actions = [
            self.read_visual_batch_step(item, f"动作 {index}")
            for index, item in enumerate(raw_steps[1:], start=1)
        ]
        return {
            "target": target,
            "actions": actions,
            "max_items": parse_int(payload.get("maxItems", 20), "最大处理数", 1),
            "missing_limit": parse_int(payload.get("missingLimit", 3), "连续找不到次数", 1),
            "scroll_delta": parse_int(payload.get("scrollDelta", -5), "滚轮步长", -100),
            "settle_ms": parse_int(payload.get("settleMs", 700), "页面等待", 0),
            "scroll_after_item": parse_bool(payload.get("scrollAfterItem", True), "每项后滚动", True),
        }

    def start_visual_batch(self, payload: dict) -> dict:
        self.stop_click(require_stopped=True)
        config = self.read_visual_batch_config(payload)
        self.click_stop.clear()
        with self.lock:
            self.clicks = 0
            self.state = "Run"
            self.message = "视觉批处理运行中"
        self.click_thread = threading.Thread(target=self.visual_batch_worker, args=(config,), daemon=True)
        self.click_thread.start()
        return self.status()

    def wait_batch(self, ms: int, variance_ms: int = 0) -> bool:
        return core.sleep_until_stop(self.click_stop, interval_seconds(ms, variance_ms))

    def scroll_from_target(self, target: dict, delta: int) -> None:
        anchor = target["anchor"]
        x = int(anchor.get("centerX", anchor.get("x", 0)))
        y = int(anchor.get("centerY", anchor.get("y", 0)))
        core.send_wheel_at(delta, x, y)

    def visual_batch_worker(self, config: dict) -> None:
        done = 0
        misses = 0
        try:
            while not self.click_stop.is_set() and done < config["max_items"]:
                target = config["target"]
                match = visual_anchor_match(target["anchor"], target["search_radius"], target["confidence"])
                if not match["found"]:
                    misses += 1
                    with self.lock:
                        self.message = f"未找到目标，滚动 {misses}/{config['missing_limit']}"
                    self.scroll_from_target(target, config["scroll_delta"])
                    if not self.wait_batch(config["settle_ms"]):
                        break
                    if misses >= config["missing_limit"]:
                        break
                    continue

                misses = 0
                core.send_click_at(
                    target["button"],
                    target["hold"],
                    int(match["x"]),
                    int(match["y"]),
                    stop_event=self.click_stop,
                )
                if not self.wait_batch(target["interval"], target["variance"]):
                    break

                for action in config["actions"]:
                    if self.click_stop.is_set():
                        break
                    action_match = visual_anchor_match(action["anchor"], action["search_radius"], action["confidence"])
                    if not action_match["found"]:
                        raise ValueError(f"找不到动作：{action['label']}，匹配度 {action_match['confidence']}")
                    core.send_click_at(
                        action["button"],
                        action["hold"],
                        int(action_match["x"]),
                        int(action_match["y"]),
                        stop_event=self.click_stop,
                    )
                    if not self.wait_batch(action["interval"], action["variance"]):
                        break

                done += 1
                with self.lock:
                    self.clicks = done
                    self.message = f"视觉批处理已完成 {done}/{config['max_items']}"

                if config["scroll_after_item"] and done < config["max_items"] and not self.click_stop.is_set():
                    self.scroll_from_target(target, config["scroll_delta"])
                    if not self.wait_batch(config["settle_ms"]):
                        break
        except Exception as exc:
            self.set_message(str(exc))
        finally:
            self.finish_click()

    def start_visual(self, payload: dict) -> dict:
        self.stop_click(require_stopped=True)
        config = self.read_visual_config(payload)
        self.click_stop.clear()
        with self.lock:
            self.clicks = 0
            self.state = "Run"
            self.message = "视觉流程运行中"
        self.click_thread = threading.Thread(target=self.visual_worker, args=(config,), daemon=True)
        self.click_thread.start()
        return self.status()

    def visual_worker(self, config: dict) -> None:
        done = 0
        cycle = 0
        try:
            while not self.click_stop.is_set() and (config["cycles"] == 0 or cycle < config["cycles"]):
                cycle += 1
                for step in config["steps"]:
                    if self.click_stop.is_set():
                        break
                    match = visual_anchor_match(step["anchor"], step["search_radius"], step["confidence"])
                    if not match["found"]:
                        raise ValueError(f"找不到视觉步骤：{step['label']}，匹配度 {match['confidence']}")
                    core.send_click_at(
                        step["button"],
                        step["hold"],
                        int(match["x"]),
                        int(match["y"]),
                        stop_event=self.click_stop,
                    )
                    done += 1
                    with self.lock:
                        self.clicks = done
                        self.message = f"{step['label']} · {match['confidence']} · {done}"
                    if not core.sleep_until_stop(
                        self.click_stop,
                        interval_seconds(step["interval"], step["variance"]),
                    ):
                        break
        except Exception as exc:
            self.set_message(str(exc))
        finally:
            self.finish_click()

    @staticmethod
    def apply_jitter(x: int, y: int, jitter: int) -> tuple[int, int]:
        if jitter <= 0:
            return x, y
        return x + random.randint(-jitter, jitter), y + random.randint(-jitter, jitter)

    def finish_click(self) -> None:
        core.safe_release_all_mouse_buttons()
        with self.lock:
            self.state = "Ready"
            if self.message == "连点运行中":
                self.message = "就绪"
        self.click_stop.set()

    def stop_click(self, wait_timeout: float = 1.0, require_stopped: bool = False) -> None:
        self.click_stop.set()
        core.safe_release_all_mouse_buttons()
        if self.click_thread and self.click_thread.is_alive():
            self.click_thread.join(timeout=wait_timeout)
        if self.click_thread and self.click_thread.is_alive():
            if require_stopped:
                raise ValueError("上一个点击任务仍在停止中，请稍等后再启动")
            return
        self.click_thread = None

    @staticmethod
    def trim_trailing_control_events(events: list[dict]) -> list[dict]:
        items = list(events)
        if not items:
            return items

        last_action_index = -1
        for index in range(len(items) - 1, -1, -1):
            if items[index].get("kind") != "mouse_move":
                last_action_index = index
                break
        if last_action_index < 0:
            return []

        last = items[last_action_index]
        if last.get("kind") != "mouse_up":
            return items

        down_index = -1
        for index in range(last_action_index - 1, -1, -1):
            kind = items[index].get("kind")
            if kind == "mouse_down" and items[index].get("button") == last.get("button"):
                down_index = index
                break
            if kind != "mouse_move":
                break
        if down_index < 0:
            return items

        previous_action_index = -1
        for index in range(down_index - 1, -1, -1):
            if items[index].get("kind") != "mouse_move":
                previous_action_index = index
                break
        return items[: previous_action_index + 1]

    def stop_all(self, trim_trailing_control: bool = False) -> dict:
        self.stop_click()
        self.stop_dynamic_capture(trim_trailing_control=trim_trailing_control)
        self.macro_stop.set()
        core.safe_release_all_mouse_buttons()
        self.restore_macro_cursor()
        if self.macro_thread and self.macro_thread.is_alive():
            self.macro_thread.join(timeout=0.4)
        if self.recorder.running.is_set():
            events = self.recorder.stop()
            if trim_trailing_control:
                self.recorder.set_events(self.trim_trailing_control_events(events))
        with self.lock:
            self.state = "Ready"
            self.message = "已停止"
        return self.status()

    def start_record(self) -> dict:
        self.stop_click(require_stopped=True)
        self.stop_dynamic_capture()
        if self.macro_thread and self.macro_thread.is_alive():
            self.macro_stop.set()
            self.macro_thread.join(timeout=0.4)
        self.recorder.start()
        with self.lock:
            self.state = "Rec"
            self.message = "录制中"
        return self.status()

    def stop_record(self, trim_trailing_control: bool = False) -> dict:
        events = self.recorder.stop()
        if trim_trailing_control:
            events = self.trim_trailing_control_events(events)
            self.recorder.set_events(events)
        with self.lock:
            self.state = "Ready"
            self.message = f"录制完成 {len(events)}"
        return self.status()

    def start_dynamic_capture(self, payload: dict) -> dict:
        self.stop_click(require_stopped=True)
        if self.macro_thread and self.macro_thread.is_alive():
            self.macro_stop.set()
            self.macro_thread.join(timeout=0.4)
        self.stop_dynamic_capture()

        interval_ms = parse_int(payload.get("frameInterval", 700), "帧间隔", 120)
        max_frames = parse_int(payload.get("maxFrames", 18), "最大帧数", 1)
        preview_width = parse_int(payload.get("previewWidth", 320), "预览宽度", 160)
        with self.lock:
            self.dynamic_frames = []
            self.dynamic_started_at = 0.0
        self.dynamic_stop.clear()
        self.recorder.start()
        self.dynamic_started_at = core.time.perf_counter() if hasattr(core, "time") else 0.0
        self.dynamic_thread = threading.Thread(
            target=self.dynamic_frame_worker,
            args=(interval_ms / 1000, max_frames, preview_width),
            daemon=True,
        )
        self.dynamic_thread.start()
        with self.lock:
            self.state = "Rec"
            self.message = "动态捕捉中"
        return self.status()

    def dynamic_frame_worker(self, interval: float, max_frames: int, preview_width: int) -> None:
        start = core.time.perf_counter() if hasattr(core, "time") else 0.0
        while not self.dynamic_stop.is_set():
            try:
                frame = make_screen_preview(preview_width)
                frame["t"] = round((core.time.perf_counter() if hasattr(core, "time") else 0.0) - start, 3)
                with self.lock:
                    self.dynamic_frames.append(frame)
                    if len(self.dynamic_frames) > max_frames:
                        self.dynamic_frames = self.dynamic_frames[-max_frames:]
            except Exception as exc:
                self.set_message(str(exc))
            if not core.sleep_until_stop(self.dynamic_stop, interval):
                break

    def stop_dynamic_capture(self, trim_trailing_control: bool = False) -> dict | None:
        if not self.dynamic_thread or not self.dynamic_thread.is_alive():
            return None
        self.dynamic_stop.set()
        self.dynamic_thread.join(timeout=1)
        events = self.recorder.stop() if self.recorder.running.is_set() else self.recorder.get_events()
        if trim_trailing_control:
            events = self.trim_trailing_control_events(events)
            self.recorder.set_events(events)
        with self.lock:
            frames = list(self.dynamic_frames)
            self.state = "Ready"
            self.message = f"动态捕捉完成 {len(events)}"
        return {"events": events, "frames": frames, "steps": self.describe_dynamic_steps(events, frames), "status": self.status()}

    def stop_dynamic_capture_api(self) -> dict:
        result = self.stop_dynamic_capture(trim_trailing_control=True)
        if result is None:
            events = self.recorder.get_events()
            with self.lock:
                frames = list(self.dynamic_frames)
            return {"events": events, "frames": frames, "steps": self.describe_dynamic_steps(events, frames), "status": self.status()}
        return result

    @staticmethod
    def describe_dynamic_steps(events: list[dict], frames: list[dict]) -> list[dict]:
        steps = []
        for index, event in enumerate(events):
            kind = event.get("kind")
            if kind not in {"mouse_up", "wheel", "key_up"}:
                continue
            timestamp = float(event.get("t", 0))
            frame_index = -1
            for idx, frame in enumerate(frames):
                if float(frame.get("t", 0)) <= timestamp:
                    frame_index = idx
                else:
                    break
            if kind == "mouse_up":
                button = str(event.get("button", "left"))
                label = f"点击 {button}"
                detail = f"x={event.get('x')}, y={event.get('y')}"
            elif kind == "wheel":
                label = "滚轮"
                detail = f"delta={event.get('delta')}, x={event.get('x')}, y={event.get('y')}"
            else:
                label = "按键"
                detail = f"vk={event.get('vk')}"
            steps.append(
                {
                    "id": f"step-{index}",
                    "eventIndex": index,
                    "frameIndex": frame_index,
                    "t": timestamp,
                    "label": label,
                    "detail": detail,
                    "purpose": "",
                }
            )
        return steps

    def play_dynamic(self, payload: dict) -> dict:
        events = payload.get("events")
        if not isinstance(events, list) or not events:
            raise ValueError("动态流程没有可执行事件")

        self.stop_click(require_stopped=True)
        self.stop_dynamic_capture()
        self.macro_stop.set()
        if self.macro_thread and self.macro_thread.is_alive():
            self.macro_thread.join(timeout=0.4)
        self.macro_stop.clear()

        loops = parse_int(payload.get("loops", 1), "循环", 0)
        speed = parse_float(payload.get("speed", 1.0), "速度", 0.01)
        play_moves = parse_bool(payload.get("playMoves", True), "执行移动轨迹", True)
        variance = parse_int(payload.get("variance", 0), "间隔浮动", 0)
        nudge = parse_bool(payload.get("nudge", False), "回位微移")
        nudge_px = parse_int(payload.get("nudgePx", 0), "回位微移", 0)
        start_delay = parse_float(payload.get("startDelay", 0), "启动延迟", 0)
        with self.lock:
            self.state = "Play"
            self.message = "动态流程执行中"
        self.macro_thread = threading.Thread(
            target=self.macro_worker,
            args=(events, loops, speed, play_moves, variance, nudge, nudge_px, start_delay),
            daemon=True,
        )
        self.macro_thread.start()
        return self.status()

    def play_macro(self, payload: dict) -> dict:
        events = self.recorder.get_events()
        if not events:
            raise ValueError("没有宏记录")

        self.last_macro_payload = dict(payload)
        self.stop_click(require_stopped=True)
        self.macro_stop.set()
        if self.macro_thread and self.macro_thread.is_alive():
            self.macro_thread.join(timeout=0.4)
        self.macro_stop.clear()

        loops = parse_int(payload.get("loops", 1), "循环", 0)
        speed = parse_float(payload.get("speed", 1.0), "速度", 0.01)
        play_moves = parse_bool(payload.get("playMoves", True), "执行移动轨迹", True)
        variance = parse_int(payload.get("variance", 0), "间隔浮动", 0)
        nudge = parse_bool(payload.get("nudge", False), "回位微移")
        nudge_px = parse_int(payload.get("nudgePx", 0), "回位微移", 0)
        start_delay = parse_float(payload.get("startDelay", 0), "启动延迟", 0)
        with self.lock:
            self.state = "Play"
            self.message = "宏执行中"

        self.macro_thread = threading.Thread(
            target=self.macro_worker,
            args=(events, loops, speed, play_moves, variance, nudge, nudge_px, start_delay),
            daemon=True,
        )
        self.macro_thread.start()
        return self.status()

    def macro_worker(
        self,
        events: list[dict],
        loops: int,
        speed: float,
        play_moves: bool,
        variance_ms: int,
        nudge: bool,
        nudge_px: int,
        start_delay: float,
    ) -> None:
        try:
            if start_delay > 0:
                with self.lock:
                    self.message = f"执行准备 {start_delay:g}s"
                if not core.sleep_until_stop(self.macro_stop, start_delay):
                    return
                with self.lock:
                    self.message = "执行中"
            cycle = 0
            while not self.macro_stop.is_set() and (loops == 0 or cycle < loops):
                cycle += 1
                last_t = 0.0
                for event in events:
                    if self.macro_stop.is_set():
                        break
                    if event.get("kind") == "mouse_move" and not play_moves:
                        continue
                    timestamp = float(event.get("t", 0))
                    delay = max(0.0, (timestamp - last_t) / speed)
                    if variance_ms > 0:
                        delay = max(0.001, delay + random.randint(-variance_ms, variance_ms) / 1000)
                    if not core.sleep_until_stop(self.macro_stop, delay):
                        break
                    self.execute_event(event, restore_cursor=not play_moves)
                    if event.get("kind") in {"mouse_up", "wheel", "key_up"}:
                        self.maybe_nudge_cursor(nudge, nudge_px)
                    last_t = timestamp
        except Exception as exc:
            self.set_message(str(exc))
        finally:
            core.safe_release_all_mouse_buttons()
            self.restore_macro_cursor()
            with self.lock:
                self.state = "Ready"
                self.message = "宏执行结束"
            self.macro_stop.set()

    def maybe_nudge_cursor(self, enabled: bool, pixels: int) -> None:
        if not enabled or pixels <= 0 or self.macro_stop.is_set():
            return
        try:
            x, y = core.get_cursor_pos()
            dx, dy = random.choice([(0, -pixels), (0, pixels), (-pixels, 0), (pixels, 0)])
            core.set_cursor_pos(x + dx, y + dy)
            core.sleep_until_stop(self.macro_stop, 0.018)
            core.set_cursor_pos(x, y)
        except Exception as exc:
            self.set_message(str(exc))

    def restore_macro_cursor(self) -> None:
        if self.macro_restore_position is None:
            return
        try:
            core.set_cursor_pos(*self.macro_restore_position)
        finally:
            self.macro_restore_position = None

    def execute_event(self, event: dict, restore_cursor: bool = False) -> None:
        kind = event.get("kind")
        if kind == "mouse_move":
            if not restore_cursor:
                core.set_cursor_pos(int(event["x"]), int(event["y"]))
        elif kind in {"mouse_down", "mouse_up"}:
            if restore_cursor:
                if kind == "mouse_down" and self.macro_restore_position is None:
                    self.macro_restore_position = core.get_cursor_pos()
                core.set_cursor_pos(int(event["x"]), int(event["y"]))
                core.send_button(str(event["button"]), kind == "mouse_down")
                if kind == "mouse_up":
                    self.restore_macro_cursor()
            else:
                core.set_cursor_pos(int(event["x"]), int(event["y"]))
                core.send_button(str(event["button"]), kind == "mouse_down")
        elif kind == "wheel":
            if restore_cursor:
                core.send_wheel_at(int(event["delta"]), int(event["x"]), int(event["y"]))
            else:
                core.set_cursor_pos(int(event["x"]), int(event["y"]))
                core.send_mouse(core.MOUSEEVENTF_WHEEL, int(event["delta"]))
        elif kind == "key_down":
            core.send_key(int(event["vk"]), True)
        elif kind == "key_up":
            core.send_key(int(event["vk"]), False)

    def export_macro(self) -> dict:
        return {"version": 1, "events": self.recorder.get_events()}

    def load_macro(self, payload: dict | list) -> dict:
        events = payload.get("events", []) if isinstance(payload, dict) else payload
        if not isinstance(events, list):
            raise ValueError("宏文件格式不正确")
        self.recorder.set_events(events)
        self.set_message(f"已加载 {len(events)}")
        return self.status()

    def clear_macro(self) -> dict:
        if self.recorder.running.is_set():
            self.recorder.stop()
        self.recorder.clear()
        self.set_message("宏已清空")
        return self.status()

    def close(self) -> None:
        self.stop_all()
        self.hotkeys.stop()
        core.close_mouse_backend()


APP_STATE = ClickerState()


class Handler(BaseHTTPRequestHandler):
    server_version = "CreamGlassClicker/1.0"

    def log_message(self, _format: str, *args) -> None:
        return

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.add_common_headers()
        self.end_headers()

    def do_GET(self) -> None:
        try:
            if self.path == "/api/status":
                self.write_json(APP_STATE.status())
            elif self.path == "/api/hardware/ports":
                port_details = core.list_serial_port_details()
                self.write_json(
                    {
                        "ports": [item["port"] for item in port_details],
                        "portDetails": port_details,
                        "status": APP_STATE.status(),
                    }
                )
            elif self.path == "/api/position":
                x, y = core.get_cursor_pos()
                self.write_json({"x": x, "y": y})
            elif self.path == "/api/vision/snapshot":
                self.write_json(make_screen_snapshot())
            elif self.path == "/api/macro/export":
                self.write_json(APP_STATE.export_macro())
            elif self.path.startswith("/api/"):
                self.write_error(404, "Not found")
            else:
                self.serve_static()
        except Exception as exc:
            self.write_error(500, str(exc))

    def do_POST(self) -> None:
        try:
            payload = self.read_json()
            if self.path == "/api/click/start":
                self.write_json(APP_STATE.start_click(payload))
            elif self.path == "/api/hardware/configure":
                self.write_json(APP_STATE.configure_hardware_mouse(payload))
            elif self.path == "/api/hardware/deploy-pico":
                self.write_json(APP_STATE.deploy_hardware_firmware())
            elif self.path == "/api/hardware/test":
                self.write_json(APP_STATE.test_hardware_mouse())
            elif self.path == "/api/stop":
                self.write_json(APP_STATE.stop_all(trim_trailing_control=True))
            elif self.path == "/api/macro/start-record":
                self.write_json(APP_STATE.start_record())
            elif self.path == "/api/macro/stop-record":
                self.write_json(APP_STATE.stop_record(trim_trailing_control=True))
            elif self.path == "/api/macro/play":
                self.write_json(APP_STATE.play_macro(payload))
            elif self.path == "/api/macro/load":
                self.write_json(APP_STATE.load_macro(payload))
            elif self.path == "/api/macro/clear":
                self.write_json(APP_STATE.clear_macro())
            elif self.path == "/api/dynamic/start":
                self.write_json(APP_STATE.start_dynamic_capture(payload))
            elif self.path == "/api/dynamic/stop":
                self.write_json(APP_STATE.stop_dynamic_capture_api())
            elif self.path == "/api/dynamic/play":
                self.write_json(APP_STATE.play_dynamic(payload))
            elif self.path == "/api/vision/capture-anchor":
                self.write_json(APP_STATE.capture_visual_anchor(payload))
            elif self.path == "/api/vision/test":
                self.write_json(APP_STATE.test_visual_anchor(payload))
            elif self.path == "/api/vision/play":
                self.write_json(APP_STATE.start_visual(payload))
            elif self.path == "/api/vision/batch-play":
                self.write_json(APP_STATE.start_visual_batch(payload))
            else:
                self.write_error(404, "Not found")
        except Exception as exc:
            self.write_error(400, str(exc))

    def read_json(self):
        size = int(self.headers.get("Content-Length", "0") or "0")
        if size <= 0:
            return {}
        return json.loads(self.rfile.read(size).decode("utf-8"))

    def add_common_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")

    def write_json(self, payload: dict) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.add_common_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def write_error(self, status: int, text: str) -> None:
        data = text.encode("utf-8", errors="replace")
        self.send_response(status)
        self.add_common_headers()
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def serve_static(self) -> None:
        if not DIST.exists():
            self.write_error(500, "ui_app/dist 不存在，请先运行 npm run build --prefix ui_app")
            return

        request_path = unquote(urlsplit(self.path).path).strip("/")
        target = DIST / (request_path or "index.html")
        if not target.exists() or target.is_dir():
            target = DIST / "index.html"

        resolved = target.resolve()
        dist_root = DIST.resolve()
        if not resolved.is_relative_to(dist_root):
            self.write_error(403, "Forbidden")
            return

        data = resolved.read_bytes()
        content_type, _ = mimetypes.guess_type(str(resolved))
        self.send_response(200)
        self.add_common_headers()
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def find_port() -> int:
    for port in range(PORT_START, PORT_START + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((HOST, port))
                return port
            except OSError:
                continue
    raise OSError("没有可用端口")


def create_server() -> tuple[ThreadingHTTPServer, int]:
    port = find_port()
    return ThreadingHTTPServer((HOST, port), Handler), port


def main() -> int:
    server, port = create_server()
    print(f"Serving at http://{HOST}:{port}/")
    try:
        server.serve_forever()
    finally:
        APP_STATE.close()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
