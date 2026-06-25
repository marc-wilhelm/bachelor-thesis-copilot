from api.models.request import InteractionMode
from api.models.response import ChatResponse
from api.services.chat_service import (
    DEFAULT_LANGUAGE_NAME,
    ChatService,
)
from config import INTERACTION_MODE_PROMPTS
from copilot.role_loader import RoleData


def _service_without_client() -> ChatService:
    # __init__ umgehen: Konstruktor braucht echte Azure-Credentials, fürs Prompt-Testen irrelevant
    return ChatService.__new__(ChatService)


def _both_filled_response() -> ChatResponse:
    # kontraktverletzende Form (options UND top-level modifications), wie das Modell sie manchmal liefert
    return ChatResponse.model_validate(
        {
            "reasoning_steps": ["step"],
            "answer": "answer",
            "options": [
                {
                    "title": "Option A",
                    "description": "Trade-offs of A.",
                    "modifications": [
                        {"path": "HR18.a", "operation": "UPDATE_NODE", "value": "1"}
                    ],
                }
            ],
            "modifications": [
                {"path": "HR18.b", "operation": "UPDATE_NODE", "value": "2"}
            ],
        }
    )


def test_build_system_prompt_embeds_selected_mode():
    # nur gewählter Modus eingebettet, anderer nicht
    service = _service_without_client()
    role = RoleData(name="empty_role", prompt="ROLE_PROMPT", context="ROLE_CONTEXT")

    prompt = service._build_system_prompt(role, InteractionMode.EXPLORATION, "German")

    assert "## Interaction Mode" in prompt
    assert INTERACTION_MODE_PROMPTS["EXPLORATION"] in prompt
    assert INTERACTION_MODE_PROMPTS["ACCELERATION"] not in prompt
    assert "ROLE_PROMPT" in prompt
    assert "ROLE_CONTEXT" in prompt


def test_build_system_prompt_acceleration_embeds_acceleration_instruction():
    service = _service_without_client()
    role = RoleData(name="empty_role", prompt="ROLE_PROMPT", context="ROLE_CONTEXT")

    prompt = service._build_system_prompt(role, InteractionMode.ACCELERATION, "German")

    assert INTERACTION_MODE_PROMPTS["ACCELERATION"] in prompt
    assert INTERACTION_MODE_PROMPTS["EXPLORATION"] not in prompt


def test_build_system_prompt_embeds_language_directive():
    # harte Sprachvorgabe wird zuletzt angehängt
    service = _service_without_client()
    role = RoleData(name="empty_role", prompt="ROLE_PROMPT", context="ROLE_CONTEXT")

    prompt = service._build_system_prompt(role, InteractionMode.ACCELERATION, "German")

    assert "## Language" in prompt
    assert "exclusively in German" in prompt
    # erfasst auch reasoning steps, nicht nur finale Antwort
    assert "reasoning steps" in prompt
    # letzte, übersteuernde Anweisung
    assert prompt.rstrip().endswith("the user's message.")


def test_localized_response_schema_injects_language_into_field_descriptions():
    # Sprache an Freitext-Feldbeschreibungen angehängt, inkl. reasoning
    service = _service_without_client()

    schema = service._localized_response_schema("German")

    assert schema["properties"]["reasoning_steps"]["description"].endswith(
        "Write this in German."
    )
    assert schema["properties"]["answer"]["description"].endswith("Write this in German.")
    option = schema["$defs"]["ResponseOption"]["properties"]
    assert option["title"]["description"].endswith("Write this in German.")
    assert option["description"]["description"].endswith("Write this in German.")


def test_localized_response_schema_stays_strict_compliant():
    # Beschreibungen einfügen darf Strict-Mode nicht brechen (keine Extras, alles required)
    service = _service_without_client()

    schema = service._localized_response_schema("German")

    stack = [schema, *schema.get("$defs", {}).values()]
    objects = [n for n in stack if n.get("type") == "object" and "properties" in n]
    assert objects
    for node in objects:
        assert node.get("additionalProperties") is False
        assert set(node.get("required", [])) == set(node["properties"].keys())


def test_resolve_language_name_maps_known_locale():
    service = _service_without_client()

    assert service._resolve_language_name("de-DE") == "German"
    assert service._resolve_language_name("en-US") == "English"


def test_resolve_language_name_falls_back_for_unknown_locale():
    # unbekanntes Locale -> Standardsprache statt Fehler
    service = _service_without_client()

    assert service._resolve_language_name("fr-FR") == DEFAULT_LANGUAGE_NAME


def test_enforce_mode_contract_acceleration_clears_options():
    # acceleration behält top-level modifications, leert options
    service = _service_without_client()

    content = service._enforce_mode_contract(
        _both_filled_response(), InteractionMode.ACCELERATION
    )

    assert content.options == []
    assert content.modifications[0].path == "HR18.b"


def test_enforce_mode_contract_exploration_clears_modifications():
    # exploration behält options (mit eigenen modifications), leert top-level modifications
    service = _service_without_client()

    content = service._enforce_mode_contract(
        _both_filled_response(), InteractionMode.EXPLORATION
    )

    assert content.modifications == []
    assert content.options[0].modifications[0].path == "HR18.a"
