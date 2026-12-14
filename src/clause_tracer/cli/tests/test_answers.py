"""The requests of the answer page (S10-M1-T5)."""

import dataclasses
import hashlib
import json
import shutil
import socket
import threading
from decimal import Decimal
from http.client import HTTPConnection
from pathlib import Path
from typing import Any

import pytest

from clause_tracer.cli.answer_keys import (
    AnswerKey,
    AnswerKind,
    KeyAnswer,
    Quote,
    dump_key,
    load_key,
    rule_sha256,
)
from clause_tracer.cli.answers import AnswersApp, Request, build_server, handle, main
from clause_tracer.cli.starter import load_starter
from clause_tracer.core import Document, FileKind
from clause_tracer.ingest import read_text_file

SAMPLE = Path(__file__).parents[2] / "ingest" / "samples" / "developer-agreement.txt"


def _reader(data: bytes, *, name: str) -> Document:
    return read_text_file(data, kind=FileKind.TEXT, name=name)


def _app(tmp_path: Path) -> AnswersApp:
    (tmp_path / "contracts").mkdir()
    (tmp_path / "keys" / "tables").mkdir(parents=True)
    shutil.copyfile(SAMPLE, tmp_path / "contracts" / "sample.txt")
    return AnswersApp(
        folder=tmp_path,
        playbook=load_starter(),
        port=8768,
        token="secret",
        read=_reader,
    )


def _request(
    app: AnswersApp,
    method: str,
    path: str,
    *,
    body: bytes = b"",
    token: str | None = "secret",
    host: str | None = None,
) -> Request:
    return Request(
        method=method,
        path=path,
        host=host if host is not None else f"127.0.0.1:{app.port}",
        token=token,
        body=body,
    )


def _post(app: AnswersApp, path: str, payload: object) -> Any:
    response = handle(_request(app, "POST", path, body=json.dumps(payload).encode("utf-8")), app)
    return response, json.loads(response.body)


def _position(number: str) -> Any:
    return next(position for position in load_starter().positions if position.id == number)


def _text(app: AnswersApp) -> str:
    return (app.folder / "contracts" / "sample.txt").read_text(encoding="utf-8")


def _answer_body(**changes: object) -> dict[str, object]:
    body: dict[str, object] = {
        "kind": None,
        "numbers": [],
        "no_limit": False,
        "level": None,
        "quotes": [],
        "later": False,
    }
    body.update(changes)
    return body


def _key_with_one_answer(app: AnswersApp, *, text_sha256: str) -> AnswerKey:
    position = _position("1")
    return AnswerKey(
        contract_id="sample",
        text_sha256=text_sha256,
        answers=(
            KeyAnswer(
                position_id=position.id,
                rule_sha256=rule_sha256(position),
                kind=AnswerKind.MISSING,
                numbers=(),
                no_limit=False,
                level=None,
                quotes=(),
                later=False,
            ),
        ),
    )


def test_wrong_host_is_refused(tmp_path: Path) -> None:
    app = _app(tmp_path)
    response = handle(_request(app, "GET", "/", host="example.com:8768"), app)
    assert response.status == 403


def test_api_without_token_is_refused(tmp_path: Path) -> None:
    app = _app(tmp_path)
    response = handle(_request(app, "GET", "/api/contracts", token=None), app)
    assert response.status == 403


def test_unknown_contract_is_404(tmp_path: Path) -> None:
    app = _app(tmp_path)
    response = handle(_request(app, "GET", "/api/contracts/zzz"), app)
    assert response.status == 404


def test_path_tricks_are_404(tmp_path: Path) -> None:
    app = _app(tmp_path)
    for name in ("..", "a%2F.."):
        response = handle(_request(app, "GET", f"/api/contracts/{name}"), app)
        assert response.status == 404


def test_list_shows_not_started(tmp_path: Path) -> None:
    app = _app(tmp_path)
    response = handle(_request(app, "GET", "/api/contracts"), app)
    assert response.status == 200
    data = json.loads(response.body)
    assert data["contracts"] == [
        {
            "id": "sample",
            "status": "not_started",
            "answered": 0,
            "total": len(app.playbook.positions),
        }
    ]


def test_save_writes_a_loadable_key(tmp_path: Path) -> None:
    app = _app(tmp_path)
    response, data = _post(
        app,
        "/api/contracts/sample/answers/1",
        _answer_body(kind="missing"),
    )
    assert response.status == 200
    assert data["status"] == "partly"
    path = tmp_path / "keys" / "tables" / "sample.toml"
    loaded = load_key(path.read_text(encoding="utf-8"))
    assert loaded.answers[0].kind is AnswerKind.MISSING


def test_save_returns_the_label(tmp_path: Path) -> None:
    app = _app(tmp_path)
    text = _text(app)
    start = text.index("60")
    response, data = _post(
        app,
        "/api/contracts/sample/answers/1",
        _answer_body(
            kind="numbers",
            numbers=["60"],
            quotes=[{"start": start, "end": start + 2}],
        ),
    )
    assert response.status == 200
    assert data["label"] == "walk_away"


def test_save_without_a_kind_gives_a_null_label(tmp_path: Path) -> None:
    app = _app(tmp_path)
    response, data = _post(app, "/api/contracts/sample/answers/1", _answer_body())
    assert response.status == 200
    assert data["label"] is None


def test_bad_quote_is_refused_and_nothing_is_written(tmp_path: Path) -> None:
    app = _app(tmp_path)
    response, data = _post(
        app,
        "/api/contracts/sample/answers/1",
        _answer_body(
            kind="numbers",
            numbers=["60"],
            quotes=[{"start": 0, "end": 999_999}],
        ),
    )
    assert response.status == 400
    assert data == {"error": "bad_quote"}
    assert not (tmp_path / "keys" / "tables" / "sample.toml").exists()


def test_bad_key_file_is_never_overwritten(tmp_path: Path) -> None:
    app = _app(tmp_path)
    path = tmp_path / "keys" / "tables" / "sample.toml"
    path.write_text("not toml = ", encoding="utf-8")
    response, data = _post(app, "/api/contracts/sample/answers/1", _answer_body(kind="missing"))
    assert response.status == 409
    assert data == {"error": "bad_file"}
    assert path.read_text(encoding="utf-8") == "not toml = "


def test_stale_key_refuses_a_save(tmp_path: Path) -> None:
    app = _app(tmp_path)
    path = tmp_path / "keys" / "tables" / "sample.toml"
    path.write_text(dump_key(_key_with_one_answer(app, text_sha256="old")), encoding="utf-8")
    response, data = _post(app, "/api/contracts/sample/answers/1", _answer_body(kind="missing"))
    assert response.status == 409
    assert data == {"error": "stale"}


def _stale_key_with_quote(app: AnswersApp, text: str, quote_text: str) -> AnswerKey:
    position = _position("1")
    start = text.index(quote_text) if quote_text in text else 0
    return AnswerKey(
        contract_id="sample",
        text_sha256="old",
        answers=(
            KeyAnswer(
                position_id=position.id,
                rule_sha256=rule_sha256(position),
                kind=AnswerKind.NUMBERS,
                numbers=(Decimal("60"),),
                no_limit=False,
                level=None,
                quotes=(Quote(start=start, end=start + len(quote_text), text=quote_text),),
                later=False,
            ),
        ),
    )


def test_rematch_moves_a_quote(tmp_path: Path) -> None:
    app = _app(tmp_path)
    text = _text(app)
    key = _stale_key_with_quote(app, text, "within 60 days")
    path = tmp_path / "keys" / "tables" / "sample.toml"
    path.write_text(dump_key(key), encoding="utf-8")
    response, data = _post(app, "/api/contracts/sample/rematch", {})
    assert response.status == 200
    loaded = load_key(path.read_text(encoding="utf-8"))
    assert loaded.text_sha256 == hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert loaded.answers[0].quotes[0].start == text.index("within 60 days")
    assert loaded.answers[0].quotes[0].text == "within 60 days"
    assert data["status"] == "partly"


def test_rematch_drops_a_missing_quote(tmp_path: Path) -> None:
    app = _app(tmp_path)
    text = _text(app)
    key = _stale_key_with_quote(app, text, "not in this contract")
    path = tmp_path / "keys" / "tables" / "sample.toml"
    path.write_text(dump_key(key), encoding="utf-8")
    response, _ = _post(app, "/api/contracts/sample/rematch", {})
    assert response.status == 200
    loaded = load_key(path.read_text(encoding="utf-8"))
    assert loaded.answers[0].quotes == ()


def test_rematch_drops_a_quote_found_twice(tmp_path: Path) -> None:
    app = _app(tmp_path)
    text = _text(app)
    key = _stale_key_with_quote(app, text, "days")
    path = tmp_path / "keys" / "tables" / "sample.toml"
    path.write_text(dump_key(key), encoding="utf-8")
    response, _ = _post(app, "/api/contracts/sample/rematch", {})
    assert response.status == 200
    loaded = load_key(path.read_text(encoding="utf-8"))
    assert loaded.answers[0].quotes == ()


def test_the_contract_is_read_once_until_the_file_changes(tmp_path: Path) -> None:
    app = _app(tmp_path)
    calls = {"count": 0}

    def counting_reader(data: bytes, *, name: str) -> Document:
        calls["count"] += 1
        return read_text_file(data, kind=FileKind.TEXT, name=name)

    app = dataclasses.replace(app, read=counting_reader)
    handle(_request(app, "GET", "/api/contracts/sample"), app)
    handle(_request(app, "GET", "/api/contracts/sample"), app)
    assert calls["count"] == 1
    path = tmp_path / "contracts" / "sample.txt"
    path.write_text(path.read_text(encoding="utf-8") + "\nMore.\n", encoding="utf-8")
    handle(_request(app, "GET", "/api/contracts/sample"), app)
    assert calls["count"] == 2


def test_rules_lines_of_positions_1_2_3_and_10(tmp_path: Path) -> None:
    app = _app(tmp_path)
    response = handle(_request(app, "GET", "/api/contracts/sample"), app)
    assert response.status == 200
    data = json.loads(response.body)
    rules = {position["id"]: position["rules"] for position in data["positions"]}
    assert rules["1"] == [
        "Preferred: 15 days or less",
        "Acceptable: 30 days or less",
        "Walk-away: more than 30 days",
        "Not in the contract: unsure",
    ]
    assert rules["2"] == [
        "Preferred: 50 percent or more",
        "Acceptable: 25 percent or more",
        "Walk-away: less than 25 percent",
        "Not in the contract: walk-away",
    ]
    assert rules["3"] == [
        "Yes: preferred",
        "No: acceptable",
        "Not in the contract: acceptable",
    ]
    assert rules["10"] == [
        "Preferred: At most the fees paid",
        "Acceptable: Above the fees, up to 2x fees",
        "Walk-away: Above 2x fees, a fixed sum, or uncapped",
        "Not in the contract: walk-away",
    ]


# --- S10-M1-T6: the server and the command ---


@pytest.mark.enable_socket
def test_server_binds_loopback_and_sends_the_headers(tmp_path: Path) -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    app = dataclasses.replace(_app(tmp_path), port=port)
    server = build_server(app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        connection = HTTPConnection("127.0.0.1", port, timeout=5)
        connection.request("GET", "/")
        response = connection.getresponse()
        body = response.read()
        assert response.status == 200
        assert response.getheader("Content-Security-Policy") == (
            "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'"
        )
        assert response.getheader("Cache-Control") == "no-store"
        assert response.getheader("X-Content-Type-Options") == "nosniff"
        assert app.token.encode("utf-8") in body
        connection.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_main_without_a_test_set_returns_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--folder", str(tmp_path)]) == 2
    assert capsys.readouterr().err == f"No test set in: {tmp_path}\n"


# --- S10-M1-T7: the page shows the contracts ---

PAGE_DIR = Path(__file__).parents[1] / "answers_page"


def test_page_script_uses_no_html_writing() -> None:
    script = (PAGE_DIR / "page.js").read_text(encoding="utf-8")
    for name in (
        "innerHTML",
        "outerHTML",
        "insertAdjacentHTML",
        "document.write",
        "eval",
    ):
        assert name not in script


def test_page_files_have_no_outside_address() -> None:
    for name in ("page.html", "page.js", "page.css"):
        text = (PAGE_DIR / name).read_text(encoding="utf-8")
        assert "http://" not in text
        assert "https://" not in text
