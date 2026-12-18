"""The `report` command: save a summary report of a finished review as a PDF (S11-M6-T5).

Input:   a review id, an output path, `force` and `include_notes`.
Output:  a PDF at the path; one line on standard output; notices on standard error.
Effects: reads the store; writes one file. No AI call, no network, no contract text on
         standard output (Spec 4.7, Spec 6.2).
"""

from pathlib import Path

from clause_tracer.cli.commands import LogFaults
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.report_file import write_report_file
from clause_tracer.cli.report_full_input import build_full_report_input
from clause_tracer.cli.report_input import build_report_input
from clause_tracer.cli.review_parts import load_review_parts
from clause_tracer.cli.words import plain_words
from clause_tracer.core import ReviewId, ReviewNotFoundError
from clause_tracer.outputs import (
    REPORT_TEMPLATES_PATH,
    add_written_by_mark,
    build_full_report,
    build_report,
    load_report_templates,
    render_pdf,
)

AUTHOR = "Clause Tracer"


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
        row = engine.store.load_review(review_id)
        if row is None:
            raise ReviewNotFoundError({"review_id": review_id})
        parts = load_review_parts(engine.store, review_id)
        if parts is None:
            raise CommandRefused("report_not_ready", {"id": review_id})
        report_input = build_report_input(
            parts,
            checks=engine.store.load_position_checks(review_id),
            suggestions=engine.store.load_suggestions(review_id),
            include_notes=include_notes,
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
    env.stdout.write(
        plain_words("report_saved", None, {"id": review_id, "file": str(output)}) + "\n"
    )
    env.stderr.write(plain_words("report_notice", None, {}) + "\n")
    if unchecked:
        env.stderr.write(plain_words("report_unchecked", None, {"count": unchecked}) + "\n")
    if rendered.missing_characters:
        env.stderr.write(
            plain_words("report_glyphs", None, {"count": len(rendered.missing_characters)}) + "\n"
        )
    env.stdout.flush()
    env.stderr.flush()
    return ExitCode.OK
