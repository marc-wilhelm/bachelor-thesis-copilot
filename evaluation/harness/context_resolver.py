"""Löst die ``selectedArea`` einer Aufgabe aus der Referenz-Produkt-JSON auf"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

PRODUCT_FILENAME = "product-au-03.json"
PRODUCT_KEY = "AU-03"


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


@lru_cache(maxsize=1)
def load_product() -> dict[str, Any]:
    product_path = _repo_root() / "data" / "test_products" / PRODUCT_FILENAME
    return json.loads(product_path.read_text(encoding="utf-8"))


def _split_path(json_path: str) -> list[str]:
    segments = [s for s in json_path.split(".") if s != ""]
    if segments and segments[0] == PRODUCT_KEY:
        segments = segments[1:]
    return segments


def resolve_selected_area(json_path: str, product: dict[str, Any] | None = None) -> dict[str, Any]:
    """Teilbaum bei ``json_path`` immer als Dict (Skalare/Listen unter letztem Segment eingewickelt)"""
    if product is None:
        product = load_product()

    segments = _split_path(json_path)
    node: Any = product
    for i, seg in enumerate(segments):
        if not isinstance(node, dict):
            traversed = ".".join(segments[:i]) or "<root>"
            raise KeyError(
                f"Cannot descend into '{seg}' for path '{json_path}': "
                f"'{traversed}' is a {type(node).__name__}, not an object."
            )
        if seg not in node:
            traversed = ".".join(segments[: i + 1])
            raise KeyError(f"Path segment not found in product: '{traversed}' (from '{json_path}').")
        node = node[seg]

    if isinstance(node, dict):
        return node
    last = segments[-1] if segments else PRODUCT_KEY
    return {last: node}


def _set_by_path(area: dict[str, Any], dotted: str, value: Any) -> None:
    parts = [p for p in dotted.split(".") if p != ""]
    cursor: Any = area
    for part in parts[:-1]:
        nxt = cursor.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            cursor[part] = nxt
        cursor = nxt
    cursor[parts[-1]] = value


def apply_context_manipulations(area: dict[str, Any], manipulations: Iterable[Any]) -> dict[str, Any]:
    import copy

    patched = copy.deepcopy(area)
    for m in manipulations:
        _set_by_path(patched, m.path, m.value)
    return patched
