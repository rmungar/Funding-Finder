"""Start the weekly ingestion and the re-embedding from the UI.

Both jobs already live as GitHub Actions workflows (``workflow_dispatch``) and
publish their output to Hugging Face.  Triggering them from here keeps the
Space small (no dlt, dbt or duckdb) and survives a Space restart, which would
otherwise throw away a locally built index.

Secrets expected in the Space: ``GH_TOKEN`` (Actions: write on the repo) and
``PIPELINE_PASSWORD`` (so visitors cannot burn the quota).  Without both, the
tab reports itself as disabled.
"""

import os

import requests

INGEST = "bdns_weekly.yml"
EMBED = "Embedder.yml"

# Workflows take minutes to hours, so the UI only starts them and links the run.
TIMEOUT = 20


def _repo() -> str:
    return os.environ.get("GH_REPO", "rmungar/AI-Agents-For-Founders-Challenge")


def _token() -> str:
    return os.environ.get("GH_TOKEN", "")


def password() -> str:
    return os.environ.get("PIPELINE_PASSWORD", "")


def available() -> bool:
    return bool(_token() and password())


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {_token()}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _url(workflow: str, suffix: str) -> str:
    return f"https://api.github.com/repos/{_repo()}/actions/workflows/{workflow}/{suffix}"


def dispatch(workflow: str, inputs: dict) -> None:
    """Start a workflow on ``GH_REF`` (default ``main``)."""
    response = requests.post(
        _url(workflow, "dispatches"),
        headers=_headers(),
        json={"ref": os.environ.get("GH_REF", "main"), "inputs": inputs},
        timeout=TIMEOUT,
    )
    if response.status_code == 204:
        return
    if response.status_code in (401, 403):
        raise RuntimeError(f"GitHub rejected the token ({response.status_code})")
    if response.status_code == 404:
        raise RuntimeError(f"workflow or repository not found ({workflow})")
    if response.status_code == 422:
        raise RuntimeError(f"invalid inputs: {response.text[:200]}")
    response.raise_for_status()


def last_run(workflow: str):
    """Newest run of a workflow, or ``None`` if it never ran."""
    response = requests.get(
        _url(workflow, "runs"),
        headers=_headers(),
        params={"per_page": 1},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    runs = response.json().get("workflow_runs") or []
    return runs[0] if runs else None
