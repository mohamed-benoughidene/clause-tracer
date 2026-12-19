"""Every test in this folder is a page test: it needs the `pages` marker."""

import pytest


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        item.add_marker(pytest.mark.pages)
