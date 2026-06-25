"""Feedback-Validierung und SQLite-Persistenz"""

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.dependencies.feedback_service import get_feedback_service
from api.main import app
from api.models.feedback import FeedbackRequest
from api.services import feedback_store


def _rating_payload(**overrides) -> dict:
    payload = {
        "type": "RATING",
        "completionId": "chatcmpl-abc123",
        "rating": "POSITIVE",
        "comment": None,
        "snapshot": {
            "userMessage": "Rename the label to Hausrat.",
            "assistantAnswer": "Renamed the label to Hausrat.",
            "reasoningSteps": ["Direct label change."],
            "modifications": [{"path": "HR18.label.de", "value": "Hausrat"}],
            "options": [],
        },
        "meta": {
            "role": "formula_expert",
            "interactionMode": "ACCELERATION",
            "language": "de-DE",
        },
    }
    payload.update(overrides)
    return payload


def _problem_payload(**overrides) -> dict:
    payload = _rating_payload(
        type="PROBLEM_REPORT",
        rating=None,
        category="HALLUCINATION",
        comment="The formula references an attribute that does not exist.",
    )
    payload.update(overrides)
    return payload


# --- Validierung ------------------------------------------------------------


def test_rating_requires_rating():
    payload = _rating_payload()
    payload.pop("rating")
    with pytest.raises(ValidationError):
        FeedbackRequest.model_validate(payload)


def test_problem_report_requires_category():
    payload = _problem_payload()
    payload["category"] = None
    with pytest.raises(ValidationError):
        FeedbackRequest.model_validate(payload)


def test_rating_payload_is_valid():
    request = FeedbackRequest.model_validate(_rating_payload())
    assert request.rating.value == "POSITIVE"
    assert request.category is None


def test_problem_payload_is_valid():
    request = FeedbackRequest.model_validate(_problem_payload())
    assert request.category.value == "HALLUCINATION"
    assert request.rating is None


# --- Persistenz -------------------------------------------------------------


def test_insert_assigns_incrementing_ids(tmp_path):
    # Primärschlüssel vergibt SQLite, nicht die Anwendung
    db = tmp_path / "feedback.db"
    feedback_store.init_db(db)

    id1 = feedback_store.insert_feedback(
        FeedbackRequest.model_validate(_rating_payload()), db
    )
    id2 = feedback_store.insert_feedback(
        FeedbackRequest.model_validate(_problem_payload()), db
    )

    assert id2 == id1 + 1


def test_insert_persists_fields(tmp_path):
    db = tmp_path / "feedback.db"
    feedback_store.init_db(db)

    feedback_id = feedback_store.insert_feedback(
        FeedbackRequest.model_validate(_rating_payload()), db
    )

    with sqlite3.connect(db) as conn:
        row = conn.execute(
            "SELECT type, completion_id, rating, category, snapshot_json, role "
            "FROM feedback WHERE id = ?",
            (feedback_id,),
        ).fetchone()

    assert row is not None
    type_, completion_id, rating, category, snapshot_json, role = row
    assert type_ == "RATING"
    assert completion_id == "chatcmpl-abc123"
    assert rating == "POSITIVE"
    assert category is None
    assert role == "formula_expert"
    snapshot = json.loads(snapshot_json)
    assert snapshot["assistantAnswer"] == "Renamed the label to Hausrat."
    assert snapshot["reasoningSteps"] == ["Direct label change."]
    assert snapshot["options"] == []


def test_appends_multiple_rows_per_completion(tmp_path):
    # append-only: wiederholtes Feedback zur selben completion hängt an
    db = tmp_path / "feedback.db"
    feedback_store.init_db(db)

    feedback_store.insert_feedback(
        FeedbackRequest.model_validate(_rating_payload(rating="POSITIVE")), db
    )
    feedback_store.insert_feedback(
        FeedbackRequest.model_validate(_rating_payload(rating="NEGATIVE")), db
    )

    with sqlite3.connect(db) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM feedback WHERE completion_id = ?",
            ("chatcmpl-abc123",),
        ).fetchone()[0]

    assert count == 2


# --- Route ------------------------------------------------------------------


class _FakeFeedbackService:
    # hält die Anfrage fest, liefert feste id; testet die Route ohne echte feedback.db

    def __init__(self):
        self.stored = None

    def store(self, request: FeedbackRequest) -> int:
        self.stored = request
        return 42


def test_endpoint_stores_and_returns_201():
    # gültiges Payload -> an Service delegiert, mit dessen id quittiert
    fake = _FakeFeedbackService()
    app.dependency_overrides[get_feedback_service] = lambda: fake
    try:
        response = TestClient(app).post("/api/feedback", json=_rating_payload())

        assert response.status_code == 201
        body = response.json()
        assert body["id"] == 42
        assert body["status"] == "stored"
        assert fake.stored.completionId == "chatcmpl-abc123"
    finally:
        app.dependency_overrides.clear()


def test_endpoint_rejects_rating_without_rating():
    # 422 vor jeglicher Speicherung
    payload = _rating_payload()
    payload.pop("rating")

    response = TestClient(app).post("/api/feedback", json=payload)

    assert response.status_code == 422
