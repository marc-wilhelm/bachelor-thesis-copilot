"""Gemeinsame Konfiguration und Helfer für die Abbildungen zu Kapitel 5.2."""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
VISUALS_DIR = REPO_ROOT / "evaluation" / "visuals"
OUTPUT_DIR = VISUALS_DIR / "output"
RUNS_DIR = REPO_ROOT / "evaluation" / "runs"

MLFLOW_DB = REPO_ROOT / "mlflow.db"
MLFLOW_EXPERIMENT = "thesis-copilot"

# finaler, kalibrierter Lauf (36/36 erfolgreich)
DEFAULT_RUN_ID = "run-2026-06-17_19-53-36"

AREA_BY_PREFIX = {
    "FORM": "Formel",
    "ATTR": "Attribut",
    "STRUCT": "Produktstruktur",
    "GUARD": "Guardrail",
}
AREA_ORDER = ["Formel", "Attribut", "Produktstruktur", "Guardrail"]

COLOR_PRIMARY = "#3b5bdb"
COLOR_POINTS = "#e03131"
COLOR_INPUT = "#3b5bdb"
COLOR_OUTPUT = "#e03131"
FILL_PRIMARY = "rgba(59,91,219,0.15)"
FILL_INPUT = "rgba(59,91,219,0.15)"
FILL_OUTPUT = "rgba(224,49,49,0.15)"
FONT_FAMILY = "Arial, sans-serif"
FONT_COLOR = "#1e1e1e"


def area_for_task(task_id: str) -> str:
    prefix = task_id.split("-", 1)[0]
    return AREA_BY_PREFIX[prefix]


def run_jsonl_path(run_id: str = DEFAULT_RUN_ID) -> Path:
    return RUNS_DIR / run_id / f"{run_id}.jsonl"


def durations_csv_path(run_id: str = DEFAULT_RUN_ID) -> Path:
    return OUTPUT_DIR / f"{run_id}-durations.csv"


def metrics_json_path(run_id: str = DEFAULT_RUN_ID) -> Path:
    return OUTPUT_DIR / f"{run_id}-metrics.json"


def load_run(run_id: str = DEFAULT_RUN_ID) -> list[dict]:
    rows: list[dict] = []
    with run_jsonl_path(run_id).open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_image(fig, name: str) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    fig.write_image(str(OUTPUT_DIR / f"{name}.pdf"))
    fig.write_image(str(OUTPUT_DIR / f"{name}.png"), scale=2)
