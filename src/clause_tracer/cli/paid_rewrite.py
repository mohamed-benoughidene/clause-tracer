"""The paid entry point of the stage 11 rewrite checks (S11-G-T1).

`python -m clause_tracer.cli.paid_rewrite --run-limit 0.07 --review <id> rewrite`
rewrites each clause whose stored label holds a walk-away or unsure position,
then rewrites the first one again with a short instruction.
`... message` rewrites the message once for each tone. It is not part of the
`clause-tracer` command. The outputs of the review are loaded with no AI client
first, so a stale stored step refuses with `sending_closed` and spends nothing.
Only the rewrite calls use a second engine, opened on the env of `with_guard`.
The tool prints ids, kinds, states and flag names only: no contract text, no AI
text, no name and no money figure (Spec 6.2).
"""

import argparse
import dataclasses
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

import clause_tracer.outputs
from clause_tracer.cli._wiring import build_cli_env
from clause_tracer.cli.ask_items import ask_items
from clause_tracer.cli.commands import _detector_for, _latest_parties, sent_steps_for
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.message_items import message_items
from clause_tracer.cli.message_rewrite import (
    MessageNotAllowed,
    MessageRewriteFailed,
    MessageRewritten,
    rewrite_message_with_ai,
)
from clause_tracer.cli.paid import ClientFactory, _limit, ledger_path, with_guard
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.review_parts import ReviewParts, load_review_parts
from clause_tracer.cli.rewrite import NotAllowed, SuggestionSaved, rewrite_with_ai
from clause_tracer.cli.rewrite_gate import GateNeedsConfirmation
from clause_tracer.cli.runner import RunDeps, run_steps
from clause_tracer.cli.spend_guard import SpendLedger
from clause_tracer.cli.words import message_line
from clause_tracer.core import (
    AiReply,
    AiRequest,
    CallInputs,
    CancelCheck,
    ClauseId,
    Level,
    MatchOutcome,
    Party,
    PiiDetector,
    PositionId,
    ReviewId,
    ReviewNotFoundError,
    Suggestion,
    SuggestionFlag,
    SuggestionState,
    Tone,
)
from clause_tracer.outputs import (
    AskItem,
    AskKind,
    MessageTemplates,
    item_key,
    load_message_templates,
)

TEMPLATES_FILE = Path(clause_tracer.outputs.__file__).parent / "templates" / "message.toml"
SHORTEN_INSTRUCTION = "Shorten it."
REWRITE_STEPS = ("rewrite", "message_rewrite")


class _RefusingAi:
    """Stands in for the missing AI client while stored steps are loaded.

    A fresh review calls it never. A stored step that is stale needs the AI,
    and this refuses it in words, so nothing is sent and nothing is spent.
    """

    def complete(self, request: AiRequest) -> AiReply:
        raise CommandRefused("sending_closed", {})


@dataclass(frozen=True, slots=True, kw_only=True)
class _Loaded:
    """The stored data that the rewrite calls read, loaded with no AI client."""

    review_id: ReviewId
    outputs: Mapping[str, object]
    parts: ReviewParts
    parties: tuple[Party, ...]
    suggestions: tuple[Suggestion, ...]


def _load(env: CliEnv, review_id: ReviewId) -> _Loaded:
    """Load the stored outputs and labels with no AI client."""

    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        if row is None:
            raise ReviewNotFoundError({"review_id": review_id})
        flag = env.new_cancel_flag()
        steps = sent_steps_for(env, engine, row)
        deps = dataclasses.replace(engine.deps, ai_client=_RefusingAi())
        outputs = run_steps(review_id, steps, deps, flag)
        parts = load_review_parts(engine.store, review_id)
        if parts is None:
            raise ValueError("the review has no stored labels")
        parties = _latest_parties(engine.store, review_id)
        suggestions = engine.store.load_suggestions(review_id)
    return _Loaded(
        review_id=review_id,
        outputs=outputs,
        parts=parts,
        parties=parties,
        suggestions=suggestions,
    )


@dataclass(slots=True)
class _Counts:
    """The counts printed after the rewrite set."""

    saved: int = 0
    checked: int = 0
    unsure: int = 0
    edit_not_applied: int = 0
    scan_failed: int = 0

    def add(self, result: SuggestionSaved | NotAllowed | GateNeedsConfirmation) -> None:
        if not isinstance(result, SuggestionSaved):
            return
        suggestion = result.suggestion
        self.saved += 1
        if suggestion.state is SuggestionState.CHECKED:
            self.checked += 1
        elif suggestion.state is SuggestionState.UNSURE:
            self.unsure += 1
        for flag in suggestion.flags:
            if flag is SuggestionFlag.EDIT_NOT_APPLIED:
                self.edit_not_applied += 1
            elif flag is SuggestionFlag.SCAN_FAILED:
                self.scan_failed += 1

    def line(self) -> str:
        return (
            f"counts saved={self.saved} checked={self.checked} unsure={self.unsure} "
            f"edit_not_applied={self.edit_not_applied} scan_failed={self.scan_failed}"
        )


def _rewrite_line(
    clause_id: ClauseId, result: SuggestionSaved | NotAllowed | GateNeedsConfirmation
) -> str:
    if isinstance(result, SuggestionSaved):
        suggestion = result.suggestion
        flags = ",".join(flag.value for flag in suggestion.flags) or "-"
        return f"rewrite {clause_id} saved {suggestion.state.value} {flags}"
    if isinstance(result, NotAllowed):
        return f"rewrite {clause_id} not_allowed {result.reason.value}"
    return f"rewrite {clause_id} needs_confirmation"


def _one_rewrite(
    loaded: _Loaded,
    *,
    clause_id: ClauseId,
    instruction: str | None,
    deps: RunDeps,
    detector: PiiDetector,
    cancel: CancelCheck,
    levels: Mapping[PositionId, Level],
    stream: TextIO,
    counts: _Counts,
) -> None:
    result = rewrite_with_ai(
        review_id=loaded.review_id,
        clause_id=clause_id,
        instruction=instruction,
        outputs=loaded.outputs,
        playbook=loaded.parts.playbook,
        matches=_match(loaded.outputs),
        levels=levels,
        parties=loaded.parties,
        deps=deps,
        detector=detector,
        cancel=cancel,
    )
    counts.add(result)
    stream.write(_rewrite_line(clause_id, result) + "\n")


def _rewrite_all(
    loaded: _Loaded,
    deps: RunDeps,
    detector: PiiDetector,
    cancel: CancelCheck,
    stream: TextIO,
) -> None:
    levels = {label.position_id: label.level for label in loaded.parts.labels}
    flagged = [
        label for label in loaded.parts.labels if label.level in (Level.WALK_AWAY, Level.UNSURE)
    ]
    wanted = {evidence.clause_id for label in flagged for evidence in label.evidence}
    targets = [clause for clause in loaded.parts.clauses if clause.id in wanted]
    counts = _Counts()
    for clause in targets:
        _one_rewrite(
            loaded,
            clause_id=clause.id,
            instruction=None,
            deps=deps,
            detector=detector,
            cancel=cancel,
            levels=levels,
            stream=stream,
            counts=counts,
        )
    if targets:
        _one_rewrite(
            loaded,
            clause_id=targets[0].id,
            instruction=SHORTEN_INSTRUCTION,
            deps=deps,
            detector=detector,
            cancel=cancel,
            levels=levels,
            stream=stream,
            counts=counts,
        )
    stream.write(counts.line() + "\n")


def _message_line(
    tone: Tone,
    result: MessageRewritten | MessageNotAllowed | MessageRewriteFailed | GateNeedsConfirmation,
) -> str:
    if isinstance(result, MessageRewritten):
        return f"message {tone.value} saved"
    if isinstance(result, MessageNotAllowed):
        return f"message {tone.value} not_allowed {result.reason.value}"
    if isinstance(result, MessageRewriteFailed):
        names = [problem.value for problem in result.refused.problems]
        names.extend(finding.value for finding in result.refused.findings)
        return f"message {tone.value} refused {','.join(names) or '-'}"
    return f"message {tone.value} needs_confirmation"


def _message_all(
    loaded: _Loaded,
    deps: RunDeps,
    detector: PiiDetector,
    cancel: CancelCheck,
    stream: TextIO,
    templates: MessageTemplates,
) -> None:
    label_items: tuple[AskItem, ...] = ask_items(
        inputs=loaded.parts.inputs, labels=loaded.parts.labels, clauses=loaded.parts.clauses
    )
    items = message_items(
        label_items=label_items,
        suggestions=loaded.suggestions,
        clauses=loaded.parts.clauses,
        text_of=lambda text: text,
    )
    ticked = frozenset(item_key(item) for item in items if item.kind is not AskKind.SUGGESTION)
    for tone in (Tone.FRIENDLY, Tone.FORMAL):
        result = rewrite_message_with_ai(
            review_id=loaded.review_id,
            label_items=label_items,
            suggestions=loaded.suggestions,
            ticked=ticked,
            tone=tone,
            to_name=None,
            from_name=None,
            contract_name=None,
            templates=templates,
            outputs=loaded.outputs,
            parties=loaded.parties,
            deps=deps,
            detector=detector,
            cancel=cancel,
        )
        stream.write(_message_line(tone, result) + "\n")


def _match(outputs: Mapping[str, object]) -> MatchOutcome:
    value = outputs.get("match")
    if not isinstance(value, MatchOutcome):
        raise TypeError("the match step did not return its outcome")
    return value


def _with_rewrite_inputs(env: CliEnv) -> CliEnv:
    """The env whose store can read back the AI records of the rewrite steps.

    The sent steps do not include the two rewrite prompts, so the input
    classes of the command do not hold them. The store needs one for each
    prompt step, or it cannot read a saved AI record.
    """

    extra = {name: CallInputs for name in REWRITE_STEPS if name not in env.input_classes}
    if not extra:
        return env
    return dataclasses.replace(env, input_classes={**env.input_classes, **extra})


def main(
    argv: Sequence[str] | None = None,
    *,
    env: CliEnv | None = None,
    client_factory: ClientFactory | None = None,
    ledger_file: Path | None = None,
) -> int:
    """Run one paid rewrite check. The keyword arguments are for tests."""

    parser = argparse.ArgumentParser(prog="python -m clause_tracer.cli.paid_rewrite", add_help=True)
    parser.add_argument("--run-limit", type=_limit, required=True)
    parser.add_argument("--review", required=True)
    parser.add_argument("command", choices=("rewrite", "message"))
    args = parser.parse_args(argv)
    chosen = _with_rewrite_inputs(env or build_cli_env())
    review_id = ReviewId(args.review)
    try:
        loaded = _load(chosen, review_id)
        ledger = SpendLedger(ledger_file or ledger_path())
        guarded = with_guard(chosen, args.run_limit, ledger, client_factory=client_factory)
        with open_engine(guarded) as engine:
            detector = _detector_for(guarded, engine, review_id)
            cancel = guarded.new_cancel_flag()
            if args.command == "rewrite":
                _rewrite_all(loaded, engine.deps, detector, cancel, chosen.stdout)
            else:
                templates = load_message_templates(TEMPLATES_FILE)
                _message_all(loaded, engine.deps, detector, cancel, chosen.stdout, templates)
    except CommandRefused as refusal:
        chosen.stderr.write(message_line(refusal.key, None, refusal.values) + "\n")
        return int(refusal.exit_code)
    return int(ExitCode.OK)


if __name__ == "__main__":
    sys.exit(main())
