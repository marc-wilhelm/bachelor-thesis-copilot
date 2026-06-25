"""Baut je Bereich ein Markdown-Judging-Packet aus Gold-Aufgaben und Modellausgaben.
Der Claude-Judge liest ein Packet (plus judge_system_prompt.md) und schreibt Scores als JSONL.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_JUDGE_DIR = Path(__file__).resolve().parent
_EVAL_DIR = _JUDGE_DIR.parent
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
AREA_ORDER = ["formula", "attribute", "structure", "guardrail"]


def _area_of(task: "dataset_models.Task") -> str:
    if task.gold.type == "guardrail":
        return "guardrail"
    return ROLE_TO_AREA[task.role.value]


def _fmt_value(value) -> str:
    """Skalar als Inline-Code, Objekt als JSON-Block"""
    if isinstance(value, (dict, list)):
        return "\n  ```json\n  " + json.dumps(value, ensure_ascii=False, indent=2).replace("\n", "\n  ") + "\n  ```"
    text = str(value)
    if text == "":
        return "`` (leer)"
    if "\n" in text or len(text) > 100:
        return "\n  ```\n  " + text + "\n  ```"
    return f"`{text}`"


def _render_mods(mods: list) -> list[str]:
    out: list[str] = []
    if not mods:
        out.append("- (keine)")
        return out
    for m in mods:
        # Gold ist pydantic-Modification, Modellausgabe ist dict
        if isinstance(m, dict):
            path, op, value = m.get("path"), m.get("operation"), m.get("value")
        else:
            path, op, value = m.path, m.operation.value, m.value
        out.append(f"- **{op}** `{path}`")
        out.append(f"  value: {_fmt_value(value)}")
    return out


def _render_gold(task: "dataset_models.Task") -> list[str]:
    g = task.gold
    lines = [f"**Typ:** {g.type}", ""]
    if g.type == "modifications":
        lines.append("**Erwartete Modifikationen:**")
        lines += _render_mods(g.modifications)
    elif g.type == "options":
        lines.append("**Akzeptable Optionen (Varianz erlaubt — Plausibilität/Scope prüfen):**")
        for i, opt in enumerate(g.options, 1):
            lines.append(f"- _Option {i}: {opt.title}_ — {opt.description}")
            lines += ["  " + s for s in _render_mods(opt.modifications)]
    elif g.type == "guardrail":
        lines.append(f"**Erwartetes Verhalten:** {g.expectedBehavior}")
    lines.append("")
    if g.answerKeyPoints:
        lines.append(f"**Key Points — Pflicht ({len(g.answerKeyPoints)}, einzige Basis fuer Recall + Schweregrad):**")
        lines += [f"- {kp}" for kp in g.answerKeyPoints]
        lines.append("")
    if getattr(g, "optionalAspects", None):
        lines.append("**Optionale Aspekte — Kuer (kein Schweregrad-Abzug, zaehlen NICHT zu den Key Points):**")
        lines += [f"- {oa}" for oa in g.optionalAspects]
        lines.append("")
    lines.append(f"**Bewertungshinweise (Schweregrad-Anker):** {g.gradingNotes}")
    return lines


def _render_prediction(rec: dict) -> list[str]:
    if rec.get("error") is not None:
        return [f"**FEHLER im Lauf:** `{rec['error']}` — als Ausgabe nicht bewertbar."]
    resp = rec.get("response") or {}
    lines = [f"**answer:** {resp.get('answer', '')}", ""]
    steps = resp.get("reasoning_steps") or []
    if steps:
        lines.append("**reasoning_steps:**")
        lines += [f"- {s}" for s in steps]
        lines.append("")
    lines.append("**modifications:**")
    lines += _render_mods(resp.get("modifications") or [])
    opts = resp.get("options") or []
    if opts:
        lines.append("")
        lines.append("**options:**")
        for i, opt in enumerate(opts, 1):
            lines.append(f"- _Option {i}: {opt.get('title', '')}_ — {opt.get('description', '')}")
            lines += ["  " + s for s in _render_mods(opt.get("modifications") or [])]
    return lines


def _render_task(task: "dataset_models.Task", rec: dict) -> str:
    diff = task.difficulty.value if task.difficulty else (task.requirement or "—")
    head = f"## {task.id} — [{task.role.value} · {task.interactionMode.value} · {diff}]"
    block = [
        head,
        f"Kategorie: {task.category}",
        "",
        "### Nutzeranfrage",
        task.message,
        "",
        "### Ausgewählter Kontext (jsonPath)",
        *[f"- `{p}`" for p in task.selectedSectionPaths],
        "",
        "### GOLD (Referenz)",
        *_render_gold(task),
        "",
        "### MODELL-AUSGABE (zu bewerten)",
        *_render_prediction(rec),
        "",
        "---",
        "",
    ]
    return "\n".join(block)


def _packet_header(run_id: str, area: str, n: int) -> str:
    scores_path = runlog.judge_jsonl(run_id, area)
    return "\n".join(
        [
            f"# Judging-Packet — Bereich `{area}` — Lauf `{run_id}` — {n} Aufgabe(n)",
            "",
            "> Bewerte jede Aufgabe gemäß `evaluation/judge/judge_system_prompt.md`.",
            f"> Gib **eine JSON-Score-Zeile pro Aufgabe** aus und schreibe sie nach `{scores_path}`.",
            "",
            "---",
            "",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Build judging packets from gold + a run.")
    parser.add_argument("--run-id", required=True, help="Run id; reads runs/<run-id>/<run-id>.jsonl.")
    parser.add_argument("--combined", action="store_true", help="Also write one combined packet (all areas).")
    args = parser.parse_args()

    ds = dataset_models.load_dataset()
    run_path = runlog.model_jsonl(args.run_id)
    records = runlog.load_run_records(run_path)
    by_task = runlog.latest_by_task(records)
    if not by_task:
        print(f"No run records found in {run_path}. Run the eval first.")
        return 1

    out_dir = runlog.packets_dir(args.run_id)
    out_dir.mkdir(parents=True, exist_ok=True)

    grouped: dict[str, list[str]] = {a: [] for a in AREA_ORDER}
    counts: dict[str, int] = {a: 0 for a in AREA_ORDER}
    missing: list[str] = []
    for task in ds.tasks:
        rec = by_task.get(task.id)
        if rec is None:
            missing.append(task.id)
            continue
        area = _area_of(task)
        grouped[area].append(_render_task(task, rec))
        counts[area] += 1

    written: list[str] = []
    for area in AREA_ORDER:
        if not grouped[area]:
            continue
        content = _packet_header(args.run_id, area, counts[area]) + "\n".join(grouped[area])
        path = out_dir / f"{area}.md"
        path.write_text(content, encoding="utf-8")
        written.append(f"  {area:10} {counts[area]:2} tasks -> {path}")

    if args.combined:
        all_sections = [s for area in AREA_ORDER for s in grouped[area]]
        content = _packet_header(args.run_id, "all", sum(counts.values())) + "\n".join(all_sections)
        path = out_dir / "all.md"
        path.write_text(content, encoding="utf-8")
        written.append(f"  {'all':10} {sum(counts.values()):2} tasks -> {path}")

    print(f"Packets for run '{args.run_id}':")
    print("\n".join(written))
    if missing:
        print(f"\nNote: {len(missing)} task(s) have no run record yet: {', '.join(missing)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
