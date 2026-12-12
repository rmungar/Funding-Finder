"""Chat must use Gradio's messages format; Gradio 6 rejects [user, assistant]."""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def app(monkeypatch):
    # gradio only exists inside the Space; the chat logic does not need it.
    gradio = types.ModuleType("gradio")
    gradio.update = lambda **kwargs: kwargs
    monkeypatch.setitem(sys.modules, "gradio", gradio)
    spec = importlib.util.spec_from_file_location("space_app", ROOT / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_turn_is_a_messages_pair(app):
    assert app._turn("hola", "respuesta") == [
        {"role": "user", "content": "hola"},
        {"role": "assistant", "content": "respuesta"},
    ]


def test_chat_reply_appends_and_clears(app, monkeypatch):
    monkeypatch.setattr(app, "retrieve", lambda *a, **k: [("doc", {})])
    monkeypatch.setattr(app, "ask", lambda *a, **k: "respuesta")

    history, message, file = app.chat_reply("en", "  hola  ", [], None)

    assert history == [
        {"role": "user", "content": "hola"},
        {"role": "assistant", "content": "respuesta"},
    ]
    assert message == "" and file is None


def test_legacy_pairs_are_converted(app, monkeypatch):
    monkeypatch.setattr(app, "retrieve", lambda *a, **k: [("doc", {})])
    monkeypatch.setattr(app, "ask", lambda *a, **k: "nueva")

    history, _, _ = app.chat_reply("en", "sigue", [["antes", "respuesta"]], None)

    assert [m["role"] for m in history] == ["user", "assistant", "user", "assistant"]


def test_no_hits_uses_the_chat_message(app, monkeypatch):
    monkeypatch.setattr(app, "retrieve", lambda *a, **k: [])

    history, _, _ = app.chat_reply("en", "nada", [], None)

    assert history[-1]["content"] == app.LANG["en"]["chat_no_results"]


def test_empty_message_does_not_call_the_model(app, monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("the model must not be called")

    monkeypatch.setattr(app, "ask", boom)

    assert app.chat_reply("en", "   ", [], None) == ([], "", None)
