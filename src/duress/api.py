"""HTTP API: health, targets, DNA, replay and verify-fix (plan C.13).

Authorization and resource limits are enforced here, before any operation.
The API never accepts a caller-supplied command, path or executable: it accepts
a target id from the registry and a DNA id from the local store.
"""

from __future__ import annotations

import hmac
import os
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from . import __version__
from . import limits as limits_module
from .hosts import host_allowed, hosted_mode
from .services import Workspace, dna_index, load_dna_document, replay, replay_payload, verify_fix
from .records import (
    RECORD_ID, ensure_showcase,
    load_operation_record, save_operation_record,
)

MAX_BODY_BYTES = 1_000_000


class LimitRequestBody:
    """Bound write request bodies before FastAPI parses them."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        too_large = JSONResponse(status_code=413, content={"detail": "body_too_large"})
        try:
            length = int(Headers(scope=scope).get("content-length", ""))
        except ValueError:
            length = 0
        if length > MAX_BODY_BYTES:
            await too_large(scope, receive, send)
            return
        if scope["method"] not in {"POST", "PUT", "PATCH", "DELETE"}:
            await self.app(scope, receive, send)
            return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > MAX_BODY_BYTES:
                await too_large(scope, receive, send)
                return
            body.extend(chunk)
            if not message.get("more_body"):
                break

        body_pending = True

        async def receive_body():
            nonlocal body_pending
            if body_pending:
                body_pending = False
                complete = bytes(body)
                body.clear()
                return {"type": "http.request", "body": complete, "more_body": False}
            return await receive()

        await self.app(scope, receive_body, send)


class LocalHostOnly:
    """Refuse requests whose Host header is not loopback or operator-listed.

    A local instance trusts the browser's same-origin policy to keep other web
    pages away from its unauthenticated routes. DNS rebinding defeats that: a
    page on an attacker's domain re-resolves the domain to 127.0.0.1 and can
    then read and drive this API. Its requests still carry the attacker's
    hostname in Host, so checking Host closes the hole.
    """

    def __init__(self, app: ASGIApp, extra_hosts: frozenset[str] = frozenset()) -> None:
        self.app = app
        self.extra_hosts = extra_hosts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return
        if host_allowed(Headers(scope=scope).get("host", ""), self.extra_hosts):
            await self.app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        response = JSONResponse({"detail": "host_not_allowed"}, status_code=400)
        await response(scope, receive, send)


SECURITY_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    # "same-origin" (not "no-referrer") keeps the Origin header on same-origin
    # POSTs, which the external workbench's origin check relies on.
    (b"referrer-policy", b"same-origin"),
    (
        b"content-security-policy",
        b"frame-ancestors 'none'; base-uri 'self'; object-src 'none'; form-action 'self'",
    ),
)


class SecurityHeaders:
    """Add baseline browser security headers to every HTTP response."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message) -> None:
            if message["type"] == "http.response.start":
                present = {name.lower() for name, _ in message.get("headers", [])}
                extra = [item for item in SECURITY_HEADERS if item[0] not in present]
                message = {**message, "headers": [*message.get("headers", []), *extra]}
            await send(message)

        await self.app(scope, receive, send_with_headers)


# --------------------------------------------------------------------------- #
# Settings and limits
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Settings:
    token: str | None = None
    hosted: bool = False
    root: Path | None = None
    # Hostnames (no port) a local instance accepts in Host besides loopback.
    allowed_hosts: frozenset[str] = frozenset()
    per_ip_per_hour: int = limits_module.HOSTED_PER_IP_PER_HOUR
    per_day: int = limits_module.HOSTED_PER_DAY
    clock: Callable[[], float] = time.monotonic

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            token=os.environ.get("DURESS_DEMO_TOKEN") or None,
            hosted=hosted_mode(),
            root=Path(os.environ["DURESS_ROOT"]) if os.environ.get("DURESS_ROOT") else None,
            allowed_hosts=frozenset(
                name.strip().rstrip(".").lower()
                for name in os.environ.get("DURESS_ALLOWED_HOSTS", "").split(",")
                if name.strip()
            ),
        )

    def accepts_token(self, authorization: str | None, x_duress_token: str | None) -> bool:
        """Whether these headers may run a protected operation."""
        if self.token is None:
            # Fail closed: a hosted instance without a configured token must not
            # run protected operations for anonymous callers.
            return not self.hosted
        provided = x_duress_token
        if authorization and authorization.lower().startswith("bearer "):
            provided = authorization[7:].strip()
        # Compare bytes: str comparison raises TypeError on non-ASCII header values.
        return bool(provided) and hmac.compare_digest(provided.encode(), self.token.encode())


@dataclass
class RateLimiter:
    per_ip_per_hour: int
    per_day: int
    clock: Callable[[], float]
    hour: dict[str, deque[float]] = field(default_factory=dict)
    day: dict[str, deque[float]] = field(default_factory=dict)
    next_cleanup: float = float("-inf")

    def allow(self, key: str, *, consume: bool = True) -> bool:
        now = self.clock()
        for bucket, window in (
            (self.hour, 3600.0),
            (self.day, 86400.0),
        ):
            if now >= self.next_cleanup:
                for inactive in [name for name, dates in bucket.items() if now - dates[-1] >= window]:
                    del bucket[inactive]
            dates = bucket.get(key)
            if dates is not None:
                while dates and now - dates[0] >= window:
                    dates.popleft()
                if not dates:
                    del bucket[key]
        if now >= self.next_cleanup:
            self.next_cleanup = now + 60.0
        if len(self.hour.get(key, ())) >= self.per_ip_per_hour or len(self.day.get(key, ())) >= self.per_day:
            return False
        if consume:
            self.hour.setdefault(key, deque()).append(now)
            self.day.setdefault(key, deque()).append(now)
        return True


class OperationGate:
    """One operation at a time (A.4). Never queues."""

    def __init__(self) -> None:
        self.busy = False

    def acquire(self) -> bool:
        if self.busy:
            return False
        self.busy = True
        return True

    def release(self) -> None:
        self.busy = False


# --------------------------------------------------------------------------- #
# Request models
# --------------------------------------------------------------------------- #
class ReplayRequest(BaseModel):
    target_id: str | None = None
    policy: str = Field(default="replay", pattern="^(replay|explore)$")


class VerifyFixRequest(BaseModel):
    vulnerable_target_id: str = "razorpay-vulnerable"
    candidate_target_id: str = "razorpay-fixed"


class DnaPayloadRequest(BaseModel):
    """Replay an artifact posted by the caller (used by the portability checks)."""

    dna: dict[str, Any]
    target_id: str = "razorpay-vulnerable"


# --------------------------------------------------------------------------- #
# App
# --------------------------------------------------------------------------- #
def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(
        title="Duress",
        version=__version__,
        description="Put your integrations under pressure. Keep the proof.",
    )
    app.add_middleware(LimitRequestBody)
    if not settings.hosted:
        # A hosted instance is public by design; a local one must not be
        # reachable through a rebound DNS name (see LocalHostOnly).
        app.add_middleware(LocalHostOnly, extra_hosts=settings.allowed_hosts)
    # Added last so it is outermost and also covers 413 responses.
    app.add_middleware(SecurityHeaders)
    rate = RateLimiter(settings.per_ip_per_hour, settings.per_day, settings.clock)
    gate = OperationGate()
    # Tests and operators can inspect admission state; they still cannot bypass
    # authorization, which is a dependency on every write route.
    app.state.settings = settings
    app.state.rate = rate
    app.state.gate = gate

    def workspace() -> Workspace:
        store = Workspace.discover(settings.root)
        ensure_showcase(store)
        return store

    def authorize(
        authorization: str | None = Header(default=None),
        x_duress_token: str | None = Header(default=None),
    ) -> None:
        if settings.accepts_token(authorization, x_duress_token):
            return
        if settings.token is None:
            raise HTTPException(status_code=503, detail="token_not_configured")
        raise HTTPException(status_code=401, detail="token_required")

    def begin_operation(request: Request) -> None:
        # The server resolves proxy headers only for explicitly trusted peers.
        key = request.client.host if request.client else "unknown"
        if not rate.allow(key, consume=False):
            raise HTTPException(status_code=429, detail="rate_limited")
        if not gate.acquire():
            raise HTTPException(status_code=409, detail="operation_in_progress")
        # There is no await between checking and consuming admission.
        rate.allow(key)

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "hosted": settings.hosted,
            "token_required": settings.token is not None or settings.hosted,
            "busy": gate.busy,
        }

    @app.get("/api/targets")
    def targets() -> dict[str, Any]:
        registry = workspace().registry
        return {
            "targets": [
                {
                    "target_id": profile.target_id,
                    "profile": profile.profile_id,
                    "variant": profile.variant,
                    "contract_version": profile.contract_version,
                    "workers": profile.workers,
                }
                for profile in registry.all()
            ]
        }

    @app.get("/api/dna")
    def dna_list() -> dict[str, Any]:
        return {"items": dna_index(workspace())}

    @app.get("/api/operations/{operation_id}")
    def operation_get(operation_id: str) -> dict[str, Any]:
        try:
            return load_operation_record(workspace(), operation_id)
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="unknown_operation") from None

    @app.get("/api/dna/{dna_id}")
    def dna_get(dna_id: str) -> dict[str, Any]:
        try:
            document = load_dna_document(workspace(), dna_id)
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="unknown_dna") from None
        return document.model_dump(mode="json")

    @app.post("/api/dna/{dna_id}/replay", dependencies=[Depends(authorize)])
    async def dna_replay(
        dna_id: str, body: ReplayRequest, request: Request
    ) -> dict[str, Any]:
        begin_operation(request)
        try:
            store = workspace()
            try:
                document = load_dna_document(store, dna_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail="unknown_dna") from None
            target_id = body.target_id or str(
                document.provenance.get("target_id") or "razorpay-vulnerable"
            )
            if target_id not in {item.target_id for item in store.registry.all()}:
                raise HTTPException(status_code=404, detail="unknown_target")
            run = await replay(
                store, dna_id=dna_id, target_id=target_id, policy=body.policy
            )
            payload = {
                "outcome": run.outcome.model_dump(mode="json"),
                "preflight": run.preflight,
            }
            operation_id = save_operation_record(store, kind="replay", payload=payload,
                                                dna_id=dna_id, target_id=target_id)
            return {**payload, "operation_id": operation_id}
        finally:
            gate.release()

    @app.post("/api/dna/replay", dependencies=[Depends(authorize)])
    async def dna_replay_payload(
        body: DnaPayloadRequest, request: Request
    ) -> dict[str, Any]:
        """Portability: replay a document the caller already holds."""
        begin_operation(request)
        try:
            store = workspace()
            if body.target_id not in {item.target_id for item in store.registry.all()}:
                raise HTTPException(status_code=404, detail="unknown_target")
            # Any JSON can be submitted here; only a plain id is echoed and stored.
            claimed = body.dna.get("dna_id")
            dna_id = claimed if isinstance(claimed, str) and RECORD_ID.fullmatch(claimed) else "submitted"
            run = await replay_payload(
                store, payload=body.dna, dna_id=dna_id, target_id=body.target_id
            )
            payload = {
                "outcome": run.outcome.model_dump(mode="json"),
                "preflight": run.preflight,
            }
            operation_id = save_operation_record(store, kind="import_replay", payload=payload,
                                                dna_id=dna_id, target_id=body.target_id)
            return {**payload, "operation_id": operation_id}
        finally:
            gate.release()

    @app.post("/api/dna/{dna_id}/verify-fix", dependencies=[Depends(authorize)])
    async def dna_verify_fix(
        dna_id: str, body: VerifyFixRequest, request: Request
    ) -> dict[str, Any]:
        begin_operation(request)
        try:
            store = workspace()
            try:
                load_dna_document(store, dna_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail="unknown_dna") from None
            known = {item.target_id for item in store.registry.all()}
            if body.vulnerable_target_id not in known or body.candidate_target_id not in known:
                raise HTTPException(status_code=404, detail="unknown_target")
            run = await verify_fix(
                store,
                dna_id=dna_id,
                vulnerable_target_id=body.vulnerable_target_id,
                candidate_target_id=body.candidate_target_id,
            )
            payload = run.outcome.model_dump(mode="json")
            operation_id = save_operation_record(store, kind="verify_fix", payload=payload,
                dna_id=dna_id, vulnerable_target_id=body.vulnerable_target_id,
                candidate_target_id=body.candidate_target_id)
            return {**payload, "operation_id": operation_id}
        finally:
            gate.release()

    from .api_backend import install_backend_routes
    from .web import install_web

    install_backend_routes(
        app,
        settings=settings,
        workspace=workspace,
        authorize=authorize,
        begin_operation=begin_operation,
        gate=gate,
    )
    install_web(app, workspace)
    from .external.web import install_external
    install_external(app, settings, authorize, begin_operation, gate)
    return app
