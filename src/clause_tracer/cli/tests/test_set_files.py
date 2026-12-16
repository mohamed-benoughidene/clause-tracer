"""The files of a run folder (S10-M2-T3)."""

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from clause_tracer.cli.set_files import (
    CallRecord,
    RunRecord,
    check_redaction,
    leaked_requests,
    load_parties,
    load_planted,
    read_record,
    redaction_kind,
    write_record,
)
from clause_tracer.core import (
    AiRecord,
    AiReply,
    AiRequest,
    CallInputs,
    CheckedValue,
    Clause,
    ClauseId,
    ClauseTypes,
    Document,
    Evidence,
    ExtractionOutcome,
    FileKind,
    JudgedLevel,
    JudgeOutcome,
    Level,
    MatchFound,
    MatchOutcome,
    NotCoveredClause,
    PanelPart,
    PanelText,
    PositionId,
    PositionMatch,
    PositionPanel,
    PrivacyMode,
    PromptMessage,
    RecordId,
    ReviewId,
    SourceFile,
    Span,
    ToolLabel,
    Usage,
    WrittenBy,
)

NOW = datetime(2026, 12, 13, tzinfo=UTC)
REVIEW = ReviewId("review-1")
ANNE = "Ann Smith"


def _document() -> Document:
    return Document(
        schema_version=1,
        source=SourceFile(name="sample.md", kind=FileKind.MARKDOWN, sha256="0" * 64, size=3),
        text="Pay in 30 days.",
        char_map=(),
        glyphs=(),
        pages=(),
        furniture=(),
        hidden=(),
        undecodable=(),
        tracked_changes=(),
        warnings=(),
    )


def _clause() -> Clause:
    return Clause(
        id=ClauseId("c1"),
        number="1",
        heading="Payment",
        level=0,
        parent_id=None,
        span=Span(start=0, end=15),
        numbering_source="manual",
        sentences=(),
    )


def _record(*, call_texts: tuple[str | None, ...] = (None,)) -> RunRecord:
    evidence = Evidence(
        clause_id=ClauseId("c1"), sentence_ids=(), quote=Span(start=0, end=3), placed=True
    )
    value = CheckedValue(
        position_id=PositionId("1"),
        clause_id=ClauseId("c1"),
        evidence=None,
        raw_value=None,
        number=None,
        range_high=None,
        unit_as_written=None,
        start_point_as_written=None,
        answer=None,
        condition=None,
        vague=False,
        amount=None,
        total=None,
        reasons=(),
    )
    calls = tuple(
        CallRecord(
            step="match_position",
            call_key=str(number),
            attempt=1,
            request_sha256="a" * 64,
            private=True,
            text=text,
            provider="recorded",
            input_tokens=10,
            cached_input_tokens=0,
            output_tokens=5,
            cost_usd=Decimal("0.0012"),
            error_code=None,
        )
        for number, text in enumerate(call_texts, start=1)
    )
    return RunRecord(
        contract_id="sample",
        review_id=REVIEW,
        done=True,
        model="anthropic/claude-haiku-5.5",
        reasoning="none",
        batch_size=15,
        match_only=False,
        text_sha256="b" * 64,
        document=_document(),
        clauses=(_clause(),),
        matches=MatchOutcome(
            matches=(
                PositionMatch(
                    position_id=PositionId("1"),
                    result=MatchFound(position_id=PositionId("1"), clause_ids=(ClauseId("c1"),)),
                ),
            ),
            governing_law=(),
            dropped_ids=0,
        ),
        extraction=ExtractionOutcome(
            values=(value,),
            failed_positions=(),
            dropped_ids=0,
            governing_laws=(),
            unconfirmed_law_clauses=(),
        ),
        judged=JudgeOutcome(
            judged=(
                JudgedLevel(
                    position_id=PositionId("1"),
                    clause_id=ClauseId("c1"),
                    evidence=None,
                    level=Level.PREFERRED,
                ),
            ),
            failed_positions=(),
            dropped_ids=0,
        ),
        labels=(
            ToolLabel(
                position_id=PositionId("1"),
                level=Level.PREFERRED,
                reasons=(),
                evidence=(evidence,),
                written_by=WrittenBy.CODE,
            ),
        ),
        panels=(
            PositionPanel(
                position_id=PositionId("1"),
                parts=(
                    PanelText(
                        part=PanelPart.LEAD, text="Pay in 30 days.", written_by=WrittenBy.CODE
                    ),
                ),
            ),
        ),
        types=ClauseTypes(
            items=(NotCoveredClause(clause_id=ClauseId("c1"), clause_type="Other"),),
            dropped_ids=0,
        ),
        calls=calls,
        leaked_requests=(),
    )


PARTIES = """
your_name = "Brightline Studio Ltd"
your_address = "1 Market Street, Leeds"

[[other]]
name = "Acme Ltd"
address = "2 High Street, Leeds"

[[other]]
name = "Karim Benali"
"""

PLANTED = """
[[planted]]
contract = "sample"
position = "3"

[[planted]]
contract = "other"
position = "1"
"""


def test_parties_put_your_party_first() -> None:
    parties = load_parties(PARTIES)
    assert [party.name for party in parties] == [
        "Brightline Studio Ltd",
        "Acme Ltd",
        "Karim Benali",
    ]
    assert [party.address for party in parties] == [
        "1 Market Street, Leeds",
        "2 High Street, Leeds",
        None,
    ]
    assert [party.yours for party in parties] == [True, False, False]


@pytest.mark.parametrize(
    "data",
    [
        "your_name = ",
        'your_name = "Ann"\nphone = "0123"',
        'your_name = ""',
        'your_name = "Ann"\n[[other]]\nname = ""',
        'your_name = "Ann"\n[[other]]\nname = "Bo"\nphone = "0123"',
    ],
)
def test_bad_parties_file(data: str) -> None:
    with pytest.raises(ValueError) as caught:
        load_parties(data)
    assert str(caught.value) == "bad parties file"


def test_planted_pairs() -> None:
    pairs = load_planted(PLANTED)
    assert pairs == (("sample", PositionId("3")), ("other", PositionId("1")))


@pytest.mark.parametrize(
    "data",
    ["[[planted]]\ncontract = ", '[[planted]]\ncontract = "a"', "[[planted]]\nposition = '1'"],
)
def test_bad_planted_file(data: str) -> None:
    with pytest.raises(ValueError) as caught:
        load_planted(data)
    assert str(caught.value) == "bad planted file"


def test_record_round_trips(tmp_path: Path) -> None:
    record = _record()
    path = tmp_path / "sample.json"
    write_record(path, record)
    assert not (tmp_path / "sample.json.tmp").exists()
    assert read_record(path) == record


def test_redaction_cases(tmp_path: Path) -> None:
    cases = (
        (f"the key sk-or-v1-canary {ANNE}", "key"),
        ("Authorization: Bearer " + ANNE, "header"),
        (f"paid to {ANNE}", "party"),
    )
    for text, kind in cases:
        assert redaction_kind(text, [ANNE]) == kind
        with pytest.raises(ValueError) as caught:
            check_redaction(_record(call_texts=(text,)), [ANNE])
        assert str(caught.value) == f"redaction: {kind}"
        assert ANNE not in str(caught.value)
    clean = _record(call_texts=("Position: Payment terms",))
    assert redaction_kind("Position: Payment terms", [ANNE]) is None
    check_redaction(clean, [ANNE])


def _ai_record(text: str, *, sha: str) -> AiRecord:
    request = AiRequest(
        step="match_position",
        prompt_id="p",
        prompt_version=1,
        inputs=CallInputs(call_key="1"),
        messages=(PromptMessage(role="user", text=text),),
        schema_id="s",
        json_schema={"type": "object"},
        model="m",
        privacy_mode=PrivacyMode.ON,
        max_tokens=10,
    )
    return AiRecord(
        record_id=RecordId(sha),
        schema_version=1,
        review_id=REVIEW,
        step="match_position",
        attempt=1,
        request_sha256=sha,
        request=request,
        reply=AiReply(
            raw_body=b"{}",
            text="{}",
            model_used="m",
            provider_used="p",
            usage=Usage(
                input_tokens=0, cached_input_tokens=0, output_tokens=0, cost_usd=Decimal(0)
            ),
            generation_id="g",
        ),
        error_code=None,
        started_at=NOW,
        finished_at=NOW,
    )


def test_leaked_requests_finds_a_name_without_case() -> None:
    records = (
        _ai_record("Pay ann smith on Friday.", sha="1" * 64),
        _ai_record("Position: Payment terms", sha="2" * 64),
    )
    assert leaked_requests(records, [ANNE]) == ("1" * 64,)


def test_name_inside_a_word_is_not_a_leak() -> None:
    assert leaked_requests((_ai_record("The annual fee is due.", sha="1" * 64),), ["Ann"]) == ()
    assert redaction_kind("The annual fee is due.", ["Ann"]) is None
