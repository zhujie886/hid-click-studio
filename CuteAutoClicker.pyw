# -*- coding: utf-8 -*-
"""Cute pastel glass UI for the auto clicker."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import math
from pathlib import Path
import queue
import random
import threading
import time
import tkinter as tk
from tkinter import filedialog

import autoclicker as core


P = {
    "cream": "#fff8ee",
    "cream2": "#fff2df",
    "milk": "#fffdf8",
    "glass": "#fffaf4",
    "glass2": "#fff7fb",
    "pink": "#f7b8d0",
    "pink2": "#f8d8e6",
    "blue": "#b9dff2",
    "yellow": "#f7e6a8",
    "purple": "#d9c9f2",
    "mint": "#cbead8",
    "text": "#5a3a4b",
    "soft": "#9a7688",
    "line": "#f0d7df",
    "white": "#ffffff",
    "shadow": "#ead3dc",
    "shadow2": "#f6e2ea",
    "hot": "#ef8fba",
    "danger": "#eaa0a0",
}

FONT = ("Microsoft YaHei UI", 10)
FONT_ROUND = ("Microsoft YaHei UI", 10, "bold")
FONT_TITLE = ("Microsoft YaHei UI", 22, "bold")
BUTTON_TEXT = {"left": "左", "right": "右", "middle": "中"}
BUTTON_LABELS = {"left": "左键", "right": "右键", "middle": "中键"}


def rounded_rect(canvas: tk.Canvas, x1: int, y1: int, x2: int, y2: int, r: int, **kwargs) -> int:
    points = [
        x1 + r,
        y1,
        x2 - r,
        y1,
        x2,
        y1,
        x2,
        y1 + r,
        x2,
        y2 - r,
        x2,
        y2,
        x2 - r,
        y2,
        x1 + r,
        y2,
        x1,
        y2,
        x1,
        y2 - r,
        x1,
        y1 + r,
        x1,
        y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=24, **kwargs)


class SoftEntry(tk.Frame):
    def __init__(self, master, textvariable: tk.StringVar, width: int = 96):
        super().__init__(master, bg=P["glass"], width=width, height=38)
        self.w = width
        self.focused = False
        self.pack_propagate(False)
        self.canvas = tk.Canvas(self, width=width, height=38, bg=P["glass"], highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.entry = tk.Entry(
            self.canvas,
            textvariable=textvariable,
            bd=0,
            bg=P["white"],
            fg=P["text"],
            insertbackground=P["hot"],
            font=FONT_ROUND,
            justify="center",
        )
        self.draw()
        self.canvas.create_window(width // 2, 21, window=self.entry, width=width - 22, height=24)
        self.entry.bind("<FocusIn>", self.focus_in)
        self.entry.bind("<FocusOut>", self.focus_out)

    def draw(self) -> None:
        self.canvas.delete("shape")
        if self.focused:
            rounded_rect(self.canvas, 0, 1, self.w, 38, 20, fill="#fde5f2", outline="", tags="shape")
            rounded_rect(self.canvas, 1, 2, self.w - 1, 37, 19, fill="#e8f6ff", outline="", tags="shape")
        rounded_rect(self.canvas, 2, 4, self.w - 2, 36, 18, fill=P["white"], outline=P["line"], tags="shape")
        rounded_rect(self.canvas, 7, 6, self.w - 7, 18, 11, fill=P["glass2"], outline="", tags="shape")
        rounded_rect(self.canvas, 12, 30, self.w - 12, 34, 5, fill="#fff0bd", outline="", tags="shape")
        self.canvas.tag_lower("shape")

    def focus_in(self, _event=None) -> None:
        self.focused = True
        self.draw()

    def focus_out(self, _event=None) -> None:
        self.focused = False
        self.draw()


class JellyButton(tk.Canvas):
    def __init__(
        self,
        master,
        text: str,
        command,
        width: int = 132,
        height: int = 46,
        fill: str = P["pink"],
        fill2: str = P["pink2"],
        fg: str = P["text"],
    ):
        super().__init__(master, width=width, height=height + 8, bg=P["glass"], highlightthickness=0, cursor="hand2")
        self.text = text
        self.command = command
        self.w = width
        self.h = height
        self.fill = fill
        self.fill2 = fill2
        self.fg = fg
        self.pressed = False
        self.hover = False
        self._draw(0)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)

    def _draw(self, offset: int) -> None:
        self.delete("all")
        glow = P["white"] if self.hover else "#fff0f6"
        shadow_y = 12 if self.pressed else (10 if self.hover else 8)
        shadow_x = 13 if self.pressed else 7
        body_fill = self.fill if not self.pressed else self._darken(self.fill, 0.92)
        top_fill = self.fill2 if not self.pressed else self._darken(self.fill2, 0.9)
        rounded_rect(self, shadow_x, shadow_y, self.w - shadow_x + 2, self.h + 5, 23, fill="#e8c9d6", outline="")
        if self.hover and not self.pressed:
            rounded_rect(self, 0, 0, self.w, self.h + 3, 25, fill="#fff7fb", outline="")
        rounded_rect(self, 4, 4 + offset, self.w - 4, self.h + offset, 22, fill=glow, outline="")
        rounded_rect(self, 6, 6 + offset, self.w - 6, self.h - 2 + offset, 21, fill=body_fill, outline="")
        rounded_rect(self, 10, 8 + offset, self.w - 10, 23 + offset, 14, fill=top_fill, outline="")
        if self.pressed:
            rounded_rect(self, 18, 17 + offset, self.w - 18, self.h - 10 + offset, 16, fill="#d98cac", outline="")
            rounded_rect(self, 22, 18 + offset, self.w - 22, self.h - 17 + offset, 12, fill=body_fill, outline="")
        self.create_text(self.w // 2, self.h // 2 + offset + 1, text=self.text, fill=self.fg, font=FONT_ROUND)

    @staticmethod
    def _darken(color: str, amount: float) -> str:
        color = color.lstrip("#")
        r = int(int(color[0:2], 16) * amount)
        g = int(int(color[2:4], 16) * amount)
        b = int(int(color[4:6], 16) * amount)
        return f"#{r:02x}{g:02x}{b:02x}"

    def _enter(self, _event) -> None:
        self.hover = True
        self._draw(-2)

    def _leave(self, _event) -> None:
        self.hover = False
        self.pressed = False
        self._draw(0)

    def _press(self, _event) -> None:
        self.pressed = True
        self._draw(3)

    def _release(self, _event) -> None:
        was_pressed = self.pressed
        self.pressed = False
        self._draw(-2 if self.hover else 0)
        if was_pressed and self.command:
            self.command()


class BubbleSwitch(tk.Canvas):
    def __init__(self, master, variable: tk.BooleanVar, command=None):
        super().__init__(master, width=66, height=36, bg=P["glass"], highlightthickness=0, cursor="hand2")
        self.variable = variable
        self.command = command
        self.bind("<Button-1>", self.toggle)
        self.draw()

    def draw(self, knob_x: int | None = None, trail_from: int | None = None) -> None:
        self.delete("all")
        on = self.variable.get()
        if knob_x is None:
            knob_x = 42 if on else 18
        fill = P["blue"] if on else P["pink2"]
        rounded_rect(self, 3, 5, 63, 33, 15, fill="#fffdfb", outline=P["white"])
        rounded_rect(self, 5, 7, 61, 31, 14, fill=fill, outline="#f2dfe7")
        rounded_rect(self, 10, 8, 56, 17, 10, fill="#fff8fc", outline="")
        if trail_from is not None:
            x1, x2 = sorted((trail_from, knob_x))
            rounded_rect(self, x1, 11, x2 + 8, 26, 10, fill="#fff6cf", outline="")
            rounded_rect(self, x1 + 4, 13, x2 + 4, 21, 8, fill="#f6d9ed", outline="")
        self.create_oval(knob_x - 13, 5, knob_x + 13, 31, fill=P["white"], outline="#ead6df", width=1)
        self.create_oval(knob_x - 7, 9, knob_x + 1, 17, fill="#fff6fb", outline="")

    def toggle(self, _event=None) -> None:
        start = 42 if self.variable.get() else 18
        self.variable.set(not self.variable.get())
        end = 42 if self.variable.get() else 18
        overshoot = end + (3 if end > start else -3)
        positions = []
        for i in range(9):
            t = i / 8
            eased = 1 - (1 - t) * (1 - t)
            positions.append(int(start + (overshoot - start) * eased))
        positions.extend([end - (1 if end > start else -1), end])
        for i, x in enumerate(positions):
            self.after(i * 16, lambda value=x, trail=start: self.draw(value, trail))
        if self.command:
            self.command()


class ChoicePills(tk.Frame):
    def __init__(self, master, variable: tk.StringVar, values: list[tuple[str, str]]):
        super().__init__(master, bg=P["glass"])
        self.variable = variable
        self.buttons: dict[str, tk.Canvas] = {}
        for index, (value, label) in enumerate(values):
            button = tk.Canvas(self, width=54, height=38, bg=P["glass"], highlightthickness=0, cursor="hand2")
            button.grid(row=0, column=index, padx=(0, 8))
            button.bind("<Button-1>", lambda _event, item=value: self.select(item))
            self.buttons[value] = button
        self.draw()

    def select(self, value: str) -> None:
        self.variable.set(value)
        self.draw()

    def draw(self) -> None:
        for value, button in self.buttons.items():
            button.delete("all")
            selected = self.variable.get() == value
            fill = P["yellow"] if selected else P["white"]
            outline = P["hot"] if selected else P["line"]
            rounded_rect(button, 4, 5, 50, 34, 15, fill=fill, outline=outline)
            button.create_text(27, 20, text=BUTTON_TEXT.get(value, value), fill=P["text"], font=FONT_ROUND)


class GlassCard(tk.Canvas):
    def __init__(self, master, title: str, width: int, height: int, tint: str = P["pink2"]):
        super().__init__(master, width=width, height=height, bg=P["cream"], highlightthickness=0)
        self.w = width
        self.h = height
        self.title = title
        self.tint = tint
        self.inner = tk.Frame(self, bg=P["glass"])
        self.window = self.create_window(22, 58, anchor="nw", window=self.inner, width=width - 44, height=height - 78)
        self.hover = False
        self.draw(0)
        self.tag_lower("shape")
        self.bind("<Enter>", self.enter)
        self.bind("<Leave>", self.leave)
        self.inner.bind("<Enter>", self.enter)
        self.inner.bind("<Leave>", self.leave)

    def draw(self, lift: int) -> None:
        self.delete("shape")
        if self.hover:
            rounded_rect(self, 3, 4, self.w - 3, self.h - 6, 39, fill="#fff2fb", outline="", tags="shape")
            rounded_rect(self, 8, 12, self.w - 4, self.h - 4, 38, fill="#ead4df", outline="", tags="shape")
            rounded_rect(self, 14, 22, self.w, self.h + 1, 36, fill="#f2dde8", outline="", tags="shape")
        else:
            rounded_rect(self, 12, 18, self.w - 6, self.h - 2, 36, fill="#edd4df", outline="", tags="shape")
            rounded_rect(self, 18, 27, self.w - 12, self.h + 4, 34, fill="#f4e2ea", outline="", tags="shape")
        rounded_rect(self, 5, 5 + lift, self.w - 8, self.h - 12 + lift, 38, fill=P["white"], outline="", tags="shape")
        rounded_rect(self, 8, 8 + lift, self.w - 11, self.h - 15 + lift, 36, fill=P["glass"], outline=P["white"], tags="shape")
        rounded_rect(self, 13, 14 + lift, self.w - 16, self.h - 22 + lift, 30, fill=P["glass2"], outline=P["line"], tags="shape")
        rounded_rect(self, 18, 20 + lift, self.w - 22, 56 + lift, 18, fill="#fffefd", outline="", tags="shape")
        rounded_rect(self, 24, 20 + lift, 112, 42 + lift, 12, fill=self.tint, outline="", tags="shape")
        self.create_text(68, 31 + lift, text=self.title, fill=P["text"], font=FONT_ROUND, tags="shape")
        self.create_oval(self.w - 52, 22 + lift, self.w - 38, 36 + lift, fill=P["blue"], outline="", tags="shape")
        self.create_oval(self.w - 35, 27 + lift, self.w - 26, 36 + lift, fill=P["yellow"], outline="", tags="shape")
        self.coords(self.window, 22, 58 + lift)
        self.tag_lower("shape")

    def enter(self, _event=None) -> None:
        self.hover = True
        self.draw(-2)

    def leave(self, _event=None) -> None:
        self.hover = False
        self.draw(0)


class CuteTab(tk.Canvas):
    def __init__(self, master, icon: str, label: str, command, width: int = 92):
        super().__init__(master, width=width, height=58, bg=P["milk"], highlightthickness=0, cursor="hand2")
        self.icon = icon
        self.label = label
        self.command = command
        self.selected = False
        self.font_size = 10
        self.y_offset = 0
        self.bind("<Button-1>", self.click)
        self.draw()

    def draw(self) -> None:
        self.delete("all")
        fill = P["purple"] if self.selected else "#fffdf9"
        outline = P["white"] if self.selected else "#f5e6ec"
        text = P["text"] if self.selected else "#c7a9b7"
        glow = P["pink2"] if self.selected else "#fff7fb"
        if self.selected:
            rounded_rect(self, 2, 4 + self.y_offset, 90, 55 + self.y_offset, 25, fill=glow, outline="")
        rounded_rect(self, 6, 6 + self.y_offset, 86, 52 + self.y_offset, 23, fill=fill, outline=outline)
        self.create_text(43, 21 + self.y_offset, text=self.icon, fill=text, font=("Microsoft YaHei UI", self.font_size + 2, "bold"))
        self.create_text(43, 39 + self.y_offset, text=self.label, fill=text, font=("Microsoft YaHei UI", self.font_size, "bold"))

    def set_selected(self, selected: bool) -> None:
        self.selected = selected
        self.draw()

    def click(self, _event=None) -> None:
        self.command()
        frames = [(12, -4), (11, 2), (10, 0)]
        for i, (size, y) in enumerate(frames):
            self.after(i * 70, lambda s=size, offset=y: self._animate(s, offset))

    def _animate(self, size: int, offset: int) -> None:
        self.font_size = size
        self.y_offset = offset
        self.draw()


class CuteAutoClicker:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("奶油连点器")
        self.root.geometry("840x620")
        self.root.minsize(790, 580)
        self.root.configure(bg=P["cream"])
        self._window_effects()

        self.ui_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.click_stop = threading.Event()
        self.macro_stop = threading.Event()
        self.clicking = False
        self.playing_macro = False
        self.active_page = "quick"
        self.steps_data: list[dict] = []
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
        self.root.after(80, self.poll)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def _window_effects(self) -> None:
        try:
            self.root.attributes("-alpha", 0.992)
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

    def _vars(self) -> None:
        self.status_var = tk.StringVar(value="F6 / F8 / F7 / F10")
        self.state_var = tk.StringVar(value="Ready")
        self.button_var = tk.StringVar(value="left")
        self.interval_var = tk.StringVar(value="120")
        self.count_var = tk.StringVar(value="0")
        self.hold_var = tk.StringVar(value="20")
        self.jitter_var = tk.StringVar(value="0")
        self.fixed_var = tk.BooleanVar(value=False)
        self.x_var = tk.StringVar(value="0")
        self.y_var = tk.StringVar(value="0")

        self.step_button_var = tk.StringVar(value="left")
        self.step_interval_var = tk.StringVar(value="150")
        self.step_repeats_var = tk.StringVar(value="1")
        self.step_cycles_var = tk.StringVar(value="1")
        self.step_hold_var = tk.StringVar(value="20")
        self.step_jitter_var = tk.StringVar(value="0")

        self.macro_count_var = tk.StringVar(value="0")
        self.macro_loop_var = tk.StringVar(value="1")
        self.macro_speed_var = tk.StringVar(value="1.0")
        self.play_moves_var = tk.BooleanVar(value=True)

    def _layout(self) -> None:
        self.bg = tk.Canvas(self.root, bg=P["cream"], highlightthickness=0)
        self.bg.place(x=0, y=0, relwidth=1, relheight=1)
        self.bg.bind("<Configure>", self.draw_background)

        header = tk.Frame(self.root, bg=P["cream"])
        header.place(x=34, y=24, width=770, height=72)
        tk.Label(header, text="奶油连点器", bg=P["cream"], fg=P["text"], font=FONT_TITLE).pack(side="left")
        self.status_chip = tk.Label(
            header,
            textvariable=self.state_var,
            bg=P["yellow"],
            fg=P["text"],
            font=FONT_ROUND,
            padx=18,
            pady=8,
        )
        self.status_chip.pack(side="right", pady=8)

        self.content = tk.Frame(self.root, bg=P["cream"])
        self.content.place(x=34, y=104, width=770, height=408)

        self.pages = {
            "quick": self.quick_page(),
            "multi": self.multi_page(),
            "macro": self.macro_page(),
        }

        self.bottom = tk.Canvas(self.root, width=462, height=76, bg=P["cream"], highlightthickness=0)
        self.bottom.place(relx=0.5, y=528, anchor="n")
        rounded_rect(self.bottom, 8, 8, 454, 70, 31, fill="#f9e9ef", outline=P["white"])
        rounded_rect(self.bottom, 16, 14, 446, 63, 26, fill=P["milk"], outline=P["line"])
        tab_frame = tk.Frame(self.bottom, bg=P["milk"])
        self.bottom.create_window(231, 39, window=tab_frame, width=330, height=60)
        self.tabs = {
            "quick": CuteTab(tab_frame, "●", "点", lambda: self.show_page("quick")),
            "multi": CuteTab(tab_frame, "◆", "多", lambda: self.show_page("multi")),
            "macro": CuteTab(tab_frame, "◎", "宏", lambda: self.show_page("macro")),
        }
        for index, tab in enumerate(self.tabs.values()):
            tab.grid(row=0, column=index, padx=5)

        self.status_line = tk.Label(
            self.root,
            textvariable=self.status_var,
            bg=P["cream"],
            fg=P["soft"],
            font=("Microsoft YaHei UI", 9, "bold"),
        )
        self.status_line.place(x=34, y=582, width=770, height=24)

    def draw_background(self, event) -> None:
        self.bg.delete("all")
        w, h = max(event.width, 1), max(event.height, 1)
        for y in range(h):
            ratio = y / h
            r = int(255)
            g = int(248 - 8 * ratio)
            b = int(238 + 8 * ratio)
            self.bg.create_line(0, y, w, y, fill=f"#{r:02x}{g:02x}{b:02x}")
        for radius, color in [(520, "#fffdf8"), (390, "#fff7ec"), (270, "#fff2f8")]:
            self.bg.create_oval(
                w // 2 - radius,
                h // 2 - radius,
                w // 2 + radius,
                h // 2 + radius,
                fill=color,
                outline="",
            )
        rounded_rect(self.bg, 16, 14, w - 16, h - 16, 48, fill="#fffaf1", outline="#fffefe")
        rounded_rect(self.bg, 23, 21, w - 23, h - 23, 42, fill="#fff8ee", outline="#f5e2e7")
        for i in range(170):
            x = (i * 67 + 31) % w
            y = (i * 43 + 19) % h
            color = "#fffdf7" if i % 3 else "#f6e7ec"
            self.bg.create_oval(x, y, x + 1, y + 1, fill=color, outline="")
        self.cloud(54, 84, 0.9)
        self.cloud(w - 160, 102, 0.8)
        self.bow(w - 112, h - 120)
        self.bow(84, h - 132)
        self.heart(w - 92, 168, P["pink"])
        self.heart(112, 158, P["purple"])
        for x, y, color in [
            (108, 504, P["pink"]),
            (166, 66, P["blue"]),
            (724, 76, P["yellow"]),
            (642, 498, P["purple"]),
            (58, 548, P["mint"]),
            (710, 536, "#fffdf8"),
            (242, 530, "#ffffff"),
        ]:
            self.bg.create_oval(x, y, x + 12, y + 12, fill=color, outline="")
        self.bg.create_oval(184, 104, 196, 116, outline=P["blue"], width=2)
        self.bg.create_oval(w - 190, h - 166, w - 178, h - 154, outline=P["pink"], width=2)

    def cloud(self, x: int, y: int, scale: float) -> None:
        color = "#fffefe"
        self.bg.create_oval(x, y + 12 * scale, x + 42 * scale, y + 44 * scale, fill=color, outline="")
        self.bg.create_oval(x + 20 * scale, y, x + 62 * scale, y + 42 * scale, fill=color, outline="")
        self.bg.create_oval(x + 48 * scale, y + 12 * scale, x + 90 * scale, y + 44 * scale, fill=color, outline="")
        self.bg.create_rectangle(x + 18 * scale, y + 24 * scale, x + 72 * scale, y + 44 * scale, fill=color, outline="")

    def bow(self, x: int, y: int) -> None:
        self.bg.create_polygon(x, y + 14, x + 28, y, x + 28, y + 28, fill=P["pink"], outline="")
        self.bg.create_polygon(x + 60, y + 14, x + 32, y, x + 32, y + 28, fill=P["pink"], outline="")
        self.bg.create_oval(x + 24, y + 9, x + 38, y + 23, fill=P["hot"], outline="")

    def heart(self, x: int, y: int, color: str) -> None:
        self.bg.create_oval(x, y, x + 12, y + 12, fill=color, outline="")
        self.bg.create_oval(x + 10, y, x + 22, y + 12, fill=color, outline="")
        self.bg.create_polygon(x - 1, y + 7, x + 23, y + 7, x + 11, y + 25, fill=color, outline="")

    def quick_page(self) -> tk.Frame:
        page = tk.Frame(self.content, bg=P["cream"])
        card_a = GlassCard(page, "点击", 360, 368, P["pink2"])
        card_b = GlassCard(page, "目标", 360, 368, P["blue"])
        card_a.grid(row=0, column=0, padx=(0, 18), pady=4)
        card_b.grid(row=0, column=1, padx=(18, 0), pady=4)

        inner = card_a.inner
        self.label(inner, "鼠标键").grid(row=0, column=0, sticky="w", pady=(4, 10))
        ChoicePills(inner, self.button_var, [("left", "左"), ("right", "右"), ("middle", "中")]).grid(row=0, column=1, sticky="w", pady=(4, 10))
        self.input_row(inner, 1, "间隔", self.interval_var)
        self.input_row(inner, 2, "次数", self.count_var)
        self.input_row(inner, 3, "按住", self.hold_var)
        self.input_row(inner, 4, "抖动", self.jitter_var)

        inner = card_b.inner
        self.label(inner, "固定").grid(row=0, column=0, sticky="w", pady=(4, 10))
        BubbleSwitch(inner, self.fixed_var).grid(row=0, column=1, sticky="w", pady=(4, 10))
        self.input_row(inner, 1, "X", self.x_var)
        self.input_row(inner, 2, "Y", self.y_var)
        JellyButton(inner, "取坐标", self.capture_position, width=126, fill=P["yellow"], fill2="#fff0ba").grid(row=3, column=0, sticky="w", pady=(16, 8))
        JellyButton(inner, "开始", self.toggle_clicking, width=126, fill=P["pink"], fill2="#ffdce9").grid(row=4, column=0, sticky="w", pady=6)
        JellyButton(inner, "停止", self.stop_all, width=126, fill=P["danger"], fill2="#ffdada").grid(row=4, column=1, sticky="w", pady=6)
        return page

    def multi_page(self) -> tk.Frame:
        page = tk.Frame(self.content, bg=P["cream"])
        card_a = GlassCard(page, "多点", 360, 368, P["purple"])
        card_b = GlassCard(page, "列表", 360, 368, P["mint"])
        card_a.grid(row=0, column=0, padx=(0, 18), pady=4)
        card_b.grid(row=0, column=1, padx=(18, 0), pady=4)

        inner = card_a.inner
        self.label(inner, "鼠标键").grid(row=0, column=0, sticky="w", pady=(4, 10))
        ChoicePills(inner, self.step_button_var, [("left", "左"), ("right", "右"), ("middle", "中")]).grid(row=0, column=1, sticky="w", pady=(4, 10))
        self.input_row(inner, 1, "间隔", self.step_interval_var)
        self.input_row(inner, 2, "重复", self.step_repeats_var)
        self.input_row(inner, 3, "循环", self.step_cycles_var)
        JellyButton(inner, "加点", self.add_step, width=126, fill=P["yellow"], fill2="#fff0ba").grid(row=4, column=0, sticky="w", pady=(16, 6))
        JellyButton(inner, "运行", self.start_sequence, width=126, fill=P["purple"], fill2="#eadfff").grid(row=4, column=1, sticky="w", pady=(16, 6))

        inner = card_b.inner
        step_wrap = tk.Canvas(inner, width=300, height=212, bg=P["glass"], highlightthickness=0)
        rounded_rect(step_wrap, 2, 4, 298, 208, 24, fill=P["white"], outline=P["line"])
        rounded_rect(step_wrap, 10, 8, 290, 34, 16, fill=P["glass2"], outline="")
        step_wrap.grid(row=0, column=0, columnspan=2, sticky="nsew", pady=(2, 14))
        self.step_list = tk.Listbox(
            step_wrap,
            bd=0,
            highlightthickness=0,
            bg=P["white"],
            fg=P["text"],
            selectbackground=P["purple"],
            selectforeground=P["text"],
            font=FONT,
        )
        step_wrap.create_window(16, 20, anchor="nw", window=self.step_list, width=268, height=168)
        inner.rowconfigure(0, weight=1)
        inner.columnconfigure(0, weight=1)
        inner.columnconfigure(1, weight=1)
        JellyButton(inner, "删除", self.delete_steps, width=126, fill=P["blue"], fill2="#dff4ff").grid(row=1, column=0, sticky="w")
        JellyButton(inner, "清空", self.clear_steps, width=126, fill=P["danger"], fill2="#ffdada").grid(row=1, column=1, sticky="e")
        return page

    def macro_page(self) -> tk.Frame:
        page = tk.Frame(self.content, bg=P["cream"])
        card_a = GlassCard(page, "宏", 360, 368, P["pink2"])
        card_b = GlassCard(page, "记录", 360, 368, P["yellow"])
        card_a.grid(row=0, column=0, padx=(0, 18), pady=4)
        card_b.grid(row=0, column=1, padx=(18, 0), pady=4)

        inner = card_a.inner
        self.label(inner, "事件").grid(row=0, column=0, sticky="w", pady=(4, 10))
        self.label(inner, textvariable=self.macro_count_var).grid(row=0, column=1, sticky="w", pady=(4, 10))
        self.input_row(inner, 1, "循环", self.macro_loop_var)
        self.input_row(inner, 2, "速度", self.macro_speed_var)
        self.label(inner, "轨迹").grid(row=3, column=0, sticky="w", pady=10)
        BubbleSwitch(inner, self.play_moves_var).grid(row=3, column=1, sticky="w", pady=10)
        JellyButton(inner, "录制", self.toggle_recording, width=126, fill=P["pink"], fill2="#ffdce9").grid(row=4, column=0, sticky="w", pady=(12, 6))
        JellyButton(inner, "回放", self.play_macro, width=126, fill=P["purple"], fill2="#eadfff").grid(row=4, column=1, sticky="w", pady=(12, 6))
        JellyButton(inner, "保存", self.save_macro, width=126, fill=P["yellow"], fill2="#fff0ba").grid(row=5, column=0, sticky="w", pady=6)
        JellyButton(inner, "加载", self.load_macro, width=126, fill=P["blue"], fill2="#dff4ff").grid(row=5, column=1, sticky="w", pady=6)

        inner = card_b.inner
        macro_wrap = tk.Canvas(inner, width=300, height=232, bg=P["glass"], highlightthickness=0)
        rounded_rect(macro_wrap, 2, 4, 298, 228, 24, fill=P["white"], outline=P["line"])
        rounded_rect(macro_wrap, 10, 8, 290, 34, 16, fill=P["glass2"], outline="")
        macro_wrap.grid(row=0, column=0, sticky="nsew", pady=(2, 14))
        self.macro_list = tk.Listbox(
            macro_wrap,
            bd=0,
            highlightthickness=0,
            bg=P["white"],
            fg=P["text"],
            selectbackground=P["yellow"],
            selectforeground=P["text"],
            font=("Microsoft YaHei UI", 9),
        )
        macro_wrap.create_window(16, 20, anchor="nw", window=self.macro_list, width=268, height=188)
        inner.rowconfigure(0, weight=1)
        inner.columnconfigure(0, weight=1)
        JellyButton(inner, "清空", self.clear_macro, width=126, fill=P["danger"], fill2="#ffdada").grid(row=1, column=0, sticky="w")
        return page

    def label(self, master, text: str | None = None, textvariable: tk.StringVar | None = None) -> tk.Label:
        return tk.Label(master, text=text, textvariable=textvariable, bg=P["glass"], fg=P["text"], font=FONT_ROUND)

    def input_row(self, master, row: int, text: str, var: tk.StringVar) -> None:
        self.label(master, f"{text}").grid(row=row, column=0, sticky="w", pady=8)
        SoftEntry(master, var, width=124).grid(row=row, column=1, sticky="w", pady=8)

    def show_page(self, name: str) -> None:
        self.active_page = name
        for page in self.pages.values():
            page.place_forget()
        self.pages[name].place(x=0, y=0, width=770, height=408)
        for key, tab in self.tabs.items():
            tab.set_selected(key == name)

    def parse_int(self, value: str, label: str, minimum: int = 0) -> int:
        try:
            result = int(value.strip())
        except ValueError as exc:
            raise ValueError(f"{label} 必须是整数") from exc
        if result < minimum:
            raise ValueError(f"{label} 不能小于 {minimum}")
        return result

    def parse_float(self, value: str, label: str, minimum: float = 0.01) -> float:
        try:
            result = float(value.strip())
        except ValueError as exc:
            raise ValueError(f"{label} 必须是数字") from exc
        if result < minimum:
            raise ValueError(f"{label} 不能小于 {minimum}")
        return result

    def alert(self, title: str, text: str) -> None:
        dialog = tk.Toplevel(self.root)
        dialog.overrideredirect(True)
        dialog.configure(bg=P["cream"])
        dialog.attributes("-alpha", 0.0)
        w, h = 320, 172
        x = self.root.winfo_x() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_y() + (self.root.winfo_height() - h) // 2
        start_y = self.root.winfo_y() + self.root.winfo_height() - 86
        dialog.geometry(f"{w}x{h}+{x}+{start_y}")
        canvas = tk.Canvas(dialog, width=w, height=h, bg=P["cream"], highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        rounded_rect(canvas, 14, 22, w - 10, h - 8, 34, fill="#ead6df", outline="")
        rounded_rect(canvas, 8, 8, w - 18, h - 20, 34, fill=P["white"], outline="")
        rounded_rect(canvas, 12, 12, w - 22, h - 24, 30, fill=P["glass"], outline=P["line"])
        rounded_rect(canvas, 26, 18, w - 36, 42, 18, fill="#fffefd", outline="")
        canvas.create_text(w // 2, 46, text=title, fill=P["text"], font=FONT_ROUND)
        canvas.create_text(w // 2, 82, text=text, fill=P["soft"], font=FONT, width=250)
        btn = JellyButton(canvas, "OK", dialog.destroy, width=110, fill=P["pink"], fill2="#ffdce9")
        canvas.create_window(w // 2, 128, window=btn)
        for i, alpha in enumerate([0.2, 0.45, 0.7, 0.95, 1.0]):
            dialog.after(i * 28, lambda value=alpha: dialog.attributes("-alpha", value))
        for i, pos in enumerate([start_y, y + 20, y - 8, y + 3, y]):
            dialog.after(i * 48, lambda top=pos: dialog.geometry(f"{w}x{h}+{x}+{top}"))

    def set_status(self, text: str) -> None:
        self.status_var.set(text)

    def capture_position(self) -> None:
        try:
            x, y = core.get_cursor_pos()
        except OSError as exc:
            self.alert("坐标", str(exc))
            return
        self.x_var.set(str(x))
        self.y_var.set(str(y))
        self.fixed_var.set(True)
        self.set_status(f"{x}, {y}")

    def toggle_clicking(self) -> None:
        if self.clicking:
            self.stop_all()
        else:
            self.start_quick()

    def start_quick(self) -> None:
        try:
            config = {
                "button": self.button_var.get(),
                "interval": self.parse_int(self.interval_var.get(), "间隔", 1),
                "count": self.parse_int(self.count_var.get(), "次数", 0),
                "hold": self.parse_int(self.hold_var.get(), "按住", 0),
                "jitter": self.parse_int(self.jitter_var.get(), "抖动", 0),
                "fixed": self.fixed_var.get(),
                "x": self.parse_int(self.x_var.get(), "X", 0),
                "y": self.parse_int(self.y_var.get(), "Y", 0),
            }
        except ValueError as exc:
            self.alert("参数", str(exc))
            return
        self.start_worker(self.quick_worker, config)

    def start_worker(self, target, config: dict) -> None:
        self.click_stop.clear()
        self.clicking = True
        self.state_var.set("Run")
        threading.Thread(target=target, args=(config,), daemon=True).start()

    def quick_worker(self, config: dict) -> None:
        done = 0
        try:
            while not self.click_stop.is_set() and (config["count"] == 0 or done < config["count"]):
                if config["fixed"]:
                    x, y = self.jitter(config["x"], config["y"], config["jitter"])
                    core.set_cursor_pos(x, y)
                core.send_click(config["button"], config["hold"])
                done += 1
                if done % 5 == 0 or config["count"]:
                    total = "" if config["count"] == 0 else f"/{config['count']}"
                    self.ui_queue.put(("state", f"{done}{total}"))
                if not core.sleep_until_stop(self.click_stop, config["interval"] / 1000):
                    break
        except Exception as exc:
            self.ui_queue.put(("status", str(exc)))
        finally:
            self.ui_queue.put(("click_done", None))

    @staticmethod
    def jitter(x: int, y: int, value: int) -> tuple[int, int]:
        if value <= 0:
            return x, y
        return x + random.randint(-value, value), y + random.randint(-value, value)

    def add_step(self) -> None:
        try:
            x, y = core.get_cursor_pos()
            interval = self.parse_int(self.step_interval_var.get(), "间隔", 1)
            repeats = self.parse_int(self.step_repeats_var.get(), "重复", 1)
            hold = self.parse_int(self.step_hold_var.get(), "按住", 0)
            jitter = self.parse_int(self.step_jitter_var.get(), "抖动", 0)
        except (OSError, ValueError) as exc:
            self.alert("多点", str(exc))
            return
        self.steps_data.append(
            {
                "x": x,
                "y": y,
                "button": self.step_button_var.get(),
                "interval": interval,
                "repeats": repeats,
                "hold": hold,
                "jitter": jitter,
            }
        )
        self.step_list.insert(tk.END, f"{x}, {y}  {BUTTON_LABELS[self.step_button_var.get()]}  {interval}ms  x{repeats}")
        self.set_status(f"+ {x}, {y}")

    def read_steps(self) -> list[dict]:
        return [dict(step) for step in self.steps_data]

    def start_sequence(self) -> None:
        try:
            steps = self.read_steps()
            cycles = self.parse_int(self.step_cycles_var.get(), "循环", 0)
        except ValueError as exc:
            self.alert("多点", str(exc))
            return
        if not steps:
            self.alert("多点", "先加点")
            return
        self.start_worker(self.sequence_worker, {"steps": steps, "cycles": cycles})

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
                        x, y = self.jitter(step["x"], step["y"], step["jitter"])
                        core.set_cursor_pos(x, y)
                        core.send_click(step["button"], step["hold"])
                        done += 1
                        self.ui_queue.put(("state", f"{cycle}.{done}"))
                        if not core.sleep_until_stop(self.click_stop, step["interval"] / 1000):
                            break
        except Exception as exc:
            self.ui_queue.put(("status", str(exc)))
        finally:
            self.ui_queue.put(("click_done", None))

    def delete_steps(self) -> None:
        for index in reversed(self.step_list.curselection()):
            self.step_list.delete(index)
            del self.steps_data[index]

    def clear_steps(self) -> None:
        self.step_list.delete(0, tk.END)
        self.steps_data.clear()

    def toggle_recording(self) -> None:
        if self.recorder.running.is_set():
            events = self.recorder.stop()
            self.macro_count_var.set(str(len(events)))
            self.refresh_macro()
            self.state_var.set("Ready")
            return
        if self.playing_macro:
            return
        self.recorder.start()
        self.state_var.set("Rec")

    def play_macro(self) -> None:
        if self.playing_macro:
            self.stop_all()
            return
        events = self.recorder.get_events()
        if not events:
            self.alert("宏", "没有记录")
            return
        try:
            loops = self.parse_int(self.macro_loop_var.get(), "循环", 0)
            speed = self.parse_float(self.macro_speed_var.get(), "速度", 0.01)
        except ValueError as exc:
            self.alert("宏", str(exc))
            return
        if self.recorder.running.is_set():
            self.recorder.stop()
        self.macro_stop.clear()
        self.playing_macro = True
        self.state_var.set("Play")
        threading.Thread(target=self.macro_worker, args=(events, loops, speed, self.play_moves_var.get()), daemon=True).start()

    def macro_worker(self, events: list[dict], loops: int, speed: float, play_moves: bool) -> None:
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
                    timestamp = float(event.get("t", 0))
                    if not core.sleep_until_stop(self.macro_stop, max(0, timestamp - last_t) / speed):
                        break
                    self.execute_event(event)
                    last_t = timestamp
        except Exception as exc:
            self.ui_queue.put(("status", str(exc)))
        finally:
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

    def refresh_macro(self) -> None:
        events = self.recorder.get_events()
        self.macro_list.delete(0, tk.END)
        for event in events[-140:]:
            self.macro_list.insert(tk.END, self.describe_event(event))

    @staticmethod
    def describe_event(event: dict) -> str:
        kind = event.get("kind", "")
        if kind in {"mouse_down", "mouse_up", "mouse_move"}:
            return f"{event.get('t')}  {kind}  {event.get('x')},{event.get('y')}"
        if kind in {"key_down", "key_up"}:
            return f"{event.get('t')}  {kind}  VK {event.get('vk')}"
        return f"{event.get('t')}  {kind}"

    def save_macro(self) -> None:
        events = self.recorder.get_events()
        if not events:
            self.alert("宏", "没有记录")
            return
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")])
        if path:
            Path(path).write_text(json.dumps({"version": 1, "events": events}, ensure_ascii=False, indent=2), encoding="utf-8")

    def load_macro(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
            events = payload["events"] if isinstance(payload, dict) else payload
            if not isinstance(events, list):
                raise ValueError("格式错误")
            self.recorder.set_events(events)
            self.macro_count_var.set(str(len(events)))
            self.refresh_macro()
        except Exception as exc:
            self.alert("宏", str(exc))

    def clear_macro(self) -> None:
        if self.recorder.running.is_set():
            self.recorder.stop()
        self.recorder.clear()
        self.macro_count_var.set("0")
        self.refresh_macro()

    def stop_all(self) -> None:
        self.click_stop.set()
        self.macro_stop.set()
        if self.recorder.running.is_set():
            self.recorder.stop()
        self.clicking = False
        self.playing_macro = False
        self.state_var.set("Ready")
        self.set_status("Stop")

    def poll(self) -> None:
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
                self.state_var.set("Ready")
            elif kind == "macro_done":
                self.playing_macro = False
                self.state_var.set("Ready")
            elif kind == "macro_count":
                self.macro_count_var.set(str(payload))
                self.refresh_macro()
            elif kind == "hotkey":
                self.hotkey(str(payload))
        self.root.after(80, self.poll)

    def hotkey(self, name: str) -> None:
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
    CuteAutoClicker(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
