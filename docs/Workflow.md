# Funktionsweise des Thesis-Copilot

Diese Datei beschreibt, wie der Copilot eine Anfrage intern verarbeitet und welche
Schnittstellenschemata Frontend und Backend dabei austauschen. Den Überblick über die
Komponenten gibt das Architekturbild in der [README](../README.md).

## Anfragefluss

<p align="center"><img src="media/architektur.png" alt="Architektur und Anfragefluss" width="850"></p>

1. Das Frontend schickt eine `ChatRequest` an `POST /api/chat/message` — die Nutzeranfrage,
   den ausgewählten Produktausschnitt und die Steuerparameter Rolle, Modus und Sprache.
2. Der `ChatService` lädt die gewählte Rolle und baut daraus den System-Prompt
   (siehe nächster Abschnitt) und die Nutzernachricht mit dem Produktkontext auf.
3. Der `AzureOpenAIClient` ruft das Sprachmodell (Azure OpenAI, GPT-4o) mit striktem
   JSON-Schema auf, sodass die Antwort garantiert dem `ChatResponse`-Schema folgt.
4. Der Service erzwingt den Modus-Vertrag (siehe unten), reichert die Antwort um die
   Token-Verbrauchsdaten an und gibt eine `BackendResponse` zurück.
5. Jeder Aufruf wird über MLflow automatisch protokolliert (Traces, Token).

## Aufbau des System-Prompts

<p align="center"><img src="media/kontextschichten.png" alt="Schichtung des Kontexts" width="480"></p>

`ChatService._build_system_prompt` setzt den Prompt aus vier Schichten zusammen, von
allgemein nach spezifisch:

1. **System-Prompt** (`data/knowledge_base/system_prompt.md`) — das Grundverhalten und die
   Ausgabe-Grammatik (Operationen, JSON-Pfade).
2. **Interaktionsmodus** — `ACCELERATION` setzt direkt um, `EXPLORATION` schlägt Optionen vor.
3. **Experten-Rolle** — Rollen-Prompt und Domänenkontext der gewählten Rolle
   (`data/knowledge_base/roles/<rolle>/`).
4. **Sprachdirektive** — zwingt das Modell, in der angefragten Sprache zu antworten; steht
   zuletzt, damit sie die schwächeren Sprachhinweise davor überschreibt.

Der Produktausschnitt und die Nutzeranfrage selbst gehen nicht in den System-Prompt,
sondern als separate Nutzernachricht an das Modell.

## Anfrageschema (`ChatRequest`)

```json
{
  "message": "<Anfrage in natürlicher Sprache>",
  "context": {
    "selectedSections": [
      { "jsonPath": "<Pfad>", "selectedArea": { } }
    ],
    "conversationHistory": []
  },
  "meta": {
    "role": "<Rollen-Kennung>",
    "interactionMode": "ACCELERATION | EXPLORATION",
    "language": "de-DE"
  }
}
```

| Feld | Bedeutung |
| --- | --- |
| `message` | Die aktuelle Nutzeranfrage. |
| `context.selectedSections` | Vom Nutzer markierte Produktausschnitte; `jsonPath` benennt die Stelle, `selectedArea` trägt den zugehörigen Konfigurationsteilbaum. |
| `context.conversationHistory` | Bisherige Gesprächszüge (optional). |
| `meta.role` | Wählt die Experten-Rolle (z. B. `formula_expert`); fehlt sie, wird die Anfrage mit klarer Meldung abgelehnt. |
| `meta.interactionMode` | Antwortverhalten; Standard `ACCELERATION`. |
| `meta.language` | UI-Sprache des Frontends; bestimmt die Antwortsprache, unbekannte Werte fallen auf Deutsch zurück. |

## Antwortschema (`BackendResponse`)

```json
{
  "data": {
    "reasoning_steps": ["<Begründungsschritt>"],
    "answer": "<Antworttext>",
    "options": [
      {
        "title": "<Titel>",
        "description": "<Beschreibung>",
        "modifications": [
          { "path": "<Pfad>", "operation": "ADD_NODE | UPDATE_NODE | DELETE_NODE", "value": "<Wert>" }
        ]
      }
    ],
    "modifications": [
      { "path": "<Pfad>", "operation": "ADD_NODE | UPDATE_NODE | DELETE_NODE", "value": "<Wert>" }
    ]
  },
  "meta": {
    "inputTokensDetails": { "inputTokens": 0, "cachedTokens": 0 },
    "outputTokensDetails": { "outputTokens": 0, "reasoningTokens": 0 },
    "totalTokens": 0,
    "language": "German",
    "completionId": "<id>"
  }
}
```

| Feld | Bedeutung |
| --- | --- |
| `data.reasoning_steps` | Nachvollziehbare Zwischenschritte bis zur Antwort. |
| `data.answer` | Antworttext, der die vorgeschlagene Änderung erklärt. |
| `data.modifications` | Direkte Änderungsvorschläge — im `ACCELERATION`-Modus gefüllt. |
| `data.options` | Alternativen mit je eigenen Modifikationen — im `EXPLORATION`-Modus gefüllt. |
| `meta` | Token-Verbrauch, Antwortsprache und die `completionId`, auf die sich späteres Feedback bezieht. |

**Modus-Vertrag.** Pro Modus ist nur eines der beiden Felder gefüllt. `ACCELERATION` liefert
`modifications` und lässt `options` leer, `EXPLORATION` umgekehrt. Da sich das Modell nicht
immer daran hält, stellt `ChatService._enforce_mode_contract` das deterministisch sicher.

**Operationen.** Jede Modifikation trägt einen `operation`-Typ, der festlegt, wie `value` an
`path` angewendet wird:

| Operation | `value` | Wirkung |
| --- | --- | --- |
| `ADD_NODE` | vollständiger Knoten als JSON-Objekt-String | fügt einen neuen Teilbaum ein |
| `UPDATE_NODE` | roher Skalar (Zahl, Text, Formel) | ändert ein bestehendes Blatt |
| `DELETE_NODE` | leerer String | entfernt den Knoten an `path` |

Ein vollständig befülltes Anfrage-Antwort-Paar zeigt der Anhang der Thesis
(Demonstrationsbeispiele zu Abschnitt 4.3).
