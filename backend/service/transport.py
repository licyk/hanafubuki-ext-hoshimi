"""Bounded requests to the active loopback process. Model traffic goes directly to Hoshimi."""

from __future__ import annotations

import json
from typing import Any

from hanafubuki_extension import PERMISSION_DENIED, Host, RpcError
from hanafubuki_extension.protocol import HttpMethod, HttpRequestParams


class GatewayError(Exception):
    """A stable reason the panel can translate. Never include response bodies or headers."""


def request(
    host: Host,
    port: int,
    path: str,
    *,
    token: str = "",
    method: HttpMethod = "GET",
    body: dict[str, Any] | None = None,
    timeout: int = 5000,
) -> dict[str, Any]:
    params: HttpRequestParams = {
        "url": f"http://127.0.0.1:{port}{path}",
        "method": method,
        "headers": [{"name": "Accept", "value": "application/json"}],
        "maxBytes": 524288,
        "timeoutMs": timeout,
    }
    if token:
        params["headers"].append({"name": "Authorization", "value": "Bearer " + token})
    if body is not None:
        params["headers"].append({"name": "Content-Type", "value": "application/json"})
        params["body"] = json.dumps(body, ensure_ascii=False)
    try:
        response = host.http_request(params)
    except RpcError as error:
        if error.code == PERMISSION_DENIED:
            raise GatewayError("networkDenied") from None
        if "maxBytes" in str(error):
            raise GatewayError("tooLarge") from None
        raise GatewayError("unreachable") from None
    if response["status"] in (401, 403):
        raise GatewayError("unauthorized")
    if response["status"] == 404:
        raise GatewayError("notFound")
    if response["status"] in (400, 422):
        raise GatewayError("invalidRequest")
    if response["status"] == 409:
        raise GatewayError("conflict")
    if not 200 <= response["status"] < 300:
        raise GatewayError("requestFailed")
    if response["status"] == 204:
        return {}
    try:
        result = json.loads(response["body"])
    except ValueError:
        raise GatewayError("unexpectedReply") from None
    if path == "/api/v1/login/providers" and isinstance(result, list):
        return {"providers": [provider for provider in result if isinstance(provider, str)]}
    if not isinstance(result, dict):
        raise GatewayError("unexpectedReply")
    return result
