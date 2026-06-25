"""Pfad-Konventionen + toleranter Leser für Lauf-Ausgabedateien (``runs/*.jsonl``)"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


def _eval_root() -> Path:
    return Path(__file__).resolve().parents[1]


def runs_root() -> Path:
    return _eval_root() / "runs"


def run_dir(run_id: str) -> Path:
    return runs_root() / run_id


def model_jsonl(run_id: str) -> Path:
    return run_dir(run_id) / f"{run_id}.jsonl"


def human_jsonl(run_id: str) -> Path:
    return run_dir(run_id) / f"{run_id}-human-expert.jsonl"


def judge_jsonl(run_id: str, area: str) -> Path:
    return run_dir(run_id) / f"{run_id}-judge-{area}.jsonl"


def packets_dir(run_id: str) -> Path:
    return run_dir(run_id) / "packets"


def review_html(run_id: str) -> Path:
    return run_dir(run_id) / "review.html"


def new_run_id(label: str = "run") -> str:
    """Zeitversionierte Lauf-ID ohne Doppelpunkte (Windows-dateisystem-sicher)"""
    return f"{label}-{time.strftime('%Y-%m-%d_%H-%M-%S')}"


def load_run_records(path: str | Path) -> list[dict[str, Any]]:
    """Lauf-Datensätze aus ``path`` (kompaktes oder von einem Editor umformatiertes JSONL)"""
    p = Path(path)
    if not p.exists():
        return []
    text = p.read_text(encoding="utf-8")
    if not text.strip():
        return []

    # Schnellweg: striktes JSONL, ein Objekt pro Zeile
    line_records: list[dict[str, Any]] = []
    strict_ok = True
    for raw in text.splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            line_records.append(json.loads(raw))
        except json.JSONDecodeError:
            strict_ok = False
            break
    if strict_ok:
        return line_records

    # Fallback: Strom aneinandergereihter JSON-Objekte dekodieren (umformatierte Dateien)
    decoder = json.JSONDecoder()
    records: list[dict[str, Any]] = []
    idx, n = 0, len(text)
    while idx < n:
        while idx < n and text[idx] in " \t\r\n":
            idx += 1
        if idx >= n:
            break
        obj, end = decoder.raw_decode(text, idx)
        records.append(obj)
        idx = end
    return records


def completed_ids(records: list[dict[str, Any]]) -> set[str]:
    """Aufgaben-IDs mit mindestens einem fehlerfreien Datensatz"""
    return {r["task_id"] for r in records if r.get("error") is None and r.get("task_id")}


def latest_by_task(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Jüngster fehlerfreier Datensatz je Aufgabe; fehlt einer, der jüngste beliebige (Fehler bleibt sichtbar)"""
    latest: dict[str, dict[str, Any]] = {}
    for rec in records:
        tid = rec.get("task_id")
        if not tid:
            continue
        if rec.get("error") is None:
            latest[tid] = rec
        elif tid not in latest:
            latest[tid] = rec
    return latest
