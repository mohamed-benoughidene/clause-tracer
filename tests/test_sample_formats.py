"""One contract in three file formats hides the same personal data (T13).

The app promises to hide these details before anything is sent, so what the
finders hide in the sample text file must also be hidden in its Word and PDF
copies, which break their lines and spaces in other places.
"""

from pathlib import Path
from typing import Final

import pytest

from clause_tracer.core import Party
from clause_tracer.core.fakes import FakePiiDetector
from clause_tracer.ingest import read_file
from clause_tracer.privacy import PrivacyInput, find_personal_data

SAMPLES: Final[Path] = Path(__file__).parents[1] / "src/clause_tracer/ingest/samples"
PARTIES: Final[tuple[Party, ...]] = (
    Party(name="Brightline Studio Ltd", address="14 Harbour Street, Leeds LS1 4AB", yours=False),
    Party(name="Karim Benali", address="27 Rue Didouche Mourad, Algiers 16000", yours=True),
)


def _hidden(suffix: str) -> set[tuple[str, str]]:
    """Each value the finders hide in one sample, with single spaces, and its kind."""

    path = SAMPLES / f"developer-agreement.{suffix}"
    document = read_file(path.read_bytes(), name=path.name)
    case = PrivacyInput(document=document, clauses=(), parties=PARTIES, terms=())
    found = find_personal_data(case, FakePiiDetector({}))
    return {
        (" ".join(document.text[hit.span.start : hit.span.end].split()), hit.kind.value)
        for hit in found
    }


@pytest.mark.parametrize("suffix", ["docx", "pdf"])
def test_the_word_and_pdf_copies_hide_what_the_text_file_hides(suffix: str) -> None:
    expected = _hidden("txt")

    assert ("09876543", "id") in expected
    assert expected - _hidden(suffix) == set()
