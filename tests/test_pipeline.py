"""The UI only starts GitHub Actions workloads, so the request shape matters."""

from __future__ import annotations

import pipeline


def test_pipeline_availability_only_requires_github_token(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "token")
    monkeypatch.delenv("PIPELINE_PASSWORD", raising=False)

    assert pipeline.available()


def test_pipeline_is_unavailable_without_github_token(monkeypatch):
    monkeypatch.delenv("GH_TOKEN", raising=False)

    assert not pipeline.available()


class Response:
    def __init__(self, status_code=204, payload=None):
        self.status_code = status_code
        self._payload = payload or {}
        self.text = ""

    def json(self):
        return self._payload

    def raise_for_status(self):
        raise AssertionError("dispatch should not reach raise_for_status")


def test_dispatch_targets_the_workflow_on_main(monkeypatch):
    sent = {}

    def post(url, headers, json, timeout):
        sent["url"], sent["json"] = url, json
        return Response()

    monkeypatch.setenv("GH_TOKEN", "t")
    monkeypatch.setenv("GH_REPO", "owner/repo")
    monkeypatch.delenv("GH_REF", raising=False)
    monkeypatch.setattr(pipeline.requests, "post", post)

    pipeline.dispatch(pipeline.INGEST, {"max_items": "10"})

    assert sent["url"].endswith(
        "/repos/owner/repo/actions/workflows/bdns_weekly.yml/dispatches"
    )
    assert sent["json"] == {"ref": "main", "inputs": {"max_items": "10"}}


def test_dispatch_explains_a_rejected_token(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "wrong")
    monkeypatch.setattr(pipeline.requests, "post", lambda *a, **k: Response(401))

    try:
        pipeline.dispatch(pipeline.EMBED, {})
    except RuntimeError as exc:
        assert "401" in str(exc)
    else:
        raise AssertionError("a 401 must raise a readable error")
