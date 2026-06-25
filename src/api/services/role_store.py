"""Dateisystem-Persistenz für die Rollenverwaltung (Schreibpfad + Editor-Lesepfad; Selektor-Lesepfad in role_loader.py)

Rolle = Verzeichnis unter ROLES_DIR mit prompt.md + context.md, Metadaten in roles.json
Prototyp ohne Versionierung (Zielarchitektur: Commit pro Änderung, Kapitel 4.2)
atomare Writes via tmp + os.replace; key gegen Slug-Muster geprüft (Path-Traversal-Schutz)
"""

import json
import os
import re
import shutil
from pathlib import Path

from api.models.role_request import RoleCreateRequest, RoleWritePayload
from config import ROLES_DIR, load_text_file
from copilot.role_loader import _count_role_tokens

_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
_REGISTRY_PATH = ROLES_DIR / "roles.json"


class RoleStoreError(Exception):
    """Basisklasse für Role-Store-Fehler"""


class RoleNotFoundError(RoleStoreError):
    """Rolle existiert nicht (→ 404)"""


class RoleConflictError(RoleStoreError):
    """doppelter Key oder geschützte Rolle (→ 409)"""


class RoleValidationError(RoleStoreError):
    """Payload oder Key ungültig (→ 422)"""


def _validate_key(key: str) -> None:
    """Key gegen Slug-Muster prüfen; Muster sichert zugleich Pfadsicherheit (keine Trenner/Punkte)"""
    if not key or not _KEY_PATTERN.match(key):
        raise RoleValidationError(
            "Invalid role key. Use lowercase letters, digits and underscores, "
            "starting with a letter (e.g. 'claims_expert')."
        )


def _validate_payload(payload: RoleWritePayload) -> None:
    """editierbaren Inhalt prüfen (Anlegen + Ändern); name/prompt/context dürfen nicht leer sein"""
    if not payload.name.strip():
        raise RoleValidationError("Field 'name' must not be empty.")
    if not payload.prompt.strip():
        raise RoleValidationError("Field 'prompt' must not be empty.")
    if not payload.context.strip():
        raise RoleValidationError("Field 'context' must not be empty.")


def _role_dir(key: str) -> Path:
    """Rollen-Verzeichnis auflösen; muss in ROLES_DIR bleiben"""
    role_dir = (ROLES_DIR / key).resolve()
    if role_dir.parent != ROLES_DIR.resolve():
        raise RoleValidationError("Invalid role key.")
    return role_dir


def _read_registry() -> dict:
    """roles.json laden; fehlende Datei → leere Registry"""
    if not _REGISTRY_PATH.is_file():
        return {"roles": []}
    with open(_REGISTRY_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _write_text_atomic(path: Path, content: str) -> None:
    """Text atomar schreiben (tmp + os.replace)"""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)


def _write_registry(config: dict) -> None:
    """roles.json atomar schreiben, 2-Leerzeichen-Stil"""
    serialized = json.dumps(config, indent=2, ensure_ascii=False) + "\n"
    _write_text_atomic(_REGISTRY_PATH, serialized)


def _find_entry(config: dict, key: str) -> dict | None:
    return next((r for r in config.get("roles", []) if r.get("key") == key), None)


def _to_detail(entry: dict, role_dir: Path) -> dict:
    """Registry-Eintrag + Dateien zu einem RoleDetail-förmigen Dict"""
    return {
        "key": entry["key"],
        "name": entry.get("name", ""),
        "icon": entry.get("icon"),
        "labels": entry.get("labels", {}),
        "description": entry.get("description", {}),
        "deletable": entry.get("deletable", False),
        "prompt": load_text_file(role_dir / "prompt.md"),
        "context": load_text_file(role_dir / "context.md"),
        "tokenCount": _count_role_tokens(role_dir),
    }


def get_role_detail(key: str) -> dict:
    """Editierbares Rollen-Detail (Metadaten + rohe prompt/context + Token-Zahl)"""
    _validate_key(key)
    config = _read_registry()
    entry = _find_entry(config, key)
    role_dir = _role_dir(key)
    if entry is None or not role_dir.is_dir():
        raise RoleNotFoundError(f"Role '{key}' not found.")
    return _to_detail(entry, role_dir)


def create_role(request: RoleCreateRequest) -> dict:
    """Neue Rolle anlegen: Verzeichnis, beide Dateien, Registry-Eintrag; immer deletable: true"""
    _validate_key(request.key)
    _validate_payload(request)

    config = _read_registry()
    role_dir = _role_dir(request.key)
    if _find_entry(config, request.key) is not None or role_dir.exists():
        raise RoleConflictError(f"Role '{request.key}' already exists.")

    role_dir.mkdir(parents=True, exist_ok=False)
    _write_text_atomic(role_dir / "prompt.md", request.prompt)
    _write_text_atomic(role_dir / "context.md", request.context)

    entry = {
        "key": request.key,
        "name": request.name,
        "icon": request.icon,
        "labels": request.labels,
        "description": request.description,
        "deletable": True,
    }
    config.setdefault("roles", []).append(entry)
    _write_registry(config)

    return _to_detail(entry, role_dir)


def update_role(key: str, payload: RoleWritePayload) -> dict:
    """Dateien + Metadaten aktualisieren; Key und deletable-Flag bleiben unverändert"""
    _validate_key(key)
    _validate_payload(payload)

    config = _read_registry()
    entry = _find_entry(config, key)
    role_dir = _role_dir(key)
    if entry is None or not role_dir.is_dir():
        raise RoleNotFoundError(f"Role '{key}' not found.")

    _write_text_atomic(role_dir / "prompt.md", payload.prompt)
    _write_text_atomic(role_dir / "context.md", payload.context)

    entry["name"] = payload.name
    entry["icon"] = payload.icon
    entry["labels"] = payload.labels
    entry["description"] = payload.description
    _write_registry(config)

    return _to_detail(entry, role_dir)


def delete_role(key: str) -> None:
    """Rolle samt Verzeichnis + Registry-Eintrag löschen, nur bei deletable: true (eingebaute abgelehnt)"""
    _validate_key(key)
    config = _read_registry()
    entry = _find_entry(config, key)
    role_dir = _role_dir(key)
    if entry is None or not role_dir.is_dir():
        raise RoleNotFoundError(f"Role '{key}' not found.")
    if not entry.get("deletable", False):
        raise RoleConflictError(f"Role '{key}' is protected and cannot be deleted.")

    config["roles"] = [r for r in config.get("roles", []) if r.get("key") != key]
    _write_registry(config)
    shutil.rmtree(role_dir)
