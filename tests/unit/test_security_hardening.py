"""Regression tests for the December 2026 security review (D-RELEASE-9)."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from duress.api import MAX_BODY_BYTES, SECURITY_HEADERS, Settings, create_app

EXPECTED_HEADERS = {name.decode(): value.decode() for name, value in SECURITY_HEADERS}


# A hosted instance whose DURESS_DEMO_TOKEN was never set used to accept every
# protected operation anonymously. It must fail closed instead.
@pytest.mark.parametrize(
    "path,body,status,detail",
    [
        ("/api/dna/abc/replay", {}, 503, "token_not_configured"),
        ("/api/dna/abc/verify-fix", {}, 503, "token_not_configured"),
        ("/api/dna/replay", {"dna": {}}, 503, "token_not_configured"),
        ("/api/investigations", {"target_id": "razorpay-vulnerable", "mode": "live"}, 401, "token_required"),
        ("/api/investigations", {"target_id": "razorpay-vulnerable", "mode": "exhaustive"}, 401, "token_required"),
    ],
)
def test_hosted_without_token_fails_closed(tmp_path: Path, path: str, body, status: int, detail: str) -> None:
    client = TestClient(create_app(Settings(token=None, hosted=True, root=tmp_path)))
    response = client.post(path, json=body)
    assert response.status_code == status
    assert response.json()["detail"] == detail


def test_hosted_without_token_reports_token_required(tmp_path: Path) -> None:
    client = TestClient(create_app(Settings(token=None, hosted=True, root=tmp_path)))
    assert client.get("/api/health").json()["token_required"] is True


def test_local_without_token_reports_open_access(tmp_path: Path) -> None:
    client = TestClient(create_app(Settings(token=None, hosted=False, root=tmp_path)))
    assert client.get("/api/health").json()["token_required"] is False


@pytest.mark.parametrize("request_kind", ["ok", "not_found", "too_large"])
def test_security_headers_on_every_response(tmp_path: Path, request_kind: str) -> None:
    client = TestClient(create_app(Settings(token="secret", root=tmp_path)))
    if request_kind == "ok":
        response = client.get("/api/health")
    elif request_kind == "not_found":
        response = client.get("/api/no-such-route")
    else:
        response = client.post(
            "/api/dna/replay",
            content=b"x" * (MAX_BODY_BYTES + 1),
            headers={"content-type": "application/json"},
        )
        assert response.status_code == 413
    for name, value in EXPECTED_HEADERS.items():
        assert response.headers.get(name) == value, name
    # The referrer policy must keep Origin on same-origin POSTs (see external/web.py).
    assert response.headers["referrer-policy"] != "no-referrer"
