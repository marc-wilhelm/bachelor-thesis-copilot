from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class InteractionMode(str, Enum):
    # ACCELERATION: direktes Handeln; EXPLORATION: Optionen zeigen vor Festlegung
    ACCELERATION = "ACCELERATION"
    EXPLORATION = "EXPLORATION"


class SelectedSection(BaseModel):
    # selectedArea wird hier nicht validiert, das macht das Java-Backend
    jsonPath: str
    selectedArea: Dict[str, Any]


class ChatMessage(BaseModel):
    role: str
    content: str


class Context(BaseModel):
    selectedSections: List[SelectedSection]
    conversationHistory: List[ChatMessage] = Field(default_factory=list)


class Meta(BaseModel):
    role: Optional[str] = None
    interactionMode: InteractionMode = InteractionMode.ACCELERATION
    # freier String statt Enum -> unbekanntes Locale fällt sanft auf Default zurück
    language: str = "de-DE"

    @field_validator("role")
    @classmethod
    def role_must_be_set(cls, value: Optional[str]) -> str:
        # ohne Guard meldet pydantic nur generisch "Input should be a valid string"
        if value is None or not value.strip():
            raise ValueError(
                "No role selected. Set 'meta.role' to one of the configured roles "
                "before sending a message."
            )
        return value


class ChatRequest(BaseModel):
    message: str
    context: Context
    meta: Meta
