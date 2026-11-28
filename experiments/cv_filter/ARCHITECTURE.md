# Architecture finale : réponse à la critique, coûts, évaluation et plan d'implémentation

Date : 2026-11-28.
Rien n'a été construit, aucun appel payant, aucune image envoyée. Les données MEVA restent en local.

**Lu pour ce document :** `ARCHITECTURE_CRITIQUE.md`, `ARCHITECTURE_PROPOSAL.md`, `MEVA_CEILING.md`, `src/security_augmented/activity_filter.py`, `frozen_params.json`, `meva_threshold_frozen.json`, `../image_input_study/STEP1.md`, `../kpi/KPI.md`, `../kpi/heldout_truth.md`, et la structure des 16 `analysis.json` archivés.

**Étiquettes.**
- [M] mesuré dans le dépôt.
- [S] simulé sur traces (débits extrapolés de 20 minutes par caméra).
- [C] calculé exactement à partir d'un tarif publié ou d'un plafond de jetons.
- [E] estimé, sans mesure.
- [H] hypothèse du dossier économique.

## Résumé

1. **J'accepte presque toute la critique.** Trois de mes chiffres étaient faux : le prix du regard, le plafond de 40 appels et le seuil d'escalade de 10 %.
2. **Le plafond de vérification passe en dollars** : 0,60 $/h par caméra, soit 24 appels en décembre 2026 et 12 à partir de janvier 2027, quand le tarif Flash double [C].
3. **Le seuil d'escalade tenable sur caméra chargée est de 3,5 %, pas de 10 %.** Au-delà, les doutes non vérifiés retombent sur l'opérateur et coûtent plus cher que les appels.
4. **Le critère de décision devient celui de la critique** : les incidents métier réellement reçus par l'opérateur dans le délai métier, pour un coût total qui inclut le temps humain.
5. **Le test payant retenu est celui de la critique : au plus 77 appels, 0,049280 $ au maximum [C].** Mon estimation de 15 $ rachetait des réponses déjà archivées et envoyait des images MEVA.
6. **Ce test peut réfuter la cascade, pas la valider.** Les 77 fenêtres ne contiennent que 13 événements critiques : même un sans-faute laisse une borne basse à 75 %.
7. **Le triage local passe avant tout appel payant.** S'il suffit, la dépense est nulle et aucune planche ne quitte la machine.

## 1. Réponse à la critique

### 1.1 Hypothèses

| # | Point de la critique | Décision | Raison |
|---|---|---|---|
| H1 | Débits extrapolés de 20 minutes, G424 seule en strate chargée | Accepté | Tous les coûts horaires ci-dessous portent l'étiquette [S] et sont donnés par regard d'abord. |
| H2 | V3 protège le chevauchement, pas l'identification à temps ni la bonne cellule | Accepté | Le rappel devient un rappel d'incident dans le délai, et la couverture se mesure sur l'acteur pertinent (étapes G1 et G3). |
| H3 | Le plafond O4/O5 ne représente pas un suivi réel | Accepté | C'était aussi mon point 2.3.1. Le suivi sort de l'architecture. |
| H4 | Trois instants et six cellules : la mosaïque peut être réduite en interne et annuler le recadrage | Accepté | `STEP1.md` confirme que le coût est par image et que la doc ne dit pas ce que le modèle garde des pixels [M]. La planche passe à 3 régions au plus, sur un canevas fixe de 1440×1080. |
| H5 | Prix du petit regard estimé, gros regard au tarif promotionnel | Accepté | Mon « 258 jetons par tuile » était faux pour Gemini 3. J'utilise les chiffres de la critique. |
| H6 | 10 % d'escalades consomment 34,5 appels sur 40 | Accepté | Le seuil devient 3,5 % (section 3.4). |
| H7 | 40 appels par heure ne garantissent pas 1,60 $/h | Accepté | 40 vérifications de deux fenêtres coûtent 1,344 $ puis 2,688 $ en visuel seul [C]. Le plafond passe en dollars, sur une seule fenêtre. |
| H8 | Règles de persistance : l'activité d'une cellule ne prouve pas la continuité d'un individu ; le fond absorbe l'objet | Accepté | La règle « rôdeur » sort de la version 1 et la classe est déclarée non couverte. L'incident d'immobilité est verrouillé jusqu'à acquittement. |
| H9 | Latences de 4 s, 5 s et 15 à 25 s non mesurées | Accepté | Ce sont des objectifs. `KPI.md` mesure aujourd'hui une médiane de 63 s en direct simulé [M]. |
| H10 | Une infirmation automatique peut fermer une intrusion réelle ; l'audit à 1 % voit peu de positifs | Accepté | Aucun modèle ne clôt un incident critique. L'audit ajoute une relecture humaine des doubles négatifs. |
| H11 | Les annotations ne décrivent pas le besoin métier | Accepté | Étape G0 : signature métier avant tout score. |
| H12 | Nuit et infrarouge non couverts | Accepté, mesure reportée | Aucune donnée nocturne en local. La ligne « nuit » porte « aucune heure évaluée ». |

### 1.2 Comptabilité et matériau

| Point | Décision | Raison |
|---|---|---|
| Tarifs, formule de coût et tableau des jetons visuels | Accepté | J'ai revérifié l'arithmétique : 0,035007 $ pour le regard LeftBag, 0,115920 $ pour 345 planches, 0,049280 $ pour 77 appels. |
| Une planche est une seule image composée | Accepté | Sinon le poste visuel est multiplié par le nombre de tuiles. |
| Témoin « Flash seul sur planche, sortie bornée » | Reporté | C'est un appel Flash payant, exclu du test retenu. Son coût est calculé en 3.2 ; il ne serait lancé que si le triage Lite échoue, pour savoir si la planche ou le modèle est en cause. |
| Le cache MEVA ne contient pas les masques par cellule | Accepté | Étape I1 : le filtre doit rendre les 16 valeurs par cellule. |
| Jointure KPF par acteur, couverture de l'acteur pertinent | Accepté | Étape G3. |
| Réutiliser les 77 premiers regards archivés comme comparateur historique | Accepté | La référence reste la vérité terrain XML ; la concordance avec Flash est un diagnostic secondaire. |

### 1.3 Protocole

| # | Point | Décision | Raison |
|---|---|---|---|
| P1 | Signature métier préalable, deux lecteurs à l'aveugle | Accepté | Section 2. Je ne peux que proposer ; une personne du métier doit signer. |
| P2 | Gel dev/test, graine 20261128, G339 à part, confirmation sur caméras neuves | Accepté ; caméras neuves reportées | Aucune caméra neuve n'est disponible en local. |
| P3 | Score de doute ordinal, rejeu chronologique de toutes les fenêtres, appariement un à un par incident | Accepté | Le score est discret (0 à 3) : une sortie de 64 jetons ne porte pas un score continu calibré. |
| P4 | Bootstrap de 10 000 tirages par caméra entière, délais à 10, 20 et 60 s | Accepté | Avec 3 caméras par cellule et G424 seule, les intervalles resteront grossiers. |
| P5 | Rejeu par blocs, rafale de 41 demandes, panne réseau, compteur glissant, audit dans une enveloppe distincte | Accepté avec un amendement | Voir 1.5. |
| P6 | Ventilation jour/nuit, taille, foule, classe ; audit humain stratifié des rejets | Accepté | |
| P7 | Critère signé avant score : 95 % de rappel, borne basse 85 %, sur les incidents métier dans leur délai | Accepté | C'est le critère de la section 2. |

### 1.4 Étage local, défaillances, opérateur, test payant

| Point | Décision | Raison |
|---|---|---|
| Essayer un petit modèle visuel local (Qwen3-VL-2B, SmolVLM2-2.2B) | Accepté, et placé avant le test payant | C'est la seule variante évaluable sur MEVA sans rien envoyer. Je n'ai pas vérifié ces deux fiches. |
| « Coût marginal d'API nul » | Accepté avec réserve | La carte graphique de cette machine ne répond pas (`nvidia-smi` échoue) [M]. Sur 12 cœurs, l'évaluation hors ligne reste possible, le temps réel est douteux. |
| Les huit modes de défaillance | Accepté | Repris en 3.6. |
| Comparaison à l'opérateur à périmètre égal, étude humaine en mosaïque de 16 flux | Accepté sur le principe, reporté | Elle demande plusieurs opérateurs. |
| Test payant conditionnel de 77 appels Lite au plus | Accepté | Section 5.3. |
| Le test à 600 paires rachetait des réponses disponibles et envoyait MEVA | Accepté | Section 5.4. |

### 1.5 Le seul amendement

**Point P5 : « au 41e doute, transmettre immédiatement un incident non vérifié à l'opérateur ».**
J'accepte la règle pour les intrusions, les alertes et les immobilités.
Je l'amende pour les simples doutes, avec ce calcul.

- Une revue d'alerte coûte environ 0,139 $ : 20 s [E] à 25 $/h [H].
- Sur caméra chargée, 10 % de doutes font 34,5 demandes par heure [S].
- Avec 12 vérifications par heure au tarif 2027, 22,5 doutes par heure débordent.
- Transmis un par un, ils coûtent 22,5 × 0,139 = 3,13 $/h de temps humain [E], soit le double de l'opérateur.

Amendement : quand le budget est épuisé, les simples doutes sont regroupés en un seul incident « caméra saturée » par caméra et par tranche de 5 minutes, avec la liste des zones et les planches.
Rien n'est jeté, rien n'est confirmé automatiquement, et la charge humaine reste bornée à 12 incidents par heure.

## 2. Critère de décision et délais métier

### 2.1 Critère

Une architecture est jugée sur deux nombres, calculés sur les mêmes incidents.

- **Rappel utile** : incidents métier distincts que l'opérateur reçoit dans le délai métier, divisés par toutes les références métier. Un raté compte comme un délai infini.
- **Coût total par caméra-heure** : appels payants, plus machine locale, plus minutes d'opérateur multipliées par son tarif.

Les minutes d'opérateur comptent toutes les alertes reçues : confirmées, non vérifiées, pré-alertes et incidents « caméra saturée ».
Un envoi au modèle, une escalade ou un chevauchement ne valent aucun crédit.

Repère [M] : la chaîne actuelle produit 46 fausses alertes par heure sur les 9 clips CAVIAR de développement (5 fausses en 394 s, clips joués et denses).
À 0,139 $ la revue, le temps humain peut donc dépasser de loin le coût des appels.

### 2.2 Délais proposés, à faire valider par une personne du métier

Le délai court du début observable, ou de l'éligibilité quand la définition contient une durée.

| Classe | Début ou éligibilité | Délai proposé | Qui alerte en premier |
|---|---|---|---|
| Franchissement d'une zone interdite | premier mouvement dans la zone, à l'horaire interdit | 15 s | règle locale, sans modèle |
| Agression physique | premier contact | 30 s | triage, puis vérification |
| Chute avec personne à terre | personne au sol | 60 s | triage sur la fenêtre de la chute, sinon règle d'immobilité |
| Objet déposé puis abandonné | objet immobile sans porteur depuis 60 s | 60 s après éligibilité | règle d'immobilité |
| Présence prolongée en zone sensible | 5 minutes dans la zone | 60 s après éligibilité | **non couvert en version 1** |

Ces valeurs sont les miennes [E].
Le plan existant visait 30 s pour tous les événements [M, `KPI.md`].
Sont aussi à valider : les zones et horaires par caméra, la distinction sport/agression, et la charge acceptable, que je propose à 2 alertes par caméra-heure.

## 3. Architecture finale

### 3.1 Flux

```mermaid
flowchart TD
    CAM["Caméra 1080p"] --> E0["E0 Acquisition (local)<br/>gris 384 px toutes les 200 ms<br/>tampon 30 s en 1080p"]
    E0 --> D0{"D0 flux vivant ?"}
    D0 -- "non" --> TECH["Alerte technique"]
    D0 -- "oui" --> E1["E1 Signaux V3 (local)<br/>mouvement et changement par cellule 4x4"]
    E1 --> E2["E2 Fenêtre 10 s et décision V3 (local)<br/>activity, still_change, pre_buffer"]
    E2 --> D1{"D1 fenêtre ouverte ?"}
    D1 -- "non" --> FERME["Rien n'est envoyé"]
    E2 --> E3["E3 Règles locales<br/>R1 zone interdite, R2 immobilité"]
    E3 -- "R1" --> PRE["Pré-alerte immédiate"]
    E3 -- "R1, R2" --> REG
    D1 -- "oui" --> E4["E4 Planche (local)<br/>1 image 1440x1080 : 3 régions x 3 instants + vue d'ensemble"]
    E4 --> E5["E5 Triage : score 0 à 3<br/>option L modèle local, option P Lite payant"]
    E5 --> D3{"D3 score >= 2 ?"}
    D3 -- "non" --> JOURNAL["Journal"]
    D3 -- "oui" --> REG["E6 Registre d'incidents (local)<br/>fusion, verrou jusqu'à acquittement"]
    REG --> D4{"D4 budget de vérification disponible ?"}
    D4 -- "oui" --> E7["E7 Vérification Flash (payant)<br/>une fenêtre, configuration actuelle"]
    D4 -- "non, critique" --> NV["Incident non vérifié"]
    D4 -- "non, simple doute" --> SAT["Incident caméra saturée<br/>1 par 5 minutes"]
    E7 --> ETAT["Étiquette : confirmé ou non confirmé par le modèle"]
    PRE --> FILE["E8 File opérateur<br/>seul l'opérateur clôt un incident critique"]
    NV --> FILE
    SAT --> FILE
    ETAT --> FILE
    FERME -. "tirage" .-> E9["E9 Audit (enveloppe séparée)<br/>modèle + relecture humaine"]
    JOURNAL -. "tirage" .-> E9
```

### 3.2 Étages : entrées, sorties, lieu

| Étage | Entrée | Sortie et format | Lieu |
|---|---|---|---|
| E0 Acquisition | flux 1080p | images grises `uint8` de 384 px de large, une toutes les 200 ms, avec PTS ; tampon circulaire de 30 s d'images natives | local |
| E1 Signaux | image grise | `Sample` existant, plus `motion_cells` et `changed_cells` : 16 réels chacun | local |
| E2 Fenêtre | `Sample` de 10 s | `Window` existant (`score`, `reasons`, `peak`, `roi`, `available_at_us`), plus `active_cells` et `changed_cells` | local |
| E3 Règles | `Window`, masque de zones et horaires par caméra (JSON : 16 booléens et plages horaires) | candidat `{classe, cellules, début_us, règle}` | local |
| E4 Planche | `Window`, tampon natif | un JPEG 1440×1080 et un JSON d'accompagnement (boîtes sources des régions, 3 instants, identifiant opaque) | local |
| E5 Triage | la planche et une consigne fixe | JSON de 64 jetons au plus : `{"s": 0-3, "c": classe, "r": région}` | option L : local. Option P : payant, **une image, pas de vidéo, pas d'audio** |
| E6 Registre | candidats de E3 et scores de E5 | incident `{id, classe, caméra, cellules, ouvert_us, état, pièces}` | local |
| E7 Vérification | les images de la fenêtre signalée, comme le premier regard actuel (20 images) | observation au format actuel (`findings`, `interval`) | payant |
| E8 File opérateur | incident | fiche : classe, zone, état, extrait du tampon, planche ; horodatage de l'acquittement | local |
| E9 Audit | tirage de fenêtres, y compris celles fermées par D1 | réponse du modèle complet, et étiquette humaine sur un sous-tirage | payant et humain, en différé |

**La planche.**
- Trois régions au plus, de 480×270 pixels sources chacune, sans réduction.
- Chaque région est centrée sur un amas en mouvement, pas sur une cellule fixe, pour ne pas couper l'acteur en bordure.
- Trois instants par région : premier échantillon actif, pic de mouvement, dernier échantillon. `Window.peak` et `Window.roi` les donnent déjà.
- Une quatrième ligne : l'image entière réduite à 480×270 aux trois mêmes instants.
- Régions retenues : la cellule en `still_change` d'abord, puis les plus actives.

### 3.3 Ce qui est réutilisé de V3

| Élément existant | Usage | Changement |
|---|---|---|
| `SampleScorer` (différence d'images, MOG2 120 s, ouverture 3×3, amas ≥ 12 px) | E1 | Il rend en plus les 16 valeurs par cellule. Le maximum reste identique. |
| Paramètres V3 figés : 384 px, grille 4, seuil de mouvement 0,004, seuil de changement 0,032 | D1 | Aucun. |
| `activity` | ouvre la fenêtre | Aucun. |
| `still_change`, renvoi toutes les 6 fenêtres | ouvre la fenêtre **et** crée le candidat R2 | Aucun dans le filtre. Le verrou est dans le registre. |
| `pre_buffer`, 2 s | la fenêtre précédente part en retard quand l'activité commence tôt | Aucun. Elle reçoit sa propre planche. |
| `post_buffer` | désactivé dans V3 figé (`post_windows` = 0) [M] | Laissé à 0. Le réactiver changerait un filtre validé ; l'« après-chute » repose sur `still_change`. |

### 3.4 Règles de décision

| Décision | Règle | Paramètres |
|---|---|---|
| D0 flux vivant | PTS qui avancent et différence entre images non nulle | panne après 5 s sans image nouvelle [E] |
| D1 fenêtre ouverte | `decide()` existant | V3 figé |
| R1 zone interdite | une cellule active appartient au masque interdit, à l'horaire interdit | pré-alerte à la fin de la fenêtre, sans attendre de modèle |
| R2 immobilité | la fenêtre porte `still_change` | incident ouvert et verrouillé ; le fond peut absorber l'objet, l'incident reste |
| D3 escalade | score de triage ≥ 2 | 0 rien, 1 doute faible (journal et sur-tirage d'audit), 2 doute fort, 3 alerte |
| Sortie invalide ou tronquée | traitée comme un score 2 | aucune relance |
| Fusion | même caméra, même classe, cellules voisines, moins de 60 s d'écart | un incident, une seule demande de vérification |
| D4 budget | compteur glissant de 3 600 s par caméra, en dollars réellement facturés, reprises comprises | 0,60 $/h, dont 25 % réservés aux intrusions et aux scores 3 |
| Ordre de service | intrusion, score 3, R2, score 2 | |
| D5 étiquette | la vérification ajoute « confirmé » ou « non confirmé par le modèle » | elle ne clôt jamais une intrusion, une chute ou une agression |
| Clôture | acquittement humain pour les classes critiques | horodaté |

**Pourquoi 3,5 %.**
Le budget de 0,60 $/h paie 12 vérifications à 0,0492 $ [C].
Sur 345 fenêtres actives par heure [S], cela fait 3,5 %.
Sur caméra calme, 12 sur 99 font 12 %.

### 3.5 Quand le plafond est atteint

1. La réserve de 25 % continue de servir les intrusions et les scores 3.
2. Réserve épuisée aussi : intrusion, score 3 et R2 partent tout de suite à l'opérateur, marqués « non vérifié », un par incident après fusion.
3. Les scores 2 sont regroupés en un incident « caméra saturée » par caméra et par tranche de 5 minutes.
4. Aucune confirmation automatique, aucun abandon silencieux.
5. Les minutes passées en mode dégradé sont comptées et rapportées.
6. L'audit a sa propre enveloppe et ne consomme jamais ce budget.

### 3.6 Modes de défaillance et replis

| Cause | Effet | Détection | Repli |
|---|---|---|---|
| Flux figé, horloge vivante | silence apparent | D0 | alerte technique |
| Personne trop petite, cellule en bordure, geste entre deux instants | D1 fermé ou triage négatif | couverture par taille (G3), audit des rejets | région centrée sur l'amas ; sinon zone déclarée à couverture limitée |
| Foule, sport, occultation | doutes en rafale ou menace masquée | débit de doutes par cellule | règle du plafond (3.5), caméra signalée dégradée |
| Plus de 3 régions actives | des acteurs hors planche | nombre de régions par fenêtre | la vue d'ensemble reste ; la perte est mesurée en G3, pas corrigée |
| Immobilité, fond qui s'adapte | disparition après une chute | test de R2 quand D1 ferme (G2) | incident verrouillé jusqu'à acquittement |
| Nuit, pluie, saut d'exposition, caméra déplacée | tempête d'ouvertures ou silence | plus de 12 cellules actives d'un coup, dérive du débit | recalibrage, supervision humaine ; nuit : aucune heure évaluée |
| Sortie invalide, panne, délai dépassé | file ou clôture injustifiée | âge des demandes, erreurs de schéma | score 2 d'office ; après 5 s sans réponse, les candidats de règle partent non vérifiés |
| Budget épuisé | vérifications impossibles | compteur glissant | 3.5 |
| Triage et vérification ratent le même incident | audit rassurant à tort | relecture humaine des doubles négatifs | suspendre la couverture de la classe |
| Infirmation erronée | retrait d'une alerte critique | historique des transitions | impossible par construction : seul l'opérateur clôt |
| Modèle local trop lent | file de planches | âge de la file | bascule vers l'option P si elle est validée, sinon règles seules |

## 4. Coûts

### 4.1 Tarifs et coûts unitaires

Tarifs relevés par la critique le 28 novembre 2026, en dollars par million de jetons, entrée / sortie.
Lite : 0,30 / 2,50. Flash : 0,75 / 3,75 jusqu'au 31 décembre 2026, puis 1,50 / 7,50.

| Poste | Coût unitaire | Statut |
|---|---:|---|
| Planche Lite, visuel seul, résolution haute (1 120 jetons) | 0,000336 $ | [C] |
| Planche Lite sous contrat (1 600 jetons d'entrée, 64 de sortie) | 0,000640 $ au plus | [C] plafond |
| Témoin Flash sur planche, même contrat | 0,001440 $ (2026), 0,002880 $ (2027) au plus | [C] plafond |
| Premier regard Flash, moyenne sur CAVIAR | 0,0246 $ (2026) | [M] au tarif promotionnel |
| Le même au tarif 2027 | 0,0492 $ | [C] : entrée et sortie doublent |
| Premier regard LeftBag (21 881 en entrée, 685 visibles, 4 274 de réflexion) | 0,035007 $ | [M] |
| Fenêtre complète, 20 images hautes, visuel seul | 0,016800 $ (2026), 0,033600 $ (2027) | [C] |
| Revue d'une alerte par l'opérateur | 0,139 $ | [E] 20 s, [H] 25 $/h |
| Opérateur par caméra-heure | 1,5625 $ | [H] 25 $/h sur 16 écrans |

### 4.2 Par caméra-heure, au tarif de 2027

| Poste | Calme (99 fenêtres actives/h [S]) | Chargée (345/h [S]) | Statut |
|---|---:|---:|---|
| Triage Lite | 0,063 $ au plus | 0,221 $ au plus | [C] sur débit [S] |
| Vérifications | 0,148 $ pour 3 par heure | 0,590 $, budget plein (12 par heure) | calme [E], chargée [C] plafond |
| Audit modèle, 1 % des fenêtres | 0,177 $ | 0,177 $ | [C] sur 3,6 fenêtres/h |
| Audit humain, un dixième des fenêtres auditées | 0,050 $ | 0,050 $ | [E] |
| Alertes à l'opérateur, 2 par heure | 0,278 $ | 0,278 $ | [E] cible, non mesurée |
| **Total** | **0,72 $** | **1,32 $** | [E] |
| Référence : V3 puis Flash sur chaque fenêtre active | 4,87 $ | 16,97 $ | [S] |

- Au tarif de décembre 2026, les totaux sont 0,55 $ et 1,23 $, avec 24 vérifications par heure pour le même budget.
- Avec l'option L, la ligne de triage tombe à zéro en appels, et le coût de la machine reste à chiffrer.
- Le coût du calcul local de V3 n'est pas inclus.
- **Sur caméra chargée, la marge sous l'opérateur est de 0,24 $, et elle suppose à la fois un taux de doute de 3,5 % au plus et 2 alertes par heure au plus.** Aucune de ces deux valeurs n'est mesurée.
- Si le taux de doute est de 10 %, le regroupement « caméra saturée » ajoute jusqu'à 12 incidents par heure, soit 1,67 $ : le total passe à environ 3 $.

## 5. Plan d'évaluation

Le plan est figé dans un fichier commité avant tout calcul (étape I0).

### 5.1 Critères de réussite

| # | Critère | Seuil |
|---|---|---|
| K1 | Rappel utile par classe critique | ≥ 95 %, borne basse à 95 % ≥ 85 % ; une classe sans effectif suffisant reste « ouverte » |
| K2 | Demandes uniques de vérification | ≤ 12 par caméra-heure (3,5 % des fenêtres actives en chargé, 12 % en calme) |
| K3 | Alertes reçues par l'opérateur, tous états | ≤ 2 par caméra-heure, à valider par le métier |
| K4 | Coût total au tarif de 2027 | < 1,5625 $ par caméra-heure |
| K5 | Latence du triage | p95 < 4 s |
| K6 | Couverture de l'acteur pertinent par la planche, par tranche de taille | ≥ 95 % |
| K7 | Événements d'objet et chutes qui reçoivent un incident R2 dans le délai | ≥ 90 % |

### 5.2 Étapes gratuites, dans l'ordre

| Étape | Ce qu'on fait | Critère | Si le critère échoue |
|---|---|---|---|
| G0 | Signature métier : classes, délais, zones, charge acceptable ; correspondance figée avec les types MEVA et les XML CAVIAR | table signée | on s'arrête : aucun score n'a de sens |
| G1 | Instrument : rejeu par cellule, appariement un à un par incident, délais. Vérifier que le rejeu redonne les ensembles de fenêtres de `meva_ceiling.json` et 38 ratés sur 2 019 avec l'ancien critère | identité exacte | corriger le rejeu avant de continuer |
| G2 | Chaîne sans modèle (V3, R1, R2, registre) rejouée sur les 11 caméras et les 24 séquences CAVIAR ; tester R2 quand D1 ferme | K7 ; candidats R2 ≤ 10 par heure en calme, ≤ 30 en chargé | ajuster la mémoire du fond sur les caméras de développement, une seule fois ; sinon chute et objet reposent sur le triage seul |
| G3 | Géométrie des planches : couverture de l'acteur pertinent aux trois instants, par taille (< 34, 34–52, > 52 px) | K6 | passer à 4 régions ou changer le centrage, sur développement ; sinon déclarer la tranche de taille non couverte |
| G4 | Triage local (deux modèles candidats) sur CAVIAR et MEVA, entièrement hors réseau | K1, K2, K5 | qualité insuffisante : essayer l'option P (5.3). Qualité suffisante mais trop lent : question de matériel, pas d'architecture |
| G5 | Rejeu de la politique de budget : blocs réels de 20 minutes, heures synthétiques, budget entamé, rafale au-delà du plafond, panne réseau | aucune intrusion hors délai ; K3 et K4 tenus hors rafale | revoir la part réservée et le regroupement |
| G6 | Feuille d'audit à l'aveugle déjà prête, remplie par un coéquipier | au plus 4 fenêtres rejetées sur 40 avec une personne ou un véhicule | revoir le seuil de V3 avant tout le reste |

Sur MEVA, seules les chaînes exécutables en local sont publiées : règles seules, et triage local.
Aucune vérification Flash n'existe sur MEVA ; toute substitution est signalée.

### 5.3 Le seul test payant

**Condition.** G0 à G3 réussis, et le triage local (G4) insuffisant ou inexploitable.
Si le triage local suffit, la dépense est nulle.

**Ce qui serait envoyé, exactement.**
- Destinataire : `gemini-3.5-flash-lite`, service standard.
- Au plus 77 requêtes : une par premier regard archivé des 16 analyses CAVIAR (9 de `kpi/runs.txt`, 7 de `kpi/runs_heldout.txt`), sur le même support temporel que l'archive.
- Les fenêtres que D1 ferme ne sont pas envoyées ; elles sont listées comme ratés amont.
- Par requête : une seule image JPEG 1440×1080 (la planche), une consigne de triage fixe, un identifiant opaque.
- Jamais : vidéo, audio, image MEVA, appel Flash, outil, relance.
- Plafonds par requête : 1 600 jetons d'entrée, 64 de sortie réflexion comprise. Toute requête au-dessus du plafond d'entrée est rejetée avant génération.

**Coût.** Au maximum 77 × (1 600 × 0,30 + 64 × 2,50) / 1 000 000 = **0,049280 $ hors taxes** [C].
La facture exacte sera la somme des compteurs réels, inférieure ou égale à ce plafond.

**Critères, figés avant l'appel.**

| # | Critère | Seuil | Si le critère échoue |
|---|---|---|---|
| T1 | Contrat respecté, sorties valides | ≥ 95 % de sorties valides ; les troncatures comptent comme score 2 | allonger la sortie à 128 jetons demande un nouveau test (0,061600 $ au plus) |
| T2 | Événements critiques avec un score ≥ 2 dans le délai, sur les 13 de la vérité terrain | 10 ou plus pour continuer ; 4 ratés ou plus réfutent | abandonner Lite ; le témoin Flash sur planche (0,110880 $ au plus) dit si la planche ou le modèle est en cause |
| T3 | Score ≥ 2 sur les fenêtres sans événement | ≤ 25 % | la cascade est réservée aux caméras calmes |
| T4 | Latence | p95 < 4 s | triage hors du chemin d'alerte : règles seules en temps réel |
| T5 | Coût mesuré par requête | ≤ 0,000640 $ | recalculer K4 avec le coût mesuré |

### 5.4 Pourquoi 0,05 $ et non 15 $

Mon estimation : 600 fenêtres × (0,0015 + 0,0246) = 15,66 $.

| Écart | Montant |
|---|---:|
| Racheter 600 premiers regards Flash, alors que 77 sont archivés et que la référence doit être la vérité terrain | 14,76 $ |
| 600 fenêtres au lieu de 77 (les 523 autres étaient surtout des images MEVA, qui ne doivent pas sortir) | 0,78 $ |
| Prix du petit regard : 0,0015 $ estimé contre 0,00064 $ sous contrat | 0,07 $ |
| **Reste** | **0,049280 $** |

**Je retiens 0,049280 $ au maximum.**
Mon chiffre était faux pour deux raisons de fond, pas pour une question d'arrondi : 94 % servaient à payer une référence inutile, et le reste enfreignait la règle des données locales.

### 5.5 Ce que 77 réponses permettent de conclure

Les 77 fenêtres couvrent 16 clips et environ 11 minutes.
Elles contiennent **13 événements critiques** [M] : 8 en développement et 5 en réserve, soit 4 personnes à terre et 9 objets posés ou retirés.
Aucune agression mesurée, aucune intrusion, aucune présence prolongée.

| Résultat sur 13 | Intervalle exact à 95 % | Lecture |
|---|---|---|
| 13 retrouvés | 75 % à 100 % | compatible avec la cible, sans l'établir |
| 12 retrouvés | 64 % à 100 % | idem |
| 10 retrouvés | 46 % à 95 % | limite |
| 9 retrouvés ou moins | borne haute à 91 % au mieux | la cible de 95 % est réfutée |

- **Pour valider K1, il faudrait au moins 23 positifs sans aucun raté, ou environ 36 avec un seul raté.** Avec 13, la borne basse de 85 % est hors d'atteinte quel que soit le résultat.
- Sur les 64 fenêtres sans événement, un taux observé de 10 % donnerait un intervalle d'environ 4 à 19 %. Il ne peut donc pas établir 3,5 %.
- Les fenêtres d'un même clip ne sont pas indépendantes : les intervalles réels sont plus larges.
- CAVIAR est un hall joué en 384×288. Il ne dit rien du gymnase, des personnes de 34 px ni de la nuit.

**Conclusion : c'est suffisant pour abandonner la cascade Lite à peu de frais, pas pour décider de la déployer.**
La décision de déploiement demande une mesure de bout en bout sur des caméras représentatives, avec des incidents en nombre suffisant par classe.
Ce document ne la planifie pas : elle suppose des données que nous n'avons pas et une autorisation d'envoi.

## 6. Plan d'implémentation pour un autre modèle

Règles pour toutes les étapes : aucun appel réseau avant P2, données MEVA en local, V3 figé inchangé.
Une étape est finie quand son test d'acceptation passe et que les tests existants passent encore.

| # | Étape | Fichiers | À réutiliser | Test d'acceptation |
|---|---|---|---|---|
| I0 | Figer le plan | créer `experiments/cv_filter/arch_plan.json` | sections 2 et 5 de ce document, graine 20261128 | commité avant tout fichier de résultat ; contient K1–K7 et T1–T5 |
| I1 | Signaux par cellule | modifier `src/security_augmented/activity_filter.py` ; compléter `tests/test_activity_filter.py` | `_max_cell_share` devient le maximum d'une nouvelle fonction qui rend la grille ; `Sample` et `Window` gagnent `motion_cells`, `changed_cells`, `active_cells` | tests existants inchangés et verts ; pour la grille 4, `max(motion_cells) == motion` sur chaque échantillon |
| I2 | Rejeu avec cellules | créer `experiments/cv_filter/arch_replay.py` | `SampleScorer`, `windows()`, `decide()` ; le cache de `meva_cache.py` ; `load_annotations` de `meva_ceiling.py` | mêmes fenêtres envoyées que `windows_detail` de `meva_ceiling.json` pour V3 à 0,004, sur les 11 caméras |
| I3 | Référence métier | créer `experiments/cv_filter/arch_business.json` | types MEVA de `meva_threshold_rules.json`, XML CAVIAR, `kpi/heldout_truth.json` | champ `validated_by` rempli par une personne du métier ; chaque type est rattaché à une classe ou marqué hors périmètre |
| I4 | Métriques d'incident | créer `experiments/cv_filter/arch_metrics.py` et `tests/test_arch_metrics.py` | le bootstrap par caméra de `meva_ceiling.py` | jeu jouet de 3 incidents : rappel et délais attendus ; avec l'ancien critère, 38 ratés sur 2 019 |
| I5 | Registre et règles | créer `src/security_augmented/incidents.py`, `tests/test_incidents.py`, `experiments/cv_filter/zones/<caméra>.json` | `Window.reasons` (`still_change`), `active_cells` | un `still_change` ouvre un incident qui reste ouvert sans acquittement ; deux fenêtres voisines à moins de 60 s fusionnent ; R1 produit une pré-alerte sans appel |
| I6 | Budget de vérification | créer `src/security_augmented/verify_budget.py`, `tests/test_verify_budget.py` | aucun | rafale au-delà du plafond : la réserve sert l'intrusion ; les scores 2 donnent un seul incident « caméra saturée » par 5 minutes ; les reprises sont débitées |
| I7 | Planche | créer `src/security_augmented/planche.py`, `tests/test_planche.py`, `experiments/cv_filter/arch_planche_coverage.py` | `Window.peak`, `Window.roi`, les 44 vidéos locales | image de 1440×1080 exactement ; sortie identique à chaque exécution ; rapport de couverture par tranche de taille (K6) |
| I8 | Chaîne sans modèle | créer `experiments/cv_filter/arch_chain.py` | I2, I4, I5, I6 | deux exécutions donnent le même résultat ; tableau K7 et débits de candidats produits (G2) |
| I9 | Interface de triage et modèle local | créer `src/security_augmented/triage.py`, `tests/test_triage.py`, `experiments/cv_filter/arch_local_vlm.py` | I7 | une sortie invalide devient un score 2 ; l'exécution hors réseau produit un JSON valide sur 5 planches ; latence et mémoire mesurées |
| I10 | Chaîne complète en local et rafales | compléter `arch_chain.py` ; créer `ARCH_RESULTS.md` | I8, I9 | tableau K1–K7 avec intervalles, par strate et par taille ; ligne « nuit : aucune heure évaluée » |
| **P1** | **Dépend du test payant.** Client Lite sous contrat, en mode à blanc par défaut | créer `src/security_augmented/triage_lite.py`, `tests/test_triage_lite.py` | le client Gemini existant du dépôt, que je n'ai pas lu ; I9 | le mode à blanc écrit au plus 77 requêtes sur disque sans rien envoyer : une image chacune, aucune image MEVA, plafond calculé de 0,049280 $ |
| **P2** | **Payant, autorisation explicite requise.** Exécuter le test | créer `experiments/cv_filter/arch_paid_test.json` | P1, `kpi/runs.txt`, `kpi/runs_heldout.txt` | somme des compteurs rapportée et inférieure au plafond ; tableau T1–T5 |
| **P3** | **Dépend de P2 et d'une décision humaine.** Brancher le filtre dans la chaîne | à définir après P2 | la docstring du filtre précise qu'il n'est pas branché | hors périmètre tant que K1 n'est pas établi sur des caméras représentatives |

## 7. Questions ouvertes

| Question | Ce qui la trancherait |
|---|---|
| Les délais, zones et charge acceptable sont-ils les bons ? | la signature métier (G0) |
| Que garde le modèle des pixels d'une planche de 1440×1080 à 1 120 jetons ? | pour l'option L, la résolution d'entrée du modèle local est connue ; pour l'option P, seul un essai payant le dit |
| Un plafond de 64 jetons de sortie, réflexion comprise, est-il accepté par Lite ? | la vérification du compte avant génération, au moment du test autorisé |
| R2 tient-il quand le fond absorbe l'objet ou la personne ? `STEP1.md` mesure qu'une personne à terre disparaît du fond en quelques secondes dans une autre configuration [M] | G2, sur les 4 chutes CAVIAR et les événements d'objet MEVA |
| Quel est le taux de doute réel sur une caméra chargée ? | G4 en local sur G424 et les caméras chargées de développement ; aucune réponse possible par le test payant |
| Combien de temps prend réellement une revue d'alerte, et combien un opérateur en accepte-t-il ? | l'étude humaine en mosaïque de 16 flux, reportée |
| Un modèle local de 2 milliards de paramètres voit-il une personne de 34 px ? | G4, ventilé par taille |
| Quel matériel pour le triage local en temps réel ? | G4 : latence mesurée ; la carte graphique de cette machine ne répond pas |
| Peut-on vérifier pour moins de 0,0492 $ (moins d'images, résolution moyenne, réflexion bornée) ? | un essai Flash payant, hors du test retenu |
| La présence prolongée peut-elle être couverte ? | un vrai suivi mesuré en local ; hors version 1 |
| La nuit et l'infrarouge | une collecte nocturne indépendante |
| Le rappel utile sur agression et intrusion | aucune donnée locale n'en contient assez : classes « ouvertes » |
| Les 8 séquences CAVIAR non analysées peuvent-elles ajouter des positifs ? | vérifier leur correspondance temporelle, comme le demande la critique ; elles restent trop peu pour atteindre 23 positifs par classe |
