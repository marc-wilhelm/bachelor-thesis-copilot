from api.services.chat_service import ChatService


def get_chat_service() -> ChatService:
    """FastAPI-Dependency, pro Anfrage ein frischer ChatService"""
    return ChatService()
