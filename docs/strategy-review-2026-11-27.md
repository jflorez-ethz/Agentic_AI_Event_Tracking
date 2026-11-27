# Security, Augmented : revue technique et décision (27 novembre 2026)

**Sources réellement consultées.**
- Dans le dépôt : le code (`src/security_augmented`), les 16 runs KPI figés (`experiments/kpi_runs*`), les tables KPI, les runs P1, les résultats C1/C2 d'aujourd'hui (`experiments/cv_filter/C2_RESULTS.md`) et l'étude d'image (`experiments/image_input_study/STEP1.md`).
- Hors dépôt : le plan du 20 novembre (PDF, 17 pages, lu en entier), le statut et le rapport du 25 novembre (PDF), la page MEVA (licence) et une recherche sur le GAV suisse de la sécurité.

**Non consultés, car absents de cette machine :**
- le deck du 26 novembre (*one-plan slides*) ;
- le document de cadrage ;
- le code du CCTV Playground.

Ce que je dis d'eux vient uniquement du résumé donné dans la demande.

**Étiquettes.** [M] mesuré · [D] dérivé de mesures · [S] simulé sur traces · [H] hypothèse · [R] recommandation.

---

## 1. Décision principale

**Livrer pour le 11 décembre une chaîne continue « garde » minimale et mesurée :**
1. un déclencheur local (le filtre d'activité construit aujourd'hui) devant le premier regard ;
2. une alerte de niveau 1 émise **dès** le premier regard, par du code ;
3. les agents (Investigation, Verification, Reporting) **après** cette alerte, pour l'enrichir, la corroborer ou la contester ;
4. une évaluation sur **séquences continues** (MEVA, CC BY 4.0) comparée à une baseline simple « perception + règles ».

**Ne pas** ajouter de fonctionnalités, ni de *checkpoints* VLM par défaut, ni Marengo, ni le tracking.

**Justification par les chiffres :**

1. **L'analyse systématique (C0) ne tient pas économiquement.**
   - Le premier regard coûte environ 0,025 $ par fenêtre de 10 s [M], soit **9,9 $ par caméra-heure** au tarif de lancement et 19,8 $ au tarif de janvier [D].
   - Un opérateur coûte peut-être 35 à 60 CHF/h chargé [H, à sourcer] et suit 16 à 50 caméras [H], soit **1 à 4 CHF par caméra-heure**.
   - Même avec une résolution d'image basse (environ −49 % sur le premier regard [D, prix documenté, non mesuré]), C0 reste plus cher que l'humain par caméra.
   - **Le déclencheur n'est pas une optimisation, c'est la condition d'existence du produit.**
2. **La valeur ajoutée des agents n'est pas encore démontrée face à une baseline simple.** Sur les runs figés, la règle « chaque observation du premier regard de la watch-list devient une alerte » donne :

   | Ensemble | Règle seule | Avec agents |
   |---|---|---|
   | Développement | 6/8 événements critiques, 12 alertes | 7/8, 12 alertes |
   | Jamais vus | 3/5 événements, 10 alertes | 3/5, 8 alertes |

   [S, calcul d'aujourd'hui sur les traces figées]. Les agents et les inspections ciblées représentent **environ 52 % du coût** [D] et font passer le délai d'alerte simulé de « fin de fenêtre + premier regard » à **63–135 s en médiane** [M, borne basse]. L'effectif est minuscule, et l'écart (+1 événement, −2 alertes) n'est pas significatif. Mais c'est la question que le jury posera : la soutenance doit y répondre par une mesure, pas par une architecture.
3. **Le délai vient surtout de l'architecture.** Toutes les alertes sont émises en fin d'analyse : le code l'enregistre aujourd'hui comme « batch » [M, instrumentation ajoutée]. Une alerte critique attend donc la rédaction finale, ce que votre propre cahier des charges interdit. Le chemin rapide est du code, donc un gain sûr et gratuit.
4. **CAVIAR ne peut pas montrer la valeur du déclencheur.**
   - Seule 1 fenêtre sur 77 est calme [M].
   - Le filtre y retire 6 à 9 % des fenêtres sans perdre ni retarder aucun des 13 incidents, soit environ 3 % du coût total [S].
   - Les économies dépendent de la part de scènes calmes d'un vrai site [H], qui ne se mesure que sur des flux continus.

**Ce qui me ferait changer d'avis :**
- Sur MEVA, le filtre ne retire pas au moins 50 % des fenêtres sans supprimer une activité annotée pertinente. Le produit devient alors « vérification d'alertes existantes du VMS » (l'idée du 20 novembre), plutôt que « surveillance continue ».
- La baseline règles fait aussi bien que les agents sur des cas où le contexte compte. Les agents ne garderaient alors leur valeur que pour l'investigation à la demande et le dossier de preuves.

**Contrainte bloquante à trancher aujourd'hui en groupe : il n'y a plus de crédit API et pas de clé du cours.**
- Tout ce qui suit est faisable hors ligne, sauf les mesures live.
- **Budget minimal pour une soutenance défendable : environ 15 à 25 $** (§7).
- Sans budget, la vidéo présente des rejeux et le dit.

---

## 2. Ce qu'un professionnel expérimenté ferait ici, sans qu'on le lui demande

- **Examiner les données brutes avant les synthèses** : les images réellement envoyées (384×288, personnes d'environ 27 px [M]), les sorties brutes du premier regard sur les fenêtres manquées, la distribution de l'activité au cours d'une journée réelle de caméra.
- **Mesurer d'abord la baseline la plus bête** : seuil de mouvement + VLM + règles fixes, sans agents. Les agents doivent battre ce chiffre sur une mesure qui compte : rappel, alertes par caméra-heure ou temps humain.
- **Partir de l'enveloppe économique.** Coût par caméra-heure = fraction déclenchée × coût d'une fenêtre + incidents/h × coût d'investigation + calcul local. Le premier terme domine.
- **Évaluer en flux continu, avec une annotation indépendante et un seul passage figé sur le test.** Sur des clips présélectionnés, le rappel est surestimé et les fausses alertes par heure ne veulent rien dire.
- **Séparer déclenchement (calcul) et alerte (humain).** Les instrumenter séparément : déclenchements par heure ≠ alertes par heure.
- **Tester les défaillances** : flux gelé, caméra noire, éclairage qui change, caméra déplacée, deux incidents simultanés. Un professionnel ajouterait un **détecteur de panne de flux** (image figée ou noire, en code). Il coûte une heure de travail et évite un faux « rien à signaler ».
- **Preuves indépendantes de validité** :
  - un annotateur qui n'a pas réglé les prompts ;
  - les seuils figés et versionnés avant le test ;
  - les intervalles de confiance publiés ;
  - une commande unique qui rejoue l'évaluation.

---

## 3. Reformulation : vision, MVP, choix techniques

| Niveau | Contenu |
|---|---|
| **Vision produit** | Augmenter l'opérateur : surveillance continue bon marché, raisonnement coûteux seulement quand c'est utile, alertes factuelles et prouvées, l'humain décide. Capacité libérée d'abord, pas de suppression d'emplois présumée. |
| **MVP (11 décembre)** | Une caméra en flux rejoué continu. Déclencheur local → premier regard → alerte immédiate si niveau 1 → investigation et vérification qui corroborent ou contestent → dossier consultable (chronologie, images citées, doutes, ce qui n'a pas été analysé) → questions de suivi. Mesuré contre C0 et contre une baseline règles. |
| **Choix techniques (constatés dans le code)** | FFmpeg/ffprobe (PTS exacts, SHA-256), OpenCV 4.10 (filtre), Gemini 3.6 Flash, thinking HIGH, via google-genai 3.6.1, LangGraph pour l'orchestration, Python pour budgets, citations et rendu. Pas de Pydantic AI, de TwelveLabs ni de tracking dans la chaîne de production. |

**Hypothèses à challenger.** Il y en a cinq, y compris dans la demande.
- **« Rest / Look / Investigate » est la bonne politique.** Fonctionnellement oui, mais **Rest doit être du code**. Les *checkpoints* « même sans mouvement » sont mieux servis par une comparaison locale à une référence (déjà implémentée : `still_change`) que par des appels VLM périodiques. Un *checkpoint* VLM ne se justifie que pour ce que le pixel ne montre pas : une issue bloquée dès le début du flux, une fumée lente, une caméra déplacée. Son bénéfice marginal doit être mesuré (C2 contre C1), pas supposé.
- **« Le contexte améliore le triage. »** Il peut aussi **masquer** : un événement de niveau 1 ne doit jamais être supprimé par le contexte, seulement expliqué ou repriorisé. Un contexte absent ou contradictoire donne « incertain », jamais « routine ».
- **« Plusieurs agents améliorent la précision. »** Rien ne le montre encore (§1).
  - Le seul cas où une vérification a changé un verdict de façon mesurée est négatif : une fausse chute avait été confirmée en relisant le même texte.
  - Les suspicions n'ont jamais été résolues : 0/9 en P1 [M].
  - L'agentique se défend là où le chemin dépend des preuves trouvées, pas comme filtre de précision par défaut.
- **« 2 % du footage déclenche »** (plan du 20 novembre). Ce chiffre n'a jamais été mesuré. Sur CAVIAR, 91 à 94 % des fenêtres déclenchent [S]. Sur un vrai site, c'est l'inconnue centrale du business case.
- **« 126/126 citations valides »** montre que les PTS cités existent. Cela **ne montre pas** que l'affirmation est visuellement soutenue : c'est un second contrôle, à faire à l'aveugle.

---

## 4. Critique de l'évolution : 20 novembre → 26 novembre

Je n'ai pas lu le deck du 26 novembre. Je compare le plan du 20 avec l'état mesuré du 25 et le résumé donné dans la demande.

**Progrès réels :**
- Une chaîne de preuve rigoureuse : PTS exacts, hachages, citations rejouables, règles figées avant calcul, tables développement et jamais-vus séparées.
- Une séparation saine : le modèle voit, le code mesure, le garde décide.
- Un échec dit honnêtement : une fausse chute confirmée a été diagnostiquée et corrigée.
- Une watch-list à niveaux.
- La correction de l'hypothèse « tout analyser » par des chiffres de coût et de délai.

**Pertes de valeur par rapport au 20 novembre :**
- **La vérification d'alertes avec contexte de site** (planning, badges, procédures) était le cœur du plan initial : l'agent de triage « écarte la livraison prévue, escalade l'escalade de clôture ». Elle n'existe pas dans la chaîne CAVIAR. Le Playground l'apporte, mais avec un détecteur simulé qui lit les labels : **son 10/10 ne mesure pas la détection**, et ses 0,01 $/alerte ne sont pas un coût de bout en bout.
- **Le temps humain** (B5 : recherches et rapports chronométrés) n'a pas été mesuré. Or c'est le seul lien entre KPIs et business case.
- **Les sosies innocents** (B2), qui servent à mesurer les fausses alertes, n'existent pas. CAVIAR n'en contient pas.

**Hypothèses fragiles du 26 novembre, d'après le résumé :**
- L'intégration via un « trigger économique » suppose un déclencheur fiable. Il est construit depuis aujourd'hui, mais validé seulement sur des clips actifs.
- Les « Standing Orders » ne sont pas démontrés.
- Deux résultats non comparables, CAVIAR 3/5 et Playground 10/10, risquent d'être additionnés dans le pitch. Ils ne doivent pas l'être.

**Ce que le 26 novembre a raison de faire :** converger vers une seule chaîne et un seul déclencheur. Le risque est d'intégrer deux prototypes sans mesure commune. La mesure commune doit précéder l'intégration.

---

## 5. Cartographie : composants, interfaces, limites, manques

| Composant | Interface constatée | Limite mesurée | Statut |
|---|---|---|---|
| Ingestion (`video.py`) | `ingest(path) → Video` (PTS, time base, SHA-256) ; `sample(video, interval, times)` | — | Solide [M] |
| Filtre local (`activity_filter.py`, nouveau) | `run(video, FilterParams) → fenêtres {score, send, reasons, available_at, ROI + PTS}` | Marcheur lointain à mouvement nul (Meet_WalkSplit) ; fenêtre « personne au sol presque immobile » retirée (Wiggle) [S] ; environ 0,12 cœur par caméra 384×288 [M] | Construit, non branché |
| Perception (`gemini.py`) | 20 PNG par fenêtre + PTS ; JSON structuré | Environ 1 077 tokens/image, résolution jamais réglée [M] ; personnes d'environ 27 px ; occlusions (AtChair) | Solide, cher |
| Investigation / Verification / Reporting (`agents.py`, `graph_workflow.py`) | Décisions typées, budgets Python, corroboration exigeant de nouvelles images | Environ 52 % du coût [D] ; 0/9 suspicions résolues [M] ; gain sur la règle non démontré [S] | À justifier |
| Vérification « personne au sol » (`floor_check.py`) | Sonde de posture neutre + signaux de doute en code | 220/840 faux runs sans signal de doute [S] ; jamais lancée en live | Prometteur, non validé live |
| File de revue / rapport (`review.py`, `guard_report.py`) | `needs_review`, `report.html`, `alerts.csv` | Émission en fin de batch [M] | Ajouter le chemin rapide |
| Instrumentation (`call_trace.py`, nouveau) | `calls.json` selon `docs/trace_schema.json` | Pas de facture fournisseur dans le dépôt | Construit |
| CCTV Playground | Non consulté | Détecteur simulé (d'après la demande) | À relier au filtre |

**Ce qui manque vraiment.** Le reste est de l'amélioration :
1. des **séquences continues** annotées ;
2. le **chemin rapide** d'alerte ;
3. une **baseline règles** officielle dans le protocole ;
4. un **essai humain chronométré** ;
5. un **budget API** ;
6. le **contexte de site** branché sur la même chaîne, avec des cas d'évaluation indépendants.

---

## 6. Architecture fonctionnelle minimale et politique de ressources

```
 flux caméra (rejoué)  ──►  [code] REST : filtre local par fenêtre de 10 s + santé du flux
                              │  quiet → rien (journal : score, PTS)
                              │  activité | still_change | (checkpoint, si C2 l'a mérité)
                              ▼
                        [VLM] LOOK : premier regard (20 images, PTS), contexte fenêtre ±1
                              │
              niveau 1 observé ou suspecté ──►  [code] ALERTE IMMÉDIATE « possible », images citées
                              │                       (l'opérateur la voit en environ 30 s)
                              ▼
            [agents] INVESTIGATE (seulement si niveau 1–2 ou incertitude)
             Investigation : choisit quoi vérifier et avec quel outil
               (inspection 250 ms, fenêtres voisines, contexte de site, vérification au sol)
             Verification  : corrobore ou conteste avec des preuves NOUVELLES ;
                             sinon « insuffisant »
             Reporting     : met à jour le dossier (code pour les faits, agent pour l'emphase)
                              ▼
                        [humain] décide, approfondit, pose des questions
```

**Quand les agents sont appelés.**
- Seulement pour une observation des niveaux 1 ou 2, une suspicion, ou une question de l'opérateur.
- La routine (niveau 3) est décrite par du code, sans agent.
- *C'est déjà la logique `level_first` (P1), mais P1 ne l'a pas validée : « ne pas garder » [M]. Il faut la simplifier, pas l'étendre.*

**Outils que choisissent les agents :**
- inspection ciblée (250 ms, ±5 s) ;
- regard sur la fenêtre précédente ou suivante (déjà décodée localement : coût VLM seulement) ;
- vérification « personne au sol » ;
- consultation du contexte : zones, horaires, procédures, registres synthétiques ;
- question à l'opérateur.

Le choix doit être **dicté par la preuve manquante**. Par exemple : « l'objet est-il encore là sans personne à côté ? » appelle la fenêtre suivante, pas une nouvelle description de la même fenêtre.

**Désaccords et incertitude :**
- Un désaccord entre le premier regard et l'inspection est montré au garde comme signal de doute. Il ne masque jamais l'alerte.
- Un contexte absent ou contradictoire donne « contexte inconnu », jamais « autorisé ».
- Aucune identité n'est déduite d'un badge ni d'une apparence. Le registre d'accès ne peut qu'**ajouter** une explication possible, étiquetée comme telle.

**Arrêt de l'investigation :**
- le budget (appels, inspections) est épuisé ;
- Verification rend un verdict avec une preuve nouvelle ;
- ou deux inspections n'ajoutent rien.

Dans tous les cas, le dossier dit ce qui n'a pas été vérifié.

**Escalade urgente.** Le niveau 1 suit le chemin rapide en code. Les agents ne peuvent ni retarder ni supprimer une alerte de niveau 1 (règle déjà présente dans la watch-list). Ils peuvent seulement la marquer « regarder de près » ou ajouter une explication possible.

**À la charge de l'humain :** toute intervention, la levée d'une alerte de niveau 1, l'approbation d'une règle issue d'un retour (réversible et versionnée), la décision de conserver une vidéo.

---

## 7. Valeur spécifique de l'agentique face à « perception + règles fixes »

**Cas où l'investigation dynamique peut changer un verdict :**
- **Objet laissé.** Le premier regard voit un dépôt. Seules la fenêtre suivante (personne partie, objet toujours là) ou une inspection 250 ms autour du départ distinguent « posé puis repris » (LeftBag à 2–5 s [M]) de « abandonné ». Une règle fixe alerte sur tout dépôt.
- **Personne au sol.** Une seule image « allongé » ne distingue pas « assis sur un siège bas » (Slump). La vérification au sol avec signaux de doute change la présentation, et donc la charge du garde.
- **Contexte.** Une personne en zone hors horaires, avec une livraison prévue, donne « explication possible : livraison planifiée 02:00–02:30, non vérifiée visuellement ». Sans ce planning, l'issue est « contexte inconnu ». C'est le cas du plan du 20 novembre. Il reste à construire sur des cas indépendants.
- **Question de suivi** (« où est allé le sac ? ») : par construction, une règle ne sait pas y répondre.

**Cas où l'agentique ne devrait rien apporter, et ne doit pas être appelée :**
- la routine : marcher, apparaître ;
- une scène calme ;
- un événement vu clairement deux fois ;
- tout ce que le code mesure mieux (durée au sol, présence d'un changement local, panne de flux).

**Expérience qui tranche (gratuite pour la partie règles).**
- Même premier regard, deux aval : (a) règles fixes, (b) agents.
- On compare les mêmes incidents, les mêmes faux positifs et le délai.
- À présenter en différences appariées, cas par cas.
- **Critère [R] :** les agents sont gardés dans le PoC s'ils améliorent au moins l'un de ces trois points sans dégrader les deux autres :
  - le rappel par famille ;
  - les alertes par caméra-heure (−30 %) ;
  - le temps humain par décision correcte.

  Sinon, ils sont présentés comme l'outil d'investigation à la demande et du dossier, ce qui est une valeur réelle mais différente.

---

## 8. Garder / modifier / reporter

| Garder | Modifier | Reporter |
|---|---|---|
| Ingestion PTS/SHA, citations rejouables | Émission : chemin rapide niveau 1 avant les agents | Tracking, ré-identification, Marengo |
| Watch-list à niveaux, « jamais masquer le niveau 1 » | Premier regard : `media_resolution` basse (essai B, environ 0,90 $) | Patrouille virtuelle, règles en langage naturel |
| Vérification au sol par mesures et doutes | Agents appelés seulement sur les niveaux 1–2 et les suspicions ; P1 simplifié | `level_first` complet tant qu'il n'est pas validé |
| Filtre local C1 + `still_change` | Filtre : `post_windows` 1 pour les chutes (changement post-test, à étiqueter) | *Checkpoints* VLM, sauf si C2 > C1 mesuré |
| Instrumentation par appel | Playground : remplacer le détecteur simulé par le filtre | Fusion multi-caméras |
| Règles figées avant résultats | Ajouter détecteur de panne de flux (code) | Feu/fumée (pas de données) |

---

## 9. Expériences : C0, C1, C2

**Données.**
- **MEVA** (Kitware/IARPA, CC BY 4.0, environ 330 h dont environ 184 h annotées, bucket S3 public `mevadata-public-01`) : séquences continues, intérieur et extérieur.
- Environ 2 h de développement et 2 h de test, prises sur des caméras ou des jours **différents**, pour que les vues d'un même incident restent ensemble.
- CAVIAR reste le banc des incidents.
- À vérifier : que les activités MEVA couvrent le dépôt et la reprise d'objet. Je ne l'ai pas vérifié.

**Configurations.** Elles ne diffèrent que par les fenêtres envoyées au premier regard. Tout l'aval est identique : même modèle, mêmes prompts, mêmes budgets.

| Configuration | Fenêtres envoyées |
|---|---|
| C0 | toutes |
| C1 | filtre (activité + tampons + `still_change`) |
| C2 | C1 + un *checkpoint* VLM toutes les N minutes |

Le contexte de site est un **facteur séparé** (avec ou sans contexte), à tester sur la meilleure configuration seulement.

**Plan économe [R] :**
1. Lancer C0 **une fois** sur les séquences de développement.
2. En déduire **hors ligne** C1 et C2, comme fenêtres retirées [S].
3. Ne lancer en live que la configuration retenue, pour mesurer les effets en cascade sur les agents.
4. Mesurer d'abord la variance : rejouer 2 fois à l'identique 10 fenêtres.

**La vérité n'est jamais la sortie de C0.** Elle vient des annotations MEVA, plus un échantillon étiqueté à l'aveugle par un membre qui n'a pas réglé les prompts.

**Cas difficiles à inclure explicitement :**
- scène statique (objet présent dès le début) ;
- occlusion (AtChair) ;
- événement court (moins de 2 s) ;
- petit objet ou personne lointaine ;
- longue période normale ;
- flux gelé ou noir (fabriqué en dupliquant une image, étiqueté synthétique) ;
- deux incidents dans la même fenêtre.

**Critères de décision, figés avant le test [R] :**

| Décision | Critère |
|---|---|
| Garder C1 plutôt que C0 | 0 incident de niveau 1 perdu sur le développement ; au plus 1 sur le test, avec la cause nommée ; au moins 50 % de fenêtres retirées sur les séquences continues ; délai ajouté ≤ 10 s |
| Garder C2 plutôt que C1 | Au moins 1 incident rattrapé que C1 manque, à un coût de *checkpoints* ≤ 10 % du coût de C1 |
| Contexte | Moins de fausses alertes de niveau 2, sans aucune alerte de niveau 1 supprimée, sur des cas de contexte écrits **avant** les runs par quelqu'un d'autre que l'auteur des règles |

**Budget estimé [D] :**
- C0 sur 2 h à résolution basse : environ 720 fenêtres × 0,0125 $ ≈ **9 $** (environ 18 $ à la résolution par défaut) ;
- run live de C1 sur 2 h de test : environ 1 à 3 $, plus les agents (environ 0,10 $ par incident investigué [M, P1]) ;
- essai B : 0,90 $ ;
- **total environ 15 à 25 $.**
- Utiliser l'API Batch pour C0, où le délai ne compte pas (remise annoncée par Google : à vérifier). Prévoir un repli exponentiel sur les 429 : le code ne fait aujourd'hui qu'une reprise pour les rôles et aucune pour les médias.

---

## 10. KPIs

| KPI | Numérateur / dénominateur | Mesure | Seuil (à justifier) |
|---|---|---|---|
| Rappel de bout en bout par famille | Incidents dont une alerte arrive à l'humain / incidents annotés (y compris ceux entièrement filtrés) | Appariement ±2 s figé | Niveau 1 : 0 manqué sur le développement ; IC 95 % publié (avec 5 à 13 incidents, l'IC est large : le dire) |
| Incidents critiques manqués | Comptage, avec le premier étage responsable (filtre, perception, investigation, rapport) | Trace par appel | 0 dû au filtre |
| Fausses alertes par caméra-heure | Alertes dédupliquées sans incident / heures de flux continu | MEVA uniquement (sur des clips, ce chiffre n'a pas de sens) | Fixé par le budget de revue du site [H] |
| Délai jusqu'à l'alerte exploitable | Émission de l'alerte (horloge murale, désormais enregistrée) − début de l'incident | Instrumentation | ≤ 30 s pour le niveau 1 (chemin rapide) |
| Coût complet par caméra-heure | (Tokens × prix datés + reprises + calcul local) / heures de flux | `calls.json` ; facture fournisseur à rapprocher | < 10 % du coût humain par caméra [H] |
| Effort humain économisé | (Temps sans assistance − temps avec) × volume, revue + recherche + rapport | Essai chronométré contrebalancé, participants hors équipe si possible | À mesurer |
| Exactitude des preuves | Citations techniquement valides / citées ; affirmations visuellement soutenues / échantillon noté à l'aveugle par 2 personnes | Accord inter-annotateurs | Validité 100 % ; soutien ≥ 90 % |
| Volume traité | Fenêtres analysées, fenêtres envoyées, appels VLM, par heure | Trace | Rapporté |

Tous ces KPIs sont **rapportés séparément** pour les clips présélectionnés (CAVIAR) et pour les flux continus (MEVA).

---

## 11. Business case relié aux mesures

**Formule :**
- valeur par mois = alertes évitées × minutes de revue + recherches × minutes gagnées + rapports × minutes gagnées, le tout × coût horaire chargé ;
- coût par mois = caméras × heures × (part déclenchée × coût d'une fenêtre + incidents/h × coût d'investigation + calcul local) + intégration (séparée, ponctuelle).

**Données de départ :**
- **Coût d'une fenêtre :** 0,025 $ [M] ; environ 0,0125 $ à résolution basse [D].
- **Calcul local :** environ 0,12 cœur par caméra 384×288 [M]. En 1080p, il faut un sous-flux réduit [H].
- **Coût humain [H, à sourcer, tâche A2].** Le minimum légal du GAV suisse de la sécurité (arrêté de 2024, catégorie B) est d'environ CHF 35 560 pour 1 400 h, soit environ CHF 25/h brut. Le coût chargé et le salaire de marché sont plus élevés : je pose une fourchette de 35 à 60 CHF/h, à confirmer par un praticien.

**Scénario illustratif [H], pas une prévision :**
- 32 caméras suivies par un poste d'opérateur tenu 24 h/24 ;
- 720 h de poste par mois × 45 CHF ≈ **32 400 CHF/mois** (le poste, pas le nombre de personnes qui le tiennent) ;
- 23 040 caméra-heures par mois, soit 8,3 M fenêtres de 10 s.

Coût du premier regard à résolution basse (0,0125 $ par fenêtre [D]) selon la part de fenêtres envoyées :

| Part envoyée | Coût VLM par mois | Rapport au coût du poste |
|---|---:|---:|
| 100 % (C0) | environ 104 000 $ | environ 3 fois le poste |
| 15 % | environ 15 600 $ | environ la moitié |
| 2 % (hypothèse du 20 nov.) | environ 2 100 $ | environ 6 % |

Les agents viennent en plus, mais leur coût suit le nombre d'incidents, pas la durée.

**Conclusion.** La variable qui fait basculer le cas est la part déclenchée, puis le nombre d'images par regard, et seulement ensuite le prix du modèle. Un premier regard à 5 images au lieu de 20 (avec inspection 250 ms seulement si besoin) diviserait le coût d'entrée par environ 4 [D]. C'est un levier aussi fort que la résolution, à tester dans B. Avec 15 % de fenêtres envoyées, le système doit libérer environ la moitié du temps du poste pour être rentable, ce qui n'est pas crédible. Avec quelques %, il suffit de quelques % de temps libéré.

**Capacité libérée ≠ économies réalisées.** Des minutes libérées ne suppriment un poste que si le site regroupe des caméras. Le PoC peut montrer de la capacité libérée, mesurée sur des tâches chronométrées. Il ne peut pas montrer :
- la part réelle de scènes calmes sur un site ;
- la charge d'alertes actuelle d'un VMS ;
- l'acceptation par les opérateurs ;
- la conformité sur site (PFPDT, information des employés, conservation de 24 à 72 h).

Tout cela demande un pilote.

---

## 12. Plan de travail jusqu'au 11 décembre (workstreams A–E du plan)

| Date | A Business et preuves | B Données et évaluation | C Perception et déclencheur | D Agents | E Interface et démo |
|---|---|---|---|---|---|
| 27–28 nov. | **Décision budget API** ; sourcer le coût suisse (A2) | Télécharger 4 h MEVA ; figer le découpage développement/test | Brancher le filtre en option (`--filter`) ; détecteur de panne de flux | Chemin rapide niveau 1 (code) ; baseline règles dans le scorer | Playground : remplacer le détecteur simulé par les sorties du filtre |
| 29 nov.–1er déc. | Grille du business case | Rejouer le filtre hors ligne sur MEVA (gratuit) ; annoter à l'aveugle un échantillon | Essai B (environ 0,90 $) si budget | Simplifier les appels d'agents aux niveaux 1–2 | Vue dossier : alerte immédiate puis mise à jour |
| **2 déc. (check-in)** | Décision : C1 justifié ou non (preuve : C2 hors ligne + MEVA hors ligne). Repli : vérification d'alertes VMS | | | | |
| 3–6 déc. | Essai humain chronométré (2 × 3 cas, contrebalancé) | C0 développement en live (environ 9 $), C1/C2 en simulation | Figer les paramètres | Contexte de site sur cas indépendants | Script de démo |
| 7–8 déc. | Business case chiffré avec les mesures | **Un seul** passage sur le test | — | Différences appariées agents / règles | — |
| **9 déc. (check-in)** | Décision : configuration défendable sur le test. Repli : rapporter ce qui a été mesuré, y compris les échecs | | | | |
| 9–10 déc. | **Tournage avec les cinq** (bloquer une demi-journée) | Contrôle du code remis, commande unique de rejeu | | | Montage |
| 11 déc. | Rendu | | | | |

**Dépendances et décisions de groupe :**
1. le budget API et le payeur ;
2. qui annote à l'aveugle (pas l'auteur des prompts) ;
3. valider la watch-list (A1) ;
4. le droit d'afficher des images CAVIAR et MEVA dans la vidéo (CC BY 4.0 pour MEVA : attribution ; droits des personnes filmées non couverts) ;
5. ce qu'on n'affirmera pas.

**Livrer obligatoirement :**
- la chaîne C1 continue mesurée ;
- la baseline règles ;
- le chemin rapide ;
- les KPIs sur clips et sur flux.

**Peut attendre :** le contexte de site complet, l'essai humain (s'il n'a pas lieu, le dire), les *checkpoints*.

**Repli transparent :** si rien n'est financé, présenter les rejeux hors ligne avec leurs étiquettes [S].

---

## 13. Questions ouvertes

1. Qui paie les appels, et combien au maximum ? Sans réponse, le 9 décembre ne contiendra aucune mesure live nouvelle.
2. Le Playground peut-il consommer les sorties du filtre (fenêtres + PTS) sans réécriture ? Je n'ai pas vu son code.
3. Les activités MEVA couvrent-elles le dépôt et la reprise d'objet ? Sinon, d'où viennent les incidents sur flux continu ?
4. Un praticien peut-il fournir trois chiffres : alertes par opérateur et par poste, minutes par rapport, caméras par opérateur ?
5. Accepte-t-on de présenter « les agents n'ont pas battu la règle sur X » si c'est le résultat ?

---

## 14. Formulation pour le pitch (anglais)

> *Security, Augmented watches every camera continuously with cheap local vision, looks with a multimodal model only when something changes, and raises critical alerts within seconds. Agents then investigate, gather fresh evidence and say what they could not verify, so the operator decides faster, on proof, with less routine review.*
