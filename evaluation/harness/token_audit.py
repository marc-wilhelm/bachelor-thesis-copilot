"""Token-Audit je Aufgabe: rekonstruiert den vollständigen Request wie ``ChatService``.

Wiederverwendung der echten Prompt-Bau-Methoden (via ``ChatService.__new__``, kein
Azure-Client), damit die Schätzung nicht vom Gesendeten abweicht. Das mitgesendete
Structured-Output-Schema zählt separat in den Total (verbraucht Input-Tokens).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_HARNESS_DIR = Path(__file__).resolve().parent
_EVAL_DIR = _HARNESS_DIR.parent
_REPO_ROOT = _EVAL_DIR.parent
for _p in (str(_REPO_ROOT / "src"), str(_HARNESS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import tiktoken

import models as dataset_models
import runlog
from context_resolver import apply_context_manipulations, resolve_selected_area
from api.models.request import ChatRequest, Context, Meta, SelectedSection
from api.models.response import ChatResponse
from api.services.chat_service import ChatService
from copilot.role_loader import load_role

_ENC = tiktoken.encoding_for_model("gpt-4o")
_ROLE_SHORT = {"formula_expert": "F", "attribute_expert": "A", "product_structure_expert": "S"}


def _tok(text: str) -> int:
    return len(_ENC.encode(text))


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
        meta=Meta(role=task.role.value, interactionMode=task.interactionMode.value, language="de-DE"),
    )


def _actual_input_tokens(run_id: str | None) -> dict[str, int]:
    """task_id -> von Azure gemeldete inputTokens, zum Gegenprüfen der Schätzung"""
    actual: dict[str, int] = {}
    run_dirs = [runlog.run_dir(run_id)] if run_id else sorted(runlog.runs_root().glob("*"))
    for d in run_dirs:
        if not d.is_dir():
            continue
        f = d / f"{d.name}.jsonl"
        for rec in runlog.load_run_records(f):
            if rec.get("error") is None and rec.get("meta"):
                tid = rec.get("task_id")
                it = rec["meta"].get("inputTokens")
                if tid and it is not None:
                    actual[tid] = it
    return actual


def main() -> int:
    ap = argparse.ArgumentParser(description="Per-task token audit (full request).")
    ap.add_argument("--run-id", default=None, help="Run id to cross-check estimate against actual Azure tokens.")
    args = ap.parse_args()

    ds = dataset_models.load_dataset()
    svc = ChatService.__new__(ChatService)  # echte Methoden, kein Azure-Client
    actual = _actual_input_tokens(args.run_id)

    schema_tok = _tok(json.dumps(svc._localized_response_schema("German"), ensure_ascii=False))

    print(f"Tokenizer: gpt-4o (o200k_base) | structured-output schema overhead: ~{schema_tok} tokens/request\n")
    header = (
        f"{'id':10} {'mode':4} {'role':4} {'sys':>6} {'ctx':>6} {'msg':>5} "
        f"{'+schema':>8} {'TOTAL':>7} {'actual':>7}"
    )
    print(header)
    print("-" * len(header))

    totals = []
    for task in ds.tasks:
        req = _build_request(task)
        role_data = load_role(task.role.value)
        sysp = svc._build_system_prompt(role_data, req.meta.interactionMode, "German")
        usr = svc._build_user_message(req)

        sections_json = json.dumps(
            [s.model_dump() for s in req.context.selectedSections], indent=2, ensure_ascii=False
        )
        sys_t = _tok(sysp)
        usr_t = _tok(usr)
        ctx_t = _tok(sections_json)
        msg_t = _tok(task.message)
        total = sys_t + usr_t + schema_tok
        totals.append(total)

        mode = "ACC" if task.interactionMode.value == "ACCELERATION" else "EXP"
        act = actual.get(task.id)
        act_s = str(act) if act is not None else "-"
        print(
            f"{task.id:10} {mode:4} {_ROLE_SHORT[task.role.value]:4} "
            f"{sys_t:6d} {ctx_t:6d} {msg_t:5d} {schema_tok:8d} {total:7d} {act_s:>7}"
        )

    print("-" * len(header))
    print(
        f"per-request TOTAL — min={min(totals)}  max={max(totals)}  "
        f"avg={sum(totals)//len(totals)}  (sum over all {len(totals)} tasks={sum(totals)})"
    )
    print(
        "\nColumns: sys = full system prompt (base + mode + role prompt.md + role context.md + lang).\n"
        "         ctx = selected-context block, msg = task message (both are part of the user message).\n"
        "         TOTAL = sys + user-message + schema = the input tokens that count against the rate limit.\n"
        "         actual = Azure-reported inputTokens from the run (validates the estimate)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
