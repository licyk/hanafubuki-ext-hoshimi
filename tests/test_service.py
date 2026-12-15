"""Lifecycle, port conflicts and API 2 transport."""

import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from guest_host import ExtensionGuest
from hanafubuki_extension import RpcError
from live_host import LocalHost, free_port

ROOT = Path(__file__).resolve().parents[1]


def test_global_guest_does_not_start_when_disabled(tmp_path):
    process = subprocess.Popen(
        [sys.executable, str(ROOT / "backend" / "main.py")],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    def reply(method, params):
        if method == "events.subscribe":
            assert params["topics"] == ["settings"]
            return {"result": params}
        if method == "agent.provider":
            assert params["action"] == {"kind": "status"}
            return {
                "result": {"state": "offline", "credentialConfigured": False, "modelCount": None}
            }
        assert method == "settings.get"
        return {"result": {"values": {"autoStart": False}}}

    guest = ExtensionGuest(process, reply)
    try:
        meta = guest.call("initialize", {"dataDir": str(tmp_path), "protocolVersion": 2})["result"]
        assert "activate" in meta["hooks"]
        assert guest.call("activate") == {"result": {}}
        result = guest.call("ui.frame.call", {"frame": "gateway", "method": "service.status"})
        assert result["result"]["state"] == "stopped"
        assert result["result"]["configuredPort"] == 10600
        unknown = guest.call("ui.frame.call", {"frame": "foreign", "method": "service.start"})
        assert "error" in unknown
        assert guest.call("shutdown") == {"result": {}}
    finally:
        guest.close()


def test_startup_probes_its_own_service_without_a_frame(tmp_path):
    host = LocalHost(tmp_path)
    try:
        host.backend.activate(host)
        deadline = time.monotonic() + 20
        process = host.backend.runtime.process
        assert process is not None
        while not process.ready and time.monotonic() < deadline:
            time.sleep(0.05)
        assert process.bound and process.ready
        assert host.backend.runtime.live().task == "process-0"
        host.backend.runtime.stop()
        assert process.ended.wait(10)
    finally:
        host.close()


def test_live_service_has_one_task_and_restarts_with_new_settings(tmp_path):
    host = LocalHost(tmp_path)
    try:
        host.backend.activate(host)
        port = host.settings["port"]
        host.page("service.start")
        assert len(host.launches) == 1
        assert host.launches[0]["webviewPort"] == port
        assert "instanceId" not in host.launches[0]
        assert host.wait()["port"] == port
        assert host.page("service.webview") == {"taskId": "process-0"}
        runtime = tmp_path / "data" / "server.json"
        assert json.loads(runtime.read_text())["port"] == port
        page = host.client.get(f"http://127.0.0.1:{port}/")
        assert page.status_code == 200 and "html" in page.headers["content-type"]
        sentinel = runtime.with_name("existing-file")
        sentinel.write_text("retain")
        changed = free_port()
        host.settings["port"] = changed
        assert host.page("service.status")["restartRequired"]
        host.page("service.restart")
        assert host.wait()["port"] == changed
        assert host.page("service.webview") == {"taskId": "process-1"}
        host.backend.notification(host, "process.exit", {"taskId": "process-0", "status": "failed"})
        assert host.page("service.status")["state"] == "ready"
        host.page("service.stop")
        host.wait("stopped")
        with pytest.raises(RpcError, match="notReady"):
            host.page("service.webview")
        assert sentinel.read_text() == "retain"
    finally:
        host.close()


def test_port_conflict_never_sends_even_health_to_the_other_server(tmp_path):
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen(1)
        host = LocalHost(tmp_path, port=occupied.getsockname()[1])
        try:
            host.backend.activate(host)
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
        host.backend.activate(host)
        assert host.page("service.status")["issue"] == "invalidPort"
        assert not host.launches
    finally:
        host.close()
