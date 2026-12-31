"""Real Hoshimi browser flow up to the login page. Remote verdicts are local fixtures."""

import json
import time
from urllib.parse import urlparse

import httpx
import pytest
from live_host import LocalHost
from service.transport import GatewayError


def test_hoshimi_starts_the_callback_and_host_opens_the_provider_only_on_request(tmp_path):
    app = LocalHost(tmp_path)
    try:
        app.backend.activate()
        app.wait()
        assert "openrouter" in app.page("login.providers")
        pending = app.page("login.start", provider="openrouter")
        for _ in range(80):
            if pending.get("browserOpened"):
                break
            time.sleep(0.05)
            pending = app.page("login.poll")
        assert pending["state"] == "pending" and pending["browserOpened"]
        assert len(app.opened) == 1
        assert urlparse(app.opened[0]).hostname == "openrouter.ai"
        assert "code_challenge" in app.opened[0]
        assert "callback_url" not in json.dumps(pending)
        assert "code_challenge" not in json.dumps(pending)
        assert app.flows == ["host-flow"]
        for _ in range(2):
            assert app.page("login.poll")["state"] == "pending"
        assert len(app.opened) == 1
        app.page("login.reopen")
        assert len(app.opened) == 2
        assert app.page("login.cancel")["state"] == "cancelled"
        assert app.page("login.poll")["state"] == "idle"
        assert not app.flows
        assert app.page("dashboard.overview")["accounts"] == 0
        app.page("login.start", provider="openrouter")
        app.page("service.stop")
        app.wait("stopped")
        assert not app.flows
    finally:
        app.close()


@pytest.fixture
def session(tmp_path):
    from service.runtime import Process

    host = LocalHost(tmp_path, automatic=False)
    host.backend.runtime.process = Process(
        "test", host.settings["port"], time.monotonic(), bound=True, ready=True
    )
    host.client.close()
    fixture = {
        "id": "local-attempt",
        "provider": "sample",
        "status": "pending",
        "login_url": "https://example.org/?state=private",
        "user_code": "ABC-DE",
        "expires_at": time.time() + 40,
        "message": "must not be sent",
    }
    sent = []

    def answer(req):
        if req.url.path.endswith("/providers"):
            return httpx.Response(200, json=["sample"])
        if req.url.path.endswith("/channels"):
            return httpx.Response(
                200,
                json={
                    "channels": [
                        {
                            "id": "sample",
                            "status": "ok",
                            "enabled": True,
                            "accounts": [
                                {
                                    "id": "private-account-id",
                                    "edit_mode": "login",
                                    "last_error": "private-details",
                                    "name": "alice@example.org",
                                }
                            ],
                        }
                    ]
                },
            )
        if req.method == "POST":
            sent.append((req.url.path.rsplit("/", 1)[1], json.loads(req.content or b"{}")))
        return httpx.Response(200, json=fixture)

    host.client = httpx.Client(transport=httpx.MockTransport(answer))
    host.use_mock = True
    try:
        yield host, fixture, sent
    finally:
        host.close()


def test_device_codes_and_reauthorization_do_not_expose_account_ids_or_private_errors(session):
    host, fixture, sent = session
    channel = host.page("dashboard.channels")[0]
    assert all(key not in json.dumps(channel) for key in ("private-", "alice@"))
    ref = channel["accounts"][0]["ref"]
    with pytest.raises(GatewayError, match="unknownAccount"):
        host.page("login.start", provider="sample", account="private-account-id")
    pending = host.page("login.start", provider="sample", account=ref)
    assert sent == [("start", {"provider": "sample", "account_id": "private-account-id"})]
    assert "state=private" not in json.dumps(pending)
    assert pending["deviceCode"] == "ABC-DE"
    with pytest.raises(GatewayError, match="loginBusy"):
        host.page("login.start", provider="sample")
    fixture["status"] = "failed"
    assert host.page("login.poll") == {
        "state": "failed",
        "provider": "sample",
        "planAuthorized": None,
    }
    assert host.page("dashboard.channels") == [channel]
    assert not host.flows


@pytest.mark.parametrize("kind", ["callback_url", "manual_code", "personal_token"])
def test_manual_submissions_stay_out_of_status(session, kind):
    host, fixture, sent = session
    host.page("login.start", provider="sample")
    with pytest.raises(GatewayError, match="inputRequired"):
        host.page("login.input", value="sample-sensitive")
    fixture["waiting_for"] = kind
    assert host.page("login.poll")["waitingFor"] == kind
    state = host.page("login.input", value="sample-sensitive")
    assert sent[-1] == ("input", {"session_id": "local-attempt", "value": "sample-sensitive"})
    assert "sample-sensitive" not in str(state)
    fixture["status"] = "succeeded"
    assert host.page("login.poll")["state"] == "succeeded"
    assert not host.flows


def test_timeout_and_failed_browser_handoff_close_both_sides(session):
    host, fixture, sent = session
    fixture["expires_at"] = time.time() - 1
    host.page("login.start", provider="sample")
    assert host.page("login.poll") == {"state": "expired"}
    assert sent[-1] == ("cancel", {}) and not host.flows
    host.denied = True
    with pytest.raises(GatewayError, match="browserUnavailable"):
        host.page("login.start", provider="sample")
    assert sent[-1] == ("cancel", {}) and not host.flows
