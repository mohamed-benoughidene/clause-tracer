"""Tests for the "Read" mark of a warning (S12C-M5-T2)."""

import pytest

from clause_tracer.core import WarningKind, WarningRead


def test_only_an_unloaded_document_has_a_name() -> None:
    assert WarningRead(kind=WarningKind.UNLOADED_DOCUMENT, name="Master Agreement").name
    assert WarningRead(kind=WarningKind.HIDDEN_TEXT, name=None).name is None
    with pytest.raises(ValueError, match="has a name"):
        WarningRead(kind=WarningKind.UNLOADED_DOCUMENT, name=None)
    with pytest.raises(ValueError, match="has a name"):
        WarningRead(kind=WarningKind.HIDDEN_TEXT, name="Master Agreement")
