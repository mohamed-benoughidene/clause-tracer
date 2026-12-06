"""Architecture tests across the modules (testing strategy 12, T9, S6-M6-T1)."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "clause_tracer"
MODULES = (
    "core",
    "ingest",
    "links",
    "privacy",
    "checking",
    "writing",
    "outputs",
    "adapters",
    "cli",
)
SHARED_ADAPTER_FOLDERS = frozenset({"tests", "samples", "__pycache__"})
FORBIDDEN_PREFIXES = ("presidio", "spacy")
CLI_MODULES = ("clause_tracer.cli.__main__", "clause_tracer.cli._wiring")


def forbidden_loaded(names: set[str]) -> list[str]:
    """Return the names that belong to Presidio or spaCy, sorted."""
    return sorted(name for name in names if name.startswith(FORBIDDEN_PREFIXES))


def _top_names_after_import(modules: tuple[str, ...], extra_path: Path | None = None) -> set[str]:
    """Import `modules` in a new Python and return the top-level names it loaded."""
    env = dict(os.environ)
    if extra_path is not None:
        env["PYTHONPATH"] = os.pathsep.join(
            part for part in (str(extra_path), env.get("PYTHONPATH", "")) if part
        )
    code = f"import sys, {', '.join(modules)}; print('\\n'.join(sorted(sys.modules)))"
    result = subprocess.run(
        (sys.executable, "-c", code), check=True, capture_output=True, text=True, env=env
    )
    return {name.split(".", 1)[0] for name in result.stdout.split()}


def missing_module_files(package: Path) -> list[str]:
    """Return each file or folder that a module or an adapter folder lacks (S1, Q-D5)."""
    missing: list[str] = []
    for module in MODULES:
        folder = package / module
        missing.extend(
            f"{module}/{name}"
            for name in ("README.md", "__main__.py")
            if not (folder / name).is_file()
        )
        missing.extend(
            f"{module}/{name}/" for name in ("tests", "samples") if not (folder / name).is_dir()
        )
    for folder in sorted((package / "adapters").iterdir()):
        if not folder.is_dir() or folder.name in SHARED_ADAPTER_FOLDERS:
            continue
        missing.extend(
            f"adapters/{folder.name}/{name}"
            for name in ("README.md", "__main__.py")
            if not (folder / name).is_file()
        )
    return missing


def test_importing_cli_loads_no_presidio_or_spacy() -> None:
    loaded = _top_names_after_import(CLI_MODULES)

    assert "clause_tracer" in loaded
    assert forbidden_loaded(loaded) == []


def test_build_cli_env_loads_no_presidio_or_spacy() -> None:
    code = (
        "import sys\n"
        "from clause_tracer.cli._wiring import build_cli_env\n"
        "build_cli_env()\n"
        "print(sorted(\n"
        "    name\n"
        "    for name in sys.modules\n"
        "    if name.split('.')[0] in ('spacy', 'presidio_analyzer')\n"
        "))\n"
    )
    result = subprocess.run(
        (sys.executable, "-c", code), check=True, capture_output=True, text=True
    )

    assert result.stdout.strip() == "[]"


def test_a_loaded_spacy_is_found(tmp_path: Path) -> None:
    (tmp_path / "spacy").mkdir()
    (tmp_path / "spacy" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "uses_spacy.py").write_text("import spacy\n", encoding="utf-8")

    loaded = _top_names_after_import(("uses_spacy",), extra_path=tmp_path)

    assert forbidden_loaded(loaded) == ["spacy"]


def test_presidio_names_are_found() -> None:
    names = {"json", "clause_tracer", "presidio_analyzer", "presidio_anonymizer"}

    assert forbidden_loaded(names) == ["presidio_analyzer", "presidio_anonymizer"]


def test_the_module_list_is_complete() -> None:
    packages = sorted(path.name for path in PACKAGE.iterdir() if (path / "__init__.py").is_file())

    assert packages == sorted(MODULES)


def test_every_module_has_its_files() -> None:
    assert missing_module_files(PACKAGE) == []


def test_a_missing_file_is_found(tmp_path: Path) -> None:
    package = tmp_path / "clause_tracer"
    shutil.copytree(PACKAGE, package, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.rmtree(package / "links" / "samples")
    (package / "adapters" / "presidio" / "__main__.py").unlink()
    (package / "adapters" / "openrouter" / "README.md").unlink()

    assert missing_module_files(package) == [
        "links/samples/",
        "adapters/openrouter/README.md",
        "adapters/presidio/__main__.py",
    ]
