"""Project the actual v2 Agent registry onto the gateway's own provider state."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hanafubuki_sdk import HostClient

if TYPE_CHECKING:
    from .runtime import Process


def protocol(values: dict[str, Any]) -> str:
    return "chatCompletions" if values.get("agentProtocol") == "chatCompletions" else "responses"


class Provider:
    """The host generates the ID. Never adopt a matching name or URL."""

    def __init__(self, host: HostClient, data: Path) -> None:
        self.host = host
        self.record = data / "agent-provider.json"
        self._lock = threading.RLock()
        self._failed = False
        self._process: Process | None = None
        self._id: str | None = None
        self._base: str | None = None
        self._disabled_by_extension = False
        self._count: int | None = None
        self._catalog_error: str | None = None
        try:
            value = json.loads(self.record.read_text(encoding="utf-8"))
            if isinstance(value.get("id"), str):
                self._id = value["id"]
                self._base = value.get("baseUrl") if isinstance(value.get("baseUrl"), str) else None
                self._disabled_by_extension = value.get("disabledByExtension") is True
        except (OSError, ValueError, AttributeError):
            pass

    def _save(self) -> None:
        self.record.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.record.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(
                {
                    "id": self._id,
                    "baseUrl": self._base,
                    "disabledByExtension": self._disabled_by_extension,
                }
            ),
            encoding="utf-8",
        )
        temporary.replace(self.record)

    def _owned(self, snapshot: dict[str, Any]) -> dict[str, Any] | None:
        return next((row for row in snapshot["providers"] if row["id"] == self._id), None)

    def sync(self, process: Process | None, *, retry: bool = False) -> None:
        with self._lock:
            self._process = process
            try:
                values = self.host.get_settings()
                wanted = bool(
                    process
                    and process.ready
                    and not process.stopping
                    and not process.ended.is_set()
                    and values.get("autoRegister", True)
                )
                if not wanted and self._id is None:
                    self._failed = False
                    return
                snapshot = self.host.agent_provider_snapshot()
                old = self._owned(snapshot)
                if old:
                    # A user may repurpose a once extension-owned Provider.
                    # Never move that row's key or custom headers to another endpoint.
                    if (
                        self._base is None
                        and process
                        and old["baseUrl"] == f"http://127.0.0.1:{process.port}/v1"
                    ):
                        self._base = old["baseUrl"]
                        self._save()
                    if old["baseUrl"] != self._base:
                        self._failed = True
                        return
                if old is None and not wanted:
                    return
                if wanted:
                    assert process is not None
                    desired = {
                        "displayName": old["displayName"] if old else "Hoshimi",
                        "enabled": self._disabled_by_extension or old is None or old["enabled"],
                        "protocol": "chat_completions"
                        if protocol(values) == "chatCompletions"
                        else "responses",
                        "baseUrl": f"http://127.0.0.1:{process.port}/v1",
                        "apiToken": old.get("apiToken") if old else None,
                        "requestHeaders": old.get("requestHeaders", []) if old else [],
                    }
                else:
                    assert old is not None
                    if not old["enabled"]:
                        self._failed = False
                        return
                    desired = {
                        key: old.get(key)
                        for key in (
                            "displayName",
                            "enabled",
                            "protocol",
                            "baseUrl",
                            "apiToken",
                            "requestHeaders",
                        )
                    }
                    desired["enabled"] = False
                if old and all(old.get(key) == value for key, value in desired.items()):
                    self._failed = False
                    return
                before = {row["id"] for row in snapshot["providers"]}
                result = self.host.agent_provider_write(
                    {
                        "expectedRevision": snapshot["revision"],
                        "providerId": old["id"] if old else None,
                        "provider": desired,
                    }
                )
                if not old:
                    new = [row for row in result["providers"] if row["id"] not in before]
                    if len(new) != 1:
                        raise RuntimeError("Unidentified own provider")
                    self._id = new[0]["id"]
                self._base = desired["baseUrl"]
                self._disabled_by_extension = not wanted
                self._save()
                self._count = None
                self._catalog_error = None
                self._failed = False
                if wanted and desired["enabled"]:
                    self._refresh_catalog()
            except (RuntimeError, ValueError, OSError, KeyError, TypeError):
                self._failed = True

    def _refresh_catalog(self) -> None:
        self._catalog_error = None
        self._count = None
        try:
            catalog = self.host.agent_provider_models({"providerIds": [self._id]})
            selected = next((entry for entry in catalog if entry["providerId"] == self._id), None)
            if selected is None or selected.get("error"):
                detail = str(selected.get("error", "")) if selected else ""
                self._catalog_error = (
                    "unauthorized"
                    if "401" in detail or "unauthorized" in detail.lower()
                    else "failed"
                )
                return
            self._count = len(selected["models"])
        except (RuntimeError, ValueError, OSError, KeyError, TypeError):
            self._catalog_error = "failed"

    def status(self, *, ready: bool, refresh: bool = False) -> dict[str, Any]:
        with self._lock:
            if ready and self._failed:
                self.sync(self._process, retry=True)
            result = {"state": "offline", "credentialConfigured": False, "modelCount": None}
            if not ready:
                return result
            if self._failed:
                result["state"] = "failed"
                return result
            try:
                if not self._id:
                    return result
                row = self._owned(self.host.agent_provider_snapshot())
                if not row or row.get("baseUrl") != self._base:
                    return result
                result["credentialConfigured"] = bool(row.get("apiToken"))
                if not row["enabled"]:
                    result["state"] = (
                        "disabled"
                        if self.host.get_settings().get("autoRegister", True)
                        else "offline"
                    )
                    return result
                result["state"] = "ready"
                if refresh:
                    self._refresh_catalog()
                if self._catalog_error:
                    result["state"] = self._catalog_error
                    return result
                if self._count is not None:
                    result["state"] = "connected" if self._count else "noModels"
                    result["modelCount"] = self._count
                return result
            except (RuntimeError, OSError, ValueError, KeyError, TypeError):
                result["state"] = "failed"
                return result
