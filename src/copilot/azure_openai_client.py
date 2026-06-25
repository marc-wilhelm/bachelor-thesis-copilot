"""Azure-OpenAI-Client; liefert über send_message_structured schema-validiertes JSON"""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Generic, List, Optional, Type, TypeVar

import mlflow
from openai import AzureOpenAI
from pydantic import BaseModel

from config import (
    AZURE_API_VERSION,
    AZURE_OPENAI_API_KEY_GERMANY,
    AZURE_OPENAI_CHAT_DEPLOYMENT_NAME,
    AZURE_OPENAI_ENDPOINT_GERMANY,
    SYSTEM_PROMPT,
)

_PROJECT_ROOT = Path(__file__).parent.parent.parent
_MLFLOW_DB = _PROJECT_ROOT / "mlflow.db"

mlflow.openai.autolog()
mlflow.set_tracking_uri(f"sqlite:///{_MLFLOW_DB}")
mlflow.set_experiment("thesis-copilot")

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


@dataclass
class LlmResult(Generic[T]):
    """Geparste LLM-Antwort + Token-Verbrauch

    completion_id (chatcmpl-...) geht ans Frontend, damit Feedback diese Nachricht referenzieren kann
    reasoning_tokens = 0, falls das Modell sie nicht ausweist
    """

    content: T
    completion_id: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    reasoning_tokens: int


class AzureOpenAIClient:
    """Azure-OpenAI-Client mit Structured Output über json_schema-Response-Format"""

    def __init__(self):
        self.client = AzureOpenAI(
            api_key=AZURE_OPENAI_API_KEY_GERMANY,
            azure_endpoint=AZURE_OPENAI_ENDPOINT_GERMANY,
            api_version=AZURE_API_VERSION,
        )
        self.deployment_name = AZURE_OPENAI_CHAT_DEPLOYMENT_NAME

    def send_message_structured(
        self,
        user_message: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        response_schema: Optional[Type[T]] = None,
        system_prompt: str = SYSTEM_PROMPT,
        response_schema_dict: Optional[dict] = None,
    ) -> "LlmResult[T]":
        """Nachricht senden, schema-validierte Antwort zurückgeben

        response_schema_dict erlaubt ein abgewandeltes Schema (z. B. injizierte Sprache)
        ohne Änderung der zur Validierung genutzten Pydantic-Klasse
        """
        if response_schema is None:
            raise ValueError("response_schema is required for structured outputs")

        try:
            messages = [{"role": "system", "content": system_prompt}]

            if conversation_history:
                messages.extend(conversation_history)

            messages.append({"role": "user", "content": user_message})

            schema = (
                response_schema_dict
                if response_schema_dict is not None
                else response_schema.model_json_schema()
            )
            response = self.client.chat.completions.create(
                model=self.deployment_name,
                messages=messages,
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": response_schema.__name__,
                        "schema": schema,
                        "strict": True,
                    },
                },
            )

            logger.info(
                "Token usage: prompt=%d, completion=%d, total=%d",
                response.usage.prompt_tokens,
                response.usage.completion_tokens,
                response.usage.total_tokens,
            )

            response_text = response.choices[0].message.content
            reasoning_tokens = (
                getattr(
                    getattr(response.usage, "completion_tokens_details", None),
                    "reasoning_tokens",
                    0,
                )
                or 0
            )
            return LlmResult(
                content=response_schema.model_validate_json(response_text),
                completion_id=response.id,
                prompt_tokens=response.usage.prompt_tokens,
                completion_tokens=response.usage.completion_tokens,
                total_tokens=response.usage.total_tokens,
                reasoning_tokens=reasoning_tokens,
            )

        except Exception as e:
            raise Exception(f"Structured output request to Azure OpenAI failed: {str(e)}")

