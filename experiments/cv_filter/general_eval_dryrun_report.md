# Évaluation générale : résultats

Écrit le 2026-12-03T17:22:49 ; commit eaad581b29e10ffd888000a52f24845a40f7f524 (NON GELÉ : essai seulement).

## Part signalée dans le délai (sites jamais vus), dans l'ordre des classes

| Classe | Groupe | Événements | Signalés à temps | Part | Intervalle 95 % | Délai médian | Pire délai | Verdict |
|---|---|---:|---:|---:|---|---:|---:|---|
| Bagarre | all | 3 | 0 | 0.0 | None | None | None | non évalué |
| Bagarre | ABODA | 0 | 0 | None | None | None | None |  |
| Bagarre | CHAD | 1 | 0 | 0.0 | None | None | None |  |
| Bagarre | Le2i | 0 | 0 | None | None | None | None |  |
| Bagarre | UCF-Crime Assault | 1 | 0 | 0.0 | None | None | None |  |
| Bagarre | UCF-Crime Fighting | 1 | 0 | 0.0 | None | None | None |  |
| Personne au sol | all | 1 | 0 | 0.0 | None | None | None | non évalué |
| Personne au sol | ABODA | 0 | 0 | None | None | None | None |  |
| Personne au sol | CHAD | 0 | 0 | None | None | None | None |  |
| Personne au sol | Le2i | 1 | 0 | 0.0 | None | None | None |  |
| Personne au sol | UCF-Crime Assault | 0 | 0 | None | None | None | None |  |
| Personne au sol | UCF-Crime Fighting | 0 | 0 | None | None | None | None |  |
| Objet abandonné | all | 0 | 0 | None | None | None | None | non évalué |
| Objet abandonné | ABODA | 0 | 0 | None | None | None | None |  |
| Objet abandonné | CHAD | 0 | 0 | None | None | None | None |  |
| Objet abandonné | Le2i | 0 | 0 | None | None | None | None |  |
| Objet abandonné | UCF-Crime Assault | 0 | 0 | None | None | None | None |  |
| Objet abandonné | UCF-Crime Fighting | 0 | 0 | None | None | None | None |  |
| Intrusion | all |  |  |  |  |  |  | non évaluée |
| Incendie | all |  |  |  |  |  |  | non couvert |

## Base normale : fausses alertes et coût

| Strate | Heures | Fausses alertes / h | Intervalle | Verdict | $/h 2026 | $/h 2027 + relecture | Intervalle | Verdict |
|---|---:|---:|---|---|---:|---:|---|---|
| quiet | 0.137 | 7.319 | None | indéterminé | 0.3282 | 1.673 | None | indéterminé |
| busy | 0 | None | None | indéterminé | None | None | None | indéterminé |

## Technique

Fenêtres non jugées 7 ; réponses hors schéma 4 ; plantages 0 ; dépense réelle 0.0819 $ ; délais : {'valid_answers': 38, 'median_s': 6.8285, 'p95_s': 16.0, 'p99_s': 16.0, 'max_s': 16.0, 'over_15s': 3, 'share_over_15s': 0.0789, 'rule_11_3': 'limit becomes 16 s (p99, capped at 30 s); staleness and degraded thresholds move by the same number of seconds (ARCHITECTURE.md 11.3)'}

