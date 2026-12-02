"""state.py: chain integrity, checkpoint decisions, drift audit (behaviour with real files)."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from tiiny_covers import state
from tiiny_covers.paths import BookPaths
from tiiny_covers.state import MISSING, STATUS_OK, STATUS_VIOLATION, Entry, StateError, append, audit, digests, load, save, up_to_date, verify_chain


def _entry(step: str, inputs: dict, outputs: dict, status: str = STATUS_OK, detail: str = "") -> Entry:
    return Entry(step=step, status=status, inputs=inputs, outputs=outputs, started="t0", finished="t1", seconds=1.0, detail=detail)


def _outputs(book: BookPaths, names=("covers/a.png",)) -> dict[str, str]:
    for name in names:
        p = book.under_root(name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"render")
    return digests(book, [book.under_root(n) for n in names])


def test_append_chains_records_and_hashes_content():
    first = append([], _entry("extract", {}, {}))
    second = append([first], _entry("compose", {}, {"covers/a.png": "x"}))
    assert first.seq == 1 and first.prev == state.GENESIS and len(first.hash) == 64
    assert second.seq == 2 and second.prev == first.hash
    other = append([first], _entry("compose", {}, {"covers/a.png": "y"}))
    assert other.hash != second.hash  # content is covered by the hash


def test_verify_chain_detects_edits_and_truncation():
    records = [append([], _entry("a", {}, {}))]
    records.append(append(records, _entry("b", {}, {})))
    assert verify_chain(records) == []
    edited = replace(records[1], detail="rewritten")
    assert any("hash mismatch" in p for p in verify_chain([records[0], edited]))
    assert any("prev does not match" in p for p in verify_chain([records[1]]))  # genesis cut off


def test_save_and_load_round_trip(book: BookPaths):
    records = [append([], _entry("a", {"book.toml": "abc"}, {}))]
    records.append(append(records, _entry("b", {}, {}, status=STATUS_VIOLATION, detail="bad")))
    save(book, records)
    assert load(book) == records
    assert verify_chain(load(book)) == []


def test_load_rejects_a_corrupt_state_file(book: BookPaths):
    book.state.write_text('{"not": "a list"}', encoding="utf-8")
    with pytest.raises(StateError):
        load(book)


def test_load_missing_file_gives_no_records(book: BookPaths):
    assert load(book) == []


def test_digests_report_missing_files(book: BookPaths):
    out = digests(book, [book.config, book.text])
    assert out["book.toml"] != MISSING and out["text.txt"] == MISSING


def test_up_to_date_requires_success_same_inputs_and_intact_outputs(book: BookPaths):
    inputs = digests(book, [book.config])
    outputs = _outputs(book)
    records = [append([], _entry("compose", inputs, outputs))]
    files = [book.cover("a")]
    assert up_to_date(records, "compose", inputs, digests(book, files))
    book.cover("a").write_bytes(b"changed")
    assert not up_to_date(records, "compose", inputs, digests(book, files))
    _outputs(book)
    assert not up_to_date(records, "compose", {**inputs, "book.toml": "moved"}, digests(book, files))
    book.cover("a").unlink()
    assert not up_to_date(records, "compose", inputs, digests(book, files))  # deleted -> MISSING
    _outputs(book)
    assert not up_to_date([append([], _entry("compose", inputs, outputs, status=STATUS_VIOLATION))], "compose", inputs, outputs)
    assert not up_to_date([], "compose", inputs, outputs)


def test_audit_reports_drift_and_chain_breaks(book: BookPaths):
    outputs = _outputs(book)
    records = [append([], _entry("compose", {}, outputs))]
    assert audit(book, records) == []
    book.cover("a").write_bytes(b"drifted")
    problems = audit(book, records)
    assert len(problems) == 1 and "covers/a.png" in problems[0]
    assert any("hash mismatch" in p for p in audit(book, [replace(records[0], detail="x")]))


def test_audit_reports_an_escaping_output_in_an_edited_record(book: BookPaths):
    outputs = _outputs(book, names=())
    outputs["../outside.png"] = "0" * 64
    records = [append([], _entry("compose", {}, outputs))]
    problems = audit(book, records)
    assert any("escapes the book directory" in p for p in problems)


def test_write_audit_appends_stamped_lines(book: BookPaths):
    state.write_audit(book, [])
    state.write_audit(book, ["covers/a.png changed"])
    lines = book.audit.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and lines[0].endswith("OK no drift") and "DRIFT covers/a.png" in lines[1]


def test_record_json_has_every_field(book: BookPaths):
    save(book, [append([], _entry("x", {}, {}))])
    keys = set(json.loads(book.state.read_text(encoding="utf-8"))[0])
    assert keys == {"seq", "step", "status", "inputs", "outputs", "model", "model_state", "started", "finished", "seconds", "detail", "prev", "hash"}
