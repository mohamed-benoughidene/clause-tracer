"""The DejaVu font files, their licence and the signs the report needs (S11-M5-T3)."""

import hashlib
import tomllib
from pathlib import Path

from reportlab.pdfbase.ttfonts import TTFont

FONT_FOLDER = Path(__file__).resolve().parent.parent / "fonts"


def test_the_font_files_match_the_manifest() -> None:
    manifest = tomllib.loads((FONT_FOLDER / "manifest.toml").read_text(encoding="utf-8"))["files"]
    font_files = sorted(path.name for path in FONT_FOLDER.glob("*.ttf"))

    assert font_files == sorted(manifest)
    for name, digest in manifest.items():
        assert hashlib.sha256((FONT_FOLDER / name).read_bytes()).hexdigest() == digest


def test_the_licence_file_names_the_bitstream_licence() -> None:
    licence = (FONT_FOLDER / "LICENSE.txt").read_text(encoding="utf-8")

    assert "Bitstream Vera" in licence


def test_the_font_draws_the_signs_of_the_report() -> None:
    font = TTFont("t", str(FONT_FOLDER / "DejaVuSans.ttf"))

    for character in "✓ ✕ Ł é ø € § ⟦ ⟧ “ ” · … ž Ω ж":
        assert ord(character) in font.face.charToGlyph, character
