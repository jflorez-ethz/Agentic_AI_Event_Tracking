# Pilote (lot 3) : rapport technique — FAUX CLIENT, aucun envoi

Écrit le 2026-12-03T17:29:43. Modèle gemini-3.6-flash, tarifs 2026, plafond 1.0 $, maximum garanti 1.1318 $, dépense réelle 0.3003 $.

Les résultats du pilote ne sont pas une preuve (ARCHITECTURE.md 15.1). On corrige les bugs ; on ne change ni la question ni les seuils (11.3).

## Problèmes techniques

- G509: 3 answers outside the schema (kept in the report)
- G509: 3 windows not judged (degraded 0 s)
- G299: 6 answers outside the schema (kept in the report)
- G299: 14 windows not judged (degraded 8 s)
- Rest_FallOnFloor: 1 windows not judged (degraded 0 s)
- Fight_OneManDown: 1 windows not judged (degraded 0 s)
- latency: 8.3% of valid answers over 15 s; limit becomes 16 s (p99, capped at 30 s); staleness and degraded thresholds move by the same number of seconds (ARCHITECTURE.md 11.3)

## Délais (réponses valides)

médiane 6.602 s, p95 16.0 s, p99 16.0 s, maximum 16.0 s ; 12 au-delà de 15 s (8.3%). Règle 11.3 : limit becomes 16 s (p99, capped at 30 s); staleness and degraded thresholds move by the same number of seconds (ARCHITECTURE.md 11.3).

## Par source

| Source | Appels | Tentatives | Hors schéma | > 15 s | Non jugées | Incidents | Doublons | Coût $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| G509 | 21 | 23 | 3 | 2 | 3 | 7 | 0 | 0.04485 |
| G299 | 112 | 112 | 6 | 8 | 14 | 10 | 0 | 0.2184 |
| Rest_FallOnFloor | 5 | 5 | 0 | 1 | 1 | 0 | 0 | 0.00975 |
| Rest_SlumpOnFloor | 4 | 4 | 0 | 0 | 0 | 0 | 0 | 0.0078 |
| Rest_WiggleOnFloor | 6 | 6 | 0 | 0 | 0 | 0 | 0 | 0.0117 |
| Fight_OneManDown | 4 | 4 | 0 | 1 | 1 | 0 | 0 | 0.0078 |

## Planches à vérifier à l'œil (tirage de 20)

- `data/gemini_batches/pilot/G299/02763d676f64918a.jpg`
- `data/gemini_batches/pilot/G299/085bc61f11b8b1ac.jpg`
- `data/gemini_batches/pilot/G299/2c59005a2764b3d9.jpg`
- `data/gemini_batches/pilot/G299/2ed13ba0b9e311d6.jpg`
- `data/gemini_batches/pilot/G299/3d81f20c419a9773.jpg`
- `data/gemini_batches/pilot/G299/45be9f005842cd66.jpg`
- `data/gemini_batches/pilot/G299/62e5680e155784c7.jpg`
- `data/gemini_batches/pilot/G299/7bc1fc3b1aa32011.jpg`
- `data/gemini_batches/pilot/G299/95204cc048819c19.jpg`
- `data/gemini_batches/pilot/G299/a2a6a088dae2b63b.jpg`
- `data/gemini_batches/pilot/G299/c316a3dd2e91a1af.jpg`
- `data/gemini_batches/pilot/G299/d01bd2c36d49d666.jpg`
- `data/gemini_batches/pilot/G299/d3743d710420a9ee.jpg`
- `data/gemini_batches/pilot/G299/d84738cd4a932fb1.jpg`
- `data/gemini_batches/pilot/G299/d8de4230514ba8f6.jpg`
- `data/gemini_batches/pilot/G299/ee1294de76f5af2f.jpg`
- `data/gemini_batches/pilot/G299/f80c7494e62a1e32.jpg`
- `data/gemini_batches/pilot/G299/f87d02c98997991b.jpg`
- `data/gemini_batches/pilot/G509/6bc2f728c86aa606.jpg`
- `data/gemini_batches/pilot/G509/eb9f21600da69d07.jpg`
