"""Publish the local RAG index as a Hugging Face dataset.

The Gradio Space downloads this dataset on first use (see
``src/rag/index_loader.py``); it is never committed to git because it is large
(tens of thousands of chunks).

Usage
-----
    # one-time (or after a re-ingest)
    python scripts/publish_index.py --repo Funding-finder/Funding_Finder_Index

    # check what would be uploaded
    python scripts/publish_index.py --dry-run

Authentication uses ``HF_TOKEN`` (a write token) or a previous ``huggingface-cli
login``.  The upload is incremental: only changed files are pushed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.rag import config  # noqa: E402
from src.rag.index_loader import (  # noqa: E402
    DEFAULT_INDEX_REPO,
    backend_for_model,
    index_present,
)


def _size(path: Path) -> str:
    total = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    for unit in ("B", "KB", "MB", "GB"):
        if total < 1024 or unit == "GB":
            return f"{total:.1f} {unit}"
        total /= 1024
    return f"{total:.1f} GB"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo",
        default=os.getenv("RAG_INDEX_REPO", DEFAULT_INDEX_REPO),
        help="Hugging Face dataset id (default: %(default)s)",
    )
    parser.add_argument(
        "--index-dir",
        default=None,
        help="Local index directory (default: RAG_INDEX_DIR or data/rag_index)",
    )
    parser.add_argument(
        "--private",
        action="store_true",
        help="Create the dataset as private (then the Space needs HF_TOKEN).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate the index and print what would be uploaded.",
    )
    parser.add_argument(
        "--allow-empty",
        action="store_true",
        help="Upload even if the local index looks missing/incomplete.",
    )
    args = parser.parse_args()

    index_dir = Path(args.index_dir) if args.index_dir else config.index_dir()
    print(f"Índice local: {index_dir}")
    if not index_present(index_dir) and not args.allow_empty:
        print(
            "ERROR: no hay un índice Chroma utilizable ahí.\n"
            "Constrúyelo primero con:  python -m src.rag.cli ingest",
            file=sys.stderr,
        )
        return 2

    manifest_path = index_dir / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        print(
            "Manifest: "
            f"{manifest.get('total_chunks', '?')} chunks · "
            f"{manifest.get('embedding_model', '?')} · "
            f"{manifest.get('created_at', '?')}"
        )
        backend = backend_for_model(manifest.get("embedding_model"))
        if backend == "openrouter":
            print(
                "AVISO: este índice se construyó con embeddings remotos "
                "(OpenRouter). El Space sin claves usa el backend local por "
                "defecto, así que define RAG_EMBEDDING_BACKEND=openrouter y "
                "OPENROUTER_API_KEY, o reconstruye con RAG_EMBEDDING_BACKEND=local.",
            )
    else:
        print("AVISO: falta manifest.json; el Space no podrá mostrar la salud del índice.")

    files = sorted(f for f in index_dir.rglob("*") if f.is_file())
    print(f"Archivos: {len(files)} · tamaño: {_size(index_dir)}")
    if args.dry_run:
        for path in files[:20]:
            print("  ", path.relative_to(index_dir))
        if len(files) > 20:
            print(f"   … y {len(files) - 20} más")
        print("\nDry run: no se ha subido nada.")
        return 0

    try:
        from huggingface_hub import HfApi
    except ImportError:
        print(
            "ERROR: falta huggingface_hub. Instala con: pip install huggingface_hub",
            file=sys.stderr,
        )
        return 2

    token = os.getenv("HF_TOKEN") or None
    api = HfApi(token=token)

    print(f"\nCreando/comprobando el dataset {args.repo}…")
    api.create_repo(
        repo_id=args.repo,
        repo_type="dataset",
        private=args.private,
        exist_ok=True,
    )

    print("Subiendo (solo cambia lo que haya cambiado)…")
    api.upload_folder(
        folder_path=str(index_dir),
        repo_id=args.repo,
        repo_type="dataset",
        commit_message="Update RAG index",
        ignore_patterns=["*.tmp", ".DS_Store", "__pycache__/*"],
    )

    url = f"https://huggingface.co/datasets/{args.repo}"
    print(f"\nListo: {url}")
    print(
        "El Space lo descargará al arrancar si define:\n"
        f"  RAG_INDEX_REPO={args.repo}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
