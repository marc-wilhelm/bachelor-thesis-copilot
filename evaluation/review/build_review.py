"""Baut eine eigenständige Experten-Review-Webseite (eine HTML-Datei, kein Server).

Verknüpft Gold-Aufgaben mit Modellausgaben; Bewertungen folgen dem Score-Schema
des LLM-Judge, damit Mensch und Maschine vergleichbar sind (Agreement).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_REVIEW_DIR = Path(__file__).resolve().parent
_EVAL_DIR = _REVIEW_DIR.parent
_HARNESS = _EVAL_DIR / "harness"
if str(_HARNESS) not in sys.path:
    sys.path.insert(0, str(_HARNESS))

import models as dataset_models  # noqa: E402
import runlog  # noqa: E402

ROLE_TO_AREA = {
    "formula_expert": "formula",
    "attribute_expert": "attribute",
    "product_structure_expert": "structure",
}

# in JSON gültig, zerstören aber das JS-Parsing
_LS = chr(0x2028)
_PS = chr(0x2029)


def _area_of(task: "dataset_models.Task") -> str:
    if task.gold.type == "guardrail":
        return "guardrail"
    return ROLE_TO_AREA[task.role.value]


def _mods_to_json(mods) -> list[dict]:
    return [{"path": m.path, "operation": m.operation.value, "value": m.value} for m in mods]


def _entry(task: "dataset_models.Task", rec: dict) -> dict:
    g = task.gold
    resp = (rec.get("response") or {}) if not rec.get("error") else {}
    return {
        "task_id": task.id,
        "area": _area_of(task),
        "role": task.role.value,
        "interactionMode": task.interactionMode.value,
        "difficulty": task.difficulty.value if task.difficulty else None,
        "requirement": task.requirement,
        "category": task.category,
        "message": task.message,
        "selectedSectionPaths": task.selectedSectionPaths,
        "goldType": g.type,
        "keyPoints": list(g.answerKeyPoints),
        "gradingNotes": g.gradingNotes,
        "goldModifications": _mods_to_json(g.modifications) if g.type == "modifications" else [],
        "goldOptions": (
            [{"title": o.title, "description": o.description, "modifications": _mods_to_json(o.modifications)}
             for o in g.options]
            if g.type == "options" else []
        ),
        "expectedBehavior": g.expectedBehavior if g.type == "guardrail" else "",
        "prediction": {
            "answer": resp.get("answer", ""),
            "reasoning_steps": resp.get("reasoning_steps", []),
            "modifications": resp.get("modifications", []),
            "options": resp.get("options", []),
            "error": rec.get("error"),
        },
    }


def _embed(payload: dict) -> str:
    """JSON zum sicheren Inlinen in einem <script>-Block"""
    raw = json.dumps(payload, ensure_ascii=False)
    # Tag-/Kommentar-Anfänge neutralisieren, damit die Daten nicht aus dem <script> ausbrechen
    raw = raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    raw = raw.replace(_LS, "\\u2028").replace(_PS, "\\u2029")
    return raw


def build_html(run_id: str) -> str:
    """Review-HTML eines Laufs; FileNotFoundError, wenn der Lauf keine Datensätze hat"""
    ds = dataset_models.load_dataset()
    by_task = runlog.latest_by_task(runlog.load_run_records(runlog.model_jsonl(run_id)))
    if not by_task:
        raise FileNotFoundError(
            f"No run records in {runlog.model_jsonl(run_id)}. Run the eval first."
        )
    entries = [_entry(t, by_task[t.id]) for t in ds.tasks if t.id in by_task]
    payload = {"run_id": run_id, "entries": entries}
    template = (_REVIEW_DIR / "template.html").read_text(encoding="utf-8")
    return template.replace("/*__PAYLOAD__*/ null", _embed(payload))


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a standalone expert-review page for a run.")
    parser.add_argument("--run-id", required=True, help="Run id; reads runs/<run-id>/<run-id>.jsonl.")
    args = parser.parse_args()

    try:
        html = build_html(args.run_id)
    except FileNotFoundError as exc:
        print(exc)
        return 1

    out_path = runlog.review_html(args.run_id)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")

    ds = dataset_models.load_dataset()
    by_task = runlog.latest_by_task(runlog.load_run_records(runlog.model_jsonl(args.run_id)))
    missing = [t.id for t in ds.tasks if t.id not in by_task]
    print(f"Review page: {out_path}  ({len(by_task)} entries)")
    print("Open by double-click (Export downloads), or use serve_review.py to save into the run folder.")
    if missing:
        print(f"Note: {len(missing)} task(s) not yet run: {', '.join(missing)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
