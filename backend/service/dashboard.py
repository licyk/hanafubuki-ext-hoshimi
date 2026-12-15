"""Project a small management UI. No configuration paths, credentials, prompts or call traces."""

from __future__ import annotations

import hashlib
from typing import Any

from auth.management import ManagementKey

from .runtime import Runtime
from .transport import GatewayError, request

EDITABLE = {
    "defaultModel": "default_model",
    "checkUpdates": "check_updates",
    "statsKeepDays": "stats_keep_days",
}


class Dashboard:
    def __init__(self, runtime: Runtime) -> None:
        self.runtime = runtime
        self.host = runtime.host
        self.key = ManagementKey(self.host)
        self.accounts: dict[str, tuple[str, str]] = {}

    def overview(self) -> dict[str, Any]:
        port = self.runtime.live().port
        health = request(self.host, port, "/api/v1/app/health")
        required = bool(health.get("auth_required"))
        if required:
            self.key.load()
        try:
            meta = request(
                self.host, port, "/api/v1/app/meta", token=self.key.secret if required else ""
            )
        except GatewayError as error:
            if str(error) != "unauthorized":
                raise
            meta = {}
        return {
            "baseUrl": f"http://127.0.0.1:{port}/v1",
            "version": meta.get("version"),
            "managementKey": required,
            "authorized": bool(meta),
            "modelKey": meta.get("model_api_key_configured"),
            "defaultModel": meta.get("default_model"),
            "providers": meta.get("providers"),
            "accounts": meta.get("accounts"),
            "saved": self.key.saved,
            "keyringUnavailable": self.key.unavailable,
        }

    def read(self, path: str, *, timeout: int = 5000) -> dict[str, Any]:
        return request(
            self.host,
            self.runtime.live().port,
            "/api/v1/" + path,
            token=self.key.secret,
            timeout=timeout,
        )

    def models(self) -> list[dict[str, Any]]:
        return [
            {
                "id": item["id"],
                "name": item.get("name") or item["id"],
                "provider": item["provider"],
                "context": item.get("context_window"),
                "tools": item.get("tools"),
                "vision": item.get("vision"),
                "unavailable": item.get("unavailable", False),
            }
            # A cold catalog can wait for several upstream discovery calls.
            for item in self.read("models", timeout=15000)["data"]
        ]

    def channels(self) -> list[dict[str, Any]]:
        refs: dict[str, tuple[str, str]] = {}
        rows = []
        for channel in self.read("channels")["channels"]:
            provider = channel["id"]
            accounts = []
            for account in channel["accounts"]:
                identity = account["id"]
                ref = hashlib.sha256(f"{provider}\0{identity}".encode()).hexdigest()[:24]
                refs[ref] = (provider, identity)
                label = account.get("name") or identity
                accounts.append(
                    {
                        "ref": ref,
                        "label": label[:2] + "•••" + label[-1:] if len(label) > 4 else "•••",
                        "needsLogin": account.get("needs_login", False),
                        "loginable": account.get("edit_mode") == "login",
                        "failures": account.get("failures", 0),
                        "expires": account.get("expires_at"),
                        "cooldown": account.get("cooled_seconds", 0),
                    }
                )
            rows.append(
                {
                    "id": provider,
                    "name": channel.get("display_name") or provider,
                    "status": channel["status"],
                    "enabled": channel["enabled"],
                    "loginable": channel.get("loginable", False),
                    "keyless": channel.get("keyless", False),
                    "accounts": accounts,
                }
            )
        self.accounts = refs
        return rows

    def usage(self, period: Any) -> dict[str, Any]:
        if period not in ("day", "7d"):
            raise GatewayError("invalidRequest")
        stats = self.read(f"stats?range={period}")
        totals = stats["totals"]
        return {
            key: totals.get(key, 0)
            for key in (
                "calls",
                "failed",
                "input",
                "output",
                "reasoning",
                "cache_read",
                "cache_write",
                "no_usage",
            )
        }

    def settings(self, patch: Any = None) -> dict[str, Any]:
        current = self.read("settings")
        if patch is not None:
            changes = changed_fields(current["server"], patch)
            if changes:
                current = request(
                    self.host,
                    self.runtime.live().port,
                    "/api/v1/settings",
                    token=self.key.secret,
                    method="PATCH",
                    body={"server": changes},
                )
        server = current["server"]
        return {
            **{name: server[key] for name, key in EDITABLE.items()},
            "restartRequired": current["restart_required"],
            "autoClean": server["stats_auto_clean"],
        }

    def call(self, method: str, params: dict[str, Any]) -> Any:
        if method == "overview":
            return self.overview()
        if method == "unlock":
            self.key.verify(
                self.runtime.live().port, params.get("token"), params.get("remember") is True
            )
            return self.overview()
        if method == "forget":
            self.key.forget()
            return self.overview()
        if method == "models":
            return self.models()
        if method == "channels":
            return self.channels()
        if method == "usage":
            return self.usage(params.get("range", "day"))
        if method == "settings":
            return self.settings()
        if method == "save":
            return self.settings(params.get("patch", {}))
        raise GatewayError("unknownAction")


def changed_fields(server: dict[str, Any], patch: Any) -> dict[str, Any]:
    if not isinstance(patch, dict) or patch.keys() - EDITABLE.keys():
        raise GatewayError("invalidRequest")
    changes = {}
    for field, value in patch.items():
        if field == "defaultModel":
            if value is not None and not isinstance(value, str):
                raise GatewayError("invalidRequest")
            value = (value or "").strip() or None
        if field == "checkUpdates" and not isinstance(value, bool):
            raise GatewayError("invalidRequest")
        if field == "statsKeepDays" and (type(value) is not int or value < 1):
            raise GatewayError("invalidRequest")
        key = EDITABLE[field]
        if server[key] != value:
            changes[key] = value
    return changes
