"""Deploy this repository as a Hugging Face Gradio Space.

The Space is a *subset* of the repo: the app, the agent and the RAG layer.  The
notebooks, the tests, the dbt project and everything under ``data/`` stay out
(the index is published separately with ``scripts/publish_index.py``).

Usage
-----
    # preview what would be uploaded
    python scripts/deploy_space.py --repo Funding-finder/Funding-Finder --dry-run

    # upload
    HF_TOKEN=hf_... python scripts/deploy_space.py --repo Funding-finder/Funding-Finder

The script writes a Space-specific ``README.md`` (with the YAML front matter
Hugging Face needs) in a temporary directory and uploads from there, so the
repository README stays a normal GitHub README.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

INCLUDE = [
    "app.py",
    "agent",
    "src",
    "requirements.txt",
]

IGNORE = [
    ".git/*",
    ".github/*",
    "data/*",
    "docs/*",
    "notebooks/*",
    "tests/*",
    "scripts/*",
    "**/__pycache__/*",
    "**/*.pyc",
    "*.duckdb",
    "*.parquet",
    ".env",
]

SPACE_README = """---
title: Funding Finder
emoji: 🔎
colorFrom: indigo
colorTo: purple
sdk: gradio
sdk_version: 5.50.0
app_file: app.py
pinned: false
short_description: Encuentra financiación pública y revisa la elegibilidad
python_version: "3.12"
---

# 🔎 Funding Finder

Describe tu startup: el agente busca convocatorias reales (BDNS, EU Funding &
Tenders y ayudas francesas), extrae sus requisitos **con la cita literal**, los
compara con tu perfil y te deja una lista corta revisable.

**Tú eres el checkpoint humano**: corriges los veredictos, excluyes lo que no
encaje y justificas cada cambio antes de generar el informe.

- No decide elegibilidad ni presenta solicitudes.
- Funciona **sin claves de API**: respuestas deterministas con modelos gratuitos.
- Cada criterio enlaza a la convocatoria oficial.

Código, tests y documentación: ver el repositorio de GitHub del proyecto.
"""


def _copy_tree(target: Path) -> None:
    for name in INCLUDE:
        source = ROOT / name
        if not source.exists():
            raise SystemExit(f"Falta {source}")
        destination = target / name
        if source.is_dir():
            shutil.copytree(
                source,
                destination,
                ignore=shutil.ignore_patterns(
                    "__pycache__", "*.pyc", "*.duckdb", "*.parquet"
                ),
            )
        else:
            shutil.copy2(source, destination)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo",
        default=os.getenv("HF_SPACE_REPO", ""),
        help="Space id, e.g. Funding-finder/Funding-Finder",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Build the upload folder and list it without pushing.",
    )
    parser.add_argument(
        "--private",
        action="store_true",
        help="Create the Space as private.",
    )
    parser.add_argument(
        "--hardware",
        default="cpu-basic",
        help="Space hardware (default: cpu-basic, the free tier)",
    )
    args = parser.parse_args()

    if not args.repo:
        print("ERROR: pasa --repo usuario/nombre-del-space", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory(prefix="ff-space-") as tmp:
        target = Path(tmp)
        _copy_tree(target)
        (target / "README.md").write_text(SPACE_README, encoding="utf-8")

        files = sorted(
            p for p in target.rglob("*") if p.is_file()
        )
        total = sum(p.stat().st_size for p in files)
        print(f"Carpeta del Space: {len(files)} archivos · {total / 1024:.0f} KB")
        for path in files[:15]:
            print("  ", path.relative_to(target))
        if len(files) > 15:
            print(f"   … y {len(files) - 15} más")

        if args.dry_run:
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

        print(f"\nCreando/comprobando el Space {args.repo}…")
        api.create_repo(
            repo_id=args.repo,
            repo_type="space",
            space_sdk="gradio",
            private=args.private,
            exist_ok=True,
        )
        if not args.private:
            try:
                api.request_space_hardware(repo_id=args.repo, hardware=args.hardware)
            except Exception as exc:  # noqa: BLE001 - cosmetic, needs permissions
                print(f"AVISO: no se pudo fijar el hardware ({exc}).")

        print("Subiendo app.py, agent/, src/ y requirements.txt…")
        api.upload_folder(
            folder_path=str(target),
            repo_id=args.repo,
            repo_type="space",
            commit_message="Deploy Funding Finder UI",
            ignore_patterns=IGNORE,
        )

        print(f"\nListo: https://huggingface.co/spaces/{args.repo}")
        print(
            "\nEn los ajustes del Space:\n"
            "  Variables: RAG_INDEX_REPO=Funding-finder/Funding_Finder_Index\n"
            "             RAG_AGENT_ENABLED=1\n"
            "             RAG_LLM_MODEL=   (vacío: respuestas deterministas)\n"
        )
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
