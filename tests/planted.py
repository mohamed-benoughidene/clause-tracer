"""The planted personal-data cases for the detector tests (S7-M5-T3, Spec 11).

The text is invented by Faker. Every offset is computed by code. The regression
set (seed 7, templates T1 to T4) is development data. The promise set (seed 11,
templates T5 to T8) is run once, in S7-M5-T4, and no template changes after that
run (stage 7 question 12).

Run `uv run python tests/planted.py --write` to save the cases and their
manifest. That command is the only way to regenerate the saved files (T11).
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from faker import Faker

from clause_tracer.core import PlaceholderKind

REGRESSION_SEED: Final[int] = 7
PROMISE_SEED: Final[int] = 11
REGRESSION_TEMPLATES: Final[tuple[str, ...]] = ("T1", "T2", "T3", "T4")
PROMISE_TEMPLATES: Final[tuple[str, ...]] = ("T5", "T6", "T7", "T8")

FIXTURES: Final[Path] = Path(__file__).parent / "fixtures"
CASES_PATH: Final[Path] = FIXTURES / "planted_cases.json"
MANIFEST_PATH: Final[Path] = FIXTURES / "planted_manifest.json"

COMPANY_NOUNS: Final[tuple[str, ...]] = ("Studio", "Systems", "Partners", "Works", "Labs")
COMPANY_SUFFIXES: Final[tuple[str, ...]] = ("Ltd", "Limited", "Inc", "LLC", "LLP")
TYPED_TEMPLATES: Final[frozenset[str]] = frozenset({"T1", "T5"})
SUFFIXLESS_TEMPLATES: Final[frozenset[str]] = frozenset({"T3", "T7"})
CUED_TEMPLATES: Final[dict[PlaceholderKind, frozenset[str]]] = {
    PlaceholderKind.PERSON: frozenset({"T1", "T2", "T5", "T6"}),
    PlaceholderKind.COMPANY: frozenset({"T1", "T2", "T4", "T5", "T6", "T8"}),
    PlaceholderKind.ADDRESS: frozenset({"T1", "T2", "T4", "T5", "T6", "T8"}),
}

TEMPLATE_TEXT: Final[dict[tuple[PlaceholderKind, str], str]] = {
    (PlaceholderKind.PERSON, "T1"): ('(2) {E} of the address stated above ("the Developer").'),
    (PlaceholderKind.PERSON, "T2"): "Signed by {E}, Director.",
    (PlaceholderKind.PERSON, "T3"): "The work was reviewed by {E} last week.",
    (PlaceholderKind.PERSON, "T4"): "{E}'s team will deliver the Services.",
    (PlaceholderKind.PERSON, "T5"): ('(2) {E} ("the Consultant"), of the address stated above.'),
    (PlaceholderKind.PERSON, "T6"): "Executed by {E}, Managing Director, for the Consultant.",
    (PlaceholderKind.PERSON, "T7"): "Please send the draft to {E} before Friday.",
    (PlaceholderKind.PERSON, "T8"): "{E} will attend the kick-off meeting.",
    (PlaceholderKind.COMPANY, "T1"): '(1) {E} ("the Agency") engages the Developer.',
    (PlaceholderKind.COMPANY, "T2"): "This Agreement is made with {E} on the date above.",
    (PlaceholderKind.COMPANY, "T3"): "Invoices are issued by {E} each month.",
    (PlaceholderKind.COMPANY, "T4"): "{E}'s liability is limited.",
    (PlaceholderKind.COMPANY, "T5"): '(1) {E} ("the Client") engages the Consultant.',
    (PlaceholderKind.COMPANY, "T6"): "Signed for and on behalf of {E}.",
    (PlaceholderKind.COMPANY, "T7"): "Support is provided by {E} on request.",
    (PlaceholderKind.COMPANY, "T8"): "{E}'s obligations survive termination.",
    (PlaceholderKind.ADDRESS, "T1"): "The Developer's address is {E}.",
    (PlaceholderKind.ADDRESS, "T2"): "Notices go to {E}.",
    (PlaceholderKind.ADDRESS, "T3"): "The site is at {E}.",
    (PlaceholderKind.ADDRESS, "T4"): "The Agency has moved to {E} from the old office.",
    (PlaceholderKind.ADDRESS, "T5"): "The Consultant's address is {E}.",
    (PlaceholderKind.ADDRESS, "T6"): "Please send notices to {E}.",
    (PlaceholderKind.ADDRESS, "T7"): "The warehouse is at {E}.",
    (PlaceholderKind.ADDRESS, "T8"): "The Client has moved to {E} from the old office.",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class PlantedCase:
    """One invented name, company or address in one invented sentence."""

    case_id: str
    text: str
    kind: PlaceholderKind
    entity: str
    start: int
    end: int
    template: str
    typed: bool
    cued: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ControlCase:
    """One real-looking phrase that must stay readable."""

    text: str
    watch: str
    start: int
    end: int


def _control(text: str, watch: str) -> ControlCase:
    start = text.index(watch)
    return ControlCase(text=text, watch=watch, start=start, end=start + len(watch))


CONTROL_CASES: Final[tuple[ControlCase, ...]] = (
    _control(
        "This Agreement is governed by the laws of England and Wales.",
        "England and Wales",
    ),
    _control(
        "The Supplier shall comply with the Companies Act 2006.",
        "Companies Act 2006",
    ),
    _control(
        "Personal data must meet the Data Protection Act 2018.",
        "Data Protection Act 2018",
    ),
    _control(
        "Any dispute goes to the High Court of Justice in London.",
        "High Court of Justice",
    ),
    _control(
        "Notices to the Company shall be sent in writing.",
        "Company",
    ),
    _control(
        "Personal data will be stored in Ireland.",
        "Ireland",
    ),
    _control(
        "The Information Commissioner's Office may be told.",
        "Information Commissioner's Office",
    ),
    _control(
        'This Agreement is made between Alder Holdings Limited (the "Supplier") and '
        'Brook Foods PLC (the "Customer"). The Customer shall pay the Supplier within 30 days.',
        "Customer shall pay the Supplier",
    ),
)


def _is_plain(value: str) -> bool:
    """True when `privacy` has no known limit with this word."""

    return "'" not in value and "-" not in value and all(char <= "ÿ" for char in value)


def _draw(make: Callable[[], str]) -> str:
    """Draw again until the word holds no known-limit character."""

    while True:
        value = make()
        if _is_plain(value):
            return value


def _make_entity(fake: Faker, kind: PlaceholderKind, template: str) -> str:
    if kind is PlaceholderKind.PERSON:
        return f"{_draw(fake.first_name)} {_draw(fake.last_name)}"
    if kind is PlaceholderKind.COMPANY:
        noun = fake.random_element(COMPANY_NOUNS)
        last_name = _draw(fake.last_name)
        if template in SUFFIXLESS_TEMPLATES:
            return f"{last_name} {noun}"
        return f"{last_name} {noun} {fake.random_element(COMPANY_SUFFIXES)}"
    building = _draw(fake.building_number)
    street = _draw(fake.street_name)
    if template in SUFFIXLESS_TEMPLATES:
        return f"{building} {street}"
    return f"{building} {street}, {_draw(fake.city)} {_draw(fake.postcode)}"


def build_planted_cases(seed: int, templates: tuple[str, ...]) -> tuple[PlantedCase, ...]:
    """Build the cases in kind, then template, then index order."""

    fake = Faker("en_GB")
    fake.seed_instance(seed)
    cases: list[PlantedCase] = []
    for kind in (PlaceholderKind.PERSON, PlaceholderKind.COMPANY, PlaceholderKind.ADDRESS):
        for template in templates:
            for index in range(25):
                entity = _make_entity(fake, kind, template)
                text = TEMPLATE_TEXT[(kind, template)].format(E=entity)
                start = text.index(entity)
                cases.append(
                    PlantedCase(
                        case_id=f"{kind.value}-{template}-{index:02d}",
                        text=text,
                        kind=kind,
                        entity=entity,
                        start=start,
                        end=start + len(entity),
                        template=template,
                        typed=template in TYPED_TEMPLATES,
                        cued=template in CUED_TEMPLATES[kind],
                    )
                )
    return tuple(cases)


def build_regression_set() -> tuple[PlantedCase, ...]:
    """Seed 7 and templates T1 to T4: development data, not the promise."""

    return build_planted_cases(REGRESSION_SEED, REGRESSION_TEMPLATES)


def build_promise_set() -> tuple[PlantedCase, ...]:
    """Seed 11 and templates T5 to T8: run once, in S7-M5-T4."""

    return build_planted_cases(PROMISE_SEED, PROMISE_TEMPLATES)


def _as_saved(case: PlantedCase) -> dict[str, object]:
    return {
        "case_id": case.case_id,
        "text": case.text,
        "kind": case.kind.value,
        "entity": case.entity,
        "start": case.start,
        "end": case.end,
        "template": case.template,
        "typed": case.typed,
        "cued": case.cued,
    }


def cases_document() -> dict[str, list[dict[str, object]]]:
    """Both sets, every field of every case, in generation order."""

    return {
        "regression": [_as_saved(case) for case in build_regression_set()],
        "promise": [_as_saved(case) for case in build_promise_set()],
    }


def write_cases() -> None:
    """Write the cases file and its manifest. Only this call regenerates them."""

    FIXTURES.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(cases_document(), ensure_ascii=False, indent=2) + "\n"
    CASES_PATH.write_text(payload, encoding="utf-8", newline="")
    manifest = {
        "regression_seed": REGRESSION_SEED,
        "promise_seed": PROMISE_SEED,
        "faker_version": importlib.metadata.version("faker"),
        "regression_templates": list(REGRESSION_TEMPLATES),
        "promise_templates": list(PROMISE_TEMPLATES),
        "cases_sha256": hashlib.sha256(payload.encode("utf-8")).hexdigest(),
    }
    MANIFEST_PATH.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="",
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Save the cases with `--write`; refuse anything else."""

    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["--write"]:
        write_cases()
        return 0
    print("usage: python tests/planted.py --write")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
