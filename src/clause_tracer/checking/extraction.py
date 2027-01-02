"""Extraction, step 6b: read each matched position's value (S8-M5-T3).

One call for each position that matching found, over its matched clauses,
and one call for each governing-law clause. A reply is untrusted (D4): its
ids are checked, its quote is checked by code, and a broken reply or a
failed quote check is asked once more with a note. The retry replaces only
the values that failed. A call that fails twice leaves its position in
`failed_positions`, never an empty value list that reads as missing
(ADR 0012).
"""

import hashlib
from collections.abc import Callable, Mapping, Sequence
from typing import Final

from pydantic import BaseModel

from clause_tracer.checking.evidence import place_evidence
from clause_tracer.checking.matching import ClauseText
from clause_tracer.checking.prompt_rules import PLACEHOLDER_RULE, help_line, user_line
from clause_tracer.checking.prompts import Prompt, load_prompt
from clause_tracer.checking.quote_check import QuoteFound, check_quote
from clause_tracer.checking.replies import (
    ExtractedValue,
    ExtractReply,
    GoverningLawReply,
    bare_id,
)
from clause_tracer.checking.reply_parser import ReplyParsed, parse_reply
from clause_tracer.checking.requests import CallSettings, build_request
from clause_tracer.checking.sent_text import SentText, map_sent_span
from clause_tracer.checking.values import check_value, position_terms
from clause_tracer.checking.word_search import WordList
from clause_tracer.core import (
    AiClient,
    AiRequest,
    CallInputs,
    CancelCheck,
    CheckedValue,
    Clause,
    ClauseId,
    Document,
    Evidence,
    ExtractionOutcome,
    GoverningLaw,
    MatchFound,
    MatchOutcome,
    ModelReplyInvalidError,
    Position,
    PositionId,
    PositionType,
    ReviewCancelled,
    SentenceId,
    Span,
)

MAX_TOKENS: Final[int] = 2000  # [Assumption]: a structured reply is short

EXTRACT_PROMPTS: Final[tuple[Prompt, ...]] = (
    load_prompt("extract", 2),
    load_prompt("governing_law", 1),
)
EXTRACT_PROMPT_HASH: Final[str] = hashlib.sha256(
    "".join(prompt.sha256 for prompt in EXTRACT_PROMPTS).encode("ascii")
).hexdigest()


def _clause_lines(
    clause: Clause,
    sent_text: str,
    sentence_spans: Mapping[SentenceId, Span],
) -> str:
    """One clause as the prompt lists it: its id, then each sentence with its id."""

    label = " ".join(part for part in (clause.number, clause.heading) if part)
    head = f"[{clause.id}] {label}" if label else f"[{clause.id}]"
    lines = [head]
    for sentence in clause.sentences:
        span = sentence_spans.get(sentence.id)
        if span is None:
            continue
        lines.append(f"{sentence.id}: {sent_text[span.start : span.end]}")
    return "\n".join(lines)


def _region(clause: Clause, sentence_spans: Mapping[SentenceId, Span]) -> Span | None:
    """The union span of a clause's sentences that the sent text holds."""

    spans = [sentence_spans[s.id] for s in clause.sentences if s.id in sentence_spans]
    if not spans:
        return None
    return Span(start=min(span.start for span in spans), end=max(span.end for span in spans))


def _cites_only_clause_sentences(
    item: ExtractedValue, clause: Clause, sentence_spans: Mapping[SentenceId, Span]
) -> bool:
    """True when every cited sentence id is a sentence of this clause with a span."""

    known = {sentence.id for sentence in clause.sentences if sentence.id in sentence_spans}
    return all(SentenceId(text) in known for text in item.sentence_ids)


def _retry_note(clause: Clause) -> str:
    number = clause.number or str(clause.id)
    return (
        f"Clause {number}: your quote was not confirmed inside the cited sentences. "
        "Copy the wording exactly from those sentences, or give no value."
    )


def _ask[M: BaseModel](
    *,
    ai: AiClient,
    cancel: CancelCheck,
    model: type[M],
    build: Callable[[str | None], AiRequest],
    attempts: int = 2,
) -> tuple[M | None, bool]:
    """Send one request, retry a broken reply once; any other model error goes up.

    Output: the parsed value, or None, and True when the call failed.
    """

    note: str | None = None
    for attempt in range(1, attempts + 1):
        if cancel():
            raise ReviewCancelled({"step": "extract"})
        try:
            reply = ai.complete(build(note))
        except ModelReplyInvalidError:
            if attempt == attempts:
                return None, True
            continue
        parsed = parse_reply(model, reply.text)
        if isinstance(parsed, ReplyParsed):
            return parsed.value, False
        if attempt == attempts:
            return None, True
        note = parsed.problem.value
    raise AssertionError("the retry loop returns")


def _one_position(
    position: Position,
    clauses: Sequence[Clause],
    *,
    sent: SentText,
    sentence_spans: Mapping[SentenceId, Span],
    map_to_original: Callable[[Span], Span | None],
    document: Document,
    hide_names: Callable[[str], str],
    side: str,
    help_text: str | None,
    condition_terms: tuple[str, ...],
    ai: AiClient,
    settings: CallSettings,
    cancel: CancelCheck,
) -> tuple[tuple[CheckedValue, ...], bool, int]:
    """One extraction call for one position, with its retry.

    Output: the checked values, True when the call failed twice, and the
    count of unknown ids dropped from the replies.
    """

    prompt = EXTRACT_PROMPTS[0]
    by_id = {clause.id: clause for clause in clauses}
    slots = {
        "placeholder_rule": PLACEHOLDER_RULE,
        "user_line": user_line(hide_names(side)),
        "topic": hide_names(position.topic),
        "help_line": help_line(None if help_text is None else hide_names(help_text)),
        "clauses": "\n".join(
            _clause_lines(clause, sent.text, sentence_spans) for clause in clauses
        ),
    }

    def build(note: str | None) -> AiRequest:
        return build_request(
            prompt=prompt,
            slots=slots,
            inputs=CallInputs(call_key=str(position.id)),
            model=ExtractReply,
            settings=settings,
            max_tokens=MAX_TOKENS,
            retry_note=note,
        )

    def read(
        reply: ExtractReply, wanted: frozenset[ClauseId] | None
    ) -> tuple[dict[ClauseId, CheckedValue], set[ClauseId], int]:
        found: dict[ClauseId, CheckedValue] = {}
        retry: set[ClauseId] = set()
        dropped = 0
        for item in reply.values:
            clause_id = ClauseId(bare_id(item.clause_id, by_id))
            clause = by_id.get(clause_id)
            if clause is None or (wanted is not None and clause_id not in wanted):
                dropped += 1
                continue
            if not item.sentence_ids:
                # An empty list counts as one unknown id (Spec 6.1 step 6b).
                dropped += 1
                continue
            cites_only_clause = _cites_only_clause_sentences(item, clause, sentence_spans)
            if not cites_only_clause and clause_id in found:
                # S10B-M1-T2: a wrong id never replaces a value of
                # this reply, so the item is dropped and counted.
                dropped += 1
                continue
            if not cites_only_clause:
                # S10B-M1-T2: a sentence id outside the clause is a failed quote
                # check. Without cited sentences the value keeps no evidence, and
                # the one retry asks again.
                item = item.model_copy(update={"sentence_ids": []})
            if position.type is PositionType.YES_NO:
                # A yes/no position has an answer, not a number: any number the
                # AI read in the quote never makes the label unsure.
                item = item.model_copy(
                    update={
                        "raw_value": None,
                        "unit_as_written": None,
                        "start_point_as_written": None,
                        "amount_text": None,
                        "total_text": None,
                    }
                )
            value, failed = check_value(
                position_id=position.id,
                item=item,
                clause=clause,
                sent=sent,
                sentence_spans=sentence_spans,
                map_to_original=map_to_original,
                document=document,
                condition_terms=condition_terms,
            )
            found[clause_id] = value
            if failed:
                retry.add(clause_id)
            else:
                # A good value of this reply settles the clause.
                retry.discard(clause_id)
        return found, retry, dropped

    first, failed_twice = _ask(ai=ai, cancel=cancel, model=ExtractReply, build=build)
    if first is None:
        return (), failed_twice, 0
    values, retry, dropped = read(first, None)
    if not retry:
        return tuple(values.values()), False, dropped
    failed_clauses = tuple(by_id[clause_id] for clause_id in retry if clause_id in by_id)
    note = "; ".join(_retry_note(clause) for clause in failed_clauses)
    second, failed_twice = _ask(
        ai=ai,
        cancel=cancel,
        model=ExtractReply,
        build=lambda _note: build(note),
        attempts=1,
    )
    if second is None:
        return tuple(values.values()), False, dropped
    replacement, _, more_dropped = read(second, frozenset(retry))
    values.update(replacement)
    return tuple(values.values()), False, dropped + more_dropped


def _one_governing_law(
    *,
    clause_id: ClauseId,
    call_key: str,
    clauses: Mapping[ClauseId, Clause],
    sent: SentText,
    sentence_spans: Mapping[SentenceId, Span],
    map_to_original: Callable[[Span], Span | None],
    document: Document,
    find_places: Callable[[str], Sequence[Span]],
    ai: AiClient,
    settings: CallSettings,
    cancel: CancelCheck,
) -> GoverningLaw | None:
    """Read the place of one governing-law clause, or None.

    The place must stand inside the confirmed quote and be one of the places
    that `find_places` returns for it. Otherwise the clause is not confirmed.
    """

    clause = clauses.get(clause_id)
    if clause is None:
        return None
    region = _region(clause, sentence_spans)
    if region is None:
        return None
    prompt = EXTRACT_PROMPTS[1]
    slots = {
        "placeholder_rule": PLACEHOLDER_RULE,
        "clause": _clause_lines(clause, sent.text, sentence_spans),
    }

    def build(note: str | None) -> AiRequest:
        return build_request(
            prompt=prompt,
            slots=slots,
            inputs=CallInputs(call_key=call_key),
            model=GoverningLawReply,
            settings=settings,
            max_tokens=MAX_TOKENS,
            retry_note=note,
        )

    reply, _ = _ask(ai=ai, cancel=cancel, model=GoverningLawReply, build=build)
    if reply is None or reply.quote is None or reply.place is None:
        return None
    named = None if reply.clause_id is None else bare_id(reply.clause_id, {clause_id})
    if named is not None and named != clause_id:
        return None
    found = check_quote(sent.text, region, reply.quote)
    if not isinstance(found, QuoteFound):
        return None
    original = map_to_original(map_sent_span(sent, found.span))
    if original is None:
        return None
    candidate = Evidence(
        clause_id=clause_id,
        sentence_ids=tuple(sentence.id for sentence in clause.sentences),
        quote=original,
        placed=True,
    )
    evidence = place_evidence(
        document=document,
        clause=clause,
        candidate=candidate,
        quote_text=reply.quote,
    )
    if evidence is None:
        return None
    place_spans = find_places(reply.quote)
    place_is_listed = any(reply.quote[span.start : span.end] == reply.place for span in place_spans)
    if reply.place not in reply.quote or not place_is_listed:
        return None
    return GoverningLaw(clause_id=clause_id, place=reply.place, evidence=evidence)


def _governing_laws(
    *,
    matches: MatchOutcome,
    clauses: Mapping[ClauseId, Clause],
    sent: SentText,
    sentence_spans: Mapping[SentenceId, Span],
    map_to_original: Callable[[Span], Span | None],
    document: Document,
    find_places: Callable[[str], Sequence[Span]],
    ai: AiClient,
    settings: CallSettings,
    cancel: CancelCheck,
) -> tuple[tuple[GoverningLaw, ...], tuple[ClauseId, ...]]:
    """Read every governing-law clause, one AI call for each.

    Output: the confirmed laws, and the clauses whose place was not confirmed,
    both in the order of `matches.governing_law`. The first call keeps the call
    key "law"; the next ones are "law2", "law3" and so on.
    """

    laws: list[GoverningLaw] = []
    unconfirmed: list[ClauseId] = []
    for number, clause_id in enumerate(matches.governing_law, start=1):
        law = _one_governing_law(
            clause_id=clause_id,
            call_key="law" if number == 1 else f"law{number}",
            clauses=clauses,
            sent=sent,
            sentence_spans=sentence_spans,
            map_to_original=map_to_original,
            document=document,
            find_places=find_places,
            ai=ai,
            settings=settings,
            cancel=cancel,
        )
        if law is None:
            unconfirmed.append(clause_id)
        else:
            laws.append(law)
    return tuple(laws), tuple(unconfirmed)


def extract_values(
    *,
    positions: Sequence[Position],
    matches: MatchOutcome,
    clause_texts: Sequence[ClauseText],
    clause_records: Sequence[Clause],
    sent: SentText,
    sentence_spans: Mapping[SentenceId, Span],
    map_to_original: Callable[[Span], Span | None],
    document: Document,
    find_places: Callable[[str], Sequence[Span]],
    hide_names: Callable[[str], str],
    word_lists: Mapping[PositionId, WordList],
    side: str,
    help_texts: Mapping[PositionId, str],
    ai: AiClient,
    settings: CallSettings,
    cancel: CancelCheck,
) -> ExtractionOutcome:
    """Extract the value of every matched number or yes/no position.

    Input:   the playbook positions; matching's outcome; the clauses of the
             sent text; the clause records of the document; the sent text;
             the span of every sentence in its coordinates; the callable that
             maps a placeholder span to the original file; the original
             document; the governing-law place finder; the known-name
             callable; the word list of each position, for the condition
             check (S10B-M1-T5); the side word of the playbook (S10B-M2-T2);
             the help text of each starter position (S10B-M2-T1); the AI
             client; the call settings; the cancel check.
    Output:  ExtractionOutcome: the checked values, the positions whose call
             failed twice, the count of unknown ids dropped, the confirmed
             governing laws, and the law clauses whose place was not confirmed.
    Raises:  ReviewCancelled when cancel() is true before a call.
    Effects: AI calls through `ai` (T2).
    """

    by_position = {position.id: position for position in positions}
    by_clause = {clause.id: clause for clause in clause_records}
    text_ids = {text.clause_id for text in clause_texts}
    values: list[CheckedValue] = []
    failed: list[PositionId] = []
    dropped_total = 0
    for match in matches.matches:
        position = by_position.get(match.position_id)
        if position is None:
            continue
        result = match.result
        if not isinstance(result, MatchFound) or position.type is PositionType.WORDS:
            continue
        clauses = tuple(
            by_clause[clause_id]
            for clause_id in result.clause_ids
            if clause_id in by_clause and clause_id in text_ids
        )
        if not clauses:
            continue
        found, failed_twice, dropped = _one_position(
            position,
            clauses,
            sent=sent,
            sentence_spans=sentence_spans,
            map_to_original=map_to_original,
            document=document,
            hide_names=hide_names,
            side=side,
            help_text=help_texts.get(position.id),
            condition_terms=position_terms(position.topic, word_lists.get(position.id)),
            ai=ai,
            settings=settings,
            cancel=cancel,
        )
        dropped_total += dropped
        if failed_twice:
            failed.append(position.id)
        else:
            values.extend(found)
    governing_laws, unconfirmed_law_clauses = _governing_laws(
        matches=matches,
        clauses=by_clause,
        sent=sent,
        sentence_spans=sentence_spans,
        map_to_original=map_to_original,
        document=document,
        find_places=find_places,
        ai=ai,
        settings=settings,
        cancel=cancel,
    )
    return ExtractionOutcome(
        values=tuple(values),
        failed_positions=tuple(failed),
        dropped_ids=dropped_total,
        governing_laws=governing_laws,
        unconfirmed_law_clauses=unconfirmed_law_clauses,
    )
