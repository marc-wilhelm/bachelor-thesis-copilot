"""Anfrage-/Antwort-Modelle für Feedback (Daumen-Bewertung oder Problembericht)"""

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, model_validator


class FeedbackType(str, Enum):
    RATING = "RATING"
    PROBLEM_REPORT = "PROBLEM_REPORT"


class Rating(str, Enum):
    POSITIVE = "POSITIVE"
    NEGATIVE = "NEGATIVE"


class ProblemCategory(str, Enum):
    HALLUCINATION = "HALLUCINATION"
    MISSING_KNOWLEDGE = "MISSING_KNOWLEDGE"
    MISUNDERSTOOD_REQUEST = "MISUNDERSTOOD_REQUEST"
    INCORRECT_MODIFICATION = "INCORRECT_MODIFICATION"
    INCOMPLETE = "INCOMPLETE"
    OTHER = "OTHER"


class FeedbackSnapshot(BaseModel):
    """Snapshot des bewerteten Austauschs, da das Backend zustandslos ist und nichts speichert"""

    userMessage: str
    assistantAnswer: str
    reasoningSteps: List[str] = Field(default_factory=list)
    modifications: List[Dict[str, Any]] = Field(default_factory=list)
    options: List[Dict[str, Any]] = Field(default_factory=list)


class FeedbackMeta(BaseModel):
    role: Optional[str] = None
    interactionMode: Optional[str] = None
    language: Optional[str] = None


class FeedbackRequest(BaseModel):
    type: FeedbackType
    completionId: str
    rating: Optional[Rating] = None
    category: Optional[ProblemCategory] = None
    comment: Optional[str] = None
    snapshot: FeedbackSnapshot
    meta: FeedbackMeta

    @model_validator(mode="after")
    def _require_fields_by_type(self) -> "FeedbackRequest":
        # Pflichtfeld hängt vom type ab -> Modell- statt Feld-Validator
        if self.type is FeedbackType.RATING and self.rating is None:
            raise ValueError("rating is required when type is RATING")
        if self.type is FeedbackType.PROBLEM_REPORT and self.category is None:
            raise ValueError("category is required when type is PROBLEM_REPORT")
        return self


class FeedbackResponse(BaseModel):
    id: int
    status: str = "stored"
