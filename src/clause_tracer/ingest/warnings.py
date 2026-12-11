"""The warning codes of the Word and PDF readers (S5-M3-T8, S5-M4-T1)."""

from typing import Final

WARNING_WORD_NUMBERING_UNKNOWN: Final[str] = "word_numbering_unknown"
WARNING_WORD_SYMBOL_UNREAD: Final[str] = "word_symbol_unread"
WARNING_WORD_NOTES: Final[str] = "word_notes"

WARNING_PDF_COPY_OFF: Final[str] = "pdf_copy_off"
WARNING_PDF_FORM_FIELDS: Final[str] = "pdf_form_fields"
WARNING_PDF_ANNOTATIONS: Final[str] = "pdf_annotations"

WARNING_UNDECODABLE_PAGE: Final[str] = "undecodable_page"

WARNING_SCANNED_PAGE: Final[str] = "scanned_page"

WARNING_LOOKALIKE_LETTERS: Final[str] = "lookalike_letters"

WARNING_CONTRAST_NOT_CHECKED: Final[str] = "contrast_not_checked"

WARNING_LAYERS_NOT_CHECKED: Final[str] = "layers_not_checked"
