"""Page tests for the binding layer (S12B-M2-T4)."""

import re
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

HERE = Path(__file__).resolve().parent
BLANK = (HERE / "blank.html").as_uri()
LIVE_JS = HERE.parent / "pages" / "js" / "live.js"


def _setup(page: Page, markup: str, data: Any) -> None:
    page.goto(BLANK)
    page.evaluate(
        """([markup, data]) => {
            document.body.innerHTML = markup;
            CT_LIVE.render(document.body, data);
        }""",
        [markup, data],
    )


def test_bind_sets_text(page: Page) -> None:
    _setup(page, '<p id="x" data-bind="a.b"></p>', {"a": {"b": "hello"}})

    assert page.text_content("#x") == "hello"


def test_bind_missing_is_empty(page: Page) -> None:
    _setup(page, '<p id="x" data-bind="a.b">old</p>', {"a": {}})

    assert page.text_content("#x") == ""


def test_markup_in_data_stays_text(page: Page) -> None:
    hostile = "<img src=x onerror=window.hit=1>"
    _setup(page, '<p id="x" data-bind="a"></p>', {"a": hostile})

    assert page.text_content("#x") == hostile
    assert page.evaluate("() => window.hit") is None
    assert page.evaluate("() => document.querySelectorAll('#x img').length") == 0


def test_each_makes_one_clone_per_item(page: Page) -> None:
    markup = '<ul><template data-each="items"><li data-bind="name"></li></template></ul>'
    _setup(page, markup, {"items": [{"name": "a"}, {"name": "b"}, {"name": "c"}]})

    assert page.eval_on_selector_all("li", "els => els.map(el => el.textContent)") == [
        "a",
        "b",
        "c",
    ]


def test_each_rerender_replaces(page: Page) -> None:
    page.goto(BLANK)
    page.evaluate(
        """() => {
            document.body.innerHTML =
                '<ul><template data-each="items"><li data-bind="name"></li></template></ul>';
            CT_LIVE.render(document.body, { items: [{ name: "a" }, { name: "b" }] });
            CT_LIVE.render(document.body, { items: [{ name: "z" }] });
        }"""
    )

    assert page.eval_on_selector_all("li", "els => els.map(el => el.textContent)") == ["z"]


def test_show_and_hide(page: Page) -> None:
    markup = '<p id="shown" data-show="a" hidden>shown</p><p id="hidden" data-hide="a">hidden</p>'
    _setup(page, markup, {"a": True})

    assert page.is_hidden("#shown") is False
    assert page.is_hidden("#hidden") is True


def test_attr_href_accepts_a_page_name_only(page: Page) -> None:
    page.goto(BLANK)
    page.evaluate(
        """() => {
            document.body.innerHTML = '<a id="x" data-bind-attr="href:url"></a>';
            CT_LIVE.render(document.body, { url: "home.html" });
            window.good = document.getElementById("x").getAttribute("href");
            CT_LIVE.render(document.body, { url: "javascript:alert(1)" });
            window.script = document.getElementById("x").getAttribute("href");
            CT_LIVE.render(document.body, { url: "https://x.test" });
            window.remote = document.getElementById("x").getAttribute("href");
        }"""
    )

    assert page.evaluate("() => window.good") == "home.html"
    assert page.evaluate("() => window.script") is None
    assert page.evaluate("() => window.remote") is None


def test_attr_names_are_limited(page: Page) -> None:
    _setup(page, '<p id="x" data-bind-attr="onclick:a"></p>', {"a": "window.hit = 1"})

    assert page.evaluate("() => document.getElementById('x').hasAttribute('onclick')") is False


def test_act_calls_handler(page: Page) -> None:
    page.goto(BLANK)
    page.evaluate(
        """() => {
            document.body.innerHTML = '<button id="b" data-act="go" data-id="7">Go</button>';
            CT_LIVE.on("go", (element, id) => { window.act = [id, element.id]; });
        }"""
    )

    page.click("#b")

    assert page.evaluate("() => window.act") == ["7", "b"]


def test_set_states(page: Page) -> None:
    page.goto(BLANK)
    page.evaluate(
        """() => {
            document.body.innerHTML =
                '<p id="a" data-state="one two"></p>' +
                '<p id="b" data-state="three"></p>' +
                '<p id="c" data-state-hide="one"></p>';
            CT_LIVE.setStates(["one"]);
        }"""
    )

    assert page.evaluate("() => document.getElementById('a').classList.contains('on')") is True
    assert page.evaluate("() => document.getElementById('b').classList.contains('on')") is False
    assert page.is_hidden("#c") is True


def test_source_has_no_html_sinks(browser_name: str) -> None:
    source = LIVE_JS.read_text(encoding="utf-8")

    for name in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval"):
        assert name not in source, name


REJECT = "Promise.reject(Object.assign(new Error('x'), { code: 'engine_gone' }))"


@pytest.mark.parametrize(
    "script",
    [
        f"() => {{ CT_LIVE.on('go', () => {REJECT}); document.querySelector('#go').click(); }}",
        f"() => {{ CT_LIVE.run({REJECT}); }}",
        f"() => {{ CT_LIVE.run(async () => {{ await {REJECT}; }}); }}",
        f"() => {{ CT_LIVE.caught(() => {REJECT})(new Event('change')); }}",
    ],
    ids=["a click", "a promise", "a function", "a listener"],
)
def test_an_error_that_no_one_caught_opens_the_error_page(page: Page, script: str) -> None:
    page.goto(BLANK)
    page.evaluate("() => { document.body.innerHTML = '<button id=go data-act=go></button>'; }")
    page.evaluate(script)

    page.wait_for_url("**/error.html?code=engine_gone")


def test_an_error_that_the_page_caught_stays_on_the_page(page: Page) -> None:
    page.goto(BLANK)
    page.evaluate(
        f"""() => CT_LIVE.run(async () => {{
            try {{ await {REJECT}; }} catch (_) {{ document.body.dataset.mine = "yes"; }}
        }})"""
    )

    assert page.get_attribute("body", "data-mine") == "yes"
    assert page.url == BLANK


def test_no_page_script_drops_a_promise() -> None:
    """Chromium does not report a dropped error to a page that is opened as a file (fault 4)."""
    dropped = re.compile(r"(?<![\w.\"'])void [A-Za-z_(]|addEventListener\([^,]+, async\b")
    found = [
        f"{path.name}:{number}"
        for path in sorted(LIVE_JS.parent.glob("*.js"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
        if dropped.search(line.split("//")[0])
    ]

    assert found == [], "use CT_LIVE.run or CT_LIVE.caught"
