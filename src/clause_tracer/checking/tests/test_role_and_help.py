"""The role line and the help line of the extract and judge prompts (S10B-M2-T2).

The role text and the help text reach the AI only in the user part. A side
that is not the starter's never gets the role text. The side and the help
text go through the known-name callable.
"""

import hashlib
import json
from collections.abc import Callable, Mapping
from decimal import Decimal

from clause_tracer.checking.extraction import EXTRACT_PROMPT_HASH, extract_values
from clause_tracer.checking.judging import JUDGE_PROMPT_HASH, judge_positions
from clause_tracer.checking.matching import ClauseText
from clause_tracer.checking.prompt_rules import PARTY_SENTENCE, ROLE_TEXT, help_line, user_line
from clause_tracer.checking.prompts import load_prompt
from clause_tracer.checking.requests import CallSettings
from clause_tracer.checking.sent_text import SentText
from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.checking.tests.support import one_clause_document
from clause_tracer.core import (
    AiRequest,
    Clause,
    ClauseId,
    Direction,
    Level,
    MatchFound,
    MatchOutcome,
    NumberRule,
    Position,
    PositionId,
    PositionMatch,
    PositionType,
    PrivacyMode,
    Span,
    Unit,
    WordsRule,
)

TEXT = "Payment is due within 30 days."
HELP = "The number of days that the other side has to pay an invoice."
EMPTY_REPLY = json.dumps({"values": []})
EMPTY_JUDGE = json.dumps({"items": []})


def _number_position() -> Position:
    return Position(
        id=PositionId("1"),
        topic="Days until paid",
        type=PositionType.NUMBER,
        rule=NumberRule(
            unit=Unit.DAYS,
            direction=Direction.LOWER_IS_BETTER,
            preferred_limit=Decimal(15),
            acceptable_limit=Decimal(30),
        ),
        missing_level=Level.UNSURE,
        why_note=None,
    )


def _words_position() -> Position:
    return Position(
        id=PositionId("1"),
        topic="Days until paid",
        type=PositionType.WORDS,
        rule=WordsRule(
            preferred="Alice pays within 15 days",
            acceptable="Alice pays within 30 days",
            walk_away="Alice pays after 30 days",
        ),
        missing_level=Level.UNSURE,
        why_note=None,
    )


def _matches(position: Position) -> MatchOutcome:
    return MatchOutcome(
        matches=(
            PositionMatch(
                position_id=position.id,
                result=MatchFound(position_id=position.id, clause_ids=(ClauseId("c1"),)),
            ),
        ),
        governing_law=(),
        dropped_ids=0,
    )


def _sent(text: str) -> SentText:
    return SentText(
        text=text,
        to_placeholder=tuple(range(len(text))),
        to_placeholder_end=tuple(range(1, len(text) + 1)),
    )


def _clause_texts(clause: Clause) -> tuple[ClauseText, ...]:
    return (ClauseText(clause_id=clause.id, number=clause.number or "", heading="", text=TEXT),)


def _help(help_texts: Mapping[PositionId, str] | None) -> Mapping[PositionId, str]:
    return {PositionId("1"): HELP} if help_texts is None else help_texts


def _identity(value: str) -> str:
    return value


def _identity_span(span: Span) -> Span:
    return span


def _cancel() -> bool:
    return False


def _extract_requests(
    *,
    side: str = "service provider",
    hide_names: Callable[[str], str] = _identity,
    help_texts: Mapping[PositionId, str] | None = None,
) -> list[AiRequest]:
    position = _number_position()
    document, clause = one_clause_document(TEXT)
    ai = ScriptedAi({"extract": [EMPTY_REPLY]})
    extract_values(
        positions=(position,),
        matches=_matches(position),
        clause_texts=_clause_texts(clause),
        clause_records=(clause,),
        sent=_sent(TEXT),
        sentence_spans={clause.sentences[0].id: Span(start=0, end=len(TEXT))},
        map_to_original=_identity_span,
        document=document,
        find_places=lambda _text: (),
        hide_names=hide_names,
        word_lists={},
        side=side,
        help_texts=_help(help_texts),
        ai=ai,
        settings=CallSettings(model="test-model", privacy_mode=PrivacyMode.ON),
        cancel=_cancel,
    )
    return ai.requests


def _judge_requests(
    *,
    side: str = "service provider",
    hide_names: Callable[[str], str] = _identity,
    help_texts: Mapping[PositionId, str] | None = None,
) -> list[AiRequest]:
    position = _words_position()
    document, clause = one_clause_document(TEXT)
    ai = ScriptedAi({"judge": [EMPTY_JUDGE]})
    judge_positions(
        positions=(position,),
        matches=_matches(position),
        clause_texts=_clause_texts(clause),
        clause_records=(clause,),
        sent=_sent(TEXT),
        sentence_spans={clause.sentences[0].id: Span(start=0, end=len(TEXT))},
        map_to_original=_identity_span,
        document=document,
        hide_names=hide_names,
        side=side,
        help_texts=_help(help_texts),
        ai=ai,
        settings=CallSettings(model="test-model", privacy_mode=PrivacyMode.ON),
        cancel=_cancel,
    )
    return ai.requests


def _user_text(request: AiRequest) -> str:
    return "\n".join(message.text for message in request.messages if message.role == "user")


def _every_text(request: AiRequest) -> str:
    return "\n".join(message.text for message in request.messages)


def _system_text(request: AiRequest) -> str:
    return "\n".join(message.text for message in request.messages if message.role == "system")


def test_extract_gives_the_role_and_the_help_to_a_starter_position() -> None:
    (request,) = _extract_requests()
    assert request.prompt_id == "extract_v2"
    assert ROLE_TEXT in _user_text(request)
    assert f"About this position: {HELP}" in _user_text(request)


def test_judge_gives_the_role_and_the_help_to_a_starter_position() -> None:
    (request,) = _judge_requests()
    assert request.prompt_id == "judge_v3"
    assert ROLE_TEXT in _user_text(request)
    assert f"About this position: {HELP}" in _user_text(request)


def test_the_role_is_never_in_the_system_part() -> None:
    for request in (*_extract_requests(), *_judge_requests()):
        assert ROLE_TEXT not in _system_text(request)
        assert "does the work" not in _system_text(request)


def test_another_side_never_says_the_user_does_the_work() -> None:
    for request in (*_extract_requests(side="customer"), *_judge_requests(side="customer")):
        assert "does the work" not in _every_text(request)
        assert "The user is the customer." in _user_text(request)
        assert PARTY_SENTENCE in _user_text(request)


def test_the_side_goes_through_the_known_name_callable() -> None:
    def hide(value: str) -> str:
        return value.replace("Acme Ltd", "⟦Company 1⟧")

    for request in (
        *_extract_requests(side="Acme Ltd", hide_names=hide),
        *_judge_requests(side="Acme Ltd", hide_names=hide),
    ):
        assert "Acme" not in _every_text(request)
        assert "The user is the ⟦Company 1⟧." in _user_text(request)


def test_an_empty_side_reads_as_one_party_of_the_contract() -> None:
    (request,) = _extract_requests(side="")
    assert "The user is one party of this contract." in _user_text(request)
    assert "The user is the ." not in _every_text(request)


def test_an_empty_side_in_the_judge_step_reads_as_a_party_that_checks() -> None:
    for side in ("", "   "):
        (request,) = _judge_requests(side=side)
        text = _every_text(request)
        assert "The user is the party that checks this contract. Judge each clause" in text
        assert "The user is the ." not in text
        assert "The user is the  ." not in text


def test_a_service_provider_in_other_case_gets_the_role() -> None:
    assert user_line("  Service Provider ") == ROLE_TEXT


def test_a_position_without_help_has_no_help_line() -> None:
    (request,) = _extract_requests(help_texts={})
    assert "About this position:" not in _every_text(request)


def test_the_help_line_is_empty_without_text() -> None:
    assert help_line(None) == ""
    assert help_line("") == ""
    assert help_line(HELP) == f"About this position: {HELP}"


def test_judge_keeps_the_side_sentence_right_after_the_role() -> None:
    (request,) = _judge_requests(side="customer")
    text = _user_text(request)
    role_at = text.index("The user is the customer. In a position")
    judge_at = text.index("The user is the customer. Judge each clause")
    position_at = text.index("Position: Days until paid")
    assert role_at < judge_at < position_at


def test_the_prompt_files_keep_the_old_system_text() -> None:
    extract_v1 = load_prompt("extract", 1)
    extract_v2 = load_prompt("extract", 2)
    judge_v2 = load_prompt("judge", 2)
    judge_v3 = load_prompt("judge", 3)
    assert extract_v2.system.startswith(extract_v1.system)
    assert judge_v3.system.startswith(judge_v2.system)
    assert "Read all the listed clauses together" in extract_v2.system
    assert "Read all the listed clauses together" in judge_v3.system
    assert "Meaning of the answers" in extract_v2.system
    assert "Meaning of the answers" not in judge_v3.system


def test_the_prompt_user_parts_hold_the_new_lines() -> None:
    extract_v2 = load_prompt("extract", 2)
    judge_v3 = load_prompt("judge", 3)
    assert extract_v2.user_template.startswith("{placeholder_rule}\n\n{user_line}\n\n")
    assert "Position: {topic}\n{help_line}\n\nClauses:" in extract_v2.user_template
    assert "{user_line}\n\nThe user is the {side}. Judge each clause" in judge_v3.user_template
    assert "Position: {topic}\n{help_line}\n\n{level_sentences}\nClauses:" in (
        judge_v3.user_template
    )


def test_extract_v1_and_judge_v2_stay_released() -> None:
    assert load_prompt("extract", 1).user_template.count("{placeholder_rule}") == 1
    assert "{help_line}" not in load_prompt("extract", 1).user_template
    assert "{help_line}" not in load_prompt("judge", 2).user_template


def test_the_sentence_of_another_side_is_the_neutral_sentence() -> None:
    assert user_line("customer") == f"The user is the customer. {PARTY_SENTENCE}"
    assert user_line("") == f"The user is one party of this contract. {PARTY_SENTENCE}"


def test_the_role_text_names_no_party() -> None:
    for word in ("Acme", "Ltd", "Inc", "GmbH", "Client Ltd"):
        assert word not in ROLE_TEXT


def test_a_new_prompt_version_changes_the_step_key() -> None:
    extract_v1 = load_prompt("extract", 1).sha256 + load_prompt("governing_law", 1).sha256
    judge_v2 = load_prompt("judge", 2).sha256
    assert hashlib.sha256(extract_v1.encode("ascii")).hexdigest() != EXTRACT_PROMPT_HASH
    assert hashlib.sha256(judge_v2.encode("ascii")).hexdigest() != JUDGE_PROMPT_HASH
