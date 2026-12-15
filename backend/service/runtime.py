"""Hoshimi owns its sockets and data. The host owns the process and its child page."""

from __future__ import annotations

import sys
import threading
import time
from dataclasses import dataclass, field
from importlib.util import find_spec
from pathlib import Path
from typing import Any

from hanafubuki_extension import Host, RpcError
from hanafubuki_extension.protocol import ProcessRunParams

from .provider import Provider, protocol
from .transport import GatewayError, request


@dataclass
class Process:
    task: str
    port: int
    started: float
    marker: str = ""
    bound: bool = False
    ready: bool = False
    probing: bool = False
    stopping: bool = False
    restart: bool = False
    ended: threading.Event = field(default_factory=threading.Event)
    health_error: str | None = None


def command(data: Path, port: int) -> ProcessRunParams:
    package = find_spec("hoshimi")
    if not package or not package.origin:
        raise GatewayError("missingPackage")
    return {
        "argv": [
            sys.executable,
            "-m",
            "hoshimi",
            "serve",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--strict-port",
            "--no-open",
            "--ui",
        ],
        "webviewPort": port,
        "env": {
            "HOSHIMI_DATA_DIR": str(data / "data"),
            "HOSHIMI_LOG_LEVEL": "CRITICAL",
            "PYTHONPATH": str(Path(package.origin).parent.parent),
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        },
    }


def preferences(values: dict[str, Any]) -> tuple[bool, int]:
    port = values.get("port", 10600)
    if not isinstance(port, (int, float)) or not 1 <= port <= 65535 or int(port) != port:
        raise GatewayError("invalidPort")
    return bool(values.get("autoStart", True)), int(port)


class Runtime:
    def __init__(self, host: Host, data: Path) -> None:
        self.host = host
        self.provider = Provider(host)
        self.data = data
        self.lock = threading.Lock()
        self.process: Process | None = None
        self.error: str | None = None
        self.closed = False

    def start(self, *, automatic: bool = False) -> None:
        try:
            auto, port = preferences(self.host.settings_get()["values"])
            if automatic and not auto:
                return
            spec = command(self.data, port)
            # The watcher may announce a short-lived process before process.run returns.
            with self.lock:
                if self.closed or self.process is not None:
                    return
                self.error = None
                task = self.host.process_run(spec)["taskId"]
                self.process = Process(task, port, time.monotonic())
        except (RpcError, GatewayError) as error:
            self.error = str(error) if isinstance(error, GatewayError) else "startFailed"

    def stop(self, *, restart: bool = False) -> None:
        with self.lock:
            process = self.process
            if process:
                process.restart = restart
                if process.stopping:
                    return
                process.stopping = True
            else:
                self.error = None
        if not process:
            if restart:
                self.start()
            return
        try:
            self.host.process_cancel({"taskId": process.task})
        except RpcError:
            with self.lock:
                if process is self.process:
                    process.stopping = process.restart = False
                    raise GatewayError("stopFailed") from None

    def close(self) -> None:
        # Backend shutdown sweeps this process even if the host is already closing.
        with self.lock:
            self.closed = True
            if self.process:
                self.process.restart = False
                self.process.ended.set()

    def notice(self, method: str, params: dict[str, Any]) -> bool:
        """Return True only when this process ended."""
        with self.lock:
            process = self.process
            if not process or process.task != params.get("taskId"):
                return False
            if method == "process.output" and not process.bound and params["stream"] == "stdout":
                # Only probe a port after this very task has bound it. Never probe another server.
                marker = f"SERVER_READY url=http://127.0.0.1:{process.port}\n"
                text = process.marker + params["data"].replace("\r", "")
                process.bound = marker in text
                process.marker = "" if process.bound else text[-len(marker) :]
                if process.bound and not self.closed:
                    process.probing = True
                    threading.Thread(
                        target=self._await_health, args=(process,), daemon=True
                    ).start()
            if method != "process.exit":
                return False
            process.ended.set()
            self.process = None
            self.error = None
            if not process.stopping and params["status"] != "cancelled":
                self.error = "portBusy" if params.get("exitCode") == 3 else "processExited"
        if process.restart:
            self.start()
        return True

    def _await_health(self, process: Process) -> None:
        # The socket is reserved before Uvicorn starts accepting requests.
        deadline = time.monotonic() + 30
        try:
            while not process.ended.is_set():
                if self._probe(process) or process.health_error or time.monotonic() >= deadline:
                    return
                process.ended.wait(0.25)
        finally:
            process.probing = False

    def _probe(self, process: Process) -> bool:
        if process.stopping or process.ended.is_set():
            return False
        issue = None
        try:
            healthy = (
                request(self.host, process.port, "/health", timeout=1500).get("status") == "ok"
            )
        except GatewayError as error:
            healthy = False
            if str(error) == "networkDenied":
                issue = str(error)
        with self.lock:
            if process is not self.process or process.stopping or self.closed:
                return False
            changed = process.ready != healthy
            process.ready = healthy
            process.health_error = issue
        if changed:
            self.provider.sync(process)
        return healthy

    def live(self) -> Process:
        with self.lock:
            process = self.process
            if not process or process.stopping or not process.ready or self.closed:
                raise GatewayError("notReady")
            return process

    def sync_provider(self, *, retry: bool = False) -> None:
        with self.lock:
            process = self.process
        self.provider.sync(process, retry=retry)

    def status(self, *, refresh: bool = False) -> dict[str, Any]:
        values = self.host.settings_get()["values"]
        try:
            automatic, configured = preferences(values)
            issue = self.error
        except GatewayError as error:
            automatic, configured, issue = False, None, str(error)
        with self.lock:
            process = self.process
        state = "failed" if self.error else "stopped"
        if process:
            state = "starting"
            if process.bound and not process.probing:
                self._probe(process)
            issue = process.health_error or issue
            if process.ready:
                state = "ready"
            if state == "starting" and time.monotonic() - process.started > 30:
                state = "unreachable"
            if process.stopping:
                state = "restarting" if process.restart else "stopping"
        return {
            "state": state,
            "issue": issue,
            "autoStart": automatic,
            "autoRegister": values.get("autoRegister", True),
            "agentProtocol": protocol(values),
            "provider": self.provider.status(
                ready=state == "ready",
                refresh=refresh and state == "ready" and values.get("autoRegister", True),
            ),
            "configuredPort": configured,
            "port": process.port if process else None,
            "restartRequired": bool(process and configured and configured != process.port),
        }
