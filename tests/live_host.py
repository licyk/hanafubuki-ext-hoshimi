"""Test port for the host executor and HTTP calls. Runs the packaged Hoshimi CLI."""

from __future__ import annotations

import os
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import httpx
from hanafubuki_extension import REQUEST_FAILED, Host, RpcError
from protocol.backend import Backend


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class LocalHost(Host):
    def __init__(self, directory: Path, *, automatic: bool = True, port: int | None = None):
        self.folder = directory
        self.settings: dict[str, Any] = {"autoStart": automatic, "port": port or free_port()}
        self.workers: list[threading.Thread] = []
        self.children: dict[str, subprocess.Popen[bytes]] = {}
        self.launches: list[dict[str, Any]] = []
        self.requests: list[str] = []
        self.bound = threading.Event()
        self.bindings: list[dict[str, Any]] = []
        self.provider_error = False
        self.refreshes = 0
        self.output: list[str] = []
        self.entries: dict[tuple[str, str], str] = {}
        self.keyring = True
        self.flows: list[str] = []
        self.opened: list[str] = []
        self.denied = False
        self.patches: list[str] = []
        self.client = httpx.Client(trust_env=False)
        self.backend = Backend()
        self.initialize_params = {"dataDir": str(directory)}
        self.backend.initialize(self, self.initialize_params)

    def call(self, method: str, params: Any = None) -> Any:
        if method == "settings.get":
            return {"values": dict(self.settings)}
        if method == "events.subscribe":
            assert params["topics"] == ["settings"]
            return params
        if method == "agent.provider":
            assert params["id"] == "gateway"
            action = params["action"]
            if action["kind"] == "bind":
                self.bindings.append(action)
                if self.provider_error:
                    raise RpcError(REQUEST_FAILED, "private failure")
                self.bound.set()
            if action["kind"] == "unbind":
                assert self.bindings[-1]["taskId"] == action["taskId"]
                self.bound.clear()
            if action["kind"] == "refresh":
                self.refreshes += 1
            return {
                "state": "connected" if self.bound.is_set() else "offline",
                "credentialConfigured": self.bound.is_set(),
                "modelCount": 12 if self.bound.is_set() else None,
            }
        if method == "process.cancel":
            self.children[params["taskId"]].terminate()
            return {}
        if method == "process.run":
            task = f"process-{len(self.launches)}"
            self.launches.append(params)
            child = subprocess.Popen(
                params["argv"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                env={**os.environ, **params["env"]},
                cwd=self.folder,
            )
            self.children[task] = child
            worker = threading.Thread(target=self._watch, args=(task, child), daemon=True)
            self.workers.append(worker)
            worker.start()
            return {"taskId": task}
        if method == "auth.begin":
            assert not self.flows and not params["loopback"]
            self.flows.append("host-flow")
            return {"flowId": "host-flow", "redirectUri": None}
        if method == "auth.open":
            assert params["flowId"] in self.flows
            if self.denied:
                raise RpcError(REQUEST_FAILED, "cannot open")
            self.opened.append(params["url"])
            return {}
        if method == "auth.end":
            self.flows.remove(params["flowId"])
            return {}
        if method.startswith("credentials."):
            if not self.keyring:
                raise RpcError(REQUEST_FAILED, "no user keyring")
            key = params["account"], params["key"]
            if method == "credentials.set":
                self.entries[key] = params["value"]
            if method == "credentials.delete":
                self.entries.pop(key, None)
            return {"value": self.entries.get(key)}
        if method == "http.request":
            if params["method"] == "PATCH":
                self.patches.append(params["body"])
            self.requests.append(params["url"].split("?")[0])
            try:
                reply = self.client.request(
                    params["method"],
                    params["url"],
                    timeout=params["timeoutMs"] / 1000,
                    headers=[(h["name"], h["value"]) for h in params["headers"]],
                    content=params.get("body"),
                )
            except httpx.HTTPError:
                raise RpcError(REQUEST_FAILED, "HTTP request failed") from None
            if len(reply.content) > params["maxBytes"]:
                raise RpcError(REQUEST_FAILED, "HTTP response exceeds maxBytes")
            return {"status": reply.status_code, "body": reply.text, "headers": []}
        raise AssertionError(method)

    def _watch(self, task: str, child: subprocess.Popen[bytes]) -> None:
        assert child.stdout
        for line in child.stdout:
            text = line.decode(errors="replace")
            self.output.append(text)
            for chunk in (text[:6], text[6:]):
                self.backend.notification(
                    self, "process.output", {"taskId": task, "stream": "stdout", "data": chunk}
                )
        code = child.wait()
        if self.bindings and self.bindings[-1]["taskId"] == task:
            self.bound.clear()
        self.backend.notification(
            self,
            "process.exit",
            {"taskId": task, "status": "exited" if code == 0 else "failed", "exitCode": code},
        )

    def change(self, **values: Any) -> None:
        self.settings.update(values)
        self.backend.notification(
            self, "event", {"topic": "settings", "data": {"values": self.settings}}
        )

    def page(self, method: str, **params: Any) -> Any:
        return self.backend.frame_call(self, "gateway", method, params, {})

    def wait(self, state: str = "ready", *, timeout: float = 20) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while True:
            status = self.page("service.status")
            if status["state"] == state:
                return status
            if time.monotonic() > deadline or status["state"] == "failed":
                raise AssertionError(status)
            time.sleep(0.05)

    def close(self) -> None:
        self.backend.deactivate(self)
        for process in self.children.values():
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        for worker in self.workers:
            worker.join(timeout=5)
        self.client.close()
