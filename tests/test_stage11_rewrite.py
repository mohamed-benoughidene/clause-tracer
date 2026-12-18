"""The rewrite keeps names out of the AI and leaves the document alone (S11-M3-T6)."""

from decimal import Decimal
from pathlib import Path

import clause_tracer.ingest
from clause_tracer.adapters.storage.codec import encode
from clause_tracer.checking.sent_text import build_sent_text
from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli.rewrite import rewrite_with_ai
from clause_tracer.cli.tests.steps_for_tests import make_deps, make_row, never_cancelled
from clause_tracer.core import (
    ClauseId,
    DerivedRecord,
    Direction,
    Document,
    FakePiiDetector,
    InMemoryReviewStore,
    Level,
    MatchFound,
    MatchOutcome,
    NumberRule,
    Playbook,
    PlaybookId,
    Position,
    PositionId,
    PositionMatch,
    PositionType,
    RecordId,
    ReviewId,
    SentTextRecord,
    Unit,
)
from clause_tracer.ingest import read_pasted_text, split_clauses
from clause_tracer.links import map_links
from clause_tracer.privacy import PrivacyInput, anonymise, find_personal_data, group_entities

SAMPLE = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
REVIEW = ReviewId("r1")
P = PositionId("p")
GOOD = '{"edits":[{"old":"60 days","new":"30 days"}]}'
EXTRACT = (
    '{"values":[{"clause_id":"5.4","sentence_ids":["5.4.s1"],"quote":"within 30 days",'
    '"raw_value":"30 days","unit_as_written":null,"start_point_as_written":null,'
    '"answer":null,"condition_quote":null,"vague":false,"amount_text":null,'
    '"total_text":null}]}'
)
PLANTED_NAMES = ("Brightline Studio", "Karim Benali")


def _position() -> Position:
    return Position(
        id=P,
        topic="Payment terms",
        type=PositionType.NUMBER,
        rule=NumberRule(
            unit=Unit.DAYS,
            direction=Direction.LOWER_IS_BETTER,
            preferred_limit=Decimal(30),
            acceptable_limit=Decimal(45),
        ),
        missing_level=Level.UNSURE,
        why_note=None,
    )


def _playbook() -> Playbook:
    return Playbook(
        id=PlaybookId("pb-1"),
        schema_version=1,
        name="Rewrite",
        side="service provider",
        customer_id=None,
        positions=(_position(),),
        starter=False,
    )


def _outputs() -> tuple[dict[str, object], Document]:
    document = read_pasted_text(SAMPLE.read_text(encoding="utf-8"))
    clauses = split_clauses(document)
    link_map = map_links(document, clauses)
    findings = find_personal_data(
        PrivacyInput(document=document, clauses=clauses, parties=(), terms=link_map.terms),
        FakePiiDetector({}),
        frozenset(),
    )
    placeholder = anonymise(document, group_entities(document, findings))
    sent = build_sent_text(placeholder, document.hidden, document.furniture)
    outputs: dict[str, object] = {
        "read": document,
        "split": clauses,
        "links": link_map,
        "anonymise": placeholder,
        "sent_text": SentTextRecord(
            text=sent.text,
            to_placeholder=sent.to_placeholder,
            to_placeholder_end=sent.to_placeholder_end,
        ),
    }
    return outputs, document


def _matches() -> MatchOutcome:
    return MatchOutcome(
        matches=(
            PositionMatch(
                position_id=P,
                result=MatchFound(position_id=P, clause_ids=(ClauseId("5.4"),)),
            ),
        ),
        governing_law=(),
        dropped_ids=0,
    )


def _store() -> InMemoryReviewStore:
    store = InMemoryReviewStore()
    store.create_review(make_row(REVIEW))
    return store


def test_no_real_name_reaches_the_ai() -> None:
    outputs, _read = _outputs()
    ai = ScriptedAi({"rewrite": [GOOD], "extract": [EXTRACT]})
    rewrite_with_ai(
        review_id=REVIEW,
        clause_id=ClauseId("5.4"),
        instruction="Make it better for Brightline Studio Ltd.",
        outputs=outputs,
        playbook=_playbook(),
        matches=_matches(),
        levels={P: Level.ACCEPTABLE},
        parties=(),
        deps=make_deps(_store(), ai_client=ai),
        detector=FakePiiDetector({}),
        cancel=never_cancelled,
    )
    assert ai.requests
    sent = [message.text for request in ai.requests for message in request.messages]
    bad = [(name, text) for text in sent for name in PLANTED_NAMES if name in text]
    assert not bad, bad


def test_the_document_is_unchanged() -> None:
    outputs, document = _outputs()
    store = _store()
    store.save_derived(
        DerivedRecord(
            record_id=RecordId("d1"),
            schema_version=1,
            review_id=REVIEW,
            step="read",
            step_version=1,
            cache_key="k1",
            output=encode(document),
            finished_at=make_row(REVIEW).created_at,
        )
    )
    before = store.load_latest_derived(REVIEW, "read")
    assert before is not None
    rewrite_with_ai(
        review_id=REVIEW,
        clause_id=ClauseId("5.4"),
        instruction=None,
        outputs=outputs,
        playbook=_playbook(),
        matches=_matches(),
        levels={P: Level.ACCEPTABLE},
        parties=(),
        deps=make_deps(store, ai_client=ScriptedAi({"rewrite": [GOOD], "extract": [EXTRACT]})),
        detector=FakePiiDetector({}),
        cancel=never_cancelled,
    )
    after = store.load_latest_derived(REVIEW, "read")
    assert after is not None
    assert after.output == before.output
