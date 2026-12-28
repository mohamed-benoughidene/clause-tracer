"""The module's public shape (S4-M5-T4)."""

from pathlib import Path

import clause_tracer.privacy

MODULE = Path(__file__).parent.parent


def test_public_names() -> None:
    assert set(clause_tracer.privacy.__all__) == {
        "NameReplacement",
        "NamesReplaced",
        "OpeningParty",
        "PrivacyInput",
        "anonymise",
        "apply_corrections",
        "contract_still_has",
        "dump_privacy_fixture",
        "find_contact",
        "find_doubts",
        "find_opening_parties",
        "find_personal_data",
        "find_typed",
        "governing_law_places",
        "group_entities",
        "kept_rows",
        "load_privacy_fixture",
        "map_to_original",
        "placeholder_token",
        "regroup_entities",
        "render_privacy_report",
        "replace_known_names",
        "restore_reply",
        "restore_text",
        "without_words_the_contract_sends",
    }


def test_module_has_its_parts() -> None:
    for name in ("README.md", "tests", "samples", "__main__.py"):
        assert (MODULE / name).exists(), name


def test_readme_names_every_public_name() -> None:
    readme = (MODULE / "README.md").read_text(encoding="utf-8")

    for name in clause_tracer.privacy.__all__:
        assert name in readme, name
