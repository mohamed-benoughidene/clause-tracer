"""The written-by mark of a report (ADR 0016, measure 2).

A report that holds AI-written text carries the IPTC digital source type
`compositeSynthetic` in its XMP metadata: the report mixes text that code wrote
with text that an AI wrote. A report with no AI text is returned as it is.
"""

from io import BytesIO
from typing import Final

import pikepdf
from pikepdf.models.metadata import XmpDocument

IPTC_NAMESPACE: Final[str] = "http://iptc.org/std/Iptc4xmpExt/2008-02-29/"
IPTC_PREFIX: Final[str] = "Iptc4xmpExt"
SOURCE_TYPE_BASE: Final[str] = "http://cv.iptc.org/newscodes/digitalsourcetype/"
COMPOSITE_SYNTHETIC: Final[str] = SOURCE_TYPE_BASE + "compositeSynthetic"


def add_written_by_mark(pdf: bytes, *, has_ai_text: bool) -> bytes:
    """Return the PDF with the mark in its XMP, when the report holds AI text.

    The title and the author that ReportLab wrote into the document information are
    copied into the XMP first, so the mark does not drop them.
    """

    if not has_ai_text:
        return pdf
    XmpDocument.register_xml_namespace(IPTC_NAMESPACE, IPTC_PREFIX)
    with pikepdf.open(BytesIO(pdf)) as document:
        info = document.docinfo
        title = str(info["/Title"]) if "/Title" in info else None
        author = str(info["/Author"]) if "/Author" in info else None
        with document.open_metadata(set_pikepdf_as_editor=False) as metadata:
            if title is not None:
                metadata["dc:title"] = title
            if author is not None:
                metadata["dc:creator"] = [author]
            metadata[f"{IPTC_PREFIX}:DigitalSourceType"] = COMPOSITE_SYNTHETIC
        out = BytesIO()
        document.save(out)
        return out.getvalue()
