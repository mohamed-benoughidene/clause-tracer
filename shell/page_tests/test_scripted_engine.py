"""Tests of the journey engine: the scripted AI client and the held bridge (S12D-M4-T7).

These run with no browser for the client, and with a real page only for the hold.
"""

import json
import sys
import time
from pathlib import Path

import pytest
from playwright.sync_api import Page

from clause_tracer.core import NetworkUnavailableError
from clause_tracer.core.tests.shapes_for_tests import make_request

sys.path.insert(0, str(Path(__file__).resolve().parent))

from real_api import install_scripted  # noqa: E402
from scripted_child import REQUEST_LOG, ScriptingClient  # noqa: E402


def _client(tmp_path: Path, script: dict[str, list[str]]) -> ScriptingClient:
    return ScriptingClient(script, tmp_path / REQUEST_LOG)


def _lines(tmp_path: Path) -> list[dict[str, object]]:
    text = (tmp_path / REQUEST_LOG).read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def test_a_scripted_step_gives_its_answers_in_order(tmp_path: Path) -> None:
    client = _client(tmp_path, {"new_clause": ["first", "second"]})

    assert client.complete(make_request(step="new_clause")).text == "first"
    assert client.complete(make_request(step="new_clause")).text == "second"


def test_a_scripted_step_with_no_answer_left_fails_loudly(tmp_path: Path) -> None:
    client = _client(tmp_path, {"new_clause": ["only"]})
    client.complete(make_request(step="new_clause"))

    with pytest.raises(AssertionError, match="no scripted reply for step new_clause"):
        client.complete(make_request(step="new_clause"))


def test_an_unscripted_step_with_no_saved_reply_is_a_network_failure(tmp_path: Path) -> None:
    client = _client(tmp_path, {"new_clause": ["x"]})

    with pytest.raises(NetworkUnavailableError):
        client.complete(make_request(step="rewrite"))


def test_every_request_is_logged_before_it_is_answered(tmp_path: Path) -> None:
    client = _client(tmp_path, {"new_clause": ["x"]})
    client.complete(make_request(step="new_clause"))
    with pytest.raises(NetworkUnavailableError):
        client.complete(make_request(step="rewrite"))

    lines = _lines(tmp_path)
    assert [line["step"] for line in lines] == ["new_clause", "rewrite"]
    assert [line["scripted"] for line in lines] == [True, False]
    assert isinstance(lines[0]["request"], dict)


def test_a_held_bridge_answer_takes_its_time(page: Page, tmp_path: Path) -> None:
    contract = tmp_path / "contract.txt"
    contract.write_text("1. Term.\n", encoding="utf-8")
    client = install_scripted(
        page, tmp_path / "engine", contract, tmp_path / "report.pdf", {}, hold_ms=300
    )
    try:
        blank = tmp_path / "blank.html"
        blank.write_text("<p>x</p>", encoding="utf-8")
        page.goto(blank.as_uri())
        started = time.perf_counter()  # monotonic moves in steps of 16 ms on Windows
        page.evaluate("() => window.pywebview.api.app_info()")
        assert time.perf_counter() - started >= 0.3
    finally:
        client.close()
