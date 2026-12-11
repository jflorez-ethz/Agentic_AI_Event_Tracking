# Journal du projet — filtre de coût, règles et chemin Gemini

**11 December 2026: README navigation.** The project README is the installation, demo and end-to-end entry point. The CCTV Playground guide links back to it and keeps local-footage setup, site rules, component details, and the development-site walkthrough. Removed competing installation and standard test commands. The older walkthrough now names its seven-camera run explicitly.

**11 December 2026: Station replay with local footage.** Rebuilt the eight Station camera videos from the six MEVA recordings, ABODA video 11 and the CAUCAFall Subject 1 sequence. A local screen configuration paired the camera index with the bundled Station alert records. Chromium decoded all eight camera feeds, played the ST-12 footage for A-008 and recorded a test acknowledgement. This check reused the recorded alerts without model calls. The recordings, generated clips and local settings are ignored by Git. The readmes now describe how to reproduce the same setup.

**11 December 2026: submission verification.** Replayed the saved G509 run in Chromium and verified clip playback and the test acknowledgement. The separate guard session retained the manual acknowledgement and closure reason. The agent-layer suite passed 777 tests, the guard-screen server suite passed 384, and the frontend unit suite passed 237. All 1,214 Chromium cases passed across the matrix and focused reruns. Two browser assertions were made independent of UI rendering and replay timing. The full perception suite exceeded the local test timeout. The 23 alert-contract and Gemini adapter tests passed. The README now covers the single-video and multicamera runner, reopening a saved run and the offline test commands.

**11 December 2026: one-command local pipeline check.** `cctv-playground/scripts/run_e2e.py` takes a local video or a built site index for synchronized camera footage. It orchestrates the frozen perception chain, triage and a Chromium check of the exact run. Each execution has a separate output and browser session. The browser verifies clip playback and the shift log for a guard alert, or an empty inbox for a run without cards. The G509 option keeps the scenario's closed-zone and roster check. Source footage remains local. Chromium passed on the recorded real-model G509 run, on a two-camera fixture without alerts, and on the recorded staff-entrance card explained by site records. A fresh paid run, `e2e-8ao9d_tl`, passed from the original G509 video through Gemini perception, agent triage and the Chromium check. The agent checked the roster and procedures and escalated `A-001` at high priority. Chromium played the evidence clip and recorded an acknowledgement in the shift log. Total model spend was USD 0.017066. The run had no ground-truth labels.

**11 December 2026: submission cleanup.** Archived the earlier temporal-hypothesis, previews, first-visibility audit, person-continuity and tracking-contribution experiment folders from the current branch. Their files remain in the [station merge snapshot](https://github.com/jflorez-ethz/Agentic_AI_Event_Tracking/tree/7ef827d5446863f6343fe1bd634ce252bf5a910e/experiments). The station replay, production test fixtures and final evaluation evidence remain in the submission tree.

Mis à jour le 3 décembre 2026, 22 h : **analyse des échecs de l'évaluation générale** (`GENERAL_EVAL_RESULTS.md`) ; travail intégré à la branche d'équipe `perception-prototype`. Évaluation : personne au sol RÉUSSITE (58/60), bagarre ÉCHEC (43/60), coût calme RÉUSSITE (0,63 $/h en 2027), fausses alertes indéterminées ; 1,91 $ dépensés.

**Updated 11 December 2026: station demo site for the live demo of 16 December, branch `station-demo` from `v1.1`: all 10 steps of the brief done (clips, zones, records, perception run `station-01` 0.2407 USD, agent run on Claude 0.0803 USD after two record fixes, rules tester, guard screen entry, beat check, run sheet and README section "Station demo site"); not pushed (section 5, "Station demo site").**

**Updated 6 December 2026: Joshua's guard screen (`group/guard-screen`) merged into `main`, no conflict; tag `v1.1` = the version shown on 11 December, with the screen; `v1-final` unchanged; screen Python and web tests not run here (section 5, "Guard screen merge").**

**Updated 5 December 2026, night: rehearsal checked on screen by Christian; `integration` merged into `main` for the delivery, tag `v1-final`; README rewritten as the delivery's front page; `JULIAN_HANDOFF.md` for validation (section 5, "Delivery").**

**Updated 5 December 2026, evening: end-to-end rehearsal done (G509, agent on Gemini, card to the guard in 19 s, within the 30 s team target, 0.0169 USD); every card now gets a clip; tag `v1-integration-provider-3` (section 5, "End-to-end rehearsal"; ARCHITECTURE.md 13.4).**

**Updated 5 December 2026, late afternoon: the first real Gemini replay of the agent stopped on "the client has been closed" (a bug in the free key check, not the key); fixed, with a start-up check that every chosen model is listed for the key and `cctv-playground/scripts/check_provider.py`; tag `v1-integration-provider-2` (section 5, "Gemini key check fix").**

**Updated 5 December 2026, afternoon: G509 rehearsal run by Christian (chain OK, agent failed on a refused Anthropic key); agent model choice Claude/Gemini, budget cap and fallback clip added in `cctv-playground/`; tag `v1-integration-provider` (section 5, "Agent provider").**

**Updated 5 December 2026, 13:00 (new entries in English, as Christian asked): `integration` branch = our `perception-prototype` + Joshua's `group/agent-integration` (`cctv-playground/`); tag `v1-integration`; G509 rehearsal prepared, not run (section 5, "Integration").**

À lire en premier dans toute nouvelle session : Fable, Opus, Astra ou un coéquipier.

Chaque chiffre renvoie au document ou au commit qui le contient. Les documents restent la source de vérité.

Étiquettes : [M] mesuré, [S] simulé sur traces, [E] estimé, [B] vérifié à l'œil.

---

## 1. Objectif et contraintes

**Objectif.** « Security, Augmented » aide des opérateurs de vidéosurveillance. Une caméra produit des fenêtres de 10 s. Un modèle de vision payant (Gemini) regarde certaines fenêtres et signale ce qui doit alerter l'opérateur.

**But chiffré.** Coûter moins qu'un opérateur, sans rater les incidents graves (chute, bagarre, intrusion, objet abandonné, rôdeur) et en alertant vite. L'opérateur coûte **1,5625 $ par caméra-heure** (25 $/h répartis sur 16 écrans), arrondi à 1,56 ou 1,6 selon les documents (`docs/master_analysis.md`, ARCHITECTURE_CRITIQUE.md).

**Repère de départ.** Un premier regard Gemini Flash sur une fenêtre coûtait en moyenne **0,0246 $**, mesuré sur CAVIAR au tarif de lancement. Tout envoyer revenait donc à **8,86 $ par caméra-heure**, soit 5,5 fois l'opérateur (MEVA_CEILING.md).

**Contraintes :**
- **Rien de payant ni d'envoi** sans l'accord explicite de Christian, qui tape `send` lui-même.
- **Toujours figer et commiter le plan avant de mesurer.** Régler uniquement sur les caméras de développement, jamais sur les caméras de test.
- **Données.**
  - MEVA : 11 caméras de 20 minutes.
    - Développement : G301, G509, G505 (calmes) ; G299, G341, G423 (chargées).
    - Test : G326, G419, G421, G424 ; G339 est comptée à part.
  - CAVIAR : clips joués de 25 à 66 s en 384×288 ; les événements critiques de 16 vidéos du KPI sont connus.
  - CHAD : téléchargé ; classe de chaque segment anormal annotée par IA le 3 décembre.
- **Tout tourne sur CPU** : l'Acer Aspire A515-58P n'a qu'une puce Intel Iris Xe (R2_PERSON.md).

---

## 2. Chronologie

| Date | Commit | Étape | Résultat chiffré | Document |
|---|---|---|---|---|
| 27/11 (avant ce journal) | — | **C2, V3.** Filtre de mouvement local devant Gemini ; V3 = grille 4×4, analyse à 384 px, seuils 0,004 et 0,032 | V3 sur test : 27,5 % des fenêtres calmes envoyées, 0 événement perdu en calme, **38 événements perdus sur 2 019** au total | C2_RESULTS.md, MEVA_RESULTS.md, MEVA_THRESHOLD.md |
| 27/11 | `6329758` → `d6fb7c6` | **Plafond MEVA** (plan figé, puis calcul) | Filtre parfait (O1) sur caméras chargées : 91 % des fenêtres en développement, 76 % sur G424 ; **aucun filtre de mouvement ne peut économiser sur caméra chargée**. Sur caméra calme, 37 des 40 fenêtres « vides » de V3 montrent un vrai mouvement non annoté | MEVA_CEILING.md |
| 28/11 | `261f342` | Proposition indépendante de Fable, écrite avant de lire l'existant | Cascade « regard bon marché, puis escalade » | FABLE_INDEPENDENT.md |
| 28/11 | `0f44e43` | Proposition d'architecture hybride | Comparaison avec V3 et le déclencheur suivi O4/O5 | ARCHITECTURE_PROPOSAL.md |
| 28/11 | `607e6ce` | **Critique** de la cascade et de son protocole | Tarifs, comptabilité des jetons ; test payant ramené à 77 appels au plus (0,049 $) | ARCHITECTURE_CRITIQUE.md |
| 28/11 | `45abc5a` | **Architecture finale** et plan I0 à I10, puis P1 à P3 | Plafond de vérification 0,60 $/h ; délais métier proposés | ARCHITECTURE.md |
| 28/11 | `d21e91a`, `3136fff` | **I1 :** signaux par cellule ; création de `i1_check.py` | Décisions V3 identiques : 16 / 45 / 115 fenêtres sur G326 / G421 / G424 | — |
| 28/11 | `ff786d2` | **I5 :** règles R1 (zone interdite) et R2 (immobilité), registre d'incidents | MOG2 absorbe un objet immobile en **13 s** ; `still_change` ne se déclenche que 10 fois en 3,7 h de MEVA | R2_STILL.md |
| 28–30/11 | `aec15c1` → `33a10e4` | **R2, tour 1 :** signal d'immobilité propre, avec mémoire en secondes réelles | Cause des 13 s : `history × ln(1/0,9)`. Sur caméra chargée, le rappel est **dû au hasard** (G299 : 206 vérités touchées contre 127 à 197 avec vérité décalée) | R2_STILL.md |
| 30/11 | `9038782` → `61d2cd3` | **R2, tour 2 :** garde de lumière, signalements de début, découpage et fusion par ancre, mode triage, test du hasard obligatoire | **Aucune variante ne bat le hasard** sur G299 ou G341. 49 à 105 fenêtres signalées par heure chargée ; 17 fausses alertes sur 20 vues à l'œil. Les 6 caméras passent en mode triage | R2_STILL.md |
| 30/11 | `76d9592` → `e51c92a` | **R2 suivi de RF-DETR et ViTPose** (CPU) | Le détecteur élimine **17 fausses alertes sur 17** et garde 104 personnes arrêtées sur 108. Mais **0 variante sur 48** ne bat le hasard sur caméra chargée. Posture : assis reconnu 13 fois sur 67 | R2_PERSON.md |
| 30/11 | `45c2eac` → `d3d1cb7` | **CHAD :** vérification, scripts, plan d'évaluation figé, téléchargement | Étiquettes binaires ; points du squelette stockés en (y, x, c). 142 vidéos (134 anormales et 8 normales), 12 206 287 937 octets, CRC vérifié | CHAD_CHECK.md, `chad_eval_plan.json` |
| 30/11 | `1439f66` | **I7 :** composeur de planche | Image de 1440×1080 exactement, identique à chaque exécution ; repli sur les cellules du pic de mouvement | — |
| 30/11 | `0818b12` | **I8 réduit :** chaîne sans modèle | Deux exécutions identiques sur G301, G341 et G299 ; aucun incident avec la configuration validée | `arch_chain.json` |
| 30/11 | `431b147`, `bf319e8` | Planche : écarter une région qui chevauche une autre à plus de 30 % ; zone de démo G301 | Chevauchement maximal de 29,8 % sur 73 planches. Zone G301 : **1 incident R1**, sur une camionnette | `arch_chain_demo_zone.json` |
| 30/11 | `d882087` | Migration vers uv | — | `pyproject.toml`, `uv.lock` |
| 30/11 | `553df87` | **Confirmation de R1 par RF-DETR Nano** (option) ; zone de démo G509 | G509 : 1 intrusion à 180 s, pré-alerte à 190 s, **une personne**. G301 avec confirmation : 0 incident, la camionnette est rejetée | `arch_chain_demo_zone_*.json` |
| 01/12 | `6b249ab`, `96307e2` | `.venv-backup/` ignoré ; `transformers` et `pillow` déclarés | `uv sync --all-extras` ne casse rien | — |
| 01/12 | `f517e34` | **I9 : triage local sur CPU** | Qwen3-VL-2B à 640×480 : 11,8 s par planche en médiane, 10 justes sur 10. Les SmolVLM sont inutilisables. **Une planche toutes les 10 s n'est pas tenable** | I9_FEASIBILITY.md |
| 01/12 | `33b282e` | Quantification ; chemin vers Gemini (code) | 8 bits PyTorch : 8,1 s mais **0 juste sur 10**. GGUF de llama.cpp non lancés : permission refusée | I9_FEASIBILITY.md |
| 01/12 | `00e26ae`, `93b4117` | Comptage des appels sur caméras chargées ; script du premier lot ; correction des candidats sans planche | Cause du `KeyError` : des candidats R2 tombaient dans des fenêtres non envoyées par V3 ; une planche est maintenant fabriquée pour chaque candidat | — |
| 02/12 | `9dd319e` | **Premier lot Gemini**, lancé par Christian | **9 justes sur 10**, 0,01745 $ ; raté : planche 4 (deux personnes dans l'escalier) | GEMINI_TESTS.md |
| 02/12 | `72f71de` | Question v2 par règle ; sécurité de la pré-alerte ; confirmation R2 ; second lot préparé ; portée sur CAVIAR | **0 des 14 événements CAVIAR** n'atteint Gemini par les règles ; V3 les voit tous les 14 | GEMINI_TESTS.md, `caviar_reach.json` |
| 02/12 | `9f9900c` | **Second lot Gemini analysé** | **11 sur 18** (11 sur 12 sur les planches valides), 0,03449 $ ; G299 avec toutes les fenêtres V3 : 336 appels par heure | GEMINI_TESTS.md |
| 02/12 | après `9f9900c` | **ARCHITECTURE.md réécrit pour la version 1** (chemin hybride), sans changement de code | Réflexion de Gemini : 216 des 251 jetons de sortie, 44 % du coût d'un appel ; sans elle, G341 passerait de 85 % à 48 % de l'opérateur en 2027 [C]. Le tableau marque cinq étapes indispensables | ARCHITECTURE.md |
| 02/12 | `e706dd3` | **Revue de la V1** : comptes vérifiés, objets réintégrés, plan pour sept classes, CHAD et nuit | G299/G341 en janvier : marge de 2,28/1,71 relectures par heure à 20 s, avant autres frais. Aucun nouvel appel. | ARCHITECTURE_V1_CRITIQUE.md |
| 02/12 | `20ae1be` | **ARCHITECTURE.md, seconde rédaction : toute la revue appliquée**, sans changement de code ni appel | Un appel par fenêtre, question composée v3 à 0–3 constats ; fusion par ancre fixe, écart < 60 s ; délai compté du début observable à l'affichage ; automate objet (60 s d'absence, 12 questions/h) ; six étapes indispensables datées du 4 au 11 décembre | ARCHITECTURE.md |
| 02/12 | `3e2eb26` | **Étape 1 : chemin hybride**, à blanc, faux client, aucun appel | G509 (zone de démo) : 21 fenêtres V3, 0 réclamée par une règle seule, 21 appels. G299 : 112 fenêtres V3, 0 réclamée par une règle seule, 112 appels, dont 31 avec un candidat personne. Clés uniques ; deux exécutions et deux rejeux identiques ; 0 appel après redémarrage. Pré-alerte de G509 à 190 s, intacte après une réponse vide, tardive ou invalide | `hybrid_dry_run.json` |
| 02/12 | `fb8e1d7` | **Test de fumée de la question v3 préparé (non envoyé)** et **contrat d'alerte** pour l'écran | 5 planches par le vrai chemin hybride, attendus écrits en les regardant ; coût maximal 0,0295 $ (2026) ; essai à blanc : schéma valide 5 sur 5 avec le faux client. ALERT_FORMAT.md : champs produits aujourd'hui, exemple G509, 14 manques listés | `gemini_v3_smoke_cases.json`, ALERT_FORMAT.md |
| 02/12 | `cb61553` | **Contrat d'alerte, version 2** : manques comblés côté opérateur, aucun appel | Réponses de Gemini (classe, zoom, phrase, heure) sur chaque incident, intrusions R1 comprises ; état « fermé » distinct d'« acquitté » (`close` : nom, heure, motif) ; identifiant stable `G509-20180311-0001` ; heure murale ; planche à `data/boards/<caméra>/<sha256>.jpg` ; actions de l'opérateur rejouées au redémarrage. Sur les 14 manques : 9 corrigés, 2 en partie (délais cibles affichés mais non signés ; persistance des actions, sans boucle en direct), 3 renvoyés (image « avant » et objet non vérifié à l'étape 2 ; T0 vient de l'annotation) | ALERT_FORMAT.md, `alert_example_G509.json` |
| 02/12 | `d94664c` | **Test de fumée de la question v3, lancé par Christian** (14:47) | **5 sur 5 justes et conformes au schéma**, 0,0105 $. Bagarre CAVIAR reconnue (FIGHT et PERSON_DOWN sur Z1) alors que S18 l'avait ratée. **Délai moyen 8,4 s** contre environ 4 s aux lots 1 et 2 ; V02 (gymnase) 14,8 s, juste sous la limite de 15 s | `gemini_v3_smoke.json` |
| 02/12 | `07251ba` | **Étape 2 : branche objet abandonné**, faux client, aucun appel ; validation sur 20 min de G509, G301, G299, G341 | 30 pièces ; 3 éligibles et 3 questions, toutes sur G509 (9 par heure), **aucune ne montre un vrai objet** (vu à l'œil) ; 0 question sur G301, G299 et G341. 9 pièces « entourées » (5 min de présence) sur les caméras chargées. Sur 145 dépôts MEVA annotés (G299, G341), **0 devient éligible** | `object_branch_validation.json`, `object_branch_<caméra>.json` |
| 02/12 | `1d24317` | **Évaluation générale conçue et ajoutée au plan** ; lot 3 requalifié en pilote ; aucun code, aucun appel | Inventaire de contamination ; gel `v1-gel` avant l'évaluation ; sources neuves vérifiées en ligne (UCF-Crime : archive de 102,96 Go joignable ; PETS 2006 : hôtes injoignables d'ici ; ABODA, Le2i, CAVIAR, MEVA joignables) ; 5 395 appels au plus, 11,29 $ au tarif moyen, 31,85 $ au maximum | ARCHITECTURE.md §11, §13, §15 |
| 02/12 | `81c9645` | **Décisions de Christian ; contrôle de lumière de la branche objet (étape 2 bis) ; données neuves préparées sans téléchargement** ; aucun appel | G509 : **0 question objet au lieu de 3** (4 pièces fermées « changement de lumière ») ; objets synthétiques gardés. Seules **4 caméras MEVA** sont vraiment neuves (aucune chargée). UCF-Crime : extraction vidéo par vidéo vérifiée. Le2i : téléchargement manuel (anti-robot). **7 $ ≈ 1 409 appels à la borne** (dépense attendue 2,95 $) ; tout envoyer : 5 695 appels, 11,92 $ attendus | ARCHITECTURE.md §7.2, §15.0, §15.4, §15.8 ; `object_light_check.json`, `meva_general_selection.json`, `general_eval_sources.json` |
| 02/12 | `970fdb3` | **Évaluation générale réduite** ; script Le2i ; inventaire du disque ; aucun appel, rien téléchargé | Rappel sur des découpes autour de chaque incident (règle figée `general_eval_cut_rule.json`), fausses alertes et coût sur 2,9 h de vidéo normale continue, incendies exclus. **3 791 appels, 7,93 $ attendus, 18,96 $ garantis** ; le rappel seul vaut 13,80 $ garantis : **7 $ ne suffit pas, plafond proposé 20 $**. Calcul estimé à 2 h 40 – 3 h 50 au total | ARCHITECTURE.md §15.4 bis, §15.8, §15.8 bis, §15.9 ; `general_eval_reduced.json` |
| 02/12 | `11239f8` | **Rappel tiré** (au plus 60 bagarres et 60 personnes au sol, stratifiés par source ; tous les objets et intrusions), **plafond 12 $**, nettoyage du disque autorisé par Christian ; aucun appel, rien téléchargé | 2 399 appels, 5,02 $ attendus, 11,995 $ garantis, après la plus petite réduction de la base normale (vidéos normales UCF de 30 à 12 min). Avec 60 cas, un rappel de 90 % donne 79,5 % à 96,2 % : réussite à 54 sur 60 ou plus, échec à 48 ou moins | ARCHITECTURE.md §15.0, §15.4 bis, §15.7, §15.8 ; `general_eval_recall_draw.json`, `general_eval_drawn.json` |
| 02/12 | `ffaff04` | **Le2i préparé** (archive déposée à la main par Christian) ; 14 Go de modèles orphelins supprimés par Christian ; aucun appel | Archive de 9 608 701 260 octets (8,95 Gio), CRC vérifiés. 6 archives de scène, 190 vidéos : **99 chutes appariées et découpées** (29 Mo), 31 vidéos annotées sans chute, **60 vidéos sans annotation** (Lecture room, Office). Vidéos de 12 s en moyenne : la part Le2i du tirage coûte au plus 95 appels au lieu de 354, mais la vidéo commence en médiane 6 s avant la chute, pas 60 | `le2i_manifest.json` |
| 02/12 | après `ffaff04` | **Sources neuves téléchargées et vérifiées ; feuilles d'étiquetage à l'aveugle prêtes** ; aucun appel | ABODA (11 vidéos, `git fsck` et tailles), MEVA G300/G328/G331/G638 (16 fichiers, 80,1 min, tailles), UCF-Crime Fighting 50 (143,9 min) et Assault 50 (72,2 min), CRC-32 vérifiés. **La première vidéo normale tirée dure 60 min** (12 prévues) : décision à prendre. 9 feuilles, identifiants opaques, liens physiques | `fresh_*_manifest.json`, `labeling/INSTRUCTIONS.txt` |
| 03/12 | après `310e1a6` | **Correction de Christian : pas d'étiquetage manuel ni de scènes filmées. Vérité terrain = annotations d'origine, IA (Claude, jamais Gemini) là où il manque une information ; découpes ; tirage et coût recalculés** ; aucun appel | UCF : annotation temporelle officielle (8 vidéos de test) + 84 vidéos d'entraînement vues par IA ; CHAD : 190 segments classés (12 bagarres, 11 personnes au sol, 167 autres) ; ABODA : aucune vérité fournie, 12 dépôts annotés, **1 seul éligible à la règle des 60 s**. Tirage : bagarres 60 (UCF 24 + 24, CHAD 12), personnes au sol 60 (CHAD 11, Le2i 49). **1 400 appels, 2,93 $ attendus, 7,00 $ garantis** (plafond 12 $). 130 découpes (12 réencodées). 12 vidéos normales UCF (12,8 min). Disque : 6,9 Go pris par `~/pytorch-test` (hors session) | ARCHITECTURE.md 15, `general_eval_truth.json` |
| 03/12 | `47f020c` | **Contrôle de Christian (9 sur 10), corrections de la vérité ; scripts du pilote et de l'évaluation générale** ; faux client seulement, aucun appel | Fighting035 et Fighting031 réintégrées ; personnes au sol ajoutées dans 6 vidéos UCF (36 hors quota au lieu de 24) ; 1 398 appels, 6,99 $ garantis. Pilote préparé : **152 appels, 1,13 $ garantis** (reprises comprises), plafond 1,20 $ ; essai à blanc complet. Évaluation : essai à blanc sur un échantillon de 8 unités, refus hors `v1-gel` testé | ARCHITECTURE.md 11, 15 ; `gemini_pilot_dryrun_report.md` |
| 03/12 | `v1-gel` | **Pilote réel, lancé par Christian ; bug d'ancre corrigé ; gel** | 152 appels, 0 hors schéma, 0 au-delà de 15 s (p99 6,5 s), 0 non jugée, **0,23 $** ; règle des 15 s non appliquée. Incidents : G509 6 (9 fenêtres R1, coupures ≥ 60 s, conformes), G299 0, chutes CAVIAR 2/1/1→2/4. Fragmentation zoom + V conforme à 5.1 : limite. Bug : ancre d'un zoom couvrant toute la grille pas en bloc 2×2 (5.1) ; corrigé, Rest_WiggleOnFloor passe de 1 à 2 incidents | ARCHITECTURE.md 11.4, `gemini_pilot_report.md`, `gemini_pilot_incidents.json` |
| 03/12 | après `7d1738b` | **Évaluation générale, envoyée par Christian, sur `v1-gel`** | Personne au sol **réussite** 58/60 (IC 91,7–100 %) ; bagarre **échec** 43/60 (IC 60–83 %) ; objet non évalué (1 cas) ; calme : 0,93 FA/h (indéterminé), **0,63 $/h 2027 avec relecture (réussite)** ; chargée (G424 seule) : 3,0 FA/h, 1,41 $/h, indéterminé ; 1 230 appels, 1,91 $, 1 hors schéma, 3 au-delà de 15 s | `general_eval_report.md`, `general_eval_results.json` |
| 03/12 | après `047d548` | **Analyse des échecs, sans correction** ; branche `perception-prototype` | Bagarres ratées (17) : 6 classées PERSON_DOWN (une alerte personne au sol part à temps), 3 reconnues 1,5 à 4 s trop tard, 6 actions brèves entre les 3 instants de la planche, 1 trop sombre, **0 par V3**, 1 erreur de notre découpe (Fighting024). Chutes ratées (2) : 1 annotation Le2i douteuse, 1 personne invisible sur la planche (CHAD). 136 incidents sans événement : 112 doublons zoom/V, 20 sur un vrai événement, 2 à 4 vraies fausses alertes (échantillon de 30 : 29 réels) ; 1,6 fiche par événement, environ 16 s de relecture en plus par événement | `GENERAL_EVAL_RESULTS.md`, `general_eval_analysis.json` |
| 04/12 | après `39e2b55` | **Code entièrement en anglais** (demande de Christian) | Textes, rapports, messages, libellés et notes de zones traduits ; option de langue française retirée de `floor_check.py` (champs `facts_fr` et `doubt_signals_fr` supprimés : écrits, jamais lus) ; `CLASS_LABELS_FR` → `CLASS_LABELS` ; verdicts du scoreur en anglais (`success`, `failure`, `undetermined`, `not evaluated`). Aucune logique changée : 528 tests, `i1_check` OK. Les fichiers de résultats déjà commités (rapports, `general_eval_results.json`, `alert_example_G509.json`) restent tels qu'ils ont été produits | — |
| 05/12 | `71c2099`, tag `v1-integration` | **Integration with Joshua's agent layer** (in English): `integration` = `perception-prototype` + `group/agent-integration` (`--allow-unrelated-histories`, only conflict the root README, both kept); G509 rehearsal prepared; no paid call | Our suite 528 passed (16 min); `i1_check` OK; G509 fallback demo identical (pre-alert 190 s); Joshua's suite 722 passed, 1 timing-flaky test; `check_perception_run.py`: all 268 incidents of the general evaluation pass, 65 object hints lack `calls.json` (passes through `never_seen.py import`) | ALERT_FORMAT.md §12, `rehearsal/g509/` |
| 05/12 | tag `v1-integration-provider` | **G509 rehearsal (Christian) and agent provider choice**; no change to our chain | Chain: 5 Gemini calls, 0.0088 USD, 1 intrusion, all fields present, card at 16:13:13 for an event at 16:13:00. Agent: `401 invalid x-api-key` on Haiku, card passed to a person without clip. Fixed in `cctv-playground/`: `--provider auto\|claude\|gemini` (auto: free key check, Claude else Gemini), per-role models, env and YAML, budget 0.30 USD per run, clip when the agent does not finish. Joshua's suite 757 passed (723 + 34 new); our suite 528 passed | `cctv-playground/README.md` "Choosing the model", ALERT_FORMAT.md §12.5 |
| 05/12 | tag `v1-integration-provider-2` | **Gemini key check fix** (in English): `PROVIDER=gemini replay_agent.sh` stopped on `RuntimeError: Cannot send a request, as the client has been closed` with a valid key; cause in the free key check; start-up model availability check; `scripts/check_provider.py`; no paid call | Joshua's suite 769 passed (757 + 12 new); our suite 528 passed; `i1_check` OK; G509 fallback demo identical | `cctv-playground/README.md` "Choosing the model" |
| 05/12 | tag `v1-integration-provider-3` | **End-to-end rehearsal (Christian), agent on Gemini; default clip on every card** | 1 card A-001 G509, escalate, high, right explanation; event 16:13:00, guard 16:13:19 (19 s, within the 30 s team target); agent 0.0081 USD, total 0.0169 USD. Defect: "evidence clip missing" (agent finished without a clip), fixed. Joshua's suite 772 passed; ours 528 passed | ARCHITECTURE.md 13.4 |
| 05/12 | `main`, tag `v1-final` | **Rehearsal checked on screen; delivery**: `integration` merged into `main` (merge commit); README as front page; `JULIAN_HANDOFF.md` | Card A-001, Gemini agent, escalate, high, clip 33 s opens with [o] (person at about 16:13:05); delay 19.8 s (run 144731) and 20.4 s (run 141931) from the microsecond fields, 19 s by the wall clock; 0.0169 USD. Joshua's suite 773 passed; ours 528 passed | README.md, JULIAN_HANDOFF.md |
| 06/12 | `main`, tag `v1.1` | **Guard screen merged**: Joshua's `group/guard-screen` into `main` (merge commit), no conflict | `cctv-playground/tests` 776 passed; screen tests not run here | cctv-playground/README.md, cctv-playground/screen/ |
| 10/12 | branch `station-demo` | **Station demo site, step 2**: 8 real cameras of a bus station, 15:15:00 to 15:20:00 on 15 March 2018, built for the guard screen; no paid call | 7 labelled events (6 real, 1 look-alike), times read off frame sheets; MEVA `.avi` sources copied to mp4 first (a 2.1 s offset otherwise) | `cctv-playground/site.station.yaml` |
| 11/12 | branch `station-demo` | **Station demo site, step 5**: perception run `station-01` on the frozen chain (`v1.1`, Gemini), sent by Member 4 | 142 pieces, 0 refused, 0 invalid, 0.2407 USD; raised: ST-02 1 intrusion, ST-04 2, ST-07 1, ST-12 2 person down, ST-11 1 fight (false, checked on frames); object hints ST-06 1, ST-11 7 | `cctv-playground/perception_runs/station-01/` |
| 11/12 | branch `station-demo` | **Station demo site, step 6**: agent run on Claude (Haiku 5.5 triage, Sonnet 5.5 second look), budget 0.60 USD | 11 candidates, 8 cards + 2 follow-ups; ST-04 dismissed twice from the roster; ST-02, ST-07, ST-11 bag, ST-12 escalated; ST-06 hint and false ST-11 fight escalated; 0.0820 USD, no budget stop | `cctv-playground/runs/triage/20261211-082013/` (not committed) |
| 11/12 | branch `station-demo` | **Station demo site, step 6 again**: two record fixes after the beat check (roster zone = camera area; procedures numbered as the screen shows them), agent run again on Claude | same 8 cards, same verdicts and priorities; arrival times within 4 s; 0.0803 USD, no budget stop | `cctv-playground/context/station/`, run `20261211-084027` (not committed) |
| 11/12 | branch `station-demo` | **Station demo site, steps 7 and 8**: underpass rule tried in the rules tester (scratch copy, not committed); station run added to the guard screen | rule explains 4 alerts (A-001, A-005, A-009, A-010), 8 → 4 sent to the guard; tests 775 + 1 old failure, screen 380, Vitest 237 | `cctv-playground/screen/settings.yaml` |
| 11/12 | branch `station-demo` | **Station demo site, steps 9 and 10**: beat check on the screen (`--no-model`) in the demo order from 15:18:25; run sheet; README section | every beat works: fight closed as a false alarm, ST-11 bag card at 15:18:41, ST-04 "Roster: Listed", rule made while paused, fall at 15:19:21, ST-02 explained by R-001 at 15:19:32 | `cctv-playground/README.md` |
| 11/12 | branch `station-demo` | **Sample for the station run**: `make_sample.py` into `screen/sample/20261211-084027/`, `sample:` line in the settings | a fresh clone opens the station run with `--no-model`, like the other two | `cctv-playground/screen/sample/20261211-084027/` |
| 11/12 | branch `station-demo` | **Guard screen: one working rules file per run**: `runs/screen/rules.working.<run id>.yaml`, the old shared file carried over to the run of its site; run sheet resets the station rules before the audience | both runs with site rules open in either order on a fresh clone; the run sheet works end to end | `cctv-playground/screen/server/working.py`, `cctv-playground/README.md` |

---

## 3. Ce qui a marché

- **V3 protège le rappel de filtrage.**
  - 0 événement perdu sur les caméras calmes de test.
  - 38 perdus sur 2 019, presque tous des personnes lointaines ou dans la foule du gymnase (MEVA_CEILING.md).
- **La planche, ou la vérification d'une seule image, est bon marché et lisible** : en moyenne 1 220 jetons d'entrée, 216 de réflexion et 35 de sortie, soit **0,00186 $ par appel Flash** en 2026 et 0,00371 $ dès janvier 2027 [M, 28 appels].
  - C'est **13 fois moins** que l'ancien regard vidéo à 0,0246 $.
- **Le détecteur RF-DETR Nano écarte les fausses alertes sans personne** : 17 sur 17 sur les incidents R2 vus à l'œil (R2_PERSON.md). Sur la zone de G301, il rejette les 7 fenêtres de la camionnette (`arch_chain_demo_zone_G301_r1_confirm.json`).
- **R1 suivi du détecteur produit une vraie intrusion** sur G509 : un homme dans l'escalier, pré-alerte à 190 s.
- **Gemini sur les lots v1 et v2 réunis** [M, GEMINI_TESTS.md, sections 7 et 8] :

  | Type | Justes |
  |---|---|
  | Intrusion | **8 sur 9** ; le seul raté, dû à la question v1, est corrigé par la v2 |
  | Candidat sans rien à signaler | **8 sur 9** |
  | Chute (CAVIAR) | **3 sur 4** |

- **Mesures reproductibles :**
  - Chaque étape vérifie les décisions de V3 avec `i1_check.py`.
  - La chaîne est déterministe : deux exécutions donnent les mêmes octets de planche.
  - Le second lot vérifie l'empreinte SHA-256 de chaque planche avant de l'envoyer.

---

## 4. Ce qui n'a pas marché, et pourquoi

- **Sur caméra chargée, aucun filtre de mouvement ne fait économiser.** Un filtre parfait envoie encore 76 à 91 % des fenêtres (MEVA_CEILING.md).
- **R2 seul ne bat pas le hasard sur caméra chargée, ni R2 suivi du détecteur.**
  - Dans une foule, l'immobilité est la norme : il y a presque toujours quelqu'un debout dans la cellule.
  - Avec la vérité décalée de 5 à 12 minutes, on obtient autant de « réussites » (G299 : 0,45 contre 0,45).
  - R2_STILL.md, R2_PERSON.md.
- **L'ancienne garde globale de R2** (plus de 12 cellules) effaçait les foules debout ; elle a été remplacée par une garde de lumière (R2_STILL.md, 2e tour).
- **La posture ViTPose, avec une règle simple, n'est pas fiable** : assis 13 sur 67, debout 69 sur 122. La position couchée n'a pas pu être mesurée sur MEVA (R2_PERSON.md).
- **Le triage local sur CPU est trop lent.**
  - Qwen3-VL-2B met 9,3 à 14,1 s par planche et décrit à tort un homme qui marche comme « couché au sol ».
  - Les SmolVLM (256M et 500M) sont inutilisables : toujours NOTHING, ou des réponses au hasard (I9_FEASIBILITY.md).
- **La quantification 8 bits de PyTorch est inutilisable** : 6,6 à 9,0 s, mais 0 juste sur 10, le modèle répétant la liste des options. Les GGUF Q8 et Q4 de llama.cpp n'ont pas été testés : permission refusée (I9_FEASIBILITY.md).
- **Le chemin « candidats des règles → Gemini » ne transmet aucun des 14 événements CAVIAR.**
  - 12 surviennent moins de 30 s avant la fin du clip, donc avant que R2 puisse se déclencher.
  - Aucune règle ne vise les bagarres.
  - Aucune zone interdite n'est définie sur CAVIAR.
  - `caviar_reach.json`, GEMINI_TESTS.md section 6.
- **Gemini sur objets abandonnés et bagarres : objets 1 sur 5, bagarre 0 sur 1.** Ce sont surtout des planches inadaptées : objets de 5 à 15 pixels ou invisibles, fenêtre de 10 s mal placée (GEMINI_TESTS.md section 7).
- **La confirmation R2 par le détecteur écarte les objets abandonnés,** puisqu'il n'y a personne autour (GEMINI_TESTS.md section 11).

---

## 5. État actuel (2 décembre 2026)

**Construit et testé** (528 tests passent ; suite complète en 20 minutes environ) :
- `activity_filter.py` : V3, figé, avec signaux par cellule.
- `stillness.py` : signal d'immobilité de R2.
- `incidents.py` :
  - R1 et R2, mode triage par caméra (`triage` par défaut) ;
  - découpage en morceaux de 4 cellules au plus, fusion par ancre ;
  - confirmations R1 et R2 en option ;
  - liste `rejected`.
- `person_check.py`, `person_detect.py` : RF-DETR Nano.
- `planche.py` : planche de 1440×1080 ; cellules prioritaires ; chevauchement limité à 30 %.
- `chain.py` : chaîne complète ; une planche pour chaque fenêtre envoyée et chaque fenêtre candidate.
- `triage_gemini.py` :
  - choix des appels, question v2 par règle (`R1`, `R2`, `V3`), schéma à 5 verdicts ;
  - `apply_answers`, qui ne fait qu'étiqueter : un NOTHING ne retire jamais une pré-alerte ;
  - coûts réel et maximal.

**Configuration validée.** Aucune zone interdite métier. R2 est en mode triage sur toutes les caméras. Les confirmations par le détecteur sont désactivées par défaut.

**Zones de démonstration, non validées :** `zones/G301_demo.json`, `G509_demo.json`, `G341_demo.json`, `G423_demo.json`.

**Coûts mesurés [M] :** 0,00186 $ par appel Flash en 2026 (28 appels), le double en 2027.

| Chemin | G509 | G301 | G299 (gymnase) | G341 | Source |
|---|---|---|---|---|---|
| Candidats R1 et R2, avec confirmation R2 (appels/h) | 18 (zone de démo), 0 sans | 0 | 93 | 21 | GEMINI_TESTS.md §3 |
| Toutes les fenêtres V3 (appels/h) | 63 | 57 | **336** | **357** | GEMINI_TESTS.md §9 |
| Toutes les fenêtres V3, Flash 2026 ($/h) | 0,117 | 0,106 | 0,623 | 0,662 | GEMINI_TESTS.md §9 |
| Toutes les fenêtres V3, Flash 2027 ($/h) | 0,234 | 0,211 | **1,246** | **1,324** | GEMINI_TESTS.md §9 |

Sur les caméras chargées, cela représente 80 à 85 % de l'opérateur dès 2027.

**Résultats Gemini [M]** (`gemini_first_calls.json`, `gemini_second_batch.json`) :

| | Lot 1 (question v1) | Lot 2 (question v2) |
|---|---|---|
| Score | 9 sur 10 | **11 sur 18 brut, 11 sur 12 sur les planches valides** |
| Coût | 0,01745 $ | 0,03449 $ |

Les 7 échecs du lot 2 se répartissent ainsi : 1 erreur de Gemini (S09), 4 mauvaises planches (S13, S14, S17, S18) et 2 réponses attendues discutables (S04, S15).

Par type sur les deux lots : intrusion 8 sur 9, rien à signaler 8 sur 9, chute 3 sur 4, objet abandonné 1 sur 5, bagarre 0 sur 1.

**CHAD.**
- 142 vidéos dans `data/chad/videos/`.
- Feuille d'étiquetage à l'aveugle dans `data/chad/labels/chad_label_sheet.csv` (134 lignes, ordre aléatoire) : **vide, à remplir par l'équipe.**
- Plan d'évaluation figé dans `chad_eval_plan.json`.

**Construit à l'étape 1** (`hybrid.py`, `incidents.py`, `planche.py`, `chain.py` ; tests `test_hybrid.py`, `test_chain.py`) :
- union des raisons par fenêtre (V3, R1, personne immobile, objet) ; clé d'appel (caméra, session, début de fenêtre, version) ; un appel par clé, y compris après redémarrage (`CallJournal`) ;
- zooms Z1–Z3 dans l'ordre R1, personne, objet, puis cellules de V3 ; cellules couvertes par chaque zoom ;
- question v3 composée, base commune et une clause par zoom signalé ; réponse en liste de 0 à 3 constats, schéma propre à chaque appel ;
- matrice constat × route de la section 4.4 ; le détecteur retarde une intrusion sans jamais la supprimer (morceau écarté : la fenêtre part avec la clause R1 ; sans réponse valide, intrusion ouverte « unverified ») ;
- fusion par ancre fixe, même classe, écart strictement inférieur à 60 s ; ancre de l'intrusion = composante de la zone interdite (**corrige** la fusion de toutes les intrusions d'une caméra) ; plein cadre à part ; règles après acquittement (tardif, persistant sous 120 s, puis nouvel incident lié) ;
- horodatages de la section 6.2 par incident et par pièce ; notifications (pré-alerte, alerte, mise à jour, étiquette) ;
- file d'envoi par priorité, délai de 15 s, une reprise pour les seules fenêtres à candidat, péremption à 20 s, mode dégradé, compteurs.

**Ce que l'étape 1 n'établit pas :** la question v3 n'a jamais été envoyée ; aucun candidat objet n'est encore produit (étape 2) et l'image « avant » n'existe pas ; `displayed_us` et `card_opened_us` attendent l'écran (étape 4) ; le rejeu en temps réel causal (6.3) n'est pas encore branché sur la vidéo.

**Constaté à blanc :** sur les 20 minutes, aucune fenêtre n'est réclamée par une règle seule : tous les candidats tombent dans des fenêtres que V3 envoie déjà. Sur G299, 2 morceaux personne n'ont pas de zoom (« non montrés ») ; 14 morceaux R2 sans personne attendent l'automate objet (4 sur G509).

**Sortie de `arch_chain_demo_zone_G509_r1_confirm.json` régénérée :** deux planches diffèrent du fichier commité (`553df87`). Le code de `20ae1be` produit exactement la même sortie que le nouveau : l'écart date de `93b4117` (planche pour chaque candidat), pas de l'étape 1. La pré-alerte reste à 190 s.

**Test de fumée v3, envoyé le 2 décembre (Christian) : 5 sur 5 justes et conformes au schéma, 0,0105 $** [M] (`gemini_v3_smoke.py`, attendus dans `gemini_v3_smoke_cases.json`, planches dans `data/gemini_batches/v3_smoke/`) :

| Cas | Planche | Attendu, écrit avant l'envoi |
|---|---|---|
| V01 intrusion | G509 fenêtre 18, zone de démo, R1 vérifié par RF-DETR ; Z1 et Z2 montrent le morceau R1 | INTRUSION sur Z1 ou Z2 |
| V02 gymnase | G299 fenêtre 3, candidat personne sur Z1 ; un sac et une veste sur les gradins (comme S04) | aucun constat ; OBJECT_LEFT admis (hors candidat objet, il n'alerte pas) |
| V03 normale | G301 fenêtre 17, un SUV sur la route | aucun constat |
| V04 chute | Rest_FallOnFloor fenêtre 2 (20–30 s), au sol à t3 | PERSON_DOWN |
| V05 bagarre | Fight_OneManDown fenêtre 1 (10–20 s), contact à t1, un homme au sol à t2–t3 | FIGHT ; PERSON_DOWN admis en plus |

Réponses [M] (`gemini_v3_smoke.json`) : V01 INTRUSION sur Z1 et Z2 ; V02 et V03 aucun constat ; V04 PERSON_DOWN ; V05 FIGHT et PERSON_DOWN (la bagarre ratée par S18 est reconnue sur la fenêtre 10–20 s). Réflexion : 94 à 576 jetons (aucun pour V03). **Délais : 5,3 à 14,8 s, moyenne 8,4 s**, le double des lots 1 et 2 (environ 4 s) ; V02 à 14,8 s frôle la limite de 15 s (ARCHITECTURE.md 4.5). Cinq planches choisies à la main : ce sont des cas, pas des taux.

Pour rejouer : `GEMINI_API_KEY=... .venv/bin/python experiments/cv_filter/gemini_v3_smoke.py`, puis `send`. Le script vérifie les empreintes des planches et des questions, le schéma de chaque réponse (0 à 3 constats, INTRUSION seulement avec une clause R1, zones présentes), puis enregistre réponses, jetons, coût et délai dans `gemini_v3_smoke.json`.

**Contrat d'alerte, version 2 :** [ALERT_FORMAT.md](ALERT_FORMAT.md), exemple réel G509 dans `alert_example_G509.json` (`alert_example.py` : vraie chaîne, faux client, actions de l'opérateur simulées).
- Ajouté au registre (`incidents.py`, `hybrid.py`) : `answers` (classe, zoom, phrase, résumé et heure de chaque réponse de Gemini, intrusions R1 comprises) ; état `closed` et méthode `close(id, by, at_us, reason)`, distincte d'`acknowledge` (prise en charge) ; `IncidentIds` (identifiant caméra + jour + compteur persistant, stable au redémarrage) ; heure murale (`origin`, champs `*_wall`, `video_us`) ; `board` (chemin fixe par empreinte, `store_boards`) ; `anchor_box_px`, `frame_size`, `deadline_s`, `cls_label` ; `status_json()` (état de la caméra, signalements secondaires) ; `ActionLog` (actions de l'opérateur rejouées à la reconstruction).
- **Restent ouverts :** image « avant » et objet « non vérifié » (étape 2) ; début observable T0 (vient de l'annotation, pas de la chaîne) ; valeurs des délais cibles (signature métier) ; boucle en direct au lieu d'un rejeu en bloc (étapes 4 et 5).
- Le fuseau horaire n'est pas fourni par MEVA : l'heure murale est l'heure locale du site.

**Étape 2 bis, contrôle de lumière : fait** (`objects.change_features`, tests `test_objects.py`). À l'éligibilité, l'image « avant » et l'image courante sont comparées sur toute l'image (copie grise de 192 px). La pièce est close « changement de lumière », sans question, si le changement est diffus (moins de 10 % des pixels changés le sont de plus de 25 niveaux), non localisé (part de pixels fortement changés dans l'ancre moins de 2 fois celle des voisines) ou sans contour (moins de 12 pixels de bord franc dans l'image de différence). Seuils [E] réglés sur les caméras de développement et des scènes synthétiques (`object_light_check.json`) :
- les 3 pièces de G509 (lumière, vue à l'œil) : concentration au plus 0,0016, 0 à 3 pixels de bord → écartées. Revalidation de G509 : **4 pièces, toutes « changement de lumière », 0 question** (une pièce fermée libère son ancre, d'où une quatrième) ;
- gardés comme objets : la boîte synthétique (144 pixels de bord), un sac de 4×4 pixels (32), un sac sombre (108), la porte de garage de G301 (302) ;
- écartés comme lumière : décalages uniformes (+8, −40), spots de lumière en dégradé (+30, +60).
- Mon premier critère de localité comparait des moyennes par cellule et aurait écarté le petit sac : remplacé par la part de pixels fortement changés.

**Étape 2, branche objet abandonné : construite et testée à blanc** (`objects.py` ; `chain.py`, `hybrid.py`, `planche.py`, `incidents.py` ; tests `test_objects.py`) :
- aiguillage de R2 par RF-DETR Nano : personne → candidat « personne immobile » ; personne → pièce objet ;
- automate par pièce (ARCHITECTURE.md 7.2) : observation toutes les 5 s, tampon de 120 s observé à la création, propriétaire = 2 observations de suite, passant compté sans remise à zéro, horloge d'absence depuis la dernière présence, persistance, éligibilité à 60 s (8 « personne » sur 12, 15 s d'inconnu au plus), retour du propriétaire, retrait, « entourée » après 5 minutes, 4 pièces actives au plus ;
- image « avant » sur la ligne du zoom objet (avant, début d'immobilité, fin de fenêtre) ; **elle est prise au moins 5 s avant le début estimé de l'immobilité** [E] : le début estimé (début du signal R2 moins 30 s) arrive en retard d'au moins 1 s à cause de la garde de mouvement, et sans marge l'image « avant » montrait déjà l'objet (trouvé sur la scène synthétique) ;
- plafond de 12 questions par heure et par caméra, glissant et persistant (`ObjectBudget`) ; la 13e attend l'expiration d'un débit ;
- OBJECT_LEFT n'ouvre un incident que sur un candidat objet ; l'incident s'ancre sur la pièce et porte son `object` ; ailleurs, un indice qui peut créer une pièce au passage suivant (`object_hints`) ;
- objet « non vérifié » après 10 minutes d'attente : déclenché et testé.

**Validation sur séquences longues [M]** (`object_branch_validation.json`, 20 min par caméra, configuration validée sans zone) :

| Caméra | Morceaux R2 sans personne | Pièces (doublons) | Fin des pièces | Éligibles | Questions/h | Dépôts annotés (non repris en 120 s) | Dépôts touchés par une pièce |
|---|---:|---:|---|---:|---:|---|---:|
| G509 | 4 | 3 (1) | 3 posées | 3 | 9 | 0 | — |
| G301 | 3 | 3 (0) | 3 retirées | 0 | 0 | 0 | — |
| G299 | 14 | 12 (2) | 6 entourées, 2 retirées, 4 non éligibles à la fin | 0 | 0 | 135 (63) | 4, aucune éligible |
| G341 | 20 | 12 (8) | 7 retirées, 3 entourées, 2 non éligibles à la fin | 0 | 0 | 10 (8) | 0 |

- **Les 3 questions de G509 ne montrent aucun vrai objet [B]** : nées ensemble vers 124 s sur trois zones (mur et entrée du passage, escalier vide, herbe), l'image « avant » (115 s) et le début d'immobilité sont identiques. C'est probablement un changement de lumière, que le contrôle de persistance n'écarte pas.
- **Sur les 145 dépôts annotés, aucun ne devient éligible.** Les 4 dépôts touchés sur G299 sont tous rattachés à une pièce créée à 1 180 s, 20 s avant la fin de la vidéo.
- **Sur caméra chargée, la branche est aveugle par construction** : 9 pièces sur 24 sont « entourées ».
- MEVA n'a **aucune activité d'abandon** sur ces caméras (seulement `person_puts_down_object`), et les boîtes n'existent que pendant les activités : l'absence du propriétaire ne se lit pas dans les annotations.
- Le plafond ne joue pas : au plus 3 éligibles en 20 minutes.
- `hybrid_dry_run.json` (acceptation de l'étape 1) date d'avant la branche objet et n'a pas été relancé : ses comptes de fenêtres V3 ne changent pas, mais sur G509 la fenêtre 18 porte maintenant aussi des zooms objet (voir `alert_example_G509.json`).
- **Conclusion : l'automate est testé, la validation est ouverte.** Il faut des scènes d'abandon réelles, par exemple des scénarios filmés avec consentement (ARCHITECTURE.md 7.4, point 4).

**Station demo site (10 December 2026, in English)** — a third run for the guard screen, "Station (demo site)", for the live demo of 16 December. Brief by Member 4 (agent layer): `demo-footage/station-demo-brief.md`, outside the repository. Branch `station-demo` from `main` at `927b85b` (`v1.1`); not pushed. The perception chain and the agent layer stay frozen at `v1.1`; nothing in `src/` or `tests/` changes.
- **Step 2, clips (done).** `cctv-playground/site.station.yaml`, written by hand in the format of `site.real.yaml`, built with `scripts/build_site.py` into `site_station/` (git-ignored). 8 cameras, 640×360, 10 fps: ST-02 underpass stairs (MEVA G509), ST-04 staff entrance (G506), ST-06 waiting room (G331), ST-07 underpass tunnel (G508), ST-09 bus bay (G505), ST-13 car park (G340), all at their own MEVA time; ST-11 main concourse (ABODA video 11) from 15:17:30; ST-12 staff room (the development site's CAUCAFall sequence) from 15:18:39. This ffmpeg has no `drawtext`, so camera name and clock are not burned in (decided: leave the system ffmpeg as it is).
- **Labels, read off frame sheets [B]:** ST-02 passenger 15:19:26–15:19:46 (real); ST-04 two people on the staff bench 15:15:01–15:16:57 (look-alike, the roster's staff break); ST-06 bag 15:18:09–15:20:00 (real); ST-07 people on the benches all along and a passenger from 15:19:31 (real); ST-11 orange bag 15:17:30–15:20:00 (real); ST-12 fall 15:19:15–15:19:18.5 (real).
- **Found on the frames, not in the brief:** on ST-06 the bag is already on the floor at 15:15:00; its owner picks it up at 15:17:49 and sets it down again at 15:18:09, a woman dressed like her walks past it at about 15:19:00, and a man sits next to it from 15:19:10. Label accepted by Member 4 as real (it matches MEVA's `abandon_package`). ST-12's held first frame shows a person standing in the doorway (no CAUCAFall frame shows the empty room); accepted: the demo starts at 15:18:40 or later, when all 8 cameras play.
- **2.1 s offset, fixed without code.** Read with `-ss 0` (as `build_site.py` does), the MEVA `.avi` files lose their first 2.1 s: the built clip started at 2.1 s, and the chain, which counts decoded frames from zero, would have placed every alert of ST-02, ST-06, ST-07 and ST-09 2.1 s early. The six sources are copied to mp4 first (`clips/station_src/`, git-ignored; command in the header of `site.station.yaml`); every built clip now starts at 0 s and lasts 300 s.
- **Step 3, zones (done).** `cctv-playground/site_profile.station.yaml`, exported to `cctv-playground/zones/station/` by `scripts/export_zones.py`; cells drawn on frames of the built clips with the 4×4 grid, approved by Member 4 before any paid run: ST-02 underpass stairs 9, 10, 13, 14 and ST-07 underpass tunnel 4, 8, 9, 12, 13, both armed 15:00–16:00 (closed for cleaning); ST-04 staff entrance terrace 5, 6, 10, armed all day. No zone on the 5 other cameras; the station has no closed hours.
- **Step 4, site records and rules (done).** `cctv-playground/context/station/`: the roster has one line (15:00–15:30, station staff break, zone "Staff entrance terrace"), nothing about the underpass; the badge log has one line before the window (15:01:12, staff door, exit, station staff going on break), so no badge explains a person on camera; the procedures cover the staff-only terrace, the underpass closed for cleaning on Thursdays 15:00–16:00, unattended objects and a person down. `cctv-playground/site_rules.station.yaml` has no rule: the staff entrance alert is left to the agent and the roster, and the underpass rule is made on screen during the demo.
- **Step 5, perception run (done, 11 Dec).** `cctv-playground/perception_runs/station-01/` (text files only; boards git-ignored), made with `scripts/run_perception.py --zones zones/station --perception .. --frozen-tag v1.1`; perception code equal to `v1.1`, clean. Free first step: 142 of 240 pieces kept, guaranteed maximum 1.14 USD. Paid step sent by Member 4: 142 Gemini calls (`gemini-3.6-flash`, thinking LOW), 0 refused by the ceiling, 0 invalid answers, median latency about 2 s, **0.2407 USD**. `scripts/check_perception_run.py` passes. Against the labels:
  - ST-02 (person in the closed underpass, 15:19:26): one intrusion, rule pre-alert 15:19:30, confirmed by Gemini 15:19:32 ("a person in a pink jacket ... down the stairs").
  - ST-04 (staff on their break, look-alike): two intrusions, pre-alerts 15:15:10 and 15:16:30, both confirmed; the roster is left to explain them.
  - ST-07 (people on the benches in the closed tunnel): one intrusion open from 15:15:00 to 15:20:00, pre-alert 15:15:10, confirmed 15:15:11; the second label (15:19:31) falls in the same open incident.
  - ST-12 (person down, 15:19:15): two person-down alerts at 15:19:21 from the same answer (zone crop and whole frame).
  - ST-11 (bag in the concourse from 15:17:30): seven object hints from 15:18:02 to 15:20:02. Also one **false fight** alert at 15:17:44 (piece 15:17:30–15:17:40): the frames show people walking past the bag, with see-through, blurred figures in the video; nobody touches anyone.
  - ST-06 (bag set down at 15:18:09): one object hint at 15:16:53 (piece 15:16:40–15:16:50), before the set-down, while the bags in the room still had their owners next to them; no piece after 15:18:09 raised anything (all 12 answered, empty findings).
  - ST-09 and ST-13: nothing raised.
  No code, label or zone was changed after the run. For the demo script, beats 2 and 3 use the ST-11 concourse bag; the ST-06 card and the false ST-11 fight are shown as they come out.
- **Step 6, agent run (done, 11 Dec).** `evaluate.py --index site_station/index.json --detector perception --perception-run perception_runs/station-01 --triage agent --site-profile site_profile.station.yaml --site-rules site_rules.station.yaml --provider claude --budget-usd 0.60` (budget raised from the brief's 0.30 by Member 4, for the second looks). Free key check first (`check_provider.py --provider claude`, exit 0). Run folder `cctv-playground/runs/triage/20261211-082013/` (git-ignored, not committed); `run.json`: provider claude, models used Haiku 5.5 and Sonnet 5.5, evaluated set, **0.0820 USD**, no budget stop. 7 perception alerts and 2 hint groups gave 11 candidates: 8 cards and 2 follow-ups; the second ST-12 person-down alert (whole frame) went onto the same card.
  - A-001 ST-07 tunnel, agent first, escalate high, to the guard 15:15:18 (18.2 s after 15:15:00), clip 15:15:00–15:15:11; follow-ups A-005 (15:17:21) and A-010 (15:19:42, label ST-07-2, 17.3 s). Procedure 2 (underpass closed on Thursdays), no roster line, no door.
  - A-002 and A-003 ST-04 staff entrance, agent first, **dismissed** low (explained by the agent from the roster: staff break 15:00–15:30 on the terrace), not shown; clips 15:15:00–15:15:12 and 15:16:00–15:16:32. The look-alike is handled as hoped.
  - A-004 ST-06 bag hint, agent first, escalate medium, to the guard 15:17:37 (candidate 15:17:20), clip 15:16:35–15:17:05; matches no label (it comes before the 15:18:09 set-down). The Sonnet second look said the bag "looks attended" (`real: false`: a man in blue walks by and sits nearby, nobody seen leaving it); Haiku escalated anyway: walking past and sitting nearby does not make the bag attended, and it is still on the floor at the end of the clip. Label ST-06-1 itself: missed by perception.
  - A-006 ST-11 fight, shown first, escalate high, 15:17:44, board on the card, clip 15:17:10–15:17:44 in the evidence folder; false, as checked in step 5.
  - A-007 ST-11 bag, agent first, escalate medium, candidate 15:18:30, **to the guard 15:18:41** (71.5 s after the label start, 15:17:30, when the clip starts playing), clip 15:17:45–15:18:15. Second look (Sonnet): a person carries an orange bag, sets it down near the right side at about 15:17:56 and walks away; the bag stays untouched to the end of the clip. On the frames the orange bag is already on the floor at 15:17:30 and 15:17:48; the set-down it describes is not confirmed (the video has see-through figures and jumps).
  - A-008 ST-12 person down, shown first, escalate high, 15:19:21 (6.0 s after the fall at 15:19:15), board on the card, clip 15:18:50–15:19:21 in the evidence folder.
  - A-009 ST-02 stairs, agent first, escalate high, to the guard 15:19:37 (11.4 s), clip 15:19:00–15:19:32. It names the ST-07 alerts but does not link them.
  Run summary: real events kept 83.3 % (5 of 6: ST-06-1 missed), median time to alert 17.3 s, 2 cards not matched to a label (A-004, A-006). For the demo: beat 1 from 15:18:25, the ST-11 bag card reaches the guard at 15:18:41 (agent first: about 11 s after its candidate at 15:18:30), the fall at 15:19:21, the ST-02 card at 15:19:37 and the ST-07 follow-up at 15:19:42.
- **Step 6 again, after two record fixes (11 Dec).** The first beat check found two mismatches between the station records and the screen, both decided by Member 4 and made after the first run: (1) the screen marks a roster line as "Listed" only when its zones name the camera's area (as `context/real/roster.csv` does); the roster said "Staff entrance terrace" (the zone), so both ST-04 cards read "Explained by records" over "Roster: No entry". Now "Staff entrance". The first run had already dismissed both ST-04 alerts from the roster. (2) The screen numbers procedures in code as the development site does (2 closed zone, 3 person down, 7 object, 8 fight); the station file had other numbers, so the bag card said "Procedure 7" for "Do not identify people". Renumbered: 1 and 2 kept, 3 person down, 4 staff-only area not explained, 5 do not identify, 6 recordings, 7 unattended object, 8 fight. The agent run was made again with the same command (`--provider claude --budget-usd 0.60`): run `20261211-084027`, **0.0803 USD**, no budget stop, models Haiku 5.5 and Sonnet 5.5. **No verdict, route or priority changed.** Cards to the guard: A-001 ST-07 15:15:16 (was 15:15:18), A-004 ST-06 15:17:33 (was 15:17:37), A-006 fight 15:17:44, A-007 ST-11 bag 15:18:41, A-008 fall 15:19:21, A-009 ST-02 15:19:38 (was 15:19:37), follow-ups A-005 15:17:21 and A-010 15:19:42; A-002 and A-003 dismissed from the roster ("a station staff break in zone Staff entrance"). Median time to alert 15.2 s (was 17.3 s); real events kept 5 of 6, ST-06-1 still missed by perception. Second looks: ST-06 "a man in a blue jacket sets a black bag on the floor at right, then sits nearby and stays in the room, so it is not unattended" (`real: false`), escalated by Haiku as before; ST-11 "a person carrying an orange bag at 4.7 s walks on; by 6.6 s the bag sits alone on the floor" (`real: true`). The screen now uses this run.
- **Step 7, rules tester (free).** The underpass rule (ST-02 and ST-07, both closed-zone kinds, Thursday 15:15–16:00, "the cleaning finished early; passengers are expected in the underpass from 15:15") in a scratch copy under `runs/station-demo/` (not committed, not switched on): it explains A-001, A-005, A-009 and A-010 and saves 4 agent calls; sent to the guard 8 → 4. With `--with-labels` it warns "Too broad": the 4 alerts overlap labelled real events (the label is about the closure; the rule says the cleaning finished early), as expected.
- **Step 8, guard screen.** `cctv-playground/screen/settings.yaml`: run `20261211-084027`, "Station (demo site)", not the default, with `site_station/index.json`, `context/station`, the station rules and profile, and `perception_runs/station-01`; no `videos:` entry (the built clips are h264 mp4 and play). Cameras added to the sources: meva ST-02, 04, 06, 07, 09, 13; aboda ST-11; caucafall ST-12. `screen/tests/test_screen_config.py`: the default-settings test now expects the station run as a third run, not the default (approved by Member 4; `RUN_IDS` itself is kept, because the sample-only fixture still has the two runs). Tests: `tests` 775 passed, 1 failed (`test_real_gemini_sdk_check_without_network`, failing before this branch's changes too, noted in the README); `screen/tests` 380 passed; `npm test` 237 passed.
- **Step 9, beat check (11 Dec).** Screen started with `--no-model`, run `20261211-084027`, order set by Member 4, from `t=15:18:25`. All 8 cameras play; the replay starts as soon as the shift is started. The false fight A-006 (High, under the red notice) is closed as a false alarm, "Camera mistake"; the ST-11 tile then shows the bag card A-007, which arrives at 15:18:41 as a medium card (no red notice; second look and 30 s clip on the card). ST-04 A-002 shows "Explained by records" with "Roster: Listed" (after the roster fix). Pause holds the clock and the clips; the underpass rule made and switched on while paused (15:18:58) applies to the next alert: ST-02 A-009 arrives at 15:19:32 as "Explained by records · By rule R-001", with no agent call. The fall A-008 interrupts at 15:19:21 with the red notice and its 31 s clip; the shift log lists the close, the rule and A-009. Found on the way: typing an address or reloading pauses the replay, and `t=` acts only on a new session; a rule changes only alerts that arrive after it, so ST-07's A-001 (in the inbox since 15:15:16) stays High. Screenshots under `runs/station-demo/shots2/` (not committed).
- **Step 10, write-up (11 Dec).** `cctv-playground/README.md`, section "Station demo site (10 Dec 2026)": cameras and zones, how to reproduce, the results as measured (perception and the second agent run), the two record fixes made after the first run and why, the underpass rule, the limits (ST-06 set-down missed and its earlier hint escalated against the second look; the false ST-11 fight; the ST-11 second look describing a set-down the frames do not show; the ST-12 still frame; a rule changes only later alerts; the old Gemini SDK test failure), and the run sheet in full, because `runs/` is never committed. Not pushed: Member 4 pushes the branch.
- **Sample for the station run (11 Dec).** `screen/tools/make_sample.py` wrote `cctv-playground/screen/sample/20261211-084027/` (index without labels, the run's text files, paths cut to file names; its own scan found nothing to keep out), and the station entry in `screen/settings.yaml` got its `sample:` line, so a fresh clone opens all three runs (without videos). The two older samples and the assistant example came out unchanged. `pytest screen/tests` 380 passed, `npm test` 237 passed.
- **One working rules file per run (11 Dec).** The fresh-clone check of the sample found that the guard screen kept one working copy of the rules per data folder (`runs/screen/rules.working.yaml`): with two runs that have site rules (demo site and station), the run opened second was refused ("The file is for the site ... not ..."), and neither Reset session nor the rules reset got out of it. On this machine the station run would have been refused at the demo. Fixed in `cctv-playground/screen/server/working.py` only (and the one call in `assistant.py`): each run has `runs/screen/rules.working.<run id>.yaml`; a run without one starts from the old shared file when that file is a rule file of its site (so the demo site keeps its rules), else from its starter file; the old file is never written or deleted. One existing test changed (the file name, with Member 4's yes); four tests added (two runs with site rules opened in both orders, a rules reset of one run leaving the other alone, the carry-over). With the old single file the new tests fail with the same refusal. The run sheet's "Before the audience" now resets the station run's rules (so R-001 is not already on) and then the session. `pytest tests` 775 passed, 1 failed (the known Gemini SDK test); `pytest screen/tests` 384 passed; `npm test` 237 passed.

**Guard screen merge (6 December 2026, in English)** — Joshua's branch `group/guard-screen` (head `13d2f50`, 6 Dec 17:32, 46 commits from `fcad25a`) merged into `main` with `--no-ff`; no paid call:
- **What it adds:** the guard screen in `cctv-playground/screen/` (FastAPI server, React web app, sample runs, Python and Playwright tests, design artboards), its plan and screenshots in `cctv-playground/docs/`, `requirements-screen.txt` (fastapi, uvicorn, httpx) and `.gitignore` entries. Outside `screen/`, one code change: `agentlab/rules_assistant.py` counts only the current turn's model answers when logging tokens (the captured messages start with the earlier turns), with tests in `tests/test_rules_assistant.py`. Nothing in `src/` or `tests/`.
- **Merge:** only `cctv-playground/README.md` was changed on both sides; git merged it without conflict, and the result keeps both our "Choosing the model" section and Joshua's screen walk-through.
- **Checks:** `cctv-playground/tests` 776 passed (773 before, plus the 3 new rules-assistant tests). **Not run:** the screen's Python tests (`screen/tests`, need `requirements-screen.txt`, not installed in `.venv`: the install was not allowed in this session) and its web tests (`screen/web`, npm and Playwright). Our `src/` suite was not rerun: nothing under `src/` or `tests/` changed.
- **`v1-final` still points to `7bf123c`**: the version Julian validates does not include the screen.
- **Tag `v1.1`** (decided by Christian): `v1-final` + the guard screen; `src/` and `tests/` as `v1-final`. **The delivery video of 11 December shows `v1.1`, with the screen.** README.md and JULIAN_HANDOFF.md now name `v1.1` as the delivery: README gains "Open the guard screen" and a `v1.1` row; the handoff asks Julian to validate `v1.1`, adds the screen's tests and command, and lists the screen's limits in section 5. The tag `v1.1` was moved to the commit with these documents before the first push. `main` and `v1.1` pushed to `group` on 6 December.

**Delivery (5 December 2026, night, in English)**:
- **Rehearsal checked on screen by Christian** at `v1-integration-provider-3`, run `cctv-playground/runs/triage/20261205-144731` (*local only*): card A-001 on G509, agent on Gemini, escalate, high. The 33 s clip opens with `[o]`, and the person appears at about 16:13:05. Agent 0.0081 USD, total 0.0169 USD. **The rehearsal is finished and validated.**
- **Delay, exact figures.** The "19 s" comes from the wall-clock fields of the run log, where the release time is cut to the second (16:13:13 for 16:13:13.891). From the microsecond fields (`guard_visible_us` − 180 s): **19.8 s** on the run checked on screen (agent 5.9 s) and **20.4 s** on the earlier run (agent 6.5 s). Both are within the team's 30 s target. ARCHITECTURE.md 13.4 and the README give both; JULIAN_HANDOFF.md §6 says to use the `_us` fields.
- **Branch `main`.** The local `main` (`047d548`, an old commit of our line, with no remote, already contained in `integration`) was moved to `group/main` (`79a4a45`). `group/main` is an ancestor of `integration` (`git merge-base --is-ancestor`), and has nothing that `integration` lacks. `git merge --no-ff integration`: no conflict, and the tree is identical to `integration`.
- **Run-log fix:** `agent_provider` / `agent_models` / `agent_budget_stop` were written only on follow-up rows of `run_log.jsonl`, not on card rows, although the README said "each agent row". They are now copied to the card row (`agentlab/run_log.py`), with a test. The rehearsal runs predate this; their provider is in `run.json` and `audit.jsonl`.
- **README** rewritten as the delivery's front page (in English): how it works, key results and limits, rehearsal commands, keys, tags. The November investigation CLI and the group overview are kept as appendices. **Versions, exactly:** the chain differs from `v1-gel` only by the translation (`3dd4f12`). The agent layer differs from `agent-v1` by more than the model choice: Joshua's site rules (off unless `--site-rules`, golden-tested unchanged), the perception-join tools, and the rehearsal additions (cap, clip, key-check fix).
- **`JULIAN_HANDOFF.md`:** the version to validate (`v1-final`), where the results and run records are, how to rerun each part, what is measured and what is not, and how to join Joshua's run log to our registry for the delay to the screen.
- **Checks on `main`:** ours 528 passed; `i1_check` OK; G509 demo identical, pre-alert at 190 s; Joshua's suite 773 passed.

**End-to-end rehearsal (5 December 2026, evening, in English)** — run by Christian at `v1-integration-provider-2`, no paid call by Opus:
- **Result** (`cctv-playground/runs/triage/20261205-141931`, `PROVIDER=gemini bash rehearsal/g509/replay_agent.sh`). One card, A-001 "Person in a closed zone" on G509. Agent on Gemini (`gemini-3.6-flash`): verdict escalate, priority high, right explanation (a person in a blue shirt with a backpack on the stairs, empty roster). Event at 16:13:00, card visible to the guard at 16:13:19: **19 s, within the team's 30 s target** (Joshua's KPI 3), of which 6.5 s agent time (replay clock, chain answer at its archived latency). Agent cost 0.0081 USD, total 0.0169 USD (chain 0.0088). Details in ARCHITECTURE.md 13.4.
- **Defect: "Evidence: evidence clip missing".** The agent finished with escalate after only roster and procedures, without cutting a clip; the afternoon fix covered only an agent that did not finish. **Fix:** every card gets the default clip (20 s before first seen to detection) when the agent produced none, finished or not (`routes.handle` after any triage, and `AgentTriage`); the agent's own clip is kept as it is. Tests: finished without a clip, agent clip kept, both routes, and `review.py` `[o]` opening the kept clip (`tests/test_providers.py`, 49 tests). **Checked on the real rehearsal folder** with a scripted agent that escalates without a tool call: the card shows `evidence/G509-G509-20180311-0001/G509_20180311-161240_161313.mp4` (33 s, 1920×1072), and `[o]` runs `xdg-open` on that file.
- **Joshua's golden replay** (`tests/fixtures/golden/replay.json`) changed on purpose: its `FixedTriage` finishes without a clip, so 13 alerts, 15 audit entries and 2 updates now hold the default clip instead of `[]`; nothing else differs (checked field by field). Written from `without_new_fields()`, noted in the test's docstring.
- **A test of the late-afternoon session** (`test_gemini_brain_keeps_its_client_open`) passed only with `GEMINI_API_KEY` set in the shell; it now sets a fake key, as the other Gemini-brain test does.
- **Checks:** Joshua's suite 772 passed; ours 528 passed; `i1_check` OK; G509 fallback demo identical, pre-alert at 190 s.

**Gemini key check fix (5 December 2026, late afternoon, in English)** — changes in `cctv-playground/` and `rehearsal/g509/` only, none in `src/` or `tests/`; no paid call:
- **Symptom (Christian, branch `integration`):** `PROVIDER=gemini bash rehearsal/g509/replay_agent.sh` stopped at start-up with `--provider gemini: the key does not work (gemini: RuntimeError: Cannot send a request, as the client has been closed.)`. The same key had just run `run_perception.py --send`, so the key was fine.
- **Cause:** `check_gemini` wrote `genai.Client(api_key=key).models.list(...)`. In google-genai 2.34, `Client.models` keeps only the client's inner connection, and `Client.__del__` closes that connection. The temporary `Client` was garbage-collected as soon as `.models` was read, so the request went out on a closed connection. Reproduced without any network call: the old `check_gemini` fails this way with any key. The Claude check (`anthropic.Anthropic(...).models.list(...)`) happened to be safe (its resource keeps the client), but used the same pattern.
- **Fix (`agentlab/providers.py`):** both checks keep their own client in a variable for the whole check and close it at the end; it is never reused. The run already builds its own clients: one per run for the video check and the second look (`video_client`, kept by `AgentTriage`), and Pydantic AI's own client for the brain on Gemini (checked open after garbage collection).
- **Model check at start-up (free):** the check now lists every model the key can use (paged) and requires the three chosen models (triage, video check, second look) to be listed; a dated id counts for its short name. A missing model gives, for example, `model not available to this key: gemini-4-hydrogn (second look), did you mean gemini-4-hydrogen? (… models listed)`. Forced provider: stops with "the key works but a chosen model is missing"; auto: falls back to Gemini and prints why. `gemini-4-hydrogen` was called for real in Joshua's experiment 1 on 21 November (`results/step4_20261121-1131.md`), so it existed then; the check will confirm it with Christian's key.
- **`scripts/check_provider.py`:** the same free check on its own, with the same settings as `evaluate.py`: key accepted or not, and each chosen model present or not, per provider; exit code 0 when ready. Christian runs it with his own key; not run here.
- **Tests (`tests/test_providers.py`, 34 → 46):** a fake SDK client built like google-genai's (`models` holds only the connection; closing or garbage collection closes it; any request after that raises the same RuntimeError). On the old `providers.py` both checks fail with exactly the rehearsal's message; on the new one they pass. Also: every role gets an open client after the check (Claude and Gemini), the Gemini brain's client stays open, the real google-genai and anthropic clients checked with a local HTTP transport, the model availability messages, and the script. A fixture now refuses any network connection in this test file. During development, two first versions of these tests did reach the network before that fixture (one free model listing each to Google and Anthropic, with invented keys, both refused); none since.
- **Results:** Joshua's suite 769 passed (757 + 12 new; `test_repeats_aggregate`, the known timing-flaky test, passed this time). Ours 528 passed (15 min). `i1_check` OK on G326, G421, G424. G509 fallback demo identical, committed output unchanged.
- **Rehearsal scripts:** `rehearse.sh` uses `--frozen-tag v1-integration-provider-2`; `replay_agent.sh` stops if the checkout does not contain that tag, and says to run `check_provider.py` first.

**Agent provider choice and the G509 rehearsal (5 December 2026, afternoon, in English)** — changes in Joshua's code only (`cctv-playground/`), none in `src/` or `tests/`; no paid call during development:
- **Rehearsal (Christian):** `cctv-playground/perception_runs/g509-rehearsal-20261205-1257`. The chain made 5 Gemini calls for 0.0088 USD and found 1 intrusion; every field was present. The card reached the guard at 16:13:13 for an event that started at 16:13:00. The agent stopped on `ModelAuthenticationError 401 invalid x-api-key` (`claude-haiku-5-5`), the card was passed to a person, and the screen said "evidence clip missing".
- **Missing clip, cause:** the site is right (`rehearsal/g509/index.json` points at the G509 video; the recorder cuts a 33 s clip from it). Evidence only came from the agent's own tool calls, and the agent failed before its first call. **Fix:** when the agent does not finish (model error, budget reached, or an exception in the triage), the alert gets the stand-in triage's clip (20 s before first seen to detection), cut outside the agent's trace (`routes.fallback_clip`, used in `AgentTriage` and in the two exception paths of `routes.handle`). A finished verdict is unchanged; Joshua's golden replay is unchanged.
- **Provider choice** (`agentlab/providers.py`; `evaluate.py`, `triage_agent.py`, `video_check.py`, `event_check.py`, `usage.py`, `run_log.py`): `--provider auto|claude|gemini` (default auto), `--triage-model`, `--video-model`, `--second-look-model`, `--budget-usd`, `--model-config`; the same settings through `CCTV_*` variables or a YAML file (`models.example.yaml`). auto checks the Anthropic key (free: list one model), then the Gemini key, and stops before any alert if neither works. Defaults: Claude Haiku 5.5 / Haiku 5.5 / Sonnet 5.5 (Joshua's evaluated set); Gemini 3.6 Flash / 3.6 Flash / **4 Hydrogen** for the second look (the strongest Gemini of Joshua's experiment 1: 83% correct, 0.012 USD a clip; proposed, not evaluated). The Gemini video check sends the same 16 frames, prompt and schema as the Claude one (inline, no upload). The choice is printed at start-up and written to the agent's run folder (`run.json`, `audit.jsonl`, `run_log.jsonl`), not to the guard's screen. `report.py` and `rules_assistant.py` remain Claude-only: their tests pin that start-up, and they are outside `evaluate.py`.
- **Budget:** 0.30 USD per run by default. Once spent, the remaining alerts go to a person with no model call (rules in code applied, clip attached). The cap can be exceeded by one alert at most.
- **Agent cost per alert:** Claude, measured on Joshua's 3 real-site runs (51 alerts): median 0.004, mean 0.011, worst 0.067 USD. Gemini, estimated with the same tokens at Gemini prices, not measured: about 0.035 typical, 0.05 mean, 0.12 worst (16 frames at 1,120 tokens make a frame check about 0.015 USD against 0.002 for Haiku). At 0.30 USD the budget covers about 80 typical Claude alerts or 8 Gemini ones.
- **Tests:** `cctv-playground/tests/test_providers.py`, 34 tests with fake clients and models: settings precedence, start-up choice and refusals, free key checks, Gemini frame check request, agent on Gemini, budget stop, clip after a failed agent, `evaluate.py` stopping before any alert, `run.json` and audit line, run-log fields, rehearsal site path. Joshua's suite: 757 passed (723 + 34 new). Ours: 528 passed; `i1_check` OK; G509 fallback demo identical, pre-alert at 190 s.
- **Dependencies:** `pydantic-ai-slim[anthropic,google]` in `requirements-agent.txt`, installed in `cctv-playground/.venv`.
- **Rehearsal scripts:** `rehearse.sh` now uses `--frozen-tag v1-integration-provider` and `--provider` (env `PROVIDER`, default auto); `replay_agent.sh` replays only the agent on an existing perception folder (no new Gemini analysis of the video). The perception folder of the rehearsal is committed as text (images are git-ignored).

**Integration with Joshua's agent layer (5 December 2026, in English)** — no paid call, nothing changed in our code or in Joshua's:
- **Branch.** `group/agent-integration` (last commit `fcad25a`, 4 December 18:34 +0100, "rules task 9: README, site rules and the new run-log fields") has no common ancestor with ours. `integration` = `perception-prototype` + merge `71c2099` with `--allow-unrelated-histories`. Only conflict: the root `README.md` (add/add); both contents kept, ours first, under "Part 1 — Perception chain" and "Part 2 — Group project and agent". Joshua's commits touch nothing outside `cctv-playground/` and the README.
- **Our code against `v1-gel`.** `src/` and `tests/` differ from `v1-gel` (13 files), entirely through our own `3dd4f12` (English translation, 4 December, after the freeze): texts, labels (`cls_label` now English), `facts_fr`/`doubt_signals_fr` removed. No logic change, none from Joshua. So `v1-gel` no longer describes the code on `integration`; Joshua's `run_perception.py` refuses a paid run at `v1-gel` and accepts `--frozen-tag v1-integration`.
- **Tests.** Our suite (`pytest -q`): 528 passed (16 min). `i1_check.py`: OK on G326, G421, G424. G509 fallback demo (`arch_chain.py --demo-zone --cameras G509 --r1-confirm`): identical runs, 1 intrusion on cells [9, 10], pre-alert at 190 s, output byte-identical to the committed file. Joshua's suite (`cd cctv-playground && .venv/bin/python -m pytest -q`, own environment from his requirement files, 108 s): **722 passed, 1 failed**: `test_triage_agent.py::test_repeats_aggregate` (`2.0 == 2.01`) fails about 1 run in 5 alone; `evaluate.py:116` adds the measured wall time of the scripted triage, rounded to 0.01 s. Timing-flaky test, not a merge problem; left as is (his code).
- **Fields.** `check_perception_run.py` on our general evaluation (each unit's `incidents` and `status` copied unchanged into his layout): every incident field passes; 65 problems, all object hints without `calls.json` (our evaluation keeps calls in its manifest). Through `never_seen.py import`: passes. `perception_runs/dev-01`: passes. Mapping, and two differences of meaning (the label is not a "person check"; the agent layer does not show our pre-alert before the first label), in ALERT_FORMAT.md §12.
- **Rehearsal prepared, not run** (`rehearsal/g509/`): one-camera site index on the original G509 video (first 5 minutes, 16:10:00), our demo zone copied as `zones/G509.json`, a site profile naming that zone, empty roster and badge log (nothing explains the person on the stairs), and `rehearse.sh`. The site and profile load with Joshua's loaders. **Step 1 of `run_perception.py` on G509 (free) was not run: the permission check refused it in this session**, so the path is checked by reading the code, not by running it. Gemini side: 5 calls, guaranteed maximum 0.042 USD (pilot planning, 2026 prices), hard ceiling 0.10 USD.
- **Model choice, inventory only (Christian wants Gemini or Claude on each side; to be built later on a branch from `v1-integration`).**
  - *Our chain (boards):* the model is fixed in code: `triage_gemini.DEFAULT_MODEL = "gemini-3.6-flash"`, `HybridGemini(model=..., thinking_level="LOW")` (Google client only), prices in `triage_gemini.PRICES` (Gemini only). `gemini_pilot.py --model` accepts only Gemini models of `PRICES`; `general_eval.py` and Joshua's `run_perception.py` have no option. No Claude adapter.
  - *Joshua's agent:* the triage brain is a Pydantic AI model string, `evaluate.py --model` (default `anthropic:claude-haiku-5-5`): the option exists, but `make_agent` requires `ANTHROPIC_API_KEY` and only `pydantic-ai-slim[anthropic]` is installed, so a Gemini string fails as is. The video check and second look are fixed: `video_check.py` `DEFAULT_MODEL = claude-haiku-5-5`, `STRONG_MODEL = claude-sonnet-5-5`, always `claude_check`. Gemini exists only in his model comparison (`event_check.gemini_check`, `scripts/compare_models.py`): not wired to the agent.
  - *Proposal:* our side, a `ClaudeBoards` class next to `HybridGemini` with the same `ask(call, jpeg)` / `answer_fn(boards)` interface (one image, the same question, the same JSON schema as structured output), Claude prices in `PRICES`, and `--provider gemini|claude` (default `gemini`) in our send scripts and in `run_perception.py`; `run.json` and every answer carry `provider`, `model` and `evaluated` (`false` off the default). Joshua's side, `--provider claude|gemini` (default `claude`) choosing the brain string, the key check and a Gemini path in `VideoChecker._run`; `review.py` and the run log print "NOT EVALUATED configuration" when either side is not at its default (read from `run.json`).
  - *Cost [E]:* boards on Claude Haiku 5.5 about 0.0004–0.0006 USD a call (about 1,600 image tokens + 700 question at 0.10 USD/M, 300–800 output with thinking at 0.50 USD/M) against 0.0015 USD measured on Gemini 3.6 Flash (0.003 in 2027); on Sonnet 5.5 about 0.01 USD (6 times Gemini in 2026). Agent brain on Gemini 3.6 Flash: 7.5 times Haiku's token prices. Video checks (Joshua, experiment 1): Haiku 0.002, Gemini 3.8 Flash 0.003, Sonnet 0.020, Gemini 4 Hydrogen 0.012 USD a clip. No quality measured for Claude on boards.
  - *15 s limit:* Gemini on boards, measured median 3.1–3.4 s, p99 6.5–7.1 s. Claude on boards not measured (Joshua: Haiku 6.8 s on 16 frames, Sonnet 4.4 s on 8 frames). The limit stays at 15 s; a Claude provider needs its own pilot and rule 11.3 before any use.

**Analyse des échecs (3 décembre, 22 h)** — `GENERAL_EVAL_RESULTS.md` (document pour l'équipe), `general_eval_analysis.py` → `general_eval_analysis.json` ; aucun appel, aucune correction sur v1 :
- Bagarres ratées (17) : 6 classées PERSON_DOWN, 3 trop tardives (de 1,5 à 4 s), 6 actions brèves entre les 3 instants de la planche (CHAD jouées de 3 à 7 s, Fighting012), 1 trop sombre (Assault017), 0 perdue par V3, 1 erreur de découpe (Fighting024 : 5 s au lieu de 120 s). Pour information : 43/59 sans cette erreur ; 49/60 en comptant toute alerte partie à temps. Verdict inchangé.
- Chutes ratées (2) : Le2i Coffee_room_02 video (50), annotation [1, 1], aucune chute visible ; CHAD 2_071_1, personne invisible sur la planche.
- 136 incidents sans événement : 112 doublons zoom/V, 9 même événement, 11 autre classe ou hors quota, 4 sans annotation ; vraies fausses alertes : 2 à 4 (Fighting040, ABODA video5, paire ambiguë Fighting046). Échantillon de 30 (graine 20261208) : 29 sur un vrai événement. Charge : 1,6 fiche par événement, environ 16 s de relecture en plus par événement.
- **Branche d'équipe** : `main` local descendait de `group/perception-prototype` (78 commits d'avance, 0 de retard) ; intégré par avance rapide dans `perception-prototype`. `group/main` (README seul) n'a aucun ancêtre commun avec notre historique. Historique vérifié avant envoi : aucun secret, aucune vidéo, aucune image tirée des jeux de données, aucun fichier de plus de 1,2 Mo.

**Résultats de l'évaluation générale (3 décembre, 21 h 25)** — système gelé `v1-gel` (`83f835a`), envoi lancé par Christian ; `general_eval_report.md`, `general_eval_results.json`. Aucun changement du système après lecture (15.3).
- **Personne au sol : RÉUSSITE.** 58 sur 60 signalées dans le délai (96,7 %, intervalle 91,7–100 %) ; délai médian 6,5 s, pire 12,4 s (délai cible 60 s). Le2i 48 sur 49, CHAD 10 sur 11. Hors quota (UCF) : 28 sur 36.
- **Bagarre : ÉCHEC.** 43 sur 60 (71,7 %, intervalle 60–83 %, borne haute sous 90 %) ; délai médian 12,3 s, pire 28,4 s (cible 30 s). UCF Fighting 18 sur 24, UCF Assault 18 sur 24, CHAD 7 sur 12.
- **Objet abandonné : non évalué** (1 seul événement éligible, ABODA, raté ; 11 dépôts non éligibles, 0 incident apparié). **Intrusion : non évaluée** (démo G509 seulement). **Incendie : non couvert.**
- **Base normale calme** (25 unités, 2,15 h) : **0,93 fausse alerte par heure**, intervalle 0–2,64 : **indéterminé** (seuil 2) ; **coût 0,63 $ par caméra-heure en 2027 relecture comprise**, intervalle 0,43–1,01 : **RÉUSSITE** (seuil 1,56 $) ; 0,25 $/h aux tarifs 2026.
- **Base normale chargée** (G424 seule, 20 min) : 3,0 fausses alertes par heure (1 notification), 1,41 $/h en 2027 relecture comprise ; une seule caméra, pas d'intervalle : **indéterminé**.
- **Technique** : 1 229 réponses valides, 1 hors schéma (G331 : réflexion de 981 jetons, réponse coupée au plafond de 1 024 jetons de sortie), 3 au-delà de 15 s (G424, 15,5 à 26,5 s), 4 fenêtres non jugées, 0 plantage ; délais médiane 3,1 s, p99 7,1 s ; **1,91 $ dépensés** sur 6,99 $ garantis.
- Sur les découpes du rappel, 136 incidents ne correspondent à aucun événement de la vérité (dont les doublons zoom + V, limite 11.4) ; rapportés à part, ils ne comptent pas dans les fausses alertes.

**Pilote réel et gel (3 décembre, nuit)** (ARCHITECTURE.md 11.4) :
- **Pilote lancé par Christian** : 152 appels, 152 tentatives, 0 réponse hors schéma, 0 au-delà de 15 s (médiane 3,4 s, p99 6,5 s, max 7,2 s), 0 fenêtre non jugée, 0 plantage, relance sans appel répété, 0 horloge manquante, pré-alerte G509 avant toute réponse, **0,2305 $** (0,0015 $ par appel). **La limite reste à 15 s.**
- Fichiers commités : `pilot/` (manifeste, réponses, journaux ; aucune image), `gemini_pilot.json`, `gemini_pilot_report.md`, `gemini_pilot_incidents.json` (rejeu sans appel par `pilot_incidents.py`).
- **Vérification de la fusion, incident par incident** :
  - G509 : 9 fenêtres R1 → 6 intrusions, toutes sur l'ancre [9, 10] (la zone) ; chaque coupure vient d'un écart ≥ 60 s (dont 310 → 380 s à 60,0 s pile, F2) : **conforme**.
  - Rest_FallOnFloor 2 et Fight_OneManDown 4 : la même réponse signale l'événement sur Z1 et sur V ; 5.1 interdit de fusionner V (plein cadre) avec un incident localisé, F1 interdit de fusionner deux classes : **conforme, gardé tel quel** (le changer serait un réglage). **Limite connue : fragmentation** (ARCHITECTURE.md 14).
  - **Bug trouvé et corrigé** : sur 384×288, un zoom couvre toute la grille et l'ancre prenait les 4 premières cellules (ex. [4, 5, 6, 10], trois colonnes), pas un bloc de 2×2 comme l'exige 5.1. `hybrid.zoom_anchor` garde la cellule propre du zoom et les plus couvertes du même bloc ; test ajouté. Rejeu : seule Rest_WiggleOnFloor change, **1 → 2 incidents** (la fenêtre 20–30 s ne fusionnait que par l'ancre trop large). Rien ne change sur MEVA.
- **Procédure d'envoi corrigée avant le gel** : la sélection est lue dans `data/eval/run/selection.json` (copie commitée `general_eval_selection.json`) ; l'envoi refuse une sélection qui n'a pas été préparée sur `v1-gel` (test ajouté). Comme ce journal est commité après le gel, **l'envoi et le scoreur se lancent depuis `git checkout --detach v1-gel`**.
- **Préparation de l'évaluation sur `v1-gel` (`83f835a`)** : chaîne réelle sur les 175 unités, aucun appel. **Comptage exact : 1 230 appels, 6,99 $ garantis** (reprises comptées), plafond 12 $, **aucune réduction** de la base normale, pas de refus. Dépense attendue : 1,85 $ au coût mesuré au pilote (0,0015 $ par appel), 2,58 $ à 0,0021 $. Par source : UCF Fighting 282, Assault 196, CHAD 97, Le2i 68, ABODA 94 ; MEVA G300 46, G328 38, G331 61, G638 38, G326 18, G424 116 ; UCF normales 79 ; CHAD normales 97 (`general_eval_selection.json`).
- **Gel `v1-gel`** (`83f835a`) : commit étiqueté, arbre propre (fichiers non suivis ignorés par la vérification : `experiments/p1_runs/`, `experiments/image_input_study/`, `gemini_pilot_smalltest.*`, verrou LibreOffice).

**Contrôle et corrections de la vérité, scripts d'envoi (3 décembre au soir)** (aucun appel réel) :
- **Contrôle à l'œil de Christian** (`truth/controle_ia.csv`, rempli) : **9 sur 10 d'accord**, sous le seuil de 2 erreurs. Ligne 1 (Assault038) : bagarre juste, personne au sol oubliée. Ligne 4 (Fighting035) : pas d'accord, la vidéo avait été écartée à tort comme indécidable. Lignes 5 à 7 : 3_104_1 et 4_112_1 montrent la même scène sous deux angles.
- **Corrections, sans aucune sortie du système** (planches toutes les 2 s) :
  - critère d'exclusion moins sévère : **Fighting035 et Fighting031 réintégrées** ; Fighting005 et Assault037 restent indécidables ; Assault048 se comprend mais reste exclue (changement de cadrage) ;
  - personnes au sol ajoutées dans Assault038, Assault007, Assault033, Fighting038, Fighting028, Fighting040 ;
  - tirage recalculé : bagarres UCF Fighting 24 (24 vidéos, Fighting051 sort), Assault 24, CHAD 12 ; personnes au sol CHAD 11 + Le2i 49 ; **36 personnes au sol hors quota** dans les vidéos UCF ; 131 découpes (12 réencodées) ; **1 398 appels, 2,93 $ attendus, 6,99 $ garantis**.
  - Empreintes : `truth/ai_annotations.json` `82cc88f5…dc` ; `truth/controle_ia.csv` (rempli) `d28cc470…b5` ; `general_eval_truth.json` `b5ff337b…00` ; `general_eval_cuts.json` `99445571…f9` ; `truth/chad_ai_classes.csv` inchangé.
- **Pilote (`gemini_pilot.py`, section 11)** : la chaîne réelle complète sur 20 min de G509 (zone de démo, détecteur sur R1), 20 min de G299 et les 4 clips CAVIAR (Rest_FallOnFloor, Rest_SlumpOnFloor, Rest_WiggleOnFloor, Fight_OneManDown) ; question v3, réflexion LOW, branche objet active.
  - **Manifeste préparé** (`data/gemini_batches/pilot/`, hors git) : G509 21 appels, G299 112, CAVIAR 19 ; **152 appels, 1,13 $ garantis** (borne par appel, fenêtres à candidat de règle comptées deux fois). Plafond par défaut **1,20 $** (`--ceiling` pour le changer).
  - Le script affiche fenêtres et coût maximal, attend `send` au terminal, vérifie planches et questions, archive chaque tentative (réponse, jetons, coût, délai, schéma, plus de 15 s), reprend sans repayer, applique le plafond avant chaque tentative sans s'arrêter, et écrit `gemini_pilot.json` et `gemini_pilot_report.md` : plantages, réponses hors schéma, délais (médiane, p95, p99, maximum) et **règle de 11.3 calculée**, relance sur le journal, doublons de fusion, horodatages, pré-alerte avant toute réponse, mode dégradé, coût par appel et par caméra-heure, 20 planches tirées pour l'œil.
  - **Essai à blanc complet** (faux client : délais de 4 à 9 s, un sur 13 à 16 s, un sur 17 hors schéma) : tout va au bout ; relance 0 appel, mêmes incidents ; 0 doublon ; 0 horodatage manquant ; pré-alerte de G509 avant toute réponse (`gemini_pilot_dryrun_report.md`).
- **Évaluation générale (`general_eval.py`, section 15)** : `--prepare` (refuse hors `v1-gel` ou arbre modifié ; chaîne réelle sur chaque découpe et chaque vidéo de la base normale, source par source ; comptage exact ; coût garanti ; réduction de la base normale seulement, ou refus), `--send` (mêmes vérifications, `--chad-agreed` exigé pour CHAD, attente de `send`, plafond 12 $ sans arrêt au milieu, reprise sans repayer), `--score` (aucun appel : appariement écrit d'avance, mesures de 15.6, bootstrap par unité, verdicts de 15.7).
  - **Essai à blanc** sur une unité par source (8 unités, 42 appels fictifs) : parcours complet jusqu'au rapport (`general_eval_dryrun_report.md`) ; le refus hors gel est testé.
  - Module commun `send_common.py` ; tests `tests/test_pilot_eval.py` (archive et reprise, plafond, règle 11.3, appariement et délais, verdicts, bootstrap, réduction de la base normale, refus hors gel, doublons de fusion, refus sans `send`).
- **Plus de calendrier fixe** (décision de Christian) : pilote dès maintenant, gel dès le pilote clos, évaluation dès le gel (ARCHITECTURE.md 15.9).

**Vérité terrain de l'évaluation générale, 3 décembre** (ARCHITECTURE.md 15.5 ; `ai_truth.py` ; aucun appel, rien envoyé) :
- **Décision de Christian :** pas d'étiquetage manuel par l'équipe, pas de scènes filmées. On prend d'abord les annotations d'origine des jeux ; là où il manque une information, une IA annote. L'annotateur n'est jamais Gemini, c'est Claude (Opus 5.5) qui regarde des planches d'images horodatées. Il ne voit jamais de réponse ni de décision du système : le système n'a jamais tourné sur ces vidéos. Les annotations sont figées et commitées avant toute évaluation.
- **Réserve à dire avec les résultats :** Claude a aidé à concevoir le système ; il n'est pas un tiers. Le contrôle à l'œil de Christian borne ce biais.
- **Par source :**

  | Source | D'origine | Ajouté par IA |
  |---|---|---|
  | Le2i | début et fin de chaque chute | rien |
  | UCF-Crime, test | annotation temporelle officielle (`Temporal_Anomaly_Annotation_For_Testing_Videos.zip`, site du CRCV, SHA-256 `3b118631…`, hors git) | la règle unique (caméra fixe, un seul plan) |
  | UCF-Crime, entraînement | la classe de la vidéo | moment de chaque bagarre et personne au sol, règle unique ; planches toutes les 4 s (± 4 s) ; 84 vidéos vues (Fighting jusqu'au rang 35, Assault jusqu'au rang 35) |
  | CHAD | segments anormaux binaires | classe des 190 segments, sur des images recadrées autour des boîtes de personnes de CHAD : **12 bagarres, 11 personnes au sol, 167 autres** (courses, jeux de balle, vélos) |
  | ABODA | **aucune vérité** (README seul, historique git vérifié) | dépôt, dernière présence du propriétaire, reprise ou fin, 12 dépôts |
  | Base normale | MEVA : activités annotées (aucune chute, bagarre ni abandon ; un dépôt sur G331 sans abandon) ; UCF : « Normal » ; CHAD : aucune image anormale | rien |

- **Règle unique sur UCF** : beaucoup de vidéos sont des montages : 13 Fighting et 12 Assault écartées dans l'ordre du tirage (caméra qui bouge ou zoome, plusieurs plans, rejeu, image illisible).
- **ABODA ne teste presque pas notre règle objet** : dans 11 dépôts sur 12, la vidéo finit (ou l'objet est repris) 18 à 47 s après le départ du propriétaire ; la branche objet attend 60 s. Seul video11 (gare bondée, propriétaire non identifié) est éligible. L'objet abandonné est donc **« non évalué »** ; les 11 autres dépôts sont rapportés à part (une alerte y serait prématurée).
- **Tirage** (`general_eval_recall_draw.json` appliqué mécaniquement) : **bagarres 60** = UCF Fighting 24 (23 vidéos dont 3 de test), UCF Assault 24 (24 vidéos dont 1 de test), CHAD 12 ; le manque de CHAD (8) est passé un à un à Fighting puis Assault. **Personnes au sol 60** = CHAD 11 + Le2i 49. Hors quota : 24 personnes au sol dans les vidéos UCF. Intrusion : démo sur G509, sans chiffre.
- **Découpes** (`general_eval_cuts.json`, `data/eval/cuts/`, hors git) : 130, dont 12 réencodées ; les autres sont la vidéo entière.
- **Coût** (borne : un appel par fenêtre de 10 s des découpes ; comptes V3 mesurés pour MEVA) : **1 400 appels, 2,93 $ attendus, 7,00 $ garantis, plafond 12 $ inchangé**. Rappel 122,6 min (797 appels), base normale 149 min (603 appels). Calcul complet estimé à 1 h 15 – 1 h 40.
- **Critères (15.7)** : bagarre et personne au sol décidables avec 60 cas (réussite à 54, échec à 48 ou moins) ; personne au sol rapportée en deux lignes, car Le2i (49) ne mesure que le jugement de Gemini et CHAD (11) seul la chaîne complète ; objet abandonné et intrusion « non évalués ».
- **Vidéos normales UCF (décision de Christian)** : ordre figé, plus de 12 min sautées, jusqu'à environ 12 min : **12 vidéos, 12,8 min**, CRC vérifiés (`fresh_data.py ucf_normals`). Normal_Videos_935 (60 min) supprimée avec son lien physique ; elle a été réextraite une fois pour mesurer sa durée, puis jetée (0,9 Go téléchargés pour rien).
- **Contrôle de l'IA** : 10 vidéos tirées (graine `20261208|controle-ia`) dans `truth/controle_ia.csv` ; **fait par Christian : 9 sur 10** (plus haut).
- **Empreintes figées :**

  | Fichier | SHA-256 |
  |---|---|
  | `truth/ai_annotations.json` | `b9a41c30435cc13a96f5c2f23eca1df2ad39eebb166c7c1c0eaad492baf5c814` |
  | `truth/chad_ai_classes.csv` | `63fe110f9c9f19221da1522eb3f8d9713fd2edb1e1b9785392d8d0fddb8b68ee` |
  | `truth/controle_ia.csv` (vide de réponses) | `4e1cd2aa4b6a52a7e98581b86329e2ac6c5eae9879be42742da4c695ee4528ab` |
  | `general_eval_truth.json` | `0f579317845d045ce5f74137595800cf14ba3fb55fb3d4cc35b946212234219e` |
  | `general_eval_cuts.json` | `acdb81df1dea0ed8f29d5df5431819256781bf3dd247c53ec565c40a47737d12` |

- **Retiré du plan :** feuilles d'étiquetage de Julian et Roy, feuille des scènes filmées, zones MEVA, second lecteur. Les fichiers restent dans `data/eval/labels/`, `data/eval/videos/`, `data/eval/hidden/` (hors git, non supprimés) ; `labeling/INSTRUCTIONS.txt` et `fresh_data.py sheets` sont caducs.
- **Espace disque : les 4 Go manquants sont expliqués.** Un environnement Python `~/pytorch-test` (torch pour puce Intel XPU, triton, oneccl, sycl) a été créé le 2 décembre entre 23 h 09 et 23 h 20, hors de cette session : **6,9 Go**, en liens physiques avec le cache `~/.cache/uv` (supprimer l'un seul ne libère rien). S'y ajoutent une nouvelle version de Claude Code (0,42 Go, 3 décembre) et trois paquets snap mis à jour le 2 décembre (mesa, gnome-core26, firefox ; environ 1 Go, dont les anciennes versions peuvent encore être gardées par snap). ABODA occupe 0,54 Go au lieu de 0,27 (vidéos et pack git). Les liens de `data/eval/videos/` ne prennent pas de place. Rien n'a été supprimé.

**Données neuves préparées, rien téléchargé** (`general_eval_sources.json`, `meva_general_selection.json`) :

| Source | Fichiers | Taille | Durée | Note |
|---|---|---:|---:|---|
| MEVA, 4 caméras jamais utilisées : G300, G328, G331, G638 | 16 fichiers de 5 min | 2,16 Go | 80 min | les seules hors des champs de vue déjà utilisés ; aucune chargée |
| UCF-Crime : Fighting, Assault, Arson, Explosion (50 chacune), 50 normales de test | 250 membres de l'archive | 8,57 Go | environ 640 min [E] | extraction vidéo par vidéo vérifiée (répertoire central lu à distance) ; la liste de test n'a que 5 Fighting et 3 Assault |
| ABODA | 11 vidéos | 0,27 Go | 20,9 min | plusieurs trop courtes pour 60 s d'absence |
| Le2i | 1 archive | 8,95 Go | — | anti-robot : téléchargement à la main ; garder 30 vidéos puis effacer l'archive |
| PETS 2006 | 7 archives | 6,6 Go | — | injoignable d'ici |

Disque : 30,70 Go libres (et non 37), 22,7 Go utilisables ; environ 16 Go gardés, pic d'environ 11 Go pendant Le2i.

**Évaluation générale réduite** (ARCHITECTURE.md 15.4 bis à 15.9, `general_eval_reduced.json`) :
- **Rappel** sur des découpes : 60 s avant le début et 60 s après la fin de chaque incident ; pour un objet, jusqu'à 150 s après la dernière présence du propriétaire. Règle figée dans `general_eval_cut_rule.json` avant toute étiquette. Sources : UCF-Crime Fighting et Assault, CHAD (bagarres et chutes), Le2i (toutes les chutes), ABODA, scènes filmées, et à part 3 clips CAVIAR.
- **Fausses alertes et coût** sur 2,9 h de vidéo normale continue seulement : 4 caméras MEVA neuves (80 min), G424 (20 min, seule caméra chargée), G326 (20 min), 8 clips normaux CHAD (24 min), 30 min de vidéos normales UCF tirées avec graine.
- **Incendies exclus** (non couverts) : Arson et Explosion ne sont plus téléchargés.
- **Incidents gardés [E]** : bagarre plus de 125, personne au sol environ 150 (dont 143 chutes jouées de Le2i), objet abandonné environ 17, intrusion quelques-unes.
- **Coût avant tirage** : 3 791 appels, 7,93 $ attendus, 18,96 $ garantis. **Après le tirage de Christian** (60 bagarres, 60 personnes au sol) et la plus petite réduction de la base normale (vidéos normales UCF de 30 à 12 min, base de 2,6 h) : **2 399 appels, 5,02 $ attendus, 11,995 $ garantis, plafond 12 $** (`general_eval_drawn.json`). Calcul : environ 1 h 50 à 2 h 35 en tout.
- **Décidabilité (15.7)** : avec 60 cas, réussite à 54 ou plus (90 % : intervalle exact 79,5 % à 96,2 %), échec à 48 ou moins, indéterminé entre les deux. Objet abandonné (environ 17) : réussite seulement à 17 sur 17. Intrusion (quelques cas) : jamais de réussite possible.
- **Temps de calcul mesuré** sur ce CPU : la validation de l'étape 2 a pris **8 minutes au total** pour 4 × 20 min (4 processus en parallèle ; 7,7 à 8,0 min par caméra chargée). Pour le plan réduit : environ 75 min de calcul local, 65 à 135 min d'appels, 15 min de mesures. Calcul local lundi soir après le gel, envoi mardi 9 h.
- **Le2i : ce qu'il mesure** (noté aussi dans ARCHITECTURE.md 15.4 bis). Vidéos de 12 s en moyenne, R2 ne peut pas s'y déclencher : **Le2i mesure le jugement de Gemini sur des chutes vues dans une ou deux fenêtres, pas la chaîne complète.** La chaîne complète sur les chutes se mesure sur CHAD. Les 60 vidéos sans annotation de Lecture room et d'Office ne sont pas utilisées. **L'archive Le2i a été supprimée par Christian** ; les 99 découpes (`data/le2i/cuts/`) et le manifeste restent.
- **Sources neuves téléchargées le 2 décembre** (`fresh_data.py` ; rien dans git ; espace libre vérifié avant et après chaque source, jamais sous 8 Go) :

  | Source | Fichiers | Vérification | Libre avant → après |
  |---|---|---|---|
  | ABODA (`data/aboda/repo`) | 11 vidéos, 20,9 min | `git fsck` complet ; tailles identiques à celles de l'API GitHub ; SHA-256 notés | 47,04 → 46,50 Go |
  | MEVA G300, G328, G331, G638 (`data/meva/videos`) | 16 fichiers de 5 min, 80,1 min | tailles identiques au listage du dépôt (l'ETag en plusieurs morceaux ne permet pas de contrôle MD5) ; SHA-256 notés | 46,50 → 44,34 Go |
  | UCF-Crime (`data/ucf_crime`) | Fighting 50 (143,9 min), Assault 50 (72,2 min), 1 vidéo normale | extraction membre par membre ; CRC-32 et taille de chaque vidéo comparés au répertoire de l'archive | 44,34 → 40,06 Go |

  - ~~Les vidéos d'incident sont gardées entières en attendant l'étiquetage~~ : découpées le 3 décembre à partir de la vérité terrain (plus haut).
  - **Ordre des vidéos normales UCF** figé avant tout téléchargement (`general_eval_normal_draw.json`). **La première tirée (`Normal_Videos_935`) dure 60 minutes** : la règle « jusqu'à 12 min, la dernière gardée entière » en garde donc 60, ce qui ajouterait environ 290 appels (1,44 $ garantis) et ferait dépasser le plafond de 12 $. **Décidé le 3 décembre** : les vidéos de plus de 12 min sont sautées (plus haut).
  - Les caches 384 px des 4 caméras MEVA neuves (environ 2 Go) ne sont pas encore construits : ils le seront après le gel, avec le calcul local.
- **Feuilles d'étiquetage à l'aveugle, caduques depuis le 3 décembre** (`fresh_data.py sheets` ; `data/eval/labels/`, ignoré par git ; instructions dans `labeling/INSTRUCTIONS.txt`, copiées à côté des feuilles) :
  - une feuille par source pour Julian et une feuille de second lecteur (20 %, tirée avec graine) pour Roy. Colonnes : id, chemin, durée, classe (bagarre, personne au sol, objet abandonné, intrusion, rien, indécidable), début, fin, dernière présence du propriétaire (objets seulement), notes, lecteur ;
  - **identifiants opaques et ordre aléatoire** (graine `20261208|sheet|<source>`). Les vidéos sont atteintes par des **liens physiques** dans `data/eval/videos/<source>/` : contrairement à des liens symboliques, ils ne montrent pas le nom d'origine (par exemple `Fighting038_x264.mp4`). La correspondance est dans `data/eval/hidden/`, que les étiqueteurs n'ouvrent pas ;
  - **CHAD : nouvelle feuille.** L'ancienne (`data/chad/labels/chad_label_sheet.csv`, gardée pour le plan de posture) montre l'annotation d'origine (`anomalous_segments_s`) et des noms qui révèlent l'anomalie (suffixe `_1`) : elle enfreint la règle d'aveugle ;
  - la feuille MEVA couvre les 16 fichiers des caméras neuves et les 8 fichiers de G424 et G326. **Les intrusions ne s'étiquettent qu'une fois les zones dessinées par Julian sur une image de référence**, ce qui reste à faire.

  | Feuille vide | Lignes | SHA-256 |
  |---|---:|---|
  | `chad_julian.csv` | 142 | `b1258022653d9dfe9643f8a70ffb91a6b0d6c67e41026b4c7b760cf7e4cd3ecf` |
  | `chad_roy_20pc.csv` | 28 | `aad050fc9db0c5b85ae419cc72279079905bd7a42d6a53e9a29c1b96a162e6d1` |
  | `ucf_julian.csv` | 101 | `29c5b38e4821078abc4f9921b926e36d78ac8e7b85b087a74295d5c5f12d5278` |
  | `ucf_roy_20pc.csv` | 20 | `39d9478d4e235aa60aafcb23999f8e5107fe4416c60aeabd69777a100a861094` |
  | `aboda_julian.csv` | 11 | `a3dc5b1c1cbf13cb0a3a7ca4d8e0bcd010ca66aa818121dbce205db999cb5e34` |
  | `aboda_roy_20pc.csv` | 2 | `da86acd303cfc1fb9ef69f12df16447da19b5bd6073849c0c0407338eb174c7e` |
  | `meva_julian.csv` | 24 | `063236a5f89cbc685be3b7e159e747f8c7d210e38a4d7b577354c5396f7cf64d` |
  | `meva_roy_20pc.csv` | 5 | `544bb622a9c3b577c55a450af557838ee68da0512f3d75cff8d81d97507260b4` |
  | `filmed_julian.csv` (en-tête seul) | 0 | `e57e93018b782b02facaf8b08be605decebefd6b71dfd946fc4935fd05580e9f` |

- **Le2i, préparé le 2 décembre** (`le2i_manifest.json`, découpes dans `data/le2i/cuts/`, archive gardée jusqu'à la relecture de Christian) :
  - archive de 9 608 701 260 octets (les 8,95 Go du portail sont des gibioctets), SHA-256 `01df91e3…`, CRC de tous les fichiers vérifiés ; elle contient 6 archives de scène stockées et un README (320×240, 25 i/s ; certaines vidéos sont en fait en 320×180 et à 24 i/s) ;
  - 190 vidéos : Coffee_room_01 (48, 48 chutes), Coffee_room_02 (22, 14 chutes), Home_01 (30, 30 chutes), Home_02 (30, 7 chutes), Lecture room (27) et Office (33) **sans aucun fichier d'annotation**. Le dossier d'annotations de Coffee_room_02 s'appelle `Annotations_files` ;
  - **99 chutes découpées** selon `general_eval_cut_rule.json`, dans l'ordre de tirage figé. Le nom d'une vidéo, pour le rang, est son chemin dans son archive de scène (par exemple `Coffee_room_01/Videos/video (1).avi`) : précisé avant toute extraction, c'est le seul nom unique ;
  - **les vidéos sont courtes : 12 s en moyenne (5,3 à 78 s)**. La découpe garde la vidéo entière dans 98 cas sur 99, et **la vidéo ne commence en médiane que 6 s avant la chute** (0 s dans certains cas). La chaîne n'aura donc pas les 60 s de mise en route prévues : sur Le2i, le rappel mesure surtout ce que Gemini voit dans une ou deux fenêtres, pas la chaîne complète. À dire avec le résultat ; pas de décision prise ;
  - les 59 chutes de la part Le2i (premières dans l'ordre de tirage) font au plus **95 appels au lieu de 354** estimés, soit 1,29 $ de moins sur le coût garanti ;
  - les 60 vidéos de Lecture room et d'Office ne sont pas découpées : sans annotation, elles ne peuvent entrer dans le rappel qu'après l'étiquetage à l'aveugle de Julian (décision de Christian).
- **Le2i** : téléchargement à la main (instructions plus bas), puis `le2i_prepare.py` (vérifie les CRC, garde les découpes autour des chutes, efface l'archive sur demande ; testé sur une archive synthétique).

**Le2i, téléchargement à la main** (à faire par Christian) :
1. Ouvrir dans un navigateur, JavaScript activé (contrôle anti-robot) : https://search-data.ubfc.fr/imvia/FR-13002091000019-2024-04-09_Fall-Detection-Dataset.html
2. Cliquer sur **Download FallDataset.zip** (8,95 Go, licence CC BY-NC-SA, DOI 10.25666/DATAUBFC-2024-04-09).
3. Déposer le fichier, sans le décompresser, à `/home/xian/Projects/security-augmented/data/le2i/FallDataset.zip` (dossier ignoré par git).
4. `.venv/bin/python -I experiments/cv_filter/le2i_prepare.py --list` : montre la structure de l'archive, n'écrit rien.
5. `.venv/bin/python -I experiments/cv_filter/le2i_prepare.py` : vérifie chaque fichier, écrit `data/le2i/cuts/` et `data/le2i/manifest.json`.
6. Une fois le manifeste relu : `... le2i_prepare.py --delete-zip` efface l'archive.

**Disque, nettoyage autorisé par Christian (2 décembre).** Christian a ensuite supprimé les 14,01 Go de fichiers orphelins avec `hf_prune_orphans.py` : l'espace libre est passé de 21 à 34 Go, puis 36,09 Go avant la préparation de Le2i. Fait auparavant :
- **supprimés** : index des modèles Qwen3-VL-2B, de sa version GGUF, de SmolVLM2 et de SmolVLM (dossiers `models--…`) ; llama.cpp (`~/.local/share/llama.cpp-b12898`) ; `~/.roboflow/models/rf-detr-medium.pth` ; `data/chad/CHAD_Meta.zip` ; `data/meva/chain/` (anciennes planches de rejeu, que la démo de repli réécrit) ; `uv cache prune` (n'a retiré que 0,7 Mo).
- **Gardés**, comme demandé : vidéos et caches MEVA de G505 et G423.
- **Pas encore libéré : 14,01 Go.** Le cache Hugging Face range les fichiers des modèles dans `blobs/`, en sous-dossiers. Supprimer les dossiers `models--…` n'efface pas ces fichiers, et leur suppression m'a été refusée par le contrôle de permissions. Les modèles restants (ViTPose, deux modèles docling) se résolvent tous ; les 30 fichiers orphelins viennent des quatre modèles supprimés. À lancer par Christian : `! python3 /tmp/claude-1000/-home-xian-Projects-security-augmented/209f0e33-7d36-43fc-9229-7ee01eacf196/scratchpad/hf_prune_orphans.py --dry-run`, puis sans `--dry-run`. Le script refuse de toucher à quoi que ce soit si un modèle restant a un lien cassé.
- **Espace libre :** 21,14 Go avant (il était de 30,70 Go quelques heures plus tôt : le téléchargement Le2i de 8,95 Go en cours l'explique sans doute), 22,12 Go après ; environ 36 Go une fois les 14,01 Go libérés.

**Pourquoi 37 Go sont devenus 30,7 Go.** Les 37,18 Go ont été mesurés le 30 novembre, juste après le téléchargement de CHAD (CHAD_CHECK.md). Le 1er décembre, entre 14 h 35 et 15 h 22, l'essai de triage local a téléchargé 14,03 Go de modèles (Qwen3-VL-2B, sa version GGUF, deux SmolVLM), plus llama.cpp (0,08 Go). Les rejeux ont ajouté environ 0,3 Go. Cela aurait dû laisser environ 22,8 Go : il y en a 30,7, donc environ 7,9 Go ont été libérés entre-temps. `.venv-backup/`, présent le 1er décembre et absent aujourd'hui, en explique sans doute une grande partie, mais sa taille n'est plus mesurable ; le reste vient d'une activité hors du projet que je ne peux pas retracer.

**Pas construit :** écran opérateur, métriques d'incident (I4), scripts du pilote et de l'évaluation générale (P0). Le budget de vérification (I6) est abandonné : il reste un compteur d'appels et un plafond de 12 questions objet par caméra-heure [E].

**Architecture de référence :** ARCHITECTURE.md, seconde rédaction du 2 décembre, qui applique toute la revue [ARCHITECTURE_V1_CRITIQUE.md](ARCHITECTURE_V1_CRITIQUE.md). La première rédaction est dans `113ab57`.
- **Jamais envoyé :** la question v3 et la réponse à plusieurs constats. Un seul des 28 appels passés utilisait la question des fenêtres ordinaires.
- **Corrections de chiffres :** R2 seul passe sur G423 pour 2 variantes sur 12 ; au gymnase, Gemini n'a répondu NOTHING que 3 fois sur 5 ; coût par appel 0,00185 $ d'après les compteurs bruts, calculé et non facturé.

---

## 6. Décisions et règles de travail

- **Rendu : 11 décembre 2026.** Le code et une vidéo de 5 minutes où toute l'équipe apparaît. Points d'équipe les 2 et 9 décembre.
- **Équipe :**
  - Chris : perception et filtre.
  - Joshua : intégration, contexte du site, interface.
  - Roy : données.
  - Julian : validation.
  - Ziyi : business case, avec Roy.
  - Christian : partie modèle, Gemini.
- **Rôles des modèles :** Fable conçoit, Astra critique, Opus implémente, une étape à la fois.
- **Méthode :**
  - Figer et commiter le plan (fichier `*_plan*.json`) avant toute mesure.
  - Régler uniquement sur les 6 caméras de développement, jamais sur les caméras de test.
  - Relancer `i1_check.py` et la suite complète à chaque étape.
  - Un commit par étape.
- **Licences.** C'est un projet d'école : on ne s'en préoccupe plus.
  - Claude peut ouvrir les images MEVA et CHAD pour vérifier.
  - **Envoyer des images CHAD à une API externe (Gemini) demande l'accord explicite de Christian.** Un e-mail a été envoyé à l'université de Charlotte.
  - Rien de CHAD dans git : `data/chad/` est ignoré.
- **Matériel :** pas de carte NVIDIA, tout tourne sur CPU.
- **Gemini :** modèle `gemini-3.6-flash`. **Aucun appel payant sans que Christian tape `send`.** Les scripts affichent la liste et le coût maximal avant d'envoyer.
- **Zones interdites :** seulement des zones de démonstration non validées (G301, G509, G341, G423). Les scripts ne les lisent qu'avec une option explicite (`--demo-zone`).
- **Décisions de Christian (2 décembre)**, ARCHITECTURE.md 15.0 :
  - la règle d'exception sur la limite de 15 s est acceptée telle qu'écrite (au-delà de 5 % de réponses valides au-dessus de 15 s au pilote : 99e centile, plafonné à 30 s) ;
  - la réflexion MINIMAL passe en version 2 ;
  - accord pour envoyer des images CHAD à Gemini dans le cadre de l'évaluation générale ;
  - **rappel tiré** : au plus 60 incidents par classe pour les bagarres et les personnes au sol, au hasard avec la graine 20261208, stratifiés par source (bagarre : UCF Fighting 20, Assault 20, CHAD 20 ; personne au sol : F1 et toutes les chutes CHAD, puis Le2i jusqu'à 60) ; tous les objets abandonnés et toutes les intrusions. Ordre du tirage commité avant toute étiquette (`general_eval_recall_draw.json`) ;
  - **plafond de l'évaluation générale : 12 $** (coût garanti arrondi au dollar supérieur, au plus 12 $), sans jamais s'arrêter au milieu ; une reprise n'est faite que si le budget garanti restant la couvre ;
  - Le2i : Christian télécharge l'archive à la main ; **rien n'est fait dessus avant qu'il dise qu'elle est déposée**. Le script compte localement les appels prévus, les multiplie par une borne par appel qui ne peut pas être dépassée (0,004965 $), réduit la sélection avant de commencer par un tirage stratifié (graine 20261208) figé au gel, et refuse de partir au-delà de 7 $.
- **Le but est un système qui marche sur des sites jamais vus, pas un système réglé pour nos tests** (Christian, 2 décembre). Conséquences, détaillées dans ARCHITECTURE.md section 15 :
  - **Le lot 3 est un pilote technique** sur des données contaminées (G509, G299, chutes CAVIAR). On y corrige les bugs ; on n'y modifie ni la question, ni les seuils, ni les paramètres. Ses résultats ne sont pas une preuve.
  - **Gel** : après le pilote, code, question, seuils et paramètres sont figés dans un commit `v1-gel`. Aucun changement après avoir vu un résultat de l'évaluation générale ; tout changement ultérieur s'évalue sur un autre jeu neuf.
  - **Données neuves, plusieurs sources** : caméras de test MEVA et caméras MEVA neuves, CHAD étiqueté, UCF-Crime, PETS 2006 ou ABODA, Le2i, scènes filmées par l'équipe avec consentement.
  - **Vérité écrite à l'aveugle** par Julian (Roy en second lecteur), jamais par quelqu'un qui a vu le système.
  - **Critères écrits d'avance** : réussite si au moins 90 % des événements sont signalés dans le délai et si la borne basse atteint 75 % ; échec si la borne haute est sous 90 % ; sinon indéterminé. Les échecs sont rapportés au même titre que les réussites.
  - **Tout ce qui a été mesuré jusqu'ici** (lots 1 et 2, test de fumée, validations) l'a été sur des données de mise au point : ce sont des cas, pas des preuves de généralité.
- **Architecture retenue pour la version 1 : le chemin hybride** (ARCHITECTURE.md, seconde rédaction du 2 décembre).
  - **Une fenêtre, un appel**, clé (caméra, session, début de fenêtre, version de question). La question v3 a une base commune (FIGHT, PERSON_DOWN, OBJECT_LEFT) et une clause par zoom signalé ; la réponse est une liste de 0 à 3 constats. Zooms nommés Z1 à Z3 ; attribution : R1, personne immobile, objet, puis mouvement V3.
  - R1 garde sa pré-alerte sans modèle ; aucune réponse ne la retire. Le détecteur, s'il écarte un morceau, retarde l'intrusion sans la supprimer : la fenêtre part avec la clause R1.
  - **OBJECT_LEFT n'alerte que sur un candidat objet éligible** ; ailleurs il arme l'automate objet.
  - **Fusion :** même classe, au moins une cellule commune avec l'ancre fixe du premier signalement (4 cellules au plus), écart strictement inférieur à 60 s. L'ancre d'une intrusion est sa zone interdite. Après acquittement : silence 120 s, puis nouvel incident lié.
  - **Horloge :** du début observable dans la vidéo (éligibilité pour l'objet) à l'affichage de la bonne classe sur la bonne ancre à l'écran de l'opérateur.
  - **Objet abandonné, indispensable :** automate local par objet, observation toutes les 5 s, éligibilité à 60 s sans propriétaire, image « avant » sur la seule ligne du zoom objet, 12 questions par caméra-heure [E].
  - Incendie, rôdeur et immobilité debout : non couverts en version 1.
  - Le triage local par petit modèle vision-langage est abandonné en version 1.
  - Le lot 3 se fait en `LOW`. Il peut réfuter la rentabilité sur caméra chargée, pas la démontrer : zéro faux en 20 minutes laisse une borne de 8,99 par heure.

---

## 7. Questions ouvertes et risques

- **Bagarres** : un seul cas testé (CAVIAR, mal cadré). À tester sur CHAD après l'étiquetage.
- **Étiquetage CHAD** : à faire par l'équipe (`data/chad/labels/`, instructions dans `INSTRUCTIONS.txt`). Sans lui, chutes, sommeil et bagarres restent non mesurés sur des données réalistes.
- **Objets abandonnés** : non validés (1 sur 5 au lot 2). La branche de l'étape 2 tourne, mais elle ne repère aucun des 145 dépôts MEVA annotés, ses 3 questions sur G509 ne montrent aucun objet, et elle est aveugle dans une foule. Il faut des séquences d'abandon réelles (scénarios filmés avec consentement), et un contrôle qui écarte les changements de lumière avant la question.
  - La règle temporelle proposée (personne absente depuis N s, plus une image « avant » sur la planche) n'est pas construite.
  - Elle n'est pas validable sur CAVIAR : 8 des 9 événements d'objet sont trop proches de la fin du clip.
- **Nuit et infrarouge** : jamais testés (MEVA de jour uniquement).
- **Coût des caméras chargées** : à 80–85 % de l'opérateur en 2027 avec toutes les fenêtres V3, avant tout temps humain ; deux à trois fausses alertes par heure consomment la marge. Sur les 5 planches du gymnase, la réflexion moyenne est de 221 jetons (une réponse n'en rapporte aucun, les quatre autres vont de 163 à 391) : trop peu pour corriger la moyenne de 216.
- **Fausses alertes de Gemini sur les fenêtres ordinaires d'une caméra chargée** : jamais mesurées. Sur 5 planches du gymnase, Gemini répond deux fois OBJECT_LEFT (S04, S08). En 2027, la marge paie 2,28 relectures par heure sur G299 et 1,71 sur G341 : moins d'une erreur pour 150 à 210 fenêtres.
- **Valeurs choisies sans mesure dans ARCHITECTURE.md [E]** : délai de requête 15 s, péremption 20 s, silence de 120 s après acquittement, cadence de 5 s, 4 pièces objet, plafond de 12. À régler sur développement.
- **Calendrier** : les étapes 1, 4 et 2 tombent les 4, 5 et 6 décembre, week-end compris ; l'étape objet est la plus exposée.
- **Réflexion de Gemini** : piste d'économie à tester (ARCHITECTURE.md, section 12 : triplets LOW / LOW / MINIMAL sur 27 planches du lot 3, 54 appels) ; Google documente MINIMAL pour ce modèle. Le gain en jetons et la qualité sur la route V3 restent à mesurer (critique V1, §8).
- **Généralité** : rien n'est encore établi sur des données neuves. L'évaluation générale (ARCHITECTURE.md §15) le mesurera ; ses seuils (90 %, 75 %, 2 fausses alertes par heure, délais métier) sont proposés et attendent la validation de Julian avant le gel.
- **Sources de l'évaluation générale** : toutes téléchargées, vérité figée le 3 décembre (15.5). Restent : le contrôle à l'œil de Christian (10 vidéos), la réponse de l'université sur la licence CHAD.
- **Gemini a pu voir les jeux publics à l'entraînement** (UCF-Crime, CAVIAR, Le2i, ABODA, CHAD) : sans scènes filmées, aucune source n'est certainement inconnue du modèle.
- **Contrôle de lumière de la branche objet (fait)** : réglé sur les seules caméras de développement et des scènes synthétiques. Il prend un objet peu contrasté (moins de 25 niveaux de gris) pour de la lumière ; à vérifier sur les scènes filmées.
- **Aucune caméra MEVA chargée neuve** : la strate chargée de l'évaluation générale repose sur G424 (et G339 à part), déjà vues par V3.
- **Coût de l'évaluation** : 7,00 $ garantis estimés pour un plafond de 12 $ ; le comptage exact après le gel (reprises comprises) peut l'augmenter.
- **Petites personnes (moins de 52 px)** : détection non mesurée, faute de vérité terrain sur les caméras de développement.
- **Délai d'alerte réel** : non mesuré de bout en bout. Gemini a répondu en 4,0 s en moyenne au lot 1 [M].
- **Délai de réponse de Gemini avec la question v3** : mesuré au pilote, médiane 3,4 s, p99 6,5 s, maximum 7,2 s sur 152 appels : la limite de 15 s reste (11.3).
- **Fragmentation des incidents** (pilote) : un constat sur V et un sur un zoom pour le même événement font 2 incidents (5.1) ; une bagarre suivie d'une chute en fait 4. Conforme aux règles, gardée au gel. Sur la base normale, elle peut gonfler les fausses alertes ; l'évaluation publie les comptes de 5.4.
- **Ancre sur petite image** (CAVIAR, UCF, Le2i) : le zoom couvre toute la grille ; l'ancre est le bloc autour de sa cellule propre, pas forcément l'endroit du constat. Peut couper un incident en deux.
- **Écran opérateur** : built by Joshua and merged on 6 December; its tests have not been run in this repository yet.
- **Échantillons** : petits et choisis à la main (28 appels Gemini). Ce ne sont pas des taux.
- **Vérité annotée par IA** (3 décembre) : 44 des 48 bagarres UCF, les classes des 23 incidents CHAD et tout ABODA viennent de Claude, qui a aidé à concevoir le système. Précision des temps UCF d'environ ± 4 s. Le contrôle de Christian (10 vidéos) dira si le taux d'erreur dépasse 2 sur 10.
- **Objet abandonné non évaluable sur ABODA** : 1 seul dépôt sur 12 reste 60 s sans propriétaire dans la vidéo. Sans scènes filmées, la classe sera « non évaluée ».

---

## 8. Prochaines étapes, dans l'ordre

Détail, critères d'acceptation et replis : ARCHITECTURE.md, sections 11, 13 et 15.

| # | Étape | Responsables | Quand |
|---|---|---|---|
| 1 | ~~Chemin hybride~~ **fait à blanc** | Opus | fait |
| 2 | ~~Branche objet~~ **faite à blanc**, validation ouverte | Opus | fait |
| 2 bis | ~~Contrôle de lumière~~ **fait** : 0 question objet sur G509 | Opus | fait |
| P0 | ~~Scripts du pilote et de l'évaluation générale, scoreur~~ **faits** ; essais à blanc avec faux client | Opus | fait le 3 déc. |
| D | ~~Données neuves, vérité terrain, contrôle et corrections~~ **faits** (9 sur 10 au contrôle de Christian) | Opus ; Christian | fait le 3 déc. |
| 4 | ~~Écran opérateur minimal~~ **guard screen merged into `main`, 6 Dec** (`group/guard-screen`); its own tests still to run here | Joshua | done |
| 3 | ~~Pilote (lot 3)~~ **fait** : 152 appels, 0,23 $, critères techniques passés ; 1 bug corrigé | Christian ; Opus | fait le 3 déc. |
| G | ~~Gel `v1-gel`~~ **fait** | Opus | fait le 3 déc. |
| E | ~~Évaluation générale~~ **faite** : personne au sol réussite, bagarre échec, coût calme réussite, fausses alertes indéterminées | Opus ; Christian | fait le 3 déc. |
| 5 | ~~End-to-end rehearsal~~ **done and checked on screen, 5 Dec** (G509, Gemini agent, 19.8–20.4 s, 0.0169 USD; ARCHITECTURE.md 13.4) | Christian | done |
| 5 ter | **Validation by Julian** of `v1-final` (`JULIAN_HANDOFF.md`), now to include the screen (`v1.1`) | Julian | before 11 Dec |
| 5 quater | **Guard screen checks**: install `requirements-screen.txt`, run `screen/tests` and the web tests (~~point README.md and JULIAN_HANDOFF.md to `v1.1`~~ **done 6 Dec**) | Christian | before 11 Dec |
| 5 bis | Agent side: ~~`--provider`~~ **done** (tag `v1-integration-provider`). Chain side (`--provider` for the boards): still to do, on a branch, as proposed in section 5 | Opus | later |
| 6 | **Vidéo de 5 minutes et rendu** sur `v1.1` (avec l'écran du garde), avec les verdicts de l'évaluation, échecs compris | équipe | ven. 11 déc. |
| 7 | **Station demo site** (branch `station-demo`): ~~clips and labels~~, ~~zones~~, ~~site records~~ done 10 Dec; ~~perception run `station-01`~~ (0.2407 USD), ~~agent run on Claude~~ (0.0820 USD, then 0.0803 USD after two record fixes, run `20261211-084027`), ~~rules tester~~, ~~screen entry~~, ~~beat check~~, ~~run sheet and README~~ done 11 Dec; next: push the branch, rehearse once with the run sheet on the demo machine | Member 4 | before 16 Dec |

**Si une source n'est pas prête au gel :** l'évaluation part le 8 sur les sources prêtes ; une classe sans source est dite « non évaluée ». Une source en retard peut être évaluée après, sur le système figé, avec une vérité établie selon la règle du 3 décembre.

**Démo de repli :** l'intrusion de G509 seule, que la chaîne produit déjà (pré-alerte à 190 s, sans appel).

**Plus tard (version 2, à évaluer sur un autre jeu neuf) :** réflexion MINIMAL ; Flash-Lite ; `i9_quant.py` si un GPU ou llama.cpp devient disponible ; couverture de l'incendie et du rôdeur.

---

## 9. Index des fichiers

### Modules (`src/security_augmented/`)

| Fichier | Rôle |
|---|---|
| `activity_filter.py` | Filtre V3 : mouvement et changement par cellule, fenêtres de 10 s, décisions (`activity`, `still_change`, `pre_buffer`) |
| `stillness.py` | Signal d'immobilité de R2 : MOG2 à mémoire en secondes réelles, garde de mouvement, garde de lumière, signalement de début |
| `incidents.py` | Règles R1 et R2, découpage, registre (fusion par ancre, verrou jusqu'à acquittement humain), mode triage, confirmations |
| `person_check.py` | Fonctions pures : géométrie des découpes, règle de conservation, règle de posture |
| `person_detect.py` | RF-DETR Nano, chargé au premier usage |
| `planche.py` | Planche de 1440×1080 : 3 régions natives et la vue d'ensemble, à 3 instants |
| `chain.py` | Chaîne complète : V3, immobilité, règles, planches ; options de confirmation, `compose_boards` |
| `triage_gemini.py` | Chemin des lots 1 et 2 : choix des appels, questions v1 et v2, schéma, coûts, `GeminiTriage` (autorisation exigée), `apply_answers` |
| `hybrid.py` | Chemin hybride (version 1) : union par fenêtre, clé, zooms, question v3, schéma à constats, matrice, rejeu, journal des clés, mode dégradé, `HybridGemini` (autorisation exigée) |
| `objects.py` | Branche objet abandonné : automate par pièce, observations toutes les 5 s, image « avant », plafond horaire (`ObjectBudget`), `ObjectTracker` |
| `gemini.py` | Adaptateur Gemini d'origine de l'application (premier regard vidéo) |

### Scripts (`experiments/cv_filter/`)

| Fichier | Rôle |
|---|---|
| `i1_check.py` | Non-régression V3 sur G326, G421, G424 : **à relancer à chaque étape** |
| `meva_ceiling.py`, `meva_actev.py` | Plafond, oracles, courbes ; vérification par le scoreur NIST |
| `meva_run.py`, `meva_cache.py`, `meva_select.py`, `meva_tune*.py`, `meva_threshold_test.py`, `replay.py` | Pipeline MEVA, cache 384 px, choix des caméras, réglage et test de V3, rejeu CAVIAR |
| `r2_still.py`, `r2_still_2.py` | R2, tours 1 et 2 : variantes, test du hasard, contrôle à l'œil, fantômes |
| `r2_person.py` | R2 suivi de RF-DETR et ViTPose ; tailles, vitesses, postures |
| `arch_chain.py` | Rejeu de la chaîne sur des clips de développement (`--demo-zone`, `--cameras`, `--r1-confirm`) |
| `i9_feasibility.py`, `i9_quant.py` | Modèles locaux de vision et langage sur CPU ; GGUF (non lancé) |
| `i9_gemini_calls.py` | Comptage des appels et coûts par heure (`--r2-confirm`, jetons mesurés) |
| `caviar_reach.py` | Événements CAVIAR transmis ou non à Gemini |
| `gemini_first_calls.py` | Premier lot, 10 planches (envoie après `send`) |
| `gemini_second_batch.py` | Second lot, 18 planches difficiles (`--prepare`, puis envoi après `send`, empreintes vérifiées) |
| `hybrid_dry_run.py` | Acceptation de l'étape 1 : chemin hybride sur 20 min de G509 et de G299, faux client, rien n'est envoyé |
| `object_branch_validation.py` | Validation de la branche objet sur 20 min de G509, G301, G299, G341 (`<caméra>`, puis `--summary`) ; planches dans `data/meva/chain/objects_<caméra>/` |
| `alert_example.py` | Exemple réel d'incident G509 au format d'alerte (vraie chaîne, faux client, actions de l'opérateur simulées) |
| `gemini_v3_smoke.py` | Test de fumée de la question v3 : 5 planches (`--prepare`, `--dry-run` avec faux client, puis envoi après `send`, empreintes et schéma vérifiés) |
| `chad_*.py` | CHAD : chargeur restreint, inspection, candidats, index du zip distant, téléchargement vérifié, feuille d'étiquetage, identifiants dessinés sur l'image |

### Documents (`experiments/cv_filter/`)

| Fichier | Rôle |
|---|---|
| C2_RESULTS.md, MEVA_RESULTS.md, MEVA_THRESHOLD.md | Filtres C2 et V3, avant ce journal |
| MEVA_CEILING.md | Plafond de tout filtre sur MEVA |
| FABLE_INDEPENDENT.md, ARCHITECTURE_PROPOSAL.md, ARCHITECTURE_CRITIQUE.md | Conception et critique du 28 novembre (historique) |
| ARCHITECTURE.md | **Architecture de la version 1**, troisième rédaction : contrat d'appel, fusion, horloges, objet abandonné, rentabilité, sept classes, pilote (§11), essai MINIMAL, calendrier (§13), **évaluation générale (§15)** ; rédactions précédentes dans `20ae1be`, `113ab57` et `45abc5a` |
| R2_STILL.md, R2_PERSON.md | R2 : signal, test du hasard, détecteur, posture, GPU |
| CHAD_CHECK.md | CHAD : conditions, contenu, téléchargement |
| I9_FEASIBILITY.md | Triage local, quantification, chemin Gemini, coûts |
| GEMINI_TESTS.md | Les deux lots Gemini, la question v2, la portée sur CAVIAR, toutes les fenêtres V3, objets abandonnés |
| ARCHITECTURE_V1_CRITIQUE.md | Revue du 2 décembre, corrections des chiffres, protocoles par classe et calendrier révisé |
| ALERT_FORMAT.md | Contrat entre la chaîne et l'écran opérateur : champs d'un incident, horloge, exemple G509, manques |
| JOURNAL.md | Ce journal |

### Données de résultats et de configuration

| Fichier | Rôle |
|---|---|
| `*_plan*.json` | Plans figés : `meva_ceiling_plan.json`, `r2_still_plan.json`, `r2_still_plan_2.json`, `r2_person_plan.json`, `chad_eval_plan.json` |
| `zones/*.json` | Zones par caméra ; les `*_demo.json` ne sont pas validées |
| `meva_threshold_frozen.json` | Paramètres figés de V3 |
| `gemini_second_batch_cases.json` | Réponses attendues du lot 2, écrites avant l'envoi |
| `gemini_v3_smoke_cases.json` | Test de fumée v3 : planches, questions, attendus écrits avant l'envoi |
| `alert_example_G509.json` | Exemple d'incident au format d'alerte (version 3) |
| `object_branch_validation.json`, `object_branch_<caméra>.json` | Validation de la branche objet : pièces, éligibles, questions par heure, dépôts annotés (G509 refait avec le contrôle de lumière) |
| `object_light_check.json` | Contrôle de lumière sur les pièces des caméras de développement et sur des scènes synthétiques |
| `meva_general_selection.json` | Règle figée et tirage des 4 caméras MEVA jamais utilisées, pour l'évaluation générale |
| `general_eval_sources.json` | Sources neuves : fichiers, tailles, durées, fenêtres, appels et coûts estimés (écrit sans téléchargement) |
| `general_eval_cut_rule.json` | Règle figée de découpe autour des incidents (rappel de l'évaluation générale) |
| `general_eval_reduced.json` | Plan réduit : par source, minutes, appels, coût attendu et garanti, temps de calcul, incidents par classe |
| `general_eval_recall_draw.json` | Tirage du rappel figé avant toute étiquette : parts par classe et par source, ordre des vidéos UCF-Crime et CHAD, règle d'ordre de Le2i |
| `general_eval_drawn.json` | Plan avec le tirage : appels, coût attendu et garanti, plafond de 12 $, seuils de décision attendus |
| `le2i_prepare.py` | Le2i : vérifie l'archive téléchargée à la main (archives de scène lues sur place), garde les découpes autour des chutes dans l'ordre de tirage, écrit le manifeste |
| `le2i_manifest.json` | Manifeste Le2i : 190 vidéos, rang de tirage, chutes, découpes et empreintes ; aucune image |
| `fresh_data.py` | Téléchargement vérifié des sources neuves (ABODA, MEVA, UCF-Crime ; `ucf_normals` : règle des 12 min du 3 décembre) ; `sheets` (feuilles d'étiquetage) caduc |
| `gemini_pilot.py` | Pilote (lot 3, section 11) : `--prepare`, `--dry-run` (faux client), envoi réel après `send` ; rapport technique |
| `general_eval.py` | Évaluation générale (section 15) : `--prepare`, `--send --chad-agreed`, `--score`, `--dry-run` ; refuse hors `v1-gel` |
| `pilot_incidents.py` | Rejoue le pilote réel depuis `pilot/` (réponses et journaux, aucun appel) et écrit `gemini_pilot_incidents.json` : classe, ancre, heures, fenêtres de chaque incident |
| `send_common.py` | Commun au pilote et à l'évaluation : décodage, préparation d'une source, envoi archivé sous plafond, porte `send`, délais |
| `ai_truth.py` | Vérité terrain de l'évaluation générale : planches pour l'annotateur IA (`sheets`), vérité, tirage et coût (`build`), découpes (`cut`), feuille de contrôle (`control`) |
| `fresh_aboda_manifest.json`, `fresh_meva_manifest.json`, `fresh_ucf_manifest.json`, `fresh_sheets_manifest.json` | Fichiers téléchargés, vérifications, empreintes, durées ; empreintes des feuilles vides |
| `general_eval_normal_draw.json` | Ordre figé des vidéos normales de test UCF-Crime pour la base normale |
| `labeling/INSTRUCTIONS.txt` | Instructions d'étiquetage à l'aveugle (Julian, Roy) — **caduc depuis le 3 décembre** |
| `general_eval_truth.json` | Vérité terrain par vidéo et son origine (officielle ou IA), tirage appliqué, plan de découpe, base normale, appels et coût |
| `general_eval_cuts.json` | Les 130 découpes du rappel : intervalles, fichiers, SHA-256 (vidéos hors git) |
| `truth/ai_annotations.json`, `truth/chad_ai_classes.csv` | Annotations faites par IA (UCF-Crime d'entraînement, ABODA ; classe des segments CHAD), figées |
| `truth/controle_ia.csv` | 10 vidéos annotées par IA, tirées pour le contrôle à l'œil de Christian |
| `pilot/`, `gemini_pilot.json`, `gemini_pilot_report.md`, `gemini_pilot_incidents.json` | Pilote réel du 3 décembre : manifeste, réponses et journaux des appels (aucune image), rapport technique, incidents rejoués |
| `GENERAL_EVAL_RESULTS.md` (anglais), `GENERAL_EVAL_RESULTS.fr.md` (français) | **Résultats de l'évaluation générale pour l'équipe** : résumé, verdicts, coût, analyse des échecs, limites, phrases pour la vidéo |
| `general_eval_analysis.py`, `general_eval_analysis.json` | Analyse des ratés et des incidents sans événement (aucun appel) |
| `general_eval_results.json`, `general_eval_report.md` | **Résultats de l'évaluation générale** (gelés, `v1-gel`) : rappel par classe et par source, intervalles, verdicts de 15.7, fausses alertes et coût, technique |
| `general_eval_selection.json` | Copie commitée de la sélection de l'évaluation (comptage exact, coût garanti) ; l'original, lu par l'envoi, est `data/eval/run/selection.json` |

---

## 10. Comment reprendre

**À lire d'abord :**
1. Ce journal.
2. ARCHITECTURE.md : la version 1 et le plan jusqu'à la démo.
3. GEMINI_TESTS.md : le détail des deux lots.
4. R2_PERSON.md et I9_FEASIBILITY.md, pour comprendre pourquoi R2 et le triage local ont été mis de côté.

**Environnement :** `uv sync --all-extras`. Sans `--all-extras`, uv retire `langgraph`, dont l'extra `graph` et ses tests ont besoin. Python et outils sont dans `.venv/`.

**Tests :**
- `.venv/bin/python -m pytest -q` : 528 tests, 20 minutes environ.
- `.venv/bin/python experiments/cv_filter/i1_check.py` : doit afficher « OK » pour G326, G421 et G424.
- Agent layer (Joshua, `cctv-playground/`, own environment, git-ignored): `uv venv cctv-playground/.venv && uv pip install --python cctv-playground/.venv/bin/python -r cctv-playground/requirements.txt -r cctv-playground/requirements-agent.txt`, then `cd cctv-playground && .venv/bin/python -m pytest -q` (723 tests, about 2 minutes).
- Rehearsal: `bash rehearsal/g509/rehearse.sh` (paid steps wait for `send` and need `GEMINI_API_KEY` and `ANTHROPIC_API_KEY`).

**Chemin hybride à blanc :** `.venv/bin/python experiments/cv_filter/hybrid_dry_run.py` (environ 25 minutes ; faux client).

**Chaîne :**
- `.venv/bin/python experiments/cv_filter/arch_chain.py` : configuration validée.
- `... arch_chain.py --demo-zone --cameras G509 --r1-confirm` : intrusion de démo.
- Les planches sont écrites dans `data/meva/chain/`.

**Gemini** (seulement Christian, avec sa clé) :
- `GEMINI_API_KEY=... .venv/bin/python experiments/cv_filter/gemini_first_calls.py`
- `GEMINI_API_KEY=... .venv/bin/python experiments/cv_filter/gemini_second_batch.py` (refaire d'abord `--prepare` si les planches ont changé)
- `GEMINI_API_KEY=... .venv/bin/python experiments/cv_filter/gemini_v3_smoke.py` (question v3, 5 planches ; `--dry-run` sans clé ni envoi)
- Les trois scripts affichent la liste et le coût maximal, puis attendent `send`.

**Comptage des coûts :** `.venv/bin/python experiments/cv_filter/i9_gemini_calls.py --r2-confirm G509 G301 G299 G341`

**Données locales, jamais dans git :**

| Dossier | Contenu |
|---|---|
| `data/meva/` | Vidéos, caches 384 px (`cache/*.npz`), annotations KPF (`repo/`), planches et contrôles |
| `data/chad/` | `CHAD_Meta.zip`, `meta/`, `videos/` (142), `labels/` (feuille d'étiquetage), `hidden/` (candidats, à ne pas montrer à l'étiqueteur) |
| `data/raw/`, `data/annotations/` | Clips CAVIAR et leurs XML |
| `data/gemini_batches/` | Planches des lots Gemini |
| `data/boards/` | Planches du chemin hybride, à `<caméra>/<sha256>.jpg` : le chemin que portent les incidents |
| `data/registry/` | Fichiers du registre pour l'écran : identifiants stables, actions de l'opérateur |

**Poids des modèles :** `~/.roboflow/models/` (RF-DETR) et `~/.cache/huggingface/` (ViTPose, Qwen3-VL, SmolVLM, GGUF). llama.cpp est dans `~/.local/share/llama.cpp-b12898/`.

**Règle :** après chaque étape terminée, mettre à jour ce journal (chronologie, état actuel, prochaines étapes) dans le même commit.
