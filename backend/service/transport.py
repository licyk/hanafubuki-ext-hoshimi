"""Bounded requests to the owned loopback process, with no proxy or redirects."""

from __future__ import annotations

import http.client
import json
from typing import Any


class GatewayError(Exception):
    """Stable reason for the panel; never contains response bodies or credentials."""


def request(
    host: Any,
    port: int,
    path: str,
    *,
    token: str = "",
    method: str = "GET",
    body: dict[str, Any] | None = None,
    timeout: int = 5000,
) -> dict[str, Any]:
    if not path.startswith("/") or path.startswith("//") or not 1 <= port <= 65535:
        raise GatewayError("invalidRequest")
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout / 1000)
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    try:
        connection.request(method, path, body=data, headers=headers)
        response = connection.getresponse()
        status = response.status
        raw = response.read(524289)
    except (OSError, ValueError, http.client.HTTPException):
        raise GatewayError("unreachable") from None
    finally:
        connection.close()
    if len(raw) > 524288:
        raise GatewayError("tooLarge")
    if status in (401, 403):
        raise GatewayError("unauthorized")
    if status == 404:
        raise GatewayError("notFound")
    if status in (400, 422):
        raise GatewayError("invalidRequest")
    if status == 409:
        raise GatewayError("conflict")
    if not 200 <= status < 300:
        raise GatewayError("requestFailed")
    if status == 204:
        return {}
    try:
        result = json.loads(raw)
    except ValueError:
        raise GatewayError("unexpectedReply") from None
    if path == "/api/v1/login/providers" and isinstance(result, list):
        return {"providers": [provider for provider in result if isinstance(provider, str)]}
    if not isinstance(result, dict):
        raise GatewayError("unexpectedReply")
    return result
