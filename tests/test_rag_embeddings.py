"""Remote (OpenRouter) embedder: batching, ordering, retries, errors."""

from __future__ import annotations

import json

import numpy as np
import pytest

from src.rag.embeddings import EmbeddingError, RemoteEmbedder, build_embedder


class _Response:
    def __init__(self, payload, status_code: int = 200, headers=None) -> None:
        self._payload = payload
        self.status_code = status_code
        self.headers = headers or {}
        self.text = json.dumps(payload)

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300

    def json(self):
        return self._payload


def _patch_post(monkeypatch, responses):
    calls = []

    def fake_post(url, json, headers, timeout):  # noqa: A002 - requests API
        calls.append({"url": url, "json": json, "headers": headers})
        return responses.pop(0)

    monkeypatch.setattr("src.rag.embeddings.requests.post", fake_post)
    return calls


def test_remote_embedder_batches_orders_and_normalizes(monkeypatch):
    seen = {"next": 0}

    def fake_post(url, json, headers, timeout):  # noqa: A002
        start = seen["next"]
        seen["next"] += len(json["input"])
        data = [
            {"index": index, "embedding": [float(start + index + 1), 1.0]}
            for index in range(len(json["input"]))
        ]
        # The API does not promise the same order as the request.
        return _Response({"data": list(reversed(data))})

    monkeypatch.setattr("src.rag.embeddings.requests.post", fake_post)
    embedder = RemoteEmbedder("test/model", api_key="k", batch_size=2)

    vectors = embedder.encode_documents(["a", "b", "c"])

    assert seen["next"] == 3
    assert vectors.shape == (3, 2)
    assert embedder.dimension == 2
    assert vectors[0] == pytest.approx(np.array([1, 1]) / np.sqrt(2))
    assert vectors[1] == pytest.approx(np.array([2, 1]) / np.sqrt(5))
    assert vectors[2] == pytest.approx(np.array([3, 1]) / np.sqrt(10))


def test_remote_embedder_sends_batches_and_input_types(monkeypatch):
    calls = _patch_post(
        monkeypatch,
        [
            _Response({"data": [{"index": 0, "embedding": [1.0, 0.0]}]}),
            _Response({"data": [{"index": 0, "embedding": [2.0, 0.0]}]}),
            _Response({"data": [{"index": 0, "embedding": [3.0, 0.0]}]}),
        ],
    )
    embedder = RemoteEmbedder("test/model", api_key="k", batch_size=1)

    embedder.encode_documents(["a", "b"])
    embedder.encode_query("q")

    assert [call["json"]["input"] for call in calls] == [["a"], ["b"], ["q"]]
    assert [call["json"]["input_type"] for call in calls] == [
        "document",
        "document",
        "query",
    ]
    assert calls[0]["headers"]["Authorization"] == "Bearer k"
    assert calls[0]["url"].endswith("/embeddings")


def test_remote_embedder_retries_rate_limits(monkeypatch):
    calls = _patch_post(
        monkeypatch,
        [
            _Response({"error": {"message": "rate limited"}}, status_code=429),
            _Response({"data": [{"index": 0, "embedding": [1.0, 0.0]}]}),
        ],
    )
    monkeypatch.setattr("src.rag.embeddings.time.sleep", lambda seconds: None)
    embedder = RemoteEmbedder("test/model", api_key="k")

    vectors = embedder.encode_query("q")

    assert len(calls) == 2
    assert vectors == pytest.approx([1.0, 0.0])


def test_remote_embedder_does_not_retry_daily_free_quota(monkeypatch):
    calls = _patch_post(
        monkeypatch,
        [
            _Response(
                {"error": {"message": "free-models-per-day quota exceeded"}},
                status_code=429,
            ),
        ],
    )
    embedder = RemoteEmbedder("test/model", api_key="k")

    with pytest.raises(EmbeddingError, match="Daily free-model quota exhausted"):
        embedder.encode_query("q")

    assert len(calls) == 1


def test_remote_embedder_does_not_retry_auth_errors(monkeypatch):
    calls = _patch_post(
        monkeypatch,
        [_Response({"error": {"message": "missing key"}}, status_code=401)],
    )
    embedder = RemoteEmbedder("test/model", api_key="bad")

    with pytest.raises(EmbeddingError, match="401"):
        embedder.encode_query("q")

    assert len(calls) == 1


def test_remote_embedder_requires_a_key():
    with pytest.raises(EmbeddingError, match="OPENROUTER_API_KEY"):
        RemoteEmbedder("test/model", api_key="")


def test_build_embedder_rejects_unknown_backend(monkeypatch):
    monkeypatch.setenv("RAG_EMBEDDING_BACKEND", "nope")

    with pytest.raises(EmbeddingError, match="RAG_EMBEDDING_BACKEND"):
        build_embedder()
