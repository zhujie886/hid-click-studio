# -*- coding: utf-8 -*-
"""Compact pink glass launcher UI for the auto clicker."""

from __future__ import annotations

import json
from pathlib import Path
import queue
import random
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import autoclicker as core


PALETTE = {
    "bg": "#fff1f8",
    "bg2": "#ffe3f0",
    "panel": "#fff9fd",
    "panel2": "#ffeef7",
    "line": "#f2abc9",
    "accent": "#ff5fac",
    "accent2": "#ff8bc4",
    "accent_dark": "#b92470",
    "danger": "#ee557e",
    "text": "#43152a",
    "muted": "#8d5570",
    "white": "#ffffff",
}

FONT = ("Microsoft YaHei UI", 10)
FONT_BOLD = ("Microsoft YaHei UI", 10, "bold")
FONT_TITLE = ("Microsoft YaHei UI", 20, "bold")

BUTTONS = {"左键": "left", "右键": "right", "中键": "middle"}
BUTTON_LABELS = {value: key for key, value in BUTTONS.items()}


class PinkAutoClicker:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("粉色连点器")
        self.root.geometry("780x560")
        self.root.minsize(720, 500)
        self.root.configure(bg=PALETTE["bg"])
        self._window_effects()
        self._style()

        self.ui_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.click_stop = threading.Event()
        self.macro_stop = threading.Event()
        self.click_thread: threading.Thread | None = None
        self.macro_thread: threading.Thread | None = None
        self.clicking = False
        self.playing_macro = False
        self.active_page = "quick"

        self.recorder = core.MacroRecorder(
            on_event=lambda count: self.ui_queue.put(("macro_count", count)),
            status_callback=lambda text: self.ui_queue.put(("status", text)),
        )
        self.hotkeys = core.GlobalHotkeys(
            callback=lambda name: self.ui_queue.put(("hotkey", name)),
            status_callback=lambda text: self.ui_queue.put(("status", text)),
        )

        self._vars()
        self._layout()
        self.show_page("quick")
        self.hotkeys.start()
        self.root.after(80, self._poll)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def _window_effects(self) -> None:
        try:
            self.root.attributes("-alpha", 0.985)
        except tk.TclError:
            pass
        try:
            self.root.update_idletasks()
            dwmapi = __import__("ctypes").WinDLL("dwmapi", use_last_error=True)
            ctypes = __import__("ctypes")
            hwnd = ctypes.wintypes.HWND(self.root.winfo_id())
            backdrop = ctypes.c_int(3)
            dwmapi.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(backdrop), ctypes.sizeof(backdrop))
        except Exception:
            pass

    def _style(self) -> None:
        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure(".", font=FONT, foreground=PALETTE["text"])
        style.configure("TFrame", background=PALETTE["panel"])
        style.configure("Root.TFrame", background=PALETTE["bg"])
        style.configure("TLabel", background=PALETTE["panel"], foreground=PALETTE["text"])
        style.configure("Muted.TLabel", background=PALETTE["panel"], foreground=PALETTE["muted"])
        style.configure("Title.TLabel", background=PALETTE["bg"], foreground=PALETTE["accent_dark"], font=FONT_TITLE)
        style.configure("Status.TLabel", background=PALETTE["panel2"], foreground=PALETTE["accent_dark"], font=FONT_BOLD)
        style.configure(
            "TEntry",
            fieldbackground=PALETTE["white"],
            bordercolor=PALETTE["line"],
            lightcolor=PALETTE["white"],
            darkcolor=PALETTE["line"],
            padding=5,
        )
        style.configure(
            "TCombobox",
            fieldbackground=PALETTE["white"],
            background=PALETTE["white"],
            bordercolor=PALETTE["line"],
            arrowcolor=PALETTE["accent_dark"],
            padding=5,
        )
        style.map("TCombobox", fieldbackground=[("readonly", PALETTE["white"])])
        style.configure("TCheckbutton", background=PALETTE["panel"], foreground=PALETTE["text"])
        style.configure("TRadiobutton", background=PALETTE["panel"], foreground=PALETTE["text"])
        style.map("TCheckbutton", background=[("active", PALETTE["panel"])])
        style.map("TRadiobutton", background=[("active", PALETTE["panel"])])
        style.configure(
            "Treeview",
            background=PALETTE["white"],
            fieldbackground=PALETTE["white"],
            foreground=PALETTE["text"],
            rowheight=27,
            bordercolor=PALETTE["line"],
        )
        style.configure(
            "Treeview.Heading",
            background="#ffd5e8",
            foreground=PALETTE["accent_dark"],
            relief="flat",
            font=FONT_BOLD,
        )
        style.map("Treeview", background=[("selected", PALETTE["accent"])], foreground=[("selected", PALETTE["white"])])

    def _vars(self) -> None:
        self.status_var = tk.StringVar(value="F6 开始/停止  F8 录制  F7 回放  F10 停止")
        self.state_var = tk.StringVar(value="就绪")

        self.button_var = tk.StringVar(value="左键")
        self.interval_var = tk.StringVar(value="120")
        self.hold_var = tk.StringVar(value="20")
        self.count_var = tk.StringVar(value="0")
        self.position_mode = tk.StringVar(value="cursor")
        self.x_var = tk.StringVar(value="0")
        self.y_var = tk.StringVar(value="0")
        self.jitter_var = tk.StringVar(value="0")

        self.step_button_var = tk.StringVar(value="左键")
        self.step_interval_var = tk.StringVar(value="150")
        self.step_hold_var = tk.StringVar(value="20")
        self.step_repeats_var = tk.StringVar(value="1")
        self.step_jitter_var = tk.StringVar(value="0")
        self.step_cycles_var = tk.StringVar(value="1")

        self.macro_count_var = tk.StringVar(value="0 个事件")
        self.macro_loop_var = tk.StringVar(value="1")
        self.macro_speed_var = tk.StringVar(value="1.0")
        self.play_moves_var = tk.BooleanVar(value=True)

    def _layout(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(2, weight=1)

        header = tk.Frame(self.root, bg=PALETTE["bg"])
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="粉色连点器", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        self.state_badge = tk.Label(
            header,
            textvariable=self.state_var,
            bg="#ffd5e8",
            fg=PALETTE["accent_dark"],
            font=FONT_BOLD,
            padx=16,
            pady=6,
        )
        self.state_badge.grid(row=0, column=1, sticky="e")

        nav = tk.Frame(self.root, bg=PALETTE["bg"])
        nav.grid(row=1, column=0, sticky="ew", padx=20)
        for index, (key, text) in enumerate(
            [("quick", "快速连点"), ("sequence", "多点"), ("macro", "宏")]
        ):
            button = tk.Button(
                nav,
                text=text,
                command=lambda page=key: self.show_page(page),
                bd=0,
                relief="flat",
                padx=22,
                pady=9,
                font=FONT_BOLD,
                cursor="hand2",
            )
            button.grid(row=0, column=index, sticky="w", padx=(0, 8))
            setattr(self, f"nav_{key}", button)

        self.content = tk.Frame(self.root, bg=PALETTE["bg"])
        self.content.grid(row=2, column=0, sticky="nsew", padx=20, pady=12)
        self.content.columnconfigure(0, weight=1)
        self.content.rowconfigure(0, weight=1)

        self.pages: dict[str, tk.Frame] = {}
        self.pages["quick"] = self._quick_page()
        self.pages["sequence"] = self._sequence_page()
        self.pages["macro"] = self._macro_page()

        status = tk.Frame(self.root, bg=PALETTE["panel2"], highlightthickness=1, highlightbackground=PALETTE["line"])
        status.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 14))
        status.columnconfigure(0, weight=1)
        ttk.Label(status, textvariable=self.status_var, style="Status.TLabel").grid(row=0, column=0, sticky="ew", padx=12, pady=8)

    def _panel(self, parent: tk.Frame) -> tk.Frame:
        panel = tk.Frame(
            parent,
            bg=PALETTE["panel"],
            highlightthickness=1,
            highlightbackground=PALETTE["line"],
            padx=16,
            pady=16,
        )
        return panel

    def _button(self, parent: tk.Frame, text: str, command, danger: bool = False) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=PALETTE["danger"] if danger else PALETTE["accent"],
            fg=PALETTE["white"],
            activebackground="#f7799c" if danger else PALETTE["accent2"],
            activeforeground=PALETTE["white"],
            bd=0,
            relief="flat",
            padx=14,
            pady=9,
            font=FONT_BOLD,
            cursor="hand2",
        )

    def _ghost_button(self, parent: tk.Frame, text: str, command) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg="#ffe2f0",
            fg=PALETTE["accent_dark"],
            activebackground="#ffd2e7",
            activeforeground=PALETTE["accent_dark"],
            bd=0,
            relief="flat",
            padx=12,
            pady=8,
            font=FONT_BOLD,
            cursor="hand2",
        )

    def _entry_row(self, parent: tk.Frame, row: int, text: str, variable: tk.StringVar, width: int = 12) -> ttk.Entry:
        ttk.Label(parent, text=text).grid(row=row, column=0, sticky="w", pady=6, padx=(0, 10))
        entry = ttk.Entry(parent, textvariable=variable, width=width)
        entry.grid(row=row, column=1, sticky="ew", pady=6)
        return entry

    def _quick_page(self) -> tk.Frame:
        page = tk.Frame(self.content, bg=PALETTE["bg"])
        page.columnconfigure(0, weight=1)
        page.columnconfigure(1, weight=1)
        page.rowconfigure(0, weight=1)

        left = self._panel(page)
        right = self._panel(page)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        left.columnconfigure(1, weight=1)
        right.columnconfigure(1, weight=1)

        tk.Label(left, text="点击", bg=PALETTE["panel"], fg=PALETTE["accent_dark"], font=FONT_BOLD).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        ttk.Label(left, text="鼠标键").grid(row=1, column=0, sticky="w", pady=6, padx=(0, 10))
        ttk.Combobox(left, textvariable=self.button_var, values=list(BUTTONS), state="readonly", width=10).grid(row=1, column=1, sticky="ew", pady=6)
        self._entry_row(left, 2, "间隔 ms", self.interval_var)
        self._entry_row(left, 3, "次数", self.count_var)
        self._entry_row(left, 4, "按住 ms", self.hold_var)
        self._entry_row(left, 5, "抖动 px", self.jitter_var)

        tk.Label(right, text="位置", bg=PALETTE["panel"], fg=PALETTE["accent_dark"], font=FONT_BOLD).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        ttk.Radiobutton(right, text="跟随鼠标", variable=self.position_mode, value="cursor").grid(row=1, column=0, columnspan=2, sticky="w", pady=6)
        ttk.Radiobutton(right, text="固定坐标", variable=self.position_mode, value="fixed").grid(row=2, column=0, columnspan=2, sticky="w", pady=6)
        self._entry_row(right, 3, "X", self.x_var)
        self._entry_row(right, 4, "Y", self.y_var)
        self._ghost_button(right, "取当前坐标", self.capture_position).grid(row=5, column=0, columnspan=2, sticky="ew", pady=(8, 14))
        self._button(right, "开始 F6", self.toggle_clicking).grid(row=6, column=0, sticky="ew", padx=(0, 6))
        self._button(right, "停止 F10", self.stop_all, danger=True).grid(row=6, column=1, sticky="ew", padx=(6, 0))
        return page

    def _sequence_page(self) -> tk.Frame:
        page = tk.Frame(self.content, bg=PALETTE["bg"])
        page.columnconfigure(0, weight=1)
        page.rowconfigure(1, weight=1)

        top = self._panel(page)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        for col in range(10):
            top.columnconfigure(col, weight=1 if col in {1, 3, 5, 7, 9} else 0)
        ttk.Label(top, text="按钮").grid(row=0, column=0, sticky="w", padx=(0, 6))
        ttk.Combobox(top, textvariable=self.step_button_var, values=list(BUTTONS), state="readonly", width=8).grid(row=0, column=1, sticky="ew", padx=(0, 8))
        ttk.Label(top, text="间隔").grid(row=0, column=2, sticky="w", padx=(0, 6))
        ttk.Entry(top, textvariable=self.step_interval_var, width=8).grid(row=0, column=3, sticky="ew", padx=(0, 8))
        ttk.Label(top, text="重复").grid(row=0, column=4, sticky="w", padx=(0, 6))
        ttk.Entry(top, textvariable=self.step_repeats_var, width=8).grid(row=0, column=5, sticky="ew", padx=(0, 8))
        ttk.Label(top, text="循环").grid(row=0, column=6, sticky="w", padx=(0, 6))
        ttk.Entry(top, textvariable=self.step_cycles_var, width=8).grid(row=0, column=7, sticky="ew", padx=(0, 8))
        self._ghost_button(top, "添加当前点", self.add_current_step).grid(row=0, column=8, sticky="ew", padx=(0, 8))
        self._button(top, "开始序列", self.start_sequence).grid(row=0, column=9, sticky="ew")

        mid = self._panel(page)
        mid.grid(row=1, column=0, sticky="nsew")
        mid.columnconfigure(0, weight=1)
        mid.rowconfigure(0, weight=1)
        columns = ("x", "y", "button", "interval", "repeats")
        self.step_tree = ttk.Treeview(mid, columns=columns, show="headings", height=8)
        for col, title, width in [
            ("x", "X", 80),
            ("y", "Y", 80),
            ("button", "按钮", 80),
            ("interval", "间隔", 90),
            ("repeats", "重复", 80),
        ]:
            self.step_tree.heading(col, text=title)
            self.step_tree.column(col, width=width, anchor="center")
        self.step_tree.grid(row=0, column=0, sticky="nsew")
        controls = tk.Frame(mid, bg=PALETTE["panel"])
        controls.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        controls.columnconfigure(0, weight=1)
        controls.columnconfigure(1, weight=1)
        controls.columnconfigure(2, weight=1)
        self._ghost_button(controls, "删除选中", self.delete_steps).grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self._ghost_button(controls, "清空", self.clear_steps).grid(row=0, column=1, sticky="ew", padx=6)
        self._button(controls, "停止", self.stop_all, danger=True).grid(row=0, column=2, sticky="ew", padx=(6, 0))
        return page

    def _macro_page(self) -> tk.Frame:
        page = tk.Frame(self.content, bg=PALETTE["bg"])
        page.columnconfigure(0, weight=1)
        page.rowconfigure(1, weight=1)

        top = self._panel(page)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        for col in range(8):
            top.columnconfigure(col, weight=1 if col in {1, 3, 7} else 0)
        ttk.Label(top, textvariable=self.macro_count_var).grid(row=0, column=0, sticky="w", padx=(0, 14))
        ttk.Label(top, text="循环").grid(row=0, column=1, sticky="e", padx=(0, 6))
        ttk.Entry(top, textvariable=self.macro_loop_var, width=8).grid(row=0, column=2, sticky="ew", padx=(0, 10))
        ttk.Label(top, text="速度").grid(row=0, column=3, sticky="e", padx=(0, 6))
        ttk.Entry(top, textvariable=self.macro_speed_var, width=8).grid(row=0, column=4, sticky="ew", padx=(0, 10))
        ttk.Checkbutton(top, text="轨迹", variable=self.play_moves_var).grid(row=0, column=5, sticky="w", padx=(0, 10))
        self._button(top, "录制 F8", self.toggle_recording).grid(row=0, column=6, sticky="ew", padx=(0, 8))
        self._button(top, "回放 F7", self.play_macro).grid(row=0, column=7, sticky="ew")

        mid = self._panel(page)
        mid.grid(row=1, column=0, sticky="nsew")
        mid.columnconfigure(0, weight=1)
        mid.rowconfigure(0, weight=1)
        self.macro_list = tk.Listbox(
            mid,
            bg=PALETTE["white"],
            fg=PALETTE["text"],
            selectbackground=PALETTE["accent"],
            selectforeground=PALETTE["white"],
            bd=0,
            highlightthickness=1,
            highlightbackground=PALETTE["line"],
            font=("Microsoft YaHei UI", 9),
        )
        self.macro_list.grid(row=0, column=0, sticky="nsew")
        controls = tk.Frame(mid, bg=PALETTE["panel"])
        controls.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        for col in range(4):
            controls.columnconfigure(col, weight=1)
        self._ghost_button(controls, "保存", self.save_macro).grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self._ghost_button(controls, "加载", self.load_macro).grid(row=0, column=1, sticky="ew", padx=6)
        self._ghost_button(controls, "清空", self.clear_macro).grid(row=0, column=2, sticky="ew", padx=6)
        self._button(controls, "停止", self.stop_all, danger=True).grid(row=0, column=3, sticky="ew", padx=(6, 0))
        return page

    def show_page(self, page_name: str) -> None:
        self.active_page = page_name
        for page in self.pages.values():
            page.grid_remove()
        self.pages[page_name].grid(row=0, column=0, sticky="nsew")
        for key in ("quick", "sequence", "macro"):
            button = getattr(self, f"nav_{key}")
            selected = key == page_name
            button.configure(
                bg=PALETTE["accent"] if selected else "#ffe2f0",
                fg=PALETTE["white"] if selected else PALETTE["accent_dark"],
                activebackground=PALETTE["accent2"] if selected else "#ffd2e7",
            )

    def parse_int(self, value: str, label: str, minimum: int = 0) -> int:
        try:
            number = int(value.strip())
        except ValueError as exc:
            raise ValueError(f"{label} 必须是整数") from exc
        if number < minimum:
            raise ValueError(f"{label} 不能小于 {minimum}")
        return number

    def parse_float(self, value: str, label: str, minimum: float = 0.01) -> float:
        try:
            number = float(value.strip())
        except ValueError as exc:
            raise ValueError(f"{label} 必须是数字") from exc
        if number < minimum:
            raise ValueError(f"{label} 不能小于 {minimum}")
        return number

    def set_status(self, text: str) -> None:
        self.status_var.set(text)

    def capture_position(self) -> None:
        try:
            x, y = core.get_cursor_pos()
        except OSError as exc:
            messagebox.showerror("取坐标失败", str(exc))
            return
        self.x_var.set(str(x))
        self.y_var.set(str(y))
        self.position_mode.set("fixed")
        self.set_status(f"坐标：{x}, {y}")

    def toggle_clicking(self) -> None:
        if self.clicking:
            self.stop_all()
        else:
            self.start_quick_clicking()

    def start_quick_clicking(self) -> None:
        try:
            config = {
                "button": BUTTONS[self.button_var.get()],
                "interval": self.parse_int(self.interval_var.get(), "间隔", 1),
                "hold": self.parse_int(self.hold_var.get(), "按住", 0),
                "count": self.parse_int(self.count_var.get(), "次数", 0),
                "fixed": self.position_mode.get() == "fixed",
                "x": self.parse_int(self.x_var.get(), "X", 0),
                "y": self.parse_int(self.y_var.get(), "Y", 0),
                "jitter": self.parse_int(self.jitter_var.get(), "抖动", 0),
            }
        except ValueError as exc:
            messagebox.showerror("参数错误", str(exc))
            return
        self._start_click_worker(self._quick_worker, config)

    def start_sequence(self) -> None:
        steps = self.read_steps()
        if not steps:
            self.set_status("先添加至少一个点")
            return
        try:
            cycles = self.parse_int(self.step_cycles_var.get(), "循环", 0)
        except ValueError as exc:
            messagebox.showerror("参数错误", str(exc))
            return
        self._start_click_worker(self._sequence_worker, {"steps": steps, "cycles": cycles})

    def _start_click_worker(self, target, config: dict) -> None:
        if self.clicking:
            self.stop_all()
            time.sleep(0.05)
        self.click_stop.clear()
        self.clicking = True
        self.state_var.set("运行中")
        self.click_thread = threading.Thread(target=target, args=(config,), daemon=True)
        self.click_thread.start()

    def _quick_worker(self, config: dict) -> None:
        done = 0
        try:
            while not self.click_stop.is_set() and (config["count"] == 0 or done < config["count"]):
                if config["fixed"]:
                    x, y = self.jitter(config["x"], config["y"], config["jitter"])
                    core.set_cursor_pos(x, y)
                core.send_click(config["button"], config["hold"])
                done += 1
                if done % 5 == 0 or config["count"]:
                    total = "" if config["count"] == 0 else f" / {config['count']}"
                    self.ui_queue.put(("state", f"{done}{total}"))
                if not core.sleep_until_stop(self.click_stop, config["interval"] / 1000):
                    break
        except Exception as exc:
            self.ui_queue.put(("status", f"连点失败：{exc}"))
        finally:
            self.ui_queue.put(("click_done", None))

    def _sequence_worker(self, config: dict) -> None:
        cycles = config["cycles"]
        steps = config["steps"]
        done = 0
        cycle = 0
        try:
            while not self.click_stop.is_set() and (cycles == 0 or cycle < cycles):
                cycle += 1
                for step in steps:
                    for _ in range(step["repeats"]):
                        if self.click_stop.is_set():
                            break
                        x, y = self.jitter(step["x"], step["y"], step["jitter"])
                        core.set_cursor_pos(x, y)
                        core.send_click(step["button"], step["hold"])
                        done += 1
                        self.ui_queue.put(("state", f"第 {cycle} 轮 · {done}"))
                        if not core.sleep_until_stop(self.click_stop, step["interval"] / 1000):
                            break
        except Exception as exc:
            self.ui_queue.put(("status", f"序列失败：{exc}"))
        finally:
            self.ui_queue.put(("click_done", None))

    @staticmethod
    def jitter(x: int, y: int, value: int) -> tuple[int, int]:
        if value <= 0:
            return x, y
        return x + random.randint(-value, value), y + random.randint(-value, value)

    def add_current_step(self) -> None:
        try:
            x, y = core.get_cursor_pos()
            interval = self.parse_int(self.step_interval_var.get(), "间隔", 1)
            repeats = self.parse_int(self.step_repeats_var.get(), "重复", 1)
        except (OSError, ValueError) as exc:
            messagebox.showerror("添加失败", str(exc))
            return
        self.step_tree.insert("", "end", values=(x, y, self.step_button_var.get(), interval, repeats))
        self.set_status(f"已添加：{x}, {y}")

    def read_steps(self) -> list[dict]:
        steps = []
        hold = self.parse_int(self.step_hold_var.get(), "按住", 0)
        jitter = self.parse_int(self.step_jitter_var.get(), "抖动", 0)
        for item_id in self.step_tree.get_children():
            x, y, button, interval, repeats = self.step_tree.item(item_id, "values")
            steps.append(
                {
                    "x": int(x),
                    "y": int(y),
                    "button": BUTTONS[str(button)],
                    "interval": int(interval),
                    "repeats": int(repeats),
                    "hold": hold,
                    "jitter": jitter,
                }
            )
        return steps

    def delete_steps(self) -> None:
        for item_id in self.step_tree.selection():
            self.step_tree.delete(item_id)

    def clear_steps(self) -> None:
        for item_id in self.step_tree.get_children():
            self.step_tree.delete(item_id)

    def toggle_recording(self) -> None:
        if self.recorder.running.is_set():
            events = self.recorder.stop()
            self.macro_count_var.set(f"{len(events)} 个事件")
            self.refresh_macro_list()
            self.state_var.set("就绪")
            self.set_status("录制已停止")
            return
        if self.playing_macro:
            self.set_status("回放中不能录制")
            return
        self.recorder.start()
        self.state_var.set("录制中")
        self.refresh_macro_list()
        self.set_status("正在录制")

    def play_macro(self) -> None:
        if self.playing_macro:
            self.stop_all()
            return
        events = self.recorder.get_events()
        if not events:
            self.set_status("没有宏")
            return
        try:
            loops = self.parse_int(self.macro_loop_var.get(), "循环", 0)
            speed = self.parse_float(self.macro_speed_var.get(), "速度", 0.01)
        except ValueError as exc:
            messagebox.showerror("参数错误", str(exc))
            return
        if self.recorder.running.is_set():
            self.recorder.stop()
        self.macro_stop.clear()
        self.playing_macro = True
        self.state_var.set("回放中")
        self.macro_thread = threading.Thread(
            target=self._macro_worker,
            args=(events, loops, speed, self.play_moves_var.get()),
            daemon=True,
        )
        self.macro_thread.start()

    def _macro_worker(self, events: list[dict], loops: int, speed: float, play_moves: bool) -> None:
        try:
            cycle = 0
            while not self.macro_stop.is_set() and (loops == 0 or cycle < loops):
                cycle += 1
                last_t = 0.0
                for event in events:
                    if self.macro_stop.is_set():
                        break
                    if event.get("kind") == "mouse_move" and not play_moves:
                        continue
                    timestamp = float(event.get("t", 0.0))
                    if not core.sleep_until_stop(self.macro_stop, max(0.0, timestamp - last_t) / speed):
                        break
                    self.execute_event(event)
                    last_t = timestamp
            self.ui_queue.put(("macro_done", None))
        except Exception as exc:
            self.ui_queue.put(("status", f"宏失败：{exc}"))
            self.ui_queue.put(("macro_done", None))

    @staticmethod
    def execute_event(event: dict) -> None:
        kind = event.get("kind")
        if kind == "mouse_move":
            core.set_cursor_pos(int(event["x"]), int(event["y"]))
        elif kind in {"mouse_down", "mouse_up"}:
            core.set_cursor_pos(int(event["x"]), int(event["y"]))
            core.send_button(str(event["button"]), kind == "mouse_down")
        elif kind == "wheel":
            core.set_cursor_pos(int(event["x"]), int(event["y"]))
            core.send_mouse(core.MOUSEEVENTF_WHEEL, int(event["delta"]))
        elif kind == "key_down":
            core.send_key(int(event["vk"]), True)
        elif kind == "key_up":
            core.send_key(int(event["vk"]), False)

    def refresh_macro_list(self) -> None:
        events = self.recorder.get_events()
        self.macro_list.delete(0, tk.END)
        for event in events[-160:]:
            self.macro_list.insert(tk.END, self.describe_event(event))

    @staticmethod
    def describe_event(event: dict) -> str:
        kind = event.get("kind", "")
        t = event.get("t", 0)
        if kind in {"mouse_down", "mouse_up", "mouse_move"}:
            button = BUTTON_LABELS.get(str(event.get("button")), "")
            return f"{t:>6}  {kind:<10}  {event.get('x')}, {event.get('y')} {button}"
        if kind == "wheel":
            return f"{t:>6}  wheel       {event.get('delta')}"
        if kind in {"key_down", "key_up"}:
            return f"{t:>6}  {kind:<10}  VK {event.get('vk')}"
        return f"{t:>6}  {kind}"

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
        Path(path).write_text(json.dumps({"version": 1, "events": events}, ensure_ascii=False, indent=2), encoding="utf-8")
        self.set_status("宏已保存")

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
            self.macro_count_var.set(f"{len(events)} 个事件")
            self.refresh_macro_list()
            self.set_status("宏已加载")
        except Exception as exc:
            messagebox.showerror("加载失败", str(exc))

    def clear_macro(self) -> None:
        if self.recorder.running.is_set():
            self.recorder.stop()
        self.recorder.clear()
        self.macro_count_var.set("0 个事件")
        self.refresh_macro_list()
        self.set_status("宏已清空")

    def stop_all(self) -> None:
        self.click_stop.set()
        self.macro_stop.set()
        if self.recorder.running.is_set():
            self.recorder.stop()
        self.clicking = False
        self.playing_macro = False
        self.state_var.set("就绪")
        self.set_status("已停止")

    def _poll(self) -> None:
        while True:
            try:
                kind, payload = self.ui_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "status":
                self.set_status(str(payload))
            elif kind == "state":
                self.state_var.set(str(payload))
            elif kind == "click_done":
                self.clicking = False
                self.state_var.set("就绪")
            elif kind == "macro_done":
                self.playing_macro = False
                self.state_var.set("就绪")
                self.set_status("宏回放结束")
            elif kind == "macro_count":
                self.macro_count_var.set(f"{payload} 个事件")
                self.refresh_macro_list()
            elif kind == "hotkey":
                self._hotkey(str(payload))
        self.root.after(80, self._poll)

    def _hotkey(self, name: str) -> None:
        if name == "toggle_clicker":
            self.toggle_clicking()
        elif name == "toggle_record":
            self.toggle_recording()
        elif name == "play_macro":
            self.play_macro()
        elif name == "stop_all":
            self.stop_all()

    def close(self) -> None:
        self.stop_all()
        self.hotkeys.stop()
        self.root.destroy()


def main() -> int:
    root = tk.Tk()
    PinkAutoClicker(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
