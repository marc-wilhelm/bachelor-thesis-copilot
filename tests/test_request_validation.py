"""ChatRequest-meta-Validierung, v.a. fehlende Rolle.

Frontend sendet meta.role = null ohne Rollenwahl; Endpoint soll zur Validierungszeit mit
expliziter Meldung abweisen statt mit generischem "Input should be a valid string".
"""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.main import app
from api.models.request import ChatRequest, InteractionMode

client = TestClient(app)


def _payload(role):
    return {
        "message": "hi",
        "context": {"selectedSections": [], "conversationHistory": []},
        "meta": {"role": role, "interactionMode": "EXPLORATION"},
    }


def test_endpoint_rejects_null_role_with_explicit_message():
    response = client.post("/api/chat/message", json=_payload(None))

    assert response.status_code == 422
    assert "No role selected" in response.text


def test_meta_rejects_blank_role():
    # Whitespace-Rolle wird bei Modell-Validierung abgewiesen
    with pytest.raises(ValidationError) as exc:
        ChatRequest.model_validate(_payload("   "))

    assert "No role selected" in str(exc.value)


def test_meta_accepts_valid_role_and_defaults_mode():
    # gültige Rolle validiert; weggelassener Modus -> Default
    request = ChatRequest.model_validate(
        {
            "message": "hi",
            "context": {"selectedSections": []},
            "meta": {"role": "formula_expert"},
        }
    )

    assert request.meta.role == "formula_expert"
    assert request.meta.interactionMode == InteractionMode.ACCELERATION
