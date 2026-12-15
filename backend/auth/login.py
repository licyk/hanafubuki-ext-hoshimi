"""Pair a host browser flow with the Hoshimi login that owns callbacks and token exchange."""

from __future__ import annotations

import threading
import time
from contextlib import suppress
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

from hanafubuki_extension import RpcError
from service.dashboard import Dashboard
from service.transport import GatewayError, request


@dataclass
class Attempt:
    flow: str
    session: str
    task: str
    provider: str
    deadline: float
    opened: str = ""
    waiting: str = ""


class Login:
    def __init__(self, dashboard: Dashboard) -> None:
        self.dashboard = dashboard
        self.host = dashboard.host
        self.attempt: Attempt | None = None
        self.lock = threading.Lock()
        self.timer: threading.Timer | None = None

    def call(self, method: str, params: dict[str, Any]) -> Any:
        if method == "providers":
            return self.dashboard.read("login/providers")["providers"]
        with self.lock:
            if method == "start":
                if self.attempt:
                    raise GatewayError("loginBusy")
                return self.start(params)
            attempt = self.attempt
            if method == "cancel":
                self.finish(cancel=True)
                return {"state": "cancelled"}
            if not attempt:
                return {"state": "idle"}
            if method == "input":
                value = params.get("value")
                if not attempt.waiting or not isinstance(value, str) or not value.strip():
                    raise GatewayError("inputRequired")
                self.post("input", {"session_id": attempt.session, "value": value.strip()})
                attempt.waiting = ""
                return {"state": "pending", "provider": attempt.provider}
            if method in ("poll", "reopen"):
                if time.time() >= attempt.deadline:
                    self.finish(cancel=True)
                    return {"state": "expired"}
                try:
                    session = self.dashboard.read(
                        "login/poll?" + urlencode({"session_id": attempt.session})
                    )
                except GatewayError as error:
                    if str(error) == "notFound":
                        self.finish()
                        return {"state": "expired"}
                    raise
                return self.present(attempt, session, reopen=method == "reopen")
            raise GatewayError("unknownAction")

    def post(self, action: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        return request(
            self.host,
            self.dashboard.runtime.live().port,
            "/api/v1/login/" + action,
            token=self.dashboard.key.secret,
            method="POST",
            body=body,
        )

    def start(self, params: dict[str, Any]) -> dict[str, Any]:
        provider = params.get("provider")
        if (
            not isinstance(provider, str)
            or provider not in self.dashboard.read("login/providers")["providers"]
        ):
            raise GatewayError("unknownProvider")
        body = {"provider": provider}
        ref = params.get("account")
        if ref is not None:
            entry = self.dashboard.accounts.get(ref) if isinstance(ref, str) else None
            if not entry or entry[0] != provider:
                raise GatewayError("unknownAccount")
            body["account_id"] = entry[1]
        task = self.dashboard.runtime.live().task
        try:
            flow = self.host.auth_begin(loopback=False)["flowId"]
        except RpcError:
            raise GatewayError("browserUnavailable") from None
        try:
            session = self.post("start", body)
        except GatewayError:
            with suppress(RpcError):
                self.host.auth_end(flow)
            raise
        attempt = Attempt(flow, session["id"], task, provider, time.time() + 660)
        self.attempt = attempt
        # If the user leaves the page, retire the host flow even without further polls.
        self.timer = threading.Timer(660, self.expire, args=(attempt,))
        self.timer.daemon = True
        self.timer.start()
        return self.present(attempt, session)

    def present(
        self, attempt: Attempt, session: dict[str, Any], *, reopen: bool = False
    ) -> dict[str, Any]:
        if session["status"] != "pending":
            self.finish()
            return {
                "state": "succeeded" if session["status"] == "succeeded" else "failed",
                "provider": attempt.provider,
                "planAuthorized": session.get("plan_authorized"),
            }
        url = session.get("login_url")
        if url and (reopen or url != attempt.opened):
            try:
                self.host.auth_open(attempt.flow, url)
            except RpcError:
                self.finish(cancel=True)
                raise GatewayError("browserUnavailable") from None
            attempt.opened = url
        waiting = session.get("waiting_for", "")
        attempt.waiting = (
            waiting if waiting in ("callback_url", "personal_token", "manual_code") else ""
        )
        attempt.deadline = min(session.get("expires_at") or attempt.deadline, attempt.deadline)
        return {
            "state": "pending",
            "provider": attempt.provider,
            "waitingFor": attempt.waiting,
            "deviceCode": session.get("user_code", ""),
            "expiresAt": attempt.deadline,
            "browserOpened": bool(attempt.opened),
        }

    def expire(self, attempt: Attempt) -> None:
        with self.lock:
            if attempt is self.attempt:
                self.finish(cancel=True)

    def end(self, *, cancel: bool = False) -> None:
        with self.lock:
            self.finish(cancel=cancel)

    def finish(self, *, cancel: bool = False) -> None:
        attempt, self.attempt = self.attempt, None
        if not attempt:
            return
        if self.timer:
            self.timer.cancel()
            self.timer = None
        if cancel:
            with suppress(GatewayError):
                if self.dashboard.runtime.live().task == attempt.task:
                    self.post("cancel?" + urlencode({"session_id": attempt.session}))
        with suppress(RpcError):
            self.host.auth_end(attempt.flow)
