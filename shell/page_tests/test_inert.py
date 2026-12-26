"""The inert-text test over every live page (S12B-M2-T6).

Every string the engine can send is hostile here: it may carry markup, a
script or a URL that runs code. A page that sets it as text stays safe.
"""

from pathlib import Path
from typing import Any, Final

import pytest
from playwright.sync_api import Page, Route

HERE: Final = Path(__file__).resolve().parent
PAGES_DIR: Final = HERE.parent / "pages"

# Each page task adds its page name here.
PAGES: Final = (
    "boot.html",
    "error.html",
    "index.html",
    "home.html",
    "new-review.html",
    "contract-check.html",
    "privacy-check.html",
    "running.html",
    "review.html",
    "output.html",
    "playbooks.html",
    "starter-preview.html",
    "import-preview.html",
    "playbook-editor.html",
    "customers.html",
    "settings.html",
    "help.html",
    "licences.html",
)

HOSTILE: Final[tuple[str, ...]] = (
    "<img src=x onerror=window.hit=1>",
    "<script>window.hit=1</script>",
    "javascript:window.hit=1",
    "{{constructor.constructor('window.hit=1')()}}",
    "</title><script>window.hit=1</script>",
)

# The data the pages read. S12B-M3-T1 records the real review data; this
# static table holds the values that the pages of this task read.
FIXTURES: Final[dict[str, Any]] = {
    "app_info": {"app_version": "0.0.0", "protocol_version": "1.0.0"},
    "get_settings": {"settings": {"theme": "dark", "text_size": 150}},
    "check_key": {"has_key": True},
    "list_playbooks": {
        "playbooks": [
            {
                "id": "starter-freelancer-v1",
                "name": "Starter",
                "starter": True,
                "customer_id": None,
            }
        ]
    },
    "list_reviews": {
        "reviews": [
            {
                "review_id": "00000000000000000000000000000001",
                "name": "Contract",
                "status": "draft",
                "playbook_id": "starter-freelancer-v1",
                "privacy_mode": "on",
                "created_at": "2026-11-16T09:00:00+00:00",
                "last_change": "2026-11-16T09:00:00+00:00",
                "auto_delete_at": "2026-12-16T09:00:00+00:00",
            }
        ]
    },
    "get_review": {
        "review": {
            "row": {"name": "Contract", "status": "ready_to_check"},
            "derived": {
                "read": {"text": "A clause", "hidden": []},
                "split": [{"id": "p1", "number": None, "span": {"start": 0, "end": 8}}],
            },
        }
    },
    "get_review_view": {
        "view": {
            "positions": [
                {
                    "position_id": "1",
                    "topic": "Topic",
                    "type": "number",
                    "level": "walk_away",
                    "reasons": [],
                    "written_by": "code",
                    "pencilled": False,
                    "clause_ids": ["p1"],
                    "clause_number": None,
                    "evidence": [],
                    "panel": [],
                    "check": None,
                }
            ],
            "groups": {"walk_away": ["1"], "unsure": [], "acceptable": [], "preferred": []},
            "counts": {"walk_away": 1, "unsure": 0, "acceptable": 0, "preferred": 0},
            "checked": 0,
            "total": 1,
            "unsure_heavy": False,
            "law_line": {"text": "Law", "written_by": "code"},
            "not_covered": [],
            "not_covered_read": False,
            "missing": [],
            "read_first": {
                "hidden_text": False,
                "hidden_count": 0,
                "unloaded_documents": [],
                "unedited_starter": False,
            },
            "banner": None,
            "labels_digest": "0" * 64,
        }
    },
    "get_message": {
        "message": {
            "review_id": "00000000000000000000000000000001",
            "schema_version": 1,
            "ticks": ["1"],
            "tone": "friendly",
            "to_name": "Sarah Jones",
            "from_name": "Karim Benali",
            "text": {"text": "A message", "written_by": "code"},
            "original": None,
            "labels_digest": "0" * 64,
            "changed_at": "2026-11-16T09:00:00+00:00",
        },
        "rebuilt": False,
        "items": [
            {
                "key": "1",
                "kind": "label",
                "position_id": "1",
                "clause_id": "p1",
                "clause_number": None,
                "document": None,
                "topic": "Topic",
                "level": "walk_away",
            }
        ],
    },
}
EVENTS: Final[list[dict[str, Any]]] = [
    {"seq": 1, "event": "progress", "text": "Reading"},
]


def hostile(value: Any) -> Any:
    """The same value with every string replaced by all the hostile strings."""
    if isinstance(value, str):
        return " ".join(HOSTILE)
    if isinstance(value, list):
        return [hostile(item) for item in value]
    if isinstance(value, dict):
        return {key: hostile(item) for key, item in value.items()}
    return value


# The boot page leaves for Home, or the first launch, after its key check. Here
# the check never answers, so the page under test stays where it is.
HOLD_CHECK_KEY: Final = """
(() => {
  const start = window.pywebview.api.call;
  window.pywebview.api.call = (method, params) =>
    method === "check_key" ? new Promise(() => {}) : start(method, params);
})();
"""


def stay_on_the_first_page(page: Page) -> None:
    """Let the page load, and abort every navigation after it."""
    state = {"loaded": False}

    def route(request: Route) -> None:
        if not request.request.is_navigation_request():
            request.continue_()
        elif state["loaded"]:
            request.abort()
        else:
            state["loaded"] = True
            request.continue_()

    page.route("**/*", route)


@pytest.mark.parametrize("name", PAGES)
def test_every_bound_element_stays_text(page: Page, fake: Any, name: str) -> None:
    fake(page, hostile(FIXTURES), hostile(EVENTS))
    page.add_init_script(HOLD_CHECK_KEY)
    stay_on_the_first_page(page)
    # The review and output pages leave for the error page while they still load when
    # they have no review id, which WebKit never reports as loaded. With an id they
    # also draw the data.
    needs_review_id = name in ("review.html", "output.html")
    query = "?review=00000000000000000000000000000001" if needs_review_id else ""
    page.goto((PAGES_DIR / name).as_uri() + query)
    page.wait_for_timeout(300)
    if name == "review.html":
        assert page.locator("#sheets .clause").count() == 1

    assert page.evaluate("() => window.hit") is None
    assert (
        page.evaluate(
            "() => [...document.body.querySelectorAll('script')].filter(el => !el.src).length"
        )
        == 0
    )
    assert (
        page.evaluate(
            "() => [...document.querySelectorAll('*')].some("
            "el => [...el.attributes].some(attr => attr.name.startsWith('on')))"
        )
        is False
    )
