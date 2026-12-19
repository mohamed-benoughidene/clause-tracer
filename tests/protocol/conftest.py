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
    RealEngineLauncher,
)

SAMPLE_PASSPHRASE = "sample passphrase"


@pytest.fixture(params=["fake", "real"])
def launcher(request: pytest.FixtureRequest) -> Launcher:
    if request.param == "fake":
        return FakeEngineLauncher()
    return RealEngineLauncher()


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "real_only: a value computed from a contract; real engine only"
    )


def pytest_runtest_setup(item: pytest.Item) -> None:
    if "real_only" not in item.keywords:
        return
    launcher = item.funcargs.get("launcher")
    if launcher is None:
        callspec = getattr(item, "callspec", None)
        launcher = callspec.params.get("launcher") if callspec is not None else None
    if launcher == "fake" or isinstance(launcher, FakeEngineLauncher):
        pytest.skip("real engine only")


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
