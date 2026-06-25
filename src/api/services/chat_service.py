"""Chat-Service: lädt Rollen-Assets, baut Prompt, delegiert mit Structured Output an AzureOpenAIClient"""

import json
import logging

from api.models.request import ChatRequest, InteractionMode
from api.models.response import (
    BackendResponse,
    ChatResponse,
    InputTokensDetails,
    OutputTokensDetails,
)
from api.models.response import Meta as ResponseMeta
from config import INTERACTION_MODE_PROMPTS, SYSTEM_PROMPT
from copilot.azure_openai_client import AzureOpenAIClient, LlmResult
from copilot.role_loader import RoleData, load_role

logger = logging.getLogger(__name__)

# UI-Locale → Sprachname; unbekannt → DEFAULT_LANGUAGE_NAME statt Fehler
LOCALE_TO_LANGUAGE_NAME = {
    "de-DE": "German",
    "en-US": "English",
}
DEFAULT_LANGUAGE_NAME = "German"


class ChatService:

    def __init__(self):
        self.client = AzureOpenAIClient()

    def _resolve_language_name(self, locale: str) -> str:
        return LOCALE_TO_LANGUAGE_NAME.get(locale, DEFAULT_LANGUAGE_NAME)

    def _localized_response_schema(self, language_name: str) -> dict:
        """Antwortsprache in die Feldbeschreibungen injizieren

        Bei Structured Outputs steuern Feldbeschreibungen pro Feld stärker als eine globale
        Prompt-Direktive; sonst fallen Freitextfelder auf die Prompt-Sprache (Englisch) zurück
        """
        schema = ChatResponse.model_json_schema()
        directive = f" Write this in {language_name}."

        for field in ("reasoning_steps", "answer"):
            prop = schema["properties"].get(field)
            if prop is not None:
                prop["description"] = prop.get("description", "").rstrip() + directive

        option = schema.get("$defs", {}).get("ResponseOption")
        if option is not None:
            for field in ("title", "description"):
                prop = option["properties"].get(field)
                if prop is not None:
                    prop["description"] = prop.get("description", "").rstrip() + directive

        return schema

    def _build_system_prompt(
        self,
        role_data: RoleData,
        interaction_mode: InteractionMode,
        language_name: str,
    ) -> str:
        """System-Prompt aus Basis-Prompt, Modus-Block und Rollen-Assets; Sprachdirektive zuletzt, damit sie schwächere Hinweise überschreibt"""
        mode_instruction = INTERACTION_MODE_PROMPTS[interaction_mode.value]
        return (
            f"{SYSTEM_PROMPT}\n\n"
            f"## Interaction Mode\n\n{mode_instruction}\n\n"
            f"{role_data.prompt}\n\n"
            f"## Role Reference\n\n{role_data.context}\n\n"
            f"## Language\n\nWrite every part of your response — the reasoning steps, the "
            f"answer, and any option titles and descriptions — exclusively in {language_name}, "
            f"regardless of the language of these instructions or the user's message."
        )

    def _build_user_message(self, request: ChatRequest) -> str:
        sections_json = json.dumps(
            [s.model_dump() for s in request.context.selectedSections],
            indent=2,
            ensure_ascii=False,
        )

        return (
            f"# Context\n{sections_json}\n\n"
            f"# User Request\n{request.message}"
        )

    def _enforce_mode_contract(
        self, content: ChatResponse, interaction_mode: InteractionMode
    ) -> ChatResponse:
        """modifications/options je Modus exklusiv setzen; das Modell hält den Prompt-Vertrag nicht immer ein, hier deterministisch normalisiert"""
        if interaction_mode is InteractionMode.ACCELERATION:
            content.options = []
        else:
            content.modifications = []
        return content

    async def process_request(self, request: ChatRequest) -> BackendResponse:
        """Chat-Anfrage durch die rollenbasierte LLM-Pipeline; ValueError bei unbekannter Rolle"""
        role_data = load_role(request.meta.role)

        language_name = self._resolve_language_name(request.meta.language)
        system_prompt = self._build_system_prompt(
            role_data, request.meta.interactionMode, language_name
        )
        user_message = self._build_user_message(request)

        conversation_history = [
            {"role": msg.role, "content": msg.content}
            for msg in request.context.conversationHistory
        ]

        logger.info("Sending structured request for role '%s'", role_data.name)
        result: LlmResult[ChatResponse] = self.client.send_message_structured(
            user_message=user_message,
            conversation_history=conversation_history,
            response_schema=ChatResponse,
            response_schema_dict=self._localized_response_schema(language_name),
            system_prompt=system_prompt,
        )

        content = self._enforce_mode_contract(
            result.content, request.meta.interactionMode
        )

        logger.info(
            "Received %d modifications and %d options for role '%s'",
            len(content.modifications),
            len(content.options),
            role_data.name,
        )

        meta = ResponseMeta(
            inputTokensDetails=InputTokensDetails(
                inputTokens=result.prompt_tokens,
                cachedTokens=0,
            ),
            outputTokensDetails=OutputTokensDetails(
                outputTokens=result.completion_tokens,
                reasoningTokens=result.reasoning_tokens,
            ),
            totalTokens=result.total_tokens,
            language=language_name,
            completionId=result.completion_id,
        )
        return BackendResponse(data=content, meta=meta)
