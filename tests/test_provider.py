"""Global Agent binding follows service health and the user's registration switch."""

import time

from live_host import LocalHost


def test_ready_bind_without_a_frame_and_live_protocol_change(tmp_path):
    host = LocalHost(tmp_path)
    try:
        host.backend.activate(host)
        assert host.bound.wait(20)
        assert host.requests[0].endswith("/health")
        assert host.bindings == [{"kind": "bind", "protocol": "responses", "taskId": "process-0"}]
        status = host.wait()
        assert status["autoRegister"]
        assert status["agentProtocol"] == "responses"
        assert status["provider"] == {
            "state": "connected",
            "modelCount": 12,
            "credentialConfigured": True,
        }
        host.change(autoStart=False)
        assert len(host.bindings) == 1
        host.change(agentProtocol="chatCompletions")
        assert len(host.bindings) == 2
        assert host.bindings[-1] == {
            "kind": "bind",
            "protocol": "chatCompletions",
            "taskId": "process-0",
        }
        host.page("provider.refresh")
        assert host.refreshes == 1
        host.change(autoRegister=False)
        assert not host.bound.is_set()
        assert host.wait()["provider"]["state"] == "offline"
        assert host.page("service.webview") == {"taskId": "process-0"}
        assert (
            host.client.get(f"http://127.0.0.1:{host.settings['port']}/health").status_code == 200
        )
        host.change(autoRegister=True)
        assert host.bound.is_set()
        assert len(host.bindings) == 3
        assert len(host.launches) == 1
        host.page("service.stop")
        host.wait("stopped")
        assert not host.bound.is_set()
    finally:
        host.close()


def test_registration_failure_is_local_and_retryable(tmp_path):
    host = LocalHost(tmp_path, automatic=False)
    try:
        host.provider_error = True
        host.backend.activate(host)
        assert not host.launches
        host.page("service.start")
        status = host.wait()
        deadline = time.monotonic() + 5
        while status["provider"]["state"] != "failed" and time.monotonic() < deadline:
            time.sleep(0.02)
            status = host.wait()
        assert status["provider"]["state"] == "failed"
        assert "private failure" not in str(status)
        assert host.page("service.webview") == {"taskId": "process-0"}
        host.provider_error = False
        assert host.page("provider.retry")["provider"]["state"] == "connected"
        assert len(host.launches) == 1
        assert host.bound.is_set()
    finally:
        host.close()


def test_opt_out_releases_a_reserved_task_even_if_publication_failed(tmp_path):
    host = LocalHost(tmp_path)
    try:
        host.provider_error = True
        host.backend.activate(host)
        assert host.bound.wait(20)
        host.change(autoRegister=False)
        assert not host.bound.is_set()
        assert host.wait()["provider"]["state"] == "offline"
        assert host.page("service.webview") == {"taskId": "process-0"}
    finally:
        host.close()


def test_a_failed_bind_is_retried_by_the_next_status_read(tmp_path):
    """A reply that failed is one attempt's answer, not a state to keep.

    The host answers `failed` when the Agent could not take the bind or its
    model discovery timed out. A panel that only reads `service.status` must
    recover by itself once the host is ready, without pressing Retry.
    """
    host = LocalHost(tmp_path, automatic=False)
    try:
        host.provider_error = True
        host.backend.activate(host)
        host.page("service.start")
        status = host.wait()
        deadline = time.monotonic() + 5
        while status["provider"]["state"] != "failed" and time.monotonic() < deadline:
            time.sleep(0.02)
            status = host.wait()
        assert status["provider"]["state"] == "failed"
        bindings = len(host.bindings)
        # The host can take the bind now; the ordinary status read asks again.
        host.provider_error = False
        status = host.wait()
        assert status["provider"]["state"] == "connected"
        assert len(host.bindings) == bindings + 1
    finally:
        host.close()
