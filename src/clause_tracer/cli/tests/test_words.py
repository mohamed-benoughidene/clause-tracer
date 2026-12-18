"""The words of the command line (S6-M4-T7, Q-C0 to Q-C6)."""

import re
import string
from pathlib import Path

import clause_tracer.ingest
from clause_tracer.cli.words import (
    WORDS,
    message_line,
    plain_words,
    shown_code,
    variant_of,
    words_for,
    words_key,
)
from clause_tracer.core import (
    ClauseTracerError,
    ConfigError,
    DetectorError,
    InputError,
    InputTooLargeError,
    LocalError,
    ModelServiceError,
    PlaceholderEntity,
    PlaceholderKind,
    PlaybookFormatError,
    RateLimitedError,
    ReviewCancelled,
    ReviewStatus,
    Span,
    StorageCorruptError,
    UnreadableFileError,
)
from clause_tracer.ingest import read_pasted_text
from clause_tracer.privacy import anonymise

ALLOWED_SLOTS = frozenset(
    {
        "id",
        "n",
        "service",
        "file",
        "setting",
        "status",
        "code",
        "row",
        "number",
        "placeholder",
        "variants",
        "places",
        "count",
        "variant",
        "first",
        "second",
        "clause",
        "text",
        "clauses",
        "items",
        "warnings",
        "name",
        "side",
        "positions",
        "date",
        "folder",
        "position",
        "retry_after_seconds",
    }
)


def _rows_from_text(text: str) -> dict[tuple[str, str | None], str]:
    start = text.index("### 4.19")
    end = text.index("\n## ", start)
    rows: dict[tuple[str, str | None], str] = {}
    for line in text[start:end].splitlines():
        if not line.startswith("|") or line.startswith("| ---") or line.startswith("| Key |"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 3:
            continue
        names = re.findall(r"`([^`]+)`", cells[0])
        copy = re.sub(r"\[([a-z_]+)\]", r"{\1}", cells[2]).replace("`", "")
        if len(names) == 1:
            rows[(names[0], None)] = copy
        else:
            for variant in names[1:]:
                rows[(names[0], variant)] = copy
    return rows


def _deck_rows() -> dict[tuple[str, str | None], str]:
    text = (Path(__file__).parents[4] / "docs" / "ux-copy.md").read_text(encoding="utf-8")
    return _rows_from_text(text)


def _leaves() -> list[type[ClauseTracerError]]:
    found: list[type[ClauseTracerError]] = []
    stack: list[type[ClauseTracerError]] = [ClauseTracerError]
    while stack:
        current = stack.pop()
        children = [
            child
            for child in current.__subclasses__()
            if child.__module__ == "clause_tracer.core.errors"
        ]
        if children:
            stack.extend(children)
        else:
            found.append(current)
    return found


def test_words_match_ux_copy() -> None:
    assert _deck_rows() == dict(WORDS)


def test_code_with_no_words_gets_the_general_words() -> None:
    assert message_line("no_such_code", None, {}) == message_line("internal", None, {}).replace(
        "Code: internal", "Code: no_such_code"
    )


def test_every_stage_6_code_has_words() -> None:
    values: dict[str, str | int] = {
        "id": "review-1",
        "n": 1,
        "file": "settings.json",
        "setting": "log_level",
        "status": "Draft",
        "code": "example",
        "folder": "data",
    }
    for leaf in _leaves():
        is_input_leaf = issubclass(leaf, InputError) and leaf is not PlaybookFormatError
        is_local_leaf = issubclass(leaf, LocalError)
        holds_words = leaf is ReviewCancelled or is_input_leaf or is_local_leaf
        if holds_words:
            key, variant = words_key(leaf())
            has_row = (key, variant) in WORDS or (key, None) in WORDS
            assert has_row, key
            assert words_for(*words_key(leaf()), values)
    for name in dir(clause_tracer.ingest):
        if name.startswith("WARNING_"):
            assert (getattr(clause_tracer.ingest, name), None) in WORDS
    for reason in (
        "too_large",
        "duplicate_key",
        "not_json",
        "wrong_format",
        "newer_version",
        "bad_content",
        "hidden_characters",
        "why_notes",
        "playbook_problem",
        "unreadable",
    ):
        assert (PlaybookFormatError.code, reason) in WORDS
    assert (UnreadableFileError.code, "cannot_open") in WORDS
    assert ("storage_corrupt", "unfinished") in WORDS
    storage = StorageCorruptError({"part": "database", "reason": "unfinished"})
    assert words_for(*words_key(storage), values)


def test_only_named_slots() -> None:
    for (key, variant), text in WORDS.items():
        for _, field, _, _ in string.Formatter().parse(text):
            if field is None:
                continue
            assert field in ALLOWED_SLOTS, field
            if field == "folder":
                assert (key, variant) in {
                    ("storage_corrupt", "unfinished"),
                    ("report_folder_missing", None),
                }
            if field == "variants":
                assert key in {"privacy_row", "kept_row"}
            if field == "name":
                assert (key, variant) in {
                    ("list_row", None),
                    ("playbook_imported", None),
                    ("ask_which_party", None),
                    ("party_row", None),
                }


def test_too_large_variants() -> None:
    cases: tuple[tuple[dict[str, str | int], str], ...] = (
        ({"size_bytes": 1, "limit_bytes": 1}, "size"),
        ({"size_chars": 1, "limit_chars": 1}, "size"),
        ({"pages": 1, "limit_pages": 1}, "pages"),
        ({"words": 1, "limit_words": 1}, "words"),
        ({"chars": 1, "limit_chars": 1}, "chars"),
        ({"hidden_items": 1, "limit_hidden_items": 1}, "hidden_items"),
        ({"part": "word/document.xml", "size_bytes": 1, "limit_bytes": 1}, "part"),
        ({"paragraphs": 1, "limit_paragraphs": 1}, "part"),
    )
    for context, variant in cases:
        assert variant_of(InputTooLargeError(context)) == variant


def test_unreadable_reason_falls_back() -> None:
    unknown = UnreadableFileError({"reason": "zip_invalid"})
    assert words_for(*words_key(unknown), {}) == WORDS[("unreadable_file", None)]
    slow = UnreadableFileError({"reason": "too_slow"})
    assert words_for(*words_key(slow), {}) == WORDS[("unreadable_file", "too_slow")]


def test_cancelled_draft_has_its_own_words() -> None:
    assert words_key(ReviewCancelled(), draft=True) == ("review_cancelled", "draft")
    assert words_key(ReviewCancelled(), draft=False) == ("review_cancelled", None)
    assert WORDS[("review_cancelled", "draft")] != WORDS[("review_cancelled", None)]
    assert plain_words("review_cancelled", "draft", {"id": "review-1"}) == (
        "Review review-1 stopped before its privacy check. Finished steps are kept. Run "
        "clause-tracer privacy --review review-1 to carry on."
    )


def test_plain_words_have_no_code() -> None:
    assert plain_words("list_empty", None, {}) == "No reviews yet."


def test_every_status_has_words() -> None:
    for status in ReviewStatus:
        assert ("status", status.value) in WORDS


def test_placeholder_labels_match_privacy() -> None:
    document = read_pasted_text("Pay Karim Benali now.")
    for kind in PlaceholderKind:
        entity = PlaceholderEntity(id="e-1", kind=kind, number=1, spans=(Span(start=4, end=16),))
        label = plain_words("placeholder_label", kind.value, {"number": 1})
        assert label in anonymise(document, (entity,)).text


def test_every_model_service_code_has_words() -> None:
    model_codes = {leaf.code for leaf in _leaves() if issubclass(leaf, ModelServiceError)}
    assert model_codes
    assert all((code, None) in WORDS for code in model_codes)


def test_a_rate_limit_with_a_wait_time_gets_the_wait_variant() -> None:
    assert words_key(RateLimitedError(retry_after_seconds=30)) == ("rate_limited", "wait")
    assert words_key(RateLimitedError()) == ("rate_limited", None)


def test_line_adds_the_code() -> None:
    assert message_line("word_notes", None, {}).endswith(" Code: word_notes")
    internal = message_line("internal", None, {})
    assert internal.endswith("Code: internal")
    assert internal.count("Code:") == 1
    assert message_line("review_cancelled", None, {"id": "review-1", "n": 2}) == (
        "Review review-1 stopped at step 2. Finished steps are kept. Run clause-tracer resume "
        "--review review-1 to carry on. Code: review_cancelled"
    )
    assert shown_code("config", "unreadable") == "config:unreadable"
    assert shown_code("config", None) == "config"
    assert isinstance(ConfigError(), LocalError)


def test_detector_failed_has_words_for_every_reason() -> None:
    for reason in (
        None,
        "model_missing",
        "model_wrong",
        "engine_failed",
        "not_covered",
        "bad_result",
    ):
        context = {"reason": reason} if reason else {}
        text = words_for(*words_key(DetectorError(context)), {"code": "detector_failed"})
        assert text
        assert "Karim" not in text


def test_not_covered_uses_the_general_row() -> None:
    assert words_for("detector_failed", "not_covered", {"code": "x"}) == words_for(
        "detector_failed", None, {"code": "x"}
    )


def test_detector_error_words_key_names_the_reason() -> None:
    assert words_key(DetectorError({"reason": "model_missing"})) == (
        "detector_failed",
        "model_missing",
    )
