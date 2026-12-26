"""The `report` command (S11-M6-T5)."""

import dataclasses
import io
from pathlib import Path
from typing import cast

import pdfplumber
import pikepdf
import pytest

from clause_tracer.cli.__main__ import main
from clause_tracer.cli.commands import review
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.report_input import build_report_input
from clause_tracer.cli.review_parts import load_review_parts
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT, run_sample
from clause_tracer.cli.tests.test_rerun import _ready_review
from clause_tracer.cli.words import plain_words
from clause_tracer.core import (
    CheckDecision,
    PositionCheck,
    ReplayAiClient,
    ReportPrivateMode,
    ReviewId,
    Wording,
    WrittenBy,
)
from clause_tracer.core.tests.shapes_for_tests import make_suggestion
from clause_tracer.outputs import COMPOSITE_SYNTHETIC
from clause_tracer.outputs.report_mark import IPTC_NAMESPACE


def _clear(env: CliEnv) -> None:
    for stream in (env.stdout, env.stderr):
        text = cast(io.StringIO, stream)
        text.seek(0)
        text.truncate(0)


def _stdout(env: CliEnv) -> str:
    return cast(io.StringIO, env.stdout).getvalue()


def _stderr(env: CliEnv) -> str:
    return cast(io.StringIO, env.stderr).getvalue()


def _run(env: CliEnv, review_id: ReviewId, output: Path, *extra: str) -> int:
    return main(
        ["report", "--review", str(review_id), "--output", str(output), *extra],
        env=env,
    )


def _pdf_text(path: Path) -> str:
    with pdfplumber.open(path) as opened:
        return "\n".join(page.extract_text() or "" for page in opened.pages)


def _save_check(
    env: CliEnv,
    review_id: ReviewId,
    *,
    decision: CheckDecision | None,
    note: Wording | None = None,
) -> None:
    with open_engine(env) as engine:
        parts = load_review_parts(engine.store, review_id)
        assert parts is not None
        position = parts.playbook.positions[0]
        engine.store.save_position_check(
            PositionCheck(
                review_id=review_id,
                position_id=position.id,
                schema_version=1,
                decision=decision,
                your_label=None,
                note=note,
                changed_at=env.clock.now(),
            )
        )


def test_the_report_is_saved(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    _clear(env)
    output = tmp_path / "report.pdf"

    code = _run(env, review_id, output)

    assert code == 0
    assert output.read_bytes().startswith(b"%PDF")
    assert _stdout(env) == f"Report for review {review_id} saved to {output}.\n"
    with pdfplumber.open(output) as opened:
        assert len(opened.pages) >= 1


def test_the_unencrypted_notice_is_printed(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    _clear(env)

    assert _run(env, review_id, tmp_path / "report.pdf") == 0

    assert _stderr(env).splitlines()[0] == plain_words("report_notice", None, {})


def test_the_unchecked_notice_names_the_count(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    _clear(env)

    assert _run(env, review_id, tmp_path / "first.pdf") == 0
    assert "Not checked yet: 11." in _stderr(env)

    _save_check(env, review_id, decision=CheckDecision.LOOKS_RIGHT)
    _clear(env)
    assert _run(env, review_id, tmp_path / "second.pdf") == 0
    assert "Not checked yet: 10." in _stderr(env)


def test_a_second_run_is_refused(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    output = tmp_path / "report.pdf"
    assert _run(env, review_id, output) == 0
    before = output.read_bytes()
    _clear(env)

    code = _run(env, review_id, output)

    assert code == 2
    assert "Code: report_exists" in _stderr(env)
    assert output.read_bytes() == before


def test_force_replaces_it(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    output = tmp_path / "report.pdf"
    assert _run(env, review_id, output) == 0
    _clear(env)

    assert _run(env, review_id, output, "--force") == 0
    assert output.read_bytes().startswith(b"%PDF")


def test_a_missing_folder_is_refused(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    _clear(env)
    output = tmp_path / "no-such-folder" / "report.pdf"

    code = _run(env, review_id, output)

    assert code == 2
    assert "Code: report_folder_missing" in _stderr(env)


def test_a_review_that_is_not_ready_is_refused(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    assert review(env, input_path=SAMPLE_CONTRACT, playbook_path=None) == 0
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    _clear(env)
    output = tmp_path / "report.pdf"

    code = _run(env, review_id, output)

    assert code == 2
    assert "Code: report_not_ready" in _stderr(env)
    assert not output.exists()


def test_an_unknown_review_is_refused(tmp_path: Path) -> None:
    env, _ = run_sample(tmp_path)
    _clear(env)

    code = _run(env, ReviewId("rev-unknown"), tmp_path / "report.pdf")

    assert code == 2
    assert "Code: review_not_found" in _stderr(env)


def test_no_contract_text_reaches_standard_output(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    _clear(env)

    assert _run(env, review_id, tmp_path / "report.pdf") == 0

    assert "Invoices" not in _stdout(env)
    assert "Invoices" not in _stderr(env)


def test_the_report_has_the_mark_and_the_footer_on_every_page(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    _clear(env)
    output = tmp_path / "report.pdf"

    assert _run(env, review_id, output) == 0

    with pikepdf.open(output) as document, document.open_metadata() as metadata:
        assert metadata[f"{{{IPTC_NAMESPACE}}}DigitalSourceType"] == COMPOSITE_SYNTHETIC
    with pdfplumber.open(output) as opened:
        pages = [page.extract_text() or "" for page in opened.pages]
    assert pages
    assert all("Not legal advice" in text for text in pages)


def test_notes_are_printed_only_when_asked(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    _save_check(
        env,
        review_id,
        decision=CheckDecision.LOOKS_RIGHT,
        note=Wording(text="Please keep this clause.", written_by=WrittenBy.USER),
    )
    without = tmp_path / "without.pdf"
    with_notes = tmp_path / "with.pdf"

    assert _run(env, review_id, without) == 0
    assert _run(env, review_id, with_notes, "--include-notes") == 0

    assert "Please keep this clause." not in _pdf_text(without)
    assert "Please keep this clause." in _pdf_text(with_notes)


def test_the_command_makes_no_ai_call(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    client = cast(ReplayAiClient, env.ai_client)
    unused_before = client.unused_keys()
    _clear(env)

    assert _run(env, review_id, tmp_path / "report.pdf") == 0
    assert client.unused_keys() == unused_before

    no_client = dataclasses.replace(env, ai_client=None)
    assert _run(no_client, review_id, tmp_path / "second.pdf") == 0


def test_a_report_with_a_suggestion_lists_it(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    with open_engine(env) as engine:
        parts = load_review_parts(engine.store, review_id)
        assert parts is not None
        clause = next(clause for clause in parts.clauses if clause.number == "5.4")
        engine.store.save_suggestion(
            make_suggestion(str(review_id), str(clause.id), env.clock.now())
        )
    _clear(env)
    output = tmp_path / "report.pdf"

    assert _run(env, review_id, output) == 0

    text = _pdf_text(output)
    assert "Suggestions" in text
    assert text.index("Payment is due in 30 days.") > text.index("Suggestions")


def _rect_colors(path: Path) -> list[tuple[float, ...]]:
    with pdfplumber.open(path) as opened:
        return [
            tuple(rect["non_stroking_color"])
            for page in opened.pages
            for rect in page.rects
            if rect["non_stroking_color"] is not None
        ]


def test_the_full_format_is_saved(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    _clear(env)
    output = tmp_path / "report.pdf"

    assert _run(env, review_id, output, "--format", "full") == 0

    with pdfplumber.open(output) as opened:
        pages = [page.extract_text() or "" for page in opened.pages]
    assert len(pages) >= 4
    assert all("Not legal advice" in text for text in pages)


def test_the_full_report_highlights_the_quote(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    _clear(env)
    output = tmp_path / "report.pdf"
    assert _run(env, review_id, output, "--format", "full") == 0

    assert len(set(_rect_colors(output))) >= 2


def test_the_full_report_has_the_marker_after_the_quote(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    _clear(env)
    output = tmp_path / "report.pdf"
    with open_engine(env) as engine:
        parts = load_review_parts(engine.store, review_id)
    assert parts is not None
    summary = build_report_input(
        parts, checks=(), suggestions=(), include_notes=False, private_mode=ReportPrivateMode.ON
    )
    number = next(
        index
        for index, item in enumerate(summary.items, start=1)
        if item.quote is not None and item.quote.startswith("Invoices will be paid")
    )

    assert _run(env, review_id, output, "--format", "full") == 0

    assert f"invoice date.[{number}]" in _pdf_text(output)


def test_the_full_report_has_the_mark_and_the_unencrypted_notice(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    _clear(env)
    output = tmp_path / "report.pdf"

    assert _run(env, review_id, output, "--format", "full") == 0

    with pikepdf.open(output) as document, document.open_metadata() as metadata:
        assert metadata[f"{{{IPTC_NAMESPACE}}}DigitalSourceType"] == COMPOSITE_SYNTHETIC
    assert _stderr(env).splitlines()[0] == plain_words("report_notice", None, {})


def test_a_bad_format_is_a_usage_error(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    _clear(env)

    with pytest.raises(SystemExit) as excinfo:
        _run(env, review_id, tmp_path / "report.pdf", "--format", "pdf")

    assert excinfo.value.code == 2


def test_the_report_is_made_when_the_playbook_is_deleted(tmp_path: Path) -> None:
    env, review_id = _ready_review(tmp_path)
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        engine.store.delete_playbook(row.playbook_id)
    _clear(env)
    output = tmp_path / "report.pdf"

    assert _run(env, review_id, output) == 0
    assert output.read_bytes().startswith(b"%PDF")
