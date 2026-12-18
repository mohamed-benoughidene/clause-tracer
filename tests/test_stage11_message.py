"""A message rewrite keeps the real names out of the AI (S11-M4-T6)."""

import json
from datetime import UTC, datetime
from pathlib import Path

import clause_tracer.ingest
import clause_tracer.outputs
from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli.message_items import message_items
from clause_tracer.cli.message_rewrite import MessageRewritten, rewrite_message_with_ai
from clause_tracer.cli.tests.steps_for_tests import make_deps, make_row, never_cancelled
from clause_tracer.core import (
    ClauseId,
    FakePiiDetector,
    InMemoryReviewStore,
    Level,
    PlaceholderEntity,
    PlaceholderKind,
    PositionId,
    PositionType,
    ReviewId,
    Span,
    Suggestion,
    SuggestionState,
    Tone,
    Wording,
    WrittenBy,
)
from clause_tracer.ingest import read_pasted_text, split_clauses
from clause_tracer.outputs import (
    AskItem,
    AskKind,
    MessageInput,
    build_message,
    default_ticked,
    load_message_templates,
)
from clause_tracer.privacy import anonymise

SAMPLE = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
TEMPLATES = Path(clause_tracer.outputs.__file__).parent / "templates" / "message.toml"
REVIEW = ReviewId("r1")
P = PositionId("p")
W = PositionId("w")
NAME = "Brightline Studio"
NOW = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)


def _number_item() -> AskItem:
    return AskItem(
        position_id=P,
        topic="Payment terms",
        clause_number="2.1",
        level=Level.WALK_AWAY,
        position_type=PositionType.NUMBER,
        preferred_text="30 days or less",
        kind=AskKind.LABEL,
    )


def _words_item() -> AskItem:
    return AskItem(
        position_id=W,
        topic="Liability",
        clause_number="5.4",
        level=Level.WALK_AWAY,
        position_type=PositionType.WORDS,
        preferred_text="At most the fees paid",
        kind=AskKind.LABEL,
    )


def _setup() -> tuple[dict[str, object], Suggestion]:
    text = SAMPLE.read_text(encoding="utf-8")
    document = read_pasted_text(text)
    start = text.index(NAME)
    placeholder = anonymise(
        document,
        (
            PlaceholderEntity(
                id="e1",
                kind=PlaceholderKind.COMPANY,
                number=1,
                spans=(Span(start=start, end=start + len(NAME)),),
            ),
        ),
    )
    outputs: dict[str, object] = {
        "read": document,
        "split": tuple(split_clauses(document)),
        "anonymise": placeholder,
    }
    suggestion = Suggestion(
        review_id=REVIEW,
        clause_id=ClauseId("2.1"),
        schema_version=1,
        instruction=None,
        after=Wording(text="2.1 ⟦Company 1⟧ is paid within 30 days.\n", written_by=WrittenBy.AI),
        affected=(P,),
        levels=(),
        state=SuggestionState.CHECKED,
        flags=(),
        changed_at=NOW,
    )
    return outputs, suggestion


def test_no_real_name_reaches_the_ai() -> None:
    outputs, suggestion = _setup()
    templates = load_message_templates(TEMPLATES)
    label_items = [_number_item(), _words_item()]
    clauses = outputs["split"]
    assert isinstance(clauses, tuple)
    hidden = message_items(
        label_items=label_items,
        suggestions=[suggestion],
        clauses=clauses,
        text_of=lambda text: text,
    )
    template = build_message(
        MessageInput(
            items=hidden,
            ticked=default_ticked(hidden),
            tone=Tone.FRIENDLY,
            contract_name="development agreement",
        ),
        templates,
    )
    blocks = template.text.split("\n\n")
    blocks[0] = "Good morning [TO],"
    reply = json.dumps({"message": "\n\n".join(blocks)})

    store = InMemoryReviewStore()
    store.create_review(make_row("r1"))
    ai = ScriptedAi({"message_rewrite": [reply]})
    result = rewrite_message_with_ai(
        review_id=REVIEW,
        label_items=label_items,
        suggestions=[suggestion],
        ticked=None,
        tone=Tone.FRIENDLY,
        to_name="Dana Smith",
        from_name="Alex Jones",
        contract_name="development agreement",
        templates=templates,
        outputs=outputs,
        parties=(),
        deps=make_deps(store, ai_client=ai),
        detector=FakePiiDetector({}),
        cancel=never_cancelled,
    )

    assert isinstance(result, MessageRewritten)
    texts = [message.text for request in ai.requests for message in request.messages]
    assert texts
    assert all(NAME not in text for text in texts)
    assert any("⟦Company 1⟧" in text for text in texts)
    assert "Brightline Studio is paid within 30 days." in result.state.text.text
