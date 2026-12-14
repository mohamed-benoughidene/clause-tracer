"""The requests of the answer page (S10-M1-T5).

The page is a tool for the owner. It shows the contract text and the
positions, and saves the owner's answers. It never shows a label that
the app or a model produced, and it never calls a model (Constitution
T11, Spec 8.4).
"""

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import sys
import threading
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from clause_tracer.cli.answer_keys import (
    AnswerKey,
    AnswerKeyError,
    AnswerKind,
    KeyAnswer,
    KeyStatus,
    Quote,
    check_answer,
    derive_level,
    dump_key,
    is_answered,
    key_status,
    load_key,
    rule_sha256,
)
from clause_tracer.cli.child_runner import read_file_in_child
from clause_tracer.cli.contract_set import (
    ContractFile,
    ContractText,
    blocks,
    list_contracts,
    read_contract,
)
from clause_tracer.cli.playbook_file import LIMIT_PATTERN
from clause_tracer.cli.starter import load_starter
from clause_tracer.core import (
    ClauseTracerError,
    Document,
    Level,
    NumberRule,
    Playbook,
    Position,
    PositionId,
    WordsRule,
    YesNoRule,
)

PAGE_DIR = Path(__file__).parent / "answers_page"
MAX_BODY_BYTES = 65_536
_LIMIT = re.compile(LIMIT_PATTERN)
_LEVEL_TEXT = {
    Level.PREFERRED: "preferred",
    Level.ACCEPTABLE: "acceptable",
    Level.WALK_AWAY: "walk-away",
    Level.UNSURE: "unsure",
}
_BODY_FIELDS = {"kind", "numbers", "no_limit", "level", "quotes", "later"}


@dataclass(frozen=True, slots=True, kw_only=True)
class Request:
    """One request from the page, as the server reads it."""

    method: str
    path: str
    host: str
    token: str | None
    body: bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class Response:
    """One reply to the page."""

    status: int
    content_type: str
    body: bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class AnswersApp:
    """Everything one answer page needs."""

    folder: Path
    playbook: Playbook
    port: int
    token: str
    read: Callable[..., Document]
    cache: dict[str, tuple[str, ContractText]] = field(default_factory=dict)


class _BadBody(Exception):
    """The posted answer object did not have the shape the page sends."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _Body:
    kind: AnswerKind | None
    numbers: tuple[Decimal, ...]
    no_limit: bool
    level: Level | None
    quotes: tuple[tuple[int, int], ...]
    later: bool


def handle(request: Request, app: AnswersApp) -> Response:
    """Answer one request, or give the status and code that refuse it."""

    if request.host not in (_loopback_host(app), f"localhost:{app.port}"):
        return _error(403, "forbidden")
    if request.path.startswith("/api/") and request.token != app.token:
        return _error(403, "forbidden")
    if len(request.body) > MAX_BODY_BYTES:
        return _error(413, "too_large")

    path = request.path
    if request.method == "GET" and path == "/":
        return _page_response("page.html", app)
    if request.method == "GET" and path == "/page.js":
        return _page_response("page.js", app)
    if request.method == "GET" and path == "/page.css":
        return _page_response("page.css", app)
    if request.method == "GET" and path == "/api/contracts":
        return _list_contracts(app)
    if path.startswith("/api/contracts/"):
        parts = path[len("/api/contracts/") :].split("/")
        if request.method == "GET" and len(parts) == 1:
            return _contract_detail(app, parts[0])
        if request.method == "POST" and len(parts) == 3 and parts[1] == "answers":
            return _save_answer(app, parts[0], parts[2], request.body)
        if request.method == "POST" and len(parts) == 2 and parts[1] == "rematch":
            return _rematch(app, parts[0])
    return _error(404, "not_found")


def _loopback_host(app: AnswersApp) -> str:
    return f"127.0.0.1:{app.port}"


def _page_response(name: str, app: AnswersApp) -> Response:
    data = (PAGE_DIR / name).read_bytes()
    if name == "page.html":
        data = data.replace(b"__TOKEN__", app.token.encode("utf-8"))
        return Response(status=200, content_type="text/html; charset=utf-8", body=data)
    if name == "page.js":
        return Response(status=200, content_type="text/javascript; charset=utf-8", body=data)
    return Response(status=200, content_type="text/css; charset=utf-8", body=data)


def _json_response(status: int, payload: object) -> Response:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return Response(status=status, content_type="application/json", body=body)


def _error(status: int, code: str) -> Response:
    return _json_response(status, {"error": code})


def _find_contract(app: AnswersApp, contract_id: str) -> ContractFile | None:
    for file in list_contracts(app.folder):
        if file.id == contract_id:
            return file
    return None


def _load_contract(app: AnswersApp, file: ContractFile) -> ContractText:
    digest = hashlib.sha256(file.path.read_bytes()).hexdigest()
    entry = app.cache.get(file.id)
    if entry is not None and entry[0] == digest:
        return entry[1]
    contract = read_contract(file, read=app.read)
    app.cache[file.id] = (digest, contract)
    return contract


def _key_path(app: AnswersApp, contract_id: str) -> Path:
    return app.folder / "keys" / "tables" / f"{contract_id}.toml"


def _read_key_file(app: AnswersApp, contract_id: str) -> AnswerKey | None:
    path = _key_path(app, contract_id)
    if not path.exists():
        return None
    return load_key(path.read_text(encoding="utf-8"))


def _answers_by_position(key: AnswerKey | None) -> dict[PositionId, KeyAnswer]:
    if key is None:
        return {}
    return {answer.position_id: answer for answer in key.answers}


def _answered_count(app: AnswersApp, key: AnswerKey | None) -> int:
    answers = _answers_by_position(key)
    return sum(
        1
        for position in app.playbook.positions
        if position.id in answers and is_answered(position, answers[position.id])
    )


def _status_payload(
    app: AnswersApp, contract: ContractText, key: AnswerKey | None
) -> dict[str, object]:
    status = key_status(key, app.playbook, text_sha256=contract.sha256)
    return {
        "status": status.value,
        "answered": _answered_count(app, key),
        "total": len(app.playbook.positions),
    }


def _list_contracts(app: AnswersApp) -> Response:
    contracts: list[dict[str, object]] = []
    for file in list_contracts(app.folder):
        try:
            contract = _load_contract(app, file)
            key = _read_key_file(app, file.id)
        except (AnswerKeyError, ClauseTracerError, OSError, UnicodeDecodeError, ValueError):
            contracts.append(
                {
                    "id": file.id,
                    "status": "error",
                    "answered": 0,
                    "total": len(app.playbook.positions),
                }
            )
            continue
        contracts.append(
            {
                "id": file.id,
                "status": key_status(key, app.playbook, text_sha256=contract.sha256).value,
                "answered": _answered_count(app, key),
                "total": len(app.playbook.positions),
            }
        )
    return _json_response(200, {"contracts": contracts})


def _contract_detail(app: AnswersApp, contract_id: str) -> Response:
    file = _find_contract(app, contract_id)
    if file is None:
        return _error(404, "not_found")
    try:
        contract = _load_contract(app, file)
    except ClauseTracerError as error:
        return _json_response(422, {"error": error.code})
    try:
        key = _read_key_file(app, file.id)
    except (AnswerKeyError, OSError, UnicodeDecodeError):
        return _error(409, "bad_file")
    status = key_status(key, app.playbook, text_sha256=contract.sha256)

    answers: list[dict[str, object]] = []
    if status is not KeyStatus.STALE:
        positions = {position.id: position for position in app.playbook.positions}
        try:
            _check_current_answers(app, contract, key)
        except AnswerKeyError:
            return _error(409, "bad_file")
        key_answers = key.answers if key is not None else ()
        for answer in key_answers:
            position = positions.get(answer.position_id)
            if position is None:
                continue
            answers.append(_answer_json(position, answer))

    return _json_response(
        200,
        {
            "id": file.id,
            "status": status.value,
            "blocks": [
                {
                    "clause_id": block.clause_id,
                    "number": block.number,
                    "heading": block.heading,
                    "start": block.start,
                    "end": block.end,
                    "text": contract.text[block.start : block.end],
                }
                for block in blocks(contract.text, contract.clauses)
            ],
            "positions": [
                {
                    "id": position.id,
                    "topic": position.topic,
                    "type": position.type.value,
                    "unit": position.rule.unit.value
                    if isinstance(position.rule, NumberRule)
                    else None,
                    "rules": list(_rule_lines(position)),
                    "why_note": position.why_note,
                }
                for position in app.playbook.positions
            ],
            "answers": answers,
        },
    )


def _answer_json(position: Position, answer: KeyAnswer) -> dict[str, object]:
    return {
        "position_id": answer.position_id,
        "kind": answer.kind.value if answer.kind is not None else None,
        "numbers": [str(number) for number in answer.numbers],
        "no_limit": answer.no_limit,
        "level": answer.level.value if answer.level is not None else None,
        "quotes": [
            {"start": quote.start, "end": quote.end, "text": quote.text} for quote in answer.quotes
        ],
        "later": answer.later,
        "label": derive_level(position, answer) if answer.kind is not None else None,
        "rule_changed": answer.rule_sha256 != rule_sha256(position),
    }


def _rule_lines(position: Position) -> tuple[str, ...]:
    rule = position.rule
    missing = _LEVEL_TEXT[position.missing_level]
    if isinstance(rule, NumberRule):
        unit = rule.unit.value
        preferred = str(rule.preferred_limit)
        acceptable = str(rule.acceptable_limit)
        if rule.direction.value == "lower_is_better":
            return (
                f"Preferred: {preferred} {unit} or less",
                f"Acceptable: {acceptable} {unit} or less",
                f"Walk-away: more than {acceptable} {unit}",
                f"Not in the contract: {missing}",
            )
        return (
            f"Preferred: {preferred} {unit} or more",
            f"Acceptable: {acceptable} {unit} or more",
            f"Walk-away: less than {acceptable} {unit}",
            f"Not in the contract: {missing}",
        )
    if isinstance(rule, YesNoRule):
        return (
            f"Yes: {_LEVEL_TEXT[rule.yes_level]}",
            f"No: {_LEVEL_TEXT[rule.no_level]}",
            f"Not in the contract: {missing}",
        )
    if isinstance(rule, WordsRule):
        return (
            f"Preferred: {rule.preferred}",
            f"Acceptable: {rule.acceptable}",
            f"Walk-away: {rule.walk_away}",
            f"Not in the contract: {missing}",
        )
    raise ValueError("unknown rule")


def _check_current_answers(app: AnswersApp, contract: ContractText, key: AnswerKey | None) -> None:
    if key is None:
        return
    positions = {position.id: position for position in app.playbook.positions}
    for answer in key.answers:
        position = positions.get(answer.position_id)
        if position is not None and answer.rule_sha256 == rule_sha256(position):
            check_answer(position, answer, contract.text)


def _save_answer(app: AnswersApp, contract_id: str, position_id: str, body: bytes) -> Response:
    file = _find_contract(app, contract_id)
    if file is None:
        return _error(404, "not_found")
    position = next((item for item in app.playbook.positions if item.id == position_id), None)
    if position is None:
        return _error(404, "not_found")
    try:
        contract = _load_contract(app, file)
    except ClauseTracerError as error:
        return _json_response(422, {"error": error.code})
    try:
        key = _read_key_file(app, file.id)
    except (AnswerKeyError, OSError, UnicodeDecodeError):
        return _error(409, "bad_file")
    if key is not None and key.text_sha256 != contract.sha256:
        return _error(409, "stale")
    try:
        _check_current_answers(app, contract, key)
    except AnswerKeyError:
        return _error(409, "bad_file")

    try:
        parsed = _parse_body(body)
    except _BadBody:
        return _error(400, "bad_body")
    try:
        answer = _build_answer(position, parsed, contract.text)
        check_answer(position, answer, contract.text)
    except AnswerKeyError as error:
        return _error(400, error.reason)

    answers = _answers_by_position(key)
    answers[position.id] = answer
    new_key = AnswerKey(
        contract_id=file.id,
        text_sha256=contract.sha256,
        answers=_playbook_order(app, answers.values()),
    )
    _write_key(app, new_key)
    payload = _status_payload(app, contract, new_key)
    label = derive_level(position, answer) if answer.kind is not None else None
    payload["label"] = label.value if label is not None else None
    return _json_response(200, payload)


def _playbook_order(app: AnswersApp, answers: Iterable[KeyAnswer]) -> tuple[KeyAnswer, ...]:
    order = {position.id: index for index, position in enumerate(app.playbook.positions)}
    return tuple(
        sorted(
            answers,
            key=lambda answer: (order.get(answer.position_id, len(order)), answer.position_id),
        )
    )


def _parse_body(body: bytes) -> _Body:
    try:
        data = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise _BadBody from None
    if not isinstance(data, dict) or set(data) != _BODY_FIELDS:
        raise _BadBody
    kind = _parse_kind(data["kind"])
    numbers = _parse_numbers(data["numbers"])
    no_limit = _parse_bool(data["no_limit"])
    level = _parse_level(data["level"])
    quotes = _parse_quotes(data["quotes"])
    later = _parse_bool(data["later"])
    return _Body(
        kind=kind,
        numbers=numbers,
        no_limit=no_limit,
        level=level,
        quotes=quotes,
        later=later,
    )


def _parse_kind(value: object) -> AnswerKind | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise _BadBody
    try:
        return AnswerKind(value)
    except ValueError:
        raise _BadBody from None


def _parse_level(value: object) -> Level | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise _BadBody
    try:
        return Level(value)
    except ValueError:
        raise _BadBody from None


def _parse_bool(value: object) -> bool:
    if not isinstance(value, bool):
        raise _BadBody
    return value


def _parse_numbers(value: object) -> tuple[Decimal, ...]:
    if not isinstance(value, list):
        raise _BadBody
    numbers: list[Decimal] = []
    for item in value:
        if not isinstance(item, str) or not _LIMIT.fullmatch(item):
            raise _BadBody
        numbers.append(Decimal(item))
    return tuple(numbers)


def _parse_quotes(value: object) -> tuple[tuple[int, int], ...]:
    if not isinstance(value, list):
        raise _BadBody
    quotes: list[tuple[int, int]] = []
    for item in value:
        if not isinstance(item, dict) or set(item) != {"start", "end"}:
            raise _BadBody
        start = item["start"]
        end = item["end"]
        if (
            not isinstance(start, int)
            or isinstance(start, bool)
            or not isinstance(end, int)
            or isinstance(end, bool)
        ):
            raise _BadBody
        quotes.append((start, end))
    return tuple(quotes)


def _build_answer(position: Position, body: _Body, text: str) -> KeyAnswer:
    quotes: list[Quote] = []
    for start, end in body.quotes:
        if not 0 <= start < end <= len(text):
            raise AnswerKeyError("bad_quote")
        quotes.append(Quote(start=start, end=end, text=text[start:end]))
    return KeyAnswer(
        position_id=position.id,
        rule_sha256=rule_sha256(position),
        kind=body.kind,
        numbers=body.numbers,
        no_limit=body.no_limit,
        level=body.level,
        quotes=tuple(quotes),
        later=body.later,
    )


def _write_key(app: AnswersApp, key: AnswerKey) -> None:
    path = _key_path(app, key.contract_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.tmp")
    temporary.write_text(dump_key(key), encoding="utf-8")
    os.replace(temporary, path)


def _rematch(app: AnswersApp, contract_id: str) -> Response:
    file = _find_contract(app, contract_id)
    if file is None:
        return _error(404, "not_found")
    try:
        contract = _load_contract(app, file)
    except ClauseTracerError as error:
        return _json_response(422, {"error": error.code})
    try:
        key = _read_key_file(app, file.id)
    except (AnswerKeyError, OSError, UnicodeDecodeError):
        return _error(409, "bad_file")
    if key is None or key.text_sha256 == contract.sha256:
        return _error(409, "not_stale")

    path = _key_path(app, file.id)
    shutil.copyfile(path, path.with_name(f"{path.name}.old"))
    answers: list[KeyAnswer] = []
    for answer in key.answers:
        quotes: list[Quote] = []
        for quote in answer.quotes:
            if contract.text.count(quote.text) == 1:
                start = contract.text.index(quote.text)
                quotes.append(Quote(start=start, end=start + len(quote.text), text=quote.text))
        answers.append(replace(answer, quotes=tuple(quotes)))
    new_key = replace(key, text_sha256=contract.sha256, answers=tuple(answers))
    _write_key(app, new_key)
    return _json_response(200, _status_payload(app, contract, new_key))


_CONTENT_SECURITY_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'"
)


class _Handler(BaseHTTPRequestHandler):
    app_ref: AnswersApp
    lock: Any

    def do_GET(self) -> None:
        self._respond()

    def do_POST(self) -> None:
        self._respond()

    def _respond(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        body = self.rfile.read(length) if length > 0 else b""
        request = Request(
            method=self.command,
            path=self.path,
            host=self.headers.get("Host", ""),
            token=self.headers.get("X-Answers-Token"),
            body=body,
        )
        with self.lock:
            response = handle(request, self.app_ref)
        self.send_response(response.status)
        self.send_header("Content-Type", response.content_type)
        self.send_header("Content-Security-Policy", _CONTENT_SECURITY_POLICY)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(response.body)))
        self.end_headers()
        self.wfile.write(response.body)

    def log_message(self, format: str, *args: object) -> None:
        return


def build_server(app: AnswersApp) -> ThreadingHTTPServer:
    """Build the server of one answer page, bound to loopback only."""

    class _AppHandler(_Handler):
        app_ref = app
        lock = threading.Lock()

    return ThreadingHTTPServer(("127.0.0.1", app.port), _AppHandler)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the answer page on a folder of the test set."""

    parser = argparse.ArgumentParser(prog="clause_tracer.cli.answers")
    parser.add_argument("--folder", required=True)
    parser.add_argument("--port", type=int, default=8768)
    args = parser.parse_args(argv)
    folder = Path(args.folder)
    if not (folder / "contracts").is_dir():
        print(f"No test set in: {folder}", file=sys.stderr)
        return 2
    app = AnswersApp(
        folder=folder,
        playbook=load_starter(),
        port=args.port,
        token=secrets.token_urlsafe(32),
        read=read_file_in_child,
    )
    server = build_server(app)
    host = f"127.0.0.1:{args.port}"
    print(f"Answer page: http://{host}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
