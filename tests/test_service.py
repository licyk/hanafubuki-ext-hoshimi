"""Lifecycle, port conflicts and authenticated v2 HTTP transport."""

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from live_host import LocalHost, free_port
from service.transport import GatewayError

ROOT = Path(__file__).resolve().parents[1]


def test_authenticated_guest_with_actual_sdk_and_http_bridge(tmp_path):
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Bridge(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.headers["Authorization"] == "Bearer fixture-token"
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert body["method"] == "extensions.settings.get"
            result = json.dumps({"result": {"autoStart": False}}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(result)))
            self.end_headers()
            self.wfile.write(result)

        def log_message(self, *args):
            pass

    bridge = ThreadingHTTPServer(("127.0.0.1", 0), Bridge)
    worker = threading.Thread(target=bridge.serve_forever, daemon=True)
    worker.start()
    port = free_port()
    child = subprocess.Popen(
        [sys.executable, str(ROOT / "backend/main.py")],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env={
            **os.environ,
            "HANAFUBUKI_EXT_ID": "test.hoshimi",
            "HANAFUBUKI_EXT_DATA": str(tmp_path),
            "HANAFUBUKI_EXT_PORT": str(port),
            "HANAFUBUKI_HOST_URL": f"http://127.0.0.1:{bridge.server_port}",
            "HANAFUBUKI_HOST_TOKEN": "fixture-token",
        },
    )
    try:
        with httpx.Client(trust_env=False) as client:
            base = f"http://127.0.0.1:{port}"
            until = time.monotonic() + 15
            while time.monotonic() < until:
                try:
                    if client.get(base + "/health").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.1)
            assert client.post(base + "/rpc", json={"method": "service.status"}).status_code == 401
            headers = {"Authorization": "Bearer fixture-token", "Origin": "http://tauri.localhost"}
            assert (
                client.post(
                    base + "/rpc",
                    headers={**headers, "Origin": "https://evil.invalid"},
                    json={"method": "service.start"},
                ).status_code
                == 401
            )
            reply = client.post(base + "/rpc", headers=headers, json={"method": "service.status"})
            assert reply.json()["result"]["state"] == "stopped"
            assert reply.headers["Access-Control-Allow-Origin"] == "http://tauri.localhost"
            assert reply.headers["Cache-Control"] == "no-store"
    finally:
        child.terminate()
        child.wait(timeout=10)
        bridge.shutdown()
        bridge.server_close()
        worker.join(timeout=3)


def test_startup_probes_its_own_service_without_a_frame(tmp_path):
    host = LocalHost(tmp_path)
    try:
        host.backend.activate()
        host.wait()
        process = host.backend.runtime.live()
        assert process.bound and process.ready and process.child.poll() is None
        host.backend.runtime.stop()
        assert process.ended.wait(10)
        assert process.child.poll() is not None
    finally:
        host.close()


def test_live_service_has_one_task_and_restarts_with_new_settings(tmp_path):
    host = LocalHost(tmp_path)
    try:
        host.backend.activate()
        port = host.settings["port"]
        host.page("service.start")
        assert len(host.launches) == 1
        assert host.wait()["port"] == port
        assert host.page("service.webview") == {"url": f"http://127.0.0.1:{port}/"}
        runtime = tmp_path / "data" / "server.json"
        assert json.loads(runtime.read_text())["port"] == port
        page = host.client.get(f"http://127.0.0.1:{port}/")
        assert page.status_code == 200 and "html" in page.headers["content-type"]
        sentinel = runtime.with_name("existing-file")
        sentinel.write_text("retain")
        changed = free_port()
        host.settings["port"] = changed
        assert host.page("service.status")["restartRequired"]
        old = host.backend.runtime.live()
        host.page("service.restart")
        assert old.ended.wait(10)
        deadline = time.monotonic() + 15
        while host.backend.runtime.process is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert host.wait()["port"] == changed
        assert host.page("service.webview") == {"url": f"http://127.0.0.1:{changed}/"}
        host.page("service.stop")
        host.wait("stopped")
        with pytest.raises(GatewayError, match="notReady"):
            host.page("service.webview")
        assert sentinel.read_text() == "retain"
    finally:
        host.close()


def test_port_conflict_never_sends_even_health_to_other_server(tmp_path):
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen(1)
        host = LocalHost(tmp_path, port=occupied.getsockname()[1])
        try:
            host.backend.activate()
            assert host.wait("failed")["issue"] == "portBusy"
            assert host.requests == []
            assert not host.bound.is_set()
            host.settings["port"] = free_port()
            host.page("service.start")
            assert not host.wait()["issue"]
        finally:
            host.close()


def test_invalid_port_never_starts_a_child(tmp_path):
    host = LocalHost(tmp_path)
    try:
        host.settings["port"] = 3.5
        host.backend.activate()
        assert host.page("service.status")["issue"] == "invalidPort"
        assert not host.launches
    finally:
        host.close()


def test_lifetime_pipe_terminates_orphan_on_parent_death(tmp_path):
    host = LocalHost(tmp_path)
    try:
        host.backend.activate()
        host.wait()
        process = host.backend.runtime.live()
        assert process.child.stdin
        process.child.stdin.close()
        assert process.ended.wait(10)
        assert process.child.poll() is not None
    finally:
        host.close()
