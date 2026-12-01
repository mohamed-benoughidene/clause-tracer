"""Unit tests of the picture helpers (S5-M6-T3)."""

import pytest

from clause_tracer.core import Document, FileKind, Glyph, PageBox, SourceFile
from clause_tracer.ingest.tests.pictures import (
    composite,
    decode_png,
    encode_png,
    highlight_mask,
    span_boxes,
)


def _box(page: int, x0: float, top: float, x1: float, bottom: float) -> PageBox:
    return PageBox(page=page, x0=x0, top=top, x1=x1, bottom=bottom)


def _document(text: str, char_map: tuple[int | None, ...], boxes: tuple[PageBox, ...]) -> Document:
    return Document(
        schema_version=1,
        source=SourceFile(name="a.pdf", kind=FileKind.PDF, sha256="ab", size=1),
        text=text,
        char_map=char_map,
        glyphs=tuple(Glyph(page=box.page, box=box) for box in boxes),
        pages=(),
        furniture=(),
        hidden=(),
        undecodable=(),
        tracked_changes=(),
        warnings=(),
    )


def test_mask_is_255_inside_and_0_outside() -> None:
    mask = highlight_mask(10, 10, [_box(1, 2.0, 3.0, 5.0, 6.0)])

    assert len(mask) == 100
    assert mask[3 * 10 + 2] == 255
    assert mask[4 * 10 + 4] == 255
    assert mask[5 * 10 + 4] == 255
    assert mask[3 * 10 + 5] == 0
    assert mask[2 * 10 + 2] == 0
    assert mask[6 * 10 + 2] == 0


def test_mask_rounds_outward() -> None:
    mask = highlight_mask(10, 10, [_box(1, 2.4, 3.2, 5.1, 6.9)])

    assert mask[3 * 10 + 2] == 255
    assert mask[6 * 10 + 5] == 255
    assert mask[3 * 10 + 1] == 0
    assert mask[6 * 10 + 6] == 0
    assert mask[2 * 10 + 2] == 0


def test_mask_clamps() -> None:
    mask = highlight_mask(4, 3, [_box(1, -5.0, -5.0, 100.0, 100.0)])

    assert mask == b"\xff" * 12


def test_mask_takes_every_box() -> None:
    mask = highlight_mask(4, 1, [_box(1, 1.0, 0.0, 2.0, 1.0), _box(1, 3.0, 0.0, 4.0, 1.0)])

    assert mask == b"\x00\xff\x00\xff"


def test_composite_halves_masked_pixels() -> None:
    pixels = bytes((0, 16, 255, 32, 48, 255))
    mask = bytes((0, 255, 0, 255))

    result = composite(pixels, 2, 2, 3, mask)

    assert result == bytes((0, 8, 32, 24))


def test_composite_refuses_a_wrong_mask() -> None:
    with pytest.raises(ValueError):
        composite(bytes(4), 2, 2, 2, bytes(3))


def test_png_round_trip() -> None:
    pixels = bytes((0, 1, 2, 3, 4, 255))

    data = encode_png(pixels, 3, 2)
    decoded, width, height = decode_png(data)

    assert data.startswith(b"\x89PNG")
    assert (width, height) == (3, 2)
    assert decoded == pixels


def test_span_boxes_follow_char_map() -> None:
    first = _box(1, 0.0, 0.0, 5.0, 10.0)
    third = _box(1, 10.0, 0.0, 15.0, 10.0)
    document = _document("abc", (0, 2, 2), (first, _box(1, 5.0, 0.0, 10.0, 10.0), third))

    assert span_boxes(document, "abc") == (first, third)


def test_span_boxes_skip_generated_characters() -> None:
    box = _box(1, 0.0, 0.0, 5.0, 10.0)
    document = _document(" a", (None, 0), (box,))

    assert span_boxes(document, " a") == (box,)


def test_span_boxes_missing_needle_raises() -> None:
    document = _document("abc", (0, 1, 2), (_box(1, 0.0, 0.0, 5.0, 10.0),) * 3)

    with pytest.raises(ValueError):
        span_boxes(document, "zz")
