"""Versioned prompt files and their rendering (S8-M2-T4).

A prompt is one text file: the system text, a line that is exactly
`=== user ===`, then the user template. A file may also hold a line that is
exactly `=== task ===` after the user template: the text before it is the
part that stays the same from call to call (the contract), the text after it
is the part that changes (the task). The two parts become two consecutive
user messages, and the adapter marks the first for the cache (S9-M4). A
released file is never edited; a change is a new file with a new version, and
`manifest.toml` locks the released files by SHA-256.
"""

import hashlib
import string
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from clause_tracer.core import PromptMessage

PROMPT_FILES = Path(__file__).parent / "prompt_files"
SEPARATOR = "=== user ==="
TASK_SEPARATOR = "=== task ==="


@dataclass(frozen=True, slots=True, kw_only=True)
class Prompt:
    """One loaded prompt file, with the hash of its exact bytes."""

    step: str
    version: int
    system: str
    user_template: str
    sha256: str
    task_template: str | None = None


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
    user_lines = lines[index + 1 :]
    task_template: str | None = None
    if TASK_SEPARATOR in user_lines:
        split = user_lines.index(TASK_SEPARATOR)
        task_template = "\n".join(user_lines[split + 1 :]).strip("\n")
        user_lines = user_lines[:split]
    return Prompt(
        step=step,
        version=version,
        system="\n".join(lines[:index]).strip("\n"),
        user_template="\n".join(user_lines).strip("\n"),
        sha256=hashlib.sha256(data).hexdigest(),
        task_template=task_template,
    )


def render_messages(prompt: Prompt, slots: Mapping[str, str]) -> tuple[PromptMessage, ...]:
    """The system and user messages of one prompt, with every slot filled.

    A prompt with a task part gives two user messages, the contract part and
    then the task part.

    A slot the template does not use is a ValueError; a slot the template
    needs but the caller did not give is a KeyError.
    """

    used = _slot_names(prompt.user_template)
    if prompt.task_template is not None:
        used |= _slot_names(prompt.task_template)
    unused = set(slots) - used
    if unused:
        raise ValueError(f"unused slot: {min(unused)}")
    user_text = prompt.user_template.format_map(_Slots(slots))
    messages = [
        PromptMessage(role="system", text=prompt.system),
        PromptMessage(role="user", text=user_text),
    ]
    if prompt.task_template is not None:
        messages.append(
            PromptMessage(role="user", text=prompt.task_template.format_map(_Slots(slots)))
        )
    return tuple(messages)


def _slot_names(template: str) -> set[str]:
    names: set[str] = set()
    for _, field, _, _ in string.Formatter().parse(template):
        if field is not None:
            names.add(field.split(".")[0].split("[")[0])
    return names
