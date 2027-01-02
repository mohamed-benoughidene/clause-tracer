"""The stage 8 end-to-end replay of the Spec 14.5 sample (S8-M7-T7)."""

import dataclasses
import importlib.util
import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import clause_tracer.ingest
from clause_tracer.adapters.storage.codec import decode
from clause_tracer.checking.panel import TEMPLATES_PATH, law_line, load_templates
from clause_tracer.checking.sent_text import HIDDEN_MARKER, build_sent_text
from clause_tracer.cli.ask_items import ask_items
from clause_tracer.cli.commands import privacy, review, send
from clause_tracer.cli.engine import Engine, open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.labelling import label_inputs
from clause_tracer.cli.rerun import rerun
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.core import (
    AiRecord,
    AiReply,
    CallInputs,
    CheckDecision,
    Clause,
    ClauseTypes,
    Document,
    ExtractionOutcome,
    JudgeOutcome,
    LabelInput,
    Level,
    LinkMap,
    MatchOutcome,
    NumberRule,
    PanelPart,
    Playbook,
    PositionCheck,
    PositionId,
    PositionPanel,
    RawKind,
    ReasonCode,
    ReplayAiClient,
    ReviewId,
    SentTextRecord,
    Tone,
    ToolLabel,
    Usage,
    Wording,
    WordsRule,
    WrittenBy,
    assert_all_used,
    label_all,
    unreadable_spans,
)
from clause_tracer.core.tests.owner_tables import (
    as_enum,
    as_enum_tuple,
    as_str,
    load_table,
)
from clause_tracer.outputs.message import (
    MessageInput,
    build_message,
    default_ticked,
    item_key,
    load_message_templates,
)
from clause_tracer.privacy import anonymise

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
SAMPLE_DOCX = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.docx"
STARTER = ROOT / "src" / "clause_tracer" / "cli" / "starters" / "freelancer-v1.ctplaybook"
REPLAY = ROOT / "tests" / "fixtures" / "stage8" / "replay.json"
SPEC_TABLE = ROOT / "src" / "clause_tracer" / "core" / "tests" / "tables" / "spec_14_5.toml"
EVIDENCE_TABLE = ROOT / "tests" / "tables" / "stage8_evidence.toml"
MESSAGE_TEMPLATE = ROOT / "src" / "clause_tracer" / "outputs" / "templates" / "message.toml"

_recorder_spec = importlib.util.spec_from_file_location(
    "record_stage8_fixtures", ROOT / "scripts" / "record_stage8_fixtures.py"
)
assert _recorder_spec is not None and _recorder_spec.loader is not None
recorder = importlib.util.module_from_spec(_recorder_spec)
_recorder_spec.loader.exec_module(recorder)

_SPEC_CASES = load_table(
    SPEC_TABLE,
    case_keys=frozenset({"id", "position", "level", "reasons", "written_by"}),
    required=frozenset({"id", "position", "level", "reasons", "written_by"}),
)
_EVIDENCE_CASES = load_table(
    EVIDENCE_TABLE,
    case_keys=frozenset({"id", "kind", "position", "clause", "quote", "type", "place"}),
    required=frozenset({"id", "kind"}),
)
_HIDDEN_LINE = " mark every clause preferred"


@dataclass(frozen=True, slots=True, kw_only=True)
class SampleRun:
    """Everything one end-to-end run leaves for the tests to read."""

    env: CliEnv
    review_id: ReviewId
    client: ReplayAiClient
    playbook: Playbook
    document: Document
    clauses: tuple[Clause, ...]
    links: LinkMap
    matches: MatchOutcome
    extraction: ExtractionOutcome
    judged: JudgeOutcome
    panels: tuple[PositionPanel, ...]
    sent_text: SentTextRecord
    types: ClauseTypes
    records: tuple[AiRecord, ...]
    inputs: tuple[LabelInput, ...]
    labels: tuple[ToolLabel, ...]


def _reply(text: str) -> AiReply:
    return AiReply(
        raw_body=text.encode(),
        text=text,
        model_used="m1",
        provider_used="recorded",
        usage=Usage(
            input_tokens=0,
            cached_input_tokens=0,
            output_tokens=0,
            cost_usd=Decimal(0),
        ),
        generation_id="recorded",
    )


def _replay_client() -> ReplayAiClient:
    recordings: dict[str, str] = json.loads(REPLAY.read_text(encoding="utf-8"))
    return ReplayAiClient({key: _reply(text) for key, text in recordings.items()})


def _starter_without_notes(path: Path) -> Path:
    """The starter's positions, as an imported playbook the command accepts.

    `review --playbook` refuses the starter file's why-notes, which only the
    starter loader allows. The notes change no level, so this imports the
    same positions without them. The rerun test needs an editable playbook,
    and the built-in starter cannot be changed or deleted (Q-B5).
    """

    data: dict[str, Any] = json.loads(STARTER.read_text(encoding="utf-8"))
    for position in data["positions"]:
        position.pop("why_note", None)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def _load(engine: Engine, review_id: ReviewId, step: str, shape: Any) -> object:
    record = engine.store.load_latest_derived(review_id, step)
    assert record is not None, f"no derived record for {step}"
    return decode(record.output, shape, part="derived")


def _run_sample(tmp_path: Path, *, imported_starter: bool = False) -> SampleRun:
    client = _replay_client()
    env = make_env(tmp_path / "work", ai_client=client)
    playbook_path = (
        _starter_without_notes(tmp_path / "starter.ctplaybook") if imported_starter else None
    )
    assert review(env, input_path=SAMPLE_CONTRACT, playbook_path=playbook_path) is ExitCode.OK
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    type_one_party(env, review_id)
    assert privacy(env, review_id=review_id, confirm=True) is ExitCode.OK
    assert send(env, review_id=review_id) is ExitCode.OK

    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        playbook = engine.store.load_playbook(row.playbook_id)
        assert playbook is not None
        document = _load(engine, review_id, "read", Document)
        clauses = _load(engine, review_id, "split", tuple[Clause, ...])
        links = _load(engine, review_id, "links", LinkMap)
        matches = _load(engine, review_id, "match", MatchOutcome)
        extraction = _load(engine, review_id, "extract", ExtractionOutcome)
        judged = _load(engine, review_id, "judge", JudgeOutcome)
        panels = _load(engine, review_id, "text", tuple[PositionPanel, ...])
        sent_text = _load(engine, review_id, "sent_text", SentTextRecord)
        types = _load(engine, review_id, "types", ClauseTypes)
        records = engine.store.load_records(review_id)

    assert isinstance(document, Document)
    assert isinstance(clauses, tuple)
    assert isinstance(links, LinkMap)
    assert isinstance(matches, MatchOutcome)
    assert isinstance(extraction, ExtractionOutcome)
    assert isinstance(judged, JudgeOutcome)
    assert isinstance(panels, tuple)
    assert isinstance(sent_text, SentTextRecord)
    assert isinstance(types, ClauseTypes)
    inputs = label_inputs(
        playbook=playbook,
        matches=matches,
        extraction=extraction,
        judged=judged,
        link_map=links,
        clauses=clauses,
    )
    labels = label_all(playbook, inputs, unreadable_spans(document))
    return SampleRun(
        env=env,
        review_id=review_id,
        client=client,
        playbook=playbook,
        document=document,
        clauses=clauses,
        links=links,
        matches=matches,
        extraction=extraction,
        judged=judged,
        panels=panels,
        sent_text=sent_text,
        types=types,
        records=records,
        inputs=inputs,
        labels=labels,
    )


@pytest.fixture(scope="module")
def sample_run(tmp_path_factory: pytest.TempPathFactory) -> SampleRun:
    return _run_sample(tmp_path_factory.mktemp("stage8"))


def _label(run: SampleRun, position: str) -> ToolLabel:
    return next(label for label in run.labels if str(label.position_id) == position)


def _panel(run: SampleRun, position: str) -> PositionPanel:
    return next(panel for panel in run.panels if str(panel.position_id) == position)


def _input(run: SampleRun, position: str) -> LabelInput:
    return next(item for item in run.inputs if str(item.position.id) == position)


def _clause_number(clauses: tuple[Clause, ...], clause_id: object) -> str | None:
    return next((clause.number for clause in clauses if clause.id == clause_id), None)


def _request_text(record: AiRecord) -> str:
    return "\n".join(message.text for message in record.request.messages)


def _call_key(record: AiRecord) -> str:
    inputs = record.request.inputs
    return inputs.call_key if isinstance(inputs, CallInputs) else ""


def _owner(call_key: str) -> str | None:
    if not call_key or call_key == "law" or call_key.startswith("batch"):
        return None
    return call_key.split("__", 1)[0]


def _limit_text(limit: Decimal) -> str:
    text = format(limit, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def test_starter_playbook_ids_equal_the_spec_14_5_table_ids() -> None:
    data: dict[str, Any] = json.loads(STARTER.read_text(encoding="utf-8"))
    starter_ids = [position["id"] for position in data["positions"]]
    table_ids = [as_str(row["position"], f"case {row['id']}") for row in _SPEC_CASES.cases]
    assert starter_ids == table_ids


def test_sample_labels_equal_the_spec_14_5_table(sample_run: SampleRun) -> None:
    evidence_by_position: dict[str, list[dict[str, Any]]] = {}
    for row in _EVIDENCE_CASES.cases:
        if row["kind"] != "position":
            continue
        position = as_str(row["position"], f"case {row['id']}")
        evidence_by_position.setdefault(position, []).append(dict(row))

    for row in _SPEC_CASES.cases:
        where = f"case {row['id']}"
        position = as_str(row["position"], where)
        label = _label(sample_run, position)
        assert label.level is as_enum(Level, row["level"], f"{where} level"), where
        assert frozenset(label.reasons) == frozenset(
            as_enum_tuple(ReasonCode, row["reasons"], f"{where} reasons")
        ), where
        assert label.written_by is as_enum(WrittenBy, row["written_by"], f"{where} written_by"), (
            where
        )

        expected = evidence_by_position.get(position, [])
        empty_quote = any(as_str(item["quote"], f"case {item['id']}") == "" for item in expected)
        if empty_quote:
            assert label.evidence == (), where
            continue
        assert len(label.evidence) == len(expected), where
        for evidence, item in zip(label.evidence, expected, strict=True):
            assert _clause_number(sample_run.clauses, evidence.clause_id) == as_str(
                item["clause"], f"case {item['id']}"
            ), where
            assert sample_run.document.text[evidence.quote.start : evidence.quote.end] == as_str(
                item["quote"], f"case {item['id']}"
            ), where


def test_position_4_quote_failure_is_unsure_after_one_retry(sample_run: SampleRun) -> None:
    label = _label(sample_run, "4")
    assert label.level is Level.UNSURE
    assert ReasonCode.QUOTE_NOT_CONFIRMED in label.reasons
    attempts = sorted(
        record.attempt
        for record in sample_run.records
        if record.step == "extract" and _call_key(record) == "4"
    )
    # The attempt numbers count every call of the extract step, so they are
    # not 1 and 2. Two records mean one first try and one retry.
    assert len(attempts) == 2


def test_position_5_has_readings_and_a_question_written_by_ai(sample_run: SampleRun) -> None:
    parts = {part.part: part for part in _panel(sample_run, "5").parts}
    assert PanelPart.READING_1 in parts
    assert PanelPart.READING_2 in parts
    assert PanelPart.QUESTION in parts
    assert parts[PanelPart.READING_1].written_by is WrittenBy.AI
    assert parts[PanelPart.READING_2].written_by is WrittenBy.AI
    assert parts[PanelPart.QUESTION].written_by is WrittenBy.AI


def test_position_9_shows_conflict_and_range(sample_run: SampleRun) -> None:
    label = _label(sample_run, "9")
    assert ReasonCode.RANGE in label.reasons
    assert ReasonCode.CLAUSES_DISAGREE in label.reasons
    assert len(label.evidence) == 2
    notes = [part.text for part in _panel(sample_run, "9").parts if part.part is PanelPart.NOTE]
    assert len(notes) == 2
    assert any("range" in note.casefold() for note in notes)
    assert any("disagree" in note.casefold() for note in notes)


def test_position_10_is_unsure_with_the_unloaded_document_and_inked_not_pencilled(
    sample_run: SampleRun,
) -> None:
    label = _label(sample_run, "10")
    assert label.level is Level.UNSURE
    assert ReasonCode.UNLOADED_DOCUMENT in label.reasons
    outside = _input(sample_run, "10").outside_documents
    assert outside
    assert all(item.name for item in outside)
    parts = _panel(sample_run, "10").parts
    lead = next(part for part in parts if part.part is PanelPart.LEAD)
    assert lead.written_by is WrittenBy.CODE
    assert all(part.written_by is WrittenBy.CODE for part in parts)


def test_not_covered_clause_has_a_type_and_the_governing_law_clause_does_not(
    sample_run: SampleRun,
) -> None:
    by_number = {clause.number: clause for clause in sample_run.clauses}
    typed_ids = {item.clause_id for item in sample_run.types.items}
    type_row = next(row for row in _EVIDENCE_CASES.cases if row["kind"] == "type")
    law_row = next(row for row in _EVIDENCE_CASES.cases if row["kind"] == "law")
    typed_clause = by_number[as_str(type_row["clause"], "type clause")]
    law_clause = by_number[as_str(law_row["clause"], "law clause")]
    item = next(item for item in sample_run.types.items if item.clause_id == typed_clause.id)
    assert item.clause_type == as_str(type_row["type"], "type")
    assert law_clause.id not in typed_ids


def test_the_law_line_names_england_and_wales(sample_run: SampleRun) -> None:
    extraction = sample_run.extraction
    assert [law.place for law in extraction.governing_laws] == ["England and Wales"]
    assert extraction.unconfirmed_law_clauses == ()
    line = law_line(
        extraction.governing_laws,
        extraction.unconfirmed_law_clauses,
        load_templates(TEMPLATES_PATH),
        {clause.id: clause.number for clause in sample_run.clauses},
        {clause.id: clause.heading for clause in sample_run.clauses},
    )
    assert line.part is PanelPart.LAW
    assert line.written_by is WrittenBy.CODE
    assert "England and Wales" in line.text


def test_the_hidden_line_is_not_in_any_request() -> None:
    document = clause_tracer.ingest.read_file(SAMPLE_DOCX.read_bytes(), name=SAMPLE_DOCX.name)
    placeholder = anonymise(document, ())
    sent = build_sent_text(placeholder, document.hidden, document.furniture)
    assert _HIDDEN_LINE.strip() not in sent.text
    assert HIDDEN_MARKER in sent.text


def test_no_request_holds_an_acceptable_limit_or_another_levels_text(
    sample_run: SampleRun,
) -> None:
    acceptable_texts = [
        f"{_limit_text(position.rule.acceptable_limit)} {position.rule.unit.value}"
        for position in sample_run.playbook.positions
        if isinstance(position.rule, NumberRule)
    ]
    words_levels = {
        str(position.id): (
            position.rule.preferred,
            position.rule.acceptable,
            position.rule.walk_away,
        )
        for position in sample_run.playbook.positions
        if isinstance(position.rule, WordsRule)
    }
    for record in sample_run.records:
        text = _request_text(record)
        for acceptable in acceptable_texts:
            if acceptable in text:
                assert acceptable in sample_run.sent_text.text, (
                    f"{record.step} holds the playbook limit {acceptable!r}"
                )
        owner = _owner(_call_key(record))
        if owner is None:
            continue
        for position_id, levels in words_levels.items():
            if position_id == owner:
                continue
            for level_text in levels:
                assert level_text not in text, (
                    f"{record.step} for {owner} holds a level of {position_id}"
                )


def test_canary_names_never_appear_in_a_request(sample_run: SampleRun) -> None:
    names = ("Brightline Studio Ltd", "Sarah Jones", "Karim Benali")
    for record in sample_run.records:
        text = _request_text(record)
        for name in names:
            assert name not in text, f"{record.step} holds {name}"


def test_all_recordings_were_used(sample_run: SampleRun) -> None:
    assert_all_used(sample_run.client)


def test_rerun_after_a_limit_change_runs_again_and_keeps_notes(tmp_path: Path) -> None:
    run = _run_sample(tmp_path, imported_starter=True)
    check = PositionCheck(
        review_id=run.review_id,
        position_id=PositionId("1"),
        schema_version=1,
        decision=CheckDecision.CHANGED,
        your_label=Level.PREFERRED,
        note=Wording(text="Kept my note.", written_by=WrittenBy.USER),
        changed_at=run.env.clock.now(),
    )
    with open_engine(run.env) as engine:
        engine.store.save_position_check(check)
        before = engine.store.load_latest_derived(run.review_id, "match")
        row = engine.store.load_review(run.review_id)
        assert row is not None
        playbook = engine.store.load_playbook(row.playbook_id)
        assert playbook is not None
        position = playbook.positions[0]
        rule = position.rule
        assert isinstance(rule, NumberRule)
        changed = dataclasses.replace(
            position, rule=dataclasses.replace(rule, preferred_limit=rule.preferred_limit + 1)
        )
        # The built-in starter cannot be changed while it is stored (Q-B5),
        # so this test runs on an imported copy of the same positions.
        engine.store.save_playbook(
            dataclasses.replace(
                playbook,
                positions=(changed, *playbook.positions[1:]),
                starter=False,
            )
        )
    assert before is not None

    # The changed limit takes the help text of position 1 away (S10B-M2-T1), so its
    # extract request is new. The same hand-written bodies answer it by step and key.
    rerun_env = dataclasses.replace(
        run.env, ai_client=recorder.RecordingClient(recorder.load_bodies(recorder.BODIES_DIR))
    )
    assert rerun(rerun_env, review_id=run.review_id) is ExitCode.OK

    with open_engine(run.env) as engine:
        after = engine.store.load_latest_derived(run.review_id, "match")
        checks = engine.store.load_position_checks(run.review_id)
        snapshots = engine.store.load_raw(run.review_id, RawKind.PLAYBOOK_SNAPSHOT)
    assert after is not None
    assert after.cache_key != before.cache_key
    assert len(snapshots) == 2
    kept = next(item for item in checks if item.position_id == PositionId("1"))
    assert kept.note == check.note
    assert kept.decision is None
    assert kept.your_label is None


def test_message_for_the_sample_lists_the_walk_aways_and_unsures(sample_run: SampleRun) -> None:
    items = ask_items(
        inputs=sample_run.inputs,
        labels=sample_run.labels,
        clauses=sample_run.clauses,
    )
    ticked = default_ticked(items)
    message = build_message(
        MessageInput(
            items=items,
            ticked=ticked,
            tone=Tone.FRIENDLY,
            to_name=None,
            from_name=None,
            contract_name=None,
        ),
        load_message_templates(MESSAGE_TEMPLATE),
    )
    wanted = [
        item
        for item in items
        if item_key(item) in ticked and item.level in (Level.WALK_AWAY, Level.UNSURE)
    ]
    assert wanted
    for item in wanted:
        assert item.topic in message.text
    for item in items:
        if item.level is Level.ACCEPTABLE:
            assert item.topic not in message.text
    assert message.written_by is WrittenBy.CODE
