from api.services.feedback_service import FeedbackService


def get_feedback_service() -> FeedbackService:
    """FastAPI-Dependency, pro Anfrage ein frischer FeedbackService"""
    return FeedbackService()
