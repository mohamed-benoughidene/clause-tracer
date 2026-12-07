"""Versioned prompt files and their rendering (S8-M2-T4).

A prompt is one text file: the system text, a line that is exactly
`=== user ===`, then the user template. A released file is never edited;
a change is a new file with a new version, and `manifest.toml` locks the
released files by SHA-256.
"""

import hashlib
import string
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from clause_tracer.core import PromptMessage

PROMPT_FILES = Path(__file__).parent / "prompt_files"
SEPARATOR = "=== user ==="


@dataclass(frozen=True, slots=True, kw_only=True)
class Prompt:
    """One loaded prompt file, with the hash of its exact bytes."""

    step: str
    version: int
    system: str
    user_template: str
    sha256: str


class _Slots(dict[str, str]):
    """The slot values; a missing name raises KeyError."""

    def __missing__(self, key: str) -> str:
        raise KeyError(key)


def load_prompt(step: str, version: int, *, folder: Path | None = None) -> Prompt:
    """Read one prompt file, or raise ValueError when it is missing or broken."""

    base = PROMPT_FILES if folder is None else folder
    path = base / f"{step}_v{version}.txt"
    if not path.is_file():
        raise ValueError(f"no prompt file: {path.name}")
    data = path.read_bytes()
    lines = data.decode("utf-8").split("\n")
    if SEPARATOR not in lines:
        raise ValueError(f"{path.name} has no separator line")
    index = lines.index(SEPARATOR)
    return Prompt(
        step=step,
        version=version,
        system="\n".join(lines[:index]).strip("\n"),
        user_template="\n".join(lines[index + 1 :]).strip("\n"),
        sha256=hashlib.sha256(data).hexdigest(),
    )


def render_messages(prompt: Prompt, slots: Mapping[str, str]) -> tuple[PromptMessage, ...]:
    """The system and user messages of one prompt, with every slot filled.

    A slot the template does not use is a ValueError; a slot the template
    needs but the caller did not give is a KeyError.
    """

    used = _slot_names(prompt.user_template)
    unused = set(slots) - used
    if unused:
        raise ValueError(f"unused slot: {min(unused)}")
    user_text = prompt.user_template.format_map(_Slots(slots))
    return (
        PromptMessage(role="system", text=prompt.system),
        PromptMessage(role="user", text=user_text),
    )


def _slot_names(template: str) -> set[str]:
    names: set[str] = set()
    for _, field, _, _ in string.Formatter().parse(template):
        if field is not None:
            names.add(field.split(".")[0].split("[")[0])
    return names
