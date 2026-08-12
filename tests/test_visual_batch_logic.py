from __future__ import annotations

import contextlib
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import glass_server  # noqa: E402


def anchor(label: str, x: int, y: int) -> dict:
    return {
        "label": label,
        "x": x - 12,
        "y": y - 12,
        "centerX": x,
        "centerY": y,
        "width": 24,
        "height": 24,
        "pixels": "",
        "preview": "",
    }


def build_payload(max_items: int = 3, missing_limit: int = 2) -> dict:
    return {
        "maxItems": max_items,
        "missingLimit": missing_limit,
        "scrollDelta": -5,
        "settleMs": 0,
        "scrollAfterItem": True,
        "steps": [
            {
                "label": "paper row",
                "purpose": "open next paper row",
                "button": "left",
                "interval": 1,
                "hold": 0,
                "variance": 0,
                "searchRadius": 120,
                "confidence": 0.72,
                "anchor": anchor("target", 120, 180),
            },
            {
                "label": "download",
                "purpose": "download current paper",
                "button": "left",
                "interval": 1,
                "hold": 0,
                "variance": 0,
                "searchRadius": 120,
                "confidence": 0.72,
                "anchor": anchor("download", 520, 180),
            },
            {
                "label": "back",
                "purpose": "return to result list",
                "button": "left",
                "interval": 1,
                "hold": 0,
                "variance": 0,
                "searchRadius": 120,
                "confidence": 0.72,
                "anchor": anchor("back", 80, 80),
            },
        ],
    }


@contextlib.contextmanager
def patched_runtime(match_fn):
    clicks: list[tuple[str, int, int]] = []
    wheels: list[tuple[int, int, int]] = []

    original_match = glass_server.visual_anchor_match
    original_click = glass_server.core.send_click_at
    original_wheel = glass_server.core.send_wheel_at
    original_sleep = glass_server.core.sleep_until_stop
    original_release = glass_server.core.safe_release_all_mouse_buttons

    glass_server.visual_anchor_match = match_fn
    glass_server.core.send_click_at = lambda button, hold, x, y, **_kwargs: clicks.append((button, x, y))
    glass_server.core.send_wheel_at = lambda delta, x, y: wheels.append((delta, x, y))
    glass_server.core.sleep_until_stop = lambda stop_event, seconds: not stop_event.is_set()
    glass_server.core.safe_release_all_mouse_buttons = lambda: None
    try:
        yield clicks, wheels
    finally:
        glass_server.visual_anchor_match = original_match
        glass_server.core.send_click_at = original_click
        glass_server.core.send_wheel_at = original_wheel
        glass_server.core.sleep_until_stop = original_sleep
        glass_server.core.safe_release_all_mouse_buttons = original_release


def run_found_items_case(run_id: int) -> None:
    config = glass_server.APP_STATE.read_visual_batch_config(build_payload(max_items=3))
    target_hits = 0

    def match_fn(anchor_data: dict, search_radius: int, min_confidence: float) -> dict:
        nonlocal target_hits
        x = int(anchor_data["centerX"])
        y = int(anchor_data["centerY"])
        if x == 120 and y == 180:
            target_hits += 1
            found = target_hits <= 3
        else:
            found = True
        return {"found": found, "x": x, "y": y, "confidence": 0.99}

    with patched_runtime(match_fn) as (clicks, wheels):
        glass_server.APP_STATE.click_stop.clear()
        glass_server.APP_STATE.clicks = 0
        glass_server.APP_STATE.state = "Run"
        glass_server.APP_STATE.visual_batch_worker(config)

    expected_clicks = [
        ("left", 120, 180),
        ("left", 520, 180),
        ("left", 80, 80),
    ] * 3
    assert clicks == expected_clicks, f"run {run_id}: unexpected clicks {clicks}"
    assert len(wheels) == 2, f"run {run_id}: final item should not scroll again, got {wheels}"
    assert all(delta == -5 for delta, _x, _y in wheels), f"run {run_id}: wrong wheel deltas {wheels}"
    assert glass_server.APP_STATE.clicks == 3, f"run {run_id}: clicks counter not updated"
    assert glass_server.APP_STATE.state == "Ready", f"run {run_id}: state was not reset"


def run_missing_target_case(run_id: int) -> None:
    config = glass_server.APP_STATE.read_visual_batch_config(build_payload(max_items=3, missing_limit=2))

    def match_fn(anchor_data: dict, search_radius: int, min_confidence: float) -> dict:
        return {
            "found": False,
            "x": int(anchor_data["centerX"]),
            "y": int(anchor_data["centerY"]),
            "confidence": 0.12,
        }

    with patched_runtime(match_fn) as (clicks, wheels):
        glass_server.APP_STATE.click_stop.clear()
        glass_server.APP_STATE.clicks = 0
        glass_server.APP_STATE.state = "Run"
        glass_server.APP_STATE.visual_batch_worker(config)

    assert clicks == [], f"run {run_id}: missing target should not click, got {clicks}"
    assert len(wheels) == 2, f"run {run_id}: missing target should scroll to missing limit, got {wheels}"
    assert glass_server.APP_STATE.clicks == 0, f"run {run_id}: missing target should leave counter at 0"
    assert glass_server.APP_STATE.state == "Ready", f"run {run_id}: state was not reset after missing target"


def main() -> int:
    try:
        for run_id in range(1, 4):
            run_found_items_case(run_id)
            run_missing_target_case(run_id)
            print(f"RUN {run_id} PASS")
        return 0
    finally:
        glass_server.APP_STATE.close()


def test_visual_batch_logic() -> None:
    assert main() == 0


if __name__ == "__main__":
    raise SystemExit(main())
