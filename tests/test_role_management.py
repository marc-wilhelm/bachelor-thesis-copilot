"""Rollen-Endpoints (create / read / update / delete), gegen ein temporäres roles-Verzeichnis"""

import json

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.services import role_store

client = TestClient(app)


def _seed_role(roles_dir, key="seed_role", deletable=False):
    # Rollenverzeichnis mit prompt.md + context.md anlegen, Registry-Eintrag liefern
    role_dir = roles_dir / key
    role_dir.mkdir(parents=True)
    (role_dir / "prompt.md").write_text("## Role\nSeed prompt", encoding="utf-8")
    (role_dir / "context.md").write_text("## Context\nSeed context", encoding="utf-8")
    return {
        "key": key,
        "name": "Seed Role",
        "icon": "circle",
        "labels": {"de-DE": "Saat-Rolle", "en-US": "Seed Role"},
        "description": {"de-DE": "Saat", "en-US": "Seed"},
        "deletable": deletable,
    }


@pytest.fixture
def roles_dir(tmp_path, monkeypatch):
    # Role-Store auf temporäres Verzeichnis mit einer geschützten Rolle umbiegen
    roles_path = tmp_path / "roles"
    roles_path.mkdir()
    entry = _seed_role(roles_path)
    (roles_path / "roles.json").write_text(
        json.dumps({"roles": [entry]}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(role_store, "ROLES_DIR", roles_path)
    monkeypatch.setattr(role_store, "_REGISTRY_PATH", roles_path / "roles.json")
    return roles_path


def _create_payload(**overrides) -> dict:
    payload = {
        "key": "claims_expert",
        "name": "Claims Expert",
        "icon": "file-invoice",
        "labels": {"de-DE": "Schaden Experte", "en-US": "Claims Expert"},
        "description": {"de-DE": "Schaden", "en-US": "Claims"},
        "prompt": "## Role\nYou are a claims expert.",
        "context": "## Context\nClaims domain knowledge.",
    }
    payload.update(overrides)
    return payload


def test_create_role_then_get(roles_dir):
    res = client.post("/api/roles", json=_create_payload())
    assert res.status_code == 201
    body = res.json()
    assert body["key"] == "claims_expert"
    assert body["deletable"] is True
    assert body["tokenCount"] > 0

    got = client.get("/api/roles/claims_expert")
    assert got.status_code == 200
    assert got.json()["prompt"].startswith("## Role")
    assert got.json()["name"] == "Claims Expert"
    # Dateien tatsächlich auf der Platte
    assert (roles_dir / "claims_expert" / "context.md").is_file()


def test_create_duplicate_key_conflicts(roles_dir):
    assert client.post("/api/roles", json=_create_payload()).status_code == 201
    again = client.post("/api/roles", json=_create_payload())
    assert again.status_code == 409


def test_create_invalid_key_unprocessable(roles_dir):
    res = client.post("/api/roles", json=_create_payload(key="../evil"))
    assert res.status_code == 422


def test_create_missing_name_unprocessable(roles_dir):
    res = client.post("/api/roles", json=_create_payload(name="   "))
    assert res.status_code == 422


def test_update_role(roles_dir):
    client.post("/api/roles", json=_create_payload())
    res = client.put(
        "/api/roles/claims_expert",
        json={
            "name": "Claims 2",
            "icon": "vial",
            "labels": {"de-DE": "Schaden 2", "en-US": "Claims 2"},
            "description": {"de-DE": "x", "en-US": "x"},
            "prompt": "## Role\nUpdated prompt",
            "context": "## Context\nUpdated context",
        },
    )
    assert res.status_code == 200
    assert res.json()["prompt"].splitlines()[1] == "Updated prompt"
    assert res.json()["icon"] == "vial"
    assert res.json()["name"] == "Claims 2"


def test_update_unknown_role_not_found(roles_dir):
    res = client.put(
        "/api/roles/ghost",
        json={
            "name": "x",
            "labels": {"de-DE": "x", "en-US": "x"},
            "description": {"de-DE": "x", "en-US": "x"},
            "prompt": "p",
            "context": "c",
        },
    )
    assert res.status_code == 404


def test_delete_created_role(roles_dir):
    client.post("/api/roles", json=_create_payload())
    assert client.delete("/api/roles/claims_expert").status_code == 204
    assert client.get("/api/roles/claims_expert").status_code == 404
    assert not (roles_dir / "claims_expert").exists()


def test_delete_protected_role_conflicts(roles_dir):
    res = client.delete("/api/roles/seed_role")
    assert res.status_code == 409
    # noch vorhanden
    assert (roles_dir / "seed_role").is_dir()


def test_get_unknown_role_not_found(roles_dir):
    assert client.get("/api/roles/ghost").status_code == 404
