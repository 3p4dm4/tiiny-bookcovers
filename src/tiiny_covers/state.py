"""Run state: hash-chained records, one per phase execution, and the audit that proves them.

`state.json` is append-only in spirit: every run appends records; `verify_chain` and `audit` re-derive
everything from the files on disk, so a stale or edited record cannot pass silently.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from tiiny_covers.paths import BookPaths

GENESIS = "0" * 64
MISSING = "missing"
STATUS_OK = "ok"
STATUS_SKIPPED = "skipped"
STATUS_VIOLATION = "violation"
STATUS_STOPPED = "stopped"
STATUS_ERROR = "error"
STATUSES = (STATUS_OK, STATUS_SKIPPED, STATUS_VIOLATION, STATUS_STOPPED, STATUS_ERROR)


class StateError(Exception):
    """state.json exists but cannot be trusted (unreadable, not a list)."""


@dataclass(frozen=True)
class Record:
    seq: int
    step: str
    status: str
    inputs: dict[str, str]
    outputs: dict[str, str]
    model: str | None
    model_state: str | None
    started: str
    finished: str
    seconds: float
    detail: str
    prev: str
    hash: str


@dataclass(frozen=True)
class Entry:
    """What a phase reports; `append` turns it into a chained Record."""

    step: str
    status: str
    inputs: dict[str, str]
    outputs: dict[str, str]
    model: str | None = None
    model_state: str | None = None
    started: str = ""
    finished: str = ""
    seconds: float = 0.0
    detail: str = ""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def file_digest(path: Path) -> str:
    if not path.is_file():
        return MISSING
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digests(paths: BookPaths, files: Iterable[Path]) -> dict[str, str]:
    """Book-relative path -> sha256 (or MISSING), sorted by path."""
    return {paths.relative(p): file_digest(p) for p in sorted(files, key=lambda p: paths.relative(p))}


def _hashable(rec: Record) -> dict[str, Any]:
    data = asdict(rec)
    data.pop("hash")
    return data


def record_hash(rec: Record) -> str:
    payload = json.dumps(_hashable(rec), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _record_from(data: dict[str, Any]) -> Record:
    known = {f.name for f in fields(Record)}
    return Record(**{k: v for k, v in data.items() if k in known})


def append(records: list[Record], entry: Entry) -> Record:
    """Return the chained record for `entry` (pure: the caller decides to store it)."""
    rec = _record_from({
        "seq": len(records) + 1, **asdict(entry), "prev": records[-1].hash if records else GENESIS, "hash": "",
    })
    return Record(**{**_hashable(rec), "hash": record_hash(rec)})


def verify_chain(records: list[Record]) -> list[str]:
    problems: list[str] = []
    prev = GENESIS
    for i, rec in enumerate(records, start=1):
        if rec.seq != i:
            problems.append(f"record {i}: seq is {rec.seq}")
        if rec.prev != prev:
            problems.append(f"record {i}: prev does not match record {i - 1}")
        if rec.status not in STATUSES:
            problems.append(f"record {i}: unknown status {rec.status!r}")
        if record_hash(rec) != rec.hash:
            problems.append(f"record {i}: hash mismatch (edited)")
        prev = rec.hash
    return problems


def save(paths: BookPaths, records: list[Record]) -> Path:
    paths.state.write_text(json.dumps([asdict(r) for r in records], ensure_ascii=False, indent=1), encoding="utf-8")
    return paths.state


def load(paths: BookPaths) -> list[Record]:
    if not paths.state.is_file():
        return []
    try:
        data = json.loads(paths.state.read_text(encoding="utf-8"))
        return [_record_from(item) for item in data]
    except (json.JSONDecodeError, TypeError, KeyError, AttributeError) as exc:
        raise StateError(f"{paths.state.name} is not a list of records: {exc}") from exc


def latest(records: list[Record], step: str) -> Record | None:
    return next((r for r in reversed(records) if r.step == step), None)


def up_to_date(records: list[Record], step: str, inputs: dict[str, str], outputs: dict[str, str]) -> bool:
    """True when the last record of `step` succeeded, saw the same inputs and the same output digests.

    Both dictionaries come from `digests(paths, files)`: a missing file is `MISSING`, so a deleted or
    changed output can never compare equal.
    """
    rec = latest(records, step)
    if rec is None or rec.status not in (STATUS_OK, STATUS_SKIPPED):
        return False
    if MISSING in inputs.values() or MISSING in outputs.values():
        return False
    return rec.inputs == inputs and rec.outputs == outputs


def audit(paths: BookPaths, records: list[Record]) -> list[str]:
    """Everything that does not hold anymore: chain problems + outputs missing or changed."""
    problems = list(verify_chain(records))
    latest: dict[str, tuple[Record, str]] = {}  # an output rewritten by a later step is judged by that later record
    for rec in records:
        if rec.status in (STATUS_OK, STATUS_SKIPPED):
            for rel, digest in rec.outputs.items():
                latest[rel] = (rec, digest)
    for rel, (rec, digest) in sorted(latest.items()):
        try:
            current = file_digest(paths.under_root(rel))
        except ValueError:
            problems.append(f"record {rec.seq} ({rec.step}): output {rel} escapes the book directory")
            continue
        if current != digest:
            problems.append(f"record {rec.seq} ({rec.step}): output {rel} is {current}, recorded {digest[:12]}")
    return problems


def write_audit(paths: BookPaths, problems: list[str]) -> Path:
    stamp = now()
    lines = [f"{stamp} OK no drift"] if not problems else [f"{stamp} DRIFT {p}" for p in problems]
    with paths.audit.open("a", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return paths.audit
