"""Anfrage-Modelle für die Rollenverwaltungs-Endpunkte (Anlegen/Ändern)

feldübergreifende Regeln (Key-Eindeutigkeit, Pfadsicherheit) liegen in services/role_store.py
"""

from pydantic import BaseModel, Field


class RoleWritePayload(BaseModel):
    """Editierbarer Inhalt, den Anlegen und Ändern einer Rolle teilen"""

    name: str
    icon: str | None = None
    labels: dict[str, str] = Field(default_factory=dict)
    description: dict[str, str] = Field(default_factory=dict)
    prompt: str
    context: str


class RoleCreateRequest(RoleWritePayload):
    # key (Slug ^[a-z][a-z0-9_]*$) wird zum Verzeichnisnamen, nur beim Anlegen setzbar
    key: str
