"""The common check after each step of a journey (S12D-M4-T7, point 4).

Input:   a Playwright page, the list of console and page errors, the step name, and the
         numbers that a money amount may show (the contract text and the playbook).
Output:  none; a failed assert names the step and what it found.
Effects: resizes the page to the two test sizes and back to the first one.

The checks are: no placeholder mark in what the user reads, no console or page error, no
money amount that the contract or the playbook does not hold, and every visible button and
title inside the window (or in a box that scrolls), with no text cut by its box.
"""

import re
from pathlib import Path
from typing import Any

from playwright.sync_api import Page

MARK = "\u27e6"
SIZES = ((1280, 800), (1000, 650))
MONEY = re.compile(r"[$£]\s?(\d[\d,]*(?:\.\d+)?)")
# A text that is cut on purpose: the design shows an ellipsis for it. Each entry names the place.
ALLOWED_ELLIPSIS: tuple[str, ...] = ()  # none yet: no design ellipsis is named in the sample

LAYOUT_SCRIPT = """() => {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const shown = el => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'
      && !el.closest('.visually-hidden')  // words for a screen reader only: 1 pixel by design
      && !el.closest('[hidden]') && !el.closest('dialog:not([open])')
      && el.checkVisibility();  // false inside a closed <details>
  };
  const scrolls = el => {
    for (let up = el.parentElement; up; up = up.parentElement) {
      const o = getComputedStyle(up);
      if (/(auto|scroll)/.test(o.overflowY + o.overflowX)) return true;
    }
    return false;
  };
  const problems = [];
  for (const el of document.querySelectorAll('button, .btn, h1, h2, h3, label, .title')) {
    if (!shown(el)) continue;
    const name = el.textContent.trim().slice(0, 48) || el.outerHTML.slice(0, 80);
    const r = el.getBoundingClientRect();
    const across = r.left >= -1 && r.right <= vw + 1;
    const down = r.top >= -1 && r.bottom <= vh + 1;
    const pageScrolls = document.scrollingElement.scrollHeight > vh + 1;
    if (!across && !scrolls(el)) {
      problems.push('outside the window: ' + name);
    }
    if (!down && !pageScrolls && !scrolls(el)) problems.push('below the window: ' + name);
    const s = getComputedStyle(el);
    const cut = el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1;
    if (cut && (s.overflow === 'hidden' || s.overflow === 'clip')) {
      if (s.textOverflow === 'ellipsis') problems.push('ellipsis: ' + name);
      else problems.push('cut by its box: ' + name);
    }
  }
  return problems;
}"""


def _shown_text(page: Page) -> str:
    """What the user reads: the page text and the values of the fields."""
    return str(
        page.evaluate(
            """() => [document.body.innerText,
                ...[...document.querySelectorAll('textarea, input')].map(el => el.value || '')]
                .join('\\n')"""
        )
    )


def _layout_problems(page: Page) -> list[str]:
    found: Any = page.evaluate(LAYOUT_SCRIPT)
    return [str(item) for item in found]


# The names that the journeys confirm. A confirmed name is never in the engine's log.
CONFIRMED_NAMES: tuple[str, ...] = ("Ada Byron",)
# The contract sentences that the log must not hold are at least this long.
MIN_SENTENCE = 30


def _engine_log(folder: Path) -> str:
    """The text of every log file that the engine wrote in the test folder."""
    logs = sorted((folder / "data" / "logs").glob("*.log")) if (folder / "data").exists() else []
    return "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in logs)


def _log_problems(folder: Path) -> list[str]:
    """What the log of the engine holds that it must not: a sentence of the contract, a confirmed
    name or a key. The contract is the file that the test wrote beside the engine folder."""
    log = _engine_log(folder)
    contract = (folder.parent / "contract.txt").read_text(encoding="utf-8")
    sentences = [part.strip() for part in re.split(r"[.\n]", contract)]
    found = [part for part in sentences if len(part) >= MIN_SENTENCE and part in log]
    found += [name for name in CONFIRMED_NAMES if name in log]
    if "sk-or-v1-" in log:
        found.append("a key")
    return [item[:60] for item in found]


def check_step(
    page: Page,
    errors: list[str],
    step: str,
    corpus: str,
    folder: Path,
    sizes: tuple[tuple[int, int], ...] = SIZES,
) -> None:
    """Run the common check of one step, at each test size, and leave the page at the first."""

    assert not _log_problems(folder), f"{step}: the engine log holds private text"
    text = _shown_text(page)
    assert MARK not in text, f"{step}: a placeholder mark shows to the user"
    assert not errors, f"{step}: a console or page error: {errors}"
    for number in MONEY.findall(text):
        shown = number.strip(",.")
        assert shown in corpus, (
            f"{step}: a money amount {number} is not in the contract or playbook"
        )
    for width, height in sizes:
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(50)
        problems = [item for item in _layout_problems(page) if item not in ALLOWED_ELLIPSIS]
        assert not problems, f"{step} at {width}x{height}: {problems}"
    page.set_viewport_size({"width": SIZES[0][0], "height": SIZES[0][1]})
