"""The Agent owns credentials, overrides, discovery and the task-bound lease."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Any

from hanafubuki_extension import Host, RpcError
from hanafubuki_extension.protocol import AgentProviderProtocol, AgentProviderResult

if TYPE_CHECKING:
    from .runtime import Process


def protocol(values: dict[str, Any]) -> AgentProviderProtocol:
    return "chatCompletions" if values.get("agentProtocol") == "chatCompletions" else "responses"


class Provider:
    def __init__(self, host: Host) -> None:
        self.host = host
        self._lock = threading.Lock()
        self._binding: tuple[str, AgentProviderProtocol] | None = None
        self._failed = False
        self._process: Process | None = None

    def sync(self, process: Process | None, *, retry: bool = False) -> None:
        if not process:
            return
        self._process = process
        with self._lock:
            # A settings event can race the initial health check. Bind only
            # the latest settings, and let the host revoke terminated tasks.
            if process.ended.is_set() or process.stopping:
                return
            try:
                values = self.host.settings_get()["values"]
                desired = protocol(values)
                if process.ready and values.get("autoRegister", True):
                    if not retry and not self._failed and self._binding == (process.task, desired):
                        return
                    # The host reserves the task before publishing to the Agent. A
                    # failed reply can still leave a lease to withdraw on opt-out.
                    self._binding = (process.task, desired)
                    self.host.agent_provider(
                        {
                            "id": "gateway",
                            "action": {"kind": "bind", "taskId": process.task, "protocol": desired},
                        }
                    )
                elif self._binding and self._binding[0] == process.task:
                    self.host.agent_provider(
                        {"id": "gateway", "action": {"kind": "unbind", "taskId": process.task}}
                    )
                    self._binding = None
                self._failed = False
            except RpcError:
                self._failed = True

    def status(self, *, ready: bool, refresh: bool = False) -> AgentProviderResult:
        if ready and self._failed:
            # A failed reply is one attempt's answer, not a state to keep: an
            # Agent or service that could not take the bind then can take it
            # now, so the read tries the bind again instead of reporting the
            # failure until the user presses Retry.
            self.sync(self._process, retry=True)
        if not ready or not self._failed:
            try:
                return self.host.agent_provider(
                    {"id": "gateway", "action": {"kind": "refresh" if refresh else "status"}}
                )
            except RpcError:
                pass
        return {"state": "failed", "credentialConfigured": False, "modelCount": None}
