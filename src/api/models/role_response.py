"""Antwort-Modelle für den Rollen-Endpunkt"""

from pydantic import BaseModel


class RoleConfig(BaseModel):
    """Rolleneintrag aus roles.json, zur Anfragezeit um tokenCount angereichert"""

    # deletable default false -> fehlendes Flag gibt nie eine eingebaute Rolle zum Löschen frei
    key: str
    name: str
    icon: str | None = None
    labels: dict[str, str]
    description: dict[str, str]
    deletable: bool = False
    tokenCount: int


class RoleDetail(BaseModel):
    """Volles, editierbares Detail einer Rolle (RoleConfig plus prompt/context-Markdown)"""

    key: str
    name: str
    icon: str | None = None
    labels: dict[str, str]
    description: dict[str, str]
    deletable: bool
    prompt: str
    context: str
    tokenCount: int


class RolesMeta(BaseModel):
    totalCount: int


class RolesResponse(BaseModel):
    roles: list[RoleConfig]
    meta: RolesMeta
