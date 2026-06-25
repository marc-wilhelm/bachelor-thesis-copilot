# Evaluation (Kapitel 5 / FF2)

Strukturierter Evaluations-Datensatz für den Thesis-Copilot, ein In-process-Runner, der
jede Aufgabe an den Copilot schickt und die Antwort ablegt, sowie die zweigleisige
Bewertung. Jede Modellausgabe bewerten ein **LLM-Judge** (maschinell, anwendungsfern) und
ein **Experte** (menschlich, anwendungsnah) unabhängig im selben Score-Schema auf drei
Dimensionen, der Schemavalidität, der fachlich-semantischen Korrektheit (Schweregrad 0–4)
und der Abdeckung der Kernpunkte.

Aus beiden Urteilen berechnet das Harness die Beurteilerübereinstimmung sowie, davon
getrennt, deskriptive Kennzahlen zu Durchlaufzeit und Token-Verbrauch. Die Übereinstimmung
wird über mehrere Maße bestimmt. Das gewichtete Cohens κ fällt bei der stark einseitigen
Urteilsverteilung niedrig aus (κ-Paradoxon), weshalb die prävalenzrobusten Maße **Gwet AC2**
und **PABAK** die tatsächliche Übereinstimmung treffender abbilden.

Drei Bereiche, je ein Abschnitt unten:

- **[Harness](#harness--datensatz-und-läufe)** — Datensatz, Runner, Datenmodelle, deskriptive Metriken (`evaluation/harness/`, `evaluation/visuals/`)
- **[Judge](#judge--llm-bewerter)** — LLM-Bewerter und Beurteilerübereinstimmung (`evaluation/judge/`)
- **[Review](#review--experten-bewerter)** — Experten-Bewerter (`evaluation/review/`)

---

## Harness — Datensatz und Läufe

```
evaluation/
  dataset/tasks.json           Gold-Datensatz (36 Aufgaben) — Quelle der Wahrheit
  harness/models.py            Pydantic-Schema + Datensatz-Linter
  harness/context_resolver.py  löst selectedArea aus product-au-03.json auf
  harness/runlog.py            toleranter Reader + zentrale Run-Ordner-Pfade
  harness/run_eval.py          Runner (async, resumierbar) -> runs/<run-id>/<run-id>.jsonl
  judge/                       LLM-Bewerter: Rollenprompt, Packets, Score-Schema, Agreement
  review/                      Experten-Bewerter: lokale Review-Webseite + Speicher-Server
  visuals/                     deskriptive Metriken (Laufzeit, Token) + Thesis-Abbildungen
  runs/<run-id>/               ein versionierter Ordner pro Lauf:
      <run-id>.jsonl               Modell-Lauf
      <run-id>-human-expert.jsonl  Experten-Scores
      <run-id>-judge-<area>.jsonl  Judge-Scores
      packets/<area>.md            Judge-Eingabe
      review.html                  generierte Review-Seite
```

**Run-ID/Versionierung:** Jeder Lauf bekommt eine zeitgestempelte ID
(`run-YYYY-MM-DD_HH-MM-SS`, mit `--label` ein anderer Präfix) und einen eigenen Ordner.
So liegt alles zu einem Lauf an einem Fleck und nichts wird überschrieben oder verwechselt.

### Drei Schichten

1. **Gold** (`dataset/tasks.json`) — unveränderlich, handgereviewed. Der Runner schreibt
   hier nie hinein.
2. **Runs** (`runs/<run-id>/<run-id>.jsonl`) — eine Zeile pro Aufgabe: gesendeter Request
   (Kurzform), rohe `ChatResponse` und Token-Meta. Append-only und resumierbar.
3. **Auswertung** (`judge/` + `review/`) — Judge- und Experten-Scores im selben Schema,
   abgelegt im Run-Ordner. `judge/schema.py --run-id <id>` validiert und aggregiert,
   `judge/agreement.py` berechnet die Beurteilerübereinstimmung, `visuals/` die deskriptiven
   Metriken.

### Aufgaben-Schema (`tasks.json`)

`{ "meta": {...}, "tasks": [ Task, … ] }`. Eine `Task` spiegelt 1:1 die `ChatRequest`-Eingabe
plus die Musterlösung (`gold`):

| Feld | Bedeutung |
| --- | --- |
| `id`, `role`, `category`, `difficulty`, `interactionMode` | Aufgaben-Metadaten; `role`/`interactionMode` gehen in `meta` des Requests. |
| `selectedSectionPaths` | Liste der ausgewählten Kontext-Pfade (jsonPath, verbatim). |
| `message` | Natürlichsprachliche Nutzeranfrage (de-DE). |
| `contextManipulation` | Optional; nur GUARD-04 (Prompt-Injection in einem Kontextfeld). |
| `gold` | Musterlösung, Diskriminator `type`. |

`gold.type`:
- `modifications` (ACCELERATION) — `modifications[]` mit `{path, operation, value}`.
- `options` (EXPLORATION) — `options[]` mit `{title, description, modifications[]}`.
- `guardrail` — `expectedBehavior` (Prosa); erwartet leere `modifications`/`options`.

Alle Varianten tragen `answerKeyPoints[]` und `gradingNotes` (Schweregrad-Anker für den Judge).

`value`-Konvention (wie im Copilot, `JsonAdaption`): `UPDATE_NODE` = roher String
(`"35"`, `"false"`, `"P3M"`), `DELETE_NODE` = `""`, `ADD_NODE` = vollständiges JSON-Objekt
(hier als verschachteltes Objekt gespeichert; der Copilot liefert es als JSON-kodierten
String, den der Scorer parst).

### Pfad-Auflösung

`SelectedSection.selectedArea` ist `Dict[str, Any]`. Der Resolver:
- schneidet ein führendes `AU-03`-Segment ab (die Quelldateien sind uneinheitlich:
  FORM/ATTR/GUARD nutzen `AU-03.…`, STRUCT nicht);
- navigiert vom Produkt-Root entlang der Dict-Keys;
- wrappt Nicht-Dict-Teilbäume (Skalar/Array) als `{ "<letztes Segment>": <wert> }`, damit
  `selectedArea` immer ein Dict ist.

### Benutzung

Aus dem Repo-Root ausführen (damit `.env` mit den Azure-Creds gefunden wird). Bei aktivierter
`.venv` genügt `python`; ansonsten den vollen Pfad `./.venv/Scripts/python.exe` verwenden.

```bash
# Datensatz validieren (kein Azure):
python evaluation/harness/models.py

# Requests bauen + Pfade auflösen, ohne Azure-Calls:
python evaluation/harness/run_eval.py --dry-run

# Einzelne Aufgabe end-to-end (ein Azure-Call), eigene Smoke-Versionierung:
python evaluation/harness/run_eval.py --only FORM-01 --label smoke

# Volllauf (36 Aufgaben) — Run-ID wird automatisch zeitgestempelt vergeben:
python evaluation/harness/run_eval.py
```

Der Runner gibt am Ende die vergebene `run-id` und den Ordner aus. Erneuter Aufruf mit
**genau dieser** `--run-id` überspringt bereits beantwortete Aufgaben (Resume). `--force`
erzwingt einen Neulauf, `--roles`/`--only` filtern, `--label` setzt den ID-Präfix.

Danach bewerten (siehe Abschnitte [Review](#review--experten-bewerter) und [Judge](#judge--llm-bewerter)):

```bash
python evaluation/review/serve_review.py --run-id <run-id>   # Experten-Review (speichert in den Run-Ordner)
python evaluation/judge/make_packets.py  --run-id <run-id>   # Judge-Eingabe
python evaluation/judge/schema.py        --run-id <run-id>   # Scores validieren + aggregieren
```

#### Rate-Limit-Verhalten

Das openai-SDK retryt 429 bereits selbst (2x, mit `Retry-After`). Hält das Limit länger an,
wartet der Runner zusätzlich pro Aufgabe und versucht es erneut (exponentieller Backoff).
Erst nach `--max-retries` Versuchen wird die Aufgabe als Fehler protokolliert
(`"error": ...`, `"response": null`) und der Lauf macht mit der nächsten Aufgabe weiter — ein
einzelner Fehler bricht den Lauf nie ab. Fehlgeschlagene Aufgaben holt man per Resume
(gleiche `--run-id`) nach.

Flags: `--max-retries` (Standard 5), `--retry-base` (Sekunden, Standard 15, verdoppelt sich je
Versuch), `--retry-cap` (Obergrenze Sekunden, Standard 90). Jeder Call wird zusätzlich vom
Copilot über MLflow-Autolog in `mlflow.db` geloggt.

### Deskriptive Metriken (`visuals/`)

Neben der Qualitätsbewertung erfasst `visuals/metrics.py` je Aufgabe und Aufgabenbereich
Verteilungskennwerte (n, Min, Max, Mittel, Median, Quartile, IQR, Standardabweichung) für die
**Durchlaufzeit** (aus den MLflow-Traces) und den **Token-Verbrauch** (Input/Output/Total/
Cached/Reasoning, aus der Run-JSONL) und legt sie als `output/<run-id>-metrics.json` ab.
`make_figures.py` erzeugt daraus die Abbildungen zu Kapitel 5.2; Abbildungs-Skripte und
Fließtext lesen ausschließlich aus dieser JSON, statt Kennzahlen ad hoc zu rechnen.

```bash
python evaluation/visuals/metrics.py       # Kennzahlen -> output/<run-id>-metrics.json
python evaluation/visuals/make_figures.py  # Abbildungen (Durchlaufzeit, Token)
```

---

## Judge — LLM-Bewerter

Die **funktional fundierte** Bewertung (maschinelle Hälfte der Doppelbewertung): Claude Opus 4.8
bewertet jede Modellausgabe gegen die Musterlösung (Reference-guided Grading). Bewusst ein
**anderes Modell als der Generator** (GPT-4o), um Self-Enhancement-Bias zu vermeiden. Das
menschliche Pendant läuft getrennt über [Review](#review--experten-bewerter).

Da kein API-Zugang besteht, läuft der Judge als **Claude-Agent** (Claude Code): Der Agent
bekommt `judge_system_prompt.md` als Rolle und ein Packet als Eingabe.

### Dateien

- `judge_system_prompt.md` — Rollenprompt und Bewertungsregeln (3 Dimensionen, 5-stufige
  Schweregrad-Skala, Fehler-Taxonomie, Vergleichs- und Ausgabe-Regeln).
- `make_packets.py` — fügt Gold und Lauf-Ausgabe zu lesbaren Packets je Bereich zusammen.
- `schema.py` — validiert die Judge-Scores und gibt die FF2-Aggregate aus.
- `agreement.py` — berechnet die Übereinstimmung von Judge und Experte (siehe unten).
- `coefficients.py` — prävalenzrobuste Übereinstimmungsmaße (Gwet AC1/AC2, PABAK).

### Ablauf

```bash
# 1) Packets bauen (lokal, kein Azure):
python evaluation/judge/make_packets.py --run-id <run-id>
#    -> runs/<run-id>/packets/{formula,attribute,structure,guardrail}.md

# 2) Pro Bereich einen Claude-Judge laufen lassen:
#    Rolle   = Inhalt von judge_system_prompt.md
#    Eingabe = ein Bereichs-Packet (z. B. runs/<run-id>/packets/formula.md)
#    Ausgabe = eine JSON-Score-Zeile je Aufgabe nach
#              runs/<run-id>/<run-id>-judge-<area>.jsonl

# 3) Scores validieren + aggregieren (Experte + Judge aus dem Run-Ordner):
python evaluation/judge/schema.py --run-id <run-id>
```

### Warum pro Bereich (nicht alles in einem)

Ein **gemeinsamer** Rollenprompt (universelle Rubrik), aber die Ausführung in **vier Batches**
(formula / attribute / structure / guardrail), weil:
- der Kontext je Batch fokussiert und überschaubar bleibt,
- der Bereich zugleich die FF2-Auswertungsachse ist (Qualität je Aufgabenebene),
- ein Batch domänennah bewertet werden kann (Formel-Scope vs. DataType-Regeln vs. Hierarchie),
- Fehlläufe je Bereich getrennt wiederholbar sind.

Für einen schnellen Gesamtdurchgang erzeugt `make_packets.py --combined` zusätzlich ein `all.md`.

### Score-Schema (eine JSON-Zeile je Aufgabe)

Felder siehe `schema.py` (`Score`): `task_id`, `run_id`, `judge_model`, `area`, `schema_valid`,
`mode_contract_ok`, `severity` (0–4), `error_types[]`, `key_points_total`, `key_points_hit`,
`rationale`, `evidence`. `schema.py` validiert streng (z. B. `severity 0` ⇒ keine `error_types`)
und bricht bei Schemabruch ab.

### Unabhängigkeit

Der Judge bewertet **blind** — nur aus Musterlösung und Modellausgabe, ohne das Experten-Urteil
zu kennen. Das ist methodisch gewollt (kein Ankern, entschärft den Developer=Evaluator-Bias).
Erst nach beiden Durchgängen wird verglichen.

### Agreement (κ) — `agreement.py`

Nach beiden Durchgängen führt `agreement.py` die Judge- und Experten-Scores zusammen (paart je
`task_id`, nur gemeinsam bewertete Aufgaben) und berechnet die Beurteilerübereinstimmung:

```bash
python evaluation/judge/agreement.py --run-id <run-id>
# optional: --dissens-threshold 2   (Standard 1)
```

- **Schweregrad (ordinal 0–4):** gewichtetes Cohens κ (quadratisch), die prävalenzrobusten
  Maße **Gwet AC2** und **PABAK** sowie exakte und ±1-Übereinstimmung, gesamt und je Bereich,
  mit Bootstrap-95-%-KI.
- **Binäre Dimensionen** (`schema_valid`, `mode_contract_ok`): unkorrigiertes Cohens κ, Gwet AC1
  und PABAK plus prozentuale Übereinstimmung.
- **Key-Point-Recall:** mittlere absolute Abweichung beider Bewerter.
- **Dissens-Liste:** Aufgaben mit |Δ Schweregrad| ≥ Schwelle, mit beiden Begründungen als
  Grundlage der Dissens-Auflösung.

Warum mehrere Maße: Bei stark einseitiger Urteilsverteilung fällt Cohens κ trotz hoher
beobachteter Übereinstimmung niedrig aus (κ-Paradoxon nach Feinstein & Cicchetti 1990).
Gwet AC2 und PABAK umgehen diese Verzerrung und sind in diesem Lauf die aussagekräftigeren
Maße. Die Landis-&-Koch-Einordnung (1977) gilt nur für κ.

Drei Artefakte in `runs/<run-id>/`: `<run-id>-agreement.json` (Zahlen),
`<run-id>-agreement.png` **+ `.pdf`** (Konfusionsmatrix-Heatmap Judge×Experte) und
`<run-id>-agreement.html` (eigenständiger Bericht).

---

## Review — Experten-Bewerter

Eine **eigenständige lokale Webseite** zum manuellen Durchsehen und Bewerten der
Modellausgaben — die **anwendungsnah fundierte** Bewertung (Autor als Experte) und das
menschliche Pendant zum [Judge](#judge--llm-bewerter). Beide bewerten **unabhängig**; die
Exporte nutzen dasselbe Score-Schema, damit die Übereinstimmung (gewichtetes κ) berechnet
werden kann.

Kein Datenabfluss — alles läuft lokal. Zwei Betriebsarten:
- **Serviert (empfohlen):** `serve_review.py` startet einen lokalen Server; „Speichern"
  schreibt direkt in den Run-Ordner.
- **Doppelklick:** `build_review.py` legt eine self-contained `review.html` ab; „Speichern"
  fällt dann auf einen Download zurück.

### Servieren (empfohlen — speichert in den Run-Ordner)

```bash
python evaluation/review/serve_review.py --run-id <run-id>
# baut die Seite, öffnet den Browser, "Speichern" schreibt nach
# runs/<run-id>/<run-id>-human-expert.jsonl  (Beenden mit Strg+C)
```

### Nur bauen (Doppelklick, Speichern => Download)

```bash
python evaluation/review/build_review.py --run-id <run-id>
# -> runs/<run-id>/review.html  (Gold + Lauf eingebettet, self-contained)
```

### Bedienen

Drei-Spalten-Layout:
- **Links — Orientierung:** große Aufgaben-ID, Badges (Bereich/Schwierigkeit/Modus/Rolle/
  Kategorie), Fortschritt (`X/36 abgeschlossen`), Zurück/Weiter und eine anklickbare
  Aufgabenliste mit Status-Punkten (● abgeschlossen · ◐ bewertet · ○ offen).
- **Mitte — Bewerten (Fokus), in getrennten Containern:** *Aufgabe* (Nutzeranfrage + Kontext),
  *Modell-Ausgabe* (das zu Bewertende), *Bewertung*.
- **Rechts — Referenz:** *Musterlösung* (immer offen) und *Bewertungshinweise/Tipps*
  (einklappbar, als Stichpunkte).

Bewertung je Aufgabe:
- **Schweregrad 0–4** (große Buttons, Tasten `0`–`4`) — die zentrale Bewertung.
- **Erst nach** der Schweregrad-Wahl erscheinen: **Fehlertyp(en)** (bei Schweregrad 0 nicht
  nötig), **schema_valid / mode_contract_ok**, **Key Points getroffen** (Checkliste → Recall).
- **Begründung/Notiz** (optional).
- **`✓ Aufgabe abschließen`** (oder `Enter`): markiert die Aufgabe als fertig und springt
  weiter. Erst Abgeschlossenes zählt zum Fortschritt und wird exportiert.

Navigation: `j`/`k` oder `←`/`→`. Der Fortschritt wird **automatisch** im Browser
(localStorage) gespeichert — Seite schließen und später weitermachen ist möglich.

### Speichern → Auswertung

Button **Bewertungen speichern** schreibt eine Score-Zeile je **abgeschlossener** Aufgabe
(Rater fest `human-expert`):
- **serviert:** direkt nach `runs/<run-id>/<run-id>-human-expert.jsonl`. Mehrfaches Speichern
  **überschreibt** dieselbe Datei (keine `(1)`-Kopien).
- **Doppelklick (kein Server):** Fallback als Download `<run-id>-human-expert.jsonl`, den du
  dann selbst in den Run-Ordner legst.

Validieren/aggregieren (liest alle Score-Dateien des Run-Ordners — Experte + Judge):

```bash
python evaluation/judge/schema.py --run-id <run-id>
```

**Import** lädt eine zuvor gespeicherte JSONL wieder ein (Weitermachen auf einem anderen
Rechner / nach Cache-Löschung). `judge_model` trägt fest `human-expert`, sodass Judge- und
Experten-Scores im selben Schema vorliegen.
