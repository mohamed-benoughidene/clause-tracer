"""Which optional-content layers are switched off (S5-M5-T3).

The one file of `ingest` that imports `pikepdf` (ADR 0007). PDFium returns
the text of a layer that is switched off, but not which names are off, so
`pikepdf` reads the file's `/OCProperties`. A file that PDFium opens and
`pikepdf` does not gives `None`, and the reader warns instead.
"""

import io
from collections.abc import Iterable
from typing import Final

import pikepdf

_OC_PROPERTIES: Final[str] = "/OCProperties"
_OCGS: Final[str] = "/OCGs"
_DEFAULT: Final[str] = "/D"
_BASE_STATE: Final[str] = "/BaseState"
_ON: Final[str] = "/ON"
_OFF: Final[str] = "/OFF"
_NAME: Final[str] = "/Name"


def _names(groups: Iterable[pikepdf.Object]) -> set[str]:
    """The names of the groups that have one; a group without a name is skipped.

    A name is the stored bytes, decoded one byte to one character, so it
    equals the name PDFium gives for the same bytes. A name is a key for
    matching; it is never shown to a user.
    """
    names: set[str] = set()
    for group in groups:
        name = group.get(_NAME)
        if name is not None:
            names.add(bytes(name).decode("latin-1"))
    return names


def _off_names(pdf: pikepdf.Pdf) -> frozenset[str]:
    """Read the off names from an open file."""
    properties = pdf.Root.get(_OC_PROPERTIES)
    if properties is None:
        return frozenset()
    groups: pikepdf.Object = properties.get(_OCGS, pikepdf.Array())
    default: pikepdf.Object = properties.get(_DEFAULT, pikepdf.Dictionary())
    base_state = default.get(_BASE_STATE)
    if base_state is not None and str(base_state) == _OFF:
        on = _names(default.get(_ON, pikepdf.Array()))
        return frozenset(_names(groups) - on)
    return frozenset(_names(default.get(_OFF, pikepdf.Array())))


def off_layer_names(data: bytes) -> frozenset[str] | None:
    """Return the names of the layers that are switched off.

    Input:   the file's bytes.
    Output:  the off names; an empty set when the file has no
             `/OCProperties`, and `None` when `pikepdf` cannot read the file.
    Effects: none. The bytes are not changed.
    """
    try:
        pdf = pikepdf.open(io.BytesIO(data))
    except Exception:
        return None
    try:
        return _off_names(pdf)
    except Exception:
        return None
    finally:
        pdf.close()
