# Format de l'alerte : contrat entre la chaîne et l'écran opérateur

Date : 2 décembre 2026, au code de l'étape 1 (`3e2eb26`, chemin hybride).
Destinataire : Joshua (écran opérateur, étape 4 d'ARCHITECTURE.md).
Ce document décrit **ce que le code produit aujourd'hui**, champ par champ, puis ce qui manque encore à l'écran. Il ne change aucun code.

## 1. D'où vient un incident

- **Producteur.** `security_augmented.hybrid.replay(calls, answer, ...)` rend un `Registry`. La liste des incidents est `registry.to_json()` : une liste de dictionnaires, un par incident (`incidents.Incident`, `dataclasses.asdict`).
- **Contexte de chaque fenêtre.** Planche, zooms et raisons d'envoi ne sont pas dans l'incident. Ils sont dans le résultat de la chaîne, `chain.run(..., ChainConfig(hybrid=True))`, sous `result["hybrid"]["windows"]`, et dans les appels `hybrid.plan(result)`. La jointure se fait par le numéro de fenêtre (section 5).
- **Unités.** Tous les temps sont des **entiers en microsecondes sur l'axe de la vidéo** : 0 est le début du clip ou de la session rejouée. Ce ne sont pas des heures murales (section 7).
- **Écriture par l'écran.** L'écran ne modifie jamais un incident directement. Il appelle trois méthodes du registre :

| Méthode | Ce qu'elle enregistre | Règle |
|---|---|---|
| `registry.displayed(id, at_us)` | `clock.displayed_us` (T_aff) | la première valeur est gardée |
| `registry.card_opened(id, at_us)` | `clock.card_opened_us` | la première valeur est gardée |
| `registry.acknowledge(id, by, at_us)` | `state = "acknowledged"`, `acknowledged_by`, `acknowledged_at_us`, `clock.acknowledged_us` | `by` obligatoire (nom de l'opérateur) ; **seule façon de clore un incident** |

## 2. Les champs d'un incident

| Champ | Type | Valeurs aujourd'hui | Sens |
|---|---|---|---|
| `id` | texte | `"<caméra>-<n° sur 4 chiffres>"`, par exemple `"G509-0001"` | numéro d'ordre **dans un registre** ; il repart de 1 à chaque nouveau registre (section 8) |
| `cls` | texte | `intrusion`, `person_down`, `fight`, `object_left` ; `immobile` seulement hors chemin hybride (R2 en mode alerte, jamais utilisé en version 1) | classe de l'incident |
| `camera` | texte | identifiant de la caméra, par exemple `"G509"` ; pour CAVIAR, le nom du clip | — |
| `state` | texte | `open`, `acknowledged` | **il n'existe pas d'état « fermé »** : un incident acquitté est clos et n'est jamais rouvert |
| `verification` | texte ou `null` | `confirmed`, `not_confirmed`, `unverified`, `null` | étiquette du modèle (section 3) ; ne change jamais l'état |
| `source` | texte | `rule` (R1, sans modèle), `model` (ouvert par un constat de Gemini), `failed_judgement` (morceau R1 écarté par le détecteur puis jamais jugé : ouvert sans réponse valide) | origine de l'ouverture |
| `pre_alert_at_us` | entier ou `null` | fin de la première fenêtre, pour une intrusion `source = rule` ; `null` sinon | heure de la pré-alerte, émise sans attendre Gemini |
| `opened_us` | entier | début de la fenêtre du premier signal | début de l'incident sur l'axe vidéo ; **ce n'est pas le début observable T0** |
| `last_end_us` | entier | fin de la dernière pièce | sert à la fusion (écart inférieur à 60 s) |
| `anchor` | liste d'entiers | cellules de la grille 4×4 (0 à 15, ligne par ligne, 0 en haut à gauche) ; pour une intrusion, toute la composante de zone interdite ; `[]` si plein cadre | **zone de l'image** où se trouve l'incident ; fixée à l'ouverture, ne grandit jamais |
| `full_frame` | booléen | `true` si le constat portait sur la vue d'ensemble V ou sur une planche sans zoom | l'incident n'a pas de zone précise |
| `cells` | liste d'entiers | cellules du premier signal | pour une intrusion, sous-ensemble de `anchor` |
| `evidence` | liste | une entrée par signal rattaché (section 4) | pièces, fenêtres, détecteur, constat |
| `notifications` | liste | `{kind, at_us, key}` ; `label` porte aussi `label` (section 6) | ce que l'écran doit annoncer |
| `clock` | objet | 8 horodatages (section 7) | horloge d'alerte |
| `follows` | texte ou `null` | `id` d'un incident acquitté au même endroit | un nouvel incident après acquittement (au moins 120 s après) |
| `acknowledged_by`, `acknowledged_at_us` | texte, entier | écrits par `acknowledge` | — |

## 3. Étiquette

| Valeur | Quand |
|---|---|
| `null` | aucun jugement valide encore (réponse attendue, tardive, invalide, ou morceau sans zoom) |
| `confirmed` | Gemini a répondu INTRUSION sur un zoom qui montre le morceau R1 ; ou incident ouvert par un constat du modèle sur un morceau que le détecteur avait écarté |
| `not_confirmed` | une réponse valide sans INTRUSION sur les zooms de l'incident |
| `unverified` | intrusion ouverte sans aucune réponse valide (`source = failed_judgement`) |

- La première étiquette est gardée, sauf si une réponse suivante la fait passer à `confirmed`. **`confirmed` ne redescend jamais.**
- **Une étiquette ne retire jamais une pré-alerte et ne ferme jamais un incident.** L'écran doit afficher une intrusion `not_confirmed` comme une intrusion ouverte.
- Aujourd'hui, seules les intrusions reçoivent une étiquette. Les incidents `person_down`, `fight` et `object_left` naissent d'un constat de Gemini : leur `verification` reste `null`, et leur preuve est dans `evidence[].confirmation.finding`.

## 4. Les pièces (`evidence`)

| Champ | Présent | Sens |
|---|---|---|
| `window` | toujours | numéro de la fenêtre de 10 s (début = `window` × 10 s) ; clé de jointure vers la planche |
| `rule` | toujours | `R1` pour une pièce de la règle, `model` pour un constat de Gemini |
| `start_us`, `end_us` | toujours | bornes de la fenêtre |
| `cells` | toujours | cellules de la pièce ; pour un constat, cellules couvertes par le zoom désigné (4 au plus) |
| `source` | toujours | comme pour l'incident |
| `clock` | toujours | horloge de cette pièce : `window_end_us`, `local_decision_us`, `incident_us`, et pour un constat `sent_us`, `response_us` |
| `confirmation` | pièce R1 vérifiée par le détecteur | `{person, t_us, confidence, detector, checked_us}` |
| `confirmation.finding` | constat de Gemini | `{verdict, region, reason}` : `region` est le zoom (`Z1`, `Z2`, `Z3`) ou `V` ; **`reason` est la phrase de Gemini** |
| `key` | constat de Gemini | clé de l'appel : `"<caméra>|<session>|<début de fenêtre en µs>|v3"` |
| `full_frame` | constat sur V | `true` |
| `after_acknowledgement` | signal reçu après acquittement | `late` (fenêtre finie avant l'acquittement) ou `persistent` (moins de 120 s après) : **sans notification** |

## 5. Planche, zooms et raisons : la jointure

Pour chaque pièce, `evidence[].window` donne l'entrée de `result["hybrid"]["windows"]` de même `window` :

| Champ de la fenêtre | Sens |
|---|---|
| `board` | nom du fichier JPEG de la planche (1440×1080). Les scripts l'écrivent dans `data/meva/chain/<run>/<board>` ; **le chemin complet dépend du script**, il n'est pas dans le résultat |
| `board_sha256` | empreinte de la planche |
| `reasons` | raisons d'envoi : `V3`, `R1`, `person`, `object` |
| `regions` | les zooms : `name` (`Z1`…), `box_source_px` (rectangle `[x0, y0, x1, y1]` en pixels de l'image native), `cell`, `why` (`R1`, `person`, `object`, ou `still_change`, `active`, `peak` pour V3), `cells` couvertes |
| `pieces` | morceaux de règle de la fenêtre, avec `rejected` (écarté par le détecteur) |
| `start_us`, `end_us`, `ready_us` | bornes ; instant où la fenêtre est prête à partir |

La question envoyée, les verdicts permis et le zoom de chaque morceau sont dans l'appel : `hybrid.plan(result)` → `HybridCall` (`question`, `verdicts`, `regions`, `zooms`, `pieces[].zooms`).

## 6. Notifications

| `kind` | Émise quand | `at_us` |
|---|---|---|
| `pre_alert` | ouverture d'une intrusion par R1 | fin de la fenêtre (décision locale) |
| `alert` | ouverture par un constat de Gemini, ou intrusion `failed_judgement`, ou nouvel incident qui `follows` un incident acquitté | heure de la réponse, ou de l'échec |
| `update` | un signal de plus rejoint un incident ouvert | heure de réception |
| `label` | l'étiquette change ; porte `label` | heure de la réponse |

`key` vaut la clé de l'appel pour ce qui vient de Gemini, `null` pour ce qui vient de la règle. Les signaux `late` et `persistent` n'émettent rien.
**L'écran affiche une pré-alerte dès qu'elle existe, sans attendre l'étiquette.**

## 7. Horloge d'alerte (`clock`)

ARCHITECTURE.md section 6 : le délai d'alerte va du **début observable T0** à **l'affichage T_aff** de la bonne classe au bon endroit.

| Clé | Rempli par | Valeur aujourd'hui |
|---|---|---|
| `window_end_us` | registre | fin de la fenêtre du premier signal |
| `local_decision_us` | registre | décision locale (fin de fenêtre ; une fenêtre de pré-tampon est prête une fenêtre plus tard) |
| `sent_us` | rejeu | départ de la requête, **pour un incident ouvert par Gemini seulement** ; `null` pour une intrusion R1 |
| `response_us` | rejeu | réponse valide, mêmes conditions |
| `incident_us` | registre | réception par le registre |
| `displayed_us` | **écran** | T_aff, via `displayed` |
| `card_opened_us` | **écran** | via `card_opened` |
| `acknowledged_us` | **écran** | via `acknowledge` |

- `incidents.alert_delay_us(incident, t0_us)` = `displayed_us` − T0 ; `null` tant que l'incident n'est pas affiché.
- **T0 n'est pas produit par la chaîne** : il vient de l'annotation, en évaluation seulement.
- Attente en file = `card_opened_us` − `displayed_us` ; relecture active = `acknowledged_us` − `card_opened_us` (coût humain, ARCHITECTURE.md 8.3).
- **Heure murale.** Les scripts connaissent l'heure de début du clip (`ChainConfig.clock_start_s`, en secondes depuis minuit) ; heure murale = `clock_start_s` + `t_us` / 10⁶. Ce décalage **n'est pas recopié dans le résultat** (section 8).

## 8. Exemple réel : l'intrusion de G509

**Tel qu'enregistré dans `hybrid_dry_run.json`** (acceptation de l'étape 1, faux client à réponses vides, zone de démonstration **non validée**) :

```json
{"id": "G509-0001", "cls": "intrusion", "anchor": [9, 10], "opened_s": 180.0, "pre_alert_at_s": 190.0,
 "verification": "not_confirmed", "windows": [18, 19],
 "notifications": [["pre_alert", 190.0], ["label", 194.0], ["update", 200.0]]}
```

**Le même incident, sous sa forme complète** (`registry.to_json()[0]`). Il est reproduit à l'identique en rejouant `data/meva/chain/hybrid_G509_0000-1200/chain.json` avec le même faux client (réponse vide en 4 s) ; aucune vidéo n'est décodée et rien n'est envoyé :

```json
{
 "id": "G509-0001", "cls": "intrusion", "camera": "G509", "cells": [9, 10],
 "opened_us": 180000000, "last_end_us": 200000000, "state": "open",
 "evidence": [
  {"window": 18, "rule": "R1", "start_us": 180000000, "end_us": 190000000, "cells": [9, 10], "source": "rule",
   "clock": {"window_end_us": 190000000, "local_decision_us": 190000000, "incident_us": 190000000},
   "confirmation": {"person": true, "t_us": 189800000, "confidence": 0.841, "detector": "rfdetr_nano_384",
                    "checked_us": [187200000, 184600000, 189800000]}},
  {"window": 19, "rule": "R1", "start_us": 190000000, "end_us": 200000000, "cells": [10], "source": "rule",
   "clock": {"window_end_us": 200000000, "local_decision_us": 200000000, "incident_us": 200000000},
   "confirmation": {"person": true, "t_us": 190200000, "confidence": 0.958, "detector": "rfdetr_nano_384",
                    "checked_us": [190200000]}}
 ],
 "pre_alert_at_us": 190000000, "verification": "not_confirmed",
 "acknowledged_by": null, "acknowledged_at_us": null,
 "anchor": [9, 10], "full_frame": false, "source": "rule", "follows": null,
 "clock": {"window_end_us": 190000000, "local_decision_us": 190000000, "sent_us": null, "response_us": null,
           "incident_us": 190000000, "displayed_us": null, "card_opened_us": null, "acknowledged_us": null},
 "notifications": [
  {"kind": "pre_alert", "at_us": 190000000, "key": null},
  {"kind": "label", "at_us": 194000000, "key": "G509|dry-run|180000000|v3", "label": "not_confirmed"},
  {"kind": "update", "at_us": 200000000, "key": null}
 ]
}
```

**La fenêtre 18 de ce rejeu** (`result["hybrid"]["windows"]`) :

```json
{"window": 18, "start_us": 180000000, "end_us": 190000000, "ready_us": 190000000, "reasons": ["V3", "R1"],
 "board": "6bc2f728c86aa606.jpg",
 "board_sha256": "ef30f0fbfffdfe4fa4ce9be74219ab82a6aa3b28b2a89cc4c3d0e84b3c6333cf",
 "regions": [{"name": "Z1", "box_source_px": [986, 605, 1466, 875], "cell": 10, "why": "R1", "cells": [10, 14]},
             {"name": "Z2", "box_source_px": [660, 631, 1140, 901], "cell": 9, "why": "active", "cells": [9]}]}
```

Lecture : un homme entre dans l'escalier interdit (cellules 9 et 10) pendant la fenêtre 180–190 s. RF-DETR Nano le voit à 189,8 s (confiance 0,841). La **pré-alerte part à 190 s**, sans modèle. La réponse (vide, faux client) arrive à 194 s et pose l'étiquette `not_confirmed` : l'incident reste ouvert et la pré-alerte reste. La fenêtre 19 s'y ajoute à 200 s (`update`). Les deux zooms Z1 et Z2 montrent le morceau R1 : la question porte donc deux clauses « FORBIDDEN ZONE ».

## 9. Ce qui manque encore pour l'écran

| Manque | Aujourd'hui | Proposition |
|---|---|---|
| **Image « avant »** d'un objet abandonné | n'existe pas : l'automate objet est l'étape 2 | un champ `before_frame_us` par pièce objet, et la ligne du zoom objet de la planche |
| **Phrase de Gemini pour une intrusion R1** | absente de l'incident : seule l'étiquette est notée. La phrase (`findings[].reason`, `summary`) n'existe que dans le journal des appels (`CallJournal`, par clé) | recopier `reason` et `summary` dans la notification `label` |
| **Heure de la réponse de Gemini pour une intrusion R1** | `clock.sent_us` et `clock.response_us` restent `null` ; l'heure n'est que dans `notifications[kind=label].at_us` | remplir `clock.response_us` à la première étiquette |
| **Chemin de la planche** | seulement le nom (`board`), par jointure sur `window` ; le dossier dépend du script ; une pièce R1 ne porte pas de `key` | ajouter `board` et `zoom` à chaque pièce, et un dossier de planches fixé par la session |
| **Zone en pixels sur l'image entière** | seulement des cellules de grille (`anchor`) ; rectangles des zooms dans `regions` | l'écran dessine les cellules de `anchor` sur la vue d'ensemble |
| **Début observable T0** | non produit (annotation, évaluation seulement) | rien à faire pour l'exploitation ; l'écran affiche `opened_us` comme « début de la fenêtre » |
| **Heure murale** | `clock_start_s` absent du résultat | recopier `clock_start_s` et le fuseau dans `result` |
| **Identifiant stable** | `G509-0001` repart à 1 à chaque registre ; deux sessions peuvent donner le même `id` | préfixer par la session : `"<caméra>-<session>-<n>"` |
| **État de la caméra** | le mode dégradé (« analyse indisponible »), les fenêtres non jugées et les morceaux non montrés sont dans le journal du rejeu (`log`), pas dans le registre | un canal « état caméra » séparé des incidents |
| **Signalements secondaires** | INTRUSION hors zone et OBJECT_LEFT hors candidat objet sont dans `log["outside_zone"]` et `log["object_hints"]` ; ARCHITECTURE.md 4.4 veut qu'ils soient visibles à la relecture | les rattacher à la fenêtre, affichés sur la fiche sans notification |
| **Objet non vérifié après 10 minutes** | codé, mais jamais déclenché (aucun candidat objet avant l'étape 2) | — |
| **Délai cible par classe** (15, 30, 60, 60 s) | dans ARCHITECTURE.md seulement, non signé | une table de configuration lue par l'écran |
| **Noms affichables** | classes en anglais (`person_down`…) | traduction côté écran |
| **Persistance du registre** | le registre est reconstruit à chaque rejeu ; seul le journal des appels est persistant | à décider avec l'étape 4 : l'écran ne doit pas perdre un acquittement au redémarrage |

## 10. Règles que l'écran doit respecter

1. Une pré-alerte s'affiche dès `pre_alert_at_us`, quelle que soit l'étiquette, présente ou à venir.
2. Seul `acknowledge` clôt un incident, avec le nom de l'opérateur.
3. `not_confirmed` n'est pas une fermeture : l'incident reste dans la file.
4. Pré-alerte, alerte, mise à jour, étiquette et acquittement sont des événements distincts à l'écran.
5. L'écran enregistre `displayed` à l'affichage réel et `card_opened` à l'ouverture de la fiche. Sans ces deux valeurs, ni le délai d'alerte ni le coût humain ne se mesurent.
