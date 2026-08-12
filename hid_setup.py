# -*- coding: utf-8 -*-
"""Helpers for deploying the Pico CircuitPython HID mouse firmware."""

from __future__ import annotations

import ctypes
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PICO_FIRMWARE = ROOT / "firmware" / "pico_circuitpython"


def volume_label(root: Path) -> str:
    if not root.exists():
        return ""
    buffer = ctypes.create_unicode_buffer(261)
    try:
        ok = ctypes.windll.kernel32.GetVolumeInformationW(
            str(root),
            buffer,
            len(buffer),
            None,
            None,
            None,
            None,
            0,
        )
    except Exception:
        return ""
    return buffer.value if ok else ""


def drive_roots() -> list[Path]:
    roots: list[Path] = []
    for code in range(ord("A"), ord("Z") + 1):
        root = Path(f"{chr(code)}:/")
        if root.exists():
            roots.append(root)
    return roots


def find_circuitpy_drives() -> list[Path]:
    matches: list[Path] = []
    for root in drive_roots():
        label = volume_label(root).upper()
        if label == "CIRCUITPY" or (root / "boot_out.txt").exists():
            matches.append(root)
    return matches


def find_rpi_bootloader_drives() -> list[Path]:
    matches: list[Path] = []
    for root in drive_roots():
        label = volume_label(root).upper()
        if label == "RPI-RP2" or (root / "INFO_UF2.TXT").exists():
            matches.append(root)
    return matches


def copy_directory(source: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        if item.name == "__pycache__":
            continue
        destination = target / item.name
        if item.is_dir():
            copy_directory(item, destination)
        else:
            shutil.copy2(item, destination)


def deploy_pico_firmware() -> dict:
    drives = find_circuitpy_drives()
    if not drives:
        bootloader = find_rpi_bootloader_drives()
        if bootloader:
            return {
                "ok": False,
                "message": "检测到 RPI-RP2 启动盘，但还不是 CIRCUITPY；请先把 CircuitPython UF2 拖进去，重启后再点部署",
                "drives": [str(path) for path in bootloader],
            }
        return {
            "ok": False,
            "message": "没有检测到 CIRCUITPY 硬件板盘；普通硬盘不能刷成 USB HID 鼠标",
            "drives": [],
        }

    drive = drives[0]
    copy_directory(PICO_FIRMWARE, drive)
    return {
        "ok": True,
        "message": f"已部署 HID 鼠标固件到 {drive}，等待开发板重载后刷新端口",
        "drive": str(drive),
    }


def main() -> int:
    result = deploy_pico_firmware()
    print(result["message"])
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
