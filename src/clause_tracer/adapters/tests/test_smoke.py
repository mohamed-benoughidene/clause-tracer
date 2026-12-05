from clause_tracer.adapters.__main__ import main


def test_main_returns_zero() -> None:
    assert main() == 0


def test_presidio_main_returns_zero() -> None:
    from clause_tracer.adapters.presidio.__main__ import main as presidio_main

    assert presidio_main() == 0


def test_openrouter_main_returns_zero() -> None:
    from clause_tracer.adapters.openrouter.__main__ import main as openrouter_main

    assert openrouter_main() == 0
