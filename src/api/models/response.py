"""Antwort-Modelle des Backends

Operation/JsonAdaption/ResponseOption/ChatResponse + ihre Field-Texte sind das an das LLM
gesendete Structured-Output-Schema -> englisch und unverändert lassen (Verhaltensänderung)
"""

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class Operation(str, Enum):
    """The operation a single JSON modification performs on the product model.

    The operation tells the frontend how to apply ``value`` at ``path``:

    - ``ADD_NODE``: insert a new subtree (e.g. a new attribute). ``value`` is the
      complete node encoded as a JSON object string and is parsed before insertion.
    - ``UPDATE_NODE``: change an existing scalar leaf (e.g. a label, number, or
      formula). ``value`` is the raw scalar and is assigned as-is.
    - ``DELETE_NODE``: remove the node at ``path``. ``value`` is ignored (empty string).
    """

    ADD_NODE = "ADD_NODE"
    UPDATE_NODE = "UPDATE_NODE"
    DELETE_NODE = "DELETE_NODE"


class JsonAdaption(BaseModel):
    """A single proposed JSON modification.

    Args:
        path: The full dot-notation JSON path of the field to modify.
        operation: What this modification does to the node at ``path`` (see Operation).
        value: The new value as a plain string; its meaning depends on ``operation``.
               For ADD_NODE the complete node as a JSON-encoded object string; for
               UPDATE_NODE the raw scalar (no surrounding quotes, no JSON-escaping —
               formulas as the raw expression, e.g. 'container.FAMILY_TARIFF != true');
               for DELETE_NODE an empty string.
    """

    model_config = ConfigDict(extra="forbid")

    path: str = Field(..., description="The full dot-notation JSON path of the field to modify.")
    # keine Field-description: Enum-Feld rendert als JSON-Schema-"$ref", OpenAIs strict-Modus
    # verbietet Geschwister-Keys ("description") neben "$ref" -> Semantik im Operation-Docstring
    operation: Operation
    value: str = Field(
        ...,
        description=(
            "The new value as a plain string. For UPDATE_NODE provide the raw scalar without "
            "surrounding quotes or JSON-escaping (formulas as the raw expression, e.g. "
            "'container.FAMILY_TARIFF != true'). For ADD_NODE provide the complete node as a "
            "JSON-encoded object string. For DELETE_NODE provide an empty string."
        ),
    )


class InputTokensDetails(BaseModel):
    inputTokens: int
    cachedTokens: int


class OutputTokensDetails(BaseModel):
    outputTokens: int
    reasoningTokens: int


class Meta(BaseModel):
    # completionId: OpenAI-Response-ID, vom Frontend mit dem Feedback zurückgeschickt
    inputTokensDetails: InputTokensDetails
    outputTokensDetails: OutputTokensDetails
    totalTokens: int
    language: str
    completionId: str


class ResponseOption(BaseModel):
    """One alternative the assistant offers in exploration mode.

    Each option is a self-contained proposal: a short title, a domain-level
    explanation of its trade-offs, and the concrete JSON modifications that
    would realize it if the user picks this option.

    Args:
        title: Short label naming the alternative.
        description: Domain-level explanation of what this option does and its
                     trade-offs, so the user can choose with confidence.
        modifications: The JSON path/value modifications that realize this option.
    """

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., description="Short label naming the alternative.")
    description: str = Field(
        ...,
        description="Domain-level explanation of this option and its trade-offs so the user can choose with confidence.",
    )
    modifications: list[JsonAdaption] = Field(
        ...,
        description="The JSON path/value modifications that realize this option if the user selects it.",
    )


class ChatResponse(BaseModel):
    """Structured LLM response returned to the backend.

    This model is also used as the OpenAI structured output schema, so all
    fields are required and extra properties are forbidden (strict mode).
    Which fields carry content depends on the interaction mode: acceleration
    fills ``modifications`` directly and leaves ``options`` empty, while
    exploration fills ``options`` (each with its own modifications) and leaves
    the top-level ``modifications`` empty.

    Args:
        reasoning_steps: The reasoning steps leading to the final conclusion.
        answer: The final answer explaining what was done and why.
        options: Alternatives offered in exploration mode, each with its own modifications.
        modifications: Directly proposed JSON path/value modifications (acceleration mode).
    """

    model_config = ConfigDict(extra="forbid")

    reasoning_steps: list[str] = Field(
        ..., description="The reasoning steps leading to the final conclusion."
    )
    answer: str = Field(
        ...,
        description="The final answer in natural language. Explain what you changed and why. The expected level of detail is governed by the interaction-mode section of the system prompt.",
    )
    options: list[ResponseOption] = Field(
        ...,
        description="Alternatives offered to the user in exploration mode, each carrying its own modifications. Leave this empty in acceleration mode.",
    )
    modifications: list[JsonAdaption] = Field(
        ...,
        description="Directly proposed JSON path/value modifications. Fill this in acceleration mode; leave it empty in exploration mode, where modifications belong to the individual options.",
    )


class BackendResponse(BaseModel):
    data: ChatResponse
    meta: Meta


class HealthResponse(BaseModel):
    status: str
    version: str
    openai_configured: bool
