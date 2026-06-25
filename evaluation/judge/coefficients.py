"""Übereinstimmungs-Koeffizienten für zwei Rater (eigene, belegte Implementierung)

Ergänzt das gewichtete Cohens kappa (sklearn) um prävalenz-robuste Maße (Gwet AC1/AC2,
Brennan-Prediger/PABAK), da kappa bei schiefer Randverteilung kollabiert (kappa-Paradoxon)
Herleitung + Quellen in der Thesis; Selbstkontrolle: python evaluation/judge/coefficients.py
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Coefficients:
    """Punktschätzer der vier Koeffizienten (None bei Nullvarianz)"""

    n: int
    p_a: float | None          # beobachtete (gewichtete) Übereinstimmung
    cohen_kappa: float | None  # gewichtetes Cohens kappa (Referenz)
    gwet_ac: float | None      # Gwet AC2 (gewichtet) bzw. AC1 (ungewichtet)
    pabak: float | None        # Brennan-Prediger / PABAK


def quadratic_weights(q: int) -> np.ndarray:
    """Quadratische Gewichte w_kl = 1 - ((k-l)/(q-1))**2 (1 auf Diagonale)"""
    idx = np.arange(q)
    diff = idx[:, None] - idx[None, :]
    return 1.0 - (diff / (q - 1)) ** 2


def _confusion_prob(a: list[int], b: list[int], q: int) -> np.ndarray:
    """Relative Konfusionsmatrix P (Zeilen a, Spalten b); Werte in 0..q-1"""
    m = np.zeros((q, q), dtype=float)
    for x, y in zip(a, b):
        m[x, y] += 1.0
    total = m.sum()
    return m / total if total else m


def _ratio(num: float, den: float) -> float | None:
    """(p_a - p_e)/(1 - p_e), robust gegen Division durch ~0"""
    return None if abs(den) < 1e-12 else float(num / den)


def coefficients(a: list[int], b: list[int], q: int, *, weighted: bool) -> Coefficients:
    """Alle vier Koeffizienten für zwei Rater a, b (Kategorien 0..q-1)

    weighted=True -> quadratische (ordinale) Gewichte; False -> Identität (nominal/binär)
    """
    n = len(a)
    if n == 0:
        return Coefficients(0, None, None, None, None)

    P = _confusion_prob(a, b, q)
    W = quadratic_weights(q) if weighted else np.eye(q)

    p_a = float((W * P).sum())
    pA = P.sum(axis=1)
    pB = P.sum(axis=0)
    pi = (pA + pB) / 2.0   # mittlerer Klassifikationsanteil je Kategorie
    Tw = float(W.sum())    # Summe aller Gewichte

    pe_cohen = float((W * np.outer(pA, pB)).sum())
    pe_gwet = (Tw / (q * (q - 1))) * float((pi * (1.0 - pi)).sum())
    pe_bp = Tw / (q * q)

    return Coefficients(
        n=n,
        p_a=p_a,
        cohen_kappa=_ratio(p_a - pe_cohen, 1.0 - pe_cohen),
        gwet_ac=_ratio(p_a - pe_gwet, 1.0 - pe_gwet),
        pabak=_ratio(p_a - pe_bp, 1.0 - pe_bp),
    )


def _selfcheck() -> int:
    from sklearn.metrics import cohen_kappa_score

    ok = True

    def check(name: str, got, want, tol=1e-6):
        nonlocal ok
        good = got is not None and abs(got - want) <= tol
        ok = ok and good
        print(f"  [{'OK' if good else 'FAIL'}] {name}: got={got} want={want}")

    # (1) Binäres 2x2 von Hand (Byrt et al. 1993): p_o=0.75 -> PABAK=0.5, Cohen kappa=24/49
    a = [1] * 45 + [0] * 30 + [1] * 15 + [0] * 10
    b = [1] * 45 + [0] * 30 + [0] * 15 + [1] * 10
    c = coefficients(a, b, q=2, weighted=False)
    print("Binär (q=2, ungewichtet):")
    check("p_a", c.p_a, 0.75)
    check("PABAK (=2*p_o-1)", c.pabak, 0.50)
    check("Cohen kappa", c.cohen_kappa, 24.0 / 49.0)
    check("Cohen == sklearn", c.cohen_kappa, float(cohen_kappa_score(a, b)))
    check("Gwet AC1", c.gwet_ac, 0.26125 / 0.51125)  # pe=0.48875 -> 0.26125/0.51125

    # (2) Ordinal (q=5, quadratisch): Cohen gegen sklearn -> validiert Konfusions-/Gewichtslogik
    rng = np.random.default_rng(0)
    a5 = rng.integers(0, 5, size=40).tolist()
    b5 = [min(4, max(0, x + int(rng.integers(-1, 2)))) for x in a5]
    c5 = coefficients(a5, b5, q=5, weighted=True)
    sk = float(cohen_kappa_score(a5, b5, weights="quadratic", labels=[0, 1, 2, 3, 4]))
    print("Ordinal (q=5, quadratisch):")
    check("Cohen (gew.) == sklearn", c5.cohen_kappa, sk)

    # (3) Grenzfälle: perfekte Übereinstimmung -> alle = 1.0
    perf = coefficients([0, 1, 2, 3, 4], [0, 1, 2, 3, 4], q=5, weighted=True)
    print("Perfekte Übereinstimmung:")
    check("Gwet AC2", perf.gwet_ac, 1.0)
    check("PABAK", perf.pabak, 1.0)

    print("\n" + ("ALLE CHECKS OK" if ok else "CHECKS FEHLGESCHLAGEN"))
    return 0 if ok else 1


if __name__ == "__main__":
    import sys

    sys.exit(_selfcheck())
