"""The parent side of `provider_child.py`: the control file, the request log and common checks.

Input:   a Playwright page, a temporary folder and a contract file.
Output:  `Provider`, which takes the pretend AI provider away and gives it back, and reads
         what the app sent; `start_app` and `restart_app`, which put the real engine and the
         real Api behind a page.
Effects: starts the engine in a child process, with no network and an invented key.
"""

import json
import os
import re
import shutil
import sys
import time
import tomllib
import unicodedata
import uuid
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from playwright.sync_api import Page

from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT
from clause_tracer_shell.client import EngineClient
from clause_tracer_shell.lifecycle import _process_env, _write_settings
from clause_tracer_shell.tests.real_engine import REPO_ROOT

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from journey_checks import MIN_SENTENCE, SIZES, check_step  # noqa: E402
from provider_child import CONTROL, PROVIDER_LOG  # noqa: E402
from real_api import _start_api  # noqa: E402
from scripted_child import PLANTED_NAMES  # noqa: E402

PAGES = HERE.parent / "pages"
JOURNEY_MS = 60_000
# Invented keys, in the shape of a real one.
KEY = "sk-or-v1-invented-for-tests-1"
NEW_KEY = "sk-or-v1-invented-for-tests-2"
# The parties of the sample contract (Spec 14.5), as the user types them.
PARTIES: tuple[dict[str, Any], ...] = (
    {
        "name": "Karim Benali",
        "address": "27 Rue Didouche Mourad, Algiers 16000, Algeria",
        "yours": True,
    },
    {
        "name": "Brightline Studio Ltd",
        "address": "14 Harbour Street, Leeds LS1 4AB",
        "yours": False,
    },
)
# The names that the detector finds, as Presidio does on the user's computer.
FOUND_NAMES = ("Sarah Jones", "Ms Jones")
# What must never leave the computer: each word of a name or an address that says who it is.
PRIVATE_WORDS = (
    "Karim",
    "Benali",
    "Brightline",
    "Sarah",
    "Jones",
    "Didouche",
    "Harbour Street",
    "LS1 4AB",
    "09876543",
)
SPEC_TABLE = REPO_ROOT / "src/clause_tracer/core/tests/tables/spec_14_5.toml"


def spec_labels() -> dict[str, str]:
    """The label of each position of the sample contract, from the owner's Spec 14.5 table."""
    cases = tomllib.loads(SPEC_TABLE.read_text(encoding="utf-8"))["case"]
    return {str(case["position"]): str(case["level"]) for case in cases}


@dataclass
class Provider:
    """The pretend AI provider of one engine folder."""

    folder: Path
    control: dict[str, Any] = field(default_factory=dict)

    def set(self, **values: Any) -> None:
        """Change what the provider does from the next request on."""
        self.control.update(values)
        path = self.folder / CONTROL
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(json.dumps(self.control), encoding="utf-8")
        for left in reversed(range(20)):
            try:
                os.replace(temporary, path)
                return
            except PermissionError:  # Windows: the engine reads the file at this moment
                if left == 0:
                    raise
                time.sleep(0.05)

    def recover(self) -> None:
        """The fault is over: every request gets its answer."""
        self.set(fault=None, answer=None, good_key=None, stop=None, delay_ms=0, hold_step=None)

    def sent(self) -> list[dict[str, Any]]:
        """Every request that the app sent, with its step and if it was answered."""
        log = self.folder / PROVIDER_LOG
        if not log.exists():
            return []
        lines = log.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines]

    def answered_twice(self) -> list[str]:
        """The step of each request that was sent again after its answer came, once a time."""
        counts = Counter((one["step"], one["body"]) for one in self.sent() if one["answered"])
        return [step for (step, _), count in counts.items() for _ in range(count - 1)]


@dataclass
class App:
    """One running app: its page, its engine, and what went wrong on its pages."""

    page: Page
    client: EngineClient
    provider: Provider
    pages: Path
    contract: Path
    errors: list[str] = field(default_factory=list)

    @property
    def folder(self) -> Path:
        return self.provider.folder

    def url(self, name: str) -> str:
        return (self.pages / name).as_uri()

    def contract_text(self) -> str:
        """The words of the contract; a Word file or a PDF has them in a text file beside it."""
        return (self.folder.parent / "contract.txt").read_text(encoding="utf-8")

    def check(self, step: str, review_id: str, small: bool = True) -> None:
        """The common check of a journey step, at both window sizes or only at the normal one."""
        review = self.client.call("get_review", {"review_id": review_id})
        corpus = self.contract_text() + json.dumps(review, ensure_ascii=False)
        sizes = SIZES if small else SIZES[:1]
        check_step(self.page, self.errors, step, corpus, self.folder, sizes)

    def kill(self) -> None:
        """End the engine at once, as when the app is killed: nothing is closed or saved."""
        process = self.client._process
        assert process is not None
        process.kill()
        process.wait()

    def wait_until_gone(self) -> None:
        process = self.client._process
        assert process is not None
        process.wait(timeout=JOURNEY_MS / 1000)


def _run_app(page: Page, tmp_path: Path, contract: Path, provider: Provider) -> App:
    folder = provider.folder
    env = _process_env(folder)
    env["PYTHONPATH"] = os.pathsep.join([str(REPO_ROOT / "src"), str(REPO_ROOT)])
    client = EngineClient([sys.executable, str(HERE / "provider_child.py"), str(folder)], env)
    app = App(page, client, provider, tmp_path / "pages", contract)
    page.on("pageerror", lambda error: app.errors.append(str(error)))
    page.on(
        "console",
        lambda message: app.errors.append(message.text) if message.type == "error" else None,
    )
    page.set_default_timeout(JOURNEY_MS)
    _start_api(page, client, contract, tmp_path / "report.pdf", 0)
    return app


def start_app(
    page: Page,
    tmp_path: Path,
    contract: Path | None = None,
    names: tuple[str, ...] = FOUND_NAMES,
    max_line: int | None = None,
) -> App:
    """Start the app on a new folder. With no contract, it is the text sample of Spec 14.5.

    `max_line` lifts the app's limit for one engine answer, to look past the fault of a PDF
    whose answer is too large. The window side of it is lifted by the test.
    """
    shutil.copytree(PAGES, tmp_path / "pages")
    if contract is None:
        contract = tmp_path / "contract.txt"
        contract.write_bytes(SAMPLE_CONTRACT.read_bytes())
    folder = tmp_path / "engine"
    folder.mkdir()
    _write_settings(folder, saved_replies=True)
    (folder / PLANTED_NAMES).write_text(json.dumps(list(names)), encoding="utf-8")
    provider = Provider(folder)
    provider.set(max_line=max_line)
    provider.recover()
    return _run_app(page, tmp_path, contract, provider)


def restart_app(old: App, tmp_path: Path) -> App:
    """Open the app again on the same data, in a new window."""
    old.client.close()
    browser = old.page.context.browser
    assert browser is not None
    page = browser.new_context(no_viewport=True).new_page()
    return _run_app(page, tmp_path, old.contract, old.provider)


def draft(app: App) -> str:
    """A draft of the sample contract with both parties typed, as the first pages make it."""
    review_id = uuid.uuid4().hex
    app.client.call("create_draft", {"review_id": review_id, "path": str(app.contract)})
    app.client.call("update_draft", {"review_id": review_id, "parties": list(PARTIES)})
    return review_id


def start_review(app: App) -> str:
    """Save a key, send the sample contract and open the running page."""
    app.client.call("set_key", {"key": KEY})
    review_id = draft(app)
    app.client.call("update_draft", {"review_id": review_id, "confirm": True})
    after = app.client.position()
    app.client.call("start_review", {"review_id": review_id})
    app.page.goto(app.url("running.html") + f"?review={review_id}&after={after}")
    return review_id


def status(app: App, review_id: str) -> str:
    """The status of the review in the store."""
    answer: Any = app.client.call("get_review", {"review_id": review_id})
    return str(answer["review"]["row"]["status"])


def labels(app: App, review_id: str) -> dict[str, str]:
    """The level of each position in the store."""
    answer: Any = app.client.call("get_review_view", {"review_id": review_id})
    return {str(one["position_id"]): str(one["level"]) for one in answer["view"]["positions"]}


def shown_labels(page: Page) -> dict[str, str]:
    """The level of each position as the Labels list of the review page shows it."""
    found: Any = page.evaluate(
        """() => {
          const groups = { walk: 'walk_away', unsure: 'unsure',
                           acceptable: 'acceptable', preferred: 'preferred' };
          return Object.entries(groups).flatMap(([name, level]) =>
            [...document.querySelectorAll(`#list-${name} li[data-pid]`)]
              .map(row => [row.dataset.pid, level]));
        }"""
    )
    return {str(position): str(level) for position, level in found}


def home_row(app: App, review_id: str) -> str:
    """Open Home and return the words of the row of this review."""
    app.page.goto(app.url("home.html"))
    row = app.page.locator(f'tr[data-id="{review_id}"]')
    row.wait_for()
    return " ".join(row.inner_text().split())


def _plain(text: str) -> str:
    """The text with its JSON escapes read and each accent in one form, in small letters."""
    read = re.sub(r"\\u([0-9a-fA-F]{4})", lambda found: chr(int(found.group(1), 16)), text)
    return unicodedata.normalize("NFC", read).casefold()


def sent_words(app: App) -> str:
    """The words of every request that the app sent."""
    return "\n".join(_plain(one["body"]) for one in app.provider.sent())


def check_private(app: App, private_words: tuple[str, ...] = PRIVATE_WORDS) -> None:
    """No request and no log line holds a name, an address or a key (Spec 8.1 and 8.3)."""
    sent = app.provider.sent()
    assert sent, "nothing was sent, so this check proves nothing"
    for one in sent:
        body = _plain(one["body"])
        found = [word for word in private_words if _plain(word) in body]
        assert not found, f"a request of the step {one['step']} holds {found}"
        assert "sk-or-v1-" not in one["body"], f"a request of the step {one['step']} holds a key"
    logs = [path.read_text(encoding="utf-8") for path in (app.folder / "data").rglob("*.log*")]
    assert logs, "the engine wrote no log, so this check proves nothing"
    log = _plain("\n".join(logs))
    sentences = [
        part.strip()
        for part in re.split(r"[.\n]", app.contract_text())
        if len(part.strip()) >= MIN_SENTENCE
    ]
    assert not [part for part in sentences if _plain(part) in log], "the log holds contract text"
    assert not [word for word in private_words if _plain(word) in log], "the log holds a name"
    assert "sk-or-v1-" not in log, "the log holds a key"
