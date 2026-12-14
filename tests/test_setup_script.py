from __future__ import annotations

import os
import venv
from pathlib import Path

from scripts import setup


def _mock_setup(monkeypatch) -> list[list[str]]:
    commands: list[list[str]] = []

    class FakeEnvBuilder:
        def __init__(self, with_pip: bool) -> None:
            assert with_pip

        def create(self, path: Path) -> None:
            path.mkdir()

    monkeypatch.setattr(venv, "EnvBuilder", FakeEnvBuilder)
    monkeypatch.setattr(
        setup.subprocess,
        "run",
        lambda command, **kwargs: commands.append(command),
    )
    return commands


def test_setup_creates_venv_installs_deps_and_seeds_env(tmp_path, monkeypatch):
    (tmp_path / "requirements.txt").write_text("", encoding="utf-8")
    (tmp_path / ".env.example").write_text("OPENROUTER_API_KEY=\n", encoding="utf-8")
    commands = _mock_setup(monkeypatch)

    python = setup.setup_project(tmp_path)

    expected_python = (
        tmp_path / ".venv" / "Scripts" / "python.exe"
        if os.name == "nt"
        else tmp_path / ".venv" / "bin" / "python"
    )
    assert python == expected_python
    assert (tmp_path / ".env").read_text(encoding="utf-8") == "OPENROUTER_API_KEY=\n"
    assert commands == [
        [
            str(python),
            "-m",
            "pip",
            "install",
            "-r",
            str(tmp_path / "requirements.txt"),
        ]
    ]


def test_setup_preserves_existing_env(tmp_path, monkeypatch):
    (tmp_path / "requirements.txt").write_text("", encoding="utf-8")
    (tmp_path / ".env.example").write_text(
        "OPENROUTER_API_KEY=template\n", encoding="utf-8"
    )
    (tmp_path / ".env").write_text("OPENROUTER_API_KEY=existing\n", encoding="utf-8")
    _mock_setup(monkeypatch)

    setup.setup_project(tmp_path)

    assert (tmp_path / ".env").read_text(encoding="utf-8") == "OPENROUTER_API_KEY=existing\n"
