# Format de l'alerte : contrat entre la chaîne et l'écran opérateur

Version 3, 2 décembre 2026 : branche objet abandonné (étape 2). La version 2 date de `cb61553`, la version 1 de `fb8e1d7`.
**5 December 2026 (in English): section 12 maps these fields to the agent layer's adapter (Joshua, `cctv-playground/`), on the `integration` branch. The contract itself is unchanged.**
Destinataire : Joshua (écran opérateur, étape 4 d'ARCHITECTURE.md).
Ce document décrit **ce que le code produit aujourd'hui**, champ par champ. Chaque champ ajouté depuis la version 1 a son test dans `tests/test_alert_contract.py`.

## 0. Changements depuis la version précédente (pour Joshua)

### Version 3 (étape 2, objet abandonné)

| Changement | Avant (v2) | Maintenant (v3) | Ce que l'écran doit faire |
|---|---|---|---|
| **Champ `object`** sur l'incident | absent | pour un incident `object_left` : `piece`, `source` (`r2` ou `hint`), `still_start_us` (début de l'immobilité), **`before_us` (instant de l'image « avant »)**, `last_presence_us` (dernière présence d'une personne à côté), `eligible_us`, `question_us`, `delayed_us` (retenue par le plafond horaire), `passers` ; chaque temps a son jumeau `*_wall`. `null` pour les autres classes | afficher « déposé vers `still_start_wall`, personne depuis `last_presence_wall` » |
| **Image « avant » sur la planche** | n'existait pas | la ligne du zoom objet montre trois instants : **avant le dépôt** (`before_us`), début de l'immobilité, fin de la fenêtre ; les autres lignes gardent les trois instants de la fenêtre. Chaque zoom de la fenêtre porte `instants_us` | afficher la ligne du zoom objet avec ses trois heures |
| **Ancre d'un objet** | cellules du zoom | cellules de la pièce suivie par l'automate (4 au plus) | — |
| **Objet « non vérifié »** | codé, jamais déclenché | une question objet qui attend plus de 10 minutes (mode dégradé) ouvre un incident `object_left`, `verification = "unverified"`, `source = "failed_judgement"`, avec son `object` | l'afficher comme un objet à vérifier par l'opérateur |
| **Indice d'objet** | `secondary` seulement | porte aussi `t_us` : il peut créer une pièce au passage suivant (`chain.run(..., object_hints=...)`) | — |

### Version 2

| Changement | Avant (v1) | Maintenant (v2) | Ce que l'écran doit faire |
|---|---|---|---|
| **État « fermé »** | `open`, `acknowledged` ; acquitter clôturait | `open` → `acknowledged` → `closed`, ou `open` → `closed`. **Acquitter = prendre en charge** ; **fermer = clore**, avec nom, heure et motif | ajouter le bouton « Fermer » avec un motif obligatoire ; la file des incidents ouverts ne contient que `state = open` |
| **Méthode `close`** | n'existait pas | `registry.close(id, by, at_us, reason)` ; refusée sans nom, sans motif, ou sur un incident déjà fermé | l'appeler à la fermeture |
| **Réponses de Gemini sur chaque incident** | la phrase n'existait que dans le journal des appels ; une intrusion R1 n'avait que son étiquette | `answers` : classe (`verdict`), zoom (`region`), phrase (`reason`), résumé (`summary`), heures, planche, **pour toutes les classes, intrusions R1 comprises** | afficher la dernière réponse sur la fiche, l'historique au besoin |
| **Heure de la réponse sur une intrusion R1** | `clock.sent_us` et `clock.response_us` restaient `null` | remplis par la première réponse | — |
| **Identifiant** | `G509-0001`, repartait à 1 à chaque registre | `G509-20180311-0001` : caméra, jour, compteur persistant ; la même ouverture garde le même numéro après un redémarrage | utiliser `id` comme clé stable |
| **Heure murale** | absente | chaque temps a son jumeau ISO : `opened_wall`, `pre_alert_at_wall`, `acknowledged_at_wall`, `closed_at_wall`, `clock_wall.*`, `notifications[].at_wall`, `answers[].response_wall` ; `registry.video_us(datetime)` fait l'inverse | afficher les heures murales ; appeler les méthodes avec `video_us(maintenant)` |
| **Planche sur l'incident** | nom de fichier, par jointure sur la fenêtre ; dossier variable selon le script | `board` : `{path, sha256, window, zoom}` sur l'incident, sur chaque pièce et sur chaque réponse ; chemin fixe `data/boards/<caméra>/<sha256>.jpg` | ouvrir `board.path` depuis la racine du dépôt |
| **Zone en pixels** | cellules seulement | `anchor_box_px` `[x0, y0, x1, y1]` sur l'image native, et `frame_size` | dessiner le rectangle sur la vue d'ensemble |
| **Délai cible et nom affichable** | absents | `deadline_s` (proposé, non signé), `cls_label` en français | afficher le délai comme indicatif |
| **État de la caméra et signalements secondaires** | dans le journal du rejeu seulement | `registry.status_json()` : périodes dégradées, avis techniques, fenêtres non jugées, morceaux non montrés, signalements secondaires (intrusion hors zone, indice d'objet) | un bandeau par caméra, séparé des incidents ; les signalements secondaires sur la fiche, sans notification |
| **Persistance des actions de l'opérateur** | perdues au redémarrage | `ActionLog` : affichage, ouverture de fiche, acquittement et fermeture sont rejoués à leur heure lors de la reconstruction | construire le registre avec un `ActionLog` persistant |
| **`clock.closed_us`** | absent | ajouté (9 horodatages) | — |
| **`follows`** | après acquittement seulement | après acquittement **ou fermeture** | — |

**Inchangé :** classes, étiquettes et leurs règles (`confirmed` ne redescend jamais), pré-alerte R1 sans modèle, fusion par ancre, notifications `pre_alert`, `alert`, `update`, `label`.

## 1. D'où vient un incident

- **Producteur.** `hybrid.replay(calls, answer, registry=...)` remplit un `Registry`. `registry.to_json()` rend les incidents ; `registry.status_json()` rend l'état de la caméra.
- **Construction du registre pour l'écran :**

```python
Registry(origin=datetime(2018, 3, 11, 16, 10, 0),         # heure murale du temps vidéo 0
         ids=IncidentIds("data/registry/ids.json"),        # identifiants stables
         session="...",                                    # nom de la session
         actions=ActionLog("data/registry/actions.jsonl")) # actions de l'opérateur, rejouées au redémarrage
```

- **Planches.** `hybrid.store_boards(result, boards, racine_du_dépôt)` écrit chaque planche à `data/boards/<caméra>/<sha256>.jpg`. Le chemin ne dépend que de la caméra et du contenu, pas du script. Le dossier est ignoré par git (images MEVA et CAVIAR).
- **Unités.** Les champs `*_us` sont des entiers en microsecondes sur l'axe de la vidéo ; les champs `*_wall` sont l'heure murale ISO à la milliseconde, `null` si le registre n'a pas d'`origin`.

## 2. Ce que l'écran appelle

| Méthode | Effet | Règle |
|---|---|---|
| `displayed(id, at_us)` | `clock.displayed_us` (T_aff) | la première valeur est gardée |
| `card_opened(id, at_us)` | `clock.card_opened_us` | la première valeur est gardée |
| `acknowledge(id, by, at_us)` | `state = "acknowledged"`, `acknowledged_by`, `acknowledged_at_us`, `clock.acknowledged_us` | nom obligatoire ; refusé sur un incident fermé. **Prise en charge, pas clôture** : l'incident sort de la file ouverte, et les signaux suivants au même endroit restent silencieux pendant 120 s |
| `close(id, by, at_us, reason)` | `state = "closed"`, `closed_by`, `closed_at_us`, `close_reason`, `clock.closed_us` | nom et motif obligatoires ; une seule fois. **Seule façon de clore** |
| `video_us(datetime)` | temps vidéo d'une heure murale | exige `origin` |

Chaque appel est ajouté à l'`ActionLog` du registre. **Aucun modèle ne peut fermer ni acquitter** : le chemin du modèle (`hybrid.apply_outcome`) n'ajoute que des signaux, des réponses et des étiquettes. Un test vérifie que `hybrid.py` n'appelle ni `close` ni `acknowledge`.

## 3. Les champs d'un incident

| Champ | Type | Sens |
|---|---|---|
| `id` | texte | `"<caméra>-<AAAAMMJJ>-<n°>"` avec `IncidentIds` (stable) ; `"<caméra>-<n°>"` sans (ancien format, en dehors du chemin de l'écran) |
| `cls`, `cls_label` | texte | `intrusion`, `person_down`, `fight`, `object_left` ; nom affichable en français |
| `camera` | texte | identifiant de la caméra |
| `state` | texte | `open`, `acknowledged`, `closed` |
| `verification` | texte ou `null` | `confirmed`, `not_confirmed`, `unverified`, `null` (section 4) |
| `answers` | liste | réponses de Gemini sur cet incident (section 5) |
| `source` | texte | `rule` (R1, sans modèle), `model` (ouvert par un constat), `failed_judgement` (morceau R1 écarté par le détecteur, jamais jugé) |
| `pre_alert_at_us`, `pre_alert_at_wall` | entier, texte | pré-alerte d'une intrusion `source = rule` ; `null` sinon |
| `opened_us`, `opened_wall` | entier, texte | début de la fenêtre du premier signal (pas le début observable T0) |
| `last_end_us` | entier | fin de la dernière pièce |
| `anchor`, `full_frame` | liste, booléen | cellules de la grille 4×4 (0 à 15, ligne par ligne) ; intrusion : toute la zone interdite ; `[]` et `true` pour un constat sur la vue d'ensemble |
| `anchor_box_px`, `frame_size` | listes | rectangle de l'ancre en pixels natifs ; `null` en plein cadre ; taille `[W, H]` de l'image |
| `cells` | liste | cellules du premier signal |
| `board` | objet | planche du premier signal : `path`, `sha256`, `window`, `zoom` |
| `deadline_s` | entier | délai cible **proposé, non signé** : 15 (intrusion), 30 (bagarre), 60 (chute, objet) |
| `evidence` | liste | pièces (section 6) |
| `notifications` | liste | `{kind, at_us, at_wall, key}`, plus `label` pour `kind = label` (section 7) |
| `clock`, `clock_wall` | objets | 9 horodatages (section 8) |
| `follows` | texte ou `null` | l'incident acquitté ou fermé que celui-ci suit au même endroit (au moins 120 s après) |
| `object` | objet ou `null` | objet abandonné : `piece`, `source`, `still_start_us`, `before_us` (image « avant »), `last_presence_us`, `eligible_us`, `question_us`, `delayed_us`, `passers`, et leurs `*_wall` (section 6 bis) |
| `acknowledged_by`, `acknowledged_at_us`, `acknowledged_at_wall` | — | écrits par `acknowledge` |
| `closed_by`, `closed_at_us`, `closed_at_wall`, `close_reason` | — | écrits par `close` |

## 4. Étiquette

| Valeur | Quand |
|---|---|
| `null` | aucun jugement valide encore |
| `confirmed` | INTRUSION sur un zoom qui montre le morceau R1 ; ou intrusion ouverte par ce constat sur un morceau que le détecteur avait écarté |
| `not_confirmed` | une réponse valide sans INTRUSION sur les zooms de l'incident |
| `unverified` | intrusion ouverte sans aucune réponse valide (`source = failed_judgement`) |

`confirmed` ne redescend jamais. **Une étiquette ne retire jamais une pré-alerte et ne ferme jamais un incident** : une intrusion `not_confirmed` reste dans la file. Seules les intrusions reçoivent une étiquette ; les autres classes naissent d'un constat, visible dans `answers`.

## 5. Réponses de Gemini (`answers`)

Une entrée par appel qui concerne l'incident :

| Champ | Sens |
|---|---|
| `verdict` | **classe du constat** (`INTRUSION`, `PERSON_DOWN`, `FIGHT`, `OBJECT_LEFT`) ; `null` si la réponse n'a rien trouvé pour cet incident |
| `region` | **zoom** du constat : `Z1`, `Z2`, `Z3` ou `V` ; `null` si rien trouvé |
| `reason` | **phrase de Gemini** pour ce constat ; `null` si rien trouvé |
| `summary` | phrase de Gemini sur toute la scène, toujours présente |
| `sent_us`, `response_us`, `response_wall` | départ de la requête et **heure de la réponse** |
| `board` | planche de l'appel ; `zoom` = zoom du constat, ou zoom qui montrait le morceau quand rien n'a été trouvé |
| `key`, `window` | clé de l'appel, fenêtre |

## 6. Les pièces (`evidence`)

| Champ | Présent | Sens |
|---|---|---|
| `window`, `start_us`, `end_us` | toujours | fenêtre de 10 s |
| `rule` | toujours | `R1` ou `model` |
| `cells`, `source`, `clock` | toujours | cellules ; origine ; horloge de la pièce |
| `board` | chemin hybride | planche de la fenêtre et zoom de la pièce |
| `confirmation` | pièce R1 vérifiée par le détecteur | `{person, t_us, confidence, detector, checked_us}` |
| `confirmation.finding` | constat de Gemini | `{verdict, region, reason}` |
| `key`, `full_frame`, `after_acknowledgement` | selon le cas | clé d'appel ; constat sur V ; `late` ou `persistent` (sans notification) |

Zooms, raisons d'envoi et question restent dans la fenêtre (`result["hybrid"]["windows"]`, exemple en section 9) et dans l'appel (`hybrid.plan`).

## 6 bis. Objet abandonné

Branche de l'étape 2 (`objects.py`, ARCHITECTURE.md section 7) :

1. Un morceau R2 sans personne (RF-DETR Nano) crée une pièce, ancrée sur 4 cellules au plus.
2. La pièce est observée toutes les 5 s : une personne, personne, ou inconnu.
3. Elle devient éligible 60 s après la dernière présence d'une personne à côté, si l'objet persiste.
4. Une seule question est alors posée à Gemini, dans la limite de 12 par heure et par caméra.

Seul un OBJECT_LEFT sur le zoom de ce candidat ouvre un incident `object_left` ; ailleurs, OBJECT_LEFT n'est qu'un indice (`status_json()["secondary"]`).

| Champ de `object` | Sens |
|---|---|
| `still_start_us` | début estimé de l'immobilité (début du signal R2 moins 30 s) |
| `before_us` | instant de l'image « avant », au moins 5 s avant ce début : c'est la première colonne de la ligne du zoom objet |
| `last_presence_us` | dernière observation d'une personne restée à côté (2 observations de suite) ; `null` si personne n'a été vu |
| `eligible_us`, `question_us`, `delayed_us` | éligibilité ; question ; retard dû au plafond horaire |
| `passers` | passants vus une seule fois, qui n'ont pas remis l'horloge à zéro |

**La branche est aveugle dans une foule** : une pièce entourée pendant 5 minutes est close sans question (« entourée, non évaluée »).

## 7. Notifications

| `kind` | Émise quand |
|---|---|
| `pre_alert` | ouverture d'une intrusion par R1, à la fin de la fenêtre, sans modèle |
| `alert` | ouverture par un constat de Gemini, intrusion `failed_judgement`, ou nouvel incident qui `follows` un incident traité |
| `update` | un signal de plus rejoint un incident ouvert |
| `label` | l'étiquette change |

**L'écran affiche une pré-alerte dès qu'elle existe, sans attendre l'étiquette.**

## 8. Horloge d'alerte

Le délai d'alerte va du début observable T0 à l'affichage T_aff (ARCHITECTURE.md section 6).

| `clock.*` | Rempli par |
|---|---|
| `window_end_us`, `local_decision_us`, `incident_us` | registre |
| `sent_us`, `response_us` | première réponse de Gemini (intrusions R1 comprises) |
| `displayed_us`, `card_opened_us`, `acknowledged_us`, `closed_us` | **écran** |

- Chaque clé a son jumeau dans `clock_wall` (`*_wall`).
- `incidents.alert_delay_us(incident, t0_us)` = `displayed_us` − T0.
- Attente en file = `card_opened_us` − `displayed_us` ; relecture active = `acknowledged_us` − `card_opened_us`.

## 9. Exemple réel : l'intrusion de G509

Produit par `experiments/cv_filter/alert_example.py`, recopié de `alert_example_G509.json`.

- **Réel :** la chaîne hybride sur les 5 premières minutes de G509, avec la zone de démonstration (**non validée**) et RF-DETR Nano sur R1, et le registre avec son heure murale (MEVA : 11 mars 2018, 16:10:00, heure locale du site, fuseau non fourni).
- **Factice :** les réponses viennent d'un **faux client** (aucun constat, 4 s ; aucun appel Gemini) : `verdict`, `region` et `reason` sont donc `null`. Avec une vraie réponse, ils portent la classe, le zoom et la phrase (exemples dans `tests/test_alert_contract.py`).

**L'incident, avant toute action de l'opérateur :**

```json
{
 "id": "G509-20180311-0001",
 "cls": "intrusion",
 "camera": "G509",
 "cells": [9, 10],
 "opened_us": 180000000,
 "last_end_us": 200000000,
 "state": "open",
 "evidence": [{"window": 18, "rule": "R1", "start_us": 180000000, "end_us": 190000000, "cells": [9, 10], "source": "rule", "clock": {"window_end_us": 190000000, "local_decision_us": 190000000, "incident_us": 190000000}, "board": {"path": "data/boards/G509/50fe4eae09248fff473e6a8ee07730f4747ca2ae0d3ceeeff3c9b65c10ae36d5.jpg", "sha256": "50fe4eae09248fff473e6a8ee07730f4747ca2ae0d3ceeeff3c9b65c10ae36d5", "window": 18, "zoom": "Z1"}, "confirmation": {"person": true, "t_us": 189800000, "confidence": 0.841, "detector": "rfdetr_nano_384", "checked_us": [187200000, 184600000, 189800000]}}, {"window": 19, "rule": "R1", "start_us": 190000000, "end_us": 200000000, "cells": [10], "source": "rule", "clock": {"window_end_us": 200000000, "local_decision_us": 200000000, "incident_us": 200000000}, "board": {"path": "data/boards/G509/2fe5fbf265626f97101b7d2129ed821e5a514e6e5832497a10b2dc47d29c8826.jpg", "sha256": "2fe5fbf265626f97101b7d2129ed821e5a514e6e5832497a10b2dc47d29c8826", "window": 19, "zoom": "Z1"}, "confirmation": {"person": true, "t_us": 190200000, "confidence": 0.958, "detector": "rfdetr_nano_384", "checked_us": [190200000]}}],
 "pre_alert_at_us": 190000000,
 "verification": "not_confirmed",
 "acknowledged_by": null,
 "acknowledged_at_us": null,
 "anchor": [9, 10],
 "full_frame": false,
 "source": "rule",
 "follows": null,
 "clock": {"window_end_us": 190000000, "local_decision_us": 190000000, "sent_us": 190000000, "response_us": 194000000, "incident_us": 190000000, "displayed_us": null, "card_opened_us": null, "acknowledged_us": null, "closed_us": null},
 "notifications": [{"kind": "pre_alert", "at_us": 190000000, "key": null, "at_wall": "2018-03-11T16:13:10.000"}, {"kind": "label", "at_us": 194000000, "key": "G509|alert-example|180000000|v3", "label": "not_confirmed", "at_wall": "2018-03-11T16:13:14.000"}, {"kind": "update", "at_us": 200000000, "key": null, "at_wall": "2018-03-11T16:13:20.000"}],
 "answers": [{"key": "G509|alert-example|180000000|v3", "window": 18, "verdict": null, "region": null, "reason": null, "summary": "FAKE CLIENT: no Gemini call was made.", "sent_us": 190000000, "response_us": 194000000, "board": {"path": "data/boards/G509/50fe4eae09248fff473e6a8ee07730f4747ca2ae0d3ceeeff3c9b65c10ae36d5.jpg", "sha256": "50fe4eae09248fff473e6a8ee07730f4747ca2ae0d3ceeeff3c9b65c10ae36d5", "window": 18, "zoom": "Z1"}, "response_wall": "2018-03-11T16:13:14.000"}, {"key": "G509|alert-example|190000000|v3", "window": 19, "verdict": null, "region": null, "reason": null, "summary": "FAKE CLIENT: no Gemini call was made.", "sent_us": 200000000, "response_us": 204000000, "board": {"path": "data/boards/G509/2fe5fbf265626f97101b7d2129ed821e5a514e6e5832497a10b2dc47d29c8826.jpg", "sha256": "2fe5fbf265626f97101b7d2129ed821e5a514e6e5832497a10b2dc47d29c8826", "window": 19, "zoom": "Z1"}, "response_wall": "2018-03-11T16:13:24.000"}],
 "board": {"path": "data/boards/G509/50fe4eae09248fff473e6a8ee07730f4747ca2ae0d3ceeeff3c9b65c10ae36d5.jpg", "sha256": "50fe4eae09248fff473e6a8ee07730f4747ca2ae0d3ceeeff3c9b65c10ae36d5", "window": 18, "zoom": "Z1"},
 "closed_by": null,
 "closed_at_us": null,
 "close_reason": null,
 "deadline_s": 15,
 "cls_label": "Intrusion en zone interdite",
 "frame_size": [1920, 1072],
 "anchor_box_px": [480, 536, 1440, 804],
 "object": null,
 "opened_wall": "2018-03-11T16:13:00.000",
 "pre_alert_at_wall": "2018-03-11T16:13:10.000",
 "acknowledged_at_wall": null,
 "closed_at_wall": null,
 "clock_wall": {"window_end_wall": "2018-03-11T16:13:10.000", "local_decision_wall": "2018-03-11T16:13:10.000", "sent_wall": "2018-03-11T16:13:10.000", "response_wall": "2018-03-11T16:13:14.000", "incident_wall": "2018-03-11T16:13:10.000", "displayed_wall": null, "card_opened_wall": null, "acknowledged_wall": null, "closed_wall": null}
}
```

**Le même incident après quatre actions SIMULÉES de l'opérateur** : affichage à 191 s, fiche ouverte à 200 s, acquittement à 205 s, fermeture à 240 s.

```json
{
 "id": "G509-20180311-0001",
 "state": "closed",
 "acknowledged_by": "operator-demo",
 "acknowledged_at_us": 205000000,
 "acknowledged_at_wall": "2018-03-11T16:13:25.000",
 "closed_by": "operator-demo",
 "closed_at_us": 240000000,
 "closed_at_wall": "2018-03-11T16:14:00.000",
 "close_reason": "Demonstration: walker on the stairs, no action needed",
 "clock": {"window_end_us": 190000000, "local_decision_us": 190000000, "sent_us": 190000000, "response_us": 194000000, "incident_us": 190000000, "displayed_us": 191000000, "card_opened_us": 200000000, "acknowledged_us": 205000000, "closed_us": 240000000},
 "clock_wall": {"window_end_wall": "2018-03-11T16:13:10.000", "local_decision_wall": "2018-03-11T16:13:10.000", "sent_wall": "2018-03-11T16:13:10.000", "response_wall": "2018-03-11T16:13:14.000", "incident_wall": "2018-03-11T16:13:10.000", "displayed_wall": "2018-03-11T16:13:11.000", "card_opened_wall": "2018-03-11T16:13:20.000", "acknowledged_wall": "2018-03-11T16:13:25.000", "closed_wall": "2018-03-11T16:14:00.000"}
}
```

**La fenêtre 18** (`result["hybrid"]["windows"]`) :

```json
{
 "window": 18,
 "start_us": 180000000,
 "end_us": 190000000,
 "ready_us": 190000000,
 "reasons": ["V3", "R1", "object"],
 "board": "6bc2f728c86aa606.jpg",
 "board_sha256": "50fe4eae09248fff473e6a8ee07730f4747ca2ae0d3ceeeff3c9b65c10ae36d5",
 "regions": [{"name": "Z1", "box_source_px": [986, 605, 1466, 875], "cell": 10, "why": "R1", "cells": [10, 14], "instants_us": [184600000, 187200000, 189800000]}, {"name": "Z2", "box_source_px": [452, 258, 932, 528], "cell": 5, "why": "object", "cells": [5], "instants_us": [115000000, 124200000, 189800000]}, {"name": "Z3", "box_source_px": [660, 631, 1140, 901], "cell": 9, "why": "object", "cells": [9], "instants_us": [115000000, 124000000, 189800000]}]
}
```

**L'état de la caméra** (`registry.status_json()`) sur ces 5 minutes : `{"degraded": [], "technical": [], "not_judged": [], "not_shown": [{"window": 18, "role": "object", "cells": [11, 15], "start_us": 180000000, "end_us": 190000000, "start_wall": "2018-03-11T16:13:00.000", "end_wall": "2018-03-11T16:13:10.000"}], "secondary": []}`.

Lecture :
- Un homme entre dans l'escalier interdit (cellules 9 et 10, rectangle `[480, 536, 1440, 804]` sur une image `[1920, 1072]`) pendant la fenêtre 180–190 s.
- RF-DETR Nano le voit à 189,8 s. La **pré-alerte part à 190 s (16:13:10)**, sans modèle.
- La réponse arrive à 194 s et pose `not_confirmed` : l'incident reste ouvert, la pré-alerte reste.
- La fenêtre 19 s'y ajoute (`update`, 200 s) avec sa propre réponse.
- L'opérateur acquitte à 16:13:25 et ferme à 16:14:00 avec un motif.

## 10. Les 14 manques de la version 1 (état en v3)

| # | Manque | État | Où |
|---|---|---|---|
| 1 | Image « avant » d'un objet abandonné | **corrigé en v3** : `object.before_us` et la première colonne de la ligne du zoom objet | section 6 bis |
| 2 | Phrase de Gemini pour une intrusion R1 | **corrigé** : `answers[].reason` et `summary`, toutes classes | section 5 |
| 3 | Heure de la réponse pour une intrusion R1 | **corrigé** : `clock.sent_us`, `clock.response_us`, `answers[].response_us` | sections 5, 8 |
| 4 | Chemin de la planche | **corrigé** : `board.path` = `data/boards/<caméra>/<sha256>.jpg` sur l'incident, les pièces et les réponses ; `store_boards` l'écrit (`alert_example.py`, `hybrid_dry_run.py`) | section 1 |
| 5 | Zone en pixels | **corrigé** : `anchor_box_px`, `frame_size` ; rectangles des zooms dans la fenêtre | section 3 |
| 6 | Début observable T0 | **ne relève pas de la chaîne** : T0 vient de l'annotation, en évaluation seulement ; l'écran ne peut pas le connaître en exploitation. Les annotations de G509, G299 et des clips CAVIAR pour le lot 3 (Julian, Roy) le fourniront aux mesures de délai de l'étape 5 | — |
| 7 | Heure murale | **corrigé** : champs `*_wall`, `registry.video_us`. Limite : MEVA ne donne pas de fuseau ; l'heure est locale au site | sections 1, 8 |
| 8 | Identifiant stable | **corrigé** : `IncidentIds`, compteur persistant par caméra et par jour ; même ouverture, même numéro après redémarrage | section 3 |
| 9 | État de la caméra | **corrigé** : `registry.status_json()` | section 9 |
| 10 | Signalements secondaires | **corrigé** : `status_json()["secondary"]`, avec phrase, zoom et planche | — |
| 11 | Objet « non vérifié » après 10 minutes | **corrigé en v3** : les candidats objet existent ; une question qui attend plus de 10 minutes ouvre l'incident `unverified` (testé) | section 0 |
| 12 | Délai cible par classe | **corrigé pour l'affichage** : `deadline_s`. **Les valeurs attendent la signature métier** (Julian, ARCHITECTURE.md 15.7) | section 3 |
| 13 | Noms affichables | **corrigé** : `cls_label` en français | section 3 |
| 14 | Persistance | **corrigé pour ce qui ne se recalcule pas** : actions de l'opérateur (`ActionLog`), identifiants (`IncidentIds`), réponses (`CallJournal`). Le registre se reconstruit par rejeu. **Reste à l'étape 4/5** : une boucle en direct qui alimente le registre au fil de la vidéo, au lieu d'un rejeu en bloc | section 1 |

## 11. Règles que l'écran doit respecter

1. Une pré-alerte s'affiche dès `pre_alert_at_us`, quelle que soit l'étiquette.
2. Acquitter n'est pas fermer : seul `close`, avec un nom et un motif, clôt un incident.
3. `not_confirmed` n'est pas une fermeture : l'incident reste dans la file.
4. Pré-alerte, alerte, mise à jour, étiquette, acquittement et fermeture sont des événements distincts à l'écran.
5. L'écran appelle `displayed` à l'affichage réel et `card_opened` à l'ouverture de la fiche. Sans eux, ni le délai d'alerte ni le coût humain ne se mesurent.
6. L'état de la caméra (`status_json`) s'affiche à part : un badge « analyse indisponible » ne rétablit aucune couverture.

## 12. Mapping to the agent layer's adapter (integration branch, 5 December 2026)

Written in English. The agent layer (Joshua, `cctv-playground/`) does not import our code: it reads the files of a perception run, `cctv-playground/perception_runs/<run>/<camera>/`, through one adapter, `cctv_playground/perception.py`. Its list of fields is `cctv_playground/perception_fields.py` (repeated in `cctv-playground/docs/perception-fields.md`); `cctv-playground/scripts/check_perception_run.py` checks a folder against it. A field that is not in that list is not read and can change freely.

### 12.1 Files

| Our producer | File in the run folder | Needed by the adapter |
|---|---|---|
| `registry.to_json()` | `incidents.json` | always |
| `registry.status_json()` | `status.json` | optional; only `secondary[kind=object_hint]` is read |
| `hybrid.calls_json(plan(...))` | `calls.json` (a list, or `{"calls": [...]}`) | when `status.json` holds an object hint |
| written by `run_perception.py`, not by our chain | `run.json` | optional: `origin`, `cost_usd` |
| `hybrid.store_boards(result, boards, <camera folder>)` | `data/boards/<camera>/<sha256>.jpg` under the camera folder | optional, never checked |

Our own scripts do not write this layout. It is written by `cctv-playground/scripts/run_perception.py`, which runs our chain unchanged (`chain.run`, `hybrid.plan`, `hybrid.replay`, `HybridGemini`, `send_common`), and by `cctv-playground/scripts/never_seen.py import` for the general evaluation run.

### 12.2 Fields of an incident

| Our field (sections 3 to 8) | Adapter field (candidate `perception.*` or candidate) | Use in the agent layer |
|---|---|---|
| `id` | `perception.id`; candidate id `<camera>-<id>`; run log `perception_alert_ids` | identity, join with the run log |
| `cls` | `kind`: `person_down` → `person_down`, `fight` → `fight`, `object_left` → `unattended_object`; `intrusion` → `after_hours_person` if the current label is `confirmed`, else `after_hours_activity`; any other class keeps its name | route: intrusions go to the agent first; every other kind is shown to the guard at once (a rule in code forbids dismissing falls, fights and objects) |
| `clock.incident_us` | release time of the first candidate | no candidate is released before it; an intrusion waits for its first `label` notification, at most 15 s (our request limit) |
| `evidence[].start_us`, `end_us`, `clock.incident_us`, `key`, `window` | `perception.pieces`, `first_seen`; updates and follow-ups | a later piece is an update, or a follow-up `<id>#n` after 120 s (our silence period) |
| `answers[].verdict`, `region`, `reason`, `summary`, `key`, `window`, `response_us` | `perception.verdict`, `zoom`, `sentence`, `summary` | shown to the agent; `reason` and `summary` go through a gender-neutral wording filter; an answer is known at its `response_us` or at the piece with the same `key` |
| `notifications[kind=label].at_us`, `.label` | `perception.verification` | **meaning differs:** the adapter calls it "the person check". For us `confirmed` means Gemini reported INTRUSION on the zoom that shows the R1 piece (section 4); the RF-DETR detector result is in `evidence[].confirmation`, which the adapter does not read |
| `board.path`, `board.zoom` | `perception.image`, `perception.zoom` | `path` is read **relative to the camera folder**. Our registry writes `data/boards/<camera>/<sha256>.jpg`, relative to whatever root `store_boards` was given: `run_perception.py` passes the camera folder, so it resolves. For our own runs (root = repository) the path does not resolve from a run folder |
| `anchor_box_px`, `frame_size`, `full_frame` | `perception.box_px`, `frame_size`, `whole_scene` | links two alerts of one event |
| `pre_alert_at_us` | not read | the adapter releases an intrusion at its first label (at most 15 s after `clock.incident_us`), **not** at our pre-alert; see 12.4 |
| `state`, `acknowledged_*`, `closed_*`, `follows`, `cls_label`, `deadline_s`, `verification`, `source`, `anchor`, `cells`, `object`, `clock.displayed_us` and the other screen times, `*_wall` | not read | the agent layer keeps its own alert store, decisions and audit log (`review.py`); the guard's times are in its run log (`guard_visible_us`, `shown[]`), joined by `perception_alert_ids` |

### 12.3 Status and calls (object hints)

| Our field | Adapter use |
|---|---|
| `status.secondary[kind=object_hint].key`, `t_us` | always: identity and time the hint is known; run log `perception_hint_keys` |
| `...verdict`, `region`, `reason`, `summary`, `board.path`, `window` | optional: shown on the hint card |
| `calls[].key`, `start_us`, `end_us` (and optional `frame_size`) | always for a hint: a hint holds no span of its own; it is released 30 s after its piece ends, then a second look (Claude Sonnet 5.5) checks the video |
| `status.degraded`, `technical`, `not_judged`, `not_shown` | not read: the camera status banner of section 11, rule 6, has no counterpart in the agent layer yet |

### 12.4 Checked on 5 December 2026

- Our general evaluation run (175 units, 268 incidents, 65 object hints), with each unit's `incidents` and `status` copied unchanged into the adapter's layout: **every incident field passes**. The 65 problems are all object hints without `calls.json`: our evaluation keeps its calls in its manifest. Through `never_seen.py import`, which writes `calls.json`, the folder passes with no problem.
- `cctv-playground/perception_runs/dev-01` (written by `run_perception.py`) passes.
- Since `3dd4f12`, `cls_label` is in English (`"Intrusion into a forbidden area"`, ...); the example in section 9 shows the French label it had when it was produced. The adapter does not read it.
- **Pre-alert timing differs.** Our rule is that the screen shows a zone pre-alert at `pre_alert_at_us` whatever the label (section 11, rule 1). The agent layer instead holds an intrusion until its first label (at most 15 s), then sends it to the triage agent before the guard sees it. On the G509 demo that is a pre-alert at 190 s in our chain, and a guard card no earlier than the first answer (about 194 s with a 4 s answer) plus the agent's own time. To be said in the rehearsal and the video; not changed now.

### 12.5 After the G509 rehearsal (5 December 2026, afternoon)

- **Rehearsal (run by Christian):** our chain on G509 with the demo zone (`cctv-playground/perception_runs/g509-rehearsal-20261205-1257`). 5 Gemini calls, 0.0088 USD, 1 intrusion; `check_perception_run.py`: every field present. The card reached the guard at 16:13:13 for an event that started at 16:13:00. The agent failed (`401 invalid x-api-key` on `claude-haiku-5-5`), so the card was "Passed to a person" with `evidence: []`, and the screen said "evidence clip missing".
- **Cause of the missing clip:** not the site. `rehearsal/g509/index.json` points at the right video, and the recorder cuts a 33 s clip from it. The agent failed before its first tool call, and only the agent's tool calls produced evidence. **Fixed in the agent layer:** when the agent does not finish (model error, budget reached, or an exception in the triage), the alert gets the stand-in triage's clip (20 s before first seen to detection), cut by the recorder outside the agent's trace. A verdict the agent finished is unchanged.
- **Nothing changes in our contract.** The agent layer still reads only the fields of 12.2 and 12.3. Its own run folder (`cctv-playground/runs/triage/<run>/`) now records the agent's provider and models: `run.json`, a `models` line in `audit.jsonl`, and `agent_provider` / `agent_models` / `agent_budget_stop` in `run_log.jsonl`. These are agent fields, not perception fields. The guard's screen shows none of them.
