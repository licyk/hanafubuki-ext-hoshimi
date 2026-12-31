"""Global v2 revision-checked registration does not change unrelated providers."""

import time

from live_host import LocalHost


def test_ready_bind_without_a_frame_and_live_protocol_change(tmp_path):
    host = LocalHost(tmp_path)
    try:
        host.backend.activate()
        assert host.bound.wait(20)
        assert host.requests[0].endswith("/health")
        assert host.bindings[0]["protocol"] == "responses"
        status = host.wait()
        assert status["autoRegister"] and status["agentProtocol"] == "responses"
        assert status["provider"]["state"] == "connected"
        assert host.refreshes == 1
        host.change(autoStart=False)
        assert len(host.bindings) == 1
        # The Agent model credential and user headers must survive local protocol changes.
        next(row for row in host.providers if row["id"] == "owned")["apiToken"] = "mock-key"
        host.change(agentProtocol="chatCompletions")
        assert host.bindings[-1]["protocol"] == "chat_completions"
        assert host.bindings[-1]["apiToken"] == "mock-key"
        assert host.page("provider.refresh")["provider"] == {
            "state": "connected",
            "modelCount": 12,
            "credentialConfigured": True,
        }
        host.change(autoRegister=False)
        assert not host.bound.is_set()
        assert host.wait()["provider"]["state"] == "offline"
        assert (
            host.client.get(f"http://127.0.0.1:{host.settings['port']}/health").status_code == 200
        )
        host.change(autoRegister=True)
        assert host.bound.is_set()
        assert len(host.launches) == 1
        host.page("service.stop")
        host.wait("stopped")
        assert not host.bound.is_set()
        assert host.providers[0]["apiToken"] == "UNRELATED"
        assert host.providers[1]["apiToken"] == "mock-key"
        assert "mock-key" not in (tmp_path / "agent-provider.json").read_text()
    finally:
        host.close()


def test_registration_failure_is_local_and_retryable(tmp_path):
    host = LocalHost(tmp_path, automatic=False)
    try:
        host.provider_error = True
        host.backend.activate()
        assert not host.launches
        host.page("service.start")
        host.wait()
        deadline = time.monotonic() + 5
        while (
            host.page("service.status")["provider"]["state"] != "failed"
            and time.monotonic() < deadline
        ):
            time.sleep(0.02)
        assert "private failure" not in str(host.page("service.status"))
        host.provider_error = False
        assert host.page("provider.retry")["provider"]["state"] == "connected"
        assert len(host.launches) == 1
    finally:
        host.close()


def test_registry_respects_user_disable_and_never_adopts_another_provider(tmp_path):
    host = LocalHost(tmp_path)
    try:
        host.providers[0]["displayName"] = "Hoshimi"
        host.providers[0]["baseUrl"] = f"http://127.0.0.1:{host.settings['port']}/v1"
        host.backend.activate()
        assert host.bound.wait(20)
        assert len(host.providers) == 2
        host.providers[1]["enabled"] = False
        host.change(agentProtocol="chatCompletions")
        assert host.providers[1]["enabled"] is False
        assert host.providers[0]["apiToken"] == "UNRELATED"
    finally:
        host.close()


def test_no_credential_or_update_for_repurposed_owned_row(tmp_path):
    host = LocalHost(tmp_path)
    try:
        host.backend.activate()
        assert host.bound.wait(20)
        host.wait()
        row = host.providers[1]
        row["baseUrl"] = "https://another.invalid/v1"
        row["apiToken"] = "unrelated-new-secret"
        rev = host.revision
        host.change(agentProtocol="chatCompletions")
        assert host.page("service.status")["provider"]["state"] == "failed"
        assert host.revision == rev
        assert row["apiToken"] == "unrelated-new-secret"
        host.page("service.stop")
        assert host.revision == rev
        assert row["enabled"] is True
    finally:
        host.close()
