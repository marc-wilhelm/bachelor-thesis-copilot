"""Structured-Output-Schema der ChatResponse: OpenAI-Strict-Mode + Modus-Feldkonvention"""

import pytest
from pydantic import ValidationError

from api.models.response import ChatResponse, JsonAdaption, Operation


def _iter_model_schemas(schema: dict):
    # jedes Objekt-Schema mit Properties, $defs eingeschlossen
    stack = [schema, *schema.get("$defs", {}).values()]
    while stack:
        node = stack.pop()
        if not isinstance(node, dict):
            continue
        if node.get("type") == "object" and "properties" in node:
            yield node
        for value in node.values():
            if isinstance(value, dict):
                stack.append(value)
            elif isinstance(value, list):
                stack.extend(v for v in value if isinstance(v, dict))


def test_chat_response_schema_is_openai_strict_compliant():
    schema = ChatResponse.model_json_schema()

    models = list(_iter_model_schemas(schema))
    assert models, "expected at least the ChatResponse object schema"

    for node in models:
        assert node.get("additionalProperties") is False
        assert set(node.get("required", [])) == set(node["properties"].keys())


def test_chat_response_schema_has_no_ref_siblings():
    # Strict-Mode verbietet Geschwister-Keywords neben "$ref" (sonst API-400); statisch statt zur Laufzeit
    schema = ChatResponse.model_json_schema()

    def ref_siblings(node):
        problems = []
        if isinstance(node, dict):
            if "$ref" in node and len(node) > 1:
                problems.append(sorted(k for k in node if k != "$ref"))
            for value in node.values():
                problems += ref_siblings(value)
        elif isinstance(node, list):
            for value in node:
                problems += ref_siblings(value)
        return problems

    assert ref_siblings(schema) == []


def test_chat_response_accepts_exploration_shape():
    # options gefüllt, modifications leer
    response = ChatResponse.model_validate(
        {
            "reasoning_steps": ["Looked at how to gate the family tariff."],
            "answer": "There are two ways to gate the family tariff.",
            "options": [
                {
                    "title": "Hide via hideIf",
                    "description": "Frontend-only, simplest path.",
                    "modifications": [
                        {
                            "path": "HR18.attributes.FAMILY.hideIf",
                            "operation": "UPDATE_NODE",
                            "value": "cv.FAMILY != true",
                        }
                    ],
                }
            ],
            "modifications": [],
        }
    )

    assert response.options[0].modifications[0].path.endswith("hideIf")
    assert response.modifications == []


def test_chat_response_accepts_acceleration_shape():
    # modifications gefüllt, options leer
    response = ChatResponse.model_validate(
        {
            "reasoning_steps": ["Direct label change."],
            "answer": "Renamed the label to Hausrat.",
            "options": [],
            "modifications": [
                {"path": "HR18.label.de", "operation": "UPDATE_NODE", "value": "Hausrat"}
            ],
        }
    )

    assert response.options == []
    assert response.modifications[0].value == "Hausrat"
    assert response.modifications[0].operation is Operation.UPDATE_NODE


def test_json_adaption_requires_operation():
    with pytest.raises(ValidationError):
        JsonAdaption.model_validate({"path": "HR18.label.de", "value": "Hausrat"})


def test_json_adaption_rejects_unknown_operation():
    # nur die drei definierten operations validieren
    with pytest.raises(ValidationError):
        JsonAdaption.model_validate(
            {"path": "HR18.label.de", "operation": "REPLACE", "value": "Hausrat"}
        )


def test_json_adaption_add_node_carries_json_string_value():
    # ADD_NODE hält den neuen Knoten als JSON-String in value
    node = '{"key":"MY_ATTR","name":"My Attribute","orderingNumber":2}'
    adaption = JsonAdaption.model_validate(
        {"path": "HR18.attributes.MY_ATTR", "operation": "ADD_NODE", "value": node}
    )

    assert adaption.operation is Operation.ADD_NODE
    assert adaption.value == node
