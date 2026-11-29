"""Smoke tests for the module command: python -m clause_tracer.ingest (S2-M4-T3)."""

from pathlib import Path

import pytest

from clause_tracer.core import FileKind
from clause_tracer.ingest import read_text_file, split_clauses
from clause_tracer.ingest.__main__ import DEFAULT_INPUT, main
from clause_tracer.ingest.tests.builders.hostile import ole2_bytes
from clause_tracer.ingest.tests.builders.pdf import scanned_page

SAMPLES = Path(__file__).parent.parent / "samples"
GOLDENS = Path(__file__).parent / "goldens"


def test_main_returns_zero() -> None:
    assert main([]) == 0


def test_default_run_prints_the_sample(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0

    output = capsys.readouterr().out
    assert output.splitlines()[0].startswith("source\ttext\t")
    assert "numbering\tnumbers" in output.splitlines()


def test_markdown_input(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--input", str(SAMPLES / "plain-paragraphs.md")]) == 0

    assert "numbering\tparagraphs" in capsys.readouterr().out.splitlines()


def test_markdown_suffix_is_read_as_markdown(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "letter.markdown"
    path.write_bytes((SAMPLES / "plain-paragraphs.md").read_bytes())

    assert main(["--input", str(path)]) == 0

    first_line = capsys.readouterr().out.splitlines()[0]
    assert first_line.startswith("source\tmarkdown\t")


def test_sample_has_65_clauses() -> None:
    document = read_text_file(
        DEFAULT_INPUT.read_bytes(), kind=FileKind.TEXT, name=DEFAULT_INPUT.name
    )

    assert len(split_clauses(document)) == 65


def test_missing_file_exits_3(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    missing = tmp_path / "missing.txt"

    assert main(["--input", str(missing)]) == 3

    captured = capsys.readouterr()
    assert "cannot read" in captured.err
    assert captured.out == ""


def test_not_utf8_exits_3(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "not-utf8.txt"
    path.write_bytes(b"caf\xe9")

    assert main(["--input", str(path)]) == 3

    assert capsys.readouterr().err == "clause_tracer.ingest: not_utf8\n"


def test_empty_file_exits_3(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "empty.txt"
    path.write_bytes(b"")

    assert main(["--input", str(path)]) == 3

    assert capsys.readouterr().err == "clause_tracer.ingest: empty_input\n"


def test_full_flag_prints_whole_sentences(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--full"]) == 0

    output = capsys.readouterr().out
    assert (
        "5.5 The Agency will repay reasonable expenses that it has approved in writing "
        "before they are incurred, as set out in its expenses policy at "
        "https://docs.example.com/expenses-policy."
    ) in output


def test_without_the_flag_the_preview_is_cut(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0

    assert "expenses-policy" not in capsys.readouterr().out


def test_main_text_default_is_unchanged(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0

    golden = (GOLDENS / "developer-agreement.outline.txt").read_text(encoding="utf-8")
    assert capsys.readouterr().out == golden


def test_main_reads_a_pdf(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--input", str(SAMPLES / "developer-agreement.pdf")]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("source\tpdf\t")
    assert any(line.startswith("hidden\tlow_contrast\t") for line in lines)
    assert any(line.startswith("furniture\t") for line in lines)


def test_main_reads_a_docx(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--input", str(SAMPLES / "developer-agreement.docx")]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("source\tword\t")
    assert any(line.startswith("hidden\tword_hidden_run\t") for line in lines)
    assert any(line.startswith("tracked_change\t") for line in lines)
    assert any(line.startswith("side_text\tcomment\t") for line in lines)


def test_main_scanned_pdf_exits_3(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "scan.pdf"
    path.write_bytes(scanned_page().data)

    assert main(["--input", str(path)]) == 3

    captured = capsys.readouterr()
    assert captured.err == "clause_tracer.ingest: scanned_pdf\n"
    assert captured.out == ""


def test_main_old_word_exits_3(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "old.doc"
    path.write_bytes(ole2_bytes())

    assert main(["--input", str(path)]) == 3

    captured = capsys.readouterr()
    assert captured.err == "clause_tracer.ingest: old_word_file\n"
    assert captured.out == ""
