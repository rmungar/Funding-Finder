"""Shared LLM/embedding configuration accepts a standard OpenRouter key."""

from __future__ import annotations

from src.rag import config


def test_openrouter_key_is_used_when_rag_key_is_empty(monkeypatch):
    monkeypatch.delenv("RAG_LLM_API_KEY", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")

    assert config.llm_api_key() == "sk-or-test"


def test_explicit_rag_key_wins(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    monkeypatch.setenv("RAG_LLM_API_KEY", "explicit")

    assert config.llm_api_key() == "explicit"


def test_remote_embedding_defaults(monkeypatch):
    for name in (
        "RAG_EMBEDDING_BACKEND",
        "RAG_EMBEDDING_MODEL",
        "RAG_EMBEDDING_BATCH_SIZE",
    ):
        monkeypatch.delenv(name, raising=False)

    assert config.embedding_backend() == "openrouter"
    assert config.embedding_model() == "nvidia/nemotron-3.5-embed-1b:free"
    assert config.embedding_batch_size() == 1024


def test_local_backend_keeps_the_qwen_defaults(monkeypatch):
    monkeypatch.setenv("RAG_EMBEDDING_BACKEND", "local")
    monkeypatch.delenv("RAG_EMBEDDING_MODEL", raising=False)
    monkeypatch.delenv("RAG_EMBEDDING_BATCH_SIZE", raising=False)

    assert config.embedding_model() == "Qwen/Qwen3-Embedding-0.6B"
    assert config.embedding_batch_size() == 16

