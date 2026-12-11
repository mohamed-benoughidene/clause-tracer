# Stage 9: The OpenRouter adapter and the first real run

|  |  |
| --- | --- |
| **Stage** | 9 |
| **Status** | Draft |
| **Branch** | One branch for each milestone. Milestone 1: `feat/privacy-m1-name-list`. Milestone 2: `feat/privacy-m2-missed-names` |
| **Accepted on** | Not yet |
| **Stage outline** | [System design 15.9](../system-design.md#159-stage-9-the-openrouter-adapter-and-the-first-real-run) |

## 1. Goal

When the stage is done, the user can correct the name list of a review on the command line, the app has an AI client for OpenRouter with a spend cap, and the first real run on the sample contract is made on the cheap model.

## 2. Scope

**Builds**

- The outline in system design 15.9, in six milestones (accepted by the owner, 11 Dec 2026):
  1. Your control of the name list: untick, merge, split, replace text, five "check this" marks, typed party details, and the party question of Re-run.
  2. Names the app misses: the four company-name gaps and look-alike letters.
  3. Failures and leftovers.
  4. The link to the AI service, tested with no network.
  5. The link connected to the app.
  6. The first real run.

**Leaves to later stages**

- The privacy screen, with highlights and drag to replace: the desktop app.
- Party details filled in from the contract's opening lines (Spec 3 step 5): the desktop app. System design 15.9 gives stage 9 "typed party details on the command line" only.

## 3. Read first

- [Spec](../spec.md) sections 3 (steps 5 and 7), 4.2 and 6.3.
- [System design](../system-design.md) sections 3.4, 5.1 and 15.9.
- [Testing strategy](../testing-strategy.md) sections 6.4, 7.5 and 8.
- [Stage 9 adapter design choices](../../reports/Stage%209%20adapter%20design%20choices.md), section 4 for milestone 1.
- [`privacy` README](../../src/clause_tracer/privacy/README.md) and [`cli` README](../../src/clause_tracer/cli/README.md).

Milestones 1 and 2 are written. The owner is asked before each later milestone is written.

### Decisions used by milestone 1

| Decision | Who decided | Where it is recorded |
| --- | --- | --- |
| The first milestone holds the four privacy fixes, the doubt marks and typed party details | Owner, 3 and 4 Dec 2026 | System design 15.9 |
| Five "check this" marks; no automatic hiding | Owner, 11 Dec 2026 | Research report, section 4; system design |
| An added name and party details are typed at a prompt or read from standard input, never a command argument | Owner, 11 Dec 2026 | Research report, section 3, Q27 |
| Re-run asks which party is the user's | Spec | Spec 6.3 |
| The new words and the option names, with `--untick` and `--tick` | Owner, 11 Dec 2026 | Part 6, question 5; task S9-M1-T4 |
| Send stops when the name list changed after it was confirmed | Owner, 11 Dec 2026 | Part 6, question 3; task S9-M1-T12 |
| The name list can be confirmed only after the party details are typed | Owner, 11 Dec 2026 | Part 6, question 2; task S9-M1-T7 |
| The "may be a name" mark looks at the first 1,500 characters only | Owner, 11 Dec 2026 | Part 6, question 1; task S9-M1-T3 |
| One added word typed with a capital replaces only the places with a capital | Owner, 11 Dec 2026 | Part 6, question 6; task S9-M1-T2 |
| One new kind of saved record, one for each change to the list; records are added and never edited | Owner, 11 Dec 2026 | Part 6, question 4; system design 3.4 (task S9-M1-T1) |
| Added text is matched as whole words, and the app shows the number of places | Planner, from the research | Research report, section 4 |
| Command names, function names, row numbers | Planner | This plan |

### Decisions used by milestone 2

| Decision | Who decided | Where it is recorded |
| --- | --- | --- |
| The four company-name gaps are fixed in stage 9 | Owner, 11 Dec 2026 | [The one list](README.md#open-privacy-faults) |
| Look-alike letters are read in name matching | Owner, 11 Dec 2026 | [Adapter design choices](../../reports/Stage%209%20adapter%20design%20choices.md), question Q3 |
| `0` and `O`, and `l` and `1`, are not treated as one letter | Spec and design | System design 15.8 |

## 4. Checks before starting

- `scripts/check.sh` exits 0 on `main`.
- Questions 1 to 6 in part 6 have an answer. Milestone 2 also needs questions 7 to 11.

## 5. Milestones and tasks

### Milestone 1: your control of the name list

How it works, in one place:

- Each change to the list is one new raw record (`RawKind.PRIVACY_CORRECTION`). No record is edited or removed (Constitution D1).
- A change is stored as the texts it touches, never as a row number or an entity id. Numbers move after each change.
- The `group` step applies the changes: first keep and add (on the found places), then grouping, then merge and split (on the groups).
- `send` refuses when the list is not the one that was confirmed.
- No name or address is a command argument. It is read at a prompt or from standard input.

The code below was written in scratch files first and passes ruff, the formatter and `mypy --strict`. It holds the answers to questions 1 and 6.

#### S9-M1-T1: the shapes

- Build: in `core/enums.py`, add `PRIVACY_CORRECTION = "privacy_correction"` as the last member of `RawKind`, and add this class at the end of the file:

```python
class CorrectionAction(StrEnum):
    """One change the user makes to the privacy list."""

    ADD = "add"
    KEEP = "keep"
    RESTORE = "restore"
    MERGE = "merge"
    SPLIT = "split"
```

  In `core/placeholders.py`, add after `Doubt`:

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class PrivacyCorrection:
    """One change to the privacy list, saved as a raw record and never edited."""

    action: CorrectionAction
    kind: PlaceholderKind
    texts: tuple[str, ...]
```

  Export both from `core`, then run `.venv/bin/uv run ruff check --fix src/clause_tracer/core/__init__.py`, which sorts the imports. In the `core` README and in system design 3.4, add `PRIVACY_CORRECTION` at the end of the `RawKind` row. In both files, add this row after the `DoubtCode` row:

```markdown
| `CorrectionAction` | `ADD`, `KEEP`, `RESTORE`, `MERGE`, `SPLIT` | One change the user makes to the privacy list |
```

  In both files, add this row after the `Doubt` row:

```markdown
| `PrivacyCorrection` | `action: CorrectionAction, kind: PlaceholderKind, texts: tuple[str, ...]` | One change to the privacy list, saved as a raw record and never edited |
```

  The `DoubtCode` table of the `core` README has two columns, so leave out the third cell there.
- Files: `core/enums.py`, `core/placeholders.py`, `core/__init__.py`, `core/README.md`, `core/tests/test_enums.py`, `core/tests/test_shapes.py`, `core/tests/test_written_by.py`, `docs/system-design.md`.
- Tests first: add `CorrectionAction` and the new `RawKind` member to the table of `test_enum_members_match_system_design`, and `PrivacyCorrection: ("action", "kind", "texts")` to `EXPECTED_FIELDS`. In `test_written_by.py`, add `"PrivacyCorrection.texts",` to `PLAIN_TEXT_FIELDS`, under the comment "Names the user typed, or a file name.".
- Done when: `scripts/check.sh` exits 0.
- Rules: D1, I9, S3.
- Depends on: none (question 4 is answered).

#### S9-M1-T2: apply the changes (`privacy`)

- Build: a new file `privacy/corrections.py` with exactly this content. Export `apply_corrections`, `find_typed`, `kept_rows` and `regroup_entities` from `privacy`.

```python
"""Apply the user's changes to the privacy list.

Input:   the found suggestions or entities, and the saved changes in order.
Output:  new suggestions or entities. The saved changes are never edited.
Effects: none (pure; Constitution T1).
"""

from collections.abc import Sequence

from clause_tracer.core import (
    Clause,
    CorrectionAction,
    Document,
    PiiSource,
    PiiSuggestion,
    PlaceholderEntity,
    PlaceholderKind,
    PrivacyCorrection,
    Span,
    fold_for_matching,
)
from clause_tracer.privacy._match import find_word
from clause_tracer.privacy.names import fold_text
from clause_tracer.privacy.resolve import resolve_overlaps, sentence_starts, split_at_sentences

type _Key = tuple[PlaceholderKind, str]


def _key(kind: PlaceholderKind, text: str) -> _Key:
    return kind, fold_text(" ".join(text.split()))


def find_typed(text: str, typed: str) -> tuple[Span, ...]:
    """Every whole-word place of a typed text in the contract.

    Case does not matter, except that one word typed with a capital only matches
    places that start with a capital.
    """

    words = typed.split()
    spans = find_word(fold_for_matching(text), fold_for_matching(" ".join(words)).text)
    if len(words) == 1 and words[0][0].isupper():
        return tuple(span for span in spans if text[span.start].isupper())
    return spans


def kept_rows(
    corrections: Sequence[PrivacyCorrection],
) -> tuple[tuple[PlaceholderKind, tuple[str, ...]], ...]:
    """The rows the user left in the contract, in the order they were kept."""

    rows: list[tuple[PlaceholderKind, tuple[str, ...]]] = []
    for change in corrections:
        keys = {_key(change.kind, text) for text in change.texts}
        if change.action is CorrectionAction.KEEP:
            rows.append((change.kind, change.texts))
        elif change.action is CorrectionAction.RESTORE:
            rows = [row for row in rows if {_key(row[0], one) for one in row[1]} != keys]
        elif change.action is CorrectionAction.ADD:
            rows = [
                (kind, left)
                for kind, texts in rows
                if (left := tuple(one for one in texts if _key(kind, one) not in keys))
            ]
    return tuple(rows)


def _added(corrections: Sequence[PrivacyCorrection]) -> tuple[tuple[PlaceholderKind, str], ...]:
    added: dict[_Key, tuple[PlaceholderKind, str]] = {}
    for change in corrections:
        for text in change.texts:
            if change.action is CorrectionAction.ADD:
                added[_key(change.kind, text)] = (change.kind, text)
            elif change.action is CorrectionAction.KEEP:
                added.pop(_key(change.kind, text), None)
    return tuple(added.values())


def apply_corrections(
    text: str,
    suggestions: Sequence[PiiSuggestion],
    corrections: Sequence[PrivacyCorrection],
    clauses: Sequence[Clause],
) -> tuple[PiiSuggestion, ...]:
    """Remove what the user kept, then add what the user typed.

    A typed place that lies wholly inside a found place adds nothing, so adding
    a part of a found name does not cut that name in two.
    """

    kept = {_key(kind, one) for kind, texts in kept_rows(corrections) for one in texts}
    found = [
        item
        for item in suggestions
        if item.source is PiiSource.PARTY_DETAILS
        or _key(item.kind, text[item.span.start : item.span.end]) not in kept
    ]
    typed = [
        PiiSuggestion(span=span, kind=kind, source=PiiSource.USER)
        for kind, one in _added(corrections)
        for span in find_typed(text, one)
        if not any(item.span.start <= span.start and span.end <= item.span.end for item in found)
    ]
    resolved = resolve_overlaps(text, (*found, *typed))
    return split_at_sentences(text, resolved, sentence_starts(clauses))


def regroup_entities(
    document: Document,
    entities: Sequence[PlaceholderEntity],
    corrections: Sequence[PrivacyCorrection],
) -> tuple[PlaceholderEntity, ...]:
    """Apply the merges and splits in order, then number the entities again."""

    def key_of(kind: PlaceholderKind, span: Span) -> _Key:
        return _key(kind, document.text[span.start : span.end])

    groups = [(entity.kind, list(entity.spans)) for entity in entities]
    for change in corrections:
        keys = {_key(change.kind, one) for one in change.texts}
        if change.action is CorrectionAction.MERGE:
            hit = [
                index
                for index, (kind, spans) in enumerate(groups)
                if kind is change.kind and any(key_of(kind, span) in keys for span in spans)
            ]
            if len(hit) < 2:
                continue
            union = [span for index in hit for span in groups[index][1]]
            groups[hit[0]] = (change.kind, union)
            groups = [group for index, group in enumerate(groups) if index not in hit[1:]]
        elif change.action is CorrectionAction.SPLIT:
            new_groups: list[tuple[PlaceholderKind, list[Span]]] = []
            for kind, spans in groups:
                taken = [
                    span for span in spans if kind is change.kind and key_of(kind, span) in keys
                ]
                rest = [span for span in spans if span not in taken]
                new_groups.extend((kind, part) for part in (rest, taken) if part)
            groups = new_groups

    result: list[PlaceholderEntity] = []
    numbers: dict[PlaceholderKind, int] = {}
    ordered = sorted(groups, key=lambda group: min(span.start for span in group[1]))
    for kind, spans in ordered:
        numbers[kind] = numbers.get(kind, 0) + 1
        result.append(
            PlaceholderEntity(
                id=f"{kind.value}-{numbers[kind]}",
                kind=kind,
                number=numbers[kind],
                spans=tuple(sorted(spans, key=lambda span: span.start)),
            )
        )
    return tuple(result)
```

- Files: `privacy/corrections.py`, `privacy/__init__.py`, `privacy/README.md`, `privacy/tests/test_corrections.py`.
- Tests first, each on a short constructed text with names from Spec 14.5:
  - no changes: both functions give back their input;
  - keep removes every place of a row, and restore brings it back;
  - keep does not remove a party-details place;
  - add finds a name in capitals and a name across a line break;
  - add of one capital word does not match the same word with a small letter;
  - add of "Ann" does not match "Annual";
  - add of part of a found name changes nothing;
  - keep "Brightline Studio Ltd" then add "Brightline" replaces "Brightline";
  - add of a longer text over a found name covers all of it;
  - an add that overlaps a party-details name leaves no part of that name in clear;
  - merge gives one entity and the numbers close up; split gives two;
  - a merge or split whose text is gone changes nothing;
  - in a text with "Development Services Agreement" as a found company, an added company "Services" joins that entity. This is the grouping rule of today. Do not change it.
- Done when: `scripts/check.sh` exits 0.
- Rules: D1, T1, S3.
- Depends on: S9-M1-T1.

#### S9-M1-T3: the five marks (`privacy`)

- Build: a new file `privacy/doubts.py` with exactly this content. Export `find_doubts` from `privacy`.

```python
"""The five places where a finder could not be sure.

Input:   the contract, the final entities and the defined terms.
Output:  the doubts, in text order. A doubt never changes what is replaced.
Effects: none (pure; Constitution T1).
"""

import re
from collections.abc import Sequence
from typing import Final

from clause_tracer.core import (
    DefinedTerm,
    Document,
    Doubt,
    DoubtCode,
    PlaceholderEntity,
    PlaceholderKind,
    Span,
    fold_for_matching,
)
from clause_tracer.privacy._match import find_word
from clause_tracer.privacy.names import (
    COMMON_WORD_NAMES,
    NAME_STOP_WORDS,
    fold_text,
    strip_honorific,
)
from clause_tracer.privacy.people import LEAD_STOP_WORDS, LEGAL_STOP_WORDS

NO_CUE_WINDOW: Final[int] = 1500
SHORT_NAME_LETTERS: Final[int] = 2
_NAMED: Final[tuple[PlaceholderKind, ...]] = (PlaceholderKind.PERSON, PlaceholderKind.COMPANY)
_CAPITAL_WORD: Final[str] = r"[A-Z][a-z]+(?:['’-][A-Za-z]+)?"
_RUN_RE: Final[re.Pattern[str]] = re.compile(
    rf"(?<![\w-]){_CAPITAL_WORD}(?: {_CAPITAL_WORD}){{1,2}}(?![\w-])"
)


def _folded(text: str) -> str:
    return fold_text(" ".join(text.split()))


def _one_edit_apart(first: str, second: str) -> bool:
    if first == second or abs(len(first) - len(second)) > 1:
        return False
    if len(first) == len(second):
        return sum(a != b for a, b in zip(first, second, strict=True)) == 1
    short, long = sorted((first, second), key=len)
    return any(long[:index] + long[index + 1 :] == short for index in range(len(long)))


def find_doubts(
    document: Document,
    entities: Sequence[PlaceholderEntity],
    terms: Sequence[DefinedTerm],
) -> tuple[Doubt, ...]:
    """Every doubt, sorted by place and then by code, with no duplicate."""

    text = document.text
    covered = [span for entity in entities for span in entity.spans]

    def is_free(span: Span) -> bool:
        return all(span.end <= one.start or one.end <= span.start for one in covered)

    forms: dict[tuple[str, str], tuple[PlaceholderEntity, Span]] = {}
    for entity in entities:
        for span in entity.spans:
            forms.setdefault((entity.id, _folded(text[span.start : span.end])), (entity, span))

    found: set[tuple[int, int, DoubtCode]] = set()

    def mark(span: Span, code: DoubtCode) -> None:
        found.add((span.start, span.end, code))

    listed = list(forms.items())
    for index, ((_, form), (entity, span)) in enumerate(listed):
        if entity.kind is PlaceholderKind.PERSON:
            words = strip_honorific(form.split())
            if words and sum(char.isalpha() for char in words[-1]) <= SHORT_NAME_LETTERS:
                mark(span, DoubtCode.SHORT_NAME)
        for (_, other_form), (other, other_span) in listed[index + 1 :]:
            if other.id == entity.id:
                continue
            both_named = entity.kind in _NAMED and other.kind in _NAMED
            if both_named and _one_edit_apart(form, other_form):
                mark(span, DoubtCode.NEAR_DUPLICATE)
                mark(other_span, DoubtCode.NEAR_DUPLICATE)
            if other.kind is not entity.kind and other_form == form:
                mark(span, DoubtCode.TWO_KINDS)
                mark(other_span, DoubtCode.TWO_KINDS)

    key = fold_for_matching(text)
    common = NAME_STOP_WORDS | COMMON_WORD_NAMES
    name_words = {
        word
        for (_, form), (entity, _span) in forms.items()
        if entity.kind in _NAMED and len(form.split()) > 1
        for word in form.split()
    }
    for word in sorted(name_words & common):
        for span in find_word(key, word):
            if text[span.start].isupper() and is_free(span):
                mark(span, DoubtCode.SKIPPED_COMMON)

    stop = {word.casefold() for word in LEGAL_STOP_WORDS | LEAD_STOP_WORDS | NAME_STOP_WORDS}
    stop |= {word.casefold() for term in terms for word in term.term.split()}
    runs: dict[str, list[Span]] = {}
    for match in _RUN_RE.finditer(text):
        parts = [re.split("['’]", part)[0].casefold() for part in match.group().split()]
        span = Span(start=match.start(), end=match.end())
        if is_free(span) and not any(part in stop for part in parts):
            runs.setdefault(match.group(), []).append(span)
    for spans in runs.values():
        if len(spans) == 1 and spans[0].start < NO_CUE_WINDOW:
            mark(spans[0], DoubtCode.NO_CUE_RUN)

    ordered = sorted(found, key=lambda item: (item[0], item[1], item[2].value))
    return tuple(Doubt(span=Span(start=a, end=b), code=code) for a, b, code in ordered)
```

- Files: `privacy/doubts.py`, `privacy/__init__.py`, `privacy/README.md`, `privacy/tests/test_doubts.py`.
- Tests first: for each code, one text that gives it and one near text that does not; the entities are the same before and after; the sample contract with no party details gives no doubt (the owner confirms this value in T14).
- Done when: `scripts/check.sh` exits 0.
- Rules: T1, T11, S3.
- Depends on: none (question 1 is answered).

#### S9-M1-T4: the words (Owner)

- Build: add one row to ux-copy 4.19 for each line of the table below (slots in square brackets; the When column goes in the When column), and the same entries to `cli/words.py`, without the backticks. Each refusal passes the values of its slots. In `test_only_named_slots`, add the new slots (`row`, `places`, `placeholder`, `variant`, `first`, `second`, `clause`, `text`, `count`) to `ALLOWED_SLOTS`, and let `name` also be in `ask_which_party` and `party_row`, and `variants` also in `kept_row`.
- Files: `docs/ux-copy.md`, `cli/words.py`, `cli/tests/test_words.py`.
- Tests first: `test_words_match_ux_copy` passes with the new rows.
- Done when: `scripts/check.sh` exits 0. The owner accepted the table (question 5).
- Rules: T11.
- Depends on: none (question 5 is answered).

| Code | Variant | When | Words |
| --- | --- | --- | --- |
| `ask_add` |  | Prompt, no code | Text to replace, as the contract writes it: |
| `ask_your_name` |  | Prompt, no code | Name of the [side] in this contract (your side): |
| `ask_other_name` |  | Prompt, no code | Name of another party, or press Enter to finish: |
| `ask_address` |  | Prompt, no code | That party’s address, or press Enter to leave it empty: |
| `ask_which_party` |  | Prompt, no code | Which party in this contract is the [side]? Type its number, or press Enter to keep [name]: |
| `party_row` |  | Output, no code | [row]. [name] |
| `party_saved` |  | Output, no code | Party details saved. |
| `party_needs_name` |  | Exit 2, your name is empty | Your party needs a name, so nothing was saved. Run `clause-tracer privacy --review [id] --party` again and type your name. |
| `bad_party_number` |  | Exit 2, `rerun`, no party has that number | There is no party [row], so nothing changed. Run `clause-tracer rerun --review [id]` again and type a number from 1 to [count]. |
| `next_party` |  | Output, no code | Next, type the party details: run `clause-tracer privacy --review [id] --party`. |
| `need_party` |  | Exit 2, `--confirm` with no party details | Review [id] has no party details, so its list can’t be confirmed. Run `clause-tracer privacy --review [id] --party`. |
| `privacy_added` |  | Output, no code | Replaced in [places] places, as [placeholder]. |
| `privacy_added` | `one` | Output, no code | Replaced in 1 place, as [placeholder]. |
| `add_not_found` |  | Exit 2, `--add`, the text isn’t found | That text isn’t in the contract, so nothing changed. Run the command again and type it as the contract writes it. |
| `add_already` |  | Exit 2, `--add`, the text is already replaced | That text is already replaced, so nothing changed. Run `clause-tracer privacy --review [id]` to see its item. |
| `add_empty` |  | Exit 2, `--add`, nothing typed | No text was typed, so nothing changed. Run the command again and type the text. |
| `bad_row` |  | Exit 2, no item has that number | There is no item [row] in the list. Run `clause-tracer privacy --review [id]` to see the item numbers. |
| `bad_kept_row` |  | Exit 2, `--tick`, no unticked line has that number | There is no unticked line [row]. Run `clause-tracer privacy --review [id]` to see the unticked lines. |
| `bad_variant` |  | Exit 2, `--split`, no name has that number | Item [row] has no name [variant]. Run `clause-tracer privacy --review [id]` and count its names from the left. |
| `split_one` |  | Exit 2, `--split`, one name only | Item [row] has only one name, so it can’t be split. Pick an item with two names or more. |
| `same_row` |  | Exit 2, `--same`, one item twice | Both numbers are the same item. Give two different item numbers. |
| `same_kind` |  | Exit 2, `--same`, two kinds | Items [first] and [second] are different kinds, so they can’t be joined. Join two items of the same kind. |
| `keep_party` |  | Exit 2, `--untick` on a party item | Item [row] comes from the party details, so it’s always replaced. To change them, run `clause-tracer privacy --review [id] --party`. |
| `change_hint` |  | Output, no code | To replace something the check missed, run `clause-tracer privacy --review [id] --add person`. To leave an item in the text, run `clause-tracer privacy --review [id] --untick` with its number. |
| `kept_heading` |  | Output, no code | Unticked by you, so not replaced: |
| `kept_row` |  | Output, no code, standard output is a terminal | Unticked [row]: [variants] |
| `kept_row` | `hidden` | Output, no code, standard output isn’t a terminal | Unticked [row]: hidden |
| `doubt_heading` |  | Output, no code | Check these. None of them changes what is replaced. |
| `doubt_row` | `short_name` | Output, no code | Item [row]: the name ends in a word of one or two letters, so part of it may be missing. |
| `doubt_row` | `near_duplicate` | Output, no code | Item [row]: another item is spelled almost the same. If they’re one name, join them with `--same`. |
| `doubt_row` | `two_kinds` | Output, no code | Item [row]: the same text is also listed as another kind. Read both items before you confirm. |
| `doubt_place` | `skipped_common` | Output, no code | Clause [clause]: “[text]” is also an ordinary word, so it isn’t replaced here. To replace it, use `--add`. |
| `doubt_place` | `no_cue_run` | Output, no code | Clause [clause]: “[text]” may be a name, and it isn’t replaced. If it’s a name, use `--add`. |
| `doubt_place` | `hidden` | Output, no code, standard output isn’t a terminal | Clause [clause]: some words may need replacing. They’re shown only on the screen. |
| `doubt_place` | `skipped_common_top` | Output, no code, outside the clauses | Outside the clauses: “[text]” is also an ordinary word, so it isn’t replaced here. To replace it, use `--add`. |
| `doubt_place` | `no_cue_run_top` | Output, no code, outside the clauses | Outside the clauses: “[text]” may be a name, and it isn’t replaced. If it’s a name, use `--add`. |
| `doubt_place` | `hidden_top` | Output, no code, outside the clauses, not a terminal | Outside the clauses: some words may need replacing. They’re shown only on the screen. |
| `confirm_stale` |  | Exit 2, `send` after the list changed | The privacy check of review [id] changed after it was confirmed, so it can’t be sent. Run `clause-tracer privacy --review [id]`, check the list, then confirm it. |

#### S9-M1-T5: read a typed line

- Build: `CliEnv` gets `read_line: Callable[[str], str | None]`, the last field, with a default that returns `None`. `_wiring` passes a real one: when standard input is a terminal, it writes the prompt to standard error; then it reads one line and strips the line ending; at the end of input it returns `None`. Standard input is set to UTF-8 in the same place as the output streams.
- Files: `cli/env.py`, `cli/_wiring.py`, `cli/__main__.py`, `cli/tests/env_for_tests.py`, `cli/tests/test_read_line.py`.
- Tests first: a prompt is written only on a terminal; a name with an accent is read unchanged; the end of input gives `None`.
- Done when: `scripts/check.sh` exits 0.
- Rules: T1, S1.
- Depends on: none.

#### S9-M1-T6: party details

- Build:
  - `privacy --review ID --party` reads the `side` of the review's playbook, asks `ask_your_name` and `ask_address`, then `ask_other_name` and `ask_address` until the name is empty. An empty address is `None`. An empty first name refuses with `party_needs_name` and saves nothing.
  - Save `tuple[Party, ...]`, the user's party first with `yours=True`, as one `RawKind.PARTY_DETAILS` record, only when it differs from the latest one, and call `mark_changed`. Print `party_saved`, then the list.
  - `find_step`: `raw_inputs=(RawKind.PARTY_DETAILS,)`, `version=3`; `parties` is the latest record, read with `decode(payload, tuple[Party, ...], part="party_details")`, or `()`.
- Files: `cli/__main__.py`, `cli/commands.py`, `cli/pipeline.py`, `cli/README.md`, `cli/tests/test_party.py`.
- Tests first: every copy of a typed name and address is replaced; a company name gets a company placeholder; nothing is saved on an empty first name; the same details twice save one record; the detector runs once across two lists; no typed name or address is in the log file or in the context of a refusal; `--party` on a sent review is refused with `not_a_draft`.
- Done when: `scripts/check.sh` exits 0.
- Rules: D1, D2, T1, S1.
- Depends on: S9-M1-T4, S9-M1-T5.

#### S9-M1-T7: confirm needs party details

- Build: `privacy --confirm` refuses with `need_party` when the review has no `PARTY_DETAILS` record. In the same case, the list ends with `next_party` in place of `next_confirm`. Add to `env_for_tests.py` a helper that types one party, named "Zebulon Quillfeather" with no address, into a review. Its words are in no test contract, so the sent text and the saved replies stay as they are. Do not use a name made of common words: each word of a party name is replaced on its own too. Call the helper before each `--confirm` in the tests of `cli` and in `tests/`.
- Files: `cli/commands.py`, `cli/README.md`, `cli/tests/env_for_tests.py`, `cli/tests/test_command_privacy.py`, `cli/tests/test_command_send.py`, `cli/tests/test_detector_wiring.py`, `cli/tests/test_rerun.py`, `tests/test_leaks.py`, `tests/test_stage6_end_to_end.py`, `tests/test_stage7_end_to_end.py`, `tests/test_stage8_end_to_end.py`.
- Tests first: `--confirm` without party details is refused and saves nothing. No file in `tests/fixtures/` and no owner table changes. If one must change, stop and ask the owner.
- Done when: `scripts/check.sh` exits 0.
- Rules: T11, S1.
- Depends on: S9-M1-T6.

#### S9-M1-T8: apply changes in the run, and add a text

- Build:
  - `group_step`: `version=2`, `raw_inputs=(RawKind.PRIVACY_CORRECTION,)`, `step_inputs=("read", "split", "find")`. It reads every record with `decode(payload, PrivacyCorrection, part="privacy_correction")` and returns `regroup_entities(document, group_entities(document, apply_corrections(text, find output, corrections, clauses)), corrections)`.
  - `--add {person,company,address,email,phone,id,bank}`, in one `argparse` mutually exclusive group with `--party` and `--confirm`.
  - `commands.py` gets `ListChange(action: CorrectionAction, kind: PlaceholderKind | None, rows: tuple[int, ...], name: int | None)`, a frozen dataclass, and `privacy` gets the keyword `change: ListChange | None = None`.
  - A change command runs the draft steps, makes one `PrivacyCorrection`, saves it as one `PRIVACY_CORRECTION` record, calls `mark_changed`, runs the steps again and prints the list.
  - `--add` asks `ask_add`. It refuses with `add_empty`, with `add_not_found` (no `find_typed` hit), or with `add_already` (every hit is inside a span of the list). Else it prints `privacy_added` with the number of hits and the placeholder of the item that holds the first hit after the change. The list prints `change_hint` after `privacy_caution`.
- Files: `cli/__main__.py`, `cli/commands.py`, `cli/pipeline.py`, `cli/README.md`, `cli/tests/test_privacy_add.py`.
- Tests first: on a written contract that holds the invented name "Zebulon Quillfeather" in a place that no finder marks, the placeholder text after `--add` has no copy of it; each refusal saves no record; a change saves one record; the typed text is not in the log file or in a refusal context; `--add` on a sent review is refused; the sample's list is the same as before when there is no change.
- Done when: `scripts/check.sh` exits 0.
- Rules: D1, D2, T1, S1.
- Depends on: S9-M1-T2, S9-M1-T4, S9-M1-T5.

#### S9-M1-T9: leave a row in, and take it back

- Build: `--untick ITEM` and `--tick LINE`, in the same group. Rows are the rows of the printed list, from 1. `--untick` saves a `KEEP` record. It refuses `bad_row`, and `keep_party` when a span of the row touches a `PARTY_DETAILS` suggestion of the `find` output. The record holds the kind and the names of the row. `--tick` saves a `RESTORE` record. It counts the lines of `kept_rows`, refuses `bad_kept_row`, and saves the kind and texts of that line.
- Files: `cli/__main__.py`, `cli/commands.py`, `cli/README.md`, `cli/tests/test_privacy_keep.py`.
- Tests first: after untick, the placeholder text holds the name again; after untick and tick, the list equals the first list; each refusal saves no record; both flags are refused on a sent review.
- Done when: `scripts/check.sh` exits 0.
- Rules: D1, T1, S1.
- Depends on: S9-M1-T8.

#### S9-M1-T10: join and split rows

- Build: `--same ROW ROW` and `--split ROW NAME`, in the same group. `NAME` is the place of the name in the row's printed names, from 1. `--same` refuses `bad_row`, `same_row` and `same_kind`, and saves a `MERGE` record with the names of both rows. `--split` refuses `bad_row`, `bad_variant`, and `split_one` when the row has one name after folding, and saves a `SPLIT` record with that name.
- Files: `cli/__main__.py`, `cli/commands.py`, `cli/README.md`, `cli/tests/test_privacy_merge.py`.
- Tests first: two rows join into one placeholder; one name leaves a row and gets its own number; each refusal saves no record; both flags are refused on a sent review.
- Done when: `scripts/check.sh` exits 0.
- Rules: D1, T1, S1.
- Depends on: S9-M1-T8.

#### S9-M1-T11: show what was left in, and the marks

- Build: after the rows, print `kept_heading` and one `kept_row` line for each kept row, when there are any. Then print `doubt_heading` and the doubt lines, when there are any, from `find_doubts`. A doubt on a listed span is a `doubt_row` line, once for each row and code. A doubt on a free place is a `doubt_place` line with the id of the clause that holds it. When no clause holds it, use the `_top` variant. When standard output is not a terminal, use the `hidden` variants. `PrivacyItem.doubt` is the first doubt on the item's spans.
- Files: `cli/commands.py`, `cli/README.md`, `cli/tests/test_privacy_marks.py`.
- Tests first: a kept row is listed and numbered; each code prints its line; no name is printed when output is not a terminal; a list with no kept row and no doubt prints as before.
- Done when: `scripts/check.sh` exits 0.
- Rules: T1, S1.
- Depends on: S9-M1-T3, S9-M1-T9.

#### S9-M1-T12: send only the confirmed list

- Build: (a) `_confirm_privacy` skips the save only when the **latest** confirmed record has the same bytes. (b) `send` runs the draft steps after the `not_confirmed` check and refuses with `confirm_stale` when `encode(outputs["group"])` differs from the latest confirmed record. The check comes before the playbook snapshot is saved and before the status changes.
- Files: `cli/commands.py`, `cli/README.md`, `cli/tests/test_send_confirmed.py`.
- Tests first: confirm, add a name, send: refused, and the AI client gets no call; confirm again, send: the sent text has no copy of the name; confirm list A, change to list B, confirm, change back to A, confirm: the sent text is from A.
- Done when: `scripts/check.sh` exits 0.
- Rules: D1, S1.
- Depends on: S9-M1-T7, S9-M1-T8.

#### S9-M1-T13: the party question in Re-run

- Build: in `rerun`, before the new snapshot, load the latest party details. With two or more parties, print one `party_row` line for each when output is a terminal, and ask `ask_which_party`. An empty or missing answer keeps the choice. A number in range moves `yours` to that party and saves a new record when it differs. Other input refuses with `bad_party_number` before anything is saved. `rerun_party_kept` prints only when the choice did not change. The names and addresses never change here (Spec 4.2). No code reads `yours` yet, so the answer changes no result in this stage.
- Files: `cli/rerun.py`, `cli/README.md`, `cli/tests/test_rerun.py`.
- Tests first: Enter keeps the choice; a number moves it; a wrong number saves nothing; after a number moves the choice, the new record has the same names and addresses as the old one; the AI client gets no new call because of the change; a review with one party runs as now.
- Done when: `scripts/check.sh` exits 0.
- Rules: D1, D2, S1.
- Depends on: S9-M1-T4, S9-M1-T5, S9-M1-T6.

#### S9-M1-T14: try it on the sample (Owner)

- Build: on the sample contract, run `review`, then `privacy --party`, change the list until it is right, then `privacy --confirm`. Type each address as the contract writes it, in full. A shorter address makes two placeholders for one address.
- Files: none.
- Tests first: none.
- Done when: the owner says the list is right, or names what is wrong, and confirms that the sample with no party details gives no mark.
- Rules: T11.
- Depends on: S9-M1-T10, S9-M1-T11, S9-M1-T12, S9-M1-T13.

### Milestone 2: names the app misses

Branch `feat/privacy-m2-missed-names`. Start it from `main` after milestone 1 is merged: tasks S9-M2-T2 to S9-M2-T6 change files that milestone 1 adds. The code is given as changes (diffs) against the files of milestone 1 as this plan writes them. Before milestone 2 is accepted, the planner applies the diffs to the merged milestone 1 again. If a change does not apply, the implementing agent stops and reports it, and does not merge it by hand.

What changes for the user:

- A name written with a look-alike letter from another alphabet is replaced.
- A typed company with one of the endings of question 7, or with a bracketed word, is replaced without its ending.
- The company finder reads endings in capital letters, a bracketed word before the ending, `Co Ltd`, and a full-width comma.

No test of milestone 1 uses a look-alike letter, so no expected value of milestone 1 changes. One behaviour changes: two spellings of one name that differ only by a look-alike letter now become one item, so the "spelled almost the same" mark does not appear for them.

#### S9-M2-T1: read look-alike letters (`core`)

- Build: append this function to `core/lookalike.py`. In `core/__init__.py`, change the import line to `from clause_tracer.core.lookalike import LookAlike, find_lookalikes, plain_letters` and add `"plain_letters",` to `__all__` after `"find_lookalikes",`. In the `core` README, under "Functions", add this row after the `find_lookalikes` row. The function reads only the words that `find_lookalikes` flags, so a word written wholly in Cyrillic or Greek does not change.

```markdown
| `plain_letters(text: str) -> str` | the text with each letter that `find_lookalikes` flags written as the one Latin letter that it looks like, so every offset stays the same | A capital stays a capital, and a letter that looks like a small `l` becomes `I`. A letter with no one-letter Latin prototype stays |
```

```python
def plain_letters(text: str) -> str:
    """Write the look-alike letters of a mixed word as the Latin letters they match.

    Input:   one text.
    Output:  the text with each flagged letter replaced by one Latin letter, so
             every offset stays the same. A letter with no one-letter Latin
             prototype stays.
    Effects: none.
    """

    characters = list(text)
    for found in find_lookalikes(text):
        for index in range(found.span.start, found.span.end):
            character = text[index]
            if character not in found.characters:
                continue
            prototype = CONFUSABLES[character]
            is_one_latin_letter = (
                len(prototype) == 1 and prototype.isascii() and prototype.isalpha()
            )
            if not is_one_latin_letter:
                continue
            # The finders read capitals, so a capital stays one; "l" there is "I".
            if character.isupper():
                prototype = "I" if prototype == "l" else prototype.upper()
            characters[index] = prototype
    return "".join(characters)
```

- Files: `core/lookalike.py`, `core/__init__.py`, `core/README.md`, `core/tests/test_plain_letters.py`.
- Tests first: a new file `core/tests/test_plain_letters.py` with exactly this content.

```python
"""Look-alike letters read as Latin letters (S9-M2-T1)."""

import pytest

from clause_tracer.core import plain_letters


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("Nоrthwind", "Northwind", id="cyrillic_o"),
        pytest.param("Ιan", "Ian", id="greek_capital_iota"),
        pytest.param(
            "Сергей",
            "Сергей",
            id="cyrillic_word_stays",
        ),
        pytest.param("10 O’Neil", "10 O’Neil", id="digits_stay"),
    ],
)
def test_plain_letters(text: str, expected: str) -> None:
    assert plain_letters(text) == expected
```

- Done when: `scripts/check.sh` exits 0.
- Rules: D23, S3.
- Depends on: S9-M1-T14.

#### S9-M2-T2: search for names through the look-alike letters (`privacy`)

- Build: apply this change. `match_key` is the only key that `privacy` searches. The detector still reads the contract as it is. `fold_for_matching` of `core` does not change, so `links` and `checking` work as before.

```diff
--- a/src/clause_tracer/privacy/_match.py
+++ b/src/clause_tracer/privacy/_match.py
@@ -2,7 +2,7 @@
 
 from typing import Final
 
-from clause_tracer.core import MatchKey, Span
+from clause_tracer.core import MatchKey, Span, fold_for_matching, plain_letters
 from clause_tracer.privacy._patterns import (
     CLAUSE_NUMBER_RE,
     HEADING_WORD_RE,
@@ -11,6 +11,12 @@
 )
 
 _OPENERS: Final[str] = " \t\"“‘'("
+
+
+def match_key(text: str) -> MatchKey:
+    """The key that `privacy` searches: look-alike letters read as Latin letters."""
+
+    return fold_for_matching(plain_letters(text))
 
 
 def find_word(key: MatchKey, needle: str) -> tuple[Span, ...]:
--- a/src/clause_tracer/privacy/names.py
+++ b/src/clause_tracer/privacy/names.py
@@ -9,7 +9,8 @@
 from types import MappingProxyType
 from typing import Final
 
-from clause_tracer.core import PlaceholderKind, fold_for_matching
+from clause_tracer.core import PlaceholderKind
+from clause_tracer.privacy._match import match_key
 
 HONORIFICS: Final[tuple[str, ...]] = ("mr", "mrs", "ms", "miss", "mx", "dr")
 COMPANY_SUFFIXES: Final[frozenset[str]] = frozenset(
@@ -127,7 +128,7 @@
 def fold_text(text: str) -> str:
     """Fold a text through the wide match fold."""
 
-    return fold_for_matching(text).text
+    return match_key(text).text
 
 
 def strip_honorific(tokens: Sequence[str]) -> tuple[str, ...]:
--- a/src/clause_tracer/privacy/finding.py
+++ b/src/clause_tracer/privacy/finding.py
@@ -10,8 +10,9 @@
 from clause_tracer.core import (
     PiiDetector,
     PiiSuggestion,
-    fold_for_matching,
+    plain_letters,
 )
+from clause_tracer.privacy._match import match_key
 from clause_tracer.privacy.addresses import find_addresses
 from clause_tracer.privacy.companies import find_companies
 from clause_tracer.privacy.party import find_party_details
@@ -42,15 +43,17 @@
     """
 
     text = case.document.text
-    key = fold_for_matching(text)
-    companies = find_companies(text)
+    key = match_key(text)
+    # Same length as `text`, so every span is a span of `text` too.
+    seen = plain_letters(text)
+    companies = find_companies(seen)
     raw = (
-        *find_party_details(text, case.parties, case.terms, key=key),
-        *find_patterns(text),
+        *find_party_details(seen, case.parties, case.terms, key=key),
+        *find_patterns(seen),
         *companies,
-        *find_short_names(text, companies, case.parties, case.terms, key=key),
-        *find_addresses(text),
-        *find_people(text, key=key),
+        *find_short_names(seen, companies, case.parties, case.terms, key=key),
+        *find_addresses(seen),
+        *find_people(seen, key=key),
         *detector.find(text),
     )
     checked = trim_suggestions(text, raw)
--- a/src/clause_tracer/privacy/known_names.py
+++ b/src/clause_tracer/privacy/known_names.py
@@ -12,7 +12,8 @@
 from collections.abc import Sequence
 from dataclasses import dataclass
 
-from clause_tracer.core import MatchKey, PlaceholderEntity, Span, fold_for_matching
+from clause_tracer.core import MatchKey, PlaceholderEntity, Span
+from clause_tracer.privacy._match import match_key
 from clause_tracer.privacy._tokens import ESCAPES, placeholder_token
 from clause_tracer.privacy.placeholder import TOKEN_RE
 
@@ -71,7 +72,7 @@
             if name:
                 names.setdefault(name, token)
 
-    key = fold_for_matching(text)
+    key = match_key(text)
     tokens = tuple((match.start(), match.end()) for match in TOKEN_RE.finditer(text))
     matches = _find_matches(key, names, tokens)
     chosen = _without_overlaps(matches)
@@ -118,7 +119,7 @@
 
     found: list[_Match] = []
     for name, placeholder in names.items():
-        folded = fold_for_matching(name).text
+        folded = match_key(name).text
         if not folded:
             continue
         position = 0
--- a/src/clause_tracer/privacy/party.py
+++ b/src/clause_tracer/privacy/party.py
@@ -15,9 +15,8 @@
     PiiSource,
     PiiSuggestion,
     PlaceholderKind,
-    fold_for_matching,
 )
-from clause_tracer.privacy._match import find_name_form
+from clause_tracer.privacy._match import find_name_form, match_key
 from clause_tracer.privacy._spans import unique_sorted
 from clause_tracer.privacy.names import (
     COMMON_WORD_NAMES,
@@ -45,7 +44,7 @@
     Effects: none (T1).
     """
 
-    key = fold_for_matching(text) if key is None else key
+    key = match_key(text) if key is None else key
     suggestions: list[PiiSuggestion] = []
     for party in parties:
         if not party.name.strip():
--- a/src/clause_tracer/privacy/people.py
+++ b/src/clause_tracer/privacy/people.py
@@ -14,9 +14,8 @@
     PiiSuggestion,
     PlaceholderKind,
     Span,
-    fold_for_matching,
 )
-from clause_tracer.privacy._match import find_name_form
+from clause_tracer.privacy._match import find_name_form, match_key
 from clause_tracer.privacy._patterns import (
     ENDING_AFTER_RE,
     HONORIFIC_PERSON_CAPS_RE,
@@ -139,7 +138,7 @@
     Effects: none (T1).
     """
 
-    key = fold_for_matching(text) if key is None else key
+    key = match_key(text) if key is None else key
     suggestions: list[PiiSuggestion] = []
     seeds: list[tuple[str, PlaceholderKind]] = []
     seen: set[tuple[str, PlaceholderKind]] = set()
--- a/src/clause_tracer/privacy/short_names.py
+++ b/src/clause_tracer/privacy/short_names.py
@@ -15,10 +15,9 @@
     PiiSuggestion,
     PlaceholderKind,
     Span,
-    fold_for_matching,
 )
 from clause_tracer.privacy import _place_list
-from clause_tracer.privacy._match import find_name_form, find_word
+from clause_tracer.privacy._match import find_name_form, find_word, match_key
 from clause_tracer.privacy._patterns import LAST_ENDING_RE
 from clause_tracer.privacy._spans import unique_sorted
 from clause_tracer.privacy.names import (
@@ -63,7 +62,7 @@
     Effects: none (T1).
     """
 
-    key = fold_for_matching(text) if key is None else key
+    key = match_key(text) if key is None else key
     person_words = [
         _words(fold_text(party.name)) for party in parties if not is_company_name(party.name)
     ]
--- a/src/clause_tracer/privacy/corrections.py
+++ b/src/clause_tracer/privacy/corrections.py
@@ -17,9 +17,8 @@
     PlaceholderKind,
     PrivacyCorrection,
     Span,
-    fold_for_matching,
 )
-from clause_tracer.privacy._match import find_word
+from clause_tracer.privacy._match import find_word, match_key
 from clause_tracer.privacy.names import fold_text
 from clause_tracer.privacy.resolve import resolve_overlaps, sentence_starts, split_at_sentences
 
@@ -38,7 +37,7 @@
     """
 
     words = typed.split()
-    spans = find_word(fold_for_matching(text), fold_for_matching(" ".join(words)).text)
+    spans = find_word(match_key(text), match_key(" ".join(words)).text)
     if len(words) == 1 and words[0][0].isupper():
         return tuple(span for span in spans if text[span.start].isupper())
     return spans
--- a/src/clause_tracer/privacy/doubts.py
+++ b/src/clause_tracer/privacy/doubts.py
@@ -17,9 +17,8 @@
     PlaceholderEntity,
     PlaceholderKind,
     Span,
-    fold_for_matching,
 )
-from clause_tracer.privacy._match import find_word
+from clause_tracer.privacy._match import find_word, match_key
 from clause_tracer.privacy.names import (
     COMMON_WORD_NAMES,
     NAME_STOP_WORDS,
@@ -90,7 +89,7 @@
                 mark(span, DoubtCode.TWO_KINDS)
                 mark(other_span, DoubtCode.TWO_KINDS)
 
-    key = fold_for_matching(text)
+    key = match_key(text)
     common = NAME_STOP_WORDS | COMMON_WORD_NAMES
     name_words = {
         word
```

- Files: `privacy/_match.py`, `privacy/names.py`, `privacy/finding.py`, `privacy/known_names.py`, `privacy/party.py`, `privacy/people.py`, `privacy/short_names.py`, `privacy/corrections.py`, `privacy/doubts.py`, `privacy/tests/test_name_gaps.py`.
- Tests first: a new file `privacy/tests/test_name_gaps.py` with exactly this content.

```python
"""Names that the finders used to miss (S9-M2). All names are invented."""

import pytest

from clause_tracer.core import FakePiiDetector, Party
from clause_tracer.privacy import anonymise, find_personal_data, group_entities
from clause_tracer.privacy.tests.case_builder import make_case


def sent(text: str, name: str | None = None) -> str:
    """The text that the AI would get, with no detector."""

    parties = () if name is None else (Party(name=name, address=None, yours=False),)
    case = make_case([text], parties=parties)
    found = find_personal_data(case, FakePiiDetector({}))
    return anonymise(case.document, group_entities(case.document, found)).text


# S9-M2-T2: look-alike letters.
@pytest.mark.parametrize(
    ("text", "name", "expected"),
    [
        pytest.param(
            "Pay Nоrthwind. Northwind agrees.",
            "Northwind Ltd",
            "Pay ⟦Company 1⟧. ⟦Company 1⟧ agrees.",
            id="in_the_text",
        ),
        pytest.param(
            "Аcme Widgets Ltd signs. Acme Widgets delivers.",
            None,
            "⟦Company 1⟧ signs. ⟦Company 1⟧ delivers.",
            id="found_by_the_rule",
        ),
        pytest.param(
            "Ask Sаrah Jones.",
            "Sarah Jones",
            "Ask ⟦Person 1⟧.",
            id="in_a_person_name",
        ),
        pytest.param("Ask Ιan Reid.", "Ian Reid", "Ask ⟦Person 1⟧.", id="greek_capital_iota"),
        pytest.param("Ask Sarah Jones.", "Sаrah Jones", "Ask ⟦Person 1⟧.", id="in_the_typed_name"),
    ],
)
def test_lookalike_letters_are_hidden(text: str, name: str | None, expected: str) -> None:
    assert sent(text, name) == expected
```

- Done when: `scripts/check.sh` exits 0.
- Rules: D23, I9.
- Depends on: S9-M2-T1.

#### S9-M2-T3: typed company names (`privacy`)

- Build: apply this change. A typed party is a company when its name ends in an ending of question 7. Dots inside an ending are removed first, so `L.L.C.` reads as `llc`.

```diff
--- a/src/clause_tracer/privacy/names.py
+++ b/src/clause_tracer/privacy/names.py
@@ -5,6 +5,8 @@
 plan (question 16, Constitution T11).
 """
 
+import re
+import unicodedata
 from collections.abc import Mapping, Sequence
 from types import MappingProxyType
 from typing import Final
@@ -33,6 +35,11 @@
     }
 )
 SUFFIX_SWAPS: Final[Mapping[str, str]] = MappingProxyType({"ltd": "limited", "limited": "ltd"})
+DOTTED_ENDINGS: Final[frozenset[str]] = frozenset({"llc", "llp", "plc", "sa", "sarl", "bv", "nv"})
+_JOINERS: Final[frozenset[str]] = frozenset({"and", "&", "AND"})
+_NEVER_A_CORE: Final[frozenset[str]] = frozenset({"", "a", "an", "the"})
+_COMMA_RE: Final[re.Pattern[str]] = re.compile(r"\s*,\s*")
+_BRACKETED_RE: Final[re.Pattern[str]] = re.compile(r"\([^()]*\)")
 # A one-word form in this set is never searched for (question 17, layer 2).
 NAME_STOP_WORDS: Final[frozenset[str]] = frozenset(
     {
@@ -148,13 +155,43 @@
     return tokens[-1].rstrip(".,").casefold()
 
 
+def typed_name(name: str) -> str:
+    """A typed name with plain commas, one space after each, and none at its end."""
+
+    plain = unicodedata.normalize("NFKC", name)
+    return " ".join(_COMMA_RE.sub(", ", plain).split()).rstrip(" ,")
+
+
+def _ending(token: str) -> str | None:
+    """The company ending that a word is, or `None`. `L.L.C.` reads as `llc`."""
+
+    word = token.rstrip(".,").casefold()
+    if "." in word:
+        undotted = word.replace(".", "")
+        return undotted if undotted in DOTTED_ENDINGS else None
+    return word if word in EXTENDED_COMPANY_SUFFIXES else None
+
+
 def company_suffix(name: str) -> str | None:
-    """The company suffix that ends `name`, or `None`."""
-
-    last = _last_token(name)
-    if last is not None and last in COMPANY_SUFFIXES:
-        return last
-    return None
+    """The company ending that ends `name`, or `None`."""
+
+    tokens = typed_name(name).split()
+    return _ending(tokens[-1]) if tokens else None
+
+
+def company_cores(name: str) -> tuple[str, ...]:
+    """The name without its endings, then also without a bracketed part."""
+
+    cores: list[str] = []
+    for candidate in (name, _BRACKETED_RE.sub(" ", name)):
+        tokens = typed_name(candidate).split()
+        while tokens and (_ending(tokens[-1]) is not None or tokens[-1] in _JOINERS):
+            tokens.pop()
+        core = " ".join(tokens).rstrip(" ,")
+        is_a_name = core.casefold() not in _NEVER_A_CORE
+        if is_a_name and core not in cores:
+            cores.append(core)
+    return tuple(cores)
 
 
 def is_company_name(name: str) -> bool:
@@ -184,7 +221,7 @@
 
     raw: list[str] = []
     if kind is PlaceholderKind.PERSON:
-        person_tokens = strip_honorific(name.split())
+        person_tokens = strip_honorific(typed_name(name).split())
         if person_tokens:
             last = person_tokens[-1]
             raw.append(" ".join(person_tokens))
@@ -198,11 +235,12 @@
                 raw.append(f"{honorific} {last}")
                 raw.append(f"{honorific}. {last}")
     else:
-        company_tokens = name.split()
+        company_tokens = typed_name(name).split()
         suffix = company_suffix(name)
         if company_tokens and suffix is None:
             raw.append(" ".join(company_tokens))
         elif company_tokens and suffix is not None:
+            raw.extend(company_cores(name))
             joined = " ".join(company_tokens[:-1])
             short_core = joined.rstrip(", ")
             core_is_left = bool(short_core)
--- a/src/clause_tracer/privacy/party.py
+++ b/src/clause_tracer/privacy/party.py
@@ -22,6 +22,7 @@
     COMMON_WORD_NAMES,
     NAME_STOP_WORDS,
     address_forms,
+    company_cores,
     fold_text,
     is_company_name,
     name_forms,
@@ -83,7 +84,7 @@
     """The defined terms that are also short names of this party (question 4)."""
 
     tokens = (
-        party.name.split()[:-1]
+        " ".join(company_cores(party.name)[:1]).split()
         if kind is PlaceholderKind.COMPANY
         else list(strip_honorific(party.name.split()))
     )
```

- Files: `privacy/names.py`, `privacy/party.py`, `privacy/tests/test_name_gaps.py`, `privacy/tests/test_names.py`, `privacy/tests/test_short_names.py`.
- Tests first: append this to `privacy/tests/test_name_gaps.py`.

```python
# S9-M2-T3: typed party names.
@pytest.mark.parametrize(
    "name",
    [
        "Beta Gadgets Corporation",
        "Beta Gadgets Incorporated",
        "Beta Gadgets LP",
        "Beta Gadgets SRL",
        "Beta Gadgets L.L.C.",
        "Beta Gadgets S.A.",
        "Beta Gadgets GmbH & Co. KG",
        "Beta Gadgets， Ltd",
    ],
)
def test_a_typed_company_is_hidden_without_its_ending(name: str) -> None:
    assert sent("Beta Gadgets delivers.", name) == "⟦Company 1⟧ delivers."


@pytest.mark.parametrize("name", ["Beta (UK) Ltd", "Beta Co., Ltd."])
def test_a_typed_company_is_hidden_by_its_bare_name(name: str) -> None:
    assert sent("Beta delivers.", name) == "⟦Company 1⟧ delivers."


@pytest.mark.parametrize("name", ["Sarah Jones,", "Sarah Jones，"])
def test_a_comma_at_the_end_of_a_typed_name_is_ignored(name: str) -> None:
    assert sent("Sarah Jones signs.", name) == "⟦Person 1⟧ signs."
```

Then change these two expected values, which the owner accepted (question 11).

```diff
--- a/src/clause_tracer/privacy/tests/test_names.py
+++ b/src/clause_tracer/privacy/tests/test_names.py
@@ -130,4 +130,4 @@
     assert is_company_seed("Acme Ltd.")
     assert not is_company_seed("Karim Benali")
     assert not is_company_seed("")
-    assert not is_company_name("Acme LP")
+    assert is_company_name("Acme LP")
--- a/src/clause_tracer/privacy/tests/test_short_names.py
+++ b/src/clause_tracer/privacy/tests/test_short_names.py
@@ -106,7 +110,11 @@
 @pytest.mark.parametrize(
     ("name", "expected"),
     [
-        pytest.param("Beta Gadgets Corporation", [], id="read_as_a_person"),
+        pytest.param(
+            "Beta Gadgets Corporation",
+            [("Beta Gadgets", 0, 12), ("Beta Gadgets", 25, 37)],
+            id="extended_ending",
+        ),
         pytest.param(
             "Beta Gadgets Inc.",
             [("Beta Gadgets", 0, 12), ("Beta Gadgets", 25, 37)],
```

- Done when: `scripts/check.sh` exits 0.
- Rules: T11.
- Depends on: S9-M2-T2, questions 7 and 11.

#### S9-M2-T4: the short name of a found company (`privacy`)

- Build: apply this change. The short name now loses every ending, and also a bracketed part.

```diff
--- a/src/clause_tracer/privacy/short_names.py
+++ b/src/clause_tracer/privacy/short_names.py
@@ -18,12 +18,12 @@
 )
 from clause_tracer.privacy import _place_list
 from clause_tracer.privacy._match import find_name_form, find_word, match_key
-from clause_tracer.privacy._patterns import LAST_ENDING_RE
 from clause_tracer.privacy._spans import unique_sorted
 from clause_tracer.privacy.names import (
     COMMON_WORD_NAMES,
     EXTENDED_COMPANY_SUFFIXES,
     NAME_STOP_WORDS,
+    company_cores,
     fold_text,
     is_company_name,
 )
@@ -70,29 +70,30 @@
     for company in companies:
         found = text[company.span.start : company.span.end]
         full = fold_text(found).strip()
-        short = fold_text(LAST_ENDING_RE.sub("", found).strip(" ,")).strip()
-        has_no_ending_to_remove = not short or short == full
-        if (
-            has_no_ending_to_remove
-            or _is_never_a_name(short)
-            or _is_typed_person(short, person_words)
-        ):
-            continue
-        is_one_word = " " not in short
-        if not (is_one_word and _is_written_in_small_letters(text, key, short)):
-            suggestions.extend(_copies(text, key, short))
-        full_forms = [full, short] if " " in short else [full]
-        for term in terms:
-            nickname = fold_text(term.term)
-            words = _words(nickname)
-            is_made_of_the_name = bool(words) and words <= _words(short)
-            if not is_made_of_the_name:
+        for core in company_cores(found):
+            short = fold_text(core)
+            has_no_ending_to_remove = short == full
+            if (
+                has_no_ending_to_remove
+                or _is_never_a_name(short)
+                or _is_typed_person(short, person_words)
+            ):
                 continue
-            if _is_never_a_name(nickname) or _is_typed_person(nickname, person_words):
-                continue
-            definition = fold_text(text[term.definition.start : term.definition.end])
-            if any(form in definition for form in full_forms):
-                suggestions.extend(_copies(text, key, nickname))
+            is_one_word = " " not in short
+            if not (is_one_word and _is_written_in_small_letters(text, key, short)):
+                suggestions.extend(_copies(text, key, short))
+            full_forms = [full, short] if " " in short else [full]
+            for term in terms:
+                nickname = fold_text(term.term)
+                words = _words(nickname)
+                is_made_of_the_name = bool(words) and words <= _words(short)
+                if not is_made_of_the_name:
+                    continue
+                if _is_never_a_name(nickname) or _is_typed_person(nickname, person_words):
+                    continue
+                definition = fold_text(text[term.definition.start : term.definition.end])
+                if any(form in definition for form in full_forms):
+                    suggestions.extend(_copies(text, key, nickname))
     return unique_sorted(suggestions)
 
 
```

- Files: `privacy/short_names.py`, `privacy/tests/test_name_gaps.py`.
- Tests first: append this to `privacy/tests/test_name_gaps.py`.

```python
# S9-M2-T4: the short name of a found company.
def test_a_found_company_loses_all_its_endings() -> None:
    assert "Acme" not in sent("Acme GmbH & Co. KG signs. Acme delivers.")
```

- Done when: `scripts/check.sh` exits 0.
- Rules: S3.
- Depends on: S9-M2-T3.

#### S9-M2-T5: the company finder (`privacy`)

- Build: apply this change. The two word lists in it are the owner's (question 8).

```diff
--- a/src/clause_tracer/privacy/_patterns.py
+++ b/src/clause_tracer/privacy/_patterns.py
@@ -60,25 +60,30 @@
 WORD: Final[str] = rf"[{UPPER}][\w'’&-]*"
 SUFFIX_WORDS: Final[str] = (
     r"(?:Ltd|Plc|PLC|LLC|LLP|LP|Inc|Corp|Corporation|Incorporated|GmbH|AG|SARL|SAS|BV|NV"
-    r"|Pty|SRL|SpA|Oy|KG|UG|Pte|Co)"
+    r"|Pty|SRL|SpA|Oy|KG|UG|Pte|Co"
+    r"|INC|CORP|CORPORATION|INCORPORATED|LTD)"
 )
 SUFFIX: Final[str] = (
     r"(?:S\.A\.R\.L\.|L\.L\.C\.|L\.L\.P\.|P\.L\.C\.|S\.A\.|N\.V\.|B\.V\."
     rf"|Co\.?{H}+KG(?![-\w])|Pte{H}+Ltd(?![-\w])"
-    rf"|Limited(?![-\w])(?!{H}+(?:Liability|Warranty|Partnership|Licen[cs]e))"
+    rf"|Co\.?,?{H}+(?:Ltd|LTD|Limited|LIMITED)(?![-\w])"
+    rf"|(?:Limited|LIMITED)(?![-\w])(?!{H}+(?:Liability|Warranty|Partnership|Licen[cs]e"
+    rf"|LIABILITY|WARRANTY|PARTNERSHIP|LICEN[CS]E))"
     rf"|{SUFFIX_WORDS}(?![-\w]))"
 )
+BRACKET: Final[str] = rf"\([{UPPER}][\w'’&-]*(?:{H}+[{UPPER}][\w'’&-]*){{0,2}}\)"
+ENDING_GAP: Final[str] = rf"(?:(?:,(?!{H}+NV(?![-\w])))?{H}+|，{H}*)"
 CONNECTOR: Final[str] = (
-    rf"(?:GmbH(?={H}+&{H}+Co\b)|(?!(?:{SUFFIX_WORDS}|Limited)(?![-\w])){WORD}|&|of|and)"
+    rf"(?:GmbH(?={H}+&{H}+Co\b)|(?!(?:{SUFFIX_WORDS}|Limited|LIMITED)(?![-\w])){WORD}|{BRACKET}|&|of|and)"
 )
 COMPANY: Final[str] = (
     rf"(?<![\w]){WORD}(?:{H}+{CONNECTOR}){{0,5}}"
-    rf"(?:,(?!{H}+NV(?![-\w])))?{H}+{SUFFIX}"
+    rf"{ENDING_GAP}{SUFFIX}"
 )
 COMPANY_RE: Final[re.Pattern[str]] = re.compile(COMPANY)
-LAST_ENDING: Final[str] = rf",?[ \t]+(?:{SUFFIX})\.?$"
+LAST_ENDING: Final[str] = rf"(?:，{H}*|,?[ \t]+)(?:{SUFFIX})\.?$"
 LAST_ENDING_RE: Final[re.Pattern[str]] = re.compile(LAST_ENDING)
-ENDING_AFTER: Final[str] = rf"(?:,(?!{H}+NV(?![-\w])))?{H}+{SUFFIX}"
+ENDING_AFTER: Final[str] = rf"{ENDING_GAP}{SUFFIX}"
 ENDING_AFTER_RE: Final[re.Pattern[str]] = re.compile(ENDING_AFTER)
 CAP: Final[str] = rf"(?:[{UPPER}][{LOWER}'’-]+|UK|USA|UAE)"
 STREET_PLAIN: Final[str] = r"(?:Street|St|Road|Rd|Avenue|Ave|Lane|Terrace|Gardens|Boulevard)"
--- a/src/clause_tracer/privacy/companies.py
+++ b/src/clause_tracer/privacy/companies.py
@@ -62,6 +62,65 @@
 _CONNECTORS: Final[frozenset[str]] = frozenset({"and", "&", "of"})
 
 
+# In a name written all in capitals, these cut like the lead words above.
+CAPITAL_LEAD_WORDS: Final[frozenset[str]] = frozenset(
+    word.casefold() for word in COMPANY_LEAD_WORDS
+) | frozenset({"and", "among", "between", "by", "of"})
+# `LIMITED` or `INCORPORATED` in capitals after one of these is not an ending.
+NOT_BEFORE_A_CAPITAL_ENDING: Final[frozenset[str]] = frozenset(
+    {
+        "a",
+        "an",
+        "and",
+        "any",
+        "are",
+        "as",
+        "be",
+        "being",
+        "expressly",
+        "further",
+        "is",
+        "not",
+        "or",
+        "shall",
+        "solely",
+        "strictly",
+        "the",
+        "this",
+        "to",
+        "was",
+        "were",
+    }
+)
+
+
+def _is_lead(word: str) -> bool:
+    is_listed = word in COMPANY_LEAD_WORDS or word in _CONNECTORS
+    is_listed_in_capitals = word.isupper() and word.casefold() in CAPITAL_LEAD_WORDS
+    return is_listed or is_listed_in_capitals
+
+
+def _name_start(words: list[str]) -> int | None:
+    """The index of the first word of the name, or `None` when no name is left."""
+
+    first = 0
+    for index in range(1, len(words) - 1):
+        is_and_after_a_role = (
+            words[index] in ("and", "AND") and words[index - 1].casefold() in COMPANY_ROLE_WORDS
+        )
+        if is_and_after_a_role:
+            first = index + 1
+    while first < len(words) - 1 and _is_lead(words[first]):
+        first += 1
+    has_no_name_left = len(words) - first < 2
+    if has_no_name_left or _is_lead(words[first]) or words[first].startswith("("):
+        return None
+    is_a_capital_ending = words[-1] in ("LIMITED", "INCORPORATED")
+    if is_a_capital_ending and words[-2].rstrip(",").casefold() in NOT_BEFORE_A_CAPITAL_ENDING:
+        return None
+    return first
+
+
 def find_companies(text: str) -> tuple[PiiSuggestion, ...]:
     """Find company names by their suffix.
 
@@ -77,20 +136,8 @@
         words = [
             (start + word.start(), word.group()) for word in re.finditer(r"\S+", text[start:end])
         ]
-        first = 0
-        for index in range(1, len(words) - 1):
-            is_and_after_a_role = (
-                words[index][1] == "and" and words[index - 1][1].casefold() in COMPANY_ROLE_WORDS
-            )
-            if is_and_after_a_role:
-                first = index + 1
-        while first < len(words) - 1 and (
-            words[first][1] in COMPANY_LEAD_WORDS or words[first][1] in _CONNECTORS
-        ):
-            first += 1
-        starts_with_a_lead_word = words[first][1] in COMPANY_LEAD_WORDS
-        has_no_name_left = len(words) - first < 2
-        if starts_with_a_lead_word or has_no_name_left:
+        first = _name_start([word for _, word in words])
+        if first is None:
             continue
         suggestions.append(
             PiiSuggestion(
```

- Files: `privacy/_patterns.py`, `privacy/companies.py`, `privacy/tests/test_name_gaps.py`, `privacy/tests/test_short_names.py`, `privacy/tests/test_people.py`.
- Tests first: append this to `privacy/tests/test_name_gaps.py`.

```python
# S9-M2-T5: the company rule.
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param(
            "Acme Widgets, INC. signs. Acme Widgets delivers.",
            "⟦Company 1⟧. signs. ⟦Company 1⟧ delivers.",
            id="capital_inc",
        ),
        pytest.param(
            "ACME WIDGETS, LTD signs. Acme Widgets delivers.",
            "⟦Company 1⟧ signs. ⟦Company 1⟧ delivers.",
            id="capital_ltd",
        ),
        pytest.param(
            "ACME WIDGETS CORPORATION signs. Acme Widgets delivers.",
            "⟦Company 1⟧ signs. ⟦Company 1⟧ delivers.",
            id="capital_corporation",
        ),
        pytest.param(
            "ACME WIDGETS LIMITED signs. Acme Widgets delivers.",
            "⟦Company 1⟧ signs. ⟦Company 1⟧ delivers.",
            id="capital_limited",
        ),
        pytest.param(
            "BY AND BETWEEN ACME WIDGETS, INC. Acme Widgets delivers.",
            "BY AND BETWEEN ⟦Company 1⟧. ⟦Company 1⟧ delivers.",
            id="capital_lead_words",
        ),
        pytest.param(
            "Acme Widgets (UK) Ltd signs. Acme Widgets delivers.",
            "⟦Company 1⟧ signs. ⟦Company 1⟧ delivers.",
            id="bracket_ltd",
        ),
        pytest.param(
            "Acme Widgets (Holdings) Limited signs. Acme Widgets delivers.",
            "⟦Company 1⟧ signs. ⟦Company 1⟧ delivers.",
            id="bracket_limited",
        ),
        pytest.param(
            "Acme Widgets (Shanghai) Co., Ltd. signs. Acme Widgets delivers.",
            "⟦Company 1⟧. signs. ⟦Company 1⟧ delivers.",
            id="bracket_co_ltd",
        ),
        pytest.param(
            "Acme Widgets Co Ltd signs. Acme Widgets delivers.",
            "⟦Company 1⟧ signs. ⟦Company 1⟧ delivers.",
            id="co_ltd",
        ),
        pytest.param(
            "Acme Widgets， Ltd signs. Acme Widgets delivers.",
            "⟦Company 1⟧ signs. ⟦Company 1⟧ delivers.",
            id="full_width_comma",
        ),
    ],
)
def test_the_rule_hides_the_company_and_its_short_name(text: str, expected: str) -> None:
    assert sent(text) == expected


# Guards: these pass before and after S9-M2-T5.
@pytest.mark.parametrize(
    "text",
    [
        "IN NO EVENT SHALL LIABILITY BE LIMITED.",
        "THE SERVICES ARE LIMITED TO THE FEES.",
        "THE TERMS ARE INCORPORATED HEREIN.",
    ],
)
def test_capital_clause_words_are_not_a_company(text: str) -> None:
    assert sent(text) == text
```

Then change these two expected values, which the owner accepted (question 11).

```diff
--- a/src/clause_tracer/privacy/tests/test_short_names.py
+++ b/src/clause_tracer/privacy/tests/test_short_names.py
@@ -46,7 +46,11 @@
         ),
         pytest.param("Contractor, Inc. signs. Contractor pays.", [], id="role_word"),
         pytest.param("England Ltd signs. England pays.", [], id="listed_place"),
-        pytest.param("Beta (Shanghai) Co, Ltd signs. Co pays.", [], id="only_an_ending"),
+        pytest.param(
+            "Beta (Shanghai) Co, Ltd signs. Co pays.",
+            [("Beta", 0, 4), ("Beta (Shanghai)", 0, 15)],
+            id="bracket_before_endings",
+        ),
         pytest.param("Rose, Inc. signs. Rose pays.", [], id="common_word"),
     ],
 )
--- a/src/clause_tracer/privacy/tests/test_people.py
+++ b/src/clause_tracer/privacy/tests/test_people.py
@@ -271,12 +271,12 @@
     ]
 
 
-def test_a_capital_ending_leaves_the_name_a_person() -> None:
-    person = PlaceholderKind.PERSON
+def test_a_capital_ending_makes_the_name_a_company() -> None:
+    company = PlaceholderKind.COMPANY
     assert found_kinds("Signed by Beta Gadgets, INC.") == [
-        ("Beta", 10, 14, person),
-        ("Beta Gadgets", 10, 22, person),
-        ("Gadgets", 15, 22, person),
+        ("Beta", 10, 14, company),
+        ("Beta Gadgets", 10, 22, company),
+        ("Gadgets", 15, 22, company),
     ]
 
 
```

- Done when: `scripts/check.sh` exits 0.
- Rules: T11.
- Depends on: S9-M2-T4, questions 8 and 11.

#### S9-M2-T6: a company name after a table tab (`privacy`)

- Build: apply this change. The finder then reads the whole match as before, and also the part after the last tab, so nothing is hidden less than before.

```diff
--- a/src/clause_tracer/privacy/companies.py
+++ b/src/clause_tracer/privacy/companies.py
@@ -136,14 +136,20 @@
         words = [
             (start + word.start(), word.group()) for word in re.finditer(r"\S+", text[start:end])
         ]
-        first = _name_start([word for _, word in words])
-        if first is None:
-            continue
-        suggestions.append(
-            PiiSuggestion(
-                span=Span(start=words[first][0], end=end),
-                kind=PlaceholderKind.COMPANY,
-                source=PiiSource.RULE,
+        candidates = [words]
+        # A name can follow another table cell: also read the last cell alone.
+        last_cell = text.rfind("\t", start, end) + 1
+        if last_cell:
+            candidates.append([word for word in words if word[0] >= last_cell])
+        for candidate in candidates:
+            first = _name_start([word for _, word in candidate])
+            if first is None:
+                continue
+            suggestions.append(
+                PiiSuggestion(
+                    span=Span(start=candidate[first][0], end=end),
+                    kind=PlaceholderKind.COMPANY,
+                    source=PiiSource.RULE,
+                )
             )
-        )
     return unique_sorted(suggestions)
```

- Files: `privacy/companies.py`, `privacy/tests/test_name_gaps.py`.
- Tests first: in `privacy/tests/test_name_gaps.py`, add this line as the last case of `test_the_rule_hides_the_company_and_its_short_name`.

```python
        pytest.param(
            "Fee\tAcme Widgets Ltd. Acme Widgets delivers.",
            "⟦Company 1⟧. ⟦Company 1⟧ delivers.",
            id="after_a_tab",
        ),
```

- Done when: `scripts/check.sh` exits 0.
- Rules: T11.
- Depends on: S9-M2-T5, question 9.

#### S9-M2-T7: the docs

- Build:
  - In the `privacy` README, under "Short names of found companies", replace "The same name without its last ending is then hidden too" by "The same name without its endings is then hidden too, also without a part in brackets".
  - Under "Rules", add these three paragraphs:
    - "**Look-alike letters.** In a word that mixes alphabets, each Cyrillic or Greek letter that looks like a Latin one is read as that letter when `privacy` searches. Outside a placeholder, the sent text keeps the letters of the contract."
    - "**Typed companies.** A typed party is a company when its name ends in a company ending: one of `EXTENDED_COMPANY_SUFFIXES`, or `llc`, `llp`, `plc`, `sa`, `sarl`, `bv` or `nv` written with dots. Its name without any ending, and without a part in brackets, is also a form of it."
    - "**The company finder.** An ending can be in capitals, a part in brackets can stand before it, and the part of a name after a tab is also read on its own."
  - In its known limits, remove the bullet that starts "An ending in capitals (`INC`)", the bullet that starts "With a typed party that is read as a person" and the bullet that starts "A name spelled with a look-alike letter".
  - Add these known limits:
    - A word written wholly in Cyrillic or Greek letters is not read as Latin. Only a word that mixes alphabets is.
    - The detector reads the contract as it is, with its look-alike letters.
    - The detector marks some ordinary words and table rows as names (on the sample: "Agreement", "Time", "VAT", "Schedule"). The app has no filter for them (question 10).
    - `LIMITED` or `INCORPORATED` in capitals after a word that is not on the list reads as an ending.
    - A heading or role word in capitals can stay inside a company name (`ADDENDUM TO`, `CEO`), so the name without it can stay readable.
    - A web-style name (`BETA.COM, INC.`) is read from the part after the dot, so the part before the dot stays readable.
    - The ending `Limited Liability Company`, spelled out, is not read.
  - In [the one list](README.md#open-privacy-faults), replace the whole text under the heading "Open privacy faults" by "None. Stage 9 fixed the four faults found on 27 Nov 2026." Keep the heading, because plans link to it.
  - In the same file, under "Known limits by module", add one line to `privacy`: "Look-alike letters in a word of one alphabet, a heading word inside a long company name in capitals, web-style company names, `Limited Liability Company` spelled out, and ordinary words that the detector marks as names."
- Files: `src/clause_tracer/privacy/README.md`, `docs/plans/README.md`.
- Tests first: none.
- Done when: `scripts/check.sh` exits 0.
- Rules: S3.
- Depends on: S9-M2-T5, S9-M2-T6.

#### S9-M2-T8: try the names (Owner)

- Build: make the invented contract below with this command. It writes the file `/tmp/t8.txt`. The second "Jane" in section 4 holds a Cyrillic "a", so use the command and do not type the text.

```bash
printf 'Services Agreement\n\n1. Parties\nThis agreement is made between Brightline Studio Corporation and DELTA SHAPES, INC.\n\n2. Services\nBrightline Studio designs the pages. Delta Shapes pays for them.\n\n3. Hosting\nCorner Mill (Holdings) Limited hosts the pages. Corner Mill sends a report.\n\n4. Contact\nSend each notice to Jane Roe. J\xd0\xb0ne Roe answers each notice.\n' > /tmp/t8.txt
```

  Then run `review` with the starter playbook:

```bash
.venv/bin/uv run python -m clause_tracer.cli review --input /tmp/t8.txt --playbook src/clause_tracer/cli/starters/freelancer-v1.ctplaybook
```

  Then run `privacy --review ID --party`, with the review ID that `review` printed. Type `Brightline Studio Corporation` as your name and `Delta Shapes Inc.` as the other name. Leave each address empty.
- Files: none.
- Tests first: none.
- Done when: `review` warns about look-alike letters; the list holds Brightline Studio, Delta Shapes and Corner Mill, each as one company, and Jane Roe as one person with two places; none of these names is readable in the text to be sent. The detector can add other words, which you can untick. The owner says the list is right, or names what is wrong.
- Rules: T11.
- Depends on: S9-M2-T7.

## 6. Open questions

| # | Question | Needed by task | Recommendation | Answer | Decided by |
| --- | --- | --- | --- | --- | --- |
| 1 | Where must the app look for words that may be a name and have no clue around them? | S9-M1-T3 | In the first 1,500 characters, where the parties are. On 12 public contracts, the whole text gave 70 such marks and the opening gave 15 | Yes, accept it: the first 1,500 characters only (11 Dec 2026) | Owner |
| 2 | Must the user type the party details before the list can be confirmed? | S9-M1-T7 | Yes. The app then replaces every copy of each party's name | Yes, accept it (11 Dec 2026) | Owner |
| 3 | Must `send` refuse when the list changed after it was confirmed? | S9-M1-T12 | Yes. Else an added name can go out unreplaced | Yes, accept it (11 Dec 2026) | Owner |
| 4 | May the design get one new kind of saved record, one for each change to the list? | S9-M1-T1 | Yes. Records are added and never edited, as the design already requires | Yes, accept it (11 Dec 2026) | Owner |
| 5 | Are the words of task S9-M1-T4 right? | S9-M1-T4 | Yes | Yes, accept the words and the option names (11 Dec 2026) | Owner |
| 6 | The user adds one word with a capital, such as "Services" in the sample. 15 places have a capital and are replaced. One place reads "similar services". Must the app replace that one too? | S9-M1-T2 | No. Else a name such as "Mark" also removes the verb "mark" from the text. This answer covers the contract only: in your playbook text and rewrite instructions, a one-word name is already replaced in any case (stage 8) | Yes, accept it: a word typed with a capital replaces only the places with a capital (11 Dec 2026) | Owner |
| 7 | Which endings make a typed company? Today `Beta Gadgets Corporation` is read as a person, and "Gadgets" stays readable | S9-M2-T3 | `Corporation`, `Incorporated`, `LP`, `Srl`, `SpA`, `Oy`, `KG`, `UG`, `Pte`, and endings with dots such as `L.L.C.` and `S.A.` This changes the answer to question 2 of stage 4 | Yes, accept it (11 Dec 2026) | Owner |
| 8 | After which words is `LIMITED` or `INCORPORATED` in capitals not a company ending? And which words in capitals are cut from the front of a name? | S9-M2-T5 | Not an ending after: a, an, and, any, are, as, be, being, expressly, further, is, not, or, shall, solely, strictly, the, this, to, was, were. Cut from the front: the lead words that the finder has today (such as "The", "If", "Pay"), now in any case, and also and, among, between, by, of. Without the first list, "LIABILITY BE LIMITED" is replaced as a company | Yes, accept both lists (11 Dec 2026) | Owner |
| 9 | Must the finder also read a company name after a tab, as in a table row? Today `Fee`, tab, `Acme Ltd` leaves a later "Acme" readable. This gap is new and is not one of the four | S9-M2-T6 | Yes. It only hides more | Yes, accept it (11 Dec 2026) | Owner |
| 10 | The detector replaces some ordinary words of the sample, such as "Agreement", "Time" and "VAT". Must the app filter them? | none | No. You can untick them (part 1). A filter can also leave a real name readable. Record it as a known limit | Yes, no filter (11 Dec 2026) | Owner |
| 11 | May four older tests get new expected values? Old, then new: `Acme LP` is not a company, then it is one; a typed `Beta Gadgets Corporation` hides nothing more, then "Beta Gadgets" is hidden; `Beta (Shanghai) Co, Ltd` gives no short name, then "Beta" and "Beta (Shanghai)"; `Signed by Beta Gadgets, INC.` gives a person, then a company | S9-M2-T3, S9-M2-T5 | Yes | Yes, accept the four new expected results (11 Dec 2026) | Owner |

## 7. Done when

- The contract suite passes on saved bodies, and the first real run on the sample contract is made on the cheap model, only after the owner says go (system design 15.9).

## 8. Change log

| Date | Change | Why |
| --- | --- | --- |
| 11 Dec 2026 | Draft with milestone 1 | Planning |
| 11 Dec 2026 | Milestone 2 written. S9-M1-T1 also lists `PrivacyCorrection.texts` in `test_written_by.py` | A test run of milestone 2 on the code of milestone 1 showed that S9-M1-T1 could not pass its checks without it |
| 11 Dec 2026 | S9-M1-T1 gives the exact rows for the `core` README and system design 3.4, and the command that sorts the imports | The same test run |

## 9. Notes for the next stage

Not yet.

## 10. Deviations

None yet.
