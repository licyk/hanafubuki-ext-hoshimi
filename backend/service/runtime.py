"""Independent, parent-owned Hoshimi subprocess and loopback health lifecycle."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import uuid
from contextlib import suppress
from dataclasses import dataclass, field
from importlib.util import find_spec
from pathlib import Path
from typing import Any

from hanafubuki_sdk import HostClient

from .provider import Provider, protocol
from .transport import GatewayError, request


@dataclass
class Process:
    task: str
    port: int
    started: float
    child: subprocess.Popen[bytes] | None = None
    bound: bool = False
    ready: bool = False
    stopping: bool = False
    restart: bool = False
    ended: threading.Event = field(default_factory=threading.Event)
    health_error: str | None = None


def command(data: Path, port: int) -> dict[str, Any]:
    package = find_spec("hoshimi")
    if not package or not package.origin:
        raise GatewayError("missingPackage")
    # Keep host user-site dependencies, but never inherit host token or user Hoshimi config.
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("HANAFUBUKI_", "HOSHIMI_"))
    }
    env.update(
        {
            "HOSHIMI_DATA_DIR": str(data / "data"),
            "HOSHIMI_LOG_LEVEL": "CRITICAL",
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    return {
        "argv": [
            sys.executable,
            "-u",
            str(Path(__file__).with_name("child.py")),
            "serve",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--strict-port",
            "--no-open",
            "--ui",
        ],
        "env": env,
    }


def preferences(values: dict[str, Any]) -> tuple[bool, int]:
    port = values.get("port", 10600)
    if type(port) not in (int, float) or not 1 <= port <= 65535 or int(port) != port:
        raise GatewayError("invalidPort")
    return bool(values.get("autoStart", True)), int(port)


class Runtime:
    def __init__(self, host: HostClient, data: Path) -> None:
        self.host = host
        self.provider = Provider(host, data)
        self.data = data
        self.lock = threading.RLock()
        self.process: Process | None = None
        self.error: str | None = None
        self.closed = False
        self.on_exit = lambda: None
        self.monitor_stop = threading.Event()
        self.monitor = threading.Thread(target=self._monitor, daemon=True)

    def activate(self) -> None:
        self.start(automatic=True)
        self.monitor.start()

    def start(self, *, automatic: bool = False) -> None:
        try:
            auto, port = preferences(self.host.get_settings())
            if automatic and not auto:
                self.provider.sync(None)
                return
            spec = command(self.data, port)
            with self.lock:
                if self.closed or self.process is not None:
                    return
                self.error = None
                self.data.mkdir(parents=True, exist_ok=True)
                child = subprocess.Popen(
                    spec["argv"],
                    cwd=self.data,
                    env=spec["env"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
                process = self.process = Process(uuid.uuid4().hex, port, time.monotonic(), child)
                threading.Thread(target=self._watch, args=(process,), daemon=True).start()
        except (OSError, RuntimeError, GatewayError) as error:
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
        self.provider.sync(None)
        if not process:
            if restart:
                self.start()
            return
        if process.child is not None:
            try:
                assert process.child.stdin
                process.child.stdin.write(b"S")
                process.child.stdin.flush()
                threading.Thread(target=self._stop_timeout, args=(process,), daemon=True).start()
            except OSError:
                if process.child.poll() is None:
                    raise GatewayError("stopFailed") from None

    def _stop_timeout(self, process: Process) -> None:
        if not process.ended.wait(5) and process.child and process.child.poll() is None:
            with suppress(OSError):
                process.child.terminate()

    def close(self) -> None:
        with self.lock:
            self.closed = True
            process = self.process
            if process:
                process.restart = False
        self.monitor_stop.set()
        with suppress(GatewayError):
            self.stop()
        if process and process.child:
            try:
                process.child.wait(timeout=4)
            except subprocess.TimeoutExpired:
                process.child.kill()
                process.child.wait(timeout=5)
            process.ended.wait(5)
        if self.monitor.is_alive():
            self.monitor.join(timeout=3)

    def _watch(self, process: Process) -> None:
        child = process.child
        assert child and child.stdout
        marker = f"SERVER_READY url=http://127.0.0.1:{process.port}"
        for line in child.stdout:
            # Never log child output (which may contain private provider information).
            if line.decode(errors="replace").strip() == marker:
                with self.lock:
                    if process is self.process and not process.stopping:
                        process.bound = True
        code = child.wait()
        if child.stdin:
            child.stdin.close()
        child.stdout.close()
        with self.lock:
            process.ended.set()
            if process is not self.process:
                return
            self.process = None
            self.error = (
                None if process.stopping else ("portBusy" if code == 3 else "processExited")
            )
        self.on_exit()
        self.provider.sync(None)
        if process.restart and not self.closed:
            self.start()

    def _monitor(self) -> None:
        while not self.monitor_stop.is_set():
            with self.lock:
                process = self.process
            if process and process.bound:
                self._probe(process)
                self.provider.sync(process)
            self.monitor_stop.wait(0.25 if process and not process.ready else 2)

    def _probe(self, process: Process) -> bool:
        if process.stopping or process.ended.is_set() or not process.bound:
            return False
        try:
            healthy = (
                request(self.host, process.port, "/health", timeout=1500).get("status") == "ok"
            )
        except GatewayError:
            healthy = False
        with self.lock:
            if process is not self.process or process.stopping or self.closed:
                return False
            changed = process.ready != healthy
            process.ready = healthy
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
        try:
            values = self.host.get_settings()
            automatic, configured = preferences(values)
            issue = self.error
        except (RuntimeError, GatewayError) as error:
            values, automatic, configured = {}, False, None
            issue = str(error) if isinstance(error, GatewayError) else "requestFailed"
        with self.lock:
            process = self.process
        state = "failed" if self.error else "stopped"
        if process:
            state = "starting"
            if process.ready:
                state = "ready"
            elif time.monotonic() - process.started > 30:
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
                ready=state == "ready", refresh=refresh and state == "ready"
            ),
            "configuredPort": configured,
            "port": process.port if process else None,
            "restartRequired": bool(process and configured and configured != process.port),
        }
