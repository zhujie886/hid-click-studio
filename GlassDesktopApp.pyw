# -*- coding: utf-8 -*-
"""Desktop shell for the glass auto clicker UI."""

from __future__ import annotations

import sys
import threading
from http.server import ThreadingHTTPServer
from tkinter import messagebox

import webview

import glass_server


def show_error(text: str) -> None:
    messagebox.showerror("启动失败", text)


def main() -> int:
    if not glass_server.DIST.exists():
        show_error("找不到 ui_app/dist，请先构建界面。")
        return 1

    server = None
    try:
        port = glass_server.find_port()
        server = ThreadingHTTPServer((glass_server.HOST, port), glass_server.Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        url = f"http://{glass_server.HOST}:{port}/"
        webview.create_window(
            "HID Click Studio",
            url,
            width=1180,
            height=780,
            min_size=(980, 640),
        )
        webview.start()
        return 0
    except Exception as exc:
        show_error(str(exc))
        return 1
    finally:
        glass_server.APP_STATE.close()
        if server is not None:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    raise SystemExit(main())
