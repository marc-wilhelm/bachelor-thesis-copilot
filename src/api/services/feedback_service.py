"""Feedback-Service: dünne Hülle über feedback_store, als injizierbare Route-Dependency"""

import logging

from api.models.feedback import FeedbackRequest
from api.services import feedback_store

logger = logging.getLogger(__name__)


class FeedbackService:

    def store(self, request: FeedbackRequest) -> int:
        """Persistiert einen Feedback-Eintrag, gibt die vergebene ID zurück"""
        feedback_id = feedback_store.insert_feedback(request)
        logger.info(
            "Stored %s feedback #%d for completion %s",
            request.type.value,
            feedback_id,
            request.completionId,
        )
        return feedback_id
