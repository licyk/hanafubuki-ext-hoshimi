"""Use the host keyring for management access only, after the server accepts a key."""

from __future__ import annotations

from typing import Any

from hanafubuki_extension import Host, RpcError
from service.transport import GatewayError, request

ENTRY = ("gateway", "management")


class ManagementKey:
    def __init__(self, host: Host) -> None:
        self.host = host
        self.secret = ""
        self.loaded = False
        self.saved = False
        self.unavailable = False

    def load(self) -> None:
        if self.loaded:
            return
        self.loaded = True
        try:
            self.secret = self.host.credentials_get(*ENTRY) or ""
            self.saved = bool(self.secret)
        except RpcError:
            self.unavailable = True

    def verify(self, port: int, token: Any, remember: bool) -> None:
        if not isinstance(token, str) or not token.strip() or not token.strip().isprintable():
            raise GatewayError("invalidKey")
        token = token.strip()
        reply = request(self.host, port, "/api/v1/app/meta", token=token)
        if not reply.get("auth_required"):
            raise GatewayError("authDisabled")
        self.secret = token
        self.loaded = True
        try:
            if remember:
                self.host.credentials_set(*ENTRY, token)
                self.unavailable = False
            elif self.saved:
                self.host.credentials_delete(*ENTRY)
            self.saved = remember
        except RpcError:
            self.saved = False
            self.unavailable = True

    def forget(self) -> None:
        self.secret = ""
        self.loaded = True
        try:
            self.host.credentials_delete(*ENTRY)
            self.unavailable = False
        except RpcError:
            self.unavailable = True
        self.saved = False
