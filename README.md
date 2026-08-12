# HID Click Studio

A Windows auto-clicker that goes beyond simple interval clicking: computer-vision-driven batch automation and an optional **real USB-HID hardware backend** that drives clicks through an actual Arduino/Raspberry Pi Pico, so the OS — and any software watching for simulated input — sees a genuine hardware mouse.

![HID Click Studio UI](ui-0.7.png)

## Highlights

- **Glass UI desktop app** — a React + TypeScript + Vite frontend, served locally and wrapped in a native window with [`pywebview`](https://pywebview.flowrl.com/) (no browser tab, no console window).
- **Three click modes** — quick interval clicking, a multi-point click queue, and recordable/replayable mouse+key macros.
- **Visual batch clicking** — screenshots the screen, locates on-screen anchors by image template matching, clicks/scrolls through a repeating step sequence (e.g. "open row → download → back → next row") until the target disappears or a limit is hit.
- **Hardware HID mode** — instead of simulating input in software, click/scroll/move commands are sent over serial to a microcontroller (Arduino Leonardo/Micro/Pro Micro, or a Raspberry Pi Pico running CircuitPython) that acts as a real USB HID mouse. See [HARDWARE_HID.md](HARDWARE_HID.md) for wiring, firmware, and the serial protocol.
- **Pluggable mouse backend** — `driver_mouse.py` abstracts software (Win32 `SendInput`), driver-level, and hardware backends behind one interface, selectable at runtime from the UI or via environment variables.

## Architecture

```
ui_app/ (React + TS + Vite + Tailwind)  --build-->  ui_app/dist/
                                                          |
                                                served by v
GlassDesktopApp.pyw --(pywebview window)--> glass_server.py (local HTTP + REST API)
                                                          |
                                                          v
                                              autoclicker.py (click engine,
                                              macros, visual batch matching)
                                                          |
                                                          v
                                              driver_mouse.py (backend switch)
                                               /software        \hardware
                                    Win32 SendInput      serial --> firmware/
                                                                    (Arduino / Pico)
```

## Getting started

Requirements: Python 3.10+ on Windows. Node.js 18+ only if you want to rebuild the frontend (a built `ui_app/dist/` already ships in the repo).

```powershell
git clone <this-repo>
cd hid-click-studio
python -m pip install -r requirements.txt
```

Then either double-click `start.vbs`, or run:

```powershell
pythonw .\GlassDesktopApp.pyw
```

`start.vbs` / `run.bat` launch the app with no console window. `stop_web_server.bat` kills a stray `glass_server.py` process if you ever ran the older standalone web version.

### Rebuilding the frontend

```powershell
cd ui_app
npm install
npm run build
```

### Hardware HID mouse mode

Optional. Flash `firmware/arduino_hid_mouse/arduino_hid_mouse.ino` (Arduino) or `firmware/pico_circuitpython/code.py` (Pico/CircuitPython) to a board with native USB HID, then enable it from the "硬件鼠标" (Hardware Mouse) page in the app. Full setup and the serial protocol are documented in [HARDWARE_HID.md](HARDWARE_HID.md).

## Tests

```powershell
python -m pip install pytest
python -m pytest tests/ -v
```

10 tests covering: input-hardening/state-machine edge cases, an end-to-end API smoke test (spins up the real local server and hits its REST endpoints), and simulated visual-batch-click runs.

## Project layout

| Path | What it is |
| --- | --- |
| `GlassDesktopApp.pyw` | Desktop entry point — starts the local server and opens the pywebview window |
| `glass_server.py` | Local HTTP server + REST API backing the UI |
| `autoclicker.py` | Click engine: intervals, macros, visual batch matching |
| `driver_mouse.py` | Mouse backend abstraction (software / driver / hardware HID) |
| `hid_setup.py` | CLI helper for hardware HID setup/diagnostics |
| `ui_app/` | React + TypeScript + Vite frontend source and build output |
| `firmware/` | Arduino and CircuitPython firmware for hardware HID mode |
| `tests/` | Pytest suite |
| `PinkAutoClicker.pyw`, `CuteAutoClicker.pyw` | Earlier standalone desktop UI variants, kept for reference |

## License

[MIT](LICENSE)

---

## 中文说明

**HID Click Studio** 是一个 Windows 连点器，除了常规的间隔连点，还支持：

- **视觉批量点击**：截图 + 图像模板匹配定位目标，按预设步骤循环点击/滚动，直到目标消失或达到上限（例如"打开一行 → 下载 → 返回 → 下一行"）。
- **硬件 HID 模式**：点击/滚轮/移动指令通过串口发给单片机（Arduino 或刷了 CircuitPython 的 Raspberry Pi Pico），由它作为真实 USB HID 鼠标执行，系统看到的是真实硬件输入而非软件模拟，细节见 [HARDWARE_HID.md](HARDWARE_HID.md)。
- **玻璃拟态桌面界面**：React + TypeScript + Vite 前端，通过 `pywebview` 包装成原生窗口，不弹浏览器、不弹命令行。

### 启动

```powershell
python -m pip install -r requirements.txt
```

双击 `start.vbs`，或者：

```powershell
pythonw .\GlassDesktopApp.pyw
```

### 运行测试

```powershell
python -m pip install pytest
python -m pytest tests/ -v
```
