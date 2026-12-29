"""The accuracy run: resuming, failed replies and the report."""

import asyncio
import json
from pathlib import Path

from app.llm import ModelInfo
from evals.report import build_report
from evals.run import extract_missing
from tests.fakes import FakeAPI, client, http_error, reply
from tests.helpers import pdf_bytes

INVOICE = {"vendor": "Acme", "total": "118.00"}
LINES = ["A made-up invoice with enough text on the page to be read as a digital PDF."] * 3


async def no_wait(_: float) -> None:
    pass


def prepare(folder: Path, names: list[str]) -> list[dict]:
    entries = [{"id": name, "type": "pdf", "file": f"{name}.pdf"} for name in names]
    for entry in entries:
        (folder / entry["file"]).write_bytes(pdf_bytes(LINES))
    return entries


def run(entries: list[dict], api: FakeAPI, tmp_path: Path) -> None:
    calls = []
    llm = client(api, calls, only=ModelInfo())
    asyncio.run(extract_missing(entries, llm, calls, tmp_path / "results", tmp_path, no_wait))


def test_a_second_run_only_asks_about_what_is_missing(tmp_path: Path) -> None:
    entries = prepare(tmp_path, ["a", "b"])
    first = FakeAPI(reply(json.dumps(INVOICE)), http_error(429))
    run(entries, first, tmp_path)
    assert [p.name for p in (tmp_path / "results").iterdir()] == ["a.json"]

    second = FakeAPI(reply(json.dumps(INVOICE)))
    run(entries, second, tmp_path)
    run(entries, FakeAPI(), tmp_path)  # nothing left: a request would fail on the empty fake

    assert len(second.requests) == 1


def test_an_unusable_reply_is_saved_and_counts_as_wrong(tmp_path: Path) -> None:
    entries = prepare(tmp_path, ["a", "b"])
    run(entries, FakeAPI(reply("not json"), reply(json.dumps(INVOICE))), tmp_path)
    for entry in entries:
        (tmp_path / f"{entry['id']}.json").write_text(json.dumps(INVOICE))  # the labels

    report = build_report(entries, tmp_path / "results", tmp_path, "test", "only:free")

    assert "Fully correct: **1/2 (50.0%)**" in report
    assert "Unusable replies, counted as wrong: 1" in report
    assert "Incomplete" not in report


def test_a_partial_run_is_marked_as_not_quotable(tmp_path: Path) -> None:
    entries = prepare(tmp_path, ["a", "b"])
    run(entries[:1], FakeAPI(reply(json.dumps(INVOICE))), tmp_path)
    (tmp_path / "a.json").write_text(json.dumps(INVOICE))

    report = build_report(entries, tmp_path / "results", tmp_path, "test", "only:free")

    assert "Incomplete: 1 of 2" in report
