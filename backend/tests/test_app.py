import pytest

from app import main


def test_main_prints_a_greeting(capsys: pytest.CaptureFixture[str]) -> None:
    main()

    assert capsys.readouterr().out == "Hello from app!\n"
