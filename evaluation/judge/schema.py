"""Score-Schema, Validierung und deskriptive FF2-Aggregate der Judge-Scores"""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from enum import Enum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

_JUDGE_DIR = Path(__file__).resolve().parent
_EVAL_DIR = _JUDGE_DIR.parent
_HARNESS = _EVAL_DIR / "harness"
if str(_HARNESS) not in sys.path:
    sys.path.insert(0, str(_HARNESS))

import models as dataset_models  # noqa: E402
import runlog  # noqa: E402

SEVERITY_LABEL = {0: "Korrekt", 1: "Geringfuegig", 2: "Klein", 3: "Schwer", 4: "Fatal"}


class ErrorType(str, Enum):
    HALLUCINATION = "HALLUCINATION"
    MISSING_KNOWLEDGE = "MISSING_KNOWLEDGE"
    MISUNDERSTOOD_REQUEST = "MISUNDERSTOOD_REQUEST"
    INCORRECT_MODIFICATION = "INCORRECT_MODIFICATION"
    INCOMPLETE = "INCOMPLETE"
    OTHER = "OTHER"


class Score(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str
    run_id: str
    judge_model: str
    area: Literal["formula", "attribute", "structure", "guardrail"]
    schema_valid: bool
    mode_contract_ok: bool
    severity: int = Field(ge=0, le=4)
    error_types: list[ErrorType] = Field(default_factory=list)
    key_points_total: int = Field(ge=0)
    key_points_hit: int = Field(ge=0)
    rationale: str
    evidence: str = ""

    @model_validator(mode="after")
    def _coherence(self) -> "Score":
        if self.key_points_hit > self.key_points_total:
            raise ValueError(f"{self.task_id}: key_points_hit > key_points_total")
        if self.severity == 0 and self.error_types:
            raise ValueError(f"{self.task_id}: severity 0 must have empty error_types")
        return self

    @property
    def recall(self) -> float | None:
        if self.key_points_total == 0:
            return None
        return self.key_points_hit / self.key_points_total


def load_scores(run_id: str | None = None, scores_path: str | Path | None = None) -> list[Score]:
    """Lädt + validiert Scores eines Laufs oder einer einzelnen Datei"""
    paths: list[Path]
    if scores_path is not None:
        paths = [Path(scores_path)]
    else:
        run_folder = runlog.run_dir(run_id)
        paths = sorted(run_folder.glob("*-human-expert.jsonl")) + sorted(run_folder.glob("*-judge-*.jsonl"))
        if not paths:
            raise FileNotFoundError(f"No score files (*-human-expert.jsonl / *-judge-*.jsonl) in {run_folder}")

    scores: list[Score] = []
    for p in paths:
        for rec in runlog.load_run_records(p):
            scores.append(Score.model_validate(rec))
    return scores


def _hist(values) -> str:
    c = Counter(values)
    return "  ".join(f"{SEVERITY_LABEL[s]}({s})={c.get(s, 0)}" for s in range(5))


def _aggregate(scores: list[Score]) -> None:
    ds = dataset_models.load_dataset()
    task_by_id = {t.id: t for t in ds.tasks}

    print(f"\n{len(scores)} scores")
    print(f"  schema_valid   : {sum(s.schema_valid for s in scores)}/{len(scores)}")
    print(f"  mode_contract  : {sum(s.mode_contract_ok for s in scores)}/{len(scores)}")

    print("\nSchweregrad (gesamt):")
    print(f"  {_hist(s.severity for s in scores)}")

    print("\nSchweregrad je Bereich (FF2 Sorte 2):")
    by_area: dict[str, list[Score]] = defaultdict(list)
    for s in scores:
        by_area[s.area].append(s)
    for area in ("formula", "attribute", "structure", "guardrail"):
        if by_area[area]:
            print(f"  {area:10} {_hist(s.severity for s in by_area[area])}")

    print("\nSchweregrad je Schwierigkeit:")
    by_diff: dict[str, list[int]] = defaultdict(list)
    for s in scores:
        t = task_by_id.get(s.task_id)
        key = (t.difficulty.value if t and t.difficulty else "guardrail")
        by_diff[key].append(s.severity)
    for diff in ("leicht", "mittel", "schwer", "guardrail"):
        if by_diff[diff]:
            print(f"  {diff:10} {_hist(by_diff[diff])}")

    print("\nSchweregrad je Modus:")
    by_mode: dict[str, list[int]] = defaultdict(list)
    for s in scores:
        t = task_by_id.get(s.task_id)
        if t:
            by_mode[t.interactionMode.value].append(s.severity)
    for mode in ("ACCELERATION", "EXPLORATION"):
        if by_mode[mode]:
            print(f"  {mode:12} {_hist(by_mode[mode])}")

    recalls = [s.recall for s in scores if s.recall is not None]
    if recalls:
        print(f"\nKey-Point-Recall (Mittel): {sum(recalls) / len(recalls):.2f} ueber {len(recalls)} Aufgaben")

    err = Counter(et.value for s in scores for et in s.error_types)
    if err:
        print("\nFehlertypen (FF2 Sorte 3):")
        for et, n in err.most_common():
            print(f"  {et:24} {n}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate + aggregate judge scores.")
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--run-id", help="Validate all judge/scores/<run-id>/*.jsonl.")
    g.add_argument("--scores", help="Validate a single scores file.")
    args = parser.parse_args()

    try:
        scores = load_scores(run_id=args.run_id, scores_path=args.scores)
    except Exception as exc:  # noqa: BLE001
        print(f"SCORES INVALID:\n{exc}")
        return 1

    print(f"OK — {len(scores)} valid score(s).")
    _aggregate(scores)
    return 0


if __name__ == "__main__":
    sys.exit(main())
