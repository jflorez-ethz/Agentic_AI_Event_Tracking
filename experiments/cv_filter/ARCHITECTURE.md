# Architecture, version 1 : chemin hybride (V3, règles locales, planche, Gemini)

Date : 2 décembre 2026. Remplace la version du 28 novembre (`45abc5a`).
Ce document ne change aucun code. Rien n'a été envoyé pour l'écrire.

**Sources.** JOURNAL.md, GEMINI_TESTS.md, R2_STILL.md, R2_PERSON.md, I9_FEASIBILITY.md, MEVA_CEILING.md, `gemini_first_calls.json`, `gemini_second_batch.json`. Chaque chiffre renvoie à l'un d'eux.

**Étiquettes.** [M] mesuré. [S] débit extrapolé de 20 minutes par caméra. [C] calculé à partir de chiffres mesurés et d'un tarif. [E] estimé ou proposé, sans mesure. [B] vérifié à l'œil.

## Résumé

1. **Toutes les fenêtres que V3 envoie deviennent une planche (une image) jugée par Gemini Flash** : 0,00186 $ par appel en 2026, 0,00371 $ dès janvier 2027 [M, 28 appels].
2. **Les règles locales ne décident plus seules, sauf R1.** R1 (zone interdite) garde sa pré-alerte immédiate, avant tout appel ; une réponse de Gemini l'étiquette et ne la retire jamais.
3. **R2 (immobilité) n'alerte pas : il aiguille.** Avec une personne dans la zone, c'est un candidat PERSON_DOWN ; sans personne depuis 60 s, un candidat OBJECT_LEFT, plafonné par heure et par caméra.
4. **Le triage local par petit modèle vision-langage est abandonné en version 1** : 11,8 s par planche sur ce CPU [M].
5. **Coût par caméra-heure, toutes fenêtres V3 [S]** : 0,11 à 0,12 $ sur caméra calme et 0,62 à 0,66 $ sur caméra chargée en 2026 ; le double en 2027, soit 80 à 85 % de l'opérateur (1,56 $) sur caméra chargée.
6. **Gemini sur 28 planches choisies à la main** : 20 sur 28 au total ; lot 2 : 11 sur 18 brut, 11 sur 12 sur les planches valides. Intrusions et chutes passent ; objets abandonnés et bagarres ne sont pas validés.
7. **Ce qui n'est pas mesuré pèse plus que ce qui l'est** : le taux de fausses alertes de Gemini sur les fenêtres ordinaires d'une caméra chargée, les bagarres, la nuit, le délai de bout en bout.

## 1. Ce qui change depuis `45abc5a`, et pourquoi

| Version du 28 novembre | Version 1 | Raison |
|---|---|---|
| Triage local (option L) avant tout appel payant | **Abandonné** | Qwen3-VL-2B : 9,3 à 14,1 s par planche, toute la machine prise ; il décrit un homme qui marche comme « couché ». SmolVLM inutilisables. Quantification 8 bits PyTorch : 0 juste sur 10 (I9_FEASIBILITY.md) |
| Triage Lite (score 0 à 3), puis vérification Flash sur 20 images (0,0246 $) | **Un seul étage : Flash sur la planche** (0,00186 $) | La planche Flash est mesurée, lisible, et 13 fois moins chère que le regard vidéo (GEMINI_TESTS.md §8) |
| Seuls les candidats des règles et les doutes vont au modèle | **Toutes les fenêtres V3** | Par les règles seules, 0 des 14 événements CAVIAR connus atteint Gemini ; V3 envoie une fenêtre près des 14 (`caviar_reach.json`) |
| R2 ouvre un incident verrouillé | **R2 aiguille vers Gemini** | R2 ne bat le hasard sur aucune caméra chargée, avec ou sans détecteur (0 variante sur 48) ; 17 de ses 20 signalements vus à l'œil sont faux (R2_STILL.md, R2_PERSON.md) |
| Budget de vérification de 0,60 $/h, incident « caméra saturée » | **Compteur d'appels ; plafond sur les seuls candidats OBJECT_LEFT** | Le volume est borné par construction : une fenêtre, un appel, 360 par heure au plus |
| Audit à 1 % par le modèle complet | **Plus tard** | Non indispensable à la démo ; reste nécessaire avant tout déploiement |

**Ce qui reste valable, sans changement :**
- V3 figé (384 px, grille 4×4, seuils 0,004 et 0,032), vérifié par `i1_check.py` à chaque étape.
- La planche de 1440×1080 : 3 régions natives au plus et la vue d'ensemble, à 3 instants.
- Le registre : fusion par ancre, **seul l'opérateur clôt un incident**, une réponse de modèle n'est qu'une étiquette.
- Le critère de jugement : incidents métier reçus par l'opérateur dans le délai, pour un coût total qui compte le temps humain (0,139 $ par alerte relue : 20 s [E] à 25 $/h).
- Les délais métier proposés, **toujours non signés par une personne du métier** : intrusion 15 s, agression 30 s, chute 60 s, objet 60 s après éligibilité. La présence prolongée (rôdeur) reste hors version 1.

## 2. Flux

```mermaid
flowchart TD
    CAM["Caméra"] --> E1["E1 Signaux V3 (local)<br/>mouvement et changement par cellule 4x4, toutes les 200 ms"]
    E1 --> E2["E2 Fenêtre de 10 s, décision V3 (local)"]
    E1 --> E3["E3 Immobilité R2 (local)<br/>mémoire 60 s, durée 30 s"]
    E2 --> R1{"R1 : cellule active<br/>en zone interdite ?"}
    R1 -- "oui" --> PRE["Pré-alerte immédiate<br/>sans attendre Gemini"]
    E3 --> AIG{"Aiguillage R2<br/>RF-DETR Nano (local)"}
    AIG -- "personne dans la zone" --> CP["Candidat PERSON_DOWN"]
    AIG -- "personne absente depuis 60 s" --> CO["Candidat OBJECT_LEFT<br/>plafond par heure et par caméra"]
    AIG -- "ni l'un ni l'autre" --> ATT["En attente, visible au registre"]
    E2 -- "fenêtre envoyée par V3" --> PL["E4 Planche (local)<br/>1 image 1440x1080"]
    R1 -- "oui" --> PL
    CP --> PL
    CO --> PL
    E2 -- "fenêtre fermée, sans candidat" --> RIEN["Rien n'est envoyé"]
    PL --> G["E5 Gemini Flash (payant)<br/>1 appel par fenêtre, question selon la règle<br/>ordre : R1, R2, V3"]
    G -- "verdict autre que NOTHING" --> REG["E6 Registre d'incidents (local)"]
    G -- "NOTHING" --> J["Journal"]
    PRE --> REG
    G -. "étiquette seulement" .-> PRE
    REG --> FILE["E7 File opérateur<br/>seul l'opérateur clôt"]
```

## 3. Étages

| Étage | Entrée | Sortie | Lieu | État |
|---|---|---|---|---|
| E1 Signaux | image grise 384 px, toutes les 200 ms | mouvement et changement, 16 valeurs par cellule | local | construit (`activity_filter.py`) |
| E2 Fenêtre | 10 s de signaux | décision V3 : `activity`, `still_change`, `pre_buffer` | local | construit, figé |
| E3 Immobilité | image grise | morceaux immobiles de 4 cellules au plus | local | construit (`stillness.py`) |
| Règles et aiguillage | fenêtres, morceaux, zone de la caméra, détecteur | candidats `{classe, cellules, règle, fenêtre}` ; pré-alerte R1 | local | R1 et confirmations construits (`incidents.py`) ; **aiguillage à construire** |
| E4 Planche | fenêtre, images natives | un JPEG 1440×1080, identique à chaque exécution | local | construit (`planche.py`) ; **image « avant » à ajouter** pour OBJECT_LEFT |
| E5 Gemini | la planche et une question fixe par règle | JSON `{verdict, region, reason}`, 5 verdicts | payant | client et question v2 construits (`triage_gemini.py`) ; **mode « toutes les fenêtres V3 » à construire** |
| E6 Registre | pré-alertes R1, verdicts de Gemini | incident `{id, classe, caméra, cellules, état, étiquette, pièces}` | local | construit pour R1 et R2 ; **ouverture sur verdict Gemini à construire** |
| E7 File opérateur | incidents | fiche : classe, zone, planche, étiquette ; acquittement horodaté | local | **non construit** |

**Ce qui quitte la machine :** une image JPEG et une question par appel. Jamais de vidéo ni d'audio.
Des planches MEVA et CAVIAR ont déjà été envoyées, par Christian (lots 1 et 2). Envoyer une image CHAD demande son accord explicite.

## 4. Règles de décision

### 4.1 Quelles fenêtres partent, et dans quel ordre

- **Une fenêtre donne un appel au plus**, soit 360 par caméra-heure au plus, hors candidats OBJECT_LEFT.
- Part toute fenêtre que V3 envoie, et toute fenêtre qui porte un candidat R1 ou R2, même si V3 l'avait fermée (une planche est déjà composée pour chaque candidat, `93b4117`).
- **Ordre de service : R1, puis R2, puis V3 seul.**
- **La question dit quelle règle a signalé les zooms.** C'est la leçon du lot 1 : sans cela, deux personnes qui marchent dans l'escalier interdit sont jugées « rien d'anormal » ; la question v2 corrige ce cas (S01).
  - Fenêtre avec candidat : la question v2 de la règle (`R1` ou `R2`), plus l'indication de classe pour R2 (personne immobile ou objet laissé).
  - Fenêtre V3 seule : la question `V3` (FIGHT, PERSON_DOWN, OBJECT_LEFT ou NOTHING).
  - Fenêtre qui porte plusieurs candidats : un seul appel, avec la question du candidat le plus prioritaire.

### 4.2 R1 : zone interdite

- Une cellule active dans le masque interdit, à l'horaire interdit, ouvre un incident et envoie la **pré-alerte à la fin de la fenêtre**, sans appel à Gemini.
- **Option par caméra : confirmation par RF-DETR Nano** (local, 181 ms par découpe [M]). Elle écarte les véhicules : les 7 fenêtres de la camionnette de G301 sont rejetées, la personne de G509 est gardée [M]. Désactivée par défaut ; activée pour la démo.
- La planche part ensuite à Gemini, en premier. La réponse devient une étiquette : INTRUSION donne « confirmé », tout le reste « non confirmé ».
- **L'étiquette ne change ni l'état de l'incident ni la pré-alerte** (`apply_answers`, test `test_a_nothing_from_gemini_on_an_r1_incident_keeps_the_pre_alert_and_the_incident_open`).

### 4.3 R2 : aiguillage selon le détecteur

R2 reste en mode triage sur toutes les caméras : il ne crée aucun incident seul.
Le booléen `r2_confirm` est remplacé par un aiguillage à trois sorties (GEMINI_TESTS.md §11).

| Ce que voit RF-DETR Nano dans le morceau immobile | Sortie | Suite |
|---|---|---|
| Une personne, sur deux images à 10 s d'écart | candidat `immobile_person` | question R2 ; PERSON_DOWN ouvre un incident, NOTHING va au journal |
| Aucune personne dans le morceau ni ses voisines, sans interruption depuis 60 s | candidat `object_left` | question R2 avec l'indication « objet » ; la première image de la planche est remplacée par une image d'avant le début de l'immobilité ; OBJECT_LEFT ouvre un incident |
| Ni l'un ni l'autre | attente | rien n'est jeté : le morceau reste visible au registre |

- **Plafond des candidats `object_left` : 12 appels par caméra-heure [E]**, sur un compteur glissant de 3 600 s. Raison : un morceau immobile sans personne est exactement la fausse alerte typique de R2 (herbe, sol vide, fantômes : 17 sur 20 [B]).
  - La valeur 12 est une proposition. Elle se fixe après un comptage à blanc sur les caméras de développement.
  - Au-delà du plafond, le candidat n'est pas envoyé ; il reste au registre, marqué « non envoyé », et il est compté. Aucun abandon silencieux.
  - Coût du plafond plein : 0,022 $/h en 2026, 0,045 $/h en 2027 [C].
- Le chemin « personne » existe déjà sous la forme de `r2_confirm`. Le chemin « objet », le minuteur et l'image « avant » sont à construire.

### 4.4 Ce qui ouvre un incident

| Source | Ouverture | Alerte à l'opérateur |
|---|---|---|
| R1 | à la fin de la fenêtre, sans modèle | pré-alerte immédiate ; l'étiquette de Gemini s'ajoute ensuite |
| Candidat R2, personne | sur verdict PERSON_DOWN | à la réponse de Gemini |
| Candidat R2, objet | sur verdict OBJECT_LEFT | à la réponse de Gemini |
| Fenêtre V3 seule | sur tout verdict autre que NOTHING | à la réponse de Gemini |

- **Fusion :** même caméra, même classe, moins de 60 s d'écart : un seul incident.
- **Clôture :** acquittement humain, horodaté. Aucun modèle ne clôt.
- **Réponse invalide, délai dépassé ou panne :** la fenêtre est marquée « non jugée » et comptée. Une pré-alerte R1 n'en dépend pas. Si les échecs durent, une seule alerte technique « analyse indisponible » par caméra, plutôt qu'une alerte par fenêtre.

## 5. Coûts

### 5.1 Coût d'un appel [M]

Moyenne sur les 28 appels des deux lots (`gemini-3.6-flash`, réflexion `LOW`, sortie plafonnée à 1 024 jetons) :

| Poste | Jetons | Part du coût de l'appel |
|---|---:|---:|
| Entrée (image : 1 120 ; question : 60 à 125) | 1 220 | 49 % |
| Réflexion | 216 | 44 % |
| Réponse visible | 35 | 7 % |

- **0,00186 $ par appel en 2026** (0,75 $ et 3,75 $ par million de jetons), **0,00371 $ dès janvier 2027** (tarif doublé).
- Total facturé pour les 28 appels : 0,05194 $.
- Délai de réponse : 4,0 s en moyenne au lot 1 ; de 2,7 à 8,1 s au lot 2 [M].

### 5.2 Par caméra-heure, toutes les fenêtres V3 [S]

Appels : fenêtres envoyées par V3 en 20 minutes, multipliées par 3 (GEMINI_TESTS.md §9). Opérateur : 1,5625 $ par caméra-heure (25 $/h sur 16 écrans).

| Caméra | Appels/h | 2026 ($/h) | Part de l'opérateur | 2027 ($/h) | Part de l'opérateur |
|---|---:|---:|---:|---:|---:|
| G509 (calme) | 63 | 0,117 | 7 % | 0,234 | 15 % |
| G301 (calme) | 57 | 0,106 | 7 % | 0,211 | 14 % |
| G299 (gymnase) | 336 | 0,623 | 40 % | **1,246** | **80 %** |
| G341 (chargée) | 357 | 0,662 | 42 % | **1,324** | **85 %** |

**Ce que ce tableau ne contient pas :**
- **Le temps de l'opérateur.** Chaque alerte relue coûte environ 0,139 $ [E]. Sur une caméra chargée en 2027, la marge sous l'opérateur est de 0,24 à 0,32 $/h : **deux à trois fausses alertes par heure la consomment.** Le taux de fausses alertes du chemin hybride n'est pas mesuré (section 7).
- **Les jetons du gymnase.** Sur les 5 planches du gymnase, la réflexion moyenne est de 221 jetons, deux réponses n'en rapportant aucun ; les trois autres vont de 163 à 391. L'échantillon est trop petit pour corriger la moyenne, dans un sens ou dans l'autre.
- Les candidats `object_left` : 0,045 $/h au plus en 2027, au plafond de 12.
- Le calcul local (V3, immobilité, RF-DETR Nano) : il tient sur ce CPU, son coût n'est pas chiffré.
- Les reprises après erreur, et un audit.

**Lecture.** Sur caméra calme, le chemin coûte 7 à 15 % de l'opérateur. Sur caméra chargée, il reste dessous, mais sans marge en 2027 : aucun filtre de mouvement ne peut y réduire le volume (un filtre parfait envoie encore 76 à 91 % des fenêtres, MEVA_CEILING.md). La seule réserve connue est le coût par appel (section 8).

## 6. Résultats Gemini par type d'événement [M]

28 planches, choisies à la main. **Ce sont des cas, pas des taux.**

| Type | Lot 1 (question v1) | Lot 2 (question v2), brut | Lot 2, planches valides | Les deux lots, brut |
|---|---:|---:|---:|---:|
| Intrusion | 5 sur 6 | 3 sur 3 | 3 sur 3 | **8 sur 9** |
| Candidat sans rien à signaler | 4 sur 4 | 4 sur 5 | 4 sur 4 | **8 sur 9** |
| Chute (CAVIAR) | — | 3 sur 4 | 3 sur 4 | **3 sur 4** |
| Objet abandonné (CAVIAR) | — | 1 sur 5 | 1 sur 1 | **1 sur 5** |
| Bagarre (CAVIAR) | — | 0 sur 1 | aucune | **0 sur 1** |
| **Total** | **9 sur 10** | **11 sur 18** | **11 sur 12** | **20 sur 28** |

- **« Planche valide »** : l'événement y est visible et la réponse attendue tient. Six planches du lot 2 sont écartées après examen [B] :
  - 4 mauvaises planches : S13, S14, S17 (objet de 5 à 15 pixels ou invisible) et S18 (la bagarre n'apparaît qu'au dernier instant) ;
  - 2 réponses attendues discutables : S04 (un sac sur les gradins du gymnase) et S15 (le propriétaire reste dans le champ).
- **La seule erreur de Gemini sur planche valide est S09** : la personne est au sol à un instant sur trois, puis se relève.
- **Le seul raté d'intrusion vient de la question v1** ; la v2 le corrige (S01).
- **Le score sur planches valides ne dit pas que les objets et les bagarres marchent.** Il dit que l'échec vient de la planche, et la planche fait partie du système : aujourd'hui, un objet abandonné ou une bagarre a peu de chances d'être signalé.
- **Sur les 5 planches du gymnase, Gemini répond deux fois OBJECT_LEFT** (S04, S08) pour des affaires posées au milieu du public. C'est le signe le plus net d'un risque de fausses alertes sur caméra chargée.

## 7. Limites connues

| Limite | État | Ce qui la lèverait |
|---|---|---|
| **Fausses alertes sur les fenêtres ordinaires d'une caméra chargée** | jamais mesuré ; 2 OBJECT_LEFT sur 5 planches du gymnase | un rejeu payant de 20 minutes de G299 par le chemin hybride (étape 3 du plan) |
| **Bagarres** | un seul cas, mal cadré (0 sur 1) ; aucune règle locale ne les vise | CHAD, après l'étiquetage par l'équipe et avec l'accord de Christian pour l'envoi |
| **Objets abandonnés** | non validés (1 sur 5) ; l'aiguillage « objet » n'est pas construit ; non validable sur CAVIAR (8 des 9 événements à moins de 30 s de la fin du clip) | des séquences longues avec dépôt ; l'image « avant » sur la planche |
| **Nuit et infrarouge** | jamais testés ; MEVA est de jour | une collecte nocturne |
| **Caméras chargées en 2027** | 80 à 85 % de l'opérateur avant tout temps humain | section 8 ; à défaut, la version 1 ne se justifie économiquement que sur caméra calme |
| Chutes | 3 sur 4, sur des planches construites à la main à l'instant de la chute | les mêmes clips rejoués par le vrai chemin (étape 3) ; CHAD |
| Délai d'alerte de bout en bout | non mesuré ; fenêtre de 10 s, puis environ 4 s de réponse | l'étape 5 du plan |
| Petites personnes (moins de 52 px) | détection non mesurée | une vérité terrain sur les caméras chargées de test |
| Zones interdites | zones de démonstration seulement, non validées | une personne du métier |
| Délais et charge acceptable | proposés, non signés | une personne du métier |
| Échantillons | 28 appels ; 20 minutes par caméra | davantage d'heures et de cas par classe |
| Rôdeur | hors version 1 | un vrai suivi |

## 8. Piste d'économie : réduire la réflexion de Gemini

**Constat [M].** La réflexion fait 216 des 251 jetons de sortie d'un appel moyen, soit 86 % de la sortie et 44 % du coût.
Elle varie de 59 à 707 jetons ; 24 appels sur 28 sont entre 59 et 404, et 2 n'en rapportent aucun. Ces deux-là sont justes (S02, S07).

**Gain maximal [C].** Sans aucune réflexion, l'appel coûterait 0,00105 $ en 2026 et 0,00209 $ en 2027.
G341 passerait de 1,324 à 0,75 $/h en 2027, soit de 85 % à 48 % de l'opérateur ; G299 de 1,246 à 0,70 $/h.
C'est une borne : le niveau le plus bas ne garantit pas zéro jeton de réflexion.

**Risque.** Les cas difficiles sont ceux où la réflexion est longue (S10, chute : 437 ; S16, objet : 362 ; tous deux justes). Moins de réflexion peut faire perdre exactement ces cas.

**Comment le tester.** Le code fixe aujourd'hui `thinking_level="LOW"` (`GeminiTriage`). Vérifier d'abord dans la documentation du modèle quel niveau inférieur il accepte (`MINIMAL`, ou un budget de réflexion en jetons) : je ne l'ai pas vérifié pour `gemini-3.6-flash`.

1. **Figer le plan avant l'envoi** (`gemini_thinking_plan.json`) : les planches, les réponses attendues déjà écrites, les critères ci-dessous.
2. **Mêmes planches, même question v2, deux niveaux.** Les 27 planches distinctes des deux lots (la planche 4 du lot 1 est S01), empreintes SHA-256 vérifiées, envoyées une fois en `LOW` et une fois au niveau minimal : 54 appels, environ 0,08 $ [E].
   - Le second passage en `LOW` sert de témoin : il dit combien de réponses changent d'un envoi à l'autre sans rien modifier. Sans lui, un écart d'une réponse ne s'interprète pas.
3. **Critères, par planche et non en moyenne :**
   - aucune réponse INTRUSION ou PERSON_DOWN juste en `LOW` ne devient fausse au niveau minimal ;
   - pas plus de désaccords avec `LOW` que le témoin n'en montre avec lui-même ;
   - pas plus de verdicts d'alerte sur les planches « rien à signaler » ;
   - 100 % de sorties valides au schéma.
   - Sont rapportés : jetons de réflexion, coût et délai par appel.
4. **Ce que le test peut conclure.** Un échec suffit à écarter le niveau minimal. Un succès ne prouve pas l'équivalence : avec une vingtaine de positifs et aucun écart, un taux de perte de 14 % reste compatible [C].
5. **Donc, en cas de succès, déployer par étapes :**
   - niveau minimal sur les fenêtres V3 seules, qui font le volume ; `LOW` conservé sur les candidats R1 et R2, peu nombreux ;
   - refaire la comparaison appariée sur le lot CHAD (chutes et bagarres réelles) avant de la tenir pour acquise.

**Autres pistes, non étudiées ici :** Flash-Lite sur la planche (jamais appelé) ; résolution d'image inférieure (l'image fait 45 % du coût, mais les zooms existent pour le détail).

## 9. Plan d'implémentation jusqu'à la démo du 11 décembre

Règles pour toutes les étapes : V3 figé, `i1_check.py` et la suite complète verts, un commit par étape avec JOURNAL.md, aucun appel payant sans que Christian tape `send`.
La démo montre : une intrusion sur G509 (zone de démonstration), une chute CAVIAR, la file opérateur.

| # | Étape | Qui | Test d'acceptation | Pour la démo |
|---|---|---|---|---|
| 1 | **Chemin hybride** : `plan_calls` en mode « toutes les fenêtres V3 », ordre R1, R2, V3, une fenêtre par appel, question selon la règle ; incident ouvert sur verdict de Gemini pour les fenêtres V3 seules | Opus | À blanc (faux client), sur 20 minutes : G509 avec zone de démo donne 21 fenêtres V3, G299 en donne 112, plus les fenêtres candidates que V3 avait fermées, comptées à part ; jamais deux appels pour une fenêtre. La pré-alerte de G509 reste à 190 s et survit à un NOTHING. Deux exécutions identiques | indispensable |
| 2 | **Aiguillage R2** : `r2_route` (personne, objet, attente), minuteur « sans personne depuis 60 s », plafond de 12 par heure, image « avant » sur la planche | Opus | Tests synthétiques : personne présente → `immobile_person` ; absente 60 s → `object_left` ; absente 59 s → attente, visible au registre ; le 13e candidat de l'heure est marqué « non envoyé » et compté. Comptage à blanc des candidats `object_left` par heure sur G509, G301, G299, G341 | **plus tard** (la démo ne montre pas d'objet ; le chemin « personne » existe déjà par `r2_confirm`) |
| 3 | **Lot 3, payant : le chemin hybride rejoué en vrai.** 20 minutes de G509 (zone de démo, confirmation R1), 20 minutes de G299, et les 4 clips de chute CAVIAR, par le vrai chemin. Environ 160 appels, 0,3 $ [E] ; plan et réponses attendues figés avant | Christian (`send`) | Intrusion de G509 étiquetée « confirmé », pré-alerte inchangée. Au moins 3 des 4 chutes donnent PERSON_DOWN sur une planche composée par la chaîne, pas à la main. Verdicts d'alerte comptés par caméra-heure sur G509 et G299, chacun regardé à l'œil. Coût par appel et délai rapportés, par caméra | indispensable |
| 4 | **Écran opérateur minimal** : file des incidents (classe, caméra, planche, étiquette), acquittement | Joshua | Sur le rejeu de G509 : la pré-alerte s'affiche avant l'étiquette de Gemini ; un NOTHING ne la retire pas ; l'acquittement clôt l'incident avec son horodatage ; rien d'autre ne le clôt | indispensable |
| 5 | **Répétition de bout en bout**, pour le point d'équipe du 9 décembre : G509, une chute CAVIAR, la file | équipe | Deux répétitions donnent les mêmes incidents. Délai mesuré de l'événement à l'affichage, pour la pré-alerte et pour l'alerte venue de Gemini | indispensable |
| 6 | **Vidéo de 5 minutes et rendu** | équipe | Toute l'équipe apparaît ; chaque chiffre dit vient de ce document ou de JOURNAL.md ; les limites de la section 7 sont dites | indispensable |
| 7 | Test de la réflexion minimale (section 8) | Christian (`send`) | Les quatre critères de la section 8 | **plus tard** ; à joindre au lot 3 si le temps le permet |
| 8 | CHAD : étiquetage, `chad_eval_plan.json`, puis lot Gemini sur chutes et bagarres | équipe, puis Christian (accord explicite pour envoyer des images CHAD) | Par classe : nombre de cas, justes, intervalle ; les bagarres sortent de « non testé » | **plus tard** |
| 9 | Validation des objets abandonnés sur des séquences longues | — | Rappel et fausses alertes par heure, comparés au hasard (vérité décalée) | **plus tard** |
| 10 | Signature métier (zones, délais, charge), audit des fenêtres fermées, nuit, Flash-Lite, modèle local en GGUF | — | — | **plus tard** |

**Si l'étape 3 échoue :**
- *Les chutes ne passent pas par le vrai chemin* (la planche de la chaîne ne montre pas la personne au sol) : la démo montre l'intrusion par le chemin complet, et la chute sur une planche du lot 2, présentée comme telle.
- *G299 produit plusieurs fausses alertes par heure* : la démo et le dossier économique se limitent aux caméras calmes, et le dire.

## 10. Questions ouvertes

| Question | Ce qui la trancherait |
|---|---|
| Combien de fausses alertes par heure sur une caméra chargée ? | étape 3 |
| La planche composée par la chaîne montre-t-elle une chute aussi bien que celle centrée à la main ? | étape 3 |
| La réflexion minimale garde-t-elle la justesse ? | étape 7, puis CHAD |
| Quel plafond pour les candidats `object_left` ? | comptage à blanc de l'étape 2 |
| Gemini reconnaît-il une bagarre sur une planche de 10 s ? | étape 8 |
| La question V3 doit-elle dire que des affaires posées près de leurs propriétaires sont normales (S04, S08) ? | une question v3, testée sur les planches du gymnase |
| Combien de temps prend une relecture d'alerte ? | une mesure avec l'écran de l'étape 4 |
