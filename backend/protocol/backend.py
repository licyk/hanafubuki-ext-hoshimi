"""Kardia hooks and page calls."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from hanafubuki_extension import METHOD_NOT_FOUND, REQUEST_FAILED, Handler, Host, RpcError
from service.dashboard import Dashboard
from service.runtime import Runtime
from service.transport import GatewayError
from webview import open_task


class Backend(Handler):
    def initialize(self, host: Host, params: dict[str, Any]) -> dict[str, Any]:
        self.runtime = Runtime(host, Path(params["dataDir"]))
        self.dashboard = Dashboard(self.runtime)
        return super().initialize(host, params)

    def activate(self, host: Host) -> None:
        self.runtime.start(automatic=True)

    def deactivate(self, host: Host) -> None:
        self.runtime.close()

    def notification(self, host: Host, method: str, params: Any) -> None:
        if method in ("process.output", "process.exit"):
            self.runtime.notice(method, params)

    def frame_call(
        self, host: Host, frame: str, method: str, params: Any, context: dict[str, Any]
    ) -> Any:
        if frame != "gateway":
            raise RpcError(METHOD_NOT_FOUND, "unknown page")
        try:
            if method == "service.status":
                return self.runtime.status()
            if method == "service.start":
                self.runtime.start()
                return self.runtime.status()
            if method in ("service.stop", "service.restart"):
                self.runtime.stop(restart=method == "service.restart")
                return self.runtime.status()
            if method == "service.webview":
                return open_task(self.runtime)
            if method.startswith("dashboard."):
                return self.dashboard.call(
                    method.removeprefix("dashboard."), params if isinstance(params, dict) else {}
                )
            raise RpcError(METHOD_NOT_FOUND, "unknown action")
        except GatewayError as error:
            raise RpcError(REQUEST_FAILED, str(error)) from None
