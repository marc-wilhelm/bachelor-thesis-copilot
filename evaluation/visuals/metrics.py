"""Bündelt Laufzeit- und Token-Kennzahlen eines Eval-Laufs in output/<run-id>-metrics.json.

Einzige Datenquelle für Abbildungen und Fließtext. Quartile via lineare
Interpolation, deckungsgleich mit den Plotly-Boxplots.
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone

import numpy as np

from _common import (
    AREA_ORDER,
    DEFAULT_RUN_ID,
    area_for_task,
    durations_csv_path,
    load_run,
    metrics_json_path,
)

TOKEN_FIELDS = {
    "inputTokens": "input_tokens",
    "outputTokens": "output_tokens",
    "totalTokens": "total_tokens",
    "cachedTokens": "cached_tokens",
    "reasoningTokens": "reasoning_tokens",
}

GESAMT = "Gesamt"


def _describe(values: list[float]) -> dict | None:
    if not values:
        return None
    arr = np.asarray(values, dtype=float)
    q1, median, q3 = np.percentile(arr, [25, 50, 75])  # linear -> wie Plotly
    return {
        "n": int(arr.size),
        "min": _round(arr.min()),
        "max": _round(arr.max()),
        "mean": _round(arr.mean()),
        "median": _round(median),
        "q1": _round(q1),
        "q3": _round(q3),
        "iqr": _round(q3 - q1),
        "std": _round(arr.std(ddof=1)) if arr.size > 1 else 0.0,
        "sum": _round(arr.sum()),
    }


def _round(x) -> float:
    """ganzzahlige Werte bleiben ganzzahlig"""
    val = round(float(x), 3)
    return int(val) if val.is_integer() else val


def _ensure_durations(run_id: str) -> dict[str, float]:
    """task_id -> Dauer (s); liest die eingefrorene CSV, erzeugt sie bei Bedarf"""
    csv_path = durations_csv_path(run_id)
    if not csv_path.exists():
        # lazy: extract_runtime zieht mlflow nach, das hier sonst ungenutzt bleibt
        from extract_runtime import build_rows

        rows, missing = build_rows(run_id)
        if missing:
            print(f"[metrics] Warnung: {len(missing)} Aufgabe(n) ohne MLflow-Dauer.")
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(
                fh, fieldnames=["task_id", "area", "completion_id", "duration_s"]
            )
            writer.writeheader()
            writer.writerows(rows)
        print(f"[metrics] Dauer-CSV neu erzeugt: {csv_path}")

    durations: dict[str, float] = {}
    with csv_path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            durations[row["task_id"]] = float(row["duration_s"])
    return durations


def build_per_task(run_id: str = DEFAULT_RUN_ID) -> list[dict]:
    durations = _ensure_durations(run_id)
    per_task: list[dict] = []
    for record in load_run(run_id):
        task_id = record["task_id"]
        meta = record.get("meta") or {}
        entry = {
            "task_id": task_id,
            "area": area_for_task(task_id),
            "duration_s": durations.get(task_id),
        }
        for src, dst in TOKEN_FIELDS.items():
            entry[dst] = meta.get(src)
        per_task.append(entry)
    return per_task


def _metric_block(per_task: list[dict], field: str) -> dict:
    """Kennwerte je Bereich (feste Reihenfolge) + 'Gesamt'"""
    by_area: dict[str, list[float]] = {area: [] for area in AREA_ORDER}
    all_values: list[float] = []
    for entry in per_task:
        value = entry.get(field)
        if value is None:
            continue
        by_area[entry["area"]].append(value)
        all_values.append(value)

    block: dict[str, dict] = {}
    for area in AREA_ORDER:
        desc = _describe(by_area[area])
        if desc is not None:
            block[area] = desc
    block[GESAMT] = _describe(all_values)
    return block


def compute(run_id: str = DEFAULT_RUN_ID) -> dict:
    per_task = build_per_task(run_id)
    metric_fields = ["duration_s", *TOKEN_FIELDS.values()]
    return {
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "n_tasks": len(per_task),
        "areas": AREA_ORDER,
        "metrics": {field: _metric_block(per_task, field) for field in metric_fields},
        "per_task": per_task,
    }


def write_metrics(run_id: str = DEFAULT_RUN_ID) -> dict:
    doc = compute(run_id)
    out_path = metrics_json_path(run_id)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"geschrieben: {out_path}")
    return doc


def load_or_build(run_id: str = DEFAULT_RUN_ID) -> dict:
    """Liest das Metrik-Dokument; erzeugt es, falls die JSON noch fehlt"""
    path = metrics_json_path(run_id)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return write_metrics(run_id)


def _print_summary(doc: dict) -> None:
    for field, label in (
        ("duration_s", "Durchlaufzeit (s)"),
        ("input_tokens", "Input-Tokens"),
        ("output_tokens", "Output-Tokens"),
    ):
        print(f"\n=== {label} ===")
        block = doc["metrics"][field]
        for area in [*doc["areas"], GESAMT]:
            d = block.get(area)
            if d:
                print(
                    f"  {area:16s} n={d['n']:2d}  Median={d['median']:>9}  "
                    f"Min={d['min']:>9}  Max={d['max']:>9}"
                )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run", default=DEFAULT_RUN_ID, help="Run-ID (Ordner unter evaluation/runs/)"
    )
    args = parser.parse_args()
    doc = write_metrics(args.run)
    _print_summary(doc)


if __name__ == "__main__":
    main()
