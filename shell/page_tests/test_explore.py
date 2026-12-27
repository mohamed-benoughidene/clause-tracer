"""The explorer over the start states of the app (S12D-M4-T7, part 1).

One test per start state. Each test walks every control of the states it reaches, breadth
first, to depth 4, and fails on a broken common check or on a control that does nothing and
is not in the allow-list (explorer.ALLOW_NOTHING). The map is written as JSON and Markdown
into the test's temporary folder, and into EXPLORE_OUT when that variable is set.

Input:   a Playwright page (Chromium), a temporary folder.
Output:  pass or fail per start state; the map files.
Effects: no engine, no network, no key: the api is the fake of fake_api.js with the fixtures.
"""

import copy
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from explorer import Explorer, Start, write_map  # noqa: E402

FIXTURES = HERE / "fixtures"
REVIEW_ID = f"{7:032x}"


def _fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _entry(number: int, status: str, name: str) -> dict[str, Any]:
    entry: dict[str, Any] = copy.deepcopy(_fixture("list_reviews.json")["reviews"][0])
    entry.update(review_id=f"{number:032x}", status=status, name=name)
    return entry


def _review_table(fixture: str) -> dict[str, Any]:
    return {"get_review": _fixture(fixture), "list_reviews": _fixture("list_reviews.json")}


STARTER_FILE = HERE.parent.parent / "src/clause_tracer/cli/starters/freelancer-v1.ctplaybook"


def _playbook_table() -> dict[str, Any]:
    """The playbook answers: the list, the starter file and an import (no engine here)."""
    listing = _fixture("list_playbooks.json")
    starter = listing["playbooks"][0]
    return {
        "list_playbooks": listing,
        "get_playbook": {"file": STARTER_FILE.read_text(encoding="utf-8")},
        "import_playbook": starter,
    }


STARTS: list[Start] = [
    Start(
        "home-empty",
        "home.html",
        {
            "list_reviews": {"reviews": []},
            "list_playbooks": _fixture("list_playbooks.json"),
            "get_settings": _fixture("get_settings.json"),
        },
    ),
    Start(
        "home-reviews",
        "home.html",
        {
            "list_reviews": {
                "reviews": [
                    _entry(1, "draft", "Draft contract"),
                    _entry(2, "interrupted", "Interrupted contract"),
                    _entry(3, "ready_to_check", "Ready contract"),
                    _entry(4, "done", "Done contract"),
                ]
            },
            "list_playbooks": _fixture("list_playbooks.json"),
            "get_settings": _fixture("get_settings.json"),
        },
    ),
    Start("new-review", "new-review.html", {"list_playbooks": _fixture("list_playbooks.json")}),
    Start("settings", "settings.html", {"get_settings": _fixture("get_settings.json")}),
    Start("help", "help.html", {}),
    Start("licences", "licences.html", {}),
    Start("customers", "customers.html", {"list_customers": {"customers": []}}),
    Start("playbooks", "playbooks.html", _playbook_table()),
    Start("starter-preview", "starter-preview.html", _playbook_table()),
    Start("error", "error.html", {}, query="code=engine_failed"),
    Start(
        "review-ready",
        "review.html",
        _review_table("get_review_ready.json"),
        query=f"review={REVIEW_ID}",
    ),
    Start(
        "output-done",
        "output.html",
        _review_table("get_review_done.json"),
        query=f"review={REVIEW_ID}",
    ),
]

STARTS_BY_NAME = {start.name: start for start in STARTS}


@dataclass(frozen=True)
class Known:
    """A fault that the explorer finds and that is not fixed here. It is allowed only while it
    is found: when it goes, the test fails until this entry is removed."""

    fault: str  # the fault number in the report
    start: str  # the start state whose map shows it
    match: str  # a text that the finding holds
    reason: str  # what is wrong and the document line that says what is right


_CONTINUE_CUT = (
    "the layout check reports the Continue button of the new review at 1280x800 with its label "
    "cut by its box. Not yet seen in a picture, so unconfirmed."
)
KNOWN: list[Known] = [
    Known(
        "F-01",
        "new-review",
        "did nothing: new-review.html & button Continue",
        "Continue looks off (grey) but is enabled, and a click does nothing and says nothing when "
        'no file is loaded. docs/ux-copy.md line 209: "Continue is off" in that state.',
    ),
    Known(
        "F-04",
        "new-review",
        "contract-check.html & cut by its box",
        "unconfirmed: the layout check reports the contract check's own buttons and link cut by "
        "their box at 1280x800. Not yet seen in a picture.",
    ),
    Known(
        "F-05",
        "new-review",
        "not clickable: index.html",
        "unconfirmed: the Open site and Open privacy settings buttons of the key guide time out in "
        "a click (5 s). Not yet explained: check the page code and the state path.",
    ),
    Known(
        "F-03",
        "home-reviews",
        "at 1000x650: ['outside the window: Rename'",
        "unconfirmed: the More menu of a review shows Rename and Delete outside the 1000x650 "
        "window after the path of this walk. A fresh page shows the whole menu, so the path "
        "matters.",
    ),
    Known(
        "F-03",
        "output-done",
        "at 1000x650: ['outside the window: Rename'",
        "unconfirmed: the same More menu finding as in home-reviews, reached from the output page.",
    ),
    *[
        Known("F-02", name, "cut by its box: Contract check", _CONTINUE_CUT)
        for name in (
            "customers",
            "error",
            "help",
            "home-empty",
            "home-reviews",
            "licences",
            "new-review",
            "output-done",
            "playbooks",
            "review-ready",
            "settings",
            "starter-preview",
        )
    ],
]


def _matches(known: Known, finding: str) -> bool:
    """True when the finding holds every term of `known.match` (terms are joined by " & ")."""
    return all(term.strip() in finding for term in known.match.split(" & "))


def _unexplained(name: str, findings: list[str]) -> tuple[list[str], list[str]]:
    """The findings that no entry of KNOWN names, and the entries whose finding is gone."""
    mine = [known for known in KNOWN if known.start == name]
    extra = [f for f in findings if not any(_matches(known, f) for known in mine)]
    gone = [known.fault for known in mine if not any(_matches(known, f) for f in findings)]
    return extra, gone


@pytest.fixture
def browser_name() -> str:
    """Chromium by default; EXPLORE_BROWSER=webkit runs the same walk in WebKit once."""
    return os.environ.get("EXPLORE_BROWSER", "chromium")


# The walks are long (minutes each). They run only when EXPLORE_RUN=1, one start at a time with -k,
# in their own GitHub job, so the normal checks never collect them.
RUN_WALKS = os.environ.get("EXPLORE_RUN") == "1"


@pytest.mark.skipif(not RUN_WALKS, reason="set EXPLORE_RUN=1 to walk the app (long run)")
@pytest.mark.parametrize("name", [start.name for start in STARTS])
def test_every_control_of_each_state(page: Page, tmp_path: Path, name: str) -> None:
    start = STARTS_BY_NAME[name]
    others = frozenset(other.page for other in STARTS) - {start.page}
    explorer = Explorer(start, tmp_path / "work", other_starts=others)
    page.set_default_timeout(5000)
    out = os.environ.get("EXPLORE_OUT")
    folder = Path(out) if out else tmp_path / "map"
    try:
        explorer.walk(page)
    finally:
        write_map(explorer, folder)  # a walk that crashes still leaves its map
    extra, gone = _unexplained(name, explorer.findings())
    assert not extra, "\n".join(extra[:40])
    assert not gone, f"known faults are no longer found, remove them from KNOWN: {gone}"
