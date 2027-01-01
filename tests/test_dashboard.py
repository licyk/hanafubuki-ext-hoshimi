import json
import secrets

import pytest
from hoshimi.core.providers.factory import PROVIDER_CLASSES
from live_host import LocalHost
from service.transport import GatewayError, request


@pytest.fixture
def app(tmp_path):
    # Exercise the actual Hoshimi HTTP API without depending on public stations
    # (their live catalog discovery can exceed the extension's RPC deadline).
    # All credentials, model data and the URL are local synthetic fixtures.
    providers = {
        provider_id: {"enabled": False}
        for provider_id, provider in PROVIDER_CLASSES.items()
        if provider.keyless
    }
    providers["agg"] = {
        "enabled": True,
        "accounts": [
            {
                "api_key": "test-not-a-real-credential",
                "base_url": "http://127.0.0.1:1/v1",
                "models": ["fixture-model"],
                "options": {"model_specs": {"fixture-model": {"reasoning": False}}},
            }
        ],
    }
    config = tmp_path / "data" / "config.json"
    config.parent.mkdir()
    config.write_text(
        json.dumps(
            {
                "server": {"auto_refresh": False, "auto_checkin": False, "check_updates": False},
                "providers": providers,
            }
        ),
        encoding="utf-8",
    )
    host = LocalHost(tmp_path)
    try:
        host.backend.activate()
        host.wait()
        yield host
    finally:
        host.close()


def test_real_dashboard_selects_fields_and_applies_only_edits(app):
    overview = app.page("dashboard.overview")
    assert overview["authorized"] and not overview["modelKey"]
    assert isinstance(overview["version"], str) and overview["version"]
    assert overview["baseUrl"] == f"http://127.0.0.1:{app.settings['port']}/v1"
    assert "data_dir" not in overview
    assert [row["id"] for row in app.page("dashboard.models")] == ["fixture-model"]
    channels = app.page("dashboard.channels")
    assert channels and all("forms" not in c and "network" not in c for c in channels)
    for span in ("day", "7d"):
        totals = app.page("dashboard.usage", range=span)
        assert "requests" not in totals
        assert totals["calls"] == totals["failed"] == 0
    settings = app.page("dashboard.settings")
    changes = {
        "defaultModel": "  local-test ",
        "checkUpdates": settings["checkUpdates"],
        "statsKeepDays": 18,
    }
    saved = app.page("dashboard.save", patch=changes)
    assert saved["statsKeepDays"] == 18 and saved["defaultModel"] == "local-test"
    assert json.loads(app.patches.pop()) == {
        "server": {"stats_keep_days": 18, "default_model": "local-test"}
    }
    assert app.page("dashboard.settings") == saved
    app.page("dashboard.save", patch=changes)
    assert app.patches == []
    for patch in ({"access_token": "other"}, {"statsKeepDays": 0}, {"host": "0.0.0.0"}):
        with pytest.raises(GatewayError, match="invalidRequest"):
            app.page("dashboard.save", patch=patch)
    assert not app.patches
    app.page("service.restart")
    app.wait()
    assert app.page("dashboard.settings") == saved


def test_management_and_model_keys_are_independent_and_redacted(app):
    port = app.settings["port"]
    admin, model, replacement = [secrets.token_urlsafe(18) for _ in range(3)]
    path = "/api/v1/settings"
    request(app, port, path, method="PATCH", body={"server": {"access_token": admin}})
    locked = app.page("dashboard.overview")
    assert locked["managementKey"] and not locked["authorized"]
    assert app.page("service.status")["state"] == "ready"
    assert request(app, port, "/v1/models")["object"] == "list"
    with pytest.raises(GatewayError, match="unauthorized"):
        app.page("dashboard.unlock", token=model, remember=True)
    assert not app.entries
    opened = app.page("dashboard.unlock", token=admin, remember=True)
    assert opened["authorized"] and not opened["modelKey"] and opened["saved"]
    assert list(app.entries.values()) == [admin]
    request(app, port, path, token=admin, method="PATCH", body={"server": {"model_api_key": model}})
    both = app.page("dashboard.overview")
    assert both["modelKey"] and both["managementKey"]
    for invalid in ("", admin):
        with pytest.raises(GatewayError, match="unauthorized"):
            request(app, port, "/v1/models", token=invalid)
    assert request(app, port, "/v1/models", token=model)["object"] == "list"
    request(
        app, port, path, token=admin, method="PATCH", body={"server": {"access_token": replacement}}
    )
    assert not app.page("dashboard.overview")["authorized"]
    replaced = app.page("dashboard.unlock", token=replacement, remember=True)
    assert list(app.entries.values()) == [replacement]
    assert not app.page("dashboard.forget")["authorized"]
    assert app.entries == {}
    request(
        app, port, path, token=replacement, method="PATCH", body={"server": {"access_token": None}}
    )
    models_only = app.page("dashboard.overview")
    assert (
        models_only["authorized"] and not models_only["managementKey"] and models_only["modelKey"]
    )
    assert all(
        token not in str([opened, both, replaced, app.output, app.launches, app.requests])
        for token in (admin, model, replacement)
    )


def test_no_keyring_uses_session_only_and_forget_revokes_access(app):
    app.keyring = False
    admin = secrets.token_urlsafe(18)
    request(
        app,
        app.settings["port"],
        "/api/v1/settings",
        method="PATCH",
        body={"server": {"access_token": admin}},
    )
    assert app.page("dashboard.overview")["keyringUnavailable"]
    result = app.page("dashboard.unlock", token=admin, remember=True)
    assert result["authorized"] and not result["saved"] and result["keyringUnavailable"]
    assert app.page("dashboard.settings")
    assert not app.page("dashboard.forget")["authorized"]
    with pytest.raises(GatewayError, match="unauthorized"):
        app.page("dashboard.channels")
    assert not app.entries
