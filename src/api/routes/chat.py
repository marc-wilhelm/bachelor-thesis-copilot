"""Chat-API-Routen, delegiert an ChatService"""

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from api.dependencies.chat_service import get_chat_service
from api.models.request import ChatRequest
from api.models.response import BackendResponse, HealthResponse
from api.services.chat_service import ChatService
from config import (
    AZURE_OPENAI_API_KEY_GERMANY,
    AZURE_OPENAI_CHAT_DEPLOYMENT_NAME,
    AZURE_OPENAI_ENDPOINT_GERMANY,
)

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health_check():
    openai_configured = all([
        AZURE_OPENAI_API_KEY_GERMANY,
        AZURE_OPENAI_ENDPOINT_GERMANY,
        AZURE_OPENAI_CHAT_DEPLOYMENT_NAME,
    ])

    return HealthResponse(
        status="healthy",
        version="0.1.0",
        openai_configured=openai_configured,
    )


@router.post("/chat/message", response_model=BackendResponse)
async def send_chat_message(
    request: ChatRequest,
    chat_service: ChatService = Depends(get_chat_service),
):
    """Chat-Nachricht durch die rollenbasierte LLM-Pipeline; 422 unbekannte Rolle, 500 sonst"""
    try:
        logger.info("Chat request received")

        response = await chat_service.process_request(request)

        logger.info("Chat response with %d modifications", len(response.data.modifications))
        return response

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error processing chat request: %s", e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process chat request: {str(e)}",
        )
