"""Command line interface for the RAG layer.

Examples
--------
    python -m src.rag.cli ingest --limit 200
    python -m src.rag.cli ingest --rebuild
    python -m src.rag.cli search "ayudas para IA en Valencia" -k 5
    python -m src.rag.cli ask "¿Hay subvenciones para una startup de IA?"
    python -m src.rag.cli stats
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from . import config  # noqa: E402

log = logging.getLogger("rag.cli")


def _add_common(sub: argparse.ArgumentParser) -> None:
    sub.add_argument("-v", "--verbose", action="store_true")
    sub.add_argument("--index-dir", default=None)


def _add_filter_args(sub: argparse.ArgumentParser) -> None:
    sub.add_argument("--source", default=None, help="bdns, eu or fr")
    sub.add_argument("--type", dest="opportunity_type", default=None)
    sub.add_argument("--sector", default=None, help="substring filter")
    sub.add_argument("--country", default=None, help="ES, FR, EU or a country name")
    sub.add_argument("--language", default=None, help="es, fr or en")
    sub.add_argument(
        "--status",
        default=None,
        choices=("open", "closed", "upcoming"),
        help="exact status; closed/upcoming imply --all",
    )
    sub.add_argument("--beneficiary", default=None, help="pyme, autónomo, ...")
    sub.add_argument("--location", default=None, help="city/region, e.g. Valencia")
    sub.add_argument("--deadline-after", default=None, help="YYYY-MM-DD")
    sub.add_argument("--deadline-before", default=None, help="YYYY-MM-DD")
    sub.add_argument("--amount-min", type=float, default=None)
    sub.add_argument("--amount-max", type=float, default=None)
    sub.add_argument(
        "--no-auto-filter",
        action="store_true",
        help="disable exact filters inferred from the question",
    )
    sub.add_argument(
        "--relax-filters",
        action="store_true",
        help="if strict inferred filters return nothing, retry without them",
    )
    sub.add_argument(
        "--explain",
        action="store_true",
        help="with --json, wrap the hits together with the applied filters",
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.rag.cli",
        description="RAG over the Funding Finder dataset.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="download, chunk and index the dataset")
    ingest.add_argument("--limit", type=int, default=None, help="max records")
    ingest.add_argument("--rebuild", action="store_true", help="recreate the collection")
    ingest.add_argument("--dry-run", action="store_true", help="chunk without embeddings")
    ingest.add_argument("--active-only", action="store_true", help="skip closed calls")
    ingest.add_argument("--dataset", default=None, help="HF dataset id")
    ingest.add_argument("--batch-size", type=int, default=None)
    ingest.add_argument("--max-tokens", type=int, default=None)
    ingest.add_argument("--overlap", type=int, default=None)
    ingest.add_argument("--force-download", action="store_true")
    _add_common(ingest)

    search = sub.add_parser("search", help="retrieve chunks")
    search.add_argument("query", nargs="+")
    search.add_argument("-k", "--top-k", type=int, default=None)
    search.add_argument("--all", action="store_true", help="include closed calls")
    search.add_argument("--json", action="store_true")
    _add_filter_args(search)
    _add_common(search)

    ask = sub.add_parser("ask", help="answer a question with citations")
    ask.add_argument("query", nargs="+")
    ask.add_argument("-k", "--top-k", type=int, default=None)
    ask.add_argument("--all", action="store_true")
    ask.add_argument("--json", action="store_true")
    _add_filter_args(ask)
    _add_common(ask)

    stats = sub.add_parser("stats", help="show index health")
    stats.add_argument("--json", action="store_true")
    _add_common(stats)

    doctor = sub.add_parser("doctor", help="check index, model, freshness and LLM config")
    doctor.add_argument("--json", action="store_true")
    doctor.add_argument("--no-probe", action="store_true", help="skip the test search")
    _add_common(doctor)

    return parser


def _filters(args: argparse.Namespace) -> tuple[dict[str, Any], dict[str, str], dict[str, list[str]], bool | None]:
    """Build explicit filters from the CLI flags.

    Returns ``(where, contains, contains_any, active_only)``.  ``active_only``
    is ``None`` when the flags do not force a state; ``--status closed`` or
    ``--status upcoming`` return ``False`` so the call is not dropped by the
    default ``is_active`` restriction.
    """
    from .filters import date_filter, location_where
    from .locations import location_tags_for

    where: dict[str, Any] = {}
    if getattr(args, "source", None):
        where["source"] = args.source
    if getattr(args, "opportunity_type", None):
        where["opportunity_type"] = args.opportunity_type
    if getattr(args, "language", None):
        where["language"] = args.language

    country = getattr(args, "country", None)
    if country:
        from .filters import _COUNTRY_RULES  # local import: rule table
        from .text import normalize_key

        normalized = normalize_key(country)
        code = country.upper() if country.upper() in {"ES", "FR", "EU"} else None
        if code is None:
            for candidate, aliases in _COUNTRY_RULES:
                if normalized in {normalize_key(alias) for alias in aliases}:
                    code = candidate
                    break
        where["country"] = code or country

    active_only: bool | None = None
    status = getattr(args, "status", None)
    if status:
        where["status"] = status
        if status in {"closed", "upcoming"}:
            active_only = False

    contains: dict[str, str] = {}
    if getattr(args, "sector", None):
        contains["sectors"] = args.sector

    contains_any: dict[str, list[str]] = {}
    if getattr(args, "beneficiary", None):
        contains_any["beneficiaries"] = [args.beneficiary]

    location = getattr(args, "location", None)
    if location:
        clause = location_where(location_tags_for(location))
        if clause:
            where = {"$and": [where, clause]} if where else clause

    numeric = date_filter(
        deadline_after=getattr(args, "deadline_after", None),
        deadline_before=getattr(args, "deadline_before", None),
        amount_min=getattr(args, "amount_min", None),
        amount_max=getattr(args, "amount_max", None),
    )
    if numeric:
        where = {"$and": [where, numeric]} if where else numeric

    return where, contains, contains_any, active_only


def _no_results_message(plan: Any) -> str:
    """Explain an empty result set instead of printing nothing."""
    if plan.relaxed:
        return (
            "No se encontraron convocatorias ni siquiera relajando los filtros. "
            "Prueba con --all para incluir convocatorias cerradas o reformula la búsqueda."
        )
    if plan.where or plan.location_where or plan.contains or plan.contains_any:
        return (
            "No se encontraron convocatorias con los filtros aplicados. "
            "Prueba --relax-filters, --all o quita algún filtro."
        )
    return (
        "No se encontraron convocatorias para esa búsqueda. "
        "Prueba --all para incluir convocatorias cerradas o reformula la consulta."
    )


def _print_hits(hits: Sequence[Any]) -> None:
    for number, hit in enumerate(hits, start=1):
        meta = hit.metadata
        score = f"{hit.score:.3f}"
        print(f"[{number}] score={score} {meta.get('title', hit.id)}")
        print(
            f"    {meta.get('organization') or 'organismo no indicado'} | "
            f"plazo: {meta.get('deadline') or 'no consta'} | "
            f"fuente: {meta.get('source') or '?'}"
        )
        if meta.get("url"):
            print(f"    {meta['url']}")
        excerpt = " ".join(hit.text.split())
        print(f"    {excerpt[:220]}{'...' if len(excerpt) > 220 else ''}")
        print()


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    logging.basicConfig(
        level=(
            logging.INFO
            if args.verbose or args.command == "ingest"
            else logging.WARNING
        ),
        format="%(levelname)s %(name)s: %(message)s",
    )
    if getattr(args, "index_dir", None):
        os.environ["RAG_INDEX_DIR"] = str(Path(args.index_dir).resolve())

    if args.command == "ingest":
        from .ingest import ingest

        stats = ingest(
            limit=args.limit,
            rebuild=args.rebuild,
            dry_run=args.dry_run,
            active_only=args.active_only,
            dataset_id=args.dataset,
            batch_size=args.batch_size,
            max_tokens=args.max_tokens,
            overlap=args.overlap,
            force_download=args.force_download,
            index_dir=args.index_dir,
        )
        print(json.dumps(stats.__dict__, ensure_ascii=False, indent=2, default=str))
        return 0

    if args.command == "stats":
        from .service import RagService

        data = RagService(index_dir=args.index_dir).stats()
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
        else:
            print(f"Index:      {data['index_dir']}")
            print(f"Collection: {data['collection']}")
            print(f"Chunks:     {data['chunks']}")
            print(f"Embeddings: {data['embedding_model']}")
            print(f"Dimension:  {data['dimension'] or 'unknown'}")
            print(
                "Metadata:   "
                f"v{data.get('metadata_version') or 'legacy'} "
                f"(expected v{data.get('metadata_version_expected')})"
            )
            print(f"LLM:        {data['llm_model'] or 'extractive fallback'}")
            print(f"Created:    {data.get('created_at') or 'unknown'}")
            print(
                "Age:        "
                + (
                    f"{data.get('index_age_days')} days"
                    if data.get("index_age_days") is not None
                    else "unknown"
                )
            )
            print(
                "Stale:      "
                + ("yes" if data.get("index_stale") else "no")
            )
            if data.get("warnings"):
                print("Warnings:")
                for warning in data["warnings"]:
                    print(f"  - {warning}")
            if data.get("error"):
                print(f"Error:      {data['error']}")
        return 0

    if args.command == "doctor":
        from .service import RagService

        report = RagService(index_dir=args.index_dir).doctor(
            probe=not args.no_probe
        )
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        else:
            print(f"Index: {report['stats']['index_dir']}")
            for check in report["checks"]:
                mark = "OK  " if check["ok"] else "FAIL"
                print(f"[{mark}] {check['name']}: {check['detail']}")
            print()
            print("Doctor: " + ("OK" if report["ok"] else "issues found"))
        return 0 if report["ok"] else 1

    query = " ".join(args.query).strip()
    if not query:
        print("Empty query", file=sys.stderr)
        return 2

    from .service import RagService

    service = RagService(index_dir=args.index_dir)
    if not service.available():
        print(
            "The index is empty. Run `python -m src.rag.cli ingest` first.",
            file=sys.stderr,
        )
        return 2

    where, contains, contains_any, forced_active = _filters(args)
    auto_filter = not getattr(args, "no_auto_filter", False)
    filter_fallback = bool(getattr(args, "relax_filters", False))
    active_only = not args.all if forced_active is None else forced_active

    if args.command == "search":
        hits, plan = service.search_with_filters(
            query,
            k=args.top_k,
            where=where or None,
            active_only=active_only,
            contains=contains or None,
            contains_any=contains_any or None,
            auto_filter=auto_filter,
            filter_fallback=filter_fallback,
            keep_sector=True,
            allow_unrelated_sectors=filter_fallback,
        )
        if args.json:
            payload: Any = [hit.model_dump() for hit in hits]
            if getattr(args, "explain", False):
                payload = {"filters": plan.to_dict(), "hits": payload}
            print(
                json.dumps(
                    payload,
                    ensure_ascii=False,
                    indent=2,
                    default=str,
                )
            )
        else:
            if plan.labels:
                print("Filtros: " + "; ".join(plan.labels))
            if plan.relaxed:
                print("Filtros relajados: " + "; ".join(plan.relaxed))
            if "sectores/beneficiarios" in plan.relaxed and hits:
                print(
                    "Sin coincidencias exactas de sector; se muestran las más cercanas."
                )
            if not hits:
                print(_no_results_message(plan))
            _print_hits(hits)
        return 0

    answer = service.ask(
        query,
        k=args.top_k,
        where=where or None,
        active_only=active_only,
        contains=contains or None,
        contains_any=contains_any or None,
        auto_filter=auto_filter,
        filter_fallback=filter_fallback,
        keep_sector=True,
        allow_unrelated_sectors=filter_fallback,
    )
    if args.json:
        print(
            json.dumps(
                answer.model_dump(), ensure_ascii=False, indent=2, default=str
            )
        )
        return 0

    print(answer.answer)
    if answer.citations:
        print("\nFuentes:")
        for citation in answer.citations:
            deadline = f" (plazo: {citation.deadline})" if citation.deadline else ""
            print(f"- {citation.title}{deadline}")
            if citation.url:
                print(f"  {citation.url}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
