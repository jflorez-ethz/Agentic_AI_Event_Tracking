# Évaluation générale : résultats

Écrit le 2026-12-03T21:25:27 ; commit 83f835af90ee7567ebf053acd7032001f7b2012f (gelé v1-gel).

## Part signalée dans le délai (sites jamais vus), dans l'ordre des classes

| Classe | Groupe | Événements | Signalés à temps | Part | Intervalle 95 % | Délai médian | Pire délai | Verdict |
|---|---|---:|---:|---:|---|---:|---:|---|
| Bagarre | all | 60 | 43 | 0.7167 | [0.6, 0.8333] | 12.27 | 28.35 | échec |
| Bagarre | ABODA | 0 | 0 | None | None | None | None |  |
| Bagarre | CHAD | 12 | 7 | 0.5833 | [0.3333, 0.8333] | 12.45 | 15.23 |  |
| Bagarre | Le2i | 0 | 0 | None | None | None | None |  |
| Bagarre | UCF-Crime Assault | 24 | 18 | 0.75 | [0.5833, 0.9167] | 14.120000000000001 | 28.35 |  |
| Bagarre | UCF-Crime Fighting | 24 | 18 | 0.75 | [0.5833, 0.9167] | 9.14 | 23.25 |  |
| Personne au sol | all | 60 | 58 | 0.9667 | [0.9167, 1.0] | 6.45 | 12.39 | réussite |
| Personne au sol | ABODA | 0 | 0 | None | None | None | None |  |
| Personne au sol | CHAD | 11 | 10 | 0.9091 | [0.7273, 1.0] | 7.43 | 12.39 |  |
| Personne au sol | Le2i | 49 | 48 | 0.9796 | [0.9388, 1.0] | 6.235 | 11.6 |  |
| Personne au sol | UCF-Crime Assault | 0 | 0 | None | None | None | None |  |
| Personne au sol | UCF-Crime Fighting | 0 | 0 | None | None | None | None |  |
| Objet abandonné | all | 1 | 0 | 0.0 | None | None | None | non évalué |
| Objet abandonné | ABODA | 1 | 0 | 0.0 | None | None | None |  |
| Objet abandonné | CHAD | 0 | 0 | None | None | None | None |  |
| Objet abandonné | Le2i | 0 | 0 | None | None | None | None |  |
| Objet abandonné | UCF-Crime Assault | 0 | 0 | None | None | None | None |  |
| Objet abandonné | UCF-Crime Fighting | 0 | 0 | None | None | None | None |  |
| Intrusion | all |  |  |  |  |  |  | non évaluée |
| Incendie | all |  |  |  |  |  |  | non couvert |

## Base normale : fausses alertes et coût

| Strate | Heures | Fausses alertes / h | Intervalle | Verdict | $/h 2026 | $/h 2027 + relecture | Intervalle | Verdict |
|---|---:|---:|---|---|---:|---:|---|---|
| quiet | 2.15 | 0.93 | [0.0, 2.641] | indéterminé | 0.2513 | 0.6319 | [0.4327, 1.013] | réussite |
| busy | 0.334 | 2.998 | None | indéterminé | 0.4988 | 1.4139 | None | indéterminé |

## Technique

Fenêtres non jugées 4 ; réponses hors schéma 1 ; plantages 0 ; dépense réelle 1.9085 $ ; délais : {'valid_answers': 1229, 'median_s': 3.05, 'p95_s': 4.949199999999999, 'p99_s': 7.134720000000011, 'max_s': 26.5, 'over_15s': 3, 'share_over_15s': 0.0024, 'rule_11_3': 'limit stays at 15 s'}

