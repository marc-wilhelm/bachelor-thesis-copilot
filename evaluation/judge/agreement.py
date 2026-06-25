"""Inter-Rater Agreement Judge vs. Experte je Lauf (kappa, AC2/PABAK, CI).
Schreibt JSON, Konfusionsmatrix-Heatmap und HTML-Bericht. Herleitung + Quellen in der Thesis.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import sys
import warnings
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from sklearn.metrics import cohen_kappa_score

_JUDGE_DIR = Path(__file__).resolve().parent
_HARNESS = _JUDGE_DIR.parent / "harness"
if str(_HARNESS) not in sys.path:
    sys.path.insert(0, str(_HARNESS))

import runlog
from coefficients import coefficients as _coeffs
from schema import Score

SEVERITIES = [0, 1, 2, 3, 4]
AREAS = ["formula", "attribute", "structure", "guardrail"]
THESIS_BLUE = "#3b5bdb"
# Anzeige-Labels mit Umlauten (schema.SEVERITY_LABEL ist bewusst ASCII)
SEV_LABEL_DE = {0: "Korrekt", 1: "Geringfügig", 2: "Klein", 3: "Schwer", 4: "Fatal"}


def _load_score_file(path: Path) -> dict[str, Score]:
    out: dict[str, Score] = {}
    for rec in runlog.load_run_records(path):
        s = Score.model_validate(rec)
        out[s.task_id] = s
    return out


def load_raters(run_id: str) -> tuple[dict[str, Score], dict[str, Score]]:
    folder = runlog.run_dir(run_id)
    if not folder.is_dir():
        raise FileNotFoundError(f"Kein Lauf-Ordner: {folder}")

    expert: dict[str, Score] = {}
    for p in sorted(folder.glob("*-human-expert.jsonl")):
        expert.update(_load_score_file(p))

    judge: dict[str, Score] = {}
    for p in sorted(folder.glob("*-judge-*.jsonl")):
        judge.update(_load_score_file(p))

    if not expert:
        raise FileNotFoundError(f"Keine Experten-Scores (*-human-expert.jsonl) in {folder}")
    if not judge:
        raise FileNotFoundError(f"Keine Judge-Scores (*-judge-*.jsonl) in {folder}")
    return expert, judge


@dataclass
class Pair:
    task_id: str
    area: str
    expert: Score
    judge: Score


def pair_scores(expert: dict[str, Score], judge: dict[str, Score]) -> tuple[list[Pair], list[str], list[str]]:
    common = sorted(set(expert) & set(judge))
    pairs = [Pair(tid, expert[tid].area, expert[tid], judge[tid]) for tid in common]
    only_expert = sorted(set(expert) - set(judge))
    only_judge = sorted(set(judge) - set(expert))
    return pairs, only_expert, only_judge


def _safe_kappa(a: list, b: list, *, weights: str | None, labels: list | None) -> float | None:
    """Cohens kappa, bei Nullvarianz None statt nan (dann tragen AC1/PABAK)"""
    if len(a) < 2:
        return None
    with np.errstate(invalid="ignore", divide="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        k = cohen_kappa_score(a, b, weights=weights, labels=labels)
    return None if (k is None or np.isnan(k)) else float(k)


def koch_label(k: float | None) -> str:
    """Einordnung nach Landis & Koch (1977)"""
    if k is None:
        return "n/a"
    if k < 0.0:
        return "schlechter als Zufall"
    if k <= 0.20:
        return "gering (slight)"
    if k <= 0.40:
        return "ausreichend (fair)"
    if k <= 0.60:
        return "mäßig (moderate)"
    if k <= 0.80:
        return "beachtlich (substantial)"
    return "nahezu perfekt (almost perfect)"


@dataclass
class SeverityAgreement:
    n: int
    kappa_weighted: float | None
    exact_pct: float | None
    within1_pct: float | None
    ci_low: float | None = None
    ci_high: float | None = None
    gwet_ac2: float | None = None
    pabak: float | None = None


def severity_agreement(pairs: list[Pair], *, with_ci: bool = False, n_boot: int = 2000,
                       seed: int = 0) -> SeverityAgreement:
    je = [p.judge.severity for p in pairs]
    ex = [p.expert.severity for p in pairs]
    n = len(pairs)
    if n == 0:
        return SeverityAgreement(0, None, None, None)
    exact = sum(j == e for j, e in zip(je, ex)) / n * 100
    within1 = sum(abs(j - e) <= 1 for j, e in zip(je, ex)) / n * 100
    kappa = _safe_kappa(ex, je, weights="quadratic", labels=SEVERITIES)
    c = _coeffs(ex, je, q=len(SEVERITIES), weighted=True)

    lo = hi = None
    if with_ci and n >= 2 and kappa is not None:
        rng = np.random.default_rng(seed)
        boot: list[float] = []
        idx = np.arange(n)
        ex_arr, je_arr = np.array(ex), np.array(je)
        for _ in range(n_boot):
            s = rng.choice(idx, size=n, replace=True)
            k = _safe_kappa(ex_arr[s].tolist(), je_arr[s].tolist(),
                            weights="quadratic", labels=SEVERITIES)
            if k is not None:
                boot.append(k)
        if len(boot) >= 20:
            lo, hi = float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))
    return SeverityAgreement(n, kappa, exact, within1, lo, hi,
                             gwet_ac2=c.gwet_ac, pabak=c.pabak)


@dataclass
class BinaryAgreement:
    n: int
    kappa: float | None
    pct: float | None
    note: str = ""
    gwet_ac1: float | None = None
    pabak: float | None = None


def binary_agreement(pairs: list[Pair], attr: str) -> BinaryAgreement:
    je = [int(getattr(p.judge, attr)) for p in pairs]
    ex = [int(getattr(p.expert, attr)) for p in pairs]
    n = len(pairs)
    if n == 0:
        return BinaryAgreement(0, None, None)
    pct = sum(j == e for j, e in zip(je, ex)) / n * 100
    kappa = _safe_kappa(ex, je, weights=None, labels=[0, 1])
    c = _coeffs(ex, je, q=2, weighted=False)
    note = ""
    if kappa is None and pct is not None:
        note = "kappa nicht definiert (keine Varianz); AC1/PABAK als robuste Ersatzmaße"
    return BinaryAgreement(n, kappa, pct, note, gwet_ac1=c.gwet_ac, pabak=c.pabak)


def confusion_matrix(pairs: list[Pair]) -> np.ndarray:
    """5x5: Zeilen = Judge, Spalten = Experte (Schweregrad 0..4)"""
    m = np.zeros((5, 5), dtype=int)
    for p in pairs:
        m[p.judge.severity, p.expert.severity] += 1
    return m


def recall_abs_diff(pairs: list[Pair]) -> tuple[float | None, int]:
    diffs = [abs(p.judge.recall - p.expert.recall)
             for p in pairs if p.judge.recall is not None and p.expert.recall is not None]
    if not diffs:
        return None, 0
    return sum(diffs) / len(diffs), len(diffs)


@dataclass
class Disagreement:
    task_id: str
    area: str
    judge_sev: int
    expert_sev: int
    delta: int
    judge_rationale: str
    expert_rationale: str


def disagreements(pairs: list[Pair], threshold: int) -> list[Disagreement]:
    out = [
        Disagreement(p.task_id, p.area, p.judge.severity, p.expert.severity,
                     abs(p.judge.severity - p.expert.severity),
                     p.judge.rationale, p.expert.rationale)
        for p in pairs if abs(p.judge.severity - p.expert.severity) >= threshold
    ]
    out.sort(key=lambda d: d.delta, reverse=True)
    return out


@dataclass
class Report:
    run_id: str
    n_paired: int
    only_expert: list[str]
    only_judge: list[str]
    severity: SeverityAgreement
    severity_by_area: dict[str, SeverityAgreement]
    schema_valid: BinaryAgreement
    mode_contract: BinaryAgreement
    recall_mad: float | None
    recall_n: int
    confusion: np.ndarray
    dissens: list[Disagreement]
    dissens_threshold: int
    error_type_jaccard: float | None = None


def build_report(run_id: str, pairs: list[Pair], only_e: list[str], only_j: list[str],
                 threshold: int) -> Report:
    by_area: dict[str, SeverityAgreement] = {}
    grouped: dict[str, list[Pair]] = defaultdict(list)
    for p in pairs:
        grouped[p.area].append(p)
    for area in AREAS:
        if grouped[area]:
            by_area[area] = severity_agreement(grouped[area])

    jac: list[float] = []
    for p in pairs:
        sj = {e.value for e in p.judge.error_types}
        se = {e.value for e in p.expert.error_types}
        if sj and se:  # Jaccard nur aussagekräftig, wenn beide Rater Fehlertypen pflegen
            jac.append(len(sj & se) / len(sj | se))
    mad, rn = recall_abs_diff(pairs)
    return Report(
        run_id=run_id,
        n_paired=len(pairs),
        only_expert=only_e,
        only_judge=only_j,
        severity=severity_agreement(pairs, with_ci=True),
        severity_by_area=by_area,
        schema_valid=binary_agreement(pairs, "schema_valid"),
        mode_contract=binary_agreement(pairs, "mode_contract_ok"),
        recall_mad=mad,
        recall_n=rn,
        confusion=confusion_matrix(pairs),
        dissens=disagreements(pairs, threshold),
        dissens_threshold=threshold,
        error_type_jaccard=(sum(jac) / len(jac) if jac else None),
    )


def _fmt(x: float | None, suffix: str = "") -> str:
    return "n/a" if x is None else f"{x:.2f}{suffix}"


def make_heatmap(rep: Report, out_png: Path, out_pdf: Path) -> bytes:
    cm = rep.confusion
    cmap = LinearSegmentedColormap.from_list("thesis_blue", ["#ffffff", THESIS_BLUE])
    fig, ax = plt.subplots(figsize=(5.2, 5.0), dpi=200)
    vmax = cm.max() if cm.max() > 0 else 1
    ax.imshow(cm, cmap=cmap, vmin=0, vmax=vmax)

    ax.set_xticks(range(5))
    ax.set_yticks(range(5))
    labels = [f"{s}\n{SEV_LABEL_DE[s]}" for s in SEVERITIES]
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_yticklabels(labels, fontsize=8)
    ax.set_xlabel("Experte (Schweregrad)", fontsize=10)
    ax.set_ylabel("LLM-Judge (Schweregrad)", fontsize=10)

    for i in range(5):
        for j in range(5):
            v = cm[i, j]
            if v == 0:
                continue
            color = "#ffffff" if v > vmax * 0.55 else "#1e1e1e"
            weight = "bold" if i == j else "normal"
            ax.text(j, i, str(v), ha="center", va="center", color=color,
                    fontsize=11, fontweight=weight)

    s = rep.severity
    ci = ""
    if s.ci_low is not None:
        ci = f"  [95 %-KI {s.ci_low:.2f}–{s.ci_high:.2f}]"
    ax.set_title(
        f"Übereinstimmung Judge ↔ Experte (n = {s.n})\n"
        f"gew. κ = {_fmt(s.kappa_weighted)}{ci}  ·  Gwet AC2 = {_fmt(s.gwet_ac2)}\n"
        f"PABAK = {_fmt(s.pabak)}  ·  exakt {_fmt(s.exact_pct, ' %')}",
        fontsize=9,
    )
    # Diagonal-Rahmen markiert perfekte Übereinstimmung
    for d in range(5):
        ax.add_patch(plt.Rectangle((d - 0.5, d - 0.5), 1, 1, fill=False,
                                   edgecolor="#2f9e44", lw=1.4))
    fig.tight_layout()
    fig.savefig(out_png, bbox_inches="tight")
    fig.savefig(out_pdf, bbox_inches="tight")
    plt.close(fig)
    return out_png.read_bytes()


def to_json(rep: Report) -> dict:
    def sev(a: SeverityAgreement) -> dict:
        return {"n": a.n, "kappa_weighted": a.kappa_weighted,
                "gwet_ac2": a.gwet_ac2, "pabak": a.pabak,
                "exact_pct": a.exact_pct, "within1_pct": a.within1_pct,
                "ci95": [a.ci_low, a.ci_high], "koch": koch_label(a.kappa_weighted)}

    return {
        "run_id": rep.run_id,
        "n_paired": rep.n_paired,
        "only_expert": rep.only_expert,
        "only_judge": rep.only_judge,
        "severity_overall": sev(rep.severity),
        "severity_by_area": {a: sev(v) for a, v in rep.severity_by_area.items()},
        "schema_valid": {"n": rep.schema_valid.n, "kappa": rep.schema_valid.kappa,
                         "gwet_ac1": rep.schema_valid.gwet_ac1, "pabak": rep.schema_valid.pabak,
                         "pct": rep.schema_valid.pct, "note": rep.schema_valid.note},
        "mode_contract_ok": {"n": rep.mode_contract.n, "kappa": rep.mode_contract.kappa,
                             "gwet_ac1": rep.mode_contract.gwet_ac1, "pabak": rep.mode_contract.pabak,
                             "pct": rep.mode_contract.pct, "note": rep.mode_contract.note},
        "recall_mad": rep.recall_mad,
        "error_type_jaccard": rep.error_type_jaccard,
        "confusion_judge_rows_expert_cols": rep.confusion.tolist(),
        "dissens_threshold": rep.dissens_threshold,
        "dissens": [vars(d) for d in rep.dissens],
    }


def _sev_row(name: str, a: SeverityAgreement) -> str:
    ci = "" if a.ci_low is None else f" <span class='muted'>[{a.ci_low:.2f}–{a.ci_high:.2f}]</span>"
    return (f"<tr><td>{html.escape(name)}</td><td>{a.n}</td>"
            f"<td><b>{_fmt(a.kappa_weighted)}</b>{ci}</td>"
            f"<td><b>{_fmt(a.gwet_ac2)}</b></td><td>{_fmt(a.pabak)}</td>"
            f"<td>{koch_label(a.kappa_weighted)}</td>"
            f"<td>{_fmt(a.exact_pct, ' %')}</td><td>{_fmt(a.within1_pct, ' %')}</td></tr>")


def make_html(rep: Report, png_bytes: bytes, out_html: Path) -> None:
    b64 = base64.b64encode(png_bytes).decode("ascii")
    rows = [_sev_row("Gesamt", rep.severity)]
    for area in AREAS:
        if area in rep.severity_by_area:
            rows.append(_sev_row(area, rep.severity_by_area[area]))

    def bin_row(name: str, b: BinaryAgreement) -> str:
        note = f" <span class='muted'>{html.escape(b.note)}</span>" if b.note else ""
        return (f"<tr><td>{name}</td><td>{b.n}</td><td>{_fmt(b.kappa)}</td>"
                f"<td><b>{_fmt(b.gwet_ac1)}</b></td><td>{_fmt(b.pabak)}</td>"
                f"<td>{_fmt(b.pct, ' %')}</td><td>{note}</td></tr>")

    dis_rows = "".join(
        f"<tr><td>{html.escape(d.task_id)}</td><td>{d.area}</td>"
        f"<td class='c'>{d.judge_sev}</td><td class='c'>{d.expert_sev}</td>"
        f"<td class='c'><b>{d.delta}</b></td>"
        f"<td>{html.escape(d.judge_rationale)}</td><td>{html.escape(d.expert_rationale)}</td></tr>"
        for d in rep.dissens
    ) or "<tr><td colspan='7' class='muted'>Kein Dissens oberhalb der Schwelle.</td></tr>"

    only = ""
    if rep.only_expert or rep.only_judge:
        only = (f"<p class='muted'>Nur vom Experten bewertet: {len(rep.only_expert)} · "
                f"nur vom Judge bewertet: {len(rep.only_judge)} "
                f"(nicht in das Agreement einbezogen).</p>")

    recall = _fmt(rep.recall_mad) if rep.recall_mad is not None else "n/a"
    jacc = _fmt(rep.error_type_jaccard) if rep.error_type_jaccard is not None else "n/a"

    doc = f"""<!doctype html><html lang="de"><head><meta charset="utf-8">
<title>Agreement — {html.escape(rep.run_id)}</title><style>
 body{{font-family:'Nunito','Segoe UI',system-ui,sans-serif;color:#1e1e1e;
   max-width:1000px;margin:2rem auto;padding:0 1rem;line-height:1.5}}
 h1{{font-size:1.5rem}} h2{{font-size:1.15rem;margin-top:2rem;border-bottom:2px solid #ced4da;padding-bottom:.2rem}}
 table{{border-collapse:collapse;width:100%;margin:.6rem 0;font-size:.92rem}}
 th,td{{border:1px solid #ced4da;padding:.35rem .5rem;text-align:left;vertical-align:top}}
 th{{background:#f1f3f5}} td.c{{text-align:center}} .muted{{color:#868e96;font-size:.85rem}}
 .kpi{{display:inline-block;background:#eef2ff;border:1px solid {THESIS_BLUE};
   border-radius:8px;padding:.5rem .8rem;margin:.3rem .5rem .3rem 0;font-size:1.05rem}}
 img{{max-width:540px;display:block;margin:1rem 0;border:1px solid #ced4da;border-radius:8px}}
</style></head><body>
<h1>Beurteilerübereinstimmung — Lauf <code>{html.escape(rep.run_id)}</code></h1>
<p>Unabhängige Doppelbewertung: LLM-Judge (Claude) vs. menschlicher Experte (Autor),
 gepaart über <b>{rep.n_paired}</b> Aufgaben.</p>
<div>
 <span class="kpi">gewichtetes &kappa; = <b>{_fmt(rep.severity.kappa_weighted)}</b></span>
 <span class="kpi">Gwet AC2 = <b>{_fmt(rep.severity.gwet_ac2)}</b></span>
 <span class="kpi">PABAK = <b>{_fmt(rep.severity.pabak)}</b></span>
 <span class="kpi">exakt {_fmt(rep.severity.exact_pct, '&#8239;%')}</span>
 <span class="kpi">&plusmn;1: {_fmt(rep.severity.within1_pct, '&#8239;%')}</span>
 <span class="kpi">{koch_label(rep.severity.kappa_weighted)}</span>
</div>{only}

<h2>Schweregrad (gewichtetes Cohens &kappa;)</h2>
<table><tr><th>Ebene</th><th>n</th><th>&kappa; (gew.)</th><th>Gwet&nbsp;AC2</th><th>PABAK</th><th>Einordnung (&kappa;)</th>
 <th>exakt</th><th>&plusmn;1</th></tr>{''.join(rows)}</table>
<p class="muted">Gwet&nbsp;AC2 (gewichtet) und PABAK sind robust gegen die schiefe Randverteilung;
 bei stark einseitiger Verteilung kollabiert &kappa; trotz hoher Übereinstimmung
 (&kappa;-Paradoxon, Feinstein &amp; Cicchetti 1990). Landis-&amp;-Koch-Einordnung nur für &kappa;.</p>

<h2>Binäre Dimensionen (Cohens &kappa;)</h2>
<table><tr><th>Dimension</th><th>n</th><th>&kappa;</th><th>Gwet&nbsp;AC1</th><th>PABAK</th><th>Übereinstimmung</th><th></th></tr>
{bin_row('Schemavalidität', rep.schema_valid)}{bin_row('Modusvertrag', rep.mode_contract)}</table>
<p class="muted">Key-Point-Recall — mittlere absolute Abweichung: {recall} ·
 Fehlertyp-Überschneidung (Jaccard, Mittel): {jacc}</p>

<h2>Konfusionsmatrix</h2>
<img src="data:image/png;base64,{b64}" alt="Konfusionsmatrix Judge vs. Experte">

<h2>Dissens (|&Delta;| &ge; {rep.dissens_threshold})</h2>
<table><tr><th>Aufgabe</th><th>Bereich</th><th>Judge</th><th>Experte</th><th>&Delta;</th>
 <th>Begründung Judge</th><th>Begründung Experte</th></tr>{dis_rows}</table>
<p class="muted">Erzeugt aus den Score-Dateien des Lauf-Ordners. &kappa;-Einordnung nach Landis &amp; Koch (1977).</p>
</body></html>"""
    out_html.write_text(doc, encoding="utf-8")


def print_summary(rep: Report) -> None:
    s = rep.severity
    print(f"\nAgreement — Lauf {rep.run_id}  ({rep.n_paired} gepaarte Aufgaben)")
    if rep.only_expert or rep.only_judge:
        print(f"  nur Experte: {len(rep.only_expert)} · nur Judge: {len(rep.only_judge)}")
    ci = "" if s.ci_low is None else f"  [95%-KI {s.ci_low:.2f}-{s.ci_high:.2f}]"
    print(f"\nSchweregrad: gewichtetes kappa = {_fmt(s.kappa_weighted)}{ci}  "
          f"({koch_label(s.kappa_weighted)})")
    print(f"  Gwet AC2 = {_fmt(s.gwet_ac2)}  PABAK = {_fmt(s.pabak)}  (praevalenzrobust)")
    print(f"  exakt {_fmt(s.exact_pct, '%')} · +/-1 {_fmt(s.within1_pct, '%')}")
    for area in AREAS:
        if area in rep.severity_by_area:
            a = rep.severity_by_area[area]
            print(f"  {area:10} kappa={_fmt(a.kappa_weighted)}  AC2={_fmt(a.gwet_ac2)}  exakt {_fmt(a.exact_pct, '%')}  (n={a.n})")
    print(f"\nSchemavalidität: kappa={_fmt(rep.schema_valid.kappa)} AC1={_fmt(rep.schema_valid.gwet_ac1)} "
          f"({_fmt(rep.schema_valid.pct, '%')})")
    print(f"Modusvertrag   : kappa={_fmt(rep.mode_contract.kappa)} AC1={_fmt(rep.mode_contract.gwet_ac1)} "
          f"({_fmt(rep.mode_contract.pct, '%')})")
    print(f"\nDissens (|delta| >= {rep.dissens_threshold}): {len(rep.dissens)} Aufgaben")
    for d in rep.dissens:
        print(f"  {d.task_id:10} J={d.judge_sev} E={d.expert_sev} (delta {d.delta})")


def main() -> int:
    ap = argparse.ArgumentParser(description="Agreement (kappa) zwischen Judge und Experte.")
    ap.add_argument("--run-id", required=True, help="Lauf-Ordner runs/<run-id>/")
    ap.add_argument("--dissens-threshold", type=int, default=1,
                    help="Mindest-|delta| im Schweregrad für die Dissens-Liste (Standard 1).")
    args = ap.parse_args()

    try:
        expert, judge = load_raters(args.run_id)
    except Exception as exc:
        print(f"FEHLER: {exc}")
        return 1

    pairs, only_e, only_j = pair_scores(expert, judge)
    if not pairs:
        print("FEHLER: keine gemeinsam bewerteten Aufgaben (kein Agreement berechenbar).")
        return 1

    rep = build_report(args.run_id, pairs, only_e, only_j, args.dissens_threshold)

    folder = runlog.run_dir(args.run_id)
    out_json = folder / f"{args.run_id}-agreement.json"
    out_png = folder / f"{args.run_id}-agreement.png"
    out_pdf = folder / f"{args.run_id}-agreement.pdf"
    out_html = folder / f"{args.run_id}-agreement.html"

    png_bytes = make_heatmap(rep, out_png, out_pdf)
    out_json.write_text(json.dumps(to_json(rep), indent=2, ensure_ascii=False), encoding="utf-8")
    make_html(rep, png_bytes, out_html)

    print_summary(rep)
    print(f"\nArtefakte:\n  {out_json}\n  {out_png}\n  {out_pdf}\n  {out_html}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
