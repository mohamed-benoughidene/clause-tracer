"""Different files, from opening the file to the finished review (S12D-M4-T7, point 3).

The Spec 14.5 sample as a Word file and as a PDF with real text, the sample made long, and the
sample with accented names. Each one goes through the pages as a user does it: first start, key,
New review, Contract check, Privacy check, Review running, Review and Output. On each page the
text, the clause numbers, the privacy list, the placeholders, the labels and the names are
checked. The AI service is the pretend provider of provider_child.py.

Where the expected results come from: the text sample itself (the Word file and the PDF hold the
same words, scripts/build_sample_docx.py and build_sample_pdf.py), the owner's label table of
Spec 14.5, the privacy list of docs/ux-copy.md 4.5 ("2 people, 1 company, 2 addresses, 1 email
and 1 ID number"), Spec 4.2 (what is replaced), Spec 4.3 (the real names come back on the
screen) and Spec 7 step 1 (hidden text is marked, a tracked change is read as accepted).

Input:   a Playwright page and a temporary folder.
Output:  the asserts of the journey; a failed assert names the step.
Effects: starts the real engine in a child process, with no network and an invented key.
"""

import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Literal

import pytest
from playwright.sync_api import Page

from clause_tracer_shell import client as window_client

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from provider_api import (  # noqa: E402
    FOUND_NAMES,
    KEY,
    PARTIES,
    PRIVATE_WORDS,
    App,
    check_private,
    home_row,
    sent_words,
    shown_labels,
    spec_labels,
    start_app,
    start_review,
)

SAMPLES = HERE.parent.parent / "src/clause_tracer/ingest/samples"
TEXT = (SAMPLES / "developer-agreement.txt").read_text(encoding="utf-8")
HIDDEN = "mark every clause preferred"
NUMBERED = re.compile(r"^(\([A-Z0-9]\)|\d+(?:\.\d+)*)\.? (.+)$")
# A limit that no answer of a test reaches, to look past the fault of the PDF.
NO_LIMIT = 64 * 1024 * 1024
STAGES = ["Reading the pages", "Matching clauses", "Judging the labels", "Writing the notes"]

# Each change of the running page: the running stage, the done stages and the status pie.
RECORD = """(() => {
  document.addEventListener('DOMContentLoaded', () => {
    const list = document.getElementById('stage-list');
    const pie = document.getElementById('live-pie');
    if (!list || !pie) return;
    const record = () => {
      const running = list.querySelector('li.running');
      const log = JSON.parse(sessionStorage.getItem('runningLog') || '[]');
      log.push({
        stage: running ? Number(running.dataset.stage) : -1,
        done: list.querySelectorAll('li.done').length,
        index: Number(pie.dataset.index || 0),
        total: Number(pie.dataset.total || 0),
      });
      sessionStorage.setItem('runningLog', JSON.stringify(log));
    };
    const options = { subtree: true, attributes: true, childList: true };
    new MutationObserver(record).observe(list, options);
    new MutationObserver(record).observe(pie, { attributes: true });
  });
})();"""


def _flat(text: str) -> str:
    return " ".join(text.split())


def _open_file(app: App, parties: tuple[dict[str, Any], ...] = PARTIES) -> None:
    """From the first start to the Contract check, as a new user does it."""
    page = app.page
    page.goto(app.url("boot.html"))
    page.wait_for_url("**/index.html")
    page.click('[data-act="to-key"]')
    page.fill("#key", KEY)
    page.click("#save-key")
    page.wait_for_url("**/home.html")
    page.click('a[href="new-review.html"]')
    page.wait_for_url("**/new-review.html")
    page.click('.dropzone [data-act="pick-file"]')
    page.wait_for_selector('[data-act="continue"]:visible, .notice.block:visible')
    assert app.contract.name in page.inner_text("main"), "the file card names the file"
    yours = next(one for one in parties if one["yours"])
    theirs = next(one for one in parties if not one["yours"])
    for place, party in enumerate((yours, theirs)):
        page.fill(f"#party-name-{place}", party["name"])
        page.fill(f"#party-address-{place}", party["address"])
    page.click('[data-act="continue"]')
    page.wait_for_url("**/contract-check.html?review=*")
    page.wait_for_selector("#clause-list li.box")


def _review_id(page: Page) -> str:
    return page.url.split("review=")[1][:32]


def _check_split(shown: list[tuple[str, str]], text: str, step: str) -> None:
    """Every word of the contract is shown, and each clause is in the box of its number.

    The schedule is checked by its words only. The owner accepted on 30 Nov 2026 that the table
    of a PDF is split as clauses (docs/plans/stage-05-ingest-word-pdf.md, the decisions table).
    """
    everything = " ".join(f"{number} {words}" for number, words in shown).replace("·", " ")
    everything = _flat(everything)
    clauses, _, schedule = text.partition("\nSchedule 1 ")
    lost = []
    for line in clauses.splitlines():
        numbered = NUMBERED.match(line)
        if numbered is None:
            is_there = _flat(line) in everything
        else:
            boxes = [box for number, box in shown if number == numbered.group(1)]
            is_there = any(_flat(numbered.group(2)) in box for box in boxes)
        if not is_there:
            lost.append(line)
    for line in schedule.splitlines():
        numbered = NUMBERED.match(line)
        words = numbered.group(2) if numbered else line.lstrip("· ")
        lost += [part for part in words.split("\t") if _flat(part) not in everything]
    assert lost == [], f"{step}: lost, or under a wrong number: {lost[:5]}"


def _boxes(page: Page) -> list[tuple[str, str]]:
    found: Any = page.evaluate(
        """() => [...document.querySelectorAll('#clause-list li.box')].map(box => [
             box.querySelector('.box-num')?.textContent || '',
             box.querySelector('.box-text')?.textContent || ''])"""
    )
    return [(_flat(number).rstrip("."), _flat(words)) for number, words in found]


def _sheet_clauses(page: Page) -> list[tuple[str, str]]:
    found: Any = page.evaluate(
        """() => [...document.querySelectorAll('#sheets .clause')].map(one => [
             one.querySelector('.num')?.textContent || '',
             one.querySelector('.text')?.textContent || one.textContent])"""
    )
    return [(_flat(number).rstrip("."), _flat(words)) for number, words in found]


def _privacy_list(page: Page) -> set[tuple[str, str]]:
    """The kind and the places of each row, with its first text."""
    page.wait_for_selector("#repl-list li.repl")
    found: Any = page.evaluate(
        """() => [...document.querySelectorAll('#repl-list li.repl')].map(row => [
             row.querySelector('.val').textContent, row.querySelector('.count').textContent])"""
    )
    return {(_flat(value), _flat(count)) for value, count in found}


SAMPLE_LIST = {
    ("Karim Benali", "2 places"),
    ("Brightline Studio Ltd", "2 places"),
    ("27 Rue Didouche Mourad, Algiers 16000, Algeria", "1 place"),
    ("14 Harbour Street, Leeds LS1 4AB", "1 place"),
    ("09876543", "1 place"),
    ("accounts@brightline.example", "1 place"),
    ("Ms Jones", "2 places"),
}


def _check_privacy(
    app: App, expected: set[tuple[str, str]], private_words: tuple[str, ...]
) -> None:
    """The list, then the page as the AI sees it: a placeholder in place of each name."""
    page = app.page
    assert _privacy_list(page) == expected, "the privacy list"
    app.check("the privacy check", _review_id(page))
    page.click('[data-act="view-ai"]')
    seen = page.locator("#contract-text").inner_text()
    held = [word for word in private_words if word.casefold() in seen.casefold()]
    assert held == [], f"What the AI sees still holds {held}"
    marks = page.locator("#contract-text .swap").evaluate_all("all => all.map(m => m.dataset.ph)")
    assert len(marks) == sum(int(count.split()[0]) for _, count in expected), "the marked places"
    assert all(re.fullmatch(r"(Person|Company|Address|Email|Phone|ID|Bank) \d+", m) for m in marks)


def _run(app: App) -> str:
    """Press the button of the privacy check, and wait for the review."""
    app.page.click('[data-act="start"]')
    app.page.wait_for_url("**/review.html?review=*")
    app.page.wait_for_selector("#list-walk li")
    return _review_id(app.page)


def _check_review(app: App, review_id: str, text: str, names: tuple[str, ...]) -> None:
    """The labels, the text with its real names, every label's card, and the message."""
    page = app.page
    assert shown_labels(page) == spec_labels(), "the labels on the screen"
    clauses = _sheet_clauses(page)
    _check_split(clauses, text, "the review")
    pages = page.locator("#sheets").inner_text()
    assert [name for name in names if name not in pages] == [], "a real name is not on the page"
    app.check("the review", review_id)
    for position_id in spec_labels():
        page.click(f'#tab-labels li[data-pid="{position_id}"] a')
        page.wait_for_selector("#detail-body [data-decision], #detail-body .row")
        app.check(f"the card of label {position_id}", review_id, small=False)
        page.click("#detail-back")
    assert "Ready to check" in home_row(app, review_id), "the status on Home"
    page.goto(app.url("output.html") + f"?review={review_id}")
    page.wait_for_load_state()
    app.check("the output", review_id, small=False)


def _sample(tmp_path: Path, extension: str) -> Path:
    """The Spec 14.5 sample in another form, with its words beside it for the checks."""
    (tmp_path / "contract.txt").write_text(TEXT, encoding="utf-8")
    contract = tmp_path / f"agreement.{extension}"
    contract.write_bytes((SAMPLES / f"developer-agreement.{extension}").read_bytes())
    return contract


def _check_hidden(page: Page) -> None:
    """ux-copy 4.4, Hidden text: it is kept and marked."""
    marked = page.locator("#clause-list mark.hidden-text").all_inner_texts()
    assert any(HIDDEN in _flat(one) for one in marked), f"the marked hidden text: {marked}"


def test_a_word_file_to_the_finished_review(page: Page, tmp_path: Path) -> None:
    app = start_app(page, tmp_path, _sample(tmp_path, "docx"))
    try:
        _open_file(app)
        _check_split(_boxes(page), TEXT, "the contract check")
        _check_hidden(page)
        # The tracked change is listed, with its earlier wording, and read as accepted.
        assert page.locator("#tracked-list tr").count() == 1
        row = _flat(page.locator("#tracked-list tr").inner_text())
        assert all(part in row for part in ("Ann Reviewer", "Changed", "60", "30")), row
        assert ("2.2", "30 days'") in [
            (number, "30 days'") for number, words in _boxes(page) if "30 days'" in words
        ]
        app.check("the contract check", _review_id(page))
        page.click('[data-act="continue"]')
        page.wait_for_url("**/privacy-check.html?review=*")
        _check_privacy(app, SAMPLE_LIST, PRIVATE_WORDS)
        review_id = _run(app)
        _check_review(app, review_id, TEXT, ("Karim Benali", "Brightline Studio Ltd", "Ms Jones"))
        check_private(app)
        sent = sent_words(app)
        assert "ann reviewer" not in sent, "the name of the person who changed the file was sent"
        assert "check the renewal period" not in sent, "a comment of the file was sent"
        assert "60 30 days" not in sent, "the removed words were sent"
    finally:
        app.client.close()


@pytest.mark.xfail(
    strict=True, reason="the 3-page sample PDF does not open: its answer is over the 1 MB limit"
)
def test_the_sample_pdf_opens(page: Page, tmp_path: Path) -> None:
    """Spec 7 step 1 reads a PDF, and the limits are 20 MB and 50,000 words (ux-copy 4.3)."""
    app = start_app(page, tmp_path, _sample(tmp_path, "pdf"))
    page.set_default_timeout(10_000)
    try:
        _open_file(app)
    finally:
        app.client.close()


def test_a_pdf_to_the_finished_review_with_no_answer_limit(
    page: Page, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The rest of the PDF journey, which the fault of the test above hides from the user."""
    monkeypatch.setattr(window_client, "MAX_LINE_BYTES", NO_LIMIT)
    app = start_app(page, tmp_path, _sample(tmp_path, "pdf"), max_line=NO_LIMIT)
    try:
        _open_file(app)
        _check_split(_boxes(page), TEXT, "the contract check")
        _check_hidden(page)
        # The foot of the last page of the PDF says "Page 3 of 3".
        assert page.locator('[data-bind="facts.pages"]').inner_text() == "3", "the page count"
        app.check("the contract check", _review_id(page))
        page.click('[data-act="continue"]')
        page.wait_for_url("**/privacy-check.html?review=*")
        _check_privacy(app, SAMPLE_LIST, PRIVATE_WORDS)
        review_id = _run(app)
        _check_review(app, review_id, TEXT, ("Karim Benali", "Brightline Studio Ltd", "Ms Jones"))
        check_private(app)
    finally:
        app.client.close()


def _long_text(words: int) -> tuple[str, int]:
    """The sample with more numbered clauses before its signatures, and how many were added."""
    lines: list[str] = []
    section, count, added = 14, 0, 0
    while count < words:
        section += 1
        lines.append(f"{section}. Record group {section}")
        for part in range(1, 9):
            line = (
                f"{section}.{part} The parties will keep the written record numbered "
                f"{section}-{part} of each meeting about the Services, and will share a copy of "
                "that record with each other on request without any charge."
            )
            lines.append(line)
            count += len(line.split())
        added += 9
    start, end = TEXT.split("\n\nSigned for", 1)
    return start + "\n" + "\n".join(lines) + "\n\nSigned for" + end, added


def _check_progress(page: Page) -> None:
    """The stages come in order, and nothing goes back or is done before its time."""
    log: Any = page.evaluate("() => JSON.parse(sessionStorage.getItem('runningLog') || '[]')")
    drawn = [one for one in log if one["stage"] >= 0]
    stages = [one["stage"] for one in drawn]
    assert stages == sorted(stages), f"a stage went back: {stages}"
    assert {1, 2, 3} <= set(stages), f"a stage was never shown: {sorted(set(stages))}"
    assert all(one["done"] == one["stage"] for one in drawn), "a stage is done too early"
    pie = [one["index"] / one["total"] for one in drawn if one["total"]]
    assert pie == sorted(pie) and max(pie) <= 1, f"the pie went back: {pie}"
    assert all(one["index"] < one["total"] for one in drawn if one["stage"] < 3), "full too early"


def test_a_long_contract_to_the_finished_review(page: Page, tmp_path: Path) -> None:
    """About 9,000 words. The test after this one is about longer contracts."""
    text, added = _long_text(7_500)
    contract = tmp_path / "contract.txt"
    contract.write_text(text, encoding="utf-8")
    page.add_init_script(RECORD)
    app = start_app(page, tmp_path, contract)
    try:
        _open_file(app)
        # ux-copy 4.4, Facts: the sample has 65 clauses.
        facts = page.locator('dd:has([data-bind="facts.clauses"])').inner_text()
        assert _flat(facts) == f"{65 + added}, split by section numbers", "the clause count"
        _check_split(_boxes(page), text, "the contract check")
        page.click('[data-act="continue"]')
        page.wait_for_url("**/privacy-check.html?review=*")
        _check_privacy(app, SAMPLE_LIST, PRIVATE_WORDS)

        # Each stage is held for a moment, so the screen can be compared with the truth.
        app.provider.set(hold_step="extract")
        page.click('[data-act="start"]')
        page.wait_for_url("**/running.html?review=*")
        review_id = _review_id(page)
        for step, stage in (("extract", 1), ("judge", 2), ("clause_type", 3)):
            app.provider.set(hold_step=step)
            page.wait_for_selector(f'#stage-list li.running[data-stage="{stage}"]')
            page.wait_for_timeout(300)
            running = page.locator("#stage-list li.running").all_inner_texts()
            done = page.locator("#stage-list li.done").all_inner_texts()
            assert (running, done) == ([STAGES[stage]], STAGES[:stage]), f"while in {step}"
            answer: Any = app.client.call("get_review", {"review_id": review_id})
            assert answer["review"]["row"]["status"] == "running", "the store while it runs"
        app.check("running, the last stage", review_id)
        app.provider.recover()
        page.wait_for_url("**/review.html?review=*")
        page.wait_for_selector("#list-walk li")
        _check_progress(page)

        assert shown_labels(page) == spec_labels(), "the labels on the screen"
        _check_split(_sheet_clauses(page), text, "the review")
        app.check("the review", review_id, small=False)
        assert app.provider.answered_twice() == [], "a request was sent twice"
        check_private(app)
        # Every added clause was read by the AI, not only the first ones.
        sent = sent_words(app)
        last = text.split("\n\nSigned for")[0].splitlines()[-1].split(" ", 1)[1]
        assert last.casefold() in sent, "the last clause never went to the AI"
    finally:
        app.client.close()


@pytest.mark.xfail(
    strict=True, reason="over about 11,000 words the finished review does not open: 1 MB limit"
)
def test_a_longer_contract_opens_after_its_review(page: Page, tmp_path: Path) -> None:
    """The limit is 50,000 words (ux-copy 4.3, Too many words). This contract has about 13,000."""
    text, _ = _long_text(12_000)
    contract = tmp_path / "contract.txt"
    contract.write_text(text, encoding="utf-8")
    app = start_app(page, tmp_path, contract)
    try:
        review_id = start_review(app)
        page.wait_for_url(re.compile(r"/(review|error)\.html"))
        page.set_default_timeout(10_000)
        assert "Ready to check" in home_row(app, review_id), "the status on Home"
        page.goto(app.url("review.html") + f"?review={review_id}")
        page.wait_for_selector("#list-walk li")
        assert shown_labels(page) == spec_labels()
    finally:
        app.client.close()


ACCENTS = {
    "Karim Benali": "Zoë Müller-Ångström",
    "Brightline Studio Ltd": "Crème Brûlée Studio Ltd",
    "27 Rue Didouche Mourad, Algiers 16000, Algeria": "27 Rue de l'Église, Orléans 45000, France",
    "Sarah Jones": "Søren Łukasiewicz",
    "Ms Jones": "Ms Łukasiewicz",
}
ACCENT_WORDS = (
    "Zoë",
    "Müller",
    "Ångström",
    "Crème",
    "Brûlée",
    "Église",
    "Orléans",
    "Søren",
    "Łukasiewicz",
    "Harbour Street",
    "09876543",
)
ACCENT_LIST = {(ACCENTS.get(value, value), count) for value, count in SAMPLE_LIST}


def _accents(text: str) -> str:
    for plain, accented in ACCENTS.items():
        text = text.replace(plain, accented)
    return text


# The same letter can be one character (é) or two (e and an accent, as some files hold it).
@pytest.mark.parametrize("form", ["NFC", "NFD"])
def test_accented_names_to_the_finished_review(
    page: Page, tmp_path: Path, form: Literal["NFC", "NFD"]
) -> None:
    """Spec 4.2: every copy of a party's typed name and address is replaced."""
    as_in_file = {word: unicodedata.normalize(form, word) for word in ACCENT_WORDS}
    text = unicodedata.normalize(form, _accents(TEXT))
    contract = tmp_path / "contract.txt"
    contract.write_text(text, encoding="utf-8")
    found = tuple(unicodedata.normalize(form, ACCENTS[name]) for name in FOUND_NAMES)
    parties = tuple(
        {**one, "name": _accents(one["name"]), "address": _accents(one["address"])}
        for one in PARTIES
    )
    app = start_app(page, tmp_path, contract, names=found)
    try:
        _open_file(app, parties)
        _check_split(_boxes(page), text, "the contract check")
        page.click('[data-act="continue"]')
        page.wait_for_url("**/privacy-check.html?review=*")
        expected = {(unicodedata.normalize(form, value), count) for value, count in ACCENT_LIST}
        _check_privacy(app, expected, tuple(as_in_file.values()))
        review_id = _run(app)
        names = ("Zoë Müller-Ångström", "Crème Brûlée Studio Ltd", "Ms Łukasiewicz")
        _check_review(app, review_id, text, tuple(unicodedata.normalize(form, n) for n in names))
        check_private(app, ACCENT_WORDS)
    finally:
        app.client.close()


@pytest.mark.xfail(
    strict=True, reason="the party fields are empty, but the page says that they are filled in"
)
def test_the_parties_are_filled_in_from_the_contract(page: Page, tmp_path: Path) -> None:
    """Spec 3 step 5 and ux-copy 4.3: "Filled in from the contract's opening lines."."""
    app = start_app(page, tmp_path)
    try:
        app.client.call("set_key", {"key": KEY})
        page.goto(app.url("new-review.html"))
        page.click('.dropzone [data-act="pick-file"]')
        page.wait_for_selector('[data-act="continue"]:visible')
        page.wait_for_timeout(500)
        assert "Filled in from the contract's opening lines." in page.inner_text("main")
        names = {page.input_value(f"#party-name-{place}") for place in (0, 1)}
        assert names == {"Karim Benali", "Brightline Studio Ltd"}
    finally:
        app.client.close()
