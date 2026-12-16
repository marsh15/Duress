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


# DNS rebinding: a page on an attacker's domain re-resolves that domain to
# 127.0.0.1 and becomes same-origin with a local instance. Its requests still
# carry the attacker's hostname in Host, which a local instance must refuse,
# token or not, because read routes (DNA, records) are unauthenticated.
REBOUND_HOSTS = [
    "rebind.attacker.test",
    "rebind.attacker.test:8000",
    "localhost.attacker.test:8000",
    "127.0.0.1.nip.io:8000",
    "testserver",
]


@pytest.mark.parametrize("token", [None, "secret"])
@pytest.mark.parametrize("host", REBOUND_HOSTS)
@pytest.mark.parametrize(
    "method,path,body",
    [
        ("GET", "/api/health", None),
        ("GET", "/api/dna", None),
        ("GET", "/", None),
        ("POST", "/api/investigations", {"target_id": "razorpay-vulnerable", "mode": "cached"}),
    ],
)
def test_local_instance_refuses_rebound_host(
    tmp_path: Path, token: str | None, host: str, method: str, path: str, body
) -> None:
    client = TestClient(create_app(Settings(token=token, hosted=False, root=tmp_path)))
    response = client.request(method, path, json=body, headers={"Host": host})
    assert response.status_code == 400
    assert response.json() == {"detail": "host_not_allowed"}
    # The refusal still carries the baseline security headers.
    for name, value in EXPECTED_HEADERS.items():
        assert response.headers.get(name) == value, name


@pytest.mark.parametrize(
    "host",
    ["localhost", "localhost:8000", "LOCALHOST.:8000", "127.0.0.1:8000", "127.0.0.2", "[::1]:8000"],
)
def test_local_instance_accepts_loopback_hosts(tmp_path: Path, host: str) -> None:
    client = TestClient(create_app(Settings(token=None, hosted=False, root=tmp_path)))
    assert client.get("/api/health", headers={"Host": host}).status_code == 200


def test_operator_listed_hosts_are_accepted(tmp_path: Path) -> None:
    settings = Settings(token=None, hosted=False, root=tmp_path, allowed_hosts=frozenset({"duress.lan"}))
    client = TestClient(create_app(settings))
    assert client.get("/api/health", headers={"Host": "duress.lan:8000"}).status_code == 200
    assert client.get("/api/health", headers={"Host": "other.lan:8000"}).status_code == 400


def test_hosted_instance_does_not_restrict_host(tmp_path: Path) -> None:
    client = TestClient(create_app(Settings(token="secret", hosted=True, root=tmp_path)))
    assert client.get("/api/health", headers={"Host": "duress.onrender.com"}).status_code == 200


def test_allowed_hosts_parsed_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DURESS_ALLOWED_HOSTS", " Duress.LAN. , ,192.168.1.20 ")
    assert Settings.from_env().allowed_hosts == frozenset({"duress.lan", "192.168.1.20"})
    monkeypatch.delenv("DURESS_ALLOWED_HOSTS")
    assert Settings.from_env().allowed_hosts == frozenset()


@pytest.mark.parametrize(
    "header",
    ["", "user@localhost", "localhost/path", "localhost evil", "localhost,evil.test", "localhost:notaport"],
)
def test_malformed_host_headers_are_refused(header: str) -> None:
    from duress.hosts import host_allowed

    assert host_allowed(header) is False
    assert host_allowed(header, frozenset({"localhost", "evil.test"})) is False


def test_rebound_websocket_is_closed_before_reaching_the_app() -> None:
    import asyncio

    from duress.api import LocalHostOnly

    reached: list[bool] = []

    async def app(scope, receive, send) -> None:
        reached.append(True)

    sent: list[dict] = []

    async def send(message) -> None:
        sent.append(message)

    async def receive() -> dict:
        return {"type": "websocket.connect"}

    scope = {"type": "websocket", "headers": [(b"host", b"rebind.attacker.test")]}
    asyncio.run(LocalHostOnly(app)(scope, receive, send))
    assert reached == []
    assert sent == [{"type": "websocket.close", "code": 1008}]
