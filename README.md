# Thesis-Copilot

Der Thesis-Copilot ist der Prototyp meiner Bachelorarbeit zu *Context Engineering für
LLM-Assistenzsysteme in domänenspezifischer Enterprise-Software*. Er erweitert die tech11
Business Workbench um einen Chat-Assistenten, mit dem sich Versicherungsprodukte in
natürlicher Sprache konfigurieren lassen. Der Anwender beschreibt eine gewünschte Änderung,
und der Copilot schlägt dazu eine valide, schema-geprüfte Anpassung der Produktkonfiguration vor.

Die Arbeit geht der Frage nach, wie sich ein solcher Assistent allein über geschichteten
Kontext aus System-Prompt, Interaktionsmodus und Experten-Rollen auf eine fachfremde
Konfigurationsaufgabe ausrichten lässt. Dieses Repository enthält dazu das **Backend**
(FastAPI) und das **Evaluations-Harness** aus Kapitel 5. Das Frontend in der Business
Workbench ist tech11-intern und nicht Teil dieser öffentlichen Fassung.

> **Hinweis zur Schwärzung.** An einigen Stellen steht statt des Inhalts der Marker
> _[Aus rechtlichen Gründen entfernt — tech11/TIP-spezifischer Inhalt, nicht öffentlich.]_
> Betroffen sind das Domänenwissen der Rollen ([data/knowledge_base/](data/knowledge_base/))
> und die Musterlösungen des Evaluations-Datensatzes ([evaluation/dataset/](evaluation/dataset/)).
> Aufbau und Mechanik bleiben sichtbar, nur der vertrauliche Inhalt fehlt.
>
> **Diese Fassung ist nicht voll lauffähig.** Durch die Schwärzung ist der Prototyp
> hier kein funktionsfähiges Produkt, sondern ein Anschauungsexemplar. Die
> Chat-Funktionalität (`/chat`) lässt sich nicht nutzen: Sie braucht eigene
> Azure-OpenAI-Zugangsdaten für das Sprachmodell und zusätzlich das entfernte
> Rollen-Domänenwissen. Fehlt eines davon, kommen keine sinnvollen Antworten
> zustande. Ohne angebundenes Sprachmodell lassen sich nur die `roles`- und
> `feedback`-Endpunkte sowie der Code-Aufbau selbst nachvollziehen.

## Architektur

<p align="center"><img src="docs/media/architektur.png" alt="Architektur des Thesis-Copilot" width="850"></p>

Eine Konfigurationsanfrage läuft vom Frontend über die REST-Schnittstelle in den
`ChatService`, der aus System-Prompt, Interaktionsmodus, Rolle und Produktkontext den
Prompt aufbaut. Der `AzureOpenAIClient` ruft das Sprachmodell (Azure OpenAI, GPT-4o) mit
striktem JSON-Schema auf. Die Antwort validiert der Service gegen das `ChatResponse`-Schema
und gibt sie zurück. MLflow protokolliert jeden Aufruf automatisch (Traces, Token-Verbrauch).

Den Anfragefluss im Detail sowie das Request- und Response-Schema beschreibt
[docs/Workflow.md](docs/Workflow.md).

## Context Engineering

<p align="center"><img src="docs/media/kontextschichten.png" alt="Schichtung des Kontexts" width="480"></p>

Der Kontext ist geschichtet. Der **System-Prompt** legt das Grundverhalten fest, der
**Interaktionsmodus** bestimmt die Antwortart (direkt umsetzen oder Optionen vorschlagen),
und die **Experten-Rolle** steuert Fachwissen und Aufgabe bei. Darauf liegt der
anwendungsspezifische Teil aus markiertem **Produktausschnitt** und der **Nutzeranfrage**.

## Repository-Struktur

- **[`src/`](src/)**: FastAPI-Backend des Copiloten
  - **[`api/`](src/api/)**: REST-Endpunkte (`chat`, `feedback`, `roles`), Request-/Response-Schemata, Services
  - **[`copilot/`](src/copilot/)**: Azure-OpenAI-Anbindung und Laden der Rollen-Wissensbasis
  - **[`config.py`](src/config.py)**: zentrale Konfiguration, liest die `.env`
- **[`data/`](data/)**: Wissensbasis und Token-Analyse-Werkzeuge
  - **[`knowledge_base/`](data/knowledge_base/)**: System-Prompt, Interaktionsmodi und Experten-Rollen
  - **[`test_products/`](data/test_products/)**: Beispiel-Produktdaten für die Evaluation
- **[`evaluation/`](evaluation/)**: Evaluations-Harness (Kapitel 5 / FF2)
  - **[`dataset/`](evaluation/dataset/)**: Gold-Datensatz mit 36 Aufgaben
  - **[`harness/`](evaluation/harness/)**: Runner, Pfadauflösung und Datenmodelle
  - **[`judge/`](evaluation/judge/)**: LLM-Bewerter (Claude-Judge) und Übereinstimmungs-Berechnung
  - **[`review/`](evaluation/review/)**: Experten-Bewerter als lokale Review-Webseite
  - **[`visuals/`](evaluation/visuals/)**: Diagramme für die Thesis
  - **[`runs/`](evaluation/runs/)**: versionierte Laufergebnisse (ein Ordner pro Lauf)
- **[`tests/`](tests/)**: Pytest-Suite
- **[`docs/`](docs/)**: Dokumentation, [Workflow.md](docs/Workflow.md) (Anfragefluss + Schemata) und [Evaluation.md](docs/Evaluation.md) (Datensatz, Läufe, Bewertung)

## Einrichtung

Voraussetzungen: Python ≥ 3.13 und [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
uv sync
uv pip install -e .
```

Anschließend `.env.example` nach `.env` kopieren und die Azure-OpenAI-Zugangsdaten eintragen.
Die Abhängigkeitsgrenzen prüft `tach check-external`.

## Ausführen

Backend (FastAPI) aus dem Repo-Root starten:

```bash
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8001 --reload
```

MLflow-Oberfläche zum Ansehen der protokollierten Aufrufe:

```bash
mlflow ui --backend-store-uri sqlite:///mlflow.db
```

Das Evaluations-Harness (Datensatz, Läufe, Bewertung) ist in
[docs/Evaluation.md](docs/Evaluation.md) beschrieben.
