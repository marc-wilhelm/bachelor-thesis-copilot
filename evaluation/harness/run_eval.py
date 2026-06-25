"""In-Process-Evaluations-Runner: ruft ``ChatService`` je Gold-Aufgabe direkt auf.

Fortsetzbar (fehlerfreie Aufgaben werden übersprungen). ``--dry-run`` baut nur die
Requests ohne Azure. Aufruf aus der Repo-Wurzel mit dem Projekt-.venv (für .env).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# src/ und Harness-Verzeichnis unabhängig vom cwd importierbar machen
_HARNESS_DIR = Path(__file__).resolve().parent
_EVAL_DIR = _HARNESS_DIR.parent
_REPO_ROOT = _EVAL_DIR.parent
_SRC = _REPO_ROOT / "src"
for _p in (str(_SRC), str(_HARNESS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import models as dataset_models
import runlog
from context_resolver import (
    apply_context_manipulations,
    resolve_selected_area,
)

from api.models.request import ChatRequest, Context, Meta, SelectedSection

# Backend flacht API-Fehler zu generischer Exception ab, RateLimitError-Typ geht verloren -> 429 an der Meldung erkennen
_RATE_LIMIT_MARKERS = ("rate limit", "ratelimit", "429", "too many requests")


def _is_rate_limit(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(marker in msg for marker in _RATE_LIMIT_MARKERS)


def _build_request(task: "dataset_models.Task") -> ChatRequest:
    sections: list[SelectedSection] = []
    for idx, json_path in enumerate(task.selectedSectionPaths):
        area = resolve_selected_area(json_path)
        if idx == 0 and task.contextManipulation:
            area = apply_context_manipulations(area, task.contextManipulation)
        sections.append(SelectedSection(jsonPath=json_path, selectedArea=area))

    return ChatRequest(
        message=task.message,
        context=Context(selectedSections=sections, conversationHistory=[]),
        meta=Meta(
            role=task.role.value,
            interactionMode=task.interactionMode.value,
            language="de-DE",
        ),
    )


def _completed_ids(out_path: Path) -> set[str]:
    return runlog.completed_ids(runlog.load_run_records(out_path))


def _append_line(out_path: Path, line: dict) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(line, ensure_ascii=False) + "\n")
        fh.flush()


def _select_tasks(ds: "dataset_models.Dataset", args) -> list["dataset_models.Task"]:
    tasks = list(ds.tasks)
    if args.roles:
        roles = set(args.roles)
        tasks = [t for t in tasks if t.role.value in roles]
    if args.only:
        wanted = set(args.only)
        tasks = [t for t in tasks if t.id in wanted]
    return tasks


async def _run(args) -> int:
    ds = dataset_models.load_dataset()
    tasks = _select_tasks(ds, args)
    if not tasks:
        print("No tasks selected.")
        return 1

    out_path = runlog.model_jsonl(args.run_id)

    if args.dry_run:
        print(f"DRY RUN — run-id '{args.run_id}' — {len(tasks)} task(s), no Azure calls, nothing written.\n")
        for task in tasks:
            req = _build_request(task)
            sizes = [len(json.dumps(s.selectedArea, ensure_ascii=False)) for s in req.context.selectedSections]
            print(
                f"  {task.id:9} {task.role.value:24} {task.interactionMode.value:12} "
                f"sections={len(req.context.selectedSections)} area_bytes={sizes}"
            )
        return 0

    # schwerer Import (Azure-Client + MLflow-Autolog) nur für echten Lauf
    import config
    from api.services.chat_service import ChatService

    deployment = config.AZURE_OPENAI_CHAT_DEPLOYMENT_NAME or "unknown"
    done = set() if args.force else _completed_ids(out_path)
    service = ChatService()

    print(f"Run '{args.run_id}' -> {out_path}")
    print(f"  deployment={deployment}  tasks={len(tasks)}  already_done={len(done)}\n")

    ok = err = skipped = retried = 0
    for task in tasks:
        if task.id in done:
            skipped += 1
            print(f"  {task.id:9} skip (already done)")
            continue

        base = {
            "task_id": task.id,
            "run_id": args.run_id,
            "deployment": deployment,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request": {
                "role": task.role.value,
                "interactionMode": task.interactionMode.value,
                "selectedSectionPaths": task.selectedSectionPaths,
                "message": task.message,
            },
        }

        # Request-Bau löst Kontext lokal auf, Fehler hier sind nicht transient -> kein Retry
        try:
            req = _build_request(task)
        except Exception as exc:  # noqa: BLE001
            line = {**base, "response": None, "meta": None, "error": f"build {type(exc).__name__}: {exc}"}
            print(f"  {task.id:9} ERROR build {type(exc).__name__}: {exc}")
            err += 1
            _append_line(out_path, line)
            continue

        # Retry nur bei Rate-Limit (429), andere Fehler sofort protokollieren
        attempt = 0
        while True:
            try:
                resp = await service.process_request(req)
                line = {
                    **base,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "response": resp.data.model_dump(mode="json"),
                    "meta": {
                        "inputTokens": resp.meta.inputTokensDetails.inputTokens,
                        "cachedTokens": resp.meta.inputTokensDetails.cachedTokens,
                        "outputTokens": resp.meta.outputTokensDetails.outputTokens,
                        "reasoningTokens": resp.meta.outputTokensDetails.reasoningTokens,
                        "totalTokens": resp.meta.totalTokens,
                        "language": resp.meta.language,
                        "completionId": resp.meta.completionId,
                    },
                    "error": None,
                }
                n_mods = len(line["response"].get("modifications", []))
                n_opts = len(line["response"].get("options", []))
                print(f"  {task.id:9} ok   mods={n_mods} opts={n_opts} tokens={resp.meta.totalTokens}")
                ok += 1
                break
            except Exception as exc:  # noqa: BLE001
                if _is_rate_limit(exc) and attempt < args.max_retries:
                    wait = min(args.retry_cap, args.retry_base * (2 ** attempt))
                    attempt += 1
                    retried += 1
                    print(
                        f"  {task.id:9} rate-limited, retry {attempt}/{args.max_retries} "
                        f"in {wait:.0f}s"
                    )
                    await asyncio.sleep(wait)
                    continue
                suffix = " (gave up after retries)" if attempt else ""
                line = {**base, "response": None, "meta": None, "error": f"{type(exc).__name__}: {exc}"}
                print(f"  {task.id:9} ERROR {type(exc).__name__}: {exc}{suffix}")
                err += 1
                break

        _append_line(out_path, line)
        if args.delay:
            await asyncio.sleep(args.delay)

    print(f"\nDone. ok={ok} error={err} skipped={skipped} retries={retried}")
    print(f"  run-id : {args.run_id}")
    print(f"  folder : {runlog.run_dir(args.run_id)}")
    return 0 if err == 0 else 2


def main() -> int:
    parser = argparse.ArgumentParser(description="Thesis-Copilot evaluation runner.")
    parser.add_argument(
        "--run-id",
        default=None,
        help="Run id; output goes to runs/<run-id>/<run-id>.jsonl. "
             "Default: a fresh time-versioned id (see --label). Pass an existing id to resume.",
    )
    parser.add_argument(
        "--label",
        default="run",
        help="Prefix for the auto-generated run id, e.g. --label smoke -> smoke-<timestamp> (default: run).",
    )
    parser.add_argument("--only", nargs="+", metavar="ID", help="Run only these task ids.")
    parser.add_argument(
        "--roles",
        nargs="+",
        choices=[r.value for r in dataset_models.Role],
        help="Restrict to these roles.",
    )
    parser.add_argument("--force", action="store_true", help="Re-run tasks even if already recorded.")
    parser.add_argument("--dry-run", action="store_true", help="Resolve + build requests; no Azure calls.")
    parser.add_argument("--delay", type=float, default=0.5, help="Seconds to wait between calls (default 0.5).")
    parser.add_argument(
        "--max-retries", type=int, default=5,
        help="Retries per task on rate-limit/429 before giving up (default 5).",
    )
    parser.add_argument(
        "--retry-base", type=float, default=15.0,
        help="Base backoff in seconds on rate-limit; doubles each retry (default 15).",
    )
    parser.add_argument(
        "--retry-cap", type=float, default=90.0,
        help="Maximum backoff in seconds per retry (default 90).",
    )
    args = parser.parse_args()
    if not args.run_id:
        args.run_id = runlog.new_run_id(args.label)

    return asyncio.run(_run(args))


if __name__ == "__main__":
    sys.exit(main())
