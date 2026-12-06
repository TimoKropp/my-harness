# Run-Übersicht

Eine Zeile pro Lauf, neueste oben. Erzeugt von `scripts/record_run.py` aus `runs/runs.csv` – nicht von Hand bearbeiten.

> **Vergleichbarkeit:** Läufe sind nur auf gemeinsamen Tasks vergleichbar. Der Mean Score ist der Mittelwert über die Tasks *des jeweiligen Laufs*; vergleiche bei unterschiedlicher Task-Auswahl die Scores pro Task (`runs.csv` bzw. `meta.json`).

`n/a` = von keiner Quelle erfasst (nicht geschätzt). Bei Reasoning-Effort, Max-Output-Tokens und Max-Turns heißt `n/a`: beim Eintragen war die Umgebungsvariable nicht gesetzt (eval/run.py speichert diese Werte nicht; ohne Variable gilt der Default in `serve.py`).

| Run-ID | Datum | Harness-Basis | Harness-Commit | Modell | Parameter | Tasks | Mean Score | Score pro Task | Laufzeit | Kosten | Notiz |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-06_hermes_baseline | 2026-12-06 | hermes | `n/a` | google-cloud/gemini-3.8-flash | effort=n/a, max_out=n/a, max_turns=n/a, budget=21600 s, attempts=1 | 1 (1 gemessen) | 0.101587 | [meta.json](2026-12-06_hermes_baseline/meta.json) | 1371 s | n/a | Teilmenge: 1/29 Dev-Tasks (wind-diaphragm-shear). Teilmenge: 1/29 Dev-Tasks (wind-diaphragm-shear). Hermes-Agent-Wrapper (PLE-Sample hermes-opus) mit budget-Plugin ($2.3/$2.7, 50/60 min); kein Limit erreicht (Ende nach 1365 s, 107 Modellaufrufe). Listenpreis-Kosten $1.74 aus dem Plugin-Ledger, daher nicht in cost_usd. |
| 2026-12-04_plan-verify | 2026-12-04 | plan-verify | `c06454b` | google-cloud/gemini-3.8-flash | effort=n/a, max_out=n/a, max_turns=n/a, budget=21600 s, attempts=1 | 1 (1 gemessen) | 0.136508 | [meta.json](2026-12-04_plan-verify/meta.json) | 5422 s | n/a | Teilmenge: 1/29 Dev-Tasks (wind-diaphragm-shear). plan-verify vs. Baseline, gleicher Task. Kosten ~$5.51 nur Schätzung aus Listenpreisen, daher n/a. |
| 2026-12-04_minimal_baseline | 2026-12-04 | minimal | `aae5107` | google-cloud/gemini-3.8-flash | effort=n/a, max_out=n/a, max_turns=n/a, budget=21600 s, attempts=1 | 1 (1 gemessen) | 0.179365 | [meta.json](2026-12-04_minimal_baseline/meta.json) | 2807 s | n/a | Teilmenge: 1/29 Dev-Tasks (wind-diaphragm-shear). Fehlversuch minimal-20261204-092321 (Vertex-Billing-403, unmeasured) nicht gewertet. Kosten ~$3.04 nur Schätzung aus Listenpreisen, daher n/a. |
