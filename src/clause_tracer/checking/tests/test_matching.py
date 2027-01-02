"""The match step: searches, pair check, retries and failures (S8-M4-T6)."""

import hashlib
import tomllib
from collections.abc import Callable, Mapping, Sequence

import pytest

from clause_tracer.checking.matching import MATCH_PROMPTS, ClauseText, match_positions
from clause_tracer.checking.prompts import PROMPT_FILES
from clause_tracer.checking.requests import CallSettings
from clause_tracer.checking.tests.scripted_ai import ScriptedAi, ScriptedReply
from clause_tracer.checking.word_search import WordList
from clause_tracer.core import (
    AiRequest,
    CallFailed,
    CancelCheck,
    ClauseId,
    Level,
    MatchFound,
    MatchOutcome,
    MatchUnconfirmed,
    ModelReplyInvalidError,
    NetworkUnavailableError,
    NothingFound,
    Position,
    PositionId,
    PositionType,
    PrivacyMode,
    ReviewCancelled,
    WordsRule,
    request_sha256,
)


def _never_cancelled() -> bool:
    return False


NO_CANCEL: CancelCheck = _never_cancelled


def _words_position(
    position_id: str = "1",
    *,
    topic: str = "Payment terms",
    preferred: str = "Invoices are paid in 15 days.",
    acceptable: str = "Invoices are paid in 30 days.",
    walk_away: str = "Invoices are paid in 60 days.",
) -> Position:
    return Position(
        id=PositionId(position_id),
        topic=topic,
        type=PositionType.WORDS,
        rule=WordsRule(preferred=preferred, acceptable=acceptable, walk_away=walk_away),
        missing_level=Level.UNSURE,
        why_note=None,
    )


def _clauses(*texts: str) -> tuple[ClauseText, ...]:
    return tuple(
        ClauseText(
            clause_id=ClauseId(f"c{index}"),
            number=str(index),
            heading="",
            text=text,
        )
        for index, text in enumerate(texts, start=1)
    )


def _run(
    replies: Mapping[str, Sequence[ScriptedReply]],
    *,
    positions: Sequence[Position],
    clauses: Sequence[ClauseText],
    word_lists: Mapping[PositionId, WordList] | None = None,
    hide_names: Callable[[str], str] = lambda text: text,
    cancel: CancelCheck = NO_CANCEL,
) -> tuple[MatchOutcome, ScriptedAi]:
    client = ScriptedAi(replies)
    outcome = match_positions(
        positions=positions,
        clauses=clauses,
        word_lists=word_lists or {},
        hide_names=hide_names,
        ai=client,
        settings=CallSettings(model="test-model", privacy_mode=PrivacyMode.ON),
        cancel=cancel,
    )
    return outcome, client


def _result(outcome: MatchOutcome) -> object:
    return outcome.matches[0].result


def _pair_requests(client: ScriptedAi) -> list[AiRequest]:
    return [request for request in client.requests if request.step == "match_pair"]


def test_all_searches_agree_gives_found_with_no_pair_call() -> None:
    outcome, client = _run(
        {
            "match_position": ['{"clause_ids": ["c1"]}'],
            "match_clause": [
                '{"clauses": [{"clause_id": "c1", "position_ids": ["1"], '
                '"names_governing_law": false}]}'
            ],
        },
        positions=(_words_position(),),
        clauses=_clauses("Payment is due in 30 days."),
        word_lists={PositionId("1"): WordList(words=("payment",), weak_words=())},
    )
    result = _result(outcome)
    assert isinstance(result, MatchFound)
    assert result.clause_ids == (ClauseId("c1"),)
    assert _pair_requests(client) == []


def test_only_one_search_names_a_clause_calls_the_pair_check() -> None:
    outcome, client = _run(
        {
            "match_position": ['{"clause_ids": ["c1"]}'],
            "match_clause": ['{"clauses": []}'],
            "match_pair": ['{"answer": true}'],
        },
        positions=(_words_position(),),
        clauses=_clauses("Payment is due in 30 days."),
    )
    result = _result(outcome)
    assert isinstance(result, MatchFound)
    assert result.clause_ids == (ClauseId("c1"),)
    assert len(_pair_requests(client)) == 1


def test_pair_no_then_yes_confirms() -> None:
    outcome, _ = _run(
        {
            "match_position": ['{"clause_ids": ["c1"]}'],
            "match_clause": ['{"clauses": []}'],
            "match_pair": ['{"answer": false}', '{"answer": true}'],
        },
        positions=(_words_position(),),
        clauses=_clauses("Payment is due in 30 days."),
    )
    result = _result(outcome)
    assert isinstance(result, MatchFound)
    assert result.clause_ids == (ClauseId("c1"),)


def test_pair_no_then_no_is_unconfirmed() -> None:
    outcome, client = _run(
        {
            "match_position": ['{"clause_ids": ["c1"]}'],
            "match_clause": ['{"clauses": []}'],
            "match_pair": ['{"answer": false}', '{"answer": false}'],
        },
        positions=(_words_position(),),
        clauses=_clauses("Payment is due in 30 days."),
    )
    result = _result(outcome)
    assert isinstance(result, MatchUnconfirmed)
    assert result.clauses_to_read == (ClauseId("c1"),)
    pairs = _pair_requests(client)
    assert len(pairs) == 2
    first, second = pairs
    assert first.prompt_version == 3
    assert second.prompt_version == 4
    assert request_sha256(first) != request_sha256(second)


def test_a_word_hit_alone_with_two_nos_is_unconfirmed() -> None:
    outcome, _ = _run(
        {
            "match_position": ['{"clause_ids": []}'],
            "match_clause": ['{"clauses": []}'],
            "match_pair": ['{"answer": false}', '{"answer": false}'],
        },
        positions=(_words_position(),),
        clauses=_clauses("Payment is due in 30 days."),
        word_lists={PositionId("1"): WordList(words=("payment",), weak_words=())},
    )
    result = _result(outcome)
    assert isinstance(result, MatchUnconfirmed)
    assert result.clauses_to_read == (ClauseId("c1"),)


def test_nothing_anywhere_is_nothing_found_with_the_search_names() -> None:
    outcome, _ = _run(
        {
            "match_position": ['{"clause_ids": []}'],
            "match_clause": ['{"clauses": []}'],
        },
        positions=(_words_position(),),
        clauses=_clauses("Nothing about this."),
        word_lists={PositionId("1"): WordList(words=("payment",), weak_words=())},
    )
    result = _result(outcome)
    assert isinstance(result, NothingFound)
    assert result.searches == ("position_pass", "clause_pass", "word_list")


def test_position_with_no_list_names_two_searches() -> None:
    outcome, _ = _run(
        {
            "match_position": ['{"clause_ids": []}'],
            "match_clause": ['{"clauses": []}'],
        },
        positions=(_words_position(),),
        clauses=_clauses("Nothing about this."),
    )
    result = _result(outcome)
    assert isinstance(result, NothingFound)
    assert result.searches == ("position_pass", "clause_pass")


def test_unknown_clause_id_is_dropped_and_counted() -> None:
    outcome, _ = _run(
        {
            "match_position": ['{"clause_ids": ["c1", "zz"]}'],
            "match_clause": [
                '{"clauses": [{"clause_id": "c1", "position_ids": ["1"], '
                '"names_governing_law": false}]}'
            ],
        },
        positions=(_words_position(),),
        clauses=_clauses("Payment is due in 30 days."),
    )
    result = _result(outcome)
    assert isinstance(result, MatchFound)
    assert result.clause_ids == (ClauseId("c1"),)
    assert outcome.dropped_ids == 1


def test_broken_reply_retries_once_with_a_note_then_fails_the_position() -> None:
    outcome, client = _run(
        {
            "match_position": ["not json", "still not json"],
            "match_clause": ['{"clauses": []}'],
        },
        positions=(_words_position(),),
        clauses=_clauses("Payment is due in 30 days."),
    )
    result = _result(outcome)
    assert isinstance(result, CallFailed)
    assert result.code == "model_reply_invalid"
    requests = [request for request in client.requests if request.step == "match_position"]
    assert len(requests) == 2
    assert request_sha256(requests[0]) != request_sha256(requests[1])
    assert "not_json" in requests[1].messages[-1].text


def test_a_reply_error_twice_is_call_failed() -> None:
    outcome, _ = _run(
        {
            "match_position": [ModelReplyInvalidError, ModelReplyInvalidError],
            "match_clause": ['{"clauses": []}'],
        },
        positions=(_words_position(),),
        clauses=_clauses("Payment is due in 30 days."),
    )
    result = _result(outcome)
    assert isinstance(result, CallFailed)
    assert result.code == "model_reply_invalid"


def test_a_service_error_goes_up_to_the_caller() -> None:
    with pytest.raises(NetworkUnavailableError):
        _run(
            {
                "match_position": [NetworkUnavailableError],
                "match_clause": ['{"clauses": []}'],
            },
            positions=(_words_position(),),
            clauses=_clauses("Payment is due in 30 days."),
        )


def test_governing_law_needs_cue_and_ai() -> None:
    outcome, _ = _run(
        {
            "match_position": ['{"clause_ids": []}'],
            "match_clause": [
                '{"clauses": ['
                '{"clause_id": "c1", "position_ids": [], "names_governing_law": true},'
                '{"clause_id": "c2", "position_ids": [], "names_governing_law": false},'
                '{"clause_id": "c3", "position_ids": [], "names_governing_law": true}'
                "]}"
            ],
        },
        positions=(_words_position(),),
        clauses=_clauses(
            "This Agreement is governed by the laws of England.",
            "The courts of Paris have jurisdiction.",
            "Nothing about law here.",
        ),
    )
    assert outcome.governing_law == (ClauseId("c1"),)


def test_batches_are_15_clauses() -> None:
    clauses = tuple(
        ClauseText(
            clause_id=ClauseId(f"c{index}"),
            number=str(index),
            heading="",
            text=f"Clause {index}.",
        )
        for index in range(1, 41)
    )
    _, client = _run(
        {
            "match_position": ['{"clause_ids": []}'],
            "match_clause": [
                '{"clauses": []}',
                '{"clauses": []}',
                '{"clauses": []}',
            ],
        },
        positions=(_words_position(),),
        clauses=clauses,
    )
    batches = [request for request in client.requests if request.step == "match_clause"]
    assert len(batches) == 3
    sizes = [
        len([line for line in batch.messages[-1].text.splitlines() if line.startswith("[c")])
        for batch in batches
    ]
    assert sizes == [15, 15, 10]


def test_known_names_in_position_text_are_replaced_before_sending() -> None:
    names = {"Karim Benali": "⟦Person 1⟧", "Osprey4Canary": "⟦Person 2⟧"}

    def hide(text: str) -> str:
        for name, placeholder in names.items():
            text = text.replace(name, placeholder)
        return text

    outcome, client = _run(
        {
            "match_position": ['{"clause_ids": []}'],
            "match_clause": ['{"clauses": []}'],
        },
        positions=(
            _words_position(
                topic="Karim Benali pays",
                preferred="Osprey4Canary is the client.",
            ),
        ),
        clauses=_clauses("Nothing about this."),
        hide_names=hide,
    )
    assert isinstance(_result(outcome), NothingFound)
    position_request = next(
        request for request in client.requests if request.step == "match_position"
    )
    sent = "\n".join(message.text for message in position_request.messages)
    assert "Karim Benali" not in sent
    assert "Osprey4Canary" not in sent
    assert "⟦Person 1⟧" in sent
    assert "⟦Person 2⟧" in sent
    for request in client.requests:
        every_text = "\n".join(message.text for message in request.messages)
        assert "Karim Benali" not in every_text
        assert "Osprey4Canary" not in every_text


def test_cancel_stops_before_the_next_call() -> None:
    client = ScriptedAi(
        {
            "match_position": ['{"clause_ids": []}'],
            "match_clause": ['{"clauses": []}'],
        }
    )
    with pytest.raises(ReviewCancelled):
        match_positions(
            positions=(_words_position(),),
            clauses=_clauses("Payment is due in 30 days."),
            word_lists={},
            hide_names=lambda text: text,
            ai=client,
            settings=CallSettings(model="test-model", privacy_mode=PrivacyMode.ON),
            cancel=lambda: len(client.requests) >= 1,
        )
    assert len(client.requests) == 1


def test_position_calls_share_their_first_two_messages_and_differ_in_the_last() -> None:
    first = _words_position("p1", topic="Payment terms")
    second = _words_position("p2", topic="Liability")
    _, client = _run(
        {
            "match_position": ['{"clause_ids": []}', '{"clause_ids": []}'],
            "match_clause": ['{"clauses": []}'],
        },
        positions=[first, second],
        clauses=_clauses("Pay in 30 days.", "Liability is capped."),
    )
    requests = [request for request in client.requests if request.step == "match_position"]
    assert len(requests) == 2
    assert [message.role for message in requests[0].messages] == ["system", "user", "user"]
    assert requests[0].messages[:2] == requests[1].messages[:2]
    assert requests[0].messages[2] != requests[1].messages[2]
    assert "Payment terms" in requests[0].messages[2].text
    assert "Payment terms" not in requests[0].messages[1].text
    assert "[c1]" in requests[0].messages[1].text


def test_a_retry_note_changes_only_the_last_message() -> None:
    position = _words_position("p1", topic="Payment terms")
    _, client = _run(
        {
            "match_position": ["not json", '{"clause_ids": []}'],
            "match_clause": ['{"clauses": []}'],
        },
        positions=[position],
        clauses=_clauses("Pay in 30 days."),
    )
    requests = [request for request in client.requests if request.step == "match_position"]
    assert requests[0].messages[:2] == requests[1].messages[:2]
    assert "not_json" in requests[1].messages[-1].text


def test_a_reply_with_every_clause_id_in_brackets_is_kept_and_not_asked_again() -> None:
    outcome, client = _run(
        {
            "match_position": ['{"clause_ids": ["[c1]"]}'],
            "match_clause": [
                '{"clauses": [{"clause_id": "[c1]", "position_ids": ["1"], '
                '"names_governing_law": false}]}'
            ],
        },
        positions=(_words_position(),),
        clauses=_clauses("Payment is due in 30 days."),
    )
    result = _result(outcome)
    assert isinstance(result, MatchFound)
    assert result.clause_ids == (ClauseId("c1"),)
    assert outcome.dropped_ids == 0
    assert [request.step for request in client.requests] == ["match_position", "match_clause"]


def test_a_position_id_in_brackets_is_kept_and_none_is_dropped() -> None:
    outcome, client = _run(
        {
            "match_position": ['{"clause_ids": []}'],
            "match_clause": [
                '{"clauses": [{"clause_id": "c1", "position_ids": ["[1]"], '
                '"names_governing_law": false}, {"clause_id": "[c2]", "position_ids": ["1"], '
                '"names_governing_law": false}]}'
            ],
            "match_pair": ['{"answer": true}', '{"answer": true}'],
        },
        positions=(_words_position(),),
        clauses=_clauses("Payment is due in 30 days.", "Late fees apply."),
    )
    result = _result(outcome)
    assert isinstance(result, MatchFound)
    assert result.clause_ids == (ClauseId("c1"), ClauseId("c2"))
    assert outcome.dropped_ids == 0
    assert len(_pair_requests(client)) == 2


def test_batch_size_sets_the_number_of_clause_calls() -> None:
    expected_calls = {10: 3, 15: 2, 20: 2}
    for size, calls in expected_calls.items():
        client = ScriptedAi(
            {
                "match_position": ['{"clause_ids": []}'],
                "match_clause": ['{"clauses": []}'] * calls,
            }
        )
        match_positions(
            positions=(_words_position(),),
            clauses=_clauses(*(f"Clause {number}." for number in range(1, 26))),
            word_lists={},
            hide_names=lambda text: text,
            ai=client,
            settings=CallSettings(model="test-model", privacy_mode=PrivacyMode.ON),
            cancel=NO_CANCEL,
            batch_size=size,
        )
        clause_requests = [one for one in client.requests if one.step == "match_clause"]
        assert len(clause_requests) == calls, size


def test_batch_size_below_one_is_refused() -> None:
    client = ScriptedAi({"match_position": ['{"clause_ids": []}']})
    with pytest.raises(ValueError) as caught:
        match_positions(
            positions=(_words_position(),),
            clauses=_clauses("Payment is due in 30 days."),
            word_lists={},
            hide_names=lambda text: text,
            ai=client,
            settings=CallSettings(model="test-model", privacy_mode=PrivacyMode.ON),
            cancel=NO_CANCEL,
            batch_size=0,
        )
    assert str(caught.value) == "batch_size must be 1 or more"


STRICT_SENTENCE = (
    "A clause concerns a position only when it states a rule or a fact about that exact "
    "thing. A clause about a related subject, a definition that only names a term, or a "
    "recital does not concern it."
)


def test_the_match_prompts_hold_the_strict_sentence() -> None:
    for step, version in (
        ("match_position", 3),
        ("match_clause", 2),
        ("match_pair", 3),
        ("match_pair", 4),
    ):
        text = (PROMPT_FILES / f"{step}_v{version}.txt").read_text(encoding="utf-8")
        assert STRICT_SENTENCE in text, f"{step}_v{version}"


def test_the_old_match_prompts_are_kept() -> None:
    manifest = tomllib.loads((PROMPT_FILES / "manifest.toml").read_text(encoding="utf-8"))
    released = manifest["released"]
    for name in ("match_position_v2", "match_clause_v1", "match_pair_v1", "match_pair_v2"):
        data = (PROMPT_FILES / f"{name}.txt").read_bytes()
        assert released[name] == hashlib.sha256(data).hexdigest()


def test_match_prompts_are_the_new_versions() -> None:
    assert [(prompt.step, prompt.version) for prompt in MATCH_PROMPTS] == [
        ("match_position", 3),
        ("match_clause", 2),
        ("match_pair", 3),
        ("match_pair", 4),
    ]


def test_two_lettered_parts_of_one_clause_give_the_clause_once() -> None:
    clauses = (
        ClauseText(
            clause_id=ClauseId("9"), number="9", heading="", text="Invoices are paid in 30 days."
        ),
    )
    outcome, _ = _run(
        {
            "match_position": ['{"clause_ids": ["9a", "9b"]}'],
            "match_clause": [
                '{"clauses": [{"clause_id": "9a", "position_ids": ["1"], '
                '"names_governing_law": false}, {"clause_id": "9b", "position_ids": ["1"], '
                '"names_governing_law": false}]}'
            ],
        },
        positions=(_words_position(),),
        clauses=clauses,
    )
    result = _result(outcome)
    assert isinstance(result, MatchFound)
    assert result.clause_ids == (ClauseId("9"),)
    assert outcome.dropped_ids == 0
