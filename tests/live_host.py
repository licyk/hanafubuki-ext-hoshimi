"""Test fixture for v2 host APIs; launches the official package via real supervisor."""

from __future__ import annotations

import json
import socket
import threading
import time
from pathlib import Path
from typing import Any

import httpx
from auth import login, management
from hanafubuki_sdk import HostClient
from protocol.backend import Backend
from service import dashboard, runtime
from service.transport import GatewayError
from service.transport import request as real_request


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class LocalHost(HostClient):
    def __init__(self, directory: Path, *, automatic: bool = True, port: int | None = None):
        super().__init__("test.hoshimi", free_port(), str(directory), "", "fixture")
        self.settings: dict[str, Any] = {"autoStart": automatic, "port": port or free_port()}
        self.requests: list[str] = []
        self.bound = threading.Event()
        self.bindings: list[dict[str, Any]] = []
        self.provider_error = False
        self.refreshes = 0
        self.entries: dict[str, str] = {}
        self.keyring = True
        self.flows: list[str] = []
        self.opened: list[str] = []
        self.denied = False
        self.patches: list[str] = []
        self.output: list[str] = []
        self.client = httpx.Client(trust_env=False)
        self.use_mock = False
        self.revision = 0
        self.providers = [
            {
                "id": "unrelated",
                "displayName": "Other",
                "enabled": True,
                "baseUrl": "https://example.invalid",
                "protocol": "responses",
                "apiToken": "UNRELATED",
                "requestHeaders": [],
            }
        ]
        self.backend = Backend(self, directory)
        self.originals = [
            (module, module.request) for module in (login, management, dashboard, runtime)
        ]
        for module, _ in self.originals:
            module.request = self.record_request
        self.launches: list[dict[str, Any]] = []
        self.original_popen = runtime.subprocess.Popen

        def popen(argv, **kwargs):
            self.launches.append({"argv": argv})
            return self.original_popen(argv, **kwargs)

        runtime.subprocess.Popen = popen

    def record_request(self, host, port, path, *, token="", method="GET", body=None, timeout=5000):
        self.requests.append(f"http://127.0.0.1:{port}{path.split('?')[0]}")
        if method == "PATCH":
            self.patches.append(json.dumps(body))
        if not self.use_mock:
            return real_request(
                host, port, path, token=token, method=method, body=body, timeout=timeout
            )
        response = self.client.request(
            method,
            f"http://127.0.0.1:{port}{path}",
            headers={"Authorization": "Bearer " + token},
            json=body,
        )
        if response.status_code != 200:
            raise GatewayError("requestFailed")
        value = response.json()
        return {"providers": value} if isinstance(value, list) else value

    def get_settings(self):
        return dict(self.settings)

    def agent_provider_snapshot(self):
        return {"revision": self.revision, "providers": [dict(row) for row in self.providers]}

    def agent_provider_write(self, request):
        assert request["expectedRevision"] == self.revision
        provider = dict(request["provider"])
        id_ = request["providerId"]
        if provider["enabled"]:
            self.bindings.append(provider)
            self.bound.set()
            if self.provider_error:
                raise RuntimeError("private failure")
        else:
            self.bound.clear()
        if id_ is None:
            self.providers.append({"id": "owned", **provider})
        else:
            assert id_ == "owned"
            self.providers = [
                row if row["id"] != id_ else {"id": id_, **provider} for row in self.providers
            ]
        self.revision += 1
        return self.agent_provider_snapshot()

    def agent_provider_models(self, request):
        assert request == {"providerIds": ["owned"]}
        self.refreshes += 1
        return [{"providerId": "owned", "models": [{}] * 12, "error": None}]

    def auth_begin(self, *, loopback=True, callback_path=None):
        assert not self.flows and not loopback
        self.flows.append("host-flow")
        return {"id": "host-flow", "url": None}

    def auth_open(self, url):
        assert self.flows
        if self.denied:
            raise RuntimeError("cannot open")
        self.opened.append(url)

    def auth_end(self, session_id):
        self.flows.remove(session_id)

    def credentials_get(self, key):
        if not self.keyring:
            raise RuntimeError("no user keyring")
        return self.entries.get(key)

    def credentials_set(self, key, value):
        if not self.keyring:
            raise RuntimeError("no user keyring")
        self.entries[key] = value

    def credentials_delete(self, key):
        if not self.keyring:
            raise RuntimeError("no user keyring")
        self.entries.pop(key, None)

    def change(self, **values: Any) -> None:
        self.settings.update(values)
        self.backend.runtime.sync_provider()

    def page(self, method: str, **params: Any) -> Any:
        return self.backend.call(method, params)

    def wait(self, state: str = "ready", *, timeout: float = 25) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while True:
            status = self.page("service.status")
            if status["state"] == state:
                return status
            if time.monotonic() > deadline or status["state"] == "failed":
                raise AssertionError(status)
            time.sleep(0.05)

    def close(self) -> None:
        self.backend.deactivate()
        for module, original in self.originals:
            module.request = original
        runtime.subprocess.Popen = self.original_popen
        self.client.close()
