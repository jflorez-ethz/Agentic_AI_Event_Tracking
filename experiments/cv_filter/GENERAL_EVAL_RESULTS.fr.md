# Évaluation générale de la version 1 : résultats

3 décembre 2026. Système gelé `v1-gel` (commit `83f835a`), envoi lancé par Christian, résultats calculés sur ce même commit (`047d548`). Rien n'a été changé dans le système après lecture des résultats.
Sources : `general_eval_report.md`, `general_eval_results.json` ; analyse des échecs : `general_eval_analysis.json` (`general_eval_analysis.py`, aucun appel). Critères fixés d'avance : ARCHITECTURE.md 15.6 et 15.7. Version anglaise, pour l'équipe : `GENERAL_EVAL_RESULTS.md`.

## Résumé

1. **Personne au sol : réussite.** 58 sur 60 signalées dans le délai (96,7 %, intervalle 91,7–100 %), en 6,5 s en médiane, sur des caméras jamais vues.
2. **Bagarre : échec.** 43 sur 60 (71,7 %, intervalle 60–83 %). Surtout parce que Gemini voit « une personne au sol » au lieu d'une bagarre, ou parce que la bagarre se passe entre les trois instants de la planche.
3. **Coût sur caméra calme : réussite.** 0,63 $ par caméra-heure en 2027, relecture comprise, contre 1,56 $ pour un opérateur. Fausses alertes : 0,93 par heure, verdict indéterminé (seuil : 2).
4. **Non évalués :** objet abandonné (1 seul cas) et intrusion (démo seulement). Caméra chargée : une seule (G424), donc indéterminé.
5. **Technique solide :** 1 230 appels, 1,91 $ dépensés, 0 plantage, 3 réponses sur 1 230 au-delà de 15 s.

## 1. Verdicts par classe et par source

Rappel = part des événements signalés dans le délai de leur classe (bagarre 30 s, personne au sol 60 s). Le délai est compté du début annoté de l'événement jusqu'à l'arrivée de l'incident dans le registre (réponse de Gemini comprise, affichage non compris).

| Classe | Source | Événements | Signalés à temps | Part | Intervalle 95 % | Délai médian | Pire délai | Verdict |
|---|---|---:|---:|---:|---|---:|---:|---|
| **Personne au sol** | toutes | 60 | 58 | 96,7 % | 91,7–100 % | 6,5 s | 12,4 s | **réussite** |
| | Le2i | 49 | 48 | 98,0 % | 93,9–100 % | 6,2 s | 11,6 s | |
| | CHAD | 11 | 10 | 90,9 % | 72,7–100 % | 7,4 s | 12,4 s | |
| | UCF-Crime (hors quota, à part) | 36 | 28 | 77,8 % | — | — | — | non compté |
| **Bagarre** | toutes | 60 | 43 | 71,7 % | 60,0–83,3 % | 12,3 s | 28,4 s | **échec** |
| | UCF-Crime Fighting | 24 | 18 | 75,0 % | 58,3–91,7 % | 9,1 s | 23,3 s | |
| | UCF-Crime Assault | 24 | 18 | 75,0 % | 58,3–91,7 % | 14,1 s | 28,4 s | |
| | CHAD | 12 | 7 | 58,3 % | 33,3–83,3 % | 12,5 s | 15,2 s | |
| Objet abandonné | ABODA | 1 | 0 | — | — | — | — | non évalué (moins de 5 cas) |
| Intrusion | — | — | — | — | — | — | — | non évaluée (démo G509 seulement) |
| Incendie | — | — | — | — | — | — | — | non couvert |

Règle de verdict (15.7) : réussite si la part atteint 90 % et la borne basse 75 % ; échec si la borne haute est sous 90 % ; sinon indéterminé.

## 2. Fausses alertes et coût (base normale)

Vidéos sans incident, de bout en bout. Coût : jetons réellement facturés. La relecture compte 20 s d'opérateur par alerte, à 25 $ de l'heure.

| Strate | Durée | Fausses alertes | Par heure | Verdict (≤ 2/h) | Coût 2026 | Coût 2027 sans relecture | Coût 2027 avec relecture | Verdict (< 1,56 $/h) |
|---|---:|---:|---:|---|---:|---:|---:|---|
| Calme : MEVA G300, G328, G331, G638, G326 ; UCF normales ; CHAD normales | 2,15 h | 2 | 0,93 (0–2,64) | indéterminé | 0,25 $/h | 0,50 $/h | **0,63 $/h** (0,43–1,01) | **réussite** |
| Chargée : MEVA G424 | 0,33 h | 1 | 3,0 | indéterminé (une caméra) | 0,50 $/h | 1,00 $/h | 1,41 $/h | indéterminé |

Les 3 fausses alertes : une « bagarre » sur G300 (deux personnes derrière des branches), une « bagarre » sur G424 (deux personnes près d'une voiture) et une « personne au sol » dans une vidéo normale UCF. Elles n'ont pas été revues à l'œil.

**Dépense réelle :** 1,91 $ pour 1 230 appels (0,0016 $ par appel), pour 6,99 $ garantis et un plafond de 12 $. Le pilote avait coûté 0,23 $.

**Technique :** 1 229 réponses valides. Une réponse est coupée : la réflexion a épuisé le plafond de 1 024 jetons de sortie (G331). 3 réponses sont arrivées au-delà de 15 s (G424, de 15,5 à 26,5 s). 4 fenêtres non jugées, 0 plantage. Délais de réponse : médiane 3,1 s, p99 7,1 s.

## 3. Pourquoi 17 bagarres ont été ratées

Planches et réponses de Gemini vues une par une. Aucune correction n'est faite sur la version 1.

| Cause | Nombre | Vidéos | Ce qu'on voit |
|---|---:|---|---|
| **Classée PERSON_DOWN au lieu de FIGHT** | 6 | Fighting031, Assault028, Assault038 ; Fighting019, Assault007, Assault027 | Gemini décrit la victime au sol, pas les coups. Une alerte « personne au sol » part à temps au bon endroit. Dans les trois derniers cas, FIGHT arrive aussi, mais après 30 s. |
| **Alerte trop tardive** | 3 | Fighting015 (+4,0 s), Fighting035 (+3,0 s), Assault004 (+1,5 s) | La bagarre est reconnue dans la fenêtre suivante, quelques secondes après la limite de 30 s. Les débuts annotés par IA sont précis à ±4 s environ. |
| **Visible mais pas reconnue : l'action tombe entre les 3 instants de la planche** | 6 | CHAD 1_083_1, 4_099_1, 2_077_1, 1_081_1, 3_096_1 ; UCF Fighting012 | Les bagarres CHAD sont jouées et durent 3 à 7 s : la planche montre l'avant ou l'après (des gens qui courent, deux personnes proches). Fighting012 est filmée derrière une porte vitrée. |
| **Trop petite ou trop sombre** | 1 | Assault017 | Nuit, noir et blanc, silhouettes de quelques pixels. |
| **Hors des fenêtres envoyées par V3** | 0 | — | Le filtre local n'a fermé aucune fenêtre de bagarre. |
| **Autre : erreur de notre outil de découpe** | 1 | Fighting024 | La découpe dure 5 s au lieu de 120 s (flux vidéo source mal formé) : le système n'a jamais vu la bagarre annotée. |

**À titre d'information (le verdict reste « échec ») :**
- sans l'erreur de découpe : 43 sur 59 (72,9 %) ;
- en comptant toute alerte, quelle que soit sa classe, partie dans le délai : 49 sur 60 (81,7 %).

Ces deux chiffres restent sous 90 %.

**Les 2 chutes ratées :**
- **Le2i Coffee_room_02, video (50)** : l'annotation d'origine dit « chute de l'image 1 à l'image 1 », une chute de durée nulle. Sur les planches vues, la personne reste debout, et Gemini l'a décrite debout sur les 6 fenêtres. C'est très probablement une vidéo sans chute mal annotée. La même annotation sur video (52) recouvre une vraie chute, que le système a signalée. Sans ce cas : 58 sur 59.
- **CHAD 2_071_1** : la personne au sol n'apparaît sur aucune image de la planche. Les zooms suivent une voiture qui passe ; la personne est peut-être cachée derrière les voitures garées. La classe de ce segment vient de l'annotation par IA.

## 4. Les 136 incidents sans événement correspondant

Sur les découpes du rappel, 136 incidents ne correspondent à aucun événement de la vérité. Ils ne comptent pas dans les fausses alertes, qui se mesurent sur la base normale. Classement automatique des 136, puis contrôle à l'œil d'un échantillon de 30 tiré avec la graine 20261208 :

| Catégorie | Les 136 | Échantillon de 30 |
|---|---:|---:|
| Doublon zoom et image entière (V) : le même constat sur les deux | 112 | 22 |
| Même événement signalé une seconde fois (autre ancre, ou après une pause de 60 s) | 9 | 2 |
| Vrai événement annoté, mais d'une autre classe ou hors quota (par exemple une chute pendant une bagarre) | 11 | 5 |
| Aucun événement annoté à cet endroit | 4 | 1 |

Les 6 incidents qui ne recouvrent aucun événement annoté (les 4 ci-dessus et une paire zoom/V), vus à l'œil :
- 3 sont des événements réels non annotés : une vraie bagarre dans la découpe erronée de Fighting024, et deux personnes encore au sol après la bagarre (Fighting019, Fighting031) ;
- 2 sont ambigus : une paire zoom/V dans Fighting046, une agitation dans la fumée après l'attaque ;
- 1 est une vraie fausse alerte : Fighting040.

S'y ajoute un cas de la troisième catégorie : dans ABODA video5, un geste entre deux personnes a été pris pour une bagarre.

**Bilan :** 97 à 98,5 % de ces incidents portent sur une scène réelle. Seuls 2 à 4 sur 136 (1,5 à 3 %) sont de vraies fausses alertes. Dans l'échantillon, 29 sur 30 portent sur un vrai événement.

**Charge pour l'opérateur.** Sur les 2,0 h de découpes, 265 alertes sont parties pour 168 événements annotés, soit 1,6 fiche par événement. Les 136 fiches en trop représentent environ 45 minutes de relecture à 20 s chacune, soit environ 16 s de plus par vrai événement. Les doublons zoom/V en font 82 %. Sur la base normale, aucun doublon n'est apparu : le compte des fausses alertes n'en est pas gonflé.

## 5. Limites, dites honnêtement

- **La version 1 ne cherche que 4 types d'incidents** : intrusion, personne au sol, bagarre, objet abandonné. Incendie, vol, vandalisme, arme, accident et les autres ne sont pas couverts. Les ajouter est une version 2, à évaluer sur les catégories UCF-Crime correspondantes, encore jamais utilisées.
- **Le2i ne mesure que le jugement de Gemini.** Les clips durent environ 12 s, la chute est jouée face à la caméra, et presque toutes les fenêtres sont envoyées. Le filtre local et le réalisme n'y sont pas éprouvés.
- **Objet abandonné et intrusion ne sont pas évalués** : un seul objet éligible dans ABODA ; l'intrusion n'est montrée qu'en démo, sur G509.
- **Doublons d'incidents zoom et image entière** : conformes aux règles écrites (ARCHITECTURE.md 5.1), gardés au gel. Ils augmentent la charge de relecture (section 4).
- **Annotations complétées par Claude**, qui a aussi aidé à concevoir le système. Elles ont été contrôlées par Christian sur 10 vidéos, 9 d'accord. Les débuts de bagarre UCF sont précis à ±4 s environ.
- **Jeux publics peut-être vus par Gemini à l'entraînement** (UCF-Crime, Le2i, CHAD, ABODA, MEVA) : aucune source n'est certainement inconnue du modèle.
- **Une seule caméra chargée (G424)** : 20 minutes, une alerte, pas d'intervalle. Le coût et les fausses alertes sur caméra chargée restent indéterminés.
- **Erreurs de notre côté**, sans effet sur les verdicts : une découpe erronée (Fighting024) et une annotation Le2i douteuse (video 50).
- **Délai mesuré jusqu'au registre, pas jusqu'à l'écran** : l'écran opérateur n'existe pas encore.

## 6. Phrases prêtes pour la vidéo

1. « Sur 60 chutes filmées par des caméras que le système n'avait jamais vues, il en a signalé 58 dans la minute, en 6 secondes en médiane. »
2. « Sur une caméra calme, il coûterait environ 63 centimes de l'heure en 2027, relecture comprise, contre 1,56 dollar pour un opérateur. »
3. « Les bagarres, en revanche, échouent : 43 sur 60. Souvent, le modèle voit la victime au sol plutôt que les coups, ou la bagarre se joue entre les trois images qu'il regarde. »
4. « Nous avons écrit nos critères avant de voir les résultats, et nous publions cet échec comme la réussite. »
