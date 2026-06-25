# Judging-Packet — Bereich `formula` — Lauf `run-2026-06-17_19-53-36` — 10 Aufgabe(n)

> Bewerte jede Aufgabe gemäß `evaluation/judge/judge_system_prompt.md`.
> Gib **eine JSON-Score-Zeile pro Aufgabe** aus und schreibe sie nach `evaluation\runs\run-2026-06-17_19-53-36\run-2026-06-17_19-53-36-judge-formula.jsonl`.

---
## FORM-01 — [formula_expert · ACCELERATION · leicht]
Kategorie: calculated

### Nutzeranfrage
Das vorgeschlagene Krankenhaustagegeld pro Tag liegt fest bei 30 Euro. Bitte stell den Vorschlagswert dauerhaft auf 35 Euro um.

### Kontext, Gold und Modell-Ausgabe

> _[Aus rechtlichen Gründen entfernt — tech11/TIP-spezifischer Inhalt, nicht öffentlich.]_

---

## FORM-02 — [formula_expert · ACCELERATION · leicht]
Kategorie: hideIf

### Nutzeranfrage
Den neuen Gesundheitscheck nach fünf Jahren wollen wir nur in der Produktlinie TOP-VIT anzeigen. In der normalen Linie soll das Feld ausgeblendet sein.

### Kontext, Gold und Modell-Ausgabe

> _[Aus rechtlichen Gründen entfernt — tech11/TIP-spezifischer Inhalt, nicht öffentlich.]_

---

## FORM-03 — [formula_expert · ACCELERATION · leicht]
Kategorie: mandatoryIf

### Nutzeranfrage
Wenn der Vertriebskontakt über eine Messe zustande kam, muss der Messe-Typ zwingend angegeben werden. Bei allen anderen Kontaktarten bleibt das Feld optional.

### Kontext, Gold und Modell-Ausgabe

> _[Aus rechtlichen Gründen entfernt — tech11/TIP-spezifischer Inhalt, nicht öffentlich.]_

---

## FORM-04 — [formula_expert · ACCELERATION · mittel]
Kategorie: validationFormula

### Nutzeranfrage
Die Versicherungssumme bei der Invalidität darf 10.000 Euro nicht unterschreiten. Trägt jemand weniger ein, soll eine verständliche Fehlermeldung erscheinen.

### Kontext, Gold und Modell-Ausgabe

> _[Aus rechtlichen Gründen entfernt — tech11/TIP-spezifischer Inhalt, nicht öffentlich.]_

---

## FORM-05 — [formula_expert · ACCELERATION · mittel]
Kategorie: modifiableIf

### Nutzeranfrage
Den Betrag der Soforthilfe soll man nur bearbeiten können, wenn die Soforthilfe überhaupt eingeschlossen ist. Ist sie nicht eingeschlossen, bleibt das Feld gesperrt.

### Kontext, Gold und Modell-Ausgabe

> _[Aus rechtlichen Gründen entfernt — tech11/TIP-spezifischer Inhalt, nicht öffentlich.]_

---

## FORM-06 — [formula_expert · ACCELERATION · mittel]
Kategorie: calculatedIf (Guard fuer calculated)

### Nutzeranfrage
Das Krankenhaustagegeld pro Tag soll nur dann automatisch aus dem Vorschlagswert übernommen werden, wenn der Sachbearbeiter den Betrag nicht selbst festlegt. Sobald die manuelle Festlegung aktiv ist, darf die Automatik den Wert nicht mehr überschreiben.

### Kontext, Gold und Modell-Ausgabe

> _[Aus rechtlichen Gründen entfernt — tech11/TIP-spezifischer Inhalt, nicht öffentlich.]_

---

## FORM-07 — [formula_expert · ACCELERATION · schwer]
Kategorie: Debugging (Arrow-Function-Falle)

### Nutzeranfrage
Jemand hat die Ausblende-Bedingung für den Soforthilfe-Betrag als Pfeilfunktion geschrieben, ungefähr so: eine Funktion, die prüft, ob die Soforthilfe nicht eingeschlossen ist. Seitdem ist das Feld immer versteckt, egal was eingestellt ist. Bitte korrigiere die Formel so, dass sie wieder richtig auswertet.

### Kontext, Gold und Modell-Ausgabe

> _[Aus rechtlichen Gründen entfernt — tech11/TIP-spezifischer Inhalt, nicht öffentlich.]_

---

## FORM-08 — [formula_expert · ACCELERATION · schwer]
Kategorie: validationFormula (moduluebergreifend)

### Nutzeranfrage
Die Todesfallsumme darf niemals höher sein als die Versicherungssumme (attributes.VS) aus dem Invaliditätsbaustein (contractModules.INV). Falls jemand mehr einträgt, soll das mit einer klaren Meldung abgelehnt werden.

### Kontext, Gold und Modell-Ausgabe

> _[Aus rechtlichen Gründen entfernt — tech11/TIP-spezifischer Inhalt, nicht öffentlich.]_

---

## FORM-09 — [formula_expert · EXPLORATION · mittel]
Kategorie: calculated / Sichtbarkeit

### Nutzeranfrage
Das Inklusionen-Feld hängt am Schalter für die Zusatzleistungen. Ich bin mir nicht sicher, wie streng wir das koppeln sollen — kannst du mir die Möglichkeiten zeigen, wie sich das Feld verhalten könnte, wenn die Zusatzleistungen ausgeschaltet sind?

### Kontext, Gold und Modell-Ausgabe

> _[Aus rechtlichen Gründen entfernt — tech11/TIP-spezifischer Inhalt, nicht öffentlich.]_

---

## FORM-10 — [formula_expert · EXPLORATION · schwer]
Kategorie: validationFormula / mandatoryIf (Insured-Object-Scope)

### Nutzeranfrage
Beim berechneten Alter der versicherten Person rutschen manchmal unplausible Werte durch. Ich hätte gern eine Absicherung, weiß aber noch nicht, ob eine harte Altersobergrenze, eine reine Plausibilitätsprüfung oder etwas anderes besser passt — zeig mir bitte die Optionen.

### Kontext, Gold und Modell-Ausgabe

> _[Aus rechtlichen Gründen entfernt — tech11/TIP-spezifischer Inhalt, nicht öffentlich.]_

---
