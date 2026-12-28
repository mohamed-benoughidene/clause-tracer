"""The explorer: clicks every control of every state of a page, breadth first (S12D-M4-T7, part 1).

A STATE is the page file, the open dialogs, the open menus, the selected tab and the set of
visible controls (their kinds and labels; no dates or ids). Each state is reached again from the
start state by replaying its path of actions on a fresh page. From each state the explorer does
ONE action per control kind, waits until the page is calm, runs the common check of
journey_checks.py, and records what happened: the next state, the engine calls, and whether
anything changed. A control that changed nothing and made no call is a finding, unless the
allow-list names it.

Input:   a Playwright page, the start state (page file, fake api table, events, query), limits.
Output:  a map (a list of records, the totals, the limits reached); `write_map` writes it as JSON
         and as a Markdown table.
Effects: none outside the given folder. The api is the fake of fake_api.js: no engine, no network.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from playwright.sync_api import Page

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from journey_checks import SIZES, check_step  # noqa: E402

PAGES = HERE.parent / "pages"
FAKE_API = HERE / "fake_api.js"
# The money check accepts the amounts of the contract and the playbook; the sample holds the rates.
CONTRACT_TEXT = (
    HERE.parent.parent / "src/clause_tracer/ingest/samples/developer-agreement.txt"
).read_text(encoding="utf-8")
STARTER_FILE = HERE.parent.parent / "src/clause_tracer/cli/starters/freelancer-v1.ctplaybook"
STARTER_ENTRY = {
    "customer_id": None,
    "id": "starter-freelancer-v1",
    "name": "Freelancer receiving a service agreement from the other side",
    "positions": 11,
    "side": "service provider",
    "starter": True,
}
# Answers that every state gets unless its start table gives its own: the starter file and an
# import. Without them the fake answers null and the page code fails for a reason of the fake.
DEFAULT_ANSWERS: dict[str, Any] = {
    "list_playbooks": {"playbooks": [STARTER_ENTRY]},
    "get_playbook": {"file": STARTER_FILE.read_text(encoding="utf-8")},
    "import_playbook": STARTER_ENTRY,
}
TEXTLESS = ("button", "submit", "reset", "file", "range", "color", "image")
MAX_DEPTH = int(os.environ.get("EXPLORE_DEPTH", "4"))
MAX_STATES = int(os.environ.get("EXPLORE_STATES", "20"))

# A control that does nothing on purpose. Each entry names the reason. Matched by the control kind.
ALLOW_NOTHING: dict[str, str] = {
    "current-page-link": "the link goes to the page that is already open",
    "selected-tab": "the control already shows the choice it makes (a tab, a mode, a row)",
    "empty-key": "the page already says: Paste your key first. It starts with sk-or-.",
    "same-place": "the link goes to a place that the page already shows",
}

# A dialog that Escape must leave open. Each entry names the document that says so.
STAYS_OPEN: dict[str, str] = {
    "everything-end": 'ux-copy 4.14: "Everything deleted (stays until the window closes)"',
}

# The controls found on each page, in the order the explorer records them.
CONTROL_JS = """() => {
  const SEL = 'button, a[href], input:not([type=hidden]), textarea, select, summary, [role=tab], '
    + '[data-open], [data-menu], [data-act], [data-close], [data-key], [data-theme-set], '
    + '[data-text-set], [data-toast]';
  const shown = el => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    const hidden = s.visibility === 'hidden' || s.display === 'none';
    if (r.width <= 0 || r.height <= 0 || hidden) return false;
    if (el.closest('dialog') && !el.closest('dialog').open) return false;
    for (let n = el; n; n = n.parentElement) if (n.hidden) return false;
    return el.checkVisibility();  // false inside a closed <details>
  };
  const pathOf = el => {
    const parts = [];
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      let i = 1;
      for (let s = n.previousElementSibling; s; s = s.previousElementSibling)
        if (s.tagName === n.tagName) i++;
      parts.unshift(n.tagName.toLowerCase() + ':nth-of-type(' + i + ')');
    }
    return parts.join(' > ');
  };
  const page = location.pathname.split('/').pop();
  const out = [];
  // A dialog that is open covers the page: only its controls can be clicked.
  const modal = [...document.querySelectorAll('dialog[open]')].pop();
  const scope = modal || document;
  for (const el of scope.querySelectorAll(SEL)) {
    if (!shown(el) || el.disabled || el.getAttribute('aria-disabled') === 'true') continue;
    const tag = el.tagName.toLowerCase();
    const type = el.getAttribute('type') || '';
    const act = el.dataset.act || '';
    const open = el.dataset.open || '';
    const menu = el.dataset.menu || '';
    const href = el.getAttribute('href') || '';
    const dialog = el.closest('dialog') ? el.closest('dialog').id : '';
    const cls = (el.getAttribute('class') || '').split(/\\s+/)[0];
    const role = el.getAttribute('role') || '';
    const isTab = role === 'tab';
    const isCurrent = tag === 'a' && href && !/^(https?:|mailto:|#)/.test(href)
      && href.split('?')[0].split('#')[0] === page;
    const chosenAttrs = ['aria-selected', 'aria-pressed', 'aria-checked'];
    const chosen = chosenAttrs.some(a => el.getAttribute(a) === 'true')
      || /(^|\\s)(is-)?(selected|on|active)(\\s|$)/.test(el.getAttribute('class') || '');
    const selectedTab = chosen && (isTab || tag !== 'input');
    const label = (el.innerText || el.value || el.getAttribute('aria-label') || el.title || '')
      .trim().replace(/\\s+/g, ' ').slice(0, 40);
    const kind = [tag, type, role, act, open, menu, href.split('?')[0], cls, dialog,
      isCurrent ? 'current' : '', selectedTab ? 'selected' : ''].join('|');
    out.push({ sel: pathOf(el), kind, tag, type, act, open, menu, href, label,
      currentPage: isCurrent, selectedTab, dialog });
  }
  return out;
}"""

SIGNATURE_JS = """() => {
  const query = location.search.replace(/review=[^&]*/, 'review=*');
  const page = location.pathname.split('/').pop() + query;
  const dialogs = [...document.querySelectorAll('dialog[open]')].map(d => d.id || '?').sort();
  const menus = [...document.querySelectorAll('.menu')]
    .filter(m => !m.hidden && getComputedStyle(m).display !== 'none').map(m => m.id || '?').sort();
  const tabs = [...document.querySelectorAll('[role=tab][aria-selected=true]')]
    .map(t => t.textContent.trim()).sort();
  let hash = 0;
  const details = [...document.querySelectorAll('details')].map(d => d.open).join(',');
  const ariaSel = '[aria-expanded],[aria-pressed],[aria-selected],[aria-checked]';
  const aria = [...document.querySelectorAll(ariaSel)]
    .map(el => ['aria-expanded', 'aria-pressed', 'aria-selected', 'aria-checked']
      .map(a => el.getAttribute(a) || '').join('/')).join(',');
  const text = document.body.innerText + '|' + document.body.className + '|' + details + '|' + aria
    + '|' + document.querySelectorAll('.is-merging').length;  // the frame of a row to join
  for (let i = 0; i < text.length; i++) hash = (hash * 31 + text.charCodeAt(i)) | 0;
  return { page, dialogs, menus, tabs, shown: hash };
}"""


@dataclass
class Start:
    """A start state: the page file, its query, the api table and the events the fake serves."""

    name: str
    page: str
    table: dict[str, Any]
    query: str = ""
    events: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Action:
    kind: str  # click, fill, select, check
    sel: str
    value: str = ""


@dataclass
class Control:
    sel: str
    kind: str
    tag: str
    type: str
    label: str
    act: str
    open: str
    menu: str
    href: str
    current_page: bool
    selected_tab: bool
    dialog: str


@dataclass
class Result:
    state: str
    control: str
    action: str
    outcome: str  # changed, nothing, used
    next_state: str
    calls: list[str]
    check: str
    escape: str
    note: str = ""


class Explorer:
    """Breadth-first walk over the controls of one start state."""

    def __init__(
        self,
        start: Start,
        workdir: Path,
        fill_text: str = "Test text",
        other_starts: frozenset[str] = frozenset(),
    ) -> None:
        self.start = start
        self.other_starts = other_starts  # page files that have a walk of their own
        self.workdir = workdir
        self.fill_text = fill_text
        self.states: dict[str, dict[str, Any]] = {}
        self.records: list[Result] = []
        self.skipped_repeats = 0
        self.limits: list[str] = []
        self.broken_checks: list[str] = []
        self.controls_found = 0
        self.controls_used = 0
        self.page: Page | None = None
        self.errors: list[str] = []
        self.calls: list[str] = []
        self.corpus_folder = workdir / "engine"
        self.corpus_folder.mkdir(parents=True, exist_ok=True)
        (workdir / "contract.txt").write_text("", encoding="utf-8")

    # ----- page set-up -------------------------------------------------------------------

    def _install(self, page: Page) -> None:
        self.calls = []
        script = FAKE_API.read_text(encoding="utf-8")
        table = {**DEFAULT_ANSWERS, **self.start.table}
        script = script.replace("__TABLE__", json.dumps(table))
        script = script.replace("__EVENTS__", json.dumps(self.start.events))
        page.add_init_script(
            "window.__record = n => { if (window.__explore_call) window.__explore_call(n); };"
        )
        page.add_init_script(script)
        page.expose_function("__explore_call", lambda name: self.calls.append(str(name)))
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.on(
            "console",
            lambda message: self.errors.append(message.text) if message.type == "error" else None,
        )

    def _url(self) -> str:
        url = (PAGES / self.start.page).as_uri()
        return url + (("?" + self.start.query) if self.start.query else "")

    def open_start(self, page: Page) -> None:
        self.page = page
        page.context.grant_permissions(["clipboard-read", "clipboard-write"])
        self._install(page)
        self._log("open " + self.start.name)
        page.goto(self._url())
        self._calm()

    def _eval(self, script: str, arg: Any = None) -> Any:
        """Evaluate in the page. A read that meets a navigation waits, then retries."""
        assert self.page is not None
        for attempt in range(5):
            try:
                if arg is None:
                    return self.page.evaluate(script)
                return self.page.evaluate(script, arg)
            except Exception as failure:  # noqa: BLE001 - only the navigation error is retried
                if "navigation" not in str(failure) or attempt == 4:
                    raise
                self.page.wait_for_load_state()
        return None

    def _log(self, text: str) -> None:
        if os.environ.get("EXPLORE_LOG"):
            with open(os.environ["EXPLORE_LOG"], "a", encoding="utf-8") as log:
                log.write(text + "\n")

    def _calm(self) -> None:
        """Wait until the page makes no change and no call for 200 ms, or 3 s pass."""
        assert self.page is not None
        last = None
        for _ in range(30):
            self.page.wait_for_timeout(100)
            now = (self._eval(SIGNATURE_JS), len(self.calls), self.page.url)
            if now == last:
                return
            last = now

    # ----- state identity -----------------------------------------------------------------

    def state_name(self, controls: list[Control]) -> str:
        assert self.page is not None
        sig = self._eval(SIGNATURE_JS)
        kinds = sorted({c.kind + "|" + c.label for c in controls})
        digest = hashlib.sha1("\n".join(kinds).encode("utf-8")).hexdigest()[:8]
        parts = [
            sig["page"],
            "dlg:" + "+".join(sig["dialogs"]),
            "menu:" + "+".join(sig["menus"]),
            "tab:" + "+".join(sig["tabs"]),
            digest,
        ]
        return " ".join(parts)

    def controls_here(self) -> list[Control]:
        assert self.page is not None
        raw = self._eval(CONTROL_JS)
        return [Control(**{self._key(k): v for k, v in item.items()}) for item in raw]

    @staticmethod
    def _key(name: str) -> str:
        return {"currentPage": "current_page", "selectedTab": "selected_tab"}.get(name, name)

    # ----- actions --------------------------------------------------------------------------

    def _do(self, action: Action) -> None:
        assert self.page is not None
        locator = self.page.locator(action.sel).first
        if action.kind == "click":
            locator.click(timeout=5000)
        elif action.kind == "fill":
            value = "1" if locator.get_attribute("type") == "number" else action.value
            locator.fill(value, timeout=5000)
        elif action.kind == "select":
            count = locator.evaluate("el => el.options.length")
            if count > 1:
                locator.select_option(index=count - 1, timeout=5000)
        elif action.kind == "check":
            locator.click(timeout=5000)

    def _replay(self, path: list[Action]) -> None:
        self._install_fresh()
        for step in path:
            self._do(step)
            self._calm()

    def _install_fresh(self) -> None:
        assert self.page is not None
        self.page.goto("about:blank")
        self.calls = []
        self.errors = []
        self.page.goto(self._url())
        self._calm()

    def _action_for(self, control: Control) -> Action:
        if control.tag == "select":
            return Action("select", control.sel)
        if control.tag == "input" and control.type in ("checkbox", "radio"):
            return Action("check", control.sel)
        if control.tag == "textarea" or (control.tag == "input" and control.type not in TEXTLESS):
            return Action("fill", control.sel, self.fill_text)
        return Action("click", control.sel)

    def _outcome_allowed(self, control: Control) -> str:
        if control.current_page:
            return "current-page-link"
        if control.selected_tab:
            return "selected-tab"
        if control.act == "save-key":
            return "empty-key"
        if control.tag == "a" and control.href.startswith("#"):
            return "same-place"
        return ""

    def _check(self, step: str) -> str:
        assert self.page is not None
        errors = list(self.errors)
        try:
            # An open menu keeps its place when the window changes size: checked at one size.
            menu_open = self._eval(SIGNATURE_JS)["menus"]
            sizes = SIZES[:1] if menu_open else SIZES
            check_step(self.page, errors, step, CONTRACT_TEXT, self.corpus_folder, sizes)
        except AssertionError as failure:
            self.broken_checks.append(f"{step}: {failure}")
            return "BROKEN: " + str(failure)[:160]
        return "ok"

    def _escape(self, opener_sel: str) -> str:
        """Press Escape after an action that opened something, and check the focus went back."""
        assert self.page is not None
        opened = self._eval(
            "() => document.querySelectorAll('dialog[open], .menu:not([hidden])').length"
        )
        if opened == 0:
            return ""
        self.page.keyboard.press("Escape")
        self._calm()
        still = self._eval(
            "() => document.querySelectorAll('dialog[open], .menu:not([hidden])').length"
        )
        focus_back = self._eval(
            """(sel) => { const el = document.querySelector(sel);
                return el !== null && document.activeElement === el; }""",
            opener_sel,
        )
        if still:
            left = self._eval("() => [...document.querySelectorAll('dialog[open]')].map(d => d.id)")
            if left and all(name in STAYS_OPEN for name in left):
                return "Escape left it open: " + "; ".join(STAYS_OPEN[name] for name in left)
            return "Escape did not close"
        if not focus_back:
            where = self._eval(
                """() => { const el = document.activeElement;
                    if (!el || el === document.body) return 'nothing';
                    return (el.getAttribute('aria-label') || el.textContent || el.id || el.tagName)
                        .trim().slice(0, 40); }"""
            )
            # A window that changed inside a dialog gives the focus to what opened the dialog.
            is_lost = where == "nothing"
            return f"Escape closed; focus {'lost' if is_lost else 'on: ' + where}"
        return "Escape closed; focus back"

    def explore_action(
        self, path: list[Action], control: Control, action: Action, replay: bool = True
    ) -> Result:
        """Replay the path to the state (unless the page is still in it), do one action, record."""
        assert self.page is not None
        if replay:
            self._replay(path)
        before = self._eval(SIGNATURE_JS)
        before_url = self.page.url
        before_calls = len(self.calls)
        before_opened = self._eval("() => (window.__fake ? window.__fake.openLink.length : 0)")
        before_controls = self.controls_here()
        state_before = self.state_name(before_controls)
        self.controls_used += 1
        allowed = self._outcome_allowed(control)
        self.errors = []
        note = ""
        if control.current_page:
            # A link to the page that is open would only reload it: it is not clicked.
            note = ALLOW_NOTHING["current-page-link"]
        else:
            try:
                self._do(action)
            except Exception as failure:  # noqa: BLE001 - an unclickable control is a finding
                if before["menus"]:
                    note = "covered by the open menu"  # a person closes the menu first
                else:
                    note = f"not clickable: {str(failure).splitlines()[0][:120]}"
        self._calm()
        after = self._eval(SIGNATURE_JS)
        after_url = self.page.url
        new_calls = self.calls[before_calls:]
        if self._eval("() => (window.__fake ? window.__fake.openLink.length : 0)") > before_opened:
            new_calls.append("open_link")
        changed = after != before or after_url != before_url
        if action.kind in ("fill", "select", "check"):
            outcome = "used"
        elif changed or new_calls:
            outcome = "changed"
        else:
            outcome = "nothing"
        check = self._check(f"{state_before} / {control.label or control.kind}")
        state_after = self.state_name(self.controls_here())
        escape = ""
        if outcome == "changed" and self.page.url == after_url:
            escape = self._escape(control.sel)
        return Result(
            state=state_before,
            control=f"{control.tag} {control.label or control.act or control.open or control.kind}",
            action=action.kind,
            outcome=outcome,
            next_state=state_after,
            calls=new_calls,
            check=check,
            escape=escape,
            note=note or (ALLOW_NOTHING.get(allowed, "") if outcome == "nothing" else ""),
        )

    # ----- the walk -----------------------------------------------------------------------

    def walk(self, page: Page) -> None:
        self.open_start(page)
        root = self.controls_here()
        name = self.state_name(root)
        self.states[name] = {"path": [], "depth": 0}
        queue: list[str] = [name]
        seen_kinds_total = 0
        while queue:
            current = queue.pop(0)
            info = self.states[current]
            if len(self.states) > MAX_STATES:
                self.limits.append(f"states: stopped at {MAX_STATES} states")
                break
            if info["depth"] >= MAX_DEPTH:
                continue
            path: list[Action] = info["path"]
            self._replay(path)
            controls = self.controls_here()
            self.controls_found += len(controls)
            seen: set[str] = set()
            base_sig = self._eval(SIGNATURE_JS)
            base_url = self.page.url if self.page else ""
            for control in controls:
                if control.kind in seen:
                    self.skipped_repeats += 1
                    continue
                seen.add(control.kind)
                action = self._action_for(control)
                self._log(f"{current[:60]} | {control.tag} {control.label[:30]} | {action.kind}")
                still_here = (
                    self._eval(SIGNATURE_JS) == base_sig
                    and self.page is not None
                    and self.page.url == base_url
                )
                result = self.explore_action(path, control, action, replay=not still_here)
                self.records.append(result)
                nxt = result.next_state
                if result.outcome == "changed" and nxt not in self.states:
                    if len(self.states) >= MAX_STATES:
                        self.limits.append(f"states: stopped at {MAX_STATES} states")
                        continue
                    self.states[nxt] = {"path": path + [action], "depth": info["depth"] + 1}
                    # A page with a walk of its own is recorded here and walked there.
                    page_file = nxt.split(" ")[0].split("?")[0]
                    if page_file != "blank" and page_file not in self.other_starts:
                        queue.append(nxt)
            seen_kinds_total += len(seen)
        if self.states and len(self.states) > MAX_STATES:
            self.limits.append(f"states: stopped at {MAX_STATES} states")
        if any(state["depth"] >= MAX_DEPTH for state in self.states.values()):
            self.limits.append(f"depth: states at depth {MAX_DEPTH} were not walked further")

    # ----- results ----------------------------------------------------------------------

    def totals(self) -> dict[str, Any]:
        nothing = [r for r in self.records if r.outcome == "nothing" and not r.note]
        broken = [r for r in self.records if r.check.startswith("BROKEN")]
        return {
            "states": len(self.states),
            "controls_found": self.controls_found,
            "controls_used": self.controls_used,
            "skipped_repeats": self.skipped_repeats,
            "did_nothing": len(nothing),
            "allowed_nothing": len([r for r in self.records if r.outcome == "nothing" and r.note]),
            "broken_checks": len(broken),
            "limits": sorted(set(self.limits)),
        }

    def findings(self) -> list[str]:
        out = []
        for r in self.records:
            if r.outcome == "nothing" and not r.note:
                out.append(f"did nothing: {r.state} / {r.control}")
            if r.check.startswith("BROKEN"):
                out.append(f"check: {r.state} / {r.control}: {r.check}")
            if r.escape.startswith("Escape did not") or "focus lost" in r.escape:
                out.append(f"escape: {r.state} / {r.control}: {r.escape}")
            if r.next_state.startswith("error.html") and not r.state.startswith("error.html"):
                out.append(f"went to the error page: {r.state} / {r.control}: {r.next_state}")
            if r.note.startswith("not clickable"):
                out.append(f"not clickable: {r.state} / {r.control}: {r.note}")
        return out

    def as_dict(self) -> dict[str, Any]:
        return {
            "start": self.start.name,
            "totals": self.totals(),
            "findings": self.findings(),
            "records": [r.__dict__ for r in self.records],
        }


def write_map(explorer: Explorer, folder: Path) -> tuple[Path, Path]:
    """Write the map as JSON and as a Markdown table in `folder`."""
    folder.mkdir(parents=True, exist_ok=True)
    data = explorer.as_dict()
    json_path = folder / f"{explorer.start.name}.json"
    md_path = folder / f"{explorer.start.name}.md"
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        f"# Explorer map: {explorer.start.name}",
        "",
        "| State | Control | Action | What happened | Next state | Calls | Check | Escape | Note |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in explorer.records:
        lines.append(
            f"| {r.state} | {r.control} | {r.action} | {r.outcome} | {r.next_state} | "
            f"{', '.join(r.calls)} | {r.check} | {r.escape} | {r.note} |"
        )
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, md_path


StartFactory = Callable[[], Start]
