"""The steps of a review (S6-M5-T6)."""

import hashlib
from pathlib import Path

import pytest

import clause_tracer.ingest
from clause_tracer.adapters.storage.codec import decode, encode
from clause_tracer.checking.prompts import load_prompt
from clause_tracer.checking.sent_text import build_sent_text
from clause_tracer.cli.events import StepFinished
from clause_tracer.cli.pipeline import (
    AI_STEP_NAMES,
    NoDetector,
    _clause_texts,
    _clauses_that_set,
    draft_steps,
    sent_steps,
)
from clause_tracer.cli.runner import RunDeps, run_steps
from clause_tracer.cli.starter import load_starter
from clause_tracer.cli.steps import StepCall
from clause_tracer.cli.tests.steps_for_tests import (
    NOW,
    CountingClient,
    RecordingSink,
    make_deps,
    make_row,
    never_cancelled,
)
from clause_tracer.core import (
    Clause,
    ClauseFix,
    ClauseFixKind,
    ClauseId,
    Document,
    Evidence,
    FileKind,
    InMemoryReviewStore,
    JudgedLevel,
    Level,
    LinkMap,
    PiiSuggestion,
    PlaceholderEntity,
    PlaceholderKind,
    PlaceholderText,
    PositionId,
    RawKind,
    RawRecord,
    ReasonCode,
    RecordId,
    ReviewCancelled,
    ReviewId,
    SentenceId,
    SentTextRecord,
    SourceFile,
    Span,
    ToolLabel,
    UnreadableFileError,
    WrittenBy,
)
from clause_tracer.ingest import read_file
from clause_tracer.privacy import PrivacyInput, anonymise

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
REVIEW = ReviewId("review-1")


class CountingReader:
    """Read a file in process, and count the calls."""

    def __init__(self) -> None:
        self.calls = 0
        self.names: list[str] = []

    def __call__(self, data: bytes, *, name: str) -> Document:
        self.calls += 1
        self.names.append(name)
        return read_file(data, name=name)


def _make_review() -> tuple[InMemoryReviewStore, ReviewId]:
    store = InMemoryReviewStore()
    store.create_review(make_row(str(REVIEW), name="developer-agreement.txt"))
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-1"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.SOURCE_FILE,
            payload=SAMPLE_CONTRACT.read_bytes(),
            saved_at=NOW,
        )
    )
    return store, REVIEW


def _run_draft(
    store: InMemoryReviewStore,
    reader: CountingReader,
    *,
    deps: RunDeps | None = None,
    events: RecordingSink | None = None,
    cancel: object = never_cancelled,
) -> dict[str, object]:
    chosen = deps or make_deps(store, events=events)
    steps = draft_steps(
        source_name="developer-agreement.txt",
        reader=reader,
        detector=NoDetector(),
    )
    return dict(run_steps(REVIEW, steps, chosen, cancel))  # type: ignore[arg-type]


def test_draft_steps_run_on_the_sample() -> None:
    store, _ = _make_review()
    reader = CountingReader()
    outputs = _run_draft(store, reader)
    assert set(outputs) == {"read", "split", "links", "find", "group"}
    assert isinstance(outputs["links"], LinkMap)
    assert outputs["links"].terms
    assert isinstance(outputs["group"], tuple)
    assert len(outputs["group"]) == 7
    assert reader.calls == 1


def test_draft_steps_run_once() -> None:
    store, _ = _make_review()
    reader = CountingReader()
    events = RecordingSink()
    deps = make_deps(store, events=events)
    _run_draft(store, reader, deps=deps)
    events.events.clear()
    _run_draft(store, reader, deps=deps)
    assert reader.calls == 1
    finished = [event for event in events.events if isinstance(event, StepFinished)]
    assert finished
    assert all(event.from_store for event in finished)


def test_already_read_document_is_used() -> None:
    store, _ = _make_review()
    reader = CountingReader()
    document = read_file(SAMPLE_CONTRACT.read_bytes(), name="developer-agreement.txt")
    deps = make_deps(store)
    steps = draft_steps(
        source_name="developer-agreement.txt",
        reader=reader,
        detector=NoDetector(),
        already_read=document,
    )
    run_steps(REVIEW, steps, deps, never_cancelled)
    assert reader.calls == 0


def test_terms_reach_privacy(monkeypatch: pytest.MonkeyPatch) -> None:
    store, _ = _make_review()
    seen: list[PrivacyInput] = []

    def recorder(
        case: PrivacyInput, detector: object, side_words: frozenset[str] = frozenset()
    ) -> tuple[PiiSuggestion, ...]:
        seen.append(case)
        return ()

    monkeypatch.setattr("clause_tracer.cli.pipeline.find_personal_data", recorder)
    outputs = _run_draft(store, CountingReader())
    assert isinstance(outputs["links"], LinkMap)
    assert seen[0].terms == outputs["links"].terms


def test_anonymise_reads_the_confirmed_list() -> None:
    store, _ = _make_review()
    reader = CountingReader()
    deps = make_deps(store, ai_client=CountingClient())
    outputs = _run_draft(store, reader, deps=deps)
    entities = outputs["group"]
    assert isinstance(entities, tuple)
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-confirmed"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.CONFIRMED_PLACEHOLDERS,
            payload=encode(entities),
            saved_at=NOW,
        )
    )
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-snapshot"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.PLAYBOOK_SNAPSHOT,
            payload=encode(load_starter()),
            saved_at=NOW,
        )
    )
    steps = sent_steps(
        source_name="developer-agreement.txt",
        reader=reader,
        detector=NoDetector(),
    )
    sent = run_steps(REVIEW, steps, deps, never_cancelled)
    text = sent["anonymise"]
    assert isinstance(text, PlaceholderText)
    assert "Person 1" in text.text
    assert "Karim Benali" not in text.text
    assert reader.calls == 1


def test_crashed_child_with_cancel_is_a_cancel() -> None:
    store, _ = _make_review()
    state = {"cancel": False}

    def crashing_reader(data: bytes, *, name: str) -> Document:
        state["cancel"] = True
        raise UnreadableFileError({"reason": "child_crashed"})

    deps = make_deps(store)
    steps = draft_steps(
        source_name="developer-agreement.txt",
        reader=crashing_reader,
        detector=NoDetector(),
    )
    with pytest.raises(ReviewCancelled) as raised:
        run_steps(REVIEW, steps, deps, lambda: state["cancel"])
    assert raised.value.context["step"] == "read"


def test_crashed_child_without_cancel_is_an_input_error() -> None:
    store, _ = _make_review()

    def crashing_reader(data: bytes, *, name: str) -> Document:
        raise UnreadableFileError({"reason": "child_crashed"})

    deps = make_deps(store)
    steps = draft_steps(
        source_name="developer-agreement.txt",
        reader=crashing_reader,
        detector=NoDetector(),
    )
    with pytest.raises(UnreadableFileError):
        run_steps(REVIEW, steps, deps, never_cancelled)


def test_no_detector_finds_nothing() -> None:
    assert NoDetector().find("Karim Benali, 14 Harbour Street") == ()


def test_entities_are_the_group_output() -> None:
    store, _ = _make_review()
    outputs = _run_draft(store, CountingReader())
    entities = outputs["group"]
    assert isinstance(entities, tuple)
    assert all(isinstance(entity, PlaceholderEntity) for entity in entities)


def test_split_step_changes_its_cache_key_when_a_fix_is_saved() -> None:
    store, _ = _make_review()
    deps = make_deps(store)
    before = _run_draft(store, CountingReader(), deps=deps)
    clauses = before["split"]
    assert isinstance(clauses, tuple)
    offset = clauses[1].span.start + 1
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-fix"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.CLAUSE_FIX,
            payload=encode(ClauseFix(kind=ClauseFixKind.SPLIT, offset=offset)),
            saved_at=NOW,
        )
    )

    after = _run_draft(store, CountingReader(), deps=deps)

    assert len(after["split"]) == len(clauses) + 1  # type: ignore[arg-type]


def test_the_find_step_is_version_4() -> None:
    steps = draft_steps(
        source_name="developer-agreement.txt",
        reader=read_file,
        detector=NoDetector(),
    )
    versions = {spec.name: spec.version for spec in steps}
    assert versions["find"] == 4


def test_other_steps_stay_version_1() -> None:
    steps = sent_steps(
        source_name="developer-agreement.txt",
        reader=read_file,
        detector=NoDetector(),
    )
    versions = {spec.name: spec.version for spec in steps}
    assert versions == {
        "read": 2,
        "split": 2,
        "links": 1,
        "find": 4,
        "group": 2,
        "anonymise": 1,
        "sent_text": 2,
        "match": 1,
        "extract": 2,
        "judge": 1,
        "text": 2,
        "types": 2,
    }


def test_prompt_steps_equal_the_prompts_behind_each_hash() -> None:
    prompts = {
        "match": (
            load_prompt("match_position", 3),
            load_prompt("match_clause", 2),
            load_prompt("match_pair", 3),
            load_prompt("match_pair", 4),
        ),
        "extract": (
            load_prompt("extract", 2),
            load_prompt("governing_law", 1),
        ),
        "judge": (load_prompt("judge", 3),),
        "text": (load_prompt("words_text", 1), load_prompt("vague_text", 1)),
        "types": (load_prompt("clause_type", 1),),
    }
    steps = sent_steps(
        source_name="developer-agreement.txt",
        reader=read_file,
        detector=NoDetector(),
    )
    for spec in steps:
        if spec.prompt_hash is None:
            continue
        used = prompts[spec.name]
        joined = hashlib.sha256(
            "".join(prompt.sha256 for prompt in used).encode("ascii")
        ).hexdigest()
        assert spec.prompt_hash == joined
        assert spec.prompt_steps == tuple(dict.fromkeys(prompt.step for prompt in used))


def _heading_document(text: str) -> Document:
    """One text document that holds the given heading line."""

    return Document(
        schema_version=1,
        source=SourceFile(name="case.txt", kind=FileKind.TEXT, sha256="0" * 64, size=len(text)),
        text=text,
        char_map=(),
        glyphs=(),
        pages=(),
        furniture=(),
        hidden=(),
        undecodable=(),
        tracked_changes=(),
        warnings=(),
    )


def _heading_call(text: str, entities: tuple[PlaceholderEntity, ...]) -> StepCall:
    """A step call whose one unnumbered clause has `text` as its heading."""

    document = _heading_document(text)
    placeholder = anonymise(document, entities)
    sent = build_sent_text(placeholder, document.hidden, document.furniture)
    clause = Clause(
        id=ClauseId("c1"),
        number=None,
        heading=text,
        level=1,
        parent_id=None,
        span=Span(start=0, end=len(text)),
        numbering_source="none",
        sentences=(),
    )
    return StepCall(
        review_id=REVIEW,
        raw={},
        outputs={
            "read": document,
            "split": (clause,),
            "anonymise": placeholder,
            "sent_text": SentTextRecord(
                text=sent.text,
                to_placeholder=sent.to_placeholder,
                to_placeholder_end=sent.to_placeholder_end,
            ),
        },
        ai=None,
        cancel=never_cancelled,
    )


def _entity(kind: PlaceholderKind, number: int, text: str, name: str) -> PlaceholderEntity:
    start = text.index(name)
    return PlaceholderEntity(
        id=f"{kind.value}-{number}",
        kind=kind,
        number=number,
        spans=(Span(start=start, end=start + len(name)),),
    )


def test_clause_heading_hides_known_names() -> None:
    text = "Signed for and on behalf of Brightline Studio Ltd by Sarah Jones, Director"
    entities = (
        _entity(PlaceholderKind.PERSON, 1, text, "Sarah Jones"),
        _entity(PlaceholderKind.COMPANY, 1, text, "Brightline Studio Ltd"),
    )
    heading = _clause_texts(_heading_call(text, entities))[0].heading
    assert "⟦Person 1⟧" in heading
    assert "⟦Company 1⟧" in heading
    assert "Sarah Jones" not in heading
    assert "Brightline Studio Ltd" not in heading


def test_clause_heading_hides_a_known_address() -> None:
    text = "Signed at 14 Harbour Street, Bristol"
    entities = (_entity(PlaceholderKind.ADDRESS, 1, text, "14 Harbour Street"),)
    heading = _clause_texts(_heading_call(text, entities))[0].heading
    assert "⟦Address 1⟧" in heading
    assert "14 Harbour Street" not in heading


def test_clause_heading_without_a_name_is_unchanged() -> None:
    heading = _clause_texts(_heading_call("Payment", ()))[0].heading
    assert heading == "Payment"


def test_old_stored_records_still_decode() -> None:
    old_label = ToolLabel(
        position_id=PositionId("1"),
        level=Level.UNSURE,
        reasons=(ReasonCode.HIDDEN_TEXT,),
        evidence=(),
        written_by=WrittenBy.CODE,
    )

    assert decode(encode(old_label), ToolLabel, part="label") == old_label


def test_ai_step_names_are_the_steps_with_a_call() -> None:
    steps = sent_steps(source_name="", reader=read_file, detector=NoDetector())

    with_call = frozenset(step.name for step in steps if step.prompt_hash is not None)
    assert with_call == AI_STEP_NAMES


def test_a_clause_that_holds_the_quote_counts_as_a_clause_that_set_the_level() -> None:
    quote = Evidence(
        clause_id=ClauseId("c2"),
        sentence_ids=(SentenceId("c2.s1"),),
        quote=Span(start=0, end=4),
        placed=True,
    )
    own = Evidence(
        clause_id=ClauseId("c1"),
        sentence_ids=(SentenceId("c1.s1"),),
        quote=Span(start=0, end=4),
        placed=True,
    )
    levels = (
        JudgedLevel(
            position_id=PositionId("1"),
            clause_id=ClauseId("c1"),
            evidence=quote,
            level=Level.ACCEPTABLE,
        ),
        JudgedLevel(
            position_id=PositionId("1"),
            clause_id=ClauseId("c1"),
            evidence=own,
            level=Level.ACCEPTABLE,
        ),
    )
    assert _clauses_that_set(levels) == (ClauseId("c1"), ClauseId("c2"))
