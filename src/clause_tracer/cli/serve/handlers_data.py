"""The data handlers: delete, playbooks, customers, settings and the key.

Input:   the context of the request and its params.
Output:  one result object for each handler.
Effects: deletes reviews, saves playbooks, customers, settings and the key.
"""

import dataclasses
import uuid
from collections.abc import Mapping
from pathlib import Path

from clause_tracer.cli.engine import delete_all_reviews, keyring_store_of, stored_key
from clause_tracer.cli.erase import EraseFailed, erase_everything
from clause_tracer.cli.keys import OPENROUTER_KEY_ID
from clause_tracer.cli.logs import close_log, open_log
from clause_tracer.cli.playbook_file import (
    MAX_PLAYBOOK_BYTES,
    playbook_file_bytes,
    read_playbook_file,
)
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.serve.errors import ReviewRunning, ServeRefusal
from clause_tracer.cli.serve.params import need_review_id, need_str
from clause_tracer.cli.serve.runs import RUN_JOIN_SECONDS
from clause_tracer.cli.serve.session import Context
from clause_tracer.cli.serve.wire import FRAMING_BAD_PARAMS, Fault
from clause_tracer.core import (
    ModelServiceError,
    Playbook,
    PlaybookFormatError,
    PlaybookId,
    SecretStoreUnavailableError,
    StarterPlaybookError,
    apply_auto_delete_setting,
    days_in_force,
    without_why_notes,
    would_delete,
)
from clause_tracer.core import (
    check_playbook as check_playbook_problems,
)


def _stop_the_run(context: Context, *, only_review: object = None) -> None:
    """Cancel the run, wait for it, and refuse when it does not stop."""

    session = context.session
    thread = session.run_thread
    review_id = session.run_review
    if thread is None or not thread.is_alive():
        return
    if only_review is not None and review_id != only_review:
        return
    flag = session.run_flag
    if flag is not None:
        flag.set()
    thread.join(timeout=RUN_JOIN_SECONDS)
    if thread.is_alive():
        assert review_id is not None
        raise ReviewRunning(review_id)


def delete_review(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Delete one review; a missing one is not an error (I8)."""

    review_id = need_review_id(params)
    _stop_the_run(context, only_review=review_id)
    store = context.engine.store
    existed = store.load_review(review_id) is not None
    store.delete_review(review_id)
    return {"deleted": 1 if existed else 0}


def delete_all(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Delete every review and the log files, then open the log again."""

    _stop_the_run(context)
    session = context.session
    engine = context.engine
    count = delete_all_reviews(engine.store, engine.data_dir, engine.logger)
    new_logger = open_log(engine.data_dir, engine.settings.log_level)
    session.engine = dataclasses.replace(engine, logger=new_logger)
    return {"deleted": count}


def delete_everything(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Delete everything of this user, then end the engine: a new one would make a new key."""

    _stop_the_run(context)
    session = context.session
    engine = context.engine

    def close_the_files() -> None:
        # Windows deletes no open file. After this the engine has no store, so it must end.
        session.erased = True
        engine.opened.database.close()
        close_log(engine.logger)

    try:
        erase_everything(
            settings_path=context.env.settings_path,
            default_dir=context.env.default_data_dir,
            secrets=keyring_store_of(context.env),
            held=engine.data_dir,
            before_delete=close_the_files,
        )
    except EraseFailed as error:
        raise ServeRefusal("delete_failed", {"part": error.part}) from None
    return {"deleted": True}


def _entry(playbook: Playbook, playbooks: tuple[Playbook, ...]) -> Mapping[str, object]:
    return {
        "id": str(playbook.id),
        "name": playbook.name,
        "side": playbook.side,
        "starter": playbook.starter,
        "customer_id": None if playbook.customer_id is None else str(playbook.customer_id),
        "positions": len(playbook.positions),
    }


def _playbook(context: Context, playbook_id: str) -> Playbook:
    playbook = context.engine.store.load_playbook(PlaybookId(playbook_id))
    if playbook is None:
        raise CommandRefused("pick_playbook", {"id": playbook_id})
    return playbook


def list_playbooks(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Every playbook, with its counts."""

    playbooks = context.engine.store.list_playbooks()
    return {"playbooks": [_entry(playbook, playbooks) for playbook in playbooks]}


def get_playbook(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """One playbook as the text of a playbook file, with its "why this matters" notes."""

    playbook = _playbook(context, need_str(params, "playbook_id"))
    return {"file": playbook_file_bytes(playbook, with_why_notes=True).decode("utf-8")}


def save_playbook(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Save the text of one playbook file, after the same checks as an import."""

    playbook_id = PlaybookId(need_str(params, "playbook_id"))
    text = need_str(params, "file")
    stored = context.engine.store.load_playbook(playbook_id)
    if stored is not None and stored.starter:
        raise PlaybookFormatError({"reason": "starter"})
    playbook = read_playbook_file(
        text.encode("utf-8"), playbook_id=playbook_id, allow_why_notes=True
    )
    if stored is not None:
        playbook = dataclasses.replace(playbook, customer_id=stored.customer_id)
    try:
        context.engine.store.save_playbook(playbook)
    except StarterPlaybookError:
        raise PlaybookFormatError({"reason": "starter"}) from None
    return _entry(playbook, context.engine.store.list_playbooks())


def delete_playbook(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Delete one playbook; a missing one is not an error (I8)."""

    context.engine.store.delete_playbook(PlaybookId(need_str(params, "playbook_id")))
    return {}


def import_playbook(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Read one playbook file, save it (or its equal), and return its summary."""

    path = Path(need_str(params, "path"))
    try:
        with path.open("rb") as handle:
            data = handle.read(MAX_PLAYBOOK_BYTES + 1)
    except OSError:
        raise PlaybookFormatError({"reason": "unreadable"}) from None
    imported = read_playbook_file(data, playbook_id=PlaybookId(uuid.uuid4().hex))
    store = context.engine.store
    for playbook in store.list_playbooks():
        same = dataclasses.replace(without_why_notes(playbook), id=imported.id) == imported
        if not playbook.starter and same:
            return _entry(playbook, store.list_playbooks())
    store.save_playbook(imported)
    return _entry(imported, store.list_playbooks())


def export_playbook(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Write one playbook file, and refuse an existing file."""

    playbook = _playbook(context, need_str(params, "playbook_id"))
    raw_path = need_str(params, "path")
    path = Path(raw_path)
    if not path.is_absolute():
        raise Fault(FRAMING_BAD_PARAMS, {"field": "path"})
    if path.exists():
        raise CommandRefused("report_exists", {"folder": str(path.parent), "file": path.name})
    try:
        with path.open("xb") as handle:
            handle.write(playbook_file_bytes(playbook))
    except FileExistsError:
        raise CommandRefused(
            "report_exists", {"folder": str(path.parent), "file": path.name}
        ) from None
    return {"path": str(path)}


def check_playbook(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """The problems of one playbook file, without saving it."""

    text = need_str(params, "file")
    playbook = read_playbook_file(
        text.encode("utf-8"),
        playbook_id=PlaybookId("check-only"),
        allow_why_notes=True,
        check=False,
    )
    return {
        "problems": [
            {"position_id": str(problem.position_id), "code": problem.code.value}
            for problem in check_playbook_problems(playbook)
        ]
    }


def _customer_entry(customer: object, playbooks: tuple[Playbook, ...]) -> Mapping[str, object]:
    from clause_tracer.core import Customer

    assert isinstance(customer, Customer)
    return {
        "id": str(customer.id),
        "name": customer.name,
        "playbooks": sum(1 for playbook in playbooks if playbook.customer_id == customer.id),
    }


def list_customers(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Every customer, with the count of its playbooks."""

    playbooks = context.engine.store.list_playbooks()
    return {
        "customers": [
            _customer_entry(customer, playbooks)
            for customer in context.engine.store.list_customers()
        ]
    }


def save_customer(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Make a customer, or rename one that has an id."""

    from clause_tracer.core import Customer, CustomerId

    name = need_str(params, "name")
    raw_id = params.get("customer_id")
    if raw_id is not None and not isinstance(raw_id, str):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "customer_id"})
    customer_id = CustomerId(raw_id if raw_id is not None else uuid.uuid4().hex)
    try:
        customer = Customer(id=customer_id, schema_version=1, name=name)
    except ValueError:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "name"}) from None
    context.engine.store.save_customer(customer)
    return _customer_entry(customer, context.engine.store.list_playbooks())


def delete_customer(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Delete a customer and unlink its playbooks; report how many were linked."""

    from clause_tracer.core import CustomerId

    customer_id = CustomerId(need_str(params, "customer_id"))
    linked = sum(
        1
        for playbook in context.engine.store.list_playbooks()
        if playbook.customer_id == customer_id
    )
    context.engine.store.delete_customer(customer_id)
    return {"unlinked": linked}


def link_playbook(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Link one playbook to a customer, or unlink it with null."""

    from clause_tracer.core import CustomerId

    playbook = _playbook(context, need_str(params, "playbook_id"))
    raw_id = params.get("customer_id")
    if raw_id is not None and not isinstance(raw_id, str):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "customer_id"})
    customer_id = None if raw_id is None else CustomerId(raw_id)
    if customer_id is not None and context.engine.store.load_customer(customer_id) is None:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "customer_id"})
    changed = dataclasses.replace(playbook, customer_id=customer_id)
    context.engine.store.save_playbook(changed)
    return _entry(changed, context.engine.store.list_playbooks())


# The settings that need no restart, and the ones that do (I13).
_APPLIES_NOW = frozenset(
    {"theme", "text_size", "notify_when_done", "private_mode_default", "auto_delete_days"}
    | {"welcome_done"}
)
_APPLIES_AT_RESTART = frozenset(
    {"data_dir", "log_level", "default_model", "step_models", "send_why_notes"}
)
_SETTABLE = _APPLIES_NOW | _APPLIES_AT_RESTART | {"auto_delete_days"}


def _settings_json(settings: object) -> Mapping[str, object]:
    from clause_tracer.core import Settings

    assert isinstance(settings, Settings)
    values = {field: getattr(settings, field) for field in Settings.__slots__}
    values["step_models"] = dict(settings.step_models)
    return values


def get_settings(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """The settings in force, as JSON, and whether a key is saved: every page shows both."""

    from clause_tracer.cli.settings_file import load_settings

    has_key: bool | None
    try:
        has_key = stored_key(context.engine.opened) is not None
    except SecretStoreUnavailableError:
        # The password store can lock after the start. The page then keeps its own words.
        has_key = None
    return {
        "settings": _settings_json(load_settings(context.env.settings_path)),
        "has_key": has_key,
    }


def set_settings(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Save the settings given, and say which apply now and which at a restart."""

    from pydantic import ValidationError

    from clause_tracer.cli.settings_file import (
        _file_from_settings,
        _settings_from_file,
        _SettingsFile,
        load_settings,
        save_settings,
    )
    from clause_tracer.core import ConfigError

    for key in params:
        if key not in _SETTABLE:
            raise Fault(FRAMING_BAD_PARAMS, {"field": key})
    path = context.env.settings_path
    plain = _file_from_settings(load_settings(path))
    plain.update(params)
    try:
        checked = _SettingsFile.model_validate(plain)
    except ValidationError as error:
        raise ConfigError({"setting": str(error.errors()[0]["loc"][0])}) from None
    new = _settings_from_file(checked)
    save_settings(path, new)
    # The settings that apply now reach every later request; the others wait for a restart.
    in_force = {key: getattr(new, key) for key in params if key in _APPLIES_NOW}
    context.session.engine = dataclasses.replace(
        context.engine, settings=dataclasses.replace(context.engine.settings, **in_force)
    )
    result: dict[str, object] = {}
    if "auto_delete_days" in params:
        now = context.env.clock.now()
        policy = apply_auto_delete_setting(
            context.engine.store.load_auto_delete_policy(), new.auto_delete_days, now
        )
        context.engine.store.save_auto_delete_policy(policy)
        result["deleted"] = len(context.engine.store.purge_expired(now, days_in_force(policy, now)))
    asked = set(params)
    return {
        **result,
        "settings": _settings_json(new),
        "applies_now": sorted(asked & _APPLIES_NOW),
        "applies_at_restart": sorted(asked & _APPLIES_AT_RESTART),
    }


def auto_delete_preview(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """How many reviews a given auto-delete value would delete now."""

    from clause_tracer.cli.serve.params import optional_int

    days = optional_int(params, "days")
    if days is None:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "days"})
    now = context.env.clock.now()
    store = context.engine.store
    policy = apply_auto_delete_setting(store.load_auto_delete_policy(), days, now)
    rows = [
        row
        for review_id in store.list_reviews()
        if (row := store.load_review(review_id)) is not None
    ]
    return {"days": days, "would_delete": len(would_delete(rows, now, days_in_force(policy, now)))}


def get_auto_deleted(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """What auto-delete removed in this session, until the user dismisses the notice of Home."""

    deleted = context.session.auto_deleted
    if deleted is None:
        return {"count": 0, "days": None}
    return {"count": deleted.count, "days": deleted.days}


def dismiss_auto_deleted(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """The user closed the notice: Home does not show it again for the same reviews."""

    context.session.dismiss_auto_deleted()
    return {}


def set_key(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Check one key, then save it; a rejected key is not saved."""

    from clause_tracer.cli.commands import save_key
    from clause_tracer.cli.refusals import CommandRefused

    key = need_str(params, "key")
    if not key.strip():
        raise CommandRefused("key_empty", {})
    if context.env.check_key is not None and not context.env.check_key(key):
        raise CommandRefused("key_rejected", {})
    save_key(context.env, context.engine, key)
    return {"saved": True}


def remove_key(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Delete the saved key; with none saved it does nothing (I8)."""

    context.engine.opened.secrets.delete_secret(OPENROUTER_KEY_ID)
    return {"removed": stored_key(context.engine.opened) is None}


def check_key(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Say whether a key is saved and whether OpenRouter accepts it; null if it is unreachable."""

    from clause_tracer.cli.commands import saved_key_accepted

    has_key = stored_key(context.engine.opened) is not None
    try:
        accepted = saved_key_accepted(context.env, context.engine)
    except ModelServiceError:
        accepted = None
    return {"has_key": has_key, "accepted": accepted}
