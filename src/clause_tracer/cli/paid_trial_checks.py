"""The checks of the second paid test, as pure functions (S12D-M4-T2).

Input:   the calls that the tool kept, and what the review stored.
Output:  one `Check` for each line of the result: its name, YES or NO, and a detail.
Effects: none. No detail holds contract text, a name, a note or a money figure.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from clause_tracer.cli.set_files import _holds
from clause_tracer.core import AiRequest, Level, PlaceholderEntity, PrivacyMode, request_sha256

NOTE_PROMPT = "words_text_v2"


@dataclass(slots=True, kw_only=True)
class Call:
    """One request to the AI: the part of the run that made it, and if it got an answer."""

    request: AiRequest
    part: str
    finished: bool = False

    @property
    def sha256(self) -> str:
        return request_sha256(self.request)


@dataclass(frozen=True, slots=True, kw_only=True)
class Check:
    """One line of the result."""

    name: str
    passed: bool
    detail: str = ""

    def line(self) -> str:
        if self.passed:
            return f"{self.name}: YES" + (f", {self.detail}" if self.detail else "")
        return f"{self.name}: NO" + (f": {self.detail}" if self.detail else "")


def _text(request: AiRequest) -> str:
    return "\n".join(message.text for message in request.messages)


def _call_key(request: AiRequest) -> str:
    return str(getattr(request.inputs, "call_key", ""))


def resume_check(finished: Collection[str], resumed: Sequence[Call]) -> Check:
    """No call that was finished at Cancel goes out again in the Resume."""

    name = "No finished call was sent again"
    if not finished or not resumed:
        return Check(name=name, passed=False, detail="there was nothing to compare")
    again = sum(1 for call in resumed if call.sha256 in finished)
    detail = f"{again} went out again" if again else ""
    return Check(name=name, passed=again == 0, detail=detail)


def label_check(level: str) -> Check:
    """The label of position 10, whose clause is a clear walk-away."""

    passed = level == Level.WALK_AWAY.value
    return Check(name="Position 10 label", passed=passed, detail=level)


def note_checks(calls: Sequence[Call], notes: Mapping[str, str], level: str) -> tuple[Check, Check]:
    """A note was sent for position 10, and no other request holds a note of the playbook."""

    own = [call for call in calls if _is_own_note(call.request, notes)]
    reason = "position 10 is unsure" if level == Level.UNSURE.value else "no request holds the note"
    sent = Check(name="A note was sent", passed=bool(own), detail="" if own else reason)
    # The request of position 10 may hold its own note, and never the note of another position.
    others = sum(
        1
        for call in calls
        for position, note in notes.items()
        if note in _text(call.request)
        and not (position == "10" and _is_own_note(call.request, notes))
    )
    none_else = Check(
        name="No other request holds a note",
        passed=others == 0,
        detail=f"{others} found" if others else "",
    )
    return sent, none_else


def _is_own_note(request: AiRequest, notes: Mapping[str, str]) -> bool:
    is_reason_call = request.prompt_id == NOTE_PROMPT and _call_key(request) == "10"
    return is_reason_call and notes["10"] in _text(request)


def writing_check(name: str, answer: Mapping[str, object] | None) -> Check:
    """A writing step gave a wording, or it named the reason why not."""

    if answer is None:
        return Check(name=name, passed=False, detail="the review has nothing to write here")
    result = answer.get("result")
    if result == "rewritten":
        return Check(name=name, passed=True, detail="a wording")
    if result == "not_allowed":
        return Check(name=name, passed=True, detail=f"the reason {answer.get('reason')}")
    if result == "needs_confirmation":
        return Check(name=name, passed=False, detail="it asked to confirm a new personal item")
    return Check(name=name, passed=False, detail="no wording and no named reason")


def private_check(calls: Sequence[Call]) -> Check:
    """Private mode is on in every call."""

    off = sum(1 for call in calls if call.request.privacy_mode is not PrivacyMode.ON)
    return Check(
        name="Private mode in every call",
        passed=bool(calls) and off == 0,
        detail=f"off in {off}" if off else "",
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class HiddenNames:
    """The confirmed items to look for, and how many common words are left out."""

    items: tuple[str, ...]
    left_out: int


def hidden_names(
    entities: Sequence[PlaceholderEntity],
    text: str,
    sent_text: str,
    app_words: str,
    party_items: Collection[str],
) -> HiddenNames:
    """The items that no request may hold.

    Input:   the confirmed entities, the contract text, the contract text that the AI gets,
             the words that the app itself writes in a request (its prompts and the starter),
             and the names and addresses of the parties.
    Output:  every confirmed item. A single common word is left out when the contract still
             sends it from another place, or when the app itself writes it: the detector also
             marks words such as "Schedule" and "VAT", and only the marked place is hidden.
             A party is never left out.
    Effects: none.
    """

    found = {text[span.start : span.end] for entity in entities for span in entity.spans}
    found |= {item for item in party_items if item}
    common = {
        item
        for item in found
        if item not in party_items
        and len(item.split()) == 1
        and _is_common(item, sent_text + "\n" + app_words)
    }
    return HiddenNames(items=tuple(sorted(found - common)), left_out=len(common))


def _is_common(item: str, words: str) -> bool:
    return item.isalpha() and _holds(words, item)


def hidden_check(calls: Sequence[Call], names: HiddenNames) -> Check:
    """No request holds a confirmed item. The line gives counts only, never an item."""

    name = "No hidden name in any request"
    if not names.items:
        return Check(name=name, passed=False, detail="no name was hidden")
    leaks = sum(
        1 for call in calls if any(_holds(_text(call.request), item) for item in names.items)
    )
    if leaks:
        return Check(name=name, passed=False, detail=f"{leaks} requests hold one")
    looked = f"{len(names.items)} items looked for"
    if names.left_out:
        looked += f", {names.left_out} common words left out"
    return Check(name=name, passed=True, detail=looked)
