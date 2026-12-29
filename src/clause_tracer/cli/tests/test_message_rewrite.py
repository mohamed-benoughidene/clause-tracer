"""The AI rewrite of the message, checked and saved (S11-M4-T6)."""

import json
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

import clause_tracer.ingest
import clause_tracer.outputs
from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli.message_items import message_items
from clause_tracer.cli.message_rewrite import (
    MessageNotAllowed,
    MessageNotRewritten,
    MessageRewriteFailed,
    MessageRewritten,
    rewrite_message_with_ai,
)
from clause_tracer.cli.message_state import labels_changed
from clause_tracer.cli.rewrite_gate import GateNeedsConfirmation
from clause_tracer.cli.runner import RunDeps
from clause_tracer.cli.tests.steps_for_tests import make_deps, make_row, never_cancelled
from clause_tracer.core import (
    Clause,
    ClauseId,
    FakePiiDetector,
    InMemoryReviewStore,
    Level,
    NewClause,
    PiiDetector,
    PiiSource,
    PiiSuggestion,
    PlaceholderEntity,
    PlaceholderKind,
    PositionId,
    PositionType,
    ReviewId,
    Span,
    Suggestion,
    SuggestionFlag,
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
    MessageTemplates,
    build_message,
    default_ticked,
    item_key,
    load_message_templates,
)
from clause_tracer.privacy import anonymise

SAMPLE = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
TEMPLATES = Path(clause_tracer.outputs.__file__).parent / "templates" / "message.toml"
REVIEW = ReviewId("r1")
P = PositionId("p")
W = PositionId("w")
NOW = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
TO = "Dana Smith"
FROM = "Alex Jones"
SUGGESTION = "Payment is due within 30 days."


def _clauses() -> tuple[Clause, ...]:
    return split_clauses(read_pasted_text(SAMPLE.read_text(encoding="utf-8")))


def _templates() -> MessageTemplates:
    return load_message_templates(TEMPLATES)


def _outputs() -> dict[str, object]:
    document = read_pasted_text(SAMPLE.read_text(encoding="utf-8"))
    return {
        "read": document,
        "split": tuple(split_clauses(document)),
        "anonymise": anonymise(document, ()),
    }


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


def _suggestion(state: SuggestionState = SuggestionState.CHECKED) -> Suggestion:
    flags = (SuggestionFlag.SCAN_FAILED,) if state is SuggestionState.UNSURE else ()
    return Suggestion(
        review_id=REVIEW,
        clause_id=ClauseId("2.1"),
        schema_version=1,
        instruction=None,
        after=Wording(text="2.1 Payment is due\nwithin 30 days.\n", written_by=WrittenBy.AI),
        affected=(P,),
        levels=(),
        state=state,
        flags=flags,
        changed_at=NOW,
    )


def _items(
    label_items: list[AskItem],
    suggestions: list[Suggestion],
    new_clauses: list[NewClause] | None = None,
) -> tuple[AskItem, ...]:
    return message_items(
        label_items=label_items,
        suggestions=suggestions,
        clauses=_clauses(),
        text_of=lambda t: t,
        new_clauses=new_clauses or (),
    )


def _template(
    label_items: list[AskItem] | None = None,
    suggestions: list[Suggestion] | None = None,
    ticked: frozenset[str] | None = None,
    tone: Tone = Tone.FORMAL,
    new_clauses: list[NewClause] | None = None,
) -> str:
    items = _items(
        label_items if label_items is not None else [_number_item(), _words_item()],
        suggestions if suggestions is not None else [_suggestion()],
        new_clauses,
    )
    chosen = default_ticked(items) if ticked is None else ticked
    return build_message(
        MessageInput(
            items=items,
            ticked=chosen,
            tone=tone,
            contract_name="development agreement",
        ),
        _templates(),
    ).text


def _reworded(text: str) -> str:
    blocks = text.split("\n\n")
    blocks[0] = "Good morning [TO],"
    return "\n\n".join(blocks)


def _reply(text: str) -> str:
    return json.dumps({"message": text})


def _good() -> str:
    return _reply(_reworded(_template()))


def _changed_number() -> str:
    return _reply(_template().replace("30 days or less", "45 days or less"))


def _store() -> InMemoryReviewStore:
    store = InMemoryReviewStore()
    store.create_review(make_row("r1"))
    return store


def _rewrite(
    *,
    ai: ScriptedAi | None = None,
    store: InMemoryReviewStore | None = None,
    detector: PiiDetector | None = None,
    label_items: list[AskItem] | None = None,
    suggestions: list[Suggestion] | None = None,
    ticked: frozenset[str] | None = None,
    tone: Tone = Tone.FORMAL,
    new_clauses: list[NewClause] | None = None,
    deps: RunDeps | None = None,
) -> tuple[
    MessageRewritten | MessageNotAllowed | MessageRewriteFailed | GateNeedsConfirmation,
    ScriptedAi,
    InMemoryReviewStore,
]:
    store = store or _store()
    ai = ai or ScriptedAi({"message_rewrite": []})
    result = rewrite_message_with_ai(
        review_id=REVIEW,
        label_items=label_items if label_items is not None else [_number_item(), _words_item()],
        suggestions=suggestions if suggestions is not None else [_suggestion()],
        new_clauses=new_clauses or (),
        ticked=ticked,
        tone=tone,
        to_name=TO,
        from_name=FROM,
        contract_name="development agreement",
        templates=_templates(),
        outputs=_outputs(),
        parties=(),
        deps=deps or make_deps(store, ai_client=ai),
        detector=detector or FakePiiDetector({}),
        cancel=never_cancelled,
    )
    return result, ai, store


def _request_texts(ai: ScriptedAi) -> list[str]:
    return [message.text for request in ai.requests for message in request.messages]


def test_a_good_rewrite_is_saved() -> None:
    result, _ai, store = _rewrite(ai=ScriptedAi({"message_rewrite": [_good()]}))
    assert isinstance(result, MessageRewritten)
    assert store.load_message_state(REVIEW) == result.state
    assert result.state.text.written_by is WrittenBy.AI
    assert result.state.original is not None
    assert result.state.original.written_by is WrittenBy.CODE
    assert TO in result.state.text.text
    assert FROM in result.state.text.text
    assert TO in result.state.original.text
    assert FROM in result.state.original.text
    assert "[TO]" not in result.state.text.text
    assert "[TO]" not in result.state.original.text


def test_the_before_is_the_code_message() -> None:
    result, _ai, _store = _rewrite(ai=ScriptedAi({"message_rewrite": [_good()]}))
    assert isinstance(result, MessageRewritten)
    assert result.state.original is not None
    assert result.before == result.state.original.text


def test_the_suggestion_wording_is_in_the_saved_text() -> None:
    result, _ai, _store = _rewrite(ai=ScriptedAi({"message_rewrite": [_good()]}))
    assert isinstance(result, MessageRewritten)
    assert SUGGESTION in result.state.text.text


def test_asking_again_after_a_failure_asks_the_ai_again() -> None:
    # A regenerate is a new request of the user, so the AI is asked again (S12D-M4-T5).
    ai = ScriptedAi({"message_rewrite": [_changed_number()] * 4})
    store = _store()
    deps = make_deps(store, ai_client=ai)
    first, first_ai, first_store = _rewrite(ai=ai, store=store, deps=deps)
    second, second_ai, second_store = _rewrite(ai=ai, store=store, deps=deps)
    assert isinstance(first, MessageRewriteFailed)
    assert isinstance(second, MessageRewriteFailed)
    assert first_ai is second_ai is ai
    assert first_store is second_store is store
    assert len(ai.requests) == 4


def test_asking_again_after_a_success_asks_the_ai_again() -> None:
    ai = ScriptedAi({"message_rewrite": [_good(), _good()]})
    store = _store()
    deps = make_deps(store, ai_client=ai)
    first, first_ai, first_store = _rewrite(ai=ai, store=store, deps=deps)
    second, second_ai, second_store = _rewrite(ai=ai, store=store, deps=deps)
    assert isinstance(first, MessageRewritten)
    assert isinstance(second, MessageRewritten)
    assert first.after == second.after
    assert first_ai is second_ai is ai
    assert first_store is second_store is store
    assert len(ai.requests) == 2


def test_a_failed_rewrite_saves_nothing() -> None:
    result, ai, store = _rewrite(
        ai=ScriptedAi({"message_rewrite": [_changed_number(), _changed_number()]})
    )
    assert isinstance(result, MessageRewriteFailed)
    assert "number_not_allowed" in tuple(finding.value for finding in result.refused.findings)
    assert store.load_message_state(REVIEW) is None
    assert len(ai.requests) == 2


def test_an_unreadable_reply_then_a_good_one() -> None:
    result, _ai, _store = _rewrite(ai=ScriptedAi({"message_rewrite": ["nope", _good()]}))
    assert isinstance(result, MessageRewritten)


def test_nothing_to_ask() -> None:
    result, ai, _store = _rewrite(
        label_items=[replace(_number_item(), level=Level.PREFERRED)], suggestions=[]
    )
    assert result == MessageNotAllowed(reason=MessageNotRewritten.NOTHING_TO_ASK)
    assert ai.requests == []


def test_a_new_personal_item_in_the_message_stops_the_rewrite() -> None:
    template_text = _template(tone=Tone.FRIENDLY)
    item = PiiSuggestion(
        span=Span(start=4, end=6), kind=PlaceholderKind.PERSON, source=PiiSource.NER
    )
    result, ai, store = _rewrite(
        detector=FakePiiDetector({template_text: (item,)}), tone=Tone.FRIENDLY
    )
    assert result == GateNeedsConfirmation(items=(item,), texts=(template_text[4:6],))
    assert ai.requests == []
    assert store.load_message_state(REVIEW) is None


def test_an_unticked_item_is_left_out() -> None:
    items = _items([_number_item(), _words_item()], [_suggestion()])
    ticked = frozenset({item_key(items[0])})
    reply = _reply(_template(ticked=ticked))
    _result, ai, _store = _rewrite(ai=ScriptedAi({"message_rewrite": [reply]}), ticked=ticked)
    assert all("At most the fees paid" not in text for text in _request_texts(ai))


def test_an_unsure_suggestion_is_not_in_the_request() -> None:
    unsure = _suggestion(SuggestionState.UNSURE)
    reply = _reply(_template(suggestions=[unsure]))
    _result, ai, _store = _rewrite(
        ai=ScriptedAi({"message_rewrite": [reply]}), suggestions=[unsure]
    )
    assert all(SUGGESTION not in text for text in _request_texts(ai))


def _with_exclamation() -> str:
    # The "?" becomes "?!", so one mark is added and no sentence is.
    text = _reworded(_template()).replace("?", "?!", 1)
    assert text.count("!") == 1
    return _reply(text)


def test_an_exclamation_mark_is_refused_and_the_retry_names_it() -> None:
    result, ai, _store = _rewrite(
        ai=ScriptedAi({"message_rewrite": [_with_exclamation(), _good()]})
    )
    assert isinstance(result, MessageRewritten)
    assert len(ai.requests) == 2
    assert "exclamation mark" in _request_texts(ai)[-1]


def test_the_request_step_is_message_rewrite() -> None:
    _result, ai, _store = _rewrite(ai=ScriptedAi({"message_rewrite": [_good()]}))
    assert ai.requests
    assert all(request.step == "message_rewrite" for request in ai.requests)


def test_names_are_not_sent() -> None:
    _result, ai, _store = _rewrite(ai=ScriptedAi({"message_rewrite": [_good()]}))
    texts = _request_texts(ai)
    assert texts
    assert all("Dana" not in text and "Alex" not in text for text in texts)


def test_a_rewrite_with_save_off_returns_the_state_and_saves_nothing() -> None:
    store = _store()
    ai = ScriptedAi({"message_rewrite": [_good()]})
    result = rewrite_message_with_ai(
        review_id=REVIEW,
        label_items=[_number_item(), _words_item()],
        suggestions=[_suggestion()],
        ticked=None,
        tone=Tone.FORMAL,
        to_name=TO,
        from_name=FROM,
        contract_name="development agreement",
        templates=_templates(),
        outputs=_outputs(),
        parties=(),
        deps=make_deps(store, ai_client=ai),
        detector=FakePiiDetector({}),
        cancel=never_cancelled,
        save=False,
    )
    assert isinstance(result, MessageRewritten)
    assert result.state.text.written_by is WrittenBy.AI
    assert store.load_message_state(REVIEW) is None


NEW_WORDING = "Payment is due within 45 days."


def _missing_item() -> AskItem:
    return replace(_number_item(), kind=AskKind.MISSING, level=Level.UNSURE)


def _checked_new_clause() -> NewClause:
    return NewClause(
        review_id=REVIEW,
        position_id=P,
        schema_version=1,
        instruction=None,
        after=Wording(text=NEW_WORDING, written_by=WrittenBy.AI),
        level=Level.ACCEPTABLE,
        state=SuggestionState.CHECKED,
        flags=(),
        changed_at=NOW,
    )


def test_a_checked_new_clause_is_a_line_of_the_request_and_the_result() -> None:
    # The line of a checked new clause is not lost (S12D-M4-T5, point 5).
    clause = _checked_new_clause()
    labels = [_missing_item(), _words_item()]
    reply = _reply(_reworded(_template(label_items=labels, suggestions=[], new_clauses=[clause])))
    result, ai, _store = _rewrite(
        ai=ScriptedAi({"message_rewrite": [reply]}),
        label_items=labels,
        suggestions=[],
        new_clauses=[clause],
    )
    assert isinstance(result, MessageRewritten)
    assert any(NEW_WORDING in text for text in _request_texts(ai))
    assert NEW_WORDING in result.state.text.text


def test_a_checked_new_clause_wording_must_survive_the_check() -> None:
    clause = _checked_new_clause()
    labels = [_missing_item(), _words_item()]
    reply = _reply(_reworded(_template(label_items=labels, suggestions=[])))
    result, _ai, _store = _rewrite(
        ai=ScriptedAi({"message_rewrite": [reply, reply]}),
        label_items=labels,
        suggestions=[],
        new_clauses=[clause],
    )
    assert isinstance(result, MessageRewriteFailed)


LINES_NOTE = "Keep every line of the message on its own line."


def _joined() -> str:
    return _reply(" ".join(_reworded(_template()).split()))


def test_a_reply_that_joins_the_lines_is_asked_again_with_a_note() -> None:
    result, ai, _store = _rewrite(ai=ScriptedAi({"message_rewrite": [_joined(), _good()]}))
    assert isinstance(result, MessageRewritten)
    assert len(ai.requests) == 2
    assert LINES_NOTE in _request_texts(ai)[-1]


def test_a_reply_that_still_joins_the_lines_is_accepted_on_the_last_try() -> None:
    result, ai, _store = _rewrite(ai=ScriptedAi({"message_rewrite": [_joined(), _joined()]}))
    assert isinstance(result, MessageRewritten)
    assert len(ai.requests) == 2


def test_the_message_prompt_asks_for_the_lines() -> None:
    result, ai, _store = _rewrite(ai=ScriptedAi({"message_rewrite": [_good()]}))
    assert isinstance(result, MessageRewritten)
    assert {request.prompt_id for request in ai.requests} == {"message_rewrite_v3"}
    assert any(
        "Write no exclamation mark" in message.text
        for request in ai.requests
        for message in request.messages
    )


def test_a_joined_reply_that_passed_is_kept_when_the_second_try_fails() -> None:
    # The first reply passed every check; the second one fails, so the first is the result.
    replies = {"message_rewrite": [_joined(), _changed_number()]}
    result, ai, _store = _rewrite(ai=ScriptedAi(replies))
    assert isinstance(result, MessageRewritten)
    assert len(ai.requests) == 2


def test_the_saved_message_is_not_stale_when_a_line_holds_a_known_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The window compares the digest with the stored wording, which keeps its placeholders."""

    document = read_pasted_text(SAMPLE.read_text(encoding="utf-8"))
    start = document.text.index("Brightline Studio Ltd")
    name = PlaceholderEntity(
        id="company-1",
        kind=PlaceholderKind.COMPANY,
        number=1,
        spans=(Span(start=start, end=start + len("Brightline Studio Ltd")),),
    )
    outputs = {**_outputs(), "anonymise": anonymise(document, (name,))}
    monkeypatch.setattr(sys.modules[__name__], "_outputs", lambda: outputs)
    wording = Wording(text="2.1 ⟦Company 1⟧ pays within 30 days.\n", written_by=WrittenBy.AI)
    suggestions = [replace(_suggestion(), after=wording)]
    reply = _reply(_reworded(_template(suggestions=suggestions)))
    result, _ai, _store = _rewrite(
        ai=ScriptedAi({"message_rewrite": [reply]}), suggestions=suggestions
    )
    assert isinstance(result, MessageRewritten)
    assert "Brightline Studio Ltd pays within 30 days." in result.state.text.text
    assert not labels_changed(result.state, _items([_number_item(), _words_item()], suggestions))
