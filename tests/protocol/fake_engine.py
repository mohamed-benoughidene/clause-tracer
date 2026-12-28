"""A fake engine: the protocol shapes, codes, ids and order, with no store.

Input:   a binary reader and writer, and maybe a passphrase to ask for.
Output:  the exit code of its one reader loop.
Effects: writes protocol lines; keeps drafts and reviews in memory.
"""

import json
import threading
import uuid
from collections.abc import Mapping
from typing import BinaryIO, Protocol

from clause_tracer import __version__
from clause_tracer.cli.serve.errors import error_body
from clause_tracer.cli.serve.streams import read_line
from clause_tracer.cli.serve.wire import (
    FRAMING_BAD_MESSAGE,
    FRAMING_UNKNOWN_METHOD,
    PROTOCOL_VERSION,
    Answer,
    Fault,
    Request,
    encode_line,
    parse_line,
)


class FakeEngine:
    """Answers the requests of the plan from fixed in-memory values."""

    def __init__(
        self,
        *,
        passphrase: str | None = None,
        saved_replies: bool = False,
        gate: "_Gate | None" = None,
    ) -> None:
        self._passphrase = passphrase
        self._saved_replies = saved_replies
        self._gate = gate
        self._drafts: dict[str, dict[str, object]] = {}
        self._reviews: dict[str, dict[str, object]] = {}
        self._statuses: dict[str, str] = {}
        self._positions: dict[str, list[str]] = {}
        self._decisions: dict[str, dict[str, str]] = {}
        self._ticks: set[str] = set()
        self._pending_suggestion: tuple[object, object] | None = None
        self._messages: dict[str, dict[str, object]] = {}
        self._playbooks: dict[str, dict[str, object]] = {}
        self._customers: dict[str, str] = {}
        self._key: str | None = None
        self._settings: dict[str, object] = {
            "default_model": "",
            "step_models": {},
            "private_mode_default": True,
            "send_why_notes": False,
            "auto_delete_days": 30,
            "data_dir": "/data",
            "log_level": "info",
            "theme": "system",
            "text_size": 100,
            "notify_when_done": True,
            "welcome_done": False,
        }
        self._not_covered = 1
        self._next_ask = 1
        self._reader: BinaryIO | None = None
        self._writer: BinaryIO | None = None
        self._write_lock = threading.Lock()
        self._run_lock = threading.Lock()
        self._run_review: str | None = None
        self._run_cancel = threading.Event()

    def _write(self, message: dict[str, object]) -> None:
        with self._write_lock:
            assert self._writer is not None
            self._writer.write(encode_line(message))
            self._writer.flush()

    def _fail(self, request_id: str | None, body: dict[str, object]) -> None:
        self._write({"type": "error", "id": request_id, "error": body})

    def _ask_passphrase(self) -> str | None:
        assert self._reader is not None
        ask_id = f"a{self._next_ask}"
        self._next_ask += 1
        self._write({"type": "ask", "id": ask_id, "ask": "passphrase", "params": {}})
        while True:
            line = read_line(self._reader)
            if line is None:
                return None
            try:
                message = parse_line(line)
            except Fault as fault:
                self._fail(fault.request_id, error_body(fault))
                continue
            if isinstance(message, Answer) and message.id == ask_id:
                value = message.result.get("passphrase")
                return value if isinstance(value, str) else None
            if isinstance(message, Request) and message.method == "cancel":
                self._write({"type": "response", "id": message.id, "result": {"cancelling": False}})

    def _cancel(self, request_id: str, params: dict[str, object]) -> None:
        review_id = params.get("review_id")
        with self._run_lock:
            running = self._run_review
        if running is None or review_id != running:
            self._write({"type": "response", "id": request_id, "result": {"cancelling": False}})
            return
        self._run_cancel.set()
        self._statuses[running] = "interrupted"
        if self._gate is not None:
            self._gate.open()
        self._write({"type": "response", "id": request_id, "result": {"cancelling": True}})

    def _start_run(self, request_id: str, method: str, review_id: str) -> None:
        with self._run_lock:
            running = self._run_review
            if running is not None:
                self._fail(
                    request_id, {"code": "review_running", "context": {"review_id": running}}
                )
                return
            if not self._saved_replies:
                self._fail(request_id, {"code": "no_key", "context": {}})
                return
            if method == "resume_review" and self._statuses.get(review_id) != "interrupted":
                self._fail(request_id, {"code": "not_interrupted", "context": {"id": review_id}})
                return
            self._run_review = review_id
            self._run_cancel.clear()
        self._write({"type": "response", "id": request_id, "result": {"started": True}})
        threading.Thread(target=self._run, args=(review_id,), daemon=True).start()

    def _run(self, review_id: str) -> None:
        if self._gate is not None:
            self._gate.wait()
        cancelled = self._run_cancel.is_set()
        with self._run_lock:
            if self._run_review == review_id:
                self._run_review = None
        if cancelled:
            self._write(
                {
                    "type": "event",
                    "event": "review_interrupted",
                    "review_id": review_id,
                    "code": "review_cancelled",
                    "step": "match",
                    "index": 2,
                }
            )
            return
        for index, step in enumerate(("split", "match", "text"), start=1):
            self._write(
                {
                    "type": "event",
                    "event": "step_started",
                    "review_id": review_id,
                    "step": step,
                    "index": index,
                    "total": 3,
                }
            )
        self._statuses[review_id] = "ready_to_check"
        self._positions[review_id] = ["p1", "p2", "p3"]
        self._decisions.setdefault(review_id, {})
        self._write({"type": "event", "event": "review_ready", "review_id": review_id})

    def _customer_entry(self, customer_id: str) -> dict[str, object]:
        return {
            "id": customer_id,
            "name": self._customers[customer_id],
            "playbooks": sum(
                1
                for playbook in self._playbooks.values()
                if playbook.get("customer_id") == customer_id
            ),
        }

    def _customer_entries(self) -> list[dict[str, object]]:
        return [
            self._customer_entry(customer_id)
            for customer_id in sorted(
                self._customers, key=lambda one: (self._customers[one].casefold(), one)
            )
        ]

    def _forget(self, review_id: str) -> bool:
        """Remove one review; true when it was there."""

        existed = review_id in self._drafts or review_id in self._statuses
        self._drafts.pop(review_id, None)
        self._reviews.pop(review_id, None)
        self._statuses.pop(review_id, None)
        self._positions.pop(review_id, None)
        self._decisions.pop(review_id, None)
        self._ticks.discard(review_id)
        self._messages.pop(review_id, None)
        return existed

    def _set_private_mode(self, request_id: str, params: Mapping[str, object]) -> None:
        review_id = params.get("review_id")
        mode = params.get("private_mode")
        if not _is_review_id(review_id):
            self._fail(request_id, {"code": -32602, "context": {"field": "review_id"}})
            return
        if mode not in ("on", "off"):
            self._fail(request_id, {"code": -32602, "context": {"field": "private_mode"}})
            return
        if str(review_id) not in self._drafts:
            self._fail(
                request_id, {"code": "review_not_found", "context": {"review_id": review_id}}
            )
            return
        status = self._statuses.get(str(review_id), "draft")
        if status not in ("draft", "interrupted"):
            self._fail(
                request_id,
                {"code": "not_a_draft", "context": {"id": review_id, "status": status}},
            )
            return
        self._write({"type": "response", "id": request_id, "result": {"private_mode": mode}})

    def _review_status(self, review_id: str) -> str:
        if self._statuses.get(review_id) not in ("ready_to_check", "done"):
            return self._statuses.get(review_id, "draft")
        positions = self._positions.get(review_id, [])
        decisions = self._decisions.get(review_id, {})
        all_checked = all(position in decisions for position in positions)
        tick_is_needed = self._not_covered > 0
        tick_is_set = review_id in self._ticks
        return "done" if all_checked and (not tick_is_needed or tick_is_set) else "ready_to_check"

    def _draft_help(self, review_id: str) -> dict[str, object] | None:
        if self._review_status(review_id) != "draft":
            return None
        # The parties of the sample contract (Spec 14.5), the one contract the suite sends.
        names = (
            ("Brightline Studio Ltd", "14 Harbour Street, Leeds LS1 4AB", "the Agency"),
            ("Karim Benali", "27 Rue Didouche Mourad, Algiers 16000, Algeria", "the Developer"),
        )
        parties = [
            {
                "name": name,
                "address": address,
                "yours": False,
                "role": role,
                "name_found": True,
                "address_found": True,
            }
            for name, address, role in names
        ]
        return {
            "cut_boxes": [],
            "last_fix": None,
            "kept_rows": [],
            "parties": {"source": "contract", "parties": parties},
        }

    def _label_result(self, review_id: str) -> dict[str, object]:
        positions = self._positions.get(review_id, [])
        decisions = self._decisions.get(review_id, {})
        return {
            "status": self._review_status(review_id),
            "checked": sum(1 for position in positions if position in decisions),
            "total": len(positions),
        }

    def _message_items(self, review_id: str) -> list[dict[str, object]]:
        positions = self._positions.get(review_id, [])
        items: list[dict[str, object]] = []
        for index, position in enumerate(positions):
            level = "preferred" if index == len(positions) - 1 else "acceptable"
            items.append(
                {
                    "key": position,
                    "kind": "label",
                    "position_id": position,
                    "clause_id": "1",
                    "clause_number": "1",
                    "document": None,
                    "topic": f"Topic {position}",
                    "level": level,
                }
            )
        return [item for item in items if item["level"] != "preferred"]

    def _message(self, request_id: str, method: str, params: Mapping[str, object]) -> None:
        review_id = params.get("review_id")
        if not _is_review_id(review_id) or str(review_id) not in self._positions:
            self._fail(request_id, {"code": "review_not_found", "context": {}})
            return
        rid = str(review_id)
        if self._review_status(rid) not in ("ready_to_check", "done"):
            self._fail(request_id, {"code": "not_ready_to_check", "context": {}})
            return
        items = self._message_items(rid)
        digest = json.dumps(items, sort_keys=True)
        stored = self._messages.get(rid)
        had_stored = stored is not None
        stale = stored is not None and stored.get("digest") != digest
        asked = any(key in params for key in ("tone", "ticks", "to_name", "from_name"))
        rebuilt = stale or asked
        if method == "get_message":
            rebuilt = rebuilt and had_stored
        if not had_stored or rebuilt:
            base: dict[str, object] = dict(stored or {})
            tone = str(params.get("tone") or base.get("tone") or "friendly")
            raw_ticks = params.get("ticks")
            if raw_ticks is None:
                raw_ticks = base.get("ticks", [item["key"] for item in items])
            ticks = [str(tick) for tick in raw_ticks] if isinstance(raw_ticks, list) else []
            text = str(base.get("text") or "Hi,\n\nPlease look at these points.\n\nThanks,")
            if method == "edit_message":
                text = str(params.get("text", text))
            elif method == "build_message":
                text = "Hi,\n\n" + "\n".join(ticks) + "\n\nThanks,"
            stored = {
                "text": text,
                "tone": tone,
                "ticks": ticks,
                "to_name": params.get("to_name", base.get("to_name")),
                "from_name": params.get("from_name", base.get("from_name")),
                "digest": digest,
            }
            self._messages[rid] = stored
        assert stored is not None
        self._write(
            {
                "type": "response",
                "id": request_id,
                "result": {
                    "message": {
                        "text": stored["text"],
                        "tone": stored["tone"],
                        "ticks": stored["ticks"],
                        "to_name": stored["to_name"],
                        "from_name": stored["from_name"],
                    },
                    "rebuilt": rebuilt,
                    "items": items,
                },
            }
        )

    def _ready_position(self, message: Request) -> str | None:
        review_id = message.params.get("review_id")
        if not _is_review_id(review_id) or str(review_id) not in self._positions:
            self._fail(message.id, {"code": "review_not_found", "context": {}})
            return None
        if self._review_status(str(review_id)) not in ("ready_to_check", "done"):
            self._fail(message.id, {"code": "not_ready_to_check", "context": {}})
            return None
        position_id = message.params.get("position_id")
        if position_id not in self._positions[str(review_id)]:
            self._fail(message.id, {"code": -32602, "context": {"field": "position_id"}})
            return None
        return str(review_id)

    def serve(self, reader: BinaryIO, writer: BinaryIO) -> int:
        """Read lines until the end of input, and answer them."""

        self._reader = reader
        self._writer = writer
        first: Request | None = None
        while True:
            line = read_line(reader)
            if line is None:
                return 0
            try:
                message = parse_line(line)
            except Fault as fault:
                self._fail(fault.request_id, error_body(fault))
                if fault.code == -32001:
                    return 2
                continue
            if isinstance(message, Answer):
                self._fail(
                    message.id,
                    {"code": FRAMING_BAD_MESSAGE, "context": {"reason": "unknown_ask"}},
                )
                continue
            if message.method == "cancel":
                self._cancel(message.id, message.params)
                continue
            if first is None:
                first = message
                if message.method != "hello":
                    self._fail(
                        message.id,
                        {
                            "code": FRAMING_BAD_MESSAGE,
                            "context": {"reason": "hello_first"},
                        },
                    )
                    return 2
                if self._passphrase is not None:
                    typed = self._ask_passphrase()
                    if typed != self._passphrase:
                        self._fail(message.id, {"code": "wrong_passphrase", "context": {}})
                        return 5
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {
                            "protocol_version": PROTOCOL_VERSION,
                            "app_version": __version__,
                            "store": "created",
                        },
                    }
                )
                continue
            if message.method == "hello":
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {
                            "protocol_version": PROTOCOL_VERSION,
                            "app_version": __version__,
                            "store": "created",
                        },
                    }
                )
                continue
            if message.method in ("get_auto_deleted", "dismiss_auto_deleted"):
                is_asked = message.method == "get_auto_deleted"
                nothing: dict[str, object] = {"count": 0, "days": None} if is_asked else {}
                self._write({"type": "response", "id": message.id, "result": nothing})
                continue
            if message.method == "list_reviews":
                self._write({"type": "response", "id": message.id, "result": {"reviews": []}})
                continue
            if message.method == "get_review_view":
                review_id = message.params.get("review_id")
                if not _is_review_id(review_id) or str(review_id) not in self._positions:
                    self._fail(
                        message.id,
                        {"code": "review_not_found", "context": {"review_id": review_id}},
                    )
                    continue
                if self._review_status(str(review_id)) not in ("ready_to_check", "done"):
                    self._fail(message.id, {"code": "not_ready_to_check", "context": {}})
                    continue
                positions = self._positions[str(review_id)]
                decisions = self._decisions.get(str(review_id), {})
                groups: dict[str, list[str]] = {
                    "walk_away": [],
                    "unsure": [],
                    "acceptable": [],
                    "preferred": [],
                }
                entries: list[dict[str, object]] = []
                for position in positions:
                    groups["acceptable"].append(position)
                    decision = decisions.get(position)
                    entries.append(
                        {
                            "position_id": position,
                            "topic": f"Topic {position}",
                            "type": "number",
                            "level": "acceptable",
                            "reasons": [],
                            "written_by": "code",
                            "pencilled": False,
                            "clause_ids": ["1"],
                            "clause_number": "1",
                            "evidence": [{"clause_id": "1", "start": 0, "end": 5}],
                            "panel": [{"part": "lead", "text": "Lead", "written_by": "code"}],
                            "check": (
                                None
                                if decision is None
                                else {"decision": decision, "your_label": None, "note": None}
                            ),
                        }
                    )
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {
                            "view": {
                                "positions": entries,
                                "groups": groups,
                                "counts": {name: len(ids) for name, ids in groups.items()},
                                "checked": sum(1 for one in positions if one in decisions),
                                "total": len(positions),
                                "unsure_heavy": False,
                                "law_line": {
                                    "text": "Governed by England and Wales.",
                                    "written_by": "code",
                                },
                                "not_covered": [],
                                "not_covered_read": False,
                                "missing": [],
                                "read_first": {
                                    "hidden_text": False,
                                    "hidden_count": 0,
                                    "unloaded_documents": [],
                                    "unedited_starter": False,
                                    "read": [],
                                },
                                "banner": None,
                                "labels_digest": "0" * 64,
                            }
                        },
                    }
                )
                continue
            if message.method == "get_review":
                review_id = message.params.get("review_id")
                if not _is_review_id(review_id):
                    self._fail(message.id, {"code": -32602, "context": {"field": "review_id"}})
                    continue
                if str(review_id) not in {**self._positions, **self._drafts}:
                    self._fail(
                        message.id,
                        {"code": "review_not_found", "context": {"review_id": review_id}},
                    )
                    continue
                positions = self._positions.get(str(review_id), [])
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {
                            "review": {
                                "row": {
                                    "review_id": review_id,
                                    "status": self._review_status(str(review_id)),
                                },
                                "draft": self._draft_help(str(review_id)),
                                "playbook_snapshot": {
                                    "positions": [{"id": position} for position in positions]
                                },
                            }
                        },
                    }
                )
                continue
            if message.method in ("get_message", "edit_message", "build_message"):
                self._message(message.id, message.method, message.params)
                continue
            if message.method == "set_label":
                review_id = self._ready_position(message)
                if review_id is None:
                    continue
                decision = message.params.get("decision")
                if not isinstance(decision, str):
                    self._fail(message.id, {"code": -32602, "context": {"field": "decision"}})
                    continue
                self._decisions[review_id][str(message.params["position_id"])] = decision
                self._write(
                    {"type": "response", "id": message.id, "result": self._label_result(review_id)}
                )
                continue
            if message.method == "undo_label":
                review_id = self._ready_position(message)
                if review_id is None:
                    continue
                self._decisions[review_id].pop(str(message.params["position_id"]), None)
                self._write(
                    {"type": "response", "id": message.id, "result": self._label_result(review_id)}
                )
                continue
            if message.method == "use_suggestion":
                pending = (message.params.get("review_id"), message.params.get("clause_id"))
                if self._pending_suggestion != pending:
                    self._fail(message.id, {"code": "suggestion_gone", "context": {}})
                    continue
                self._pending_suggestion = None
                self._write({"type": "response", "id": message.id, "result": {"suggestion": {}}})
                continue
            if message.method in ("rewrite_clause", "edit_suggestion"):
                closed = message.method == "rewrite_clause" and not self._saved_replies
                if closed:
                    self._fail(message.id, {"code": "no_key", "context": {}})
                    continue
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {"result": "rewritten", "suggestion": {}, "new_items": []},
                    }
                )
                self._pending_suggestion = (
                    message.params.get("review_id"),
                    message.params.get("clause_id"),
                )
                continue
            if message.method == "discard_suggestion":
                self._write({"type": "response", "id": message.id, "result": {}})
                continue
            if message.method == "discard_new_clause":
                self._write({"type": "response", "id": message.id, "result": {}})
                continue
            if message.method == "use_new_clause":
                # Nothing is pending in the fake: the same answer as the real engine gives.
                self._fail(message.id, {"code": "new_clause_gone", "context": {}})
                continue
            if message.method == "write_new_clause":
                # The fake has no AI service: the same answer as the real engine gives.
                self._fail(message.id, {"code": "no_key", "context": {}})
                continue
            if message.method == "mark_read":
                review_id = message.params.get("review_id")
                if not _is_review_id(review_id) or str(review_id) not in self._positions:
                    self._fail(message.id, {"code": "review_not_found", "context": {}})
                    continue
                if message.params.get("read") is True:
                    self._ticks.add(str(review_id))
                else:
                    self._ticks.discard(str(review_id))
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": self._label_result(str(review_id)),
                    }
                )
                continue
            if message.method == "set_key":
                key = message.params.get("key")
                if not isinstance(key, str) or not key.strip():
                    self._fail(message.id, {"code": "key_empty", "context": {}})
                    continue
                self._key = key.strip()
                self._write({"type": "response", "id": message.id, "result": {"saved": True}})
                continue
            if message.method == "remove_key":
                self._key = None
                self._write({"type": "response", "id": message.id, "result": {"removed": True}})
                continue
            if message.method == "check_key":
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {"has_key": self._key is not None, "accepted": None},
                    }
                )
                continue
            if message.method == "auto_delete_preview":
                days = message.params.get("days")
                if isinstance(days, bool) or not isinstance(days, int):
                    self._fail(message.id, {"code": -32602, "context": {"field": "days"}})
                    continue
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {"days": days, "would_delete": 0},
                    }
                )
                continue
            if message.method == "get_settings":
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {
                            "settings": dict(self._settings),
                            "has_key": self._key is not None,
                        },
                    }
                )
                continue
            if message.method == "set_settings":
                unknown = [key for key in message.params if key not in self._settings]
                if unknown:
                    self._fail(message.id, {"code": -32602, "context": {"field": unknown[0]}})
                    continue
                applies_now = {"theme", "text_size", "notify_when_done", "private_mode_default"} | {
                    "welcome_done"
                }
                self._settings.update(message.params)
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {
                            "settings": dict(self._settings),
                            "applies_now": sorted(set(message.params) & applies_now),
                            "applies_at_restart": sorted(
                                set(message.params) - applies_now - {"auto_delete_days"}
                            ),
                        },
                    }
                )
                continue
            if message.method == "list_customers":
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {"customers": self._customer_entries()},
                    }
                )
                continue
            if message.method == "save_customer":
                name = message.params.get("name")
                if not isinstance(name, str) or not name.strip():
                    self._fail(message.id, {"code": -32602, "context": {"field": "name"}})
                    continue
                raw_id = message.params.get("customer_id")
                customer_id = str(raw_id) if raw_id is not None else uuid.uuid4().hex
                self._customers[customer_id] = name
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": self._customer_entry(customer_id),
                    }
                )
                continue
            if message.method == "delete_customer":
                customer_id = str(message.params.get("customer_id"))
                unlinked = 0
                for playbook in self._playbooks.values():
                    if playbook.get("customer_id") == customer_id:
                        playbook["customer_id"] = None
                        unlinked += 1
                self._customers.pop(customer_id, None)
                self._write(
                    {"type": "response", "id": message.id, "result": {"unlinked": unlinked}}
                )
                continue
            if message.method == "link_playbook":
                playbook_id = str(message.params.get("playbook_id"))
                stored = self._playbooks.get(playbook_id)
                if stored is None:
                    self._fail(
                        message.id,
                        {"code": "pick_playbook", "context": {"id": playbook_id}},
                    )
                    continue
                raw_id = message.params.get("customer_id")
                if raw_id is not None and str(raw_id) not in self._customers:
                    self._fail(message.id, {"code": -32602, "context": {"field": "customer_id"}})
                    continue
                stored["customer_id"] = None if raw_id is None else str(raw_id)
                self._write({"type": "response", "id": message.id, "result": {}})
                continue
            if message.method == "list_playbooks":
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {"playbooks": list(self._playbooks.values())},
                    }
                )
                continue
            if message.method == "get_playbook":
                playbook_id = message.params.get("playbook_id")
                stored = self._playbooks.get(str(playbook_id))
                if stored is None:
                    self._fail(
                        message.id,
                        {"code": "pick_playbook", "context": {"id": playbook_id}},
                    )
                    continue
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {"file": stored["file"]},
                    }
                )
                continue
            if message.method == "save_playbook":
                playbook_id = message.params.get("playbook_id")
                text = message.params.get("file")
                if not isinstance(playbook_id, str) or not isinstance(text, str):
                    self._fail(message.id, {"code": -32602, "context": {}})
                    continue
                try:
                    plain = json.loads(text)
                except ValueError:
                    self._fail(
                        message.id,
                        {"code": "playbook_format", "context": {"reason": "not_json"}},
                    )
                    continue
                if not isinstance(plain, dict):
                    self._fail(
                        message.id,
                        {"code": "playbook_format", "context": {"reason": "wrong_format"}},
                    )
                    continue
                earlier = self._playbooks.get(playbook_id) or {}
                entry = {
                    "id": playbook_id,
                    "name": plain.get("name"),
                    "side": plain.get("side"),
                    "starter": False,
                    "customer_id": earlier.get("customer_id"),
                    "positions": len(plain.get("positions", [])),
                    "file": text,
                }
                self._playbooks[playbook_id] = entry
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {key: value for key, value in entry.items() if key != "file"},
                    }
                )
                continue
            if message.method == "delete_playbook":
                self._playbooks.pop(str(message.params.get("playbook_id")), None)
                self._write({"type": "response", "id": message.id, "result": {}})
                continue
            if message.method == "open_practice_review":
                result = {"review_id": "0" * 32}
                self._write({"type": "response", "id": message.id, "result": result})
                continue
            if message.method in ("rename_review", "keep_review", "mark_warning_read"):
                review_id = message.params.get("review_id")
                known = str(review_id) in {**self._drafts, **self._statuses}
                name = " ".join(str(message.params.get("name") or "").split())
                if not known:
                    self._fail(
                        message.id,
                        {"code": "review_not_found", "context": {"review_id": review_id}},
                    )
                elif message.method == "rename_review" and not name:
                    self._fail(message.id, {"code": -32602, "context": {"field": "name"}})
                else:
                    results: dict[str, dict[str, object]] = {
                        "rename_review": {"name": name},
                        "keep_review": {"days": 30},
                    }
                    result = results.get(message.method, {})
                    self._write({"type": "response", "id": message.id, "result": result})
                continue
            if message.method == "delete_review":
                review_id = message.params.get("review_id")
                if not _is_review_id(review_id):
                    self._fail(message.id, {"code": -32602, "context": {"field": "review_id"}})
                    continue
                existed = self._forget(str(review_id))
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {"deleted": 1 if existed else 0},
                    }
                )
                continue
            if message.method == "delete_everything":
                self._write({"type": "response", "id": message.id, "result": {"deleted": True}})
                return 0
            if message.method == "delete_all":
                count = len(set(self._drafts) | set(self._statuses))
                self._drafts.clear()
                self._reviews.clear()
                self._statuses.clear()
                self._positions.clear()
                self._decisions.clear()
                self._ticks.clear()
                self._write({"type": "response", "id": message.id, "result": {"deleted": count}})
                continue
            if message.method == "build_report":
                output = message.params.get("output")
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {"path": output, "notices": ["report_notice"]},
                    }
                )
                continue
            if message.method == "start_over":
                old_id = str(message.params.get("review_id"))
                new_id = message.params.get("new_review_id")
                if not _is_review_id(new_id) or new_id == old_id:
                    self._fail(message.id, {"code": -32602, "context": {"field": "new_review_id"}})
                elif old_id not in {**self._drafts, **self._statuses}:
                    self._fail(
                        message.id, {"code": "review_not_found", "context": {"review_id": old_id}}
                    )
                else:
                    counts = self._drafts.setdefault(
                        str(new_id), {"clauses": 1, "items": 1, "warnings": 0}
                    )
                    result = {"review_id": new_id, "status": "draft", **counts}
                    self._write({"type": "response", "id": message.id, "result": result})
                continue
            if message.method == "create_draft":
                review_id = message.params.get("review_id")
                if not _is_review_id(review_id):
                    self._fail(message.id, {"code": -32602, "context": {"field": "review_id"}})
                    continue
                has_path = message.params.get("path") is not None
                has_text = message.params.get("text") is not None
                if has_path == has_text:
                    self._fail(message.id, {"code": -32602, "context": {"field": "path"}})
                    continue
                self._drafts.setdefault(
                    str(review_id),
                    {"clauses": 1, "items": 1, "warnings": 0},
                )
                draft = self._drafts[str(review_id)]
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {
                            "review_id": review_id,
                            "status": "draft",
                            **draft,
                        },
                    }
                )
                continue
            if message.method == "set_private_mode":
                self._set_private_mode(message.id, message.params)
                continue
            if message.method in ("start_review", "resume_review", "rerun_review"):
                review_id = message.params.get("review_id")
                if not _is_review_id(review_id):
                    self._fail(message.id, {"code": -32602, "context": {"field": "review_id"}})
                    continue
                self._start_run(message.id, message.method, str(review_id))
                continue
            if message.method == "update_draft":
                review_id = message.params.get("review_id")
                if not _is_review_id(review_id):
                    self._fail(message.id, {"code": -32602, "context": {"field": "review_id"}})
                    continue
                if str(review_id) not in self._drafts:
                    self._fail(
                        message.id,
                        {"code": "review_not_found", "context": {"review_id": review_id}},
                    )
                    continue
                draft = self._drafts[str(review_id)]
                fixes = message.params.get("clause_fixes")
                if isinstance(fixes, list):
                    for fix in fixes:
                        is_join = isinstance(fix, dict) and fix.get("kind") == "join"
                        if is_join:
                            draft["clauses"] = max(1, int(draft["clauses"]) - 1)  # type: ignore[arg-type]
                        else:
                            draft["clauses"] = int(draft["clauses"]) + 1  # type: ignore[arg-type]
                self._write(
                    {
                        "type": "response",
                        "id": message.id,
                        "result": {
                            "review_id": review_id,
                            "status": "draft",
                            **draft,
                        },
                    }
                )
                continue
            self._fail(
                message.id,
                {
                    "code": FRAMING_UNKNOWN_METHOD,
                    "context": {"method": message.method[:40]},
                },
            )


class _Gate(Protocol):
    """The test's gate: a run waits at it until the test opens it."""

    def wait(self) -> None: ...

    def open(self) -> None: ...


def _is_review_id(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 32
        and all(character in "0123456789abcdef" for character in value)
    )


def parse_json_line(line: bytes) -> object:
    """A small helper for the fake's own checks."""

    return json.loads(line)
