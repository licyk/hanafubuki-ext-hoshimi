"""HTTP-facing dashboard action router."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from auth.login import Login
from hanafubuki_sdk import HostClient
from service.dashboard import Dashboard
from service.runtime import Runtime
from service.transport import GatewayError


class Backend:
    def __init__(self, host: HostClient, data: Path) -> None:
        self.runtime = Runtime(host, data)
        self.dashboard = Dashboard(self.runtime)
        self.login = Login(self.dashboard)
        self.runtime.on_exit = self.login.end

    def activate(self) -> None:
        self.runtime.activate()

    def deactivate(self) -> None:
        self.login.end(cancel=True)
        self.runtime.close()

    def call(self, method: str, params: Any = None) -> Any:
        if method == "service.status":
            return self.runtime.status()
        if method == "provider.sync":
            self.runtime.sync_provider()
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
            return {"url": f"http://127.0.0.1:{self.runtime.live().port}/"}
        args = params if isinstance(params, dict) else {}
        if method.startswith("login."):
            return self.login.call(method.removeprefix("login."), args)
        if method == "dashboard.forget":
            self.login.end(cancel=True)
        if method.startswith("dashboard."):
            return self.dashboard.call(method.removeprefix("dashboard."), args)
        raise GatewayError("unknownAction")
