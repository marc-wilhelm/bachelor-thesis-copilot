"""Lädt Rollen-Assets (prompt.md, context.md) aus ROLES_DIR; Schreibpfad in role_store.py"""

import json
from dataclasses import dataclass
from pathlib import Path

import tiktoken

from config import ROLES_DIR, load_text_file

_ENCODING = tiktoken.encoding_for_model("gpt-4o")


@dataclass
class RoleData:
    """Geladene Rollen-Assets: Name (= Verzeichnisname), prompt.md, context.md"""

    name: str
    prompt: str
    context: str


def load_role(role_name: str) -> RoleData:
    """prompt.md + context.md laden; ValueError bei fehlendem Verzeichnis"""
    role_dir = ROLES_DIR / role_name

    if not role_dir.is_dir():
        available = list_available_roles()
        raise ValueError(
            f"Role '{role_name}' not found. Available roles: {available}"
        )

    prompt = load_text_file(role_dir / "prompt.md")
    context = load_text_file(role_dir / "context.md")

    return RoleData(
        name=role_name,
        prompt=prompt,
        context=context,
    )


def list_available_roles() -> list[str]:
    """Sortierte Rollen-Verzeichnisnamen unter ROLES_DIR (Hilfsverzeichnisse mit _ ausgenommen)"""
    if not ROLES_DIR.is_dir():
        return []
    return sorted(d.name for d in ROLES_DIR.iterdir() if d.is_dir() and not d.name.startswith("_"))


def _count_role_tokens(role_dir: Path) -> int:
    """Tokens aus prompt.md + context.md zusammenzählen (gpt-4o-Encoding)"""
    total = 0
    for filename in ("prompt.md", "context.md"):
        file = role_dir / filename
        if file.is_file():
            total += len(_ENCODING.encode(file.read_text(encoding="utf-8")))
    return total


def list_configured_roles() -> list[dict]:
    """roles.json-Einträge mit nicht-leerer prompt.md + context.md auf der Platte, je um tokenCount angereichert"""
    roles_config_path = ROLES_DIR / "roles.json"
    if not roles_config_path.is_file():
        return []

    with open(roles_config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    valid_roles = []
    for role in config.get("roles", []):
        key = role.get("key")
        if not key:
            continue
        role_dir = ROLES_DIR / key
        if not role_dir.is_dir():
            continue
        prompt_file = role_dir / "prompt.md"
        context_file = role_dir / "context.md"
        if not prompt_file.is_file() or not prompt_file.read_text(encoding="utf-8").strip():
            continue
        if not context_file.is_file() or not context_file.read_text(encoding="utf-8").strip():
            continue
        valid_roles.append({**role, "tokenCount": _count_role_tokens(role_dir)})

    return valid_roles
