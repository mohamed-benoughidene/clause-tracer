"""The words of the command line (S6-M4-T7, Q-C0 to Q-C6).

One table, equal to ux-copy 4.19. Code writes these words; the AI never
does (AGENTS.md). A row with several variants gives each variant the same text.
"""

from collections.abc import Mapping
from types import MappingProxyType

from clause_tracer.core import (
    ClauseTracerError,
    DuplicateRecordError,
    InputTooLargeError,
    ReviewCancelled,
    StarterPlaybookError,
)

_WORDS: dict[tuple[str, str | None], str] = {
    ("internal", None): (
        "Clause Tracer stopped because of a fault in the app. Your saved reviews are safe. "
        "Report the code below on GitHub. Code: {code}"
    ),
    ("config", None): (
        "A setting in {file} isn’t usable: {setting}. Fix it, then run the command again."
    ),
    ("config", "unreadable"): (
        "{file} isn’t a settings file Clause Tracer can read. Fix it or remove it, then run "
        "the command again."
    ),
    ("secret_store_unavailable", None): (
        "The system’s password store didn’t answer, so the key that unlocks your reviews "
        "can’t be read. Nothing is lost. Unlock your password store, then run the command "
        "again."
    ),
    ("secret_store_unavailable", "locked"): (
        "The password store is locked or not set up yet, so the key for your reviews can’t "
        "be used. Unlock it or set it up, then run the command again."
    ),
    ("wrong_passphrase", None): (
        "That passphrase doesn’t open your reviews. Run the command again and type the "
        "passphrase you chose when your reviews were first saved."
    ),
    ("storage_corrupt", None): (
        "The review store on this computer can’t be read. Report the code below on GitHub. "
        "Code: {code}"
    ),
    ("schema_too_new", None): (
        "These reviews were saved by a newer version of Clause Tracer. Install that version "
        "to open them. Nothing was changed."
    ),
    ("engine_busy", None): (
        "Another Clause Tracer command is using your reviews. Wait for it to finish, then "
        "run this command again."
    ),
    ("review_not_found", None): (
        "No review has the id {id}. Run clause-tracer list to see your reviews."
    ),
    ("review_cancelled", None): (
        "Review {id} stopped at step {n}. Finished steps are kept. Run clause-tracer resume "
        "--review {id} to carry on."
    ),
    ("review_cancelled", "draft"): (
        "Review {id} stopped before its privacy check. Finished steps are kept."
    ),
    ("not_interrupted", None): (
        "Review {id} isn’t interrupted, so there’s nothing to resume. Its status is {status}."
    ),
    ("unreadable_file", None): (
        "This file is damaged or isn’t a kind Clause Tracer can read, so it can’t be "
        "checked. Save a fresh copy from the program that made it and load that, or save the "
        "text as a .txt file and load that."
    ),
    ("unreadable_file", "too_slow"): (
        "Reading this file stopped before it finished, so it can’t be checked. Save a fresh "
        "copy from the program that made it and load that, or save the text as a .txt file "
        "and load that."
    ),
    ("unreadable_file", "child_crashed"): (
        "Reading this file stopped before it finished, so it can’t be checked. Save a fresh "
        "copy from the program that made it and load that, or save the text as a .txt file "
        "and load that."
    ),
    ("unreadable_file", "memory"): (
        "Reading this file stopped before it finished, so it can’t be checked. Save a fresh "
        "copy from the program that made it and load that, or save the text as a .txt file "
        "and load that."
    ),
    ("unreadable_file", "child_reply_invalid"): (
        "Reading this file stopped before it finished, so it can’t be checked. Save a fresh "
        "copy from the program that made it and load that, or save the text as a .txt file "
        "and load that."
    ),
    ("unreadable_file", "child_reply_too_large"): (
        "Reading this file stopped before it finished, so it can’t be checked. Save a fresh "
        "copy from the program that made it and load that, or save the text as a .txt file "
        "and load that."
    ),
    ("unreadable_file", "child_reply_unencodable"): (
        "Reading this file stopped before it finished, so it can’t be checked. Save a fresh "
        "copy from the program that made it and load that, or save the text as a .txt file "
        "and load that."
    ),
    ("unreadable_file", "child_error_code_unknown"): (
        "Reading this file stopped before it finished, so it can’t be checked. Save a fresh "
        "copy from the program that made it and load that, or save the text as a .txt file "
        "and load that."
    ),
    ("unreadable_file", "page_too_slow"): (
        "Reading page {n} of this file took too long, so the file can’t be checked. Save a "
        "fresh copy from the program that made it and load that, or save the text as a .txt "
        "file and load that."
    ),
    ("unreadable_file", "word_alt_chunk"): (
        "This Word file holds content pulled in from another file, which Word shows but "
        "Clause Tracer can’t read. Open it in Word, save a copy as PDF, then load that PDF."
    ),
    ("scanned_pdf", None): (
        "This PDF is pictures of pages, so its text can’t be read. Load a Word version, or "
        "save the text as a .txt file and load that."
    ),
    ("old_word_file", None): (
        "This Word file can’t be read. It is an old Word file (.doc), or it is protected by "
        "a password. Open it in Word, remove any password, save it as .docx, then load that."
    ),
    ("encrypted_pdf", None): (
        "This PDF is locked, so its text can’t be read. Load a copy that has no password."
    ),
    ("empty_input", None): (
        "This file has no text. Load another file, or save the text as a .txt file and load that."
    ),
    ("not_text", None): "This file doesn’t look like text. Load another file.",
    ("not_utf8", None): (
        "This text file isn’t saved as UTF-8, so it can’t be read. Save it again as UTF-8 "
        "text, then load it."
    ),
    ("input_too_large", "size"): (
        "This file is more than 20 MB. The limit is 20 MB. Load a copy with only the pages "
        "you want reviewed."
    ),
    ("input_too_large", "words"): (
        "This file has more than 50,000 words. The limit is 50,000. Load a copy with only "
        "the pages you want reviewed."
    ),
    ("input_too_large", "chars"): (
        "This PDF has more than 400,000 characters of text. The limit is 400,000. Load a "
        "copy with only the pages you want reviewed."
    ),
    ("input_too_large", "pages"): (
        "This PDF has more than 1,000 pages. The limit is 1,000. Load a copy with only the "
        "pages you want reviewed."
    ),
    ("input_too_large", "hidden_items"): (
        "This file has more than 50,000 pieces of hidden text, such as invisible characters "
        "or text that can’t be seen. The limit is 50,000. Load a clean copy, such as a PDF "
        "saved again from the program that made it, or a .txt file of the text."
    ),
    ("input_too_large", "part"): (
        "This Word file holds more than Clause Tracer can read. Save the text as a .txt file "
        "and load that."
    ),
    ("word_symbol_unread", None): (
        "This Word file uses symbols that may be missing or read as the wrong character, "
        "such as ticks or boxes from a symbol font. Check any tick box or symbol in the main "
        "text yourself."
    ),
    ("word_numbering_unknown", None): (
        "Some list numbers in this Word file use a style Clause Tracer can’t rebuild, so "
        "those items have no number. Clauses near them may be split wrongly."
    ),
    ("word_notes", None): (
        "This Word file has footnotes or endnotes. Their words aren’t checked against your "
        "playbook, so read them yourself."
    ),
    ("contrast_not_checked", None): (
        "Page {n} is too large to check for text the same colour as the page, so hidden text "
        "on it may be missed. Read page {n} yourself."
    ),
    ("layers_not_checked", None): (
        "The layers of this PDF couldn’t be read, so text in a hidden layer may be missed. "
        "Check the PDF in a PDF reader that shows its layers."
    ),
    ("pdf_form_fields", None): (
        "Page {n} has filled form fields. Text typed into them isn’t read, so check those "
        "fields yourself."
    ),
    ("pdf_annotations", None): (
        "Page {n} has comments or other additions, such as text boxes or stamps. Their words "
        "aren’t read, so check them yourself."
    ),
    ("pdf_copy_off", None): (
        "This PDF asks for its text not to be copied. Clause Tracer reads it to check it."
    ),
    ("scanned_page", None): (
        "Page {n} is a picture, not text, so it is skipped. Read page {n} yourself."
    ),
    ("undecodable_page", None): (
        "Some text on page {n} can’t be read as letters, so it is left out. Read page {n} yourself."
    ),
    ("not_english", None): (
        "This contract doesn’t look like it’s in English. Clause Tracer is built and tested "
        "for English contracts only. Fewer names and addresses are found for you, and more "
        "labels may be wrong or unsure. Check the privacy list carefully."
    ),
}

WORDS: Mapping[tuple[str, str | None], str] = MappingProxyType(_WORDS)


def variant_of(error: ClauseTracerError) -> str | None:
    """The variant a context names, or None for the general row."""

    if isinstance(error, InputTooLargeError):
        for name in ("hidden_items", "chars", "pages", "words"):
            if name in error.context:
                return name
        names_a_part = "part" in error.context or "paragraphs" in error.context
        if names_a_part:
            return "part"
        return "size"
    reason = error.context.get("reason")
    return reason if isinstance(reason, str) else None


def words_key(error: BaseException, *, draft: bool = False) -> tuple[str, str | None]:
    """The row that holds the words for one error (Q-C0)."""

    if not isinstance(error, ClauseTracerError):
        return ("internal", None)
    is_app_fault = isinstance(error, (DuplicateRecordError, StarterPlaybookError))
    if is_app_fault:
        return ("internal", None)
    if isinstance(error, ReviewCancelled):
        return ("review_cancelled", "draft") if draft else ("review_cancelled", None)
    return (error.code, variant_of(error))


def words_for(key: str, variant: str | None, values: Mapping[str, str | int]) -> str:
    """Fill one row's text. A missing row for a named variant falls back to the general one."""

    return _text_for(key, variant).format_map(values)


def shown_code(key: str, variant: str | None) -> str:
    """The code printed after the words (Q-C0): the key, and its variant when it has one."""

    return key if variant is None else f"{key}:{variant}"


def message_line(key: str, variant: str | None, values: Mapping[str, str | int]) -> str:
    """One line: the words, then its code, unless the words already hold the code."""

    text = _text_for(key, variant)
    if "{code}" in text:
        filled = dict(values)
        filled["code"] = shown_code(key, variant)
        return text.format_map(filled)
    return text.format_map(values) + " Code: " + shown_code(key, variant)


def _text_for(key: str, variant: str | None) -> str:
    if (key, variant) in _WORDS:
        return _WORDS[(key, variant)]
    if (key, None) in _WORDS:
        return _WORDS[(key, None)]
    return _WORDS[("internal", None)]
