"""Lifecycle, port conflicts and authenticated v2 HTTP transport."""

import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from contextlib import suppress
from pathlib import Path

import httpx
import pytest
from hanafubuki_sdk import HostClient
from live_host import LocalHost, free_port
from main import GatewayApp, LoopbackHTTPServer, LoopbackProxyHandler
from service.transport import GatewayError

ROOT = Path(__file__).resolve().parents[1]


def test_only_literal_loopback_bypasses_the_normal_proxy_handler(monkeypatch):
    routed = []

    def forward(_self, req, proxy, scheme):
        routed.append((req.full_url, proxy, scheme))
        return "delegated"

    monkeypatch.setattr(urllib.request.ProxyHandler, "proxy_open", forward)
    proxy = "http://127.0.0.1:8080"
    handler = LoopbackProxyHandler({"http": proxy})
    for url in ("http://127.0.0.1:1234/v1/call", "http://[::1]:1234/v1/call"):
        assert handler.proxy_open(urllib.request.Request(url), proxy, "http") is None
    assert not routed
    for url in ("http://example.invalid/", "http://127.0.0.1.example.invalid/"):
        assert handler.proxy_open(urllib.request.Request(url), proxy, "http") == "delegated"
    assert routed == [
        ("http://example.invalid/", proxy, "http"),
        ("http://127.0.0.1.example.invalid/", proxy, "http"),
    ]


def test_gateway_binds_loopback_without_reverse_dns(tmp_path, monkeypatch):
    import threading
    from http.server import BaseHTTPRequestHandler

    def forbidden_dns(*_args, **_kwargs):
        raise AssertionError("literal loopback HTTP server must not call getfqdn")

    monkeypatch.setattr(socket, "getfqdn", forbidden_dns)
    with pytest.raises(ValueError, match="literal loopback"):
        LoopbackHTTPServer(("0.0.0.0", 0), BaseHTTPRequestHandler)
    host = HostClient("test.hoshimi", 0, str(tmp_path), "", "fixture-token")
    with GatewayApp(host).create_server(0) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            assert server.server_name == "127.0.0.1"
            assert server.server_port == server.server_address[1] > 0
            assert server.server_address[0] == "127.0.0.1"
            with httpx.Client(trust_env=False, timeout=5) as client:
                base = f"http://127.0.0.1:{server.server_port}"
                assert client.get(base + "/health").json() == {
                    "ok": True,
                    "extensionId": "test.hoshimi",
                }
                assert (
                    client.post(base + "/rpc", json={"method": "service.status"}).status_code
                    == 401
                )
        finally:
            server.shutdown()
            worker.join(timeout=3)


def test_authenticated_guest_with_actual_sdk_and_http_bridge(tmp_path):
    import threading
    from http.server import BaseHTTPRequestHandler

    bridge_called = threading.Event()
    proxy_called = threading.Event()

    class Bridge(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path == "/v1/call"
            assert self.headers["Authorization"] == "Bearer fixture-token"
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert body["extensionId"] == "test.hoshimi"
            assert body["method"] == "extensions.settings.get"
            bridge_called.set()
            result = json.dumps({"result": {"autoStart": False}}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(result)))
            self.end_headers()
            self.wfile.write(result)

        def log_message(self, *args):
            pass

    class ProxyTrap(BaseHTTPRequestHandler):
        def do_POST(self):
            # Never forward credentials. This loopback-only fake proxy proves
            # that the actual SDK client does not inherit a system/env proxy.
            proxy_called.set()
            self.send_error(502)

        def log_message(self, *args):
            pass

    bridge = LoopbackHTTPServer(("127.0.0.1", 0), Bridge)
    proxy = LoopbackHTTPServer(("127.0.0.1", 0), ProxyTrap)
    servers = (bridge, proxy)
    workers = [threading.Thread(target=server.serve_forever, daemon=True) for server in servers]
    for worker in workers:
        worker.start()
    port = free_port()
    proxy_url = f"http://127.0.0.1:{proxy.server_port}"
    output = tmp_path / "gateway-test.log"
    try:
        with output.open("wb") as log:
            child = subprocess.Popen(
                [sys.executable, "-X", "faulthandler", "-u", str(ROOT / "backend/main.py")],
                cwd=ROOT,
                stdout=log,
                stderr=subprocess.STDOUT,
                env={
                    **os.environ,
                    "HANAFUBUKI_EXT_ID": "test.hoshimi",
                    "HANAFUBUKI_EXT_DATA": str(tmp_path),
                    "HANAFUBUKI_EXT_PORT": str(port),
                    "HANAFUBUKI_HOST_URL": f"http://127.0.0.1:{bridge.server_port}",
                    "HANAFUBUKI_HOST_TOKEN": "fixture-token",
                    "HTTP_PROXY": proxy_url,
                    "http_proxy": proxy_url,
                    "HTTPS_PROXY": proxy_url,
                    "https_proxy": proxy_url,
                    "ALL_PROXY": proxy_url,
                    "all_proxy": proxy_url,
                    "NO_PROXY": "",
                    "no_proxy": "",
                },
            )
            try:
                with httpx.Client(trust_env=False, timeout=5) as client:
                    base = f"http://127.0.0.1:{port}"
                    until = time.monotonic() + 30
                    last_health = "no reply"
                    while time.monotonic() < until and child.poll() is None:
                        try:
                            health = client.get(base + "/health", timeout=0.5)
                            last_health = f"HTTP {health.status_code}"
                            if health.status_code == 200 and health.json() == {
                                "ok": True,
                                "extensionId": "test.hoshimi",
                            }:
                                break
                        except (httpx.HTTPError, ValueError) as error:
                            last_health = type(error).__name__
                        time.sleep(0.1)
                    else:
                        # The guest is the fixture's own process and the test
                        # already failed its bounded readiness gate. Capture a
                        # stack from a stuck POSIX guest before cleanup, without
                        # changing how the production entry point starts.
                        exit_code = child.poll()
                        if exit_code is None and os.name != "nt":
                            with suppress(ProcessLookupError):
                                child.send_signal(signal.SIGABRT)
                            with suppress(subprocess.TimeoutExpired):
                                child.wait(timeout=5)
                        details = output.read_text(encoding="utf-8", errors="replace")
                        if len(details) > 16000:
                            details = details[:12000] + "\n...\n" + details[-4000:]
                        pytest.fail(
                            f"Gateway failed to become ready (exit={exit_code}, "
                            f"health={last_health}, bridge={bridge_called.is_set()}, "
                            f"proxy={proxy_called.is_set()}): {details}"
                        )
                    assert not proxy_called.is_set(), "Host SDK routed loopback bearer via a proxy"
                    assert bridge_called.is_set(), "Missing SDK Bridge settings call"
                    assert (
                        client.post(base + "/rpc", json={"method": "service.status"}).status_code
                        == 401
                    )
                    # WebView preflight includes the host SDK's own header in
                    # addition to the RPC bearer and JSON content type.
                    origin = "http://tauri.localhost"
                    sdk_header = "X-Hanafubuki-Extension-Token"
                    preflight_headers = {
                        "Origin": origin,
                        "Access-Control-Request-Method": "POST",
                        "Access-Control-Request-Headers": (
                            "authorization,content-type,x-hanafubuki-extension-token"
                        ),
                    }
                    preflight = client.options(base + "/rpc", headers=preflight_headers)
                    assert preflight.status_code == 204
                    assert preflight.headers["Access-Control-Allow-Origin"] == origin
                    allowed_methods = preflight.headers["Access-Control-Allow-Methods"]
                    assert set(allowed_methods.lower().split(", ")) == {"get", "post", "options"}
                    assert {
                        name.strip().lower()
                        for name in preflight.headers["Access-Control-Allow-Headers"].split(",")
                    } == {"authorization", "content-type", sdk_header.lower()}
                    assert "Access-Control-Allow-Credentials" not in preflight.headers
                    denied = client.options(
                        base + "/rpc", headers={**preflight_headers, "Origin": "https://evil.invalid"}
                    )
                    assert denied.status_code == 403
                    assert "Access-Control-Allow-Origin" not in denied.headers
                    assert "Access-Control-Allow-Headers" not in denied.headers

                    # CORS permission for the SDK header must never turn it into
                    # an alternative credential. The original bearer is required.
                    for authorization in ({}, {"Authorization": "Bearer wrong"}):
                        assert (
                            client.post(
                                base + "/rpc",
                                headers={
                                    "Origin": origin, sdk_header: "fixture-token", **authorization
                                },
                                json={"method": "service.status"},
                            ).status_code
                            == 401
                        )
                    headers = {
                        "Authorization": "Bearer fixture-token",
                        "Origin": origin,
                        sdk_header: "fixture-token",
                    }
                    assert (
                        client.post(
                            base + "/rpc",
                            headers={**headers, "Origin": "https://evil.invalid"},
                            json={"method": "service.start"},
                        ).status_code
                        == 401
                    )
                    reply = client.post(
                        base + "/rpc", headers=headers, json={"method": "service.status"}
                    )
                    assert reply.json()["result"]["state"] == "stopped"
                    assert reply.headers["Access-Control-Allow-Origin"] == "http://tauri.localhost"
                    assert reply.headers["Cache-Control"] == "no-store"
                    assert not proxy_called.is_set(), "Authenticated RPC used a proxy"
            finally:
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait(timeout=5)
    finally:
        for server, worker in zip(servers, workers, strict=True):
            server.shutdown()
            server.server_close()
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
