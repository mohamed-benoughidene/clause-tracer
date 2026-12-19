"""Fill a store with the canary, then exit without closing (S6-M3-T8).

Run as a child process so a crash leaves its write-ahead log behind.
"""

import dataclasses
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from clause_tracer.adapters.storage import (
    Database,
    SqlCipherReviewStore,
    SqlCipherSecretStore,
    create_database,
)
from clause_tracer.core import (
    KeySource,
    KeySourceRecord,
    PromptMessage,
    RawKind,
    Wording,
    WrittenBy,
    request_sha256,
)
from clause_tracer.core.tests.shapes_for_tests import (
    EchoInputs,
    make_customer,
    make_derived_record,
    make_message_state,
    make_playbook,
    make_position_check,
    make_raw_record,
    make_record,
    make_review_row,
    make_suggestion,
)

CANARY = "Kestrel7Canary"
MASTER_KEY = bytes(range(32))
KEY_SOURCE = KeySourceRecord(
    schema_version=1, source=KeySource.SYSTEM_KEY_STORE, passphrase_wrap=None
)
NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC)


def fill_store(folder: Path) -> Database:
    """Save the canary in all thirteen places, and return the open database."""

    database = create_database(folder, MASTER_KEY, KEY_SOURCE)
    store = SqlCipherReviewStore(database, input_classes={"echo": EchoInputs})

    store.create_review(dataclasses.replace(make_review_row("review-1", NOW), name=CANARY))

    store.save_raw(
        dataclasses.replace(
            make_raw_record("raw-1", "review-1", RawKind.SOURCE_FILE),
            payload=CANARY.encode(),
        )
    )

    store.save_derived(
        dataclasses.replace(make_derived_record("der-1", "review-1"), output=CANARY.encode())
    )

    base = make_record("rec-1", "review-1", NOW)
    assert base.reply is not None
    request = dataclasses.replace(base.request, messages=(PromptMessage(role="user", text=CANARY),))
    reply = dataclasses.replace(base.reply, raw_body=CANARY.encode(), text=CANARY)
    store.save_record(
        dataclasses.replace(
            base, request=request, reply=reply, request_sha256=request_sha256(request)
        )
    )

    store.save_position_check(
        dataclasses.replace(
            make_position_check("review-1", "p1", NOW),
            note=Wording(text=CANARY, written_by=WrittenBy.USER),
        )
    )

    store.save_suggestion(
        dataclasses.replace(
            make_suggestion("review-1", "c1", NOW),
            instruction=Wording(text=CANARY, written_by=WrittenBy.USER),
            after=Wording(text=CANARY, written_by=WrittenBy.AI),
        )
    )

    store.save_message_state(
        dataclasses.replace(
            make_message_state("review-1", NOW),
            text=Wording(text=CANARY, written_by=WrittenBy.AI),
            to_name=CANARY,
        )
    )

    playbook = make_playbook("pb-1")
    store.save_playbook(
        dataclasses.replace(
            playbook,
            name=CANARY,
            positions=(dataclasses.replace(playbook.positions[0], topic=CANARY),),
        )
    )

    SqlCipherSecretStore(database).put_secret("openrouter", CANARY)
    store.save_customer(dataclasses.replace(make_customer("cust-1"), name=CANARY))
    return database


if __name__ == "__main__":
    fill_store(Path(sys.argv[1]))
    os._exit(0)
