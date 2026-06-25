"""Durchlaufzeit je Aufgabe aus den MLflow-Traces in eine eingefrorene CSV.

Join über meta.completionId der Run-JSONL; CSV bleibt reproduzierbar, auch wenn
mlflow.db später geleert wird.
"""

from __future__ import annotations

import argparse
import csv
import re

import mlflow

from _common import (
    DEFAULT_RUN_ID,
    MLFLOW_DB,
    MLFLOW_EXPERIMENT,
    OUTPUT_DIR,
    area_for_task,
    load_run,
)


def fetch_durations() -> dict[str, float]:
    mlflow.set_tracking_uri(f"sqlite:///{MLFLOW_DB}")
    experiment = mlflow.get_experiment_by_name(MLFLOW_EXPERIMENT)
    if experiment is None:
        raise SystemExit(
            f"MLflow-Experiment '{MLFLOW_EXPERIMENT}' nicht gefunden in {MLFLOW_DB}"
        )
    df = mlflow.search_traces(experiment_ids=[experiment.experiment_id])

    durations: dict[str, float] = {}
    for _, row in df.iterrows():
        completion_id = None
        response = row.get("response")
        if isinstance(response, dict):
            completion_id = response.get("id")
        if completion_id is None:  # Fallback: aus serialisiertem Trace ziehen
            match = re.search(r"chatcmpl-[A-Za-z0-9]+", str(row.get("trace", "")))
            completion_id = match.group(0) if match else None
        if completion_id is None:
            continue
        durations[completion_id] = float(row["execution_duration"]) / 1000.0
    return durations


def build_rows(run_id: str = DEFAULT_RUN_ID):
    durations = fetch_durations()
    rows: list[dict] = []
    missing: list[tuple[str, str | None]] = []
    for record in load_run(run_id):
        task_id = record["task_id"]
        completion_id = (record.get("meta") or {}).get("completionId")
        duration = durations.get(completion_id)
        if duration is None:
            missing.append((task_id, completion_id))
            continue
        rows.append(
            {
                "task_id": task_id,
                "area": area_for_task(task_id),
                "completion_id": completion_id,
                "duration_s": round(duration, 3),
            }
        )
    return rows, missing


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", default=DEFAULT_RUN_ID, help="Run-ID (Ordner unter evaluation/runs/)")
    args = parser.parse_args()

    rows, missing = build_rows(args.run)
    print(f"Aufgaben mit Dauer aus MLflow: {len(rows)}")
    if missing:
        print("FEHLENDE Joins (keine Trace-Dauer gefunden):")
        for task_id, completion_id in missing:
            print(f"  {task_id}  completionId={completion_id}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_csv = OUTPUT_DIR / f"{args.run}-durations.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh, fieldnames=["task_id", "area", "completion_id", "duration_s"]
        )
        writer.writeheader()
        writer.writerows(rows)
    print(f"geschrieben: {out_csv}")


if __name__ == "__main__":
    main()
