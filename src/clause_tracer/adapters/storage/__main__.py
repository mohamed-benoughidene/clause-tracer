"""Run the storage adapter alone: python -m clause_tracer.adapters.storage."""

import tempfile
from datetime import UTC, datetime
from pathlib import Path

from clause_tracer.adapters.storage import (
    SqlCipherReviewStore,
    create_database,
    open_database,
)
from clause_tracer.core import (
    KeySource,
    KeySourceRecord,
    PlaybookId,
    PrivacyMode,
    RawKind,
    RawRecord,
    RecordId,
    ReviewId,
    ReviewRow,
    ReviewStatus,
)

MASTER_KEY = bytes(range(32))
KEY_SOURCE = KeySourceRecord(
    schema_version=1, source=KeySource.SYSTEM_KEY_STORE, passphrase_wrap=None
)
NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC)
SAMPLE_TEXT = b"Payment is due in 30 days."


def main() -> int:
    """Make a store, read a record back, and scan the files for plain text."""

    with tempfile.TemporaryDirectory() as folder_name:
        folder = Path(folder_name)
        database = create_database(folder, MASTER_KEY, KEY_SOURCE)
        version = str(database.execute("PRAGMA cipher_version")[0][0])
        provider = str(database.execute("PRAGMA cipher_provider_version")[0][0])
        print(f"SQLCipher {version}; {provider}")

        store = SqlCipherReviewStore(database, input_classes={})
        store.create_review(
            ReviewRow(
                review_id=ReviewId("review-1"),
                schema_version=1,
                name="Sample review",
                status=ReviewStatus.DRAFT,
                playbook_id=PlaybookId("playbook-1"),
                privacy_mode=PrivacyMode.ON,
                created_at=NOW,
                last_change=NOW,
            )
        )
        saved = RawRecord(
            record_id=RecordId("raw-1"),
            schema_version=1,
            review_id=ReviewId("review-1"),
            kind=RawKind.SOURCE_FILE,
            payload=SAMPLE_TEXT,
            saved_at=NOW,
        )
        store.save_raw(saved)
        database.close()
        print("store made: reviews.db and key-source.json")

        reopened = open_database(folder, MASTER_KEY)
        try:
            reader = SqlCipherReviewStore(reopened, input_classes={})
            loaded = reader.load_raw(ReviewId("review-1"), RawKind.SOURCE_FILE)
        finally:
            reopened.close()
        read_back_differs = loaded != (saved,)
        if read_back_differs:
            print("one review saved, closed, opened: the record read back differs")
        else:
            print("one review saved, closed, opened and read back")

        found = any(
            SAMPLE_TEXT in path.read_bytes() for path in folder.rglob("*") if path.is_file()
        )
        note = "yes" if found else "no"
        print(f"sample text found in the files on disk: {note}")
    return 1 if read_back_differs or found else 0


if __name__ == "__main__":
    raise SystemExit(main())
