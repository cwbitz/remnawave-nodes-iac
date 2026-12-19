"""Coverage for ``scripts/image_updates.py`` against a loopback registry."""
from __future__ import annotations

import http.server
import json
import pathlib
import signal
import subprocess
import sys
import threading
import time
import urllib.parse

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "image_updates.py"


def run_script(*args: object, input_text: str | None = None) -> subprocess.CompletedProcess:
    command = [sys.executable, str(SCRIPT), *map(str, args)]
    if input_text is None:
        return subprocess.run(
            command, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60
        )
    return subprocess.run(
        command, input=input_text, capture_output=True, text=True, timeout=60
    )


@pytest.fixture
def registry():
    routes: dict[str, tuple[int, dict]] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            path = urllib.parse.urlsplit(self.path).path
            route = routes.get(path)
            if route is None:
                self.send_response(404)
                self.end_headers()
                return
            status, payload = route
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", routes
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def make_repo(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "repo"
    files = {
        "roles/remnanode/vars/main.yml": (
            "---\n"
            "# renovate: datasource=docker depName=remnawave/node\n"
            'remnanode_version: "3.4.6"\n'
            "\n"
            'remnanode_dir: "/opt/remnanode"\n'
        ),
        "roles/agent/vars/main.yml": (
            "---\n"
            "# renovate: datasource=docker depName=ghcr.io/netbirdio/netbird\n"
            'netbird_agent_version: "0.85.2"\n'
            "\n"
            'agent_dir: "/opt/netbird-agent"\n'
        ),
        "roles/monitoring/vars/main.yml": (
            "---\n"
            "# renovate: datasource=docker depName=grafana/alloy\n"
            'alloy_version: "v1.23.0"\n'
            "\n"
            'alloy_image: "grafana/alloy"\n'
            "# renovate: datasource=docker depName=nginx\n"
            'alloy_verify_receiver_version: "1.30.9-alpine"\n'
        ),
    }
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return root


def populate(routes: dict[str, tuple[int, dict]]) -> None:
    routes["/v2/repositories/remnawave/node/tags"] = (
        200,
        {"results": [{"name": name} for name in ("latest", "dev", "3.4.10", "3.4.7", "3.4.6", "3.4.11-rc.1")]},
    )
    routes["/v2/repositories/library/nginx/tags"] = (
        200,
        {
            "results": [
                {"name": name}
                for name in (
                    "1.31.0-alpine",
                    "2.0.0-alpine3.22",
                    "1.99.0",
                    "1.30.9-alpine",
                )
            ]
        },
    )
    routes["/v2/repositories/grafana/alloy/tags"] = (
        200,
        {"results": [{"name": name} for name in ("v1.24.0", "v1.25.0-rc.0", "9.9.9", "v1.23.0")]},
    )
    routes["/token"] = (200, {"token": "fake-token"})
    routes["/v2/netbirdio/netbird/tags/list"] = (
        200,
        {"tags": ["0.85.2", "0.86.0", "latest"]},
    )


def test_check_reports_latest_tags_with_matching_shape(tmp_path, registry):
    url, routes = registry
    populate(routes)
    root = make_repo(tmp_path)

    result = run_script(
        "check", "--root", root, "--hub-url", url, "--ghcr-url", url
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "3.4.10" in result.stdout
    assert "v1.24.0" in result.stdout
    assert "1.31.0-alpine" in result.stdout
    assert "0.86.0" in result.stdout
    assert "1.31.0-alpine3.22" not in result.stdout
    assert "v1.25.0-rc.0" not in result.stdout
    assert "9.9.9" not in result.stdout
    assert "update available" in result.stdout
    assert "UPDATE" not in result.stdout
    assert "UP TO DATE" not in result.stdout
    assert "4 image update(s) available" in result.stdout


def test_apply_requires_confirmation_and_warns(tmp_path, registry):
    url, routes = registry
    populate(routes)
    root = make_repo(tmp_path)
    before = {path: path.read_text() for path in root.rglob("*.yml")}

    for answer in ("", "no\n", "yes please\n"):
        result = run_script(
            "apply", "--root", root, "--hub-url", url, "--ghcr-url", url, input_text=answer
        )

        assert result.returncode == 1
        assert "WARNING" in result.stdout
        assert "Containers are recreated" in result.stdout
        assert "Update cancelled" in result.stderr
        assert {path: path.read_text() for path in root.rglob("*.yml")} == before


def test_apply_rewrites_pins_only_after_yes(tmp_path, registry):
    url, routes = registry
    populate(routes)
    root = make_repo(tmp_path)

    result = run_script(
        "apply", "--root", root, "--hub-url", url, "--ghcr-url", url, input_text="y\n"
    )

    assert result.returncode == 10, result.stdout + result.stderr
    assert "Continue? [N/y]: " in result.stdout
    assert 'remnanode_version: "3.4.10"' in (root / "roles/remnanode/vars/main.yml").read_text()
    assert 'netbird_agent_version: "0.86.0"' in (root / "roles/agent/vars/main.yml").read_text()
    monitoring = (root / "roles/monitoring/vars/main.yml").read_text()
    assert 'alloy_version: "v1.24.0"' in monitoring
    assert 'alloy_verify_receiver_version: "1.31.0-alpine"' in monitoring
    assert 'alloy_image: "grafana/alloy"' in monitoring
    assert monitoring.startswith("---\n# renovate: datasource=docker depName=grafana/alloy\n")

    again = run_script(
        "apply", "--root", root, "--hub-url", url, "--ghcr-url", url
    )
    assert again.returncode == 0, again.stdout + again.stderr
    assert "All pinned image versions are up to date" in again.stdout
    assert "up to date" in again.stdout
    assert "UP TO DATE" not in again.stdout


def test_interrupt_at_prompt_suppresses_traceback(tmp_path, registry):
    url, routes = registry
    populate(routes)
    root = make_repo(tmp_path)
    command = [
        sys.executable,
        str(SCRIPT),
        "apply",
        "--root",
        str(root),
        "--hub-url",
        url,
        "--ghcr-url",
        url,
    ]
    process = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        time.sleep(0.5)
        process.send_signal(signal.SIGINT)
        stdout, stderr = process.communicate(timeout=10)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    assert process.returncode != 0
    assert "Traceback" not in stderr
    assert "Update cancelled" in stderr or "Interrupted" in stderr
    assert 'remnanode_version: "3.4.6"' in (root / "roles/remnanode/vars/main.yml").read_text()


def test_apply_aborts_when_a_registry_check_fails(tmp_path, registry):
    url, routes = registry
    populate(routes)
    del routes["/v2/repositories/grafana/alloy/tags"]
    root = make_repo(tmp_path)
    before = {path: path.read_text() for path in root.rglob("*.yml")}

    check = run_script(
        "check", "--root", root, "--hub-url", url, "--ghcr-url", url
    )
    assert check.returncode == 1
    assert "ERROR: could not check grafana/alloy" in check.stderr

    result = run_script(
        "apply", "--root", root, "--hub-url", url, "--ghcr-url", url, input_text="yes\n"
    )
    assert result.returncode == 1
    assert "update aborted" in result.stderr
    assert {path: path.read_text() for path in root.rglob("*.yml")} == before
