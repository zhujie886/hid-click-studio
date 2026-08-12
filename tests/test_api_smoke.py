from __future__ import annotations

import contextlib
import json
import sys
import threading
import urllib.error
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import glass_server  # noqa: E402


def get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def post_json(url: str, payload: dict) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(text)
        except json.JSONDecodeError:
            return exc.code, {"error": text}


@contextlib.contextmanager
def app_server():
    server, port = glass_server.create_server()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()


@contextlib.contextmanager
def fixture_server():
    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT / "test_site"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()


def main() -> int:
    original_release = glass_server.core.safe_release_all_mouse_buttons
    glass_server.core.safe_release_all_mouse_buttons = lambda: None
    try:
        with app_server() as base_url:
            with urllib.request.urlopen(f"{base_url}/", timeout=5) as response:
                html = response.read().decode("utf-8")
            assert response.status == 200
            assert "<!doctype html>" in html.lower()

            status = get_json(f"{base_url}/api/status")
            assert "mouseBackend" in status

            ports = get_json(f"{base_url}/api/hardware/ports")
            assert "ports" in ports and "status" in ports

            code, configured = post_json(f"{base_url}/api/hardware/configure", {"enabled": False})
            assert code == 200
            assert configured["mouseBackend"]["mode"] == "software"

            code, bad_batch = post_json(f"{base_url}/api/vision/batch-play", {"steps": []})
            assert code == 400
            assert "error" in bad_batch

        with fixture_server() as base_url:
            with urllib.request.urlopen(f"{base_url}/visual_batch_test.html", timeout=5) as response:
                fixture_html = response.read().decode("utf-8")
            assert response.status == 200
            assert "Paper Download Batch Fixture" in fixture_html
            assert "Download" in fixture_html and "Back" in fixture_html

        print("API SMOKE PASS")
        print("LOCAL WEBSITE FIXTURE PASS")
        return 0
    finally:
        glass_server.core.safe_release_all_mouse_buttons = original_release
        glass_server.APP_STATE.close()


def test_api_smoke() -> None:
    assert main() == 0


if __name__ == "__main__":
    raise SystemExit(main())
