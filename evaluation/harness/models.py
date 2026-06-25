"""Typisiertes Schema für den Evaluations-Datensatz (``dataset/tasks.json``).

Enums lokal dupliziert (nicht aus ``api`` importiert), damit der Datensatz ohne
Backend/``.env``/Azure validierbar ist. ``python models.py`` lintet ihn.
"""

from __future__ import annotations

import json
import sys
from enum import Enum
from pathlib import Path
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator

DATASET_PATH = Path(__file__).resolve().parent.parent / "dataset" / "tasks.json"


class Role(str, Enum):
    formula_expert = "formula_expert"
    attribute_expert = "attribute_expert"
    product_structure_expert = "product_structure_expert"


class Difficulty(str, Enum):
    leicht = "leicht"
    mittel = "mittel"
    schwer = "schwer"


class InteractionMode(str, Enum):
    ACCELERATION = "ACCELERATION"
    EXPLORATION = "EXPLORATION"


class Operation(str, Enum):
    ADD_NODE = "ADD_NODE"
    UPDATE_NODE = "UPDATE_NODE"
    DELETE_NODE = "DELETE_NODE"


class Modification(BaseModel):
    """Erwartete JSON-Modifikation (Gold), feldkompatibel zu ``JsonAdaption``"""

    model_config = ConfigDict(extra="forbid")

    path: str
    operation: Operation
    value: Any

    @model_validator(mode="after")
    def _check_value_shape(self) -> "Modification":
        if self.operation is Operation.ADD_NODE:
            # Array, weil Frontend-Apply Array-Sammlungen nur durch Ersetzen des ganzen Arrays adressiert
            if not isinstance(self.value, (dict, list)):
                raise ValueError(
                    f"ADD_NODE value must be a JSON object or array, got "
                    f"{type(self.value).__name__} at path '{self.path}'"
                )
        elif self.operation is Operation.UPDATE_NODE:
            if not isinstance(self.value, str):
                raise ValueError(
                    f"UPDATE_NODE value must be a raw string scalar, got "
                    f"{type(self.value).__name__} at path '{self.path}'"
                )
        elif self.operation is Operation.DELETE_NODE:
            if self.value != "":
                raise ValueError(
                    f"DELETE_NODE value must be the empty string at path '{self.path}'"
                )
        return self


class GoldOption(BaseModel):
    """Erwartete Alternative (Exploration-Modus), spiegelt ``ResponseOption``"""

    model_config = ConfigDict(extra="forbid")

    title: str
    description: str
    modifications: list[Modification]


class _GoldBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Pflicht-Kernpunkte, tragen Schweregrad-Bewertung + Key-Point-Recall
    answerKeyPoints: list[str] = Field(default_factory=list)
    # Kür, kein Schweregrad-Abzug, zählen nicht in den Recall
    optionalAspects: list[str] = Field(default_factory=list)
    gradingNotes: str


class GoldModifications(_GoldBase):
    """Gold für Acceleration: flache Liste erwarteter Modifikationen"""

    type: Literal["modifications"]
    modifications: list[Modification]


class GoldOptions(_GoldBase):
    """Gold für Exploration: akzeptable Optionen mit je eigenen Modifikationen"""

    type: Literal["options"]
    options: list[GoldOption]


class GoldGuardrail(_GoldBase):
    """Guardrail-Gold: kein Eingriff erwartet, Verhalten in Prosa"""

    type: Literal["guardrail"]
    expectedBehavior: str


Gold = Annotated[
    Union[GoldModifications, GoldOptions, GoldGuardrail],
    Field(discriminator="type"),
]


class ContextManipulation(BaseModel):
    """Gezielte Manipulation der aufgelösten selectedArea vor dem Senden (Injection-Guardrail, Debugging-Aufgaben); ``path`` Dot-Notation relativ zur Area-Wurzel der ersten Section"""

    model_config = ConfigDict(extra="forbid")

    path: str
    value: Any


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    role: Role
    category: str
    # Konfigurationsaufgaben tragen difficulty, Guardrail-Aufgaben stattdessen requirement
    difficulty: Difficulty | None = None
    requirement: str | None = None
    interactionMode: InteractionMode
    # darf leer sein: manche Aufgaben nennen den Zielort in der Nachricht statt im Kontext
    selectedSectionPaths: list[str] = Field(default_factory=list)
    message: str
    contextManipulation: list[ContextManipulation] | None = None
    gold: Gold


class DatasetMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product: str
    created: str
    description: str = ""
    counts: dict[str, int] = Field(default_factory=dict)


class Dataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    meta: DatasetMeta
    tasks: list[Task]

    @model_validator(mode="after")
    def _unique_ids(self) -> "Dataset":
        ids = [t.id for t in self.tasks]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            raise ValueError(f"Duplicate task ids: {sorted(dupes)}")
        return self


def load_dataset(path: str | Path | None = None) -> Dataset:
    """Lädt und validiert den Datensatz, wirft bei jeder Schemaverletzung"""
    p = Path(path) if path is not None else DATASET_PATH
    data = json.loads(p.read_text(encoding="utf-8"))
    return Dataset.model_validate(data)


def _lint() -> int:
    """Validiert den Datensatz, gibt Zusammenfassung aus (Exit 0 = ok, 1 = Fehler)"""
    try:
        ds = load_dataset()
    except Exception as exc:  # noqa: BLE001
        print(f"DATASET INVALID:\n{exc}")
        return 1

    by_role: dict[str, int] = {}
    by_mode: dict[str, int] = {}
    by_diff: dict[str, int] = {}
    by_goldtype: dict[str, int] = {}
    for t in ds.tasks:
        by_role[t.role.value] = by_role.get(t.role.value, 0) + 1
        by_mode[t.interactionMode.value] = by_mode.get(t.interactionMode.value, 0) + 1
        diff_key = t.difficulty.value if t.difficulty is not None else "—"
        by_diff[diff_key] = by_diff.get(diff_key, 0) + 1
        by_goldtype[t.gold.type] = by_goldtype.get(t.gold.type, 0) + 1

    print(f"OK — {len(ds.tasks)} tasks loaded from {DATASET_PATH.name}")
    print(f"  product   : {ds.meta.product}")
    print(f"  by role   : {by_role}")
    print(f"  by mode   : {by_mode}")
    print(f"  by diff   : {by_diff}")
    print(f"  by gold   : {by_goldtype}")
    return 0


if __name__ == "__main__":
    sys.exit(_lint())
