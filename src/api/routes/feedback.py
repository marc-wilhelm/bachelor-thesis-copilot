"""Feedback-API-Route, speichert Nutzer-Feedback je Completion-ID"""

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from api.dependencies.feedback_service import get_feedback_service
from api.models.feedback import FeedbackRequest, FeedbackResponse
from api.services.feedback_service import FeedbackService

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post(
    "/feedback",
    response_model=FeedbackResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_feedback(
    request: FeedbackRequest,
    feedback_service: FeedbackService = Depends(get_feedback_service),
):
    """Speichert Nutzer-Feedback; 422 Validierung, 500 sonst"""
    # bewusst synchron: FastAPI lagert den blockierenden SQLite-Write in den Threadpool aus
    try:
        logger.info("Feedback request received (%s)", request.type.value)
        feedback_id = feedback_service.store(request)
        return FeedbackResponse(id=feedback_id)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error processing feedback request: %s", e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process feedback request: {str(e)}",
        )
