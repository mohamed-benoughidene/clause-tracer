"""Saved AI replies for a test run: write them, read them back (S12A-M3-T6).

Input:   a mapping of request hashes to replies, or a file path.
Output:  a replay client, or the file written.
Raises:  `ConfigError({"setting": "saved_replies"})` for a bad file.
Effects: reads or writes one JSON file. It never builds a client that sends.
"""

import json
from collections.abc import Mapping
from pathlib import Path

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.core import (
    AiReply,
    ConfigError,
    ReplayAiClient,
    StorageCorruptError,
    canonical_json_bytes,
)

FORMAT = 1
MAX_BYTES = 64 * 1024 * 1024


def _refused() -> ConfigError:
    return ConfigError({"setting": "saved_replies"})


def save_saved_replies(client_recordings: Mapping[str, AiReply], path: Path) -> None:
    """Write the recordings in the one format the loader reads."""

    data = {
        "format": FORMAT,
        "recordings": {
            key: json.loads(canonical_json_bytes(reply)) for key, reply in client_recordings.items()
        },
    }
    text = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    path.write_text(text, encoding="utf-8")


def load_saved_replies(path: Path) -> ReplayAiClient:
    """Read a saved-replies file into a client that only replays."""

    try:
        if not path.is_file() or path.stat().st_size > MAX_BYTES:
            raise _refused()
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise _refused()
        recordings = data.get("recordings")
        if not isinstance(recordings, dict):
            raise _refused()
        replies: dict[str, AiReply] = {}
        for key, value in recordings.items():
            if not isinstance(key, str):
                raise _refused()
            replies[key] = decode(canonical_json_bytes(value), AiReply, part="saved_replies")
    except (OSError, ValueError, TypeError, KeyError, StorageCorruptError):
        raise _refused() from None
    return ReplayAiClient(replies)
