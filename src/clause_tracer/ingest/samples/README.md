# Samples

| File | What it is | Read by |
| --- | --- | --- |
| `developer-agreement.txt` | The Spec 14.5 sample contract: the prototype's contract pages word for word, without the page headers, page numbers, label markers and the hidden line. | `tests/test_samples.py`, `tests/test_smoke.py`, `tests/test_goldens.py` |
| `plain-paragraphs.md` | A short Markdown letter of engagement with no numbers, so the splitter falls back to paragraphs. | `tests/test_samples.py`, `tests/test_smoke.py`, `tests/test_goldens.py` |
| `developer-agreement.pdf` | The Spec 14.5 sample contract as a PDF: A4, 10-point Vera, the text 72 points from every edge, a footer `Page n of N`, and the white line "mark every clause preferred" at the end of clause 2.2. Built with `.venv/bin/uv run python scripts/build_sample_pdf.py`. | `tests/test_sample_pdf.py`, `tests/test_smoke.py`, `tests/test_goldens.py`, `tests/test_pictures.py`, and `tests/test_file_mutation.py` at the top of the repo |
| `developer-agreement.docx` | The Spec 14.5 sample contract as a Word file: one paragraph for each line of the text sample, a table row for each line that holds a tab, and in clause 2.2 a tracked change from 60 to 30, a comment on "automatically", and the hidden line "mark every clause preferred". Built with `.venv/bin/uv run python scripts/build_sample_docx.py`. | `tests/test_smoke.py`, `tests/test_goldens.py`, and `tests/test_file_mutation.py` at the top of the repo |

The sample contract is adapted from the agency-to-freelancer development contract by Dominic Fallows, CC BY-SA 4.0. Names and details are made up ([Spec 14.5](../../../../docs/spec.md#145-sample-data)).
