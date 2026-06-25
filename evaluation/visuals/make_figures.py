"""Baut die deskriptiven Ergebnis-Abbildungen für Kapitel 5.2.

Liest ausschließlich aus output/<run-id>-metrics.json (siehe metrics.py),
Export als PDF + PNG via kaleido.
"""

from __future__ import annotations

import argparse
import json

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from _common import (
    AREA_ORDER,
    COLOR_INPUT,
    COLOR_OUTPUT,
    COLOR_POINTS,
    COLOR_PRIMARY,
    DEFAULT_RUN_ID,
    FILL_INPUT,
    FILL_OUTPUT,
    FILL_PRIMARY,
    FONT_COLOR,
    FONT_FAMILY,
    OUTPUT_DIR,
    RUNS_DIR,
    write_image,
)
from metrics import GESAMT, load_or_build

AXIS_TITLE_SIZE = 15
TICK_SIZE = 13
SUBPLOT_TITLE_SIZE = 15
TITLE_SIZE = 18
SUBTITLE_SIZE = 13
ANNOT_SIZE = 11
GRID_COLOR = "#e9ecef"
AXIS_COLOR = "#adb5bd"
MUTED = "#6c757d"
# Dezimal-Komma, Tausender-Punkt für die Achsen-Ticks
SEPARATORS = ",."

# vertikales Layout Abbildung 2, Paper-y: 0 = unten, 1 = oben; Überschriften an Oberkante verankert
TOK_TITLE_Y = 0.995
TOK_P1_HEADER_Y = 0.897
TOK_P1_DOMAIN = (0.523, 0.817)
TOK_P2_HEADER_Y = 0.418
TOK_P2_DOMAIN = (0.044, 0.338)


def de(x: float, decimals: int = 1) -> str:
    """Deutsche Zahl als Text: 1234.5 -> '1.234,5'"""
    s = f"{x:,.{decimals}f}"  # englisches Zwischenformat
    return s.replace(",", "").replace(".", ",").replace("", ".")


def _series_by_area(doc: dict, field: str) -> tuple[list[str], list[float]]:
    """per_task -> (Bereichslabels, Werte), ein Eintrag je Aufgabe, in AREA_ORDER"""
    by_area: dict[str, list[float]] = {area: [] for area in AREA_ORDER}
    for entry in doc["per_task"]:
        value = entry.get(field)
        if value is not None:
            by_area[entry["area"]].append(value)
    xs: list[str] = []
    ys: list[float] = []
    for area in AREA_ORDER:
        for value in by_area[area]:
            xs.append(area)
            ys.append(value)
    return xs, ys


def _box(xs, ys, *, color, fill, point_color=None) -> go.Box:
    """Boxplot mit überlagerten Einzelpunkten (ehrlich bei n<=10)"""
    return go.Box(
        x=xs,
        y=ys,
        boxpoints="all",
        jitter=0.5,
        pointpos=0,
        whiskerwidth=0.6,
        line=dict(color=color, width=2),
        fillcolor=fill,
        marker=dict(
            color=point_color or color,
            size=7,
            opacity=0.8,
            line=dict(width=0.5, color="white"),
        ),
        hoverinfo="skip",
    )


def _axis_style(**kwargs) -> dict:
    common = dict(
        showline=True,
        linecolor=AXIS_COLOR,
        gridcolor=GRID_COLOR,
        zeroline=False,
        ticks="outside",
        tickcolor=AXIS_COLOR,
        tickfont=dict(size=TICK_SIZE),
        title_font=dict(size=AXIS_TITLE_SIZE),
    )
    common.update(kwargs)
    return common


def _u(unit: str) -> str:
    return f" {unit}" if unit else ""


def _area_ticktext(block: dict, unit: str, decimals: int = 1) -> list[str]:
    labels = []
    for area in AREA_ORDER:
        b = block[area]
        labels.append(
            f"{area}<br><span style='font-size:11px;color:{MUTED}'>"
            f"n = {b['n']} · ⌀ {de(b['mean'], decimals)}{_u(unit)}</span>"
        )
    return labels


def _minmax_annotations(fig, block, unit, *, decimals=1, row=None, col=None) -> None:
    """Min und Max als Text rechts an jeder Box (panel-fähig über row/col)"""
    for area in AREA_ORDER:
        b = block[area]
        for value, prefix in ((b["max"], "Max"), (b["min"], "Min")):
            fig.add_annotation(
                x=area,
                y=value,
                text=f"{prefix} {de(value, decimals)}{_u(unit)}",
                showarrow=False,
                xanchor="left",
                xshift=34,
                yanchor="middle",
                font=dict(size=ANNOT_SIZE, color="#495057"),
                bgcolor="rgba(255,255,255,0.78)",
                row=row,
                col=col,
            )


def _subtitle(block: dict, unit: str, *, total: str = "none", total_unit: str = "", decimals: int = 1) -> str:
    """Kennzahl-Zeile für den Gesamtbereich; total='minutes'/'sum' ergänzt eine Summe"""
    g = block[GESAMT]
    parts = [f"n = {g['n']}"]
    if total == "minutes":
        parts.append(f"Gesamtdauer {de(g['sum'] / 60)} min")
    elif total == "sum":
        parts.append(f"Gesamt {de(g['sum'], 0)}{_u(total_unit)}")
    parts += [
        f"⌀ {de(g['mean'], decimals)}{_u(unit)}",
        f"Median {de(g['median'], decimals)}{_u(unit)}",
        f"Min {de(g['min'], decimals)}{_u(unit)}",
        f"Max {de(g['max'], decimals)}{_u(unit)}",
    ]
    return " · ".join(parts)


def _headline_html(headline: str, subtitle: str) -> str:
    return (
        f"<b>{headline}</b><br>"
        f"<span style='font-size:{SUBTITLE_SIZE}px;color:{MUTED}'>{subtitle}</span>"
    )


def _title(headline: str, block: dict, unit: str, **kw) -> dict:
    """layout.title-Dict für Einzel-Panel-Abbildungen (Abb. 1)"""
    return dict(
        text=_headline_html(headline, _subtitle(block, unit, **kw)),
        x=0.5,
        xanchor="center",
        y=0.96,
        yanchor="top",
        font=dict(size=TITLE_SIZE, color=FONT_COLOR),
    )


def _add_title(fig, headline: str, block: dict, unit: str, *, y: float, **kw) -> None:
    """Hauptüberschrift als Paper-Annotation (für mehrteilige Abbildungen)"""
    fig.add_annotation(
        xref="paper",
        x=0.5,
        xanchor="center",
        yref="paper",
        y=y,
        yanchor="top",
        align="center",
        text=_headline_html(headline, _subtitle(block, unit, **kw)),
        showarrow=False,
        font=dict(size=TITLE_SIZE, color=FONT_COLOR),
    )


def _panel_metrics(block: dict, total_sum: float) -> str:
    g = block[GESAMT]
    pct = 100 * g["sum"] / total_sum
    return (
        f"Gesamt {de(g['sum'], 0)} Tokens · {de(pct, 1)} % der Gesamt-Tokens · "
        f"⌀ {de(g['mean'], 0)}"
    )


def _panel_header(fig, headline: str, metrics: str, y: float) -> None:
    fig.add_annotation(
        xref="paper",
        x=0.5,
        xanchor="center",
        yref="paper",
        y=y,
        yanchor="top",
        align="center",
        text=(
            f"<b>{headline}</b><br>"
            f"<span style='font-size:{SUBTITLE_SIZE}px;color:{MUTED}'>{metrics}</span>"
        ),
        showarrow=False,
        font=dict(size=SUBPLOT_TITLE_SIZE, color=FONT_COLOR),
    )


def figure_durchlaufzeit(doc: dict) -> go.Figure:
    block = doc["metrics"]["duration_s"]
    xs, ys = _series_by_area(doc, "duration_s")
    fig = go.Figure(
        _box(xs, ys, color=COLOR_PRIMARY, fill=FILL_PRIMARY, point_color=COLOR_POINTS)
    )
    fig.update_layout(
        template="plotly_white",
        font=dict(family=FONT_FAMILY, size=TICK_SIZE, color=FONT_COLOR),
        separators=SEPARATORS,
        showlegend=False,
        width=720,
        height=500,
        margin=dict(l=78, r=40, t=82, b=96),
        plot_bgcolor="white",
        paper_bgcolor="white",
        title=_title(
            "Durchlaufzeit des Datensatzes je Aufgabenbereich", block, "s", total="minutes"
        ),
    )
    fig.update_xaxes(
        **_axis_style(
            categoryorder="array",
            categoryarray=AREA_ORDER,
            tickmode="array",
            tickvals=AREA_ORDER,
            ticktext=_area_ticktext(block, "s"),
            title_text="<b>Aufgabenbereich</b>",
            title_standoff=18,
        )
    )
    fig.update_yaxes(
        **_axis_style(
            title_text="<b>Durchlaufzeit (Sekunden)</b>",
            rangemode="tozero",
            tick0=0,
            dtick=5,
        )
    )
    _minmax_annotations(fig, block, "s", decimals=1)
    return fig


def figure_tokens(doc: dict) -> go.Figure:
    in_block = doc["metrics"]["input_tokens"]
    out_block = doc["metrics"]["output_tokens"]
    total_block = doc["metrics"]["total_tokens"]
    total_sum = total_block[GESAMT]["sum"]
    x_in, y_in = _series_by_area(doc, "input_tokens")
    x_out, y_out = _series_by_area(doc, "output_tokens")

    fig = make_subplots(rows=2, cols=1, shared_xaxes=False)
    fig.add_trace(
        _box(x_in, y_in, color=COLOR_PRIMARY, fill=FILL_PRIMARY, point_color=COLOR_POINTS),
        row=1,
        col=1,
    )
    fig.add_trace(
        _box(x_out, y_out, color=COLOR_PRIMARY, fill=FILL_PRIMARY, point_color=COLOR_POINTS),
        row=2,
        col=1,
    )

    fig.update_layout(
        template="plotly_white",
        font=dict(family=FONT_FAMILY, size=TICK_SIZE, color=FONT_COLOR),
        separators=SEPARATORS,
        showlegend=False,
        width=720,
        height=640,
        margin=dict(l=88, r=48, t=10, b=58),
        plot_bgcolor="white",
        paper_bgcolor="white",
    )

    # fester x-Bereich, sonst verschieben unterschiedlich breite Min/Max-Labels die Kategorien
    x_range = [-0.5, 3.5]
    common_x = dict(
        range=x_range,
        categoryorder="array",
        categoryarray=AREA_ORDER,
        tickmode="array",
        tickvals=AREA_ORDER,
    )
    fig.update_xaxes(
        **_axis_style(ticktext=_area_ticktext(in_block, "", decimals=0), **common_x),
        row=1,
        col=1,
    )
    fig.update_yaxes(
        **_axis_style(
            title_text="<b>Tokens</b>",
            rangemode="normal",
            tickformat=",d",
            tick0=10000,
            dtick=500,
            domain=list(TOK_P1_DOMAIN),
        ),
        row=1,
        col=1,
    )
    fig.update_xaxes(
        **_axis_style(
            ticktext=_area_ticktext(out_block, "", decimals=0),
            title_text="<b>Aufgabenbereich</b>",
            title_standoff=18,
            **common_x,
        ),
        row=2,
        col=1,
    )
    fig.update_yaxes(
        **_axis_style(
            title_text="<b>Tokens</b>",
            rangemode="tozero",
            tickformat=",d",
            tick0=0,
            dtick=250,
            domain=list(TOK_P2_DOMAIN),
        ),
        row=2,
        col=1,
    )

    _add_title(
        fig,
        "Token-Verbrauch des Datensatzes je Aufgabenbereich",
        total_block,
        "",
        y=TOK_TITLE_Y,
        total="sum",
        total_unit="Tokens",
        decimals=0,
    )
    _panel_header(
        fig,
        "Input-Tokens (gesamter Eingabekontext)",
        _panel_metrics(in_block, total_sum),
        y=TOK_P1_HEADER_Y,
    )
    _panel_header(
        fig,
        "Output-Tokens (erzeugte Antwort)",
        _panel_metrics(out_block, total_sum),
        y=TOK_P2_HEADER_Y,
    )

    _minmax_annotations(fig, in_block, "", decimals=0, row=1, col=1)
    _minmax_annotations(fig, out_block, "", decimals=0, row=2, col=1)
    return fig


# Schweregrad-Stufen 0..4
SEV_LABELS_DE = ["Korrekt", "Geringfügig", "Klein", "Schwer", "Fatal"]


def load_agreement(run_id: str = DEFAULT_RUN_ID) -> dict:
    path = RUNS_DIR / run_id / f"{run_id}-agreement.json"
    return json.loads(path.read_text(encoding="utf-8"))


def figure_agreement(agreement: dict) -> go.Figure:
    """Konfusionsmatrix Schweregrad: LLM-Judge (Zeilen) x Experte (Spalten)"""
    cm = agreement["confusion_judge_rows_expert_cols"]  # rows=Judge, cols=Experte
    s = agreement["severity_overall"]
    n = len(SEV_LABELS_DE)
    zmax = max((max(row) for row in cm), default=1) or 1
    ticktext = [
        f"{i}<br><span style='font-size:11px;color:{MUTED}'>{lab}</span>"
        for i, lab in enumerate(SEV_LABELS_DE)
    ]

    fig = go.Figure(
        go.Heatmap(
            z=cm,
            x=list(range(n)),
            y=list(range(n)),
            colorscale=[[0.0, "white"], [1.0, COLOR_PRIMARY]],
            zmin=0,
            zmax=zmax,
            showscale=False,
            xgap=2,
            ygap=2,
            hoverinfo="skip",
        )
    )
    # Zellwerte (0 ausgelassen); weiß auf dunkel, dunkel auf hell; Diagonale fett
    for i in range(n):
        for j in range(n):
            v = cm[i][j]
            if not v:
                continue
            fig.add_annotation(
                x=j,
                y=i,
                text=f"<b>{v}</b>" if i == j else str(v),
                showarrow=False,
                font=dict(size=15, color="white" if v > zmax * 0.55 else FONT_COLOR),
            )
    # Diagonale (exakte Übereinstimmung) rot umrahmen
    for d in range(n):
        fig.add_shape(
            type="rect",
            x0=d - 0.5,
            x1=d + 0.5,
            y0=d - 0.5,
            y1=d + 0.5,
            line=dict(color=COLOR_POINTS, width=2.5),
            fillcolor="rgba(0,0,0,0)",
            layer="above",
        )

    subtitle = (
        f"n = {s['n']} · gew. κ {de(s['kappa_weighted'], 2)} · "
        f"Gwet AC2 {de(s['gwet_ac2'], 2)} · PABAK {de(s['pabak'], 2)} · "
        f"exakt {de(s['exact_pct'], 1)} %"
    )
    fig.update_layout(
        template="plotly_white",
        font=dict(family=FONT_FAMILY, size=TICK_SIZE, color=FONT_COLOR),
        separators=SEPARATORS,
        showlegend=False,
        width=440,
        height=470,
        margin=dict(l=104, r=28, t=66, b=72),
        plot_bgcolor="white",
        paper_bgcolor="white",
        title=dict(
            text=_headline_html("Übereinstimmung von Judge und Experte", subtitle),
            x=0.5,
            xanchor="center",
            y=0.93,
            yanchor="top",
            font=dict(size=TITLE_SIZE, color=FONT_COLOR),
        ),
    )
    fig.update_xaxes(
        **_axis_style(
            title_text="<b>Experte (Schweregrad)</b>",
            tickmode="array",
            tickvals=list(range(n)),
            ticktext=ticktext,
            range=[-0.5, n - 0.5],
            showgrid=False,
            constrain="domain",
        )
    )
    fig.update_yaxes(
        **_axis_style(
            title_text="<b>LLM-Judge (Schweregrad)</b>",
            tickmode="array",
            tickvals=list(range(n)),
            ticktext=ticktext,
            range=[n - 0.5, -0.5],
            showgrid=False,
            scaleanchor="x",
            scaleratio=1,
            constrain="domain",
        )
    )
    return fig


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run", default=DEFAULT_RUN_ID, help="Run-ID (Ordner unter evaluation/runs/)"
    )
    args = parser.parse_args()

    doc = load_or_build(args.run)
    write_image(figure_durchlaufzeit(doc), "abb1_durchlaufzeit")
    write_image(figure_tokens(doc), "abb2_tokens")
    write_image(figure_agreement(load_agreement(args.run)), "abb3_agreement")
    print(f"Abbildungen nach {OUTPUT_DIR} geschrieben (Lauf {doc['run_id']}).")


if __name__ == "__main__":
    main()
