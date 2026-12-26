"""The `report` command: save a summary report of a finished review as a PDF (S11-M6-T5).

Input:   a review id, an output path, `force` and `include_notes`.
Output:  a PDF at the path; one line on standard output; notices on standard error.
Effects: reads the store; writes one file. No AI call, no network, no contract text on
         standard output (Spec 4.7, Spec 6.2).
"""

from dataclasses import dataclass
from pathlib import Path

from clause_tracer.cli.commands import LogFaults, sent_steps_for
from clause_tracer.cli.engine import Engine, open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.report_file import write_report_file
from clause_tracer.cli.report_full_input import build_full_report_input
from clause_tracer.cli.report_input import build_report_input, report_private_mode
from clause_tracer.cli.review_parts import load_review_parts
from clause_tracer.cli.words import plain_words
from clause_tracer.core import ReviewId, ReviewNotFoundError
from clause_tracer.core.ai import step_modes
from clause_tracer.outputs import (
    REPORT_TEMPLATES_PATH,
    add_written_by_mark,
    build_full_report,
    build_report,
    load_report_templates,
    render_pdf,
)

AUTHOR = "Clause Tracer"


@dataclass(frozen=True, slots=True, kw_only=True)
class ReportOutcome:
    """The file that was written, and the notice keys it printed."""

    path: Path
    notices: tuple[str, ...]


def build_report_file(
    env: CliEnv,
    engine: Engine,
    *,
    review_id: ReviewId,
    output: Path,
    force: bool,
    include_notes: bool,
    full: bool,
) -> ReportOutcome:
    """Build and write one report, and print its notices to standard error.

    Input:   the env, an open engine, the review id, the output path, `force`,
             `include_notes` and whether the full format is wanted.
    Output:  the path written, and the notice keys printed: `report_notice`
             always, `report_unchecked` when a position is unchecked, and
             `report_glyphs` when the font could not draw a character.
    Raises:  ReviewNotFoundError; `report_not_ready`, `report_exists` and
             `report_folder_missing` as `CommandRefused`.
    Effects: writes one file, and the notices on standard error.
    """

    row = engine.store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    parts = load_review_parts(engine.store, review_id)
    if parts is None:
        raise CommandRefused("report_not_ready", {"id": review_id})
    ai_steps = frozenset(
        spec.name for spec in sent_steps_for(env, engine, row) if spec.prompt_hash is not None
    )
    modes = step_modes(engine.store.load_records(review_id), steps=ai_steps)
    report_input = build_report_input(
        parts,
        checks=engine.store.load_position_checks(review_id),
        suggestions=engine.store.load_suggestions(review_id),
        include_notes=include_notes,
        private_mode=report_private_mode(modes, row.privacy_mode),
    )
    templates = load_report_templates(REPORT_TEMPLATES_PATH)
    if full:
        document = build_full_report(build_full_report_input(parts, report_input), templates)
    else:
        document = build_report(report_input, templates)
    rendered = render_pdf(document, author=AUTHOR)
    pdf = add_written_by_mark(rendered.pdf, has_ai_text=document.has_ai_text)
    write_report_file(output, pdf, force=force)
    unchecked = sum(1 for item in report_input.items if item.decision is None) + sum(
        1 for gap in report_input.missing if gap.decision is None
    )
    notices = ["report_notice"]
    env.stderr.write(plain_words("report_notice", None, {}) + "\n")
    if unchecked:
        notices.append("report_unchecked")
        env.stderr.write(plain_words("report_unchecked", None, {"count": unchecked}) + "\n")
    if rendered.missing_characters:
        notices.append("report_glyphs")
        env.stderr.write(
            plain_words("report_glyphs", None, {"count": len(rendered.missing_characters)}) + "\n"
        )
    env.stderr.flush()
    return ReportOutcome(path=output, notices=tuple(notices))


def report(
    env: CliEnv,
    *,
    review_id: ReviewId,
    output: Path,
    force: bool,
    include_notes: bool,
    full: bool,
) -> ExitCode:
    """Save the summary report of one review.

    Order: load the pieces (a review that has not run every step is refused with
    `report_not_ready`); build the input; build and draw the report; add the mark
    when the report holds AI wording; write the file (`report_exists` and
    `report_folder_missing` refuse before anything is written); then print one line
    on standard output and the notices on standard error: the unencrypted-file
    notice always, the unchecked notice when a position is not checked, and the
    missing-character notice when the font could not draw a character.
    """

    with open_engine(env) as engine, LogFaults(engine.logger) as faults:
        faults.review_id = review_id
        outcome = build_report_file(
            env,
            engine,
            review_id=review_id,
            output=output,
            force=force,
            include_notes=include_notes,
            full=full,
        )
    env.stdout.write(
        plain_words("report_saved", None, {"id": review_id, "file": str(outcome.path)}) + "\n"
    )
    env.stdout.flush()
    return ExitCode.OK
