"""Read-only investigation records and presentation metadata for API operations.

This module neither schedules experiments nor interprets execution outcomes.
The engine services remain responsible for every verdict.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from .store import atomic_write_json

RECORD_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
# Lifecycle states that still expect a worker; every other state is terminal.
ACTIVE_STATUSES = ("queued", "running")  # a tuple: a malformed record may hold an unhashable status


def read_record(directory: Path, record_id: str) -> dict[str, Any]:
    if not RECORD_ID.fullmatch(record_id):
        raise FileNotFoundError(record_id)
    path = directory / f"{record_id}.json"
    if path.is_symlink():
        raise FileNotFoundError(record_id)
    try:
        payload = json.loads(path.read_text())
    except (OSError, UnicodeError, ValueError):
        raise FileNotFoundError(record_id) from None
    if not isinstance(payload, dict):
        raise FileNotFoundError(record_id)
    return payload


def ensure_showcase(workspace) -> None:
    """Install only bundled, previously recorded artifacts into an empty store."""
    for path in (workspace.root / "showcase" / "dna").glob("*.json"):
        destination = workspace.home / "dna" / path.name
        if not destination.exists():
            payload = read_record(path.parent, path.stem)
            atomic_write_json(destination, payload)


def load_investigation_record(workspace, investigation_id: str) -> dict[str, Any]:
    if not RECORD_ID.fullmatch(investigation_id):
        raise FileNotFoundError(investigation_id)
    directory = workspace.home / "investigations"
    local = directory / f"{investigation_id}.json"
    if local.exists() or local.is_symlink():
        return read_record(directory, investigation_id)
    showcase = read_record(workspace.root / "showcase", "investigation")
    if investigation_id not in {"showcase", showcase.get("investigation_id")}:
        raise FileNotFoundError(investigation_id)
    return showcase


HISTORY_PAGE_SIZE = 50
INVESTIGATION_SUMMARY_FIELDS = (
    "investigation_id", "record_type", "created_at", "updated_at", "status",
    "phase", "target_id", "mode_requested", "mode_effective", "fallback_reason",
    "verdict", "dna_ids", "trials_used", "showcase",
)


def _investigation_summary(record: dict[str, Any]) -> dict[str, Any]:
    return {key: record[key] for key in INVESTIGATION_SUMMARY_FIELDS if key in record}


def _indexed_investigation(path: Path) -> dict[str, Any] | None:
    if path.is_symlink():
        return None
    stat = path.stat()
    fingerprint = [stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns]
    index = path.parent / ".index"
    if index.is_symlink():
        record = read_record(path.parent, path.stem)
        return _investigation_summary(record) if record.get("investigation_id") == path.stem else None
    try:
        entry = read_record(index, path.stem)
        summary = entry.get("summary")
        if (
            entry.get("source") == fingerprint
            and isinstance(summary, dict)
            and summary.get("investigation_id") == path.stem
        ):
            return summary
    except FileNotFoundError:
        pass
    record = read_record(path.parent, path.stem)
    if record.get("investigation_id") != path.stem:
        return None
    summary = _investigation_summary(record)
    try:
        atomic_write_json(index / path.name, {"source": fingerprint, "summary": summary})
    except OSError:
        pass  # The cache is optional, including in a read-only workspace.
    return summary


def investigation_index(workspace) -> list[dict[str, Any]]:
    items = []
    for path in (workspace.home / "investigations").glob("*.json"):
        try:
            summary = _indexed_investigation(path)
            if summary is not None:
                items.append(summary)
        except OSError:
            continue
    try:
        showcase = read_record(workspace.root / "showcase", "investigation")
        if showcase.get("investigation_id") and all(
            item["investigation_id"] != showcase["investigation_id"] for item in items
        ):
            items.append(_investigation_summary(showcase))
    except FileNotFoundError:
        pass
    return sorted(
        items, key=lambda item: (str(item.get("created_at", "")), item["investigation_id"]),
        reverse=True,
    )


def investigation_page(workspace, *, offset: int, limit: int) -> tuple[list[dict[str, Any]], int | None]:
    index = investigation_index(workspace)
    end = offset + limit
    return index[offset:end], end if end < len(index) else None


def save_operation_record(workspace, *, kind: str, payload: dict[str, Any], **context) -> str:
    operation_id = uuid4().hex[:16]
    record = {"operation_id": operation_id, "kind": kind,
              "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "payload": payload, **context}
    atomic_write_json(workspace.home / "operations" / f"{operation_id}.json", record)
    return operation_id


def load_operation_record(workspace, operation_id: str) -> dict[str, Any]:
    return read_record(workspace.home / "operations", operation_id)


def operation_index(workspace) -> list[dict[str, Any]]:
    items = []
    for path in (workspace.home / "operations").glob("*.json"):
        try:
            items.append(read_record(path.parent, path.stem))
        except FileNotFoundError:
            continue
    return sorted(items, key=lambda item: item.get("created_at", ""), reverse=True)
