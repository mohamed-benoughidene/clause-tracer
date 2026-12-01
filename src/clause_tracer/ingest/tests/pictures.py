"""Make the highlight pictures of the PDF reading table (S5-M6-T3).

Test helper only. A mask holds one byte for each pixel of a rendered page,
255 inside the boxes of one span and 0 outside. A composite is the page
with every masked pixel darkened, so a person can see what the mask covers.
"""

import io
import math
from collections.abc import Sequence
from typing import Final

from PIL import Image

from clause_tracer.core import Document, PageBox

_MASKED: Final[bytes] = b"\xff"


def highlight_mask(width: int, height: int, boxes: Sequence[PageBox]) -> bytes:
    """Return `width * height` bytes: 255 inside a box, 0 outside.

    Input:   the size of the rendered page and the boxes of one span, in
             points with a top-left origin (one pixel is one point).
    Output:  the mask, row by row. A box is rounded outward to whole pixels
             and clamped to the page.
    Effects: none.
    """

    mask = bytearray(width * height)
    for box in boxes:
        left = max(0, math.floor(box.x0))
        right = min(width, math.ceil(box.x1))
        top = max(0, math.floor(box.top))
        bottom = min(height, math.ceil(box.bottom))
        if right <= left or bottom <= top:
            continue
        for row in range(top, bottom):
            start = row * width
            mask[start + left : start + right] = _MASKED * (right - left)
    return bytes(mask)


def composite(pixels: bytes, width: int, height: int, stride: int, mask: bytes) -> bytes:
    """Return the page pixels with every masked pixel darkened to half.

    Input:   the greyscale pixels of a page, their size, their row stride,
             and a mask of `width * height` bytes.
    Output:  `width * height` bytes, one for each pixel.
    Raises:  ValueError when the mask is not the size of the picture.
    Effects: none.
    """

    if len(mask) != width * height:
        raise ValueError("the mask does not match the picture")
    result = bytearray(width * height)
    for row in range(height):
        source = row * stride
        target = row * width
        for column in range(width):
            value = pixels[source + column]
            result[target + column] = value // 2 if mask[target + column] else value
    return bytes(result)


def encode_png(pixels: bytes, width: int, height: int) -> bytes:
    """Return `pixels` as a greyscale PNG, one byte for each pixel."""

    image = Image.frombytes("L", (width, height), pixels)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def decode_png(data: bytes) -> tuple[bytes, int, int]:
    """Return the greyscale pixels, the width and the height of a PNG."""

    with Image.open(io.BytesIO(data)) as image:
        grey = image.convert("L")
        return grey.tobytes(), grey.width, grey.height


def span_boxes(document: Document, needle: str) -> tuple[PageBox, ...]:
    """Return the glyph boxes of the first occurrence of `needle`.

    Input:   one document and the words to find in its canonical text.
    Output:  the boxes, in text order, without a repeat: a ligature is one
             glyph with two characters.
    Raises:  ValueError when the text does not hold the words.
    Effects: none.
    """

    start = document.text.find(needle)
    if start < 0:
        raise ValueError(f"the text does not hold {needle!r}")
    boxes: list[PageBox] = []
    seen: set[int] = set()
    for index in document.char_map[start : start + len(needle)]:
        if index is None or index in seen:
            continue
        seen.add(index)
        boxes.append(document.glyphs[index].box)
    return tuple(boxes)
