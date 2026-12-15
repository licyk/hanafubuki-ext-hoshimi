"""Kardia hooks and page calls."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from auth.login import Login
from hanafubuki_extension import METHOD_NOT_FOUND, REQUEST_FAILED, Handler, Host, RpcError
from service.dashboard import Dashboard
from service.runtime import Runtime
from service.transport import GatewayError
from webview import open_task


class Backend(Handler):
    def initialize(self, host: Host, params: dict[str, Any]) -> dict[str, Any]:
        self.runtime = Runtime(host, Path(params["dataDir"]))
        self.dashboard = Dashboard(self.runtime)
        self.login = Login(self.dashboard)
        return super().initialize(host, params)

    def activate(self, host: Host) -> None:
        host.events_subscribe({"topics": ["settings"]})
        self.runtime.start(automatic=True)

    def deactivate(self, host: Host) -> None:
        self.runtime.close()
        self.login.end()

    def notification(self, host: Host, method: str, params: Any) -> None:
        if method == "event" and params.get("topic") == "settings":
            self.runtime.sync_provider()
        if method in ("process.output", "process.exit") and self.runtime.notice(method, params):
            self.login.end()

    def frame_call(
        self, host: Host, frame: str, method: str, params: Any, context: dict[str, Any]
    ) -> Any:
        if frame != "gateway":
            raise RpcError(METHOD_NOT_FOUND, "unknown page")
        try:
            if method == "service.status":
                return self.runtime.status()
            if method in ("provider.refresh", "provider.retry"):
                if method == "provider.retry":
                    self.runtime.sync_provider(retry=True)
                return self.runtime.status(refresh=True)
            if method == "service.start":
                self.runtime.start()
                return self.runtime.status()
            if method in ("service.stop", "service.restart"):
                self.login.end(cancel=True)
                self.runtime.stop(restart=method == "service.restart")
                return self.runtime.status()
            if method == "service.webview":
                return open_task(self.runtime)
            args = params if isinstance(params, dict) else {}
            if method.startswith("login."):
                return self.login.call(method.removeprefix("login."), args)
            if method == "dashboard.forget":
                self.login.end(cancel=True)
            if method.startswith("dashboard."):
                return self.dashboard.call(method.removeprefix("dashboard."), args)
            raise RpcError(METHOD_NOT_FOUND, "unknown action")
        except GatewayError as error:
            raise RpcError(REQUEST_FAILED, str(error)) from None
