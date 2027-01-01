"""Start the authenticated v2 loopback supervisor."""

from __future__ import annotations

import hmac
import ipaddress
import json
import signal
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from typing import Any
from urllib.parse import urlsplit

sys.dont_write_bytecode = True

from hanafubuki_sdk import ExtensionApp, HostClient  # noqa: E402
from protocol.backend import Backend  # noqa: E402
from service.transport import GatewayError  # noqa: E402

ORIGINS = {"http://tauri.localhost", "https://tauri.localhost", "tauri://localhost"}


class LoopbackProxyHandler(urllib.request.ProxyHandler):
    """Keep the SDK Host Bridge direct without disabling upstream proxies."""

    def proxy_open(self, req: urllib.request.Request, proxy: str, scheme: str) -> Any:
        try:
            hostname = urlsplit(req.full_url).hostname
            if hostname is not None and ipaddress.ip_address(hostname).is_loopback:
                return None
        except ValueError:
            pass
        return super().proxy_open(req, proxy, scheme)


class LoopbackHTTPServer(ThreadingHTTPServer):
    """Bind only a literal loopback IP, without blocking on reverse DNS."""

    def server_bind(self) -> None:
        host = self.server_address[0]
        if not ipaddress.ip_address(host).is_loopback:
            raise ValueError("Gateway must bind a literal loopback IP")
        # HTTPServer.server_bind calls socket.getfqdn after binding. A local
        # supervisor neither needs nor should wait for a DNS/mDNS lookup.
        # Keep standard TCP bind/reuse behavior and the HTTPServer attributes.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class GatewayApp(ExtensionApp):
    def __init__(self, host: HostClient | None = None) -> None:
        super().__init__(host)
        self.backend = Backend(self.host, Path(self.host.data_dir))

    def create_server(self, port: int | None = None) -> ThreadingHTTPServer:
        app = self

        class Handler(BaseHTTPRequestHandler):
            def reply(self, status: int, value: Any) -> None:
                raw = json.dumps(value).encode("utf-8")
                self.send_response(status)
                origin = self.headers.get("Origin")
                if origin in ORIGINS:
                    self.send_header("Access-Control-Allow-Origin", origin)
                    # The SDK's backend.fetch adds its own header. Allow the
                    # browser to send it, but authenticate RPC only by bearer.
                    self.send_header(
                        "Access-Control-Allow-Headers",
                        "Authorization, Content-Type, X-Hanafubuki-Extension-Token",
                    )
                    self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                    self.send_header("Vary", "Origin")
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def allowed(self) -> bool:
                origin = self.headers.get("Origin")
                token = self.headers.get("Authorization", "")
                return (
                    (origin is None or origin in ORIGINS)
                    and bool(app.host.host_token)
                    and hmac.compare_digest(
                        token.encode(), ("Bearer " + app.host.host_token).encode()
                    )
                )

            def do_OPTIONS(self) -> None:
                self.reply(204 if self.headers.get("Origin") in ORIGINS else 403, {})

            def do_GET(self) -> None:
                if self.path == "/health":
                    self.reply(200, {"ok": True, "extensionId": app.host.ext_id})
                else:
                    self.reply(404, {"error": "unknownAction"})

            def do_POST(self) -> None:
                if not self.allowed():
                    self.reply(401, {"error": "unauthorized"})
                    return
                if self.path != "/rpc":
                    self.reply(404, {"error": "unknownAction"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 1 <= length <= 65536:
                        raise ValueError()
                    self.connection.settimeout(10)
                    body = json.loads(self.rfile.read(length))
                    method = body["method"]
                    if not isinstance(method, str):
                        raise ValueError()
                    value = app.backend.call(method, body.get("payload"))
                except GatewayError as error:
                    self.reply(400, {"error": str(error)})
                    return
                except (ValueError, KeyError, TypeError, OSError):
                    self.reply(400, {"error": "invalidRequest"})
                    return
                except Exception:
                    self.reply(500, {"error": "requestFailed"})
                    return
                self.reply(200, {"result": value})

            def log_message(self, format: str, *args: Any) -> None:
                pass

        return LoopbackHTTPServer(("127.0.0.1", self.host.port if port is None else port), Handler)

    def run(self, port: int | None = None) -> None:
        server = self.create_server(port)

        def stop(*_: Any) -> None:
            threading.Thread(target=server.shutdown, daemon=True).start()

        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, stop)
        self.backend.activate()
        try:
            server.serve_forever()
        finally:
            self.backend.deactivate()
            server.server_close()


if __name__ == "__main__":
    # The SDK uses urllib for the local Host Bridge. Never send its loopback
    # bearer via an environment/system proxy, including on macOS. This opener
    # affects only this supervised process; non-loopback routes keep normal
    # proxy discovery, and the Hoshimi child keeps its original environment.
    urllib.request.install_opener(urllib.request.build_opener(LoopbackProxyHandler()))
    GatewayApp().run()
