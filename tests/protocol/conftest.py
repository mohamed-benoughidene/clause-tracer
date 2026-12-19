"""The launcher fixture, the real_only marker and the passphrase folder helper."""

from pathlib import Path

import pytest
from keyring.backends.fail import Keyring as FailKeyring

from clause_tracer.adapters.keyring import KeyringSecretStore
from clause_tracer.cli.keys import open_or_create_store
from tests.protocol.launchers import (
    PASSPHRASE_MARKER,
    FakeEngineLauncher,
    Launcher,
    ProcessLauncher,
    RealEngineLauncher,
)

SAMPLE_PASSPHRASE = "sample passphrase"


@pytest.fixture(params=["fake", "real", "process"])
def launcher(request: pytest.FixtureRequest) -> Launcher:
    if request.param == "fake":
        return FakeEngineLauncher()
    if request.param == "process":
        return ProcessLauncher()
    return RealEngineLauncher()


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "real_only: a value computed from a contract; real engine only"
    )


def _launcher_name(item: pytest.Item) -> str | None:
    callspec = getattr(item, "callspec", None)
    if callspec is not None and "launcher" in callspec.params:
        return str(callspec.params["launcher"])
    launcher = item.funcargs.get("launcher") if hasattr(item, "funcargs") else None
    if isinstance(launcher, FakeEngineLauncher):
        return "fake"
    if isinstance(launcher, RealEngineLauncher):
        return "real"
    if isinstance(launcher, ProcessLauncher):
        return "process"
    return None


def pytest_runtest_setup(item: pytest.Item) -> None:
    name = _launcher_name(item)
    if "real_only" in item.keywords and name == "fake":
        pytest.skip("real engine only")
    marker = item.get_closest_marker("launchers")
    if marker is not None and name is not None and name not in marker.args:
        pytest.skip(f"not on the {name} launcher")


def make_passphrase_folder(tmp_path: Path, passphrase: str = SAMPLE_PASSPHRASE) -> None:
    """Make a store that needs a passphrase, and tell the fake which one."""

    (tmp_path / "data").mkdir()
    opened = open_or_create_store(
        tmp_path / "data",
        keyring_store=KeyringSecretStore(backend=FailKeyring()),  # type: ignore[no-untyped-call]
        ask=lambda prompt: passphrase,
        say=lambda text: None,
        input_classes={},
    )
    opened.database.close()
    (tmp_path / PASSPHRASE_MARKER).write_text(passphrase, encoding="utf-8")
