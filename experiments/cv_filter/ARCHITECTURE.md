# Architecture, version 1 : chemin hybride (V3, règles locales, planche, Gemini)

Date : 2 décembre 2026, seconde rédaction, après la revue [ARCHITECTURE_V1_CRITIQUE.md](ARCHITECTURE_V1_CRITIQUE.md) (`e706dd3`).
La première rédaction de la version 1 est dans `113ab57` ; l'architecture du 28 novembre dans `45abc5a`.
Ce document ne change aucun code. Aucun appel n'a été lancé pour l'écrire.

**Sources.** JOURNAL.md, la critique V1, GEMINI_TESTS.md, R2_STILL.md, R2_PERSON.md, I9_FEASIBILITY.md, MEVA_CEILING.md, `gemini_first_calls.json`, `gemini_second_batch.json`, `src/security_augmented/incidents.py` et `triage_gemini.py`.

**Étiquettes.** [M] mesuré. [S] débit extrapolé de 20 minutes par caméra. [C] calculé à partir de chiffres mesurés et d'un tarif. [E] choisi ou estimé ici, sans mesure : à régler sur les caméras de développement. [B] vérifié à l'œil.

## Résumé

1. **Une fenêtre de 10 s donne un seul appel Gemini, quelles que soient les règles qui s'y déclenchent.** La question est composée d'une base commune et d'une clause par zoom signalé ; la réponse est une liste de 0 à 3 constats (section 4).
2. **R1 garde sa pré-alerte sans modèle ; aucune réponse ne la retire.** Le détecteur local, s'il est activé, peut retarder une intrusion, jamais la supprimer.
3. **Deux signalements forment le même incident s'ils ont la même classe, touchent l'ancre fixe du premier et se suivent à moins de 60 s.** L'ancre ne grandit jamais : c'est ce qui empêche la fusion en chaîne vue sur R2 (section 5).
4. **Le délai d'alerte se compte du début observable de l'événement, dans la vidéo, jusqu'à l'affichage de l'incident de la bonne classe sur l'écran de l'opérateur** (section 6).
5. **L'objet abandonné redevient une étape indispensable** : un automate local suit chaque objet plausible, mesure l'absence du propriétaire, puis pose la question à Gemini avec une image d'avant le dépôt (section 7).
6. **Rentabilité sur caméra chargée en 2027 : la marge paie 2,28 relectures par heure sur G299 et 1,71 sur G341, à 20 s la relecture** [C]. Une seule fausse alerte en 20 minutes vaut déjà 3 par heure.
7. **Le lot 3 peut réfuter cette rentabilité, pas la démontrer** : avec zéro fausse alerte en 20 minutes, la borne supérieure à 95 % reste 8,99 par heure (section 11).
8. **L'étage qui portera presque tout le trafic est le moins évalué** : 1 seul des 28 appels passés utilisait la question des fenêtres ordinaires. La question de cette version (v3) n'a jamais été envoyée.
9. **Incendie et rôdeur ne sont pas couverts par la version 1** ; l'immobilité debout n'alerte pas. Leur protocole de test est écrit, pas leur couverture (section 10).

## 1. Ce que la critique change

| Point de la critique | Décision |
|---|---|
| L'ordre R1 > R2 > V3 comme choix exclusif de question masque une bagarre en zone interdite ; un verdict unique ne peut pas dire intrusion et chute | Accepté : question composée, réponse à plusieurs constats (section 4) |
| La question V3 exclut l'intrusion alors que le schéma l'autorise ; « R1 » nomme à la fois une règle et un zoom | Accepté : valeurs permises fixées appel par appel ; zooms renommés Z1 à Z3 |
| Fusion : garder l'ancre, tester 60 s, deux chutes simultanées, réouverture | Accepté (section 5) |
| Horloges séparées : pré-alerte, étiquette, incident, notification, acquittement | Accepté (section 6) |
| Objet abandonné : étape indispensable, avec validation sur séquences longues | Accepté (section 7, étape 2) |
| OBJECT_LEFT venu d'une fenêtre ordinaire échappe au plafond | Accepté : hors d'un candidat objet, ce constat n'alerte pas, il arme l'automate (4.4) |
| Le seuil économique est un taux d'interruptions humaines | Accepté (section 8) |
| Lot 3 : attendus figés avant l'envoi, deux expériences, portée limitée | Accepté (section 11) |
| Essai MINIMAL : le témoin LOW n'existe pas pour les 9 planches du lot 1 | Accepté : triplets LOW / LOW / MINIMAL sur la question déployée (section 12) |
| Sept classes, nuit, CHAD | Accepté : protocoles en section 10 ; incendie et rôdeur déclarés non couverts |

**Corrections de chiffres et de formulations de `113ab57` :**
- « R2 ne bat le hasard sur aucune caméra chargée, avec ou sans détecteur » était trop fort. R2 seul passe sur G423 pour 2 variantes sur 12, sur 13 vérités ; aucune sur G299 ni G341. Avec le détecteur : 0 variante sur 48.
- Les 17 faux sur 20 portent sur un tirage d'incidents *inexpliqués*, pas sur tous les signalements.
- Gymnase : la réflexion vaut 391, 307, 163, champ absent, 243 (moyenne 221). **Une** réponse sur cinq n'en rapporte pas, et non deux ; l'autre champ absent (S02) vient de G341.
- Gymnase : S08 était compté juste avec OBJECT_LEFT, admis d'avance. **Gemini n'a donc répondu NOTHING que 3 fois sur 5**, sous la question R2.
- Coût par appel : 0,001855 $ d'après les compteurs bruts (34 148 jetons d'entrée, 6 051 de réflexion, 969 visibles) ; j'écris 0,00185 $. Les 0,05194 $ sont **calculés d'après l'usage et le tarif** ; aucune facture n'a été lue.
- Les 8 sur 9 d'intrusion mélangent les questions v1 et v2 ; S01 reprend le JPEG du raté v1.
- Le plafond de 360 appels par heure compte les fenêtres ; les tentatives réseau peuvent le dépasser.
- La pré-alerte R1 n'est « immédiate » qu'à partir de la décision locale, en fin de fenêtre.

**Ce qui reste valable sans changement :** V3 figé (384 px, grille 4×4, seuils 0,004 et 0,032, vérifié par `i1_check.py`) ; la planche de 1440×1080 ; l'abandon du triage local (Qwen3-VL-2B : 11,8 s par planche en médiane sur ce CPU [M]) ; seul l'opérateur clôt un incident.

## 2. Flux

```mermaid
flowchart TD
    CAM["Caméra"] --> E1["E1 Signaux V3 (local)<br/>2 cartes de 16 valeurs, toutes les 200 ms"]
    E1 --> E2["E2 Fenêtre de 10 s, décision V3"]
    E1 --> E3["E3 Immobilité R2<br/>mémoire 60 s, durée 30 s"]
    E2 --> R1{"R1 : cellule active<br/>en zone interdite ?"}
    R1 -- "oui" --> PRE["Pré-alerte en fin de fenêtre<br/>sans Gemini"]
    E3 --> AIG{"Aiguillage R2<br/>RF-DETR Nano"}
    AIG -- "personne présente" --> CP["Candidat personne immobile"]
    AIG -- "pas de personne" --> AUT["Automate objet<br/>absence du propriétaire, persistance"]
    AUT -- "éligible : 60 s d'absence" --> CO["Candidat objet<br/>12 questions par heure au plus"]
    E2 --> U["Union par fenêtre<br/>V3, R1, R2 personne, R2 objet"]
    R1 --> U
    CP --> U
    CO --> U
    U -- "aucune raison" --> RIEN["Rien n'est envoyé"]
    U -- "au moins une raison" --> PL["E4 Planche<br/>Z1 à Z3 et vue d'ensemble"]
    PL --> G["E5 Gemini Flash<br/>1 appel par fenêtre<br/>question composée, 0 à 3 constats"]
    G --> M{"Matrice<br/>constat x route"}
    M -- "INTRUSION sur zoom R1" --> ETI["Étiquette de l'incident R1"]
    M -- "PERSON_DOWN, FIGHT" --> REG["E6 Registre<br/>fusion par ancre fixe"]
    M -- "OBJECT_LEFT sur candidat objet" --> REG
    M -- "OBJECT_LEFT ailleurs" --> AUT
    M -- "aucun constat" --> J["Journal"]
    PRE --> REG
    ETI --> REG
    REG --> FILE["E7 File opérateur<br/>seul l'opérateur clôt"]
```

## 3. Étages

| Étage | Sortie | État |
|---|---|---|
| E1 Signaux, E2 Fenêtre | mouvement et changement par cellule ; décision `activity`, `still_change`, `pre_buffer`. Une fenêtre de pré-tampon n'est décidée qu'après observation de la suivante | construit, figé |
| E3 Immobilité | morceaux immobiles de 4 cellules au plus ; R2 signale des **débuts** d'immobilité | construit |
| R1 | pré-alerte ; confirmation par le détecteur en option | construit ; fusion par zone à changer (5.2) |
| Aiguillage R2 et automate objet | candidats personne et objet | chemin personne construit (`r2_confirm`) ; **automate à construire** |
| E4 Planche | un JPEG 1440×1080 : jusqu'à 3 zooms et la vue d'ensemble, à 3 instants ; une fenêtre de pré-tampon peut n'avoir aucun zoom | construit ; **noms Z1–Z3 et image « avant » à ajouter** |
| E5 Gemini | liste de constats | client construit ; **union, question v3 et schéma à construire** |
| E6 Registre | incidents, étiquettes, horodatages | construit pour R1 et R2 ; **matrice, ancre plein cadre, persistance à construire** |
| E7 File opérateur | fiches, acquittement, horloges | **non construit** |

**Ce qui quitte la machine :** un JPEG et une question par appel ; jamais de vidéo ni d'audio.
Des planches MEVA et CAVIAR ont été envoyées par Christian aux lots 1 et 2. Cet accord ne vaut pas pour la suite : **chaque nouveau lot, MEVA compris, demande une décision explicite**, et toute image CHAD un accord distinct.

## 4. Une fenêtre où plusieurs règles se déclenchent

### 4.1 L'unité d'appel

- **Clé d'appel : (caméra, session, début de fenêtre, version de question).** Une clé donne **un appel et un seul**, quelles que soient les raisons.
- **Raisons d'envoi**, réunies avant de composer la planche : V3 a ouvert la fenêtre ; R1 s'y déclenche ; un candidat « personne immobile » y tombe ; un candidat « objet » y devient éligible. Une fenêtre que V3 avait fermée part si une règle la réclame.
- Toutes les raisons et toutes les pièces sont conservées avec la clé, même celles qui n'obtiennent pas de zoom.
- **Volume :** 360 clés par caméra-heure au plus, fenêtres objet comprises.
- **Pourquoi un seul appel.** Deux appels par fenêtre en collision ajouteraient jusqu'à 93 appels par heure sur G299 (ses candidats personne [S]), soit 1,59 $/h en 2027 : plus que l'opérateur [C].

### 4.2 Les trois zooms

Les zooms s'appellent **Z1, Z2, Z3** sur la planche et dans la réponse ; **V** est la vue d'ensemble. « R1 » et « R2 » ne désignent plus que des règles.

Attribution des zooms, dans cet ordre, jusqu'à 3 :

| Rang | Source | Instants de la ligne |
|---|---|---|
| 1 | morceaux R1 | les 3 instants de la fenêtre |
| 2 | candidats personne immobile | les 3 instants de la fenêtre |
| 3 | candidat objet éligible | **avant le dépôt, début de l'immobilité, dernier instant de la fenêtre** |
| 4 | cellules du pic de mouvement V3 | les 3 instants de la fenêtre |

- **L'image « avant » ne remplace un instant que sur la ligne du candidat objet.** Les autres lignes et la vue d'ensemble gardent leurs trois instants : une chute ou une bagarre dans la même fenêtre ne perd rien.
- La personne au sol passe avant l'objet : c'est le cas le plus grave, et l'objet attend déjà depuis 60 s.
- **Un candidat sans zoom n'est pas perdu.** Il est marqué « non montré » et compté. Un candidat personne ou objet est reproposé à la fenêtre suivante s'il existe encore. Un morceau R1 a déjà sa pré-alerte.
- Chaque zoom est relié aux cellules réelles qu'il couvre, dans le fichier d'accompagnement de la planche. C'est ce lien, et non le rang du zoom, qui situe un constat.

### 4.3 La question (v3) et la réponse

**Question = disposition de la planche + base commune + une clause par zoom signalé.**

| Élément | Présent quand | Contenu |
|---|---|---|
| Base | toujours | FIGHT si des personnes se frappent, se poussent ou luttent ; PERSON_DOWN si une personne est allongée ou effondrée au sol ; OBJECT_LEFT si un objet est laissé sans personne auprès de lui |
| Clause R1 | un zoom porte un morceau R1 | « Zk est une ZONE INTERDITE : toute personne visible dans Zk, à n'importe quel instant, est une INTRUSION » (texte v2) |
| Clause personne | un zoom porte un candidat personne | « Dans Zk, quelque chose est immobile depuis au moins 30 s et une personne s'y trouve. Debout, assise ou en attente : rien à signaler » |
| Clause objet | un zoom porte un candidat objet | « Dans Zk, la première image date d'avant ; aucune personne n'est restée auprès de cet endroit depuis 60 s. OBJECT_LEFT seulement si un objet absent de la première image y est présent ensuite » |

- **Réponse :** `{"findings": [{"verdict", "region", "reason"}], "summary"}`, avec 0 à 3 constats. Une liste vide veut dire « rien à signaler ».
- **Valeurs permises, fixées à chaque appel :** `verdict` ∈ {PERSON_DOWN, FIGHT, OBJECT_LEFT}, plus INTRUSION seulement si la question contient une clause R1. `region` ∈ {les zooms présents, V}.
- **La question ne dit jamais qu'un événement a eu lieu.** Elle dit pourquoi un endroit est montré.
- **Cette question n'a jamais été envoyée.** Les 28 appels passés utilisaient v1 ou v2, avec un seul verdict ; un seul utilisait la question des fenêtres ordinaires. Le lot 3 est son premier essai.
- Surcoût attendu : 50 à 100 jetons d'entrée par clause, soit 2 à 4 % du coût de l'appel [E].

### 4.4 Ce que chaque constat déclenche

Chaque constat est traité séparément : un même appel peut étiqueter une intrusion et ouvrir une chute.

| Constat | Où | Effet |
|---|---|---|
| INTRUSION | zoom porteur d'un morceau R1 | étiquette « confirmé » sur l'incident R1 ; si le détecteur avait écarté le morceau, **ouvre l'incident et alerte** |
| INTRUSION | autre zoom, ou V | journal « hors zone » ; ni étiquette ni incident |
| aucun INTRUSION, clause R1 présente | — | étiquette « non confirmé » ; **l'incident et la pré-alerte restent** |
| PERSON_DOWN | partout | ouvre ou alimente un incident « personne au sol », ancré aux cellules du zoom |
| FIGHT | partout | ouvre ou alimente un incident « bagarre », ancré aux cellules du zoom |
| OBJECT_LEFT | zoom d'un candidat objet éligible | ouvre un incident « objet abandonné » |
| OBJECT_LEFT | partout ailleurs | **aucune alerte** : crée ou rafraîchit une pièce de l'automate objet à cet endroit ; visible à la relecture comme signalement secondaire |
| un constat sur V, ou planche sans zoom | — | incident « plein cadre » (5.1) |
| aucun constat sur un candidat personne ou objet | — | journal ; la pièce objet est marquée « jugée sans objet » et n'est pas reposée tant qu'elle n'est pas réarmée |

**Pourquoi OBJECT_LEFT n'alerte que sur un candidat objet.** Gemini ne voit pas « personne depuis 60 s » dans 10 s d'images : c'est la règle locale qui porte cette condition. Au gymnase, il a répondu OBJECT_LEFT deux fois sur cinq pour des affaires posées au milieu du public (S04, S08).

**Étiquettes R1.** La première réponse valide pose l'étiquette. Une réponse suivante peut faire passer « non confirmé » à « confirmé », jamais l'inverse.

**Détecteur sur R1** (option par caméra, désactivée par défaut, activée pour G509) :
- sans l'option : pré-alerte à la fin de la fenêtre pour tout morceau R1, véhicules compris ;
- avec l'option, personne vue : pré-alerte à la fin de la fenêtre ;
- avec l'option, pas de personne vue : pas de pré-alerte, morceau en liste `rejected`, **mais la fenêtre part avec la clause R1**. Le détecteur ne voit que 55 à 76 % des personnes annotées de plus de 52 px [M, R2_PERSON.md] : il ne doit pas avoir le dernier mot.

### 4.5 Ordre de service, échecs, mode dégradé

| Règle | Valeur |
|---|---|
| Ordre de la file d'envoi | R1, puis candidat personne, puis candidat objet, puis V3 seul |
| Délai maximal d'une requête | 15 s [E] |
| Reprise | une seule, et seulement si la fenêtre porte un candidat de règle ; aucune pour V3 seul |
| Fenêtre périmée | non envoyée 20 s après sa fin : marquée « non jugée » [E] |
| Réponse invalide, tronquée ou refusée | comme un échec : reprise éventuelle, puis « non jugée » |
| Réponse déjà enregistrée pour la clé | jamais redemandée ni réappliquée, même après redémarrage : le journal des clés est persistant |
| Réponse arrivée dans le désordre | appliquée selon la fenêtre de sa clé, pas selon son heure d'arrivée |
| Mode dégradé | 3 fenêtres « non jugées » de suite, ou plus vieille demande âgée de plus de 30 s [E] |

En mode dégradé :
- les pré-alertes R1 continuent, elles ne dépendent d'aucun appel ;
- les candidats objet éligibles attendent le retour du service ; après 10 minutes ils sont affichés « non vérifié » ;
- les fenêtres ordinaires et les candidats personne ne sont pas rattrapés. **Pendant ce temps, chutes et bagarres ne sont pas couvertes.** Un badge « analyse indisponible » par caméra le dit ; il ne rétablit aucune couverture.

Compteurs obligatoires : tentatives, fenêtres non jugées, intervalles non couverts, âge de la plus vieille demande, secondes en mode dégradé, candidats non montrés.

Une caméra seule se sert en file simple : 360 appels de 4 s occupent 40 % de l'heure [C]. À 16 caméras il faut au moins 7 requêtes simultanées ; les limites du fournisseur ne sont pas vérifiées.

## 5. Fusion spatiale des incidents

### 5.1 La règle

Un signalement est un morceau R1 ou un constat de Gemini. Il rejoint un incident ouvert si **les quatre** conditions sont vraies ; sinon il en ouvre un nouveau.

| # | Condition | Valeur |
|---|---|---|
| F1 | même caméra, même session, **même classe** | des classes différentes ne fusionnent jamais |
| F2 | écart de temps | début de la fenêtre du signalement − fin de la dernière pièce de l'incident **< 60 s**. À 60,0 s exactement : nouvel incident |
| F3 | espace | au moins une cellule commune avec **l'ancre** de l'incident |
| F4 | état | l'incident est ouvert ; après acquittement, voir 5.3 |

- **L'ancre est l'ensemble des cellules du premier signalement, 4 au plus (bloc de 2×2). Elle est fixée à l'ouverture et ne change plus.**
- Les cellules des signalements suivants sont gardées comme pièces. **Elles ne servent jamais à la comparaison.**
- Ancre d'un constat de Gemini : les cellules que couvre le zoom désigné, 4 au plus.
- **Plein cadre :** un constat sur V, ou sur une planche sans zoom, a une ancre « plein cadre ». Il ne fusionne qu'avec un incident plein cadre de la même classe. Il ne fusionne jamais avec un incident localisé, et inversement.

### 5.2 Pourquoi cela évite la fusion en chaîne

La chaîne vue au premier tour de R2 venait d'une fusion par cellules **voisines** sur l'**union** des cellules déjà fusionnées : l'incident s'étendait de proche en proche sur la grille. Sur G299, 33 fenêtres signalées ne donnaient que 6 incidents (R2_STILL.md).
Avec une ancre fixe, un incident ne peut jamais absorber un signalement qui ne touche pas ses 4 cellules de départ. Au second tour, 31 fenêtres donnent 34 incidents, le plus grand de 4 cellules [M].
C'est la règle déjà codée dans `Registry._match`, à une exception près.

**L'exception à corriger : l'intrusion.** Aujourd'hui une intrusion fusionne avec toute intrusion de la caméra, sans condition d'espace. Deux zones interdites distinctes donnent alors un seul incident.
- **Nouvelle règle : l'ancre d'une intrusion est sa zone interdite**, c'est-à-dire la composante connexe du masque interdit qui contient le morceau.
- Une personne qui traverse la zone reste un seul incident. Deux zones séparées en donnent deux.
- Sur G509, la zone de démonstration est d'un seul tenant : le résultat attendu ne change pas.

Cas admis : deux chutes dans le même bloc de 2×2 en moins de 60 s forment un seul incident, mis à jour. L'opérateur regarde le même endroit.

### 5.3 Après l'acquittement

| Signalement, même classe et même ancre | Effet |
|---|---|
| fenêtre terminée avant l'acquittement (réponse tardive, rejeu) | pièce ajoutée à l'incident clos, sans notification |
| fenêtre commencée moins de 120 s après l'acquittement | pièce « persistant », sans notification |
| fenêtre commencée 120 s ou plus après l'acquittement [E] | **nouvel incident**, lié au précédent, avec notification |

Un incident acquitté n'est jamais rouvert.

### 5.4 Ce qu'on compte

Une fusion large fait baisser artificiellement les fausses alertes par heure. Trois comptes sont donc publiés ensemble : constats positifs par fenêtre, incidents distincts, notifications.
Des incidents de classes différentes sur la même ancre à moins de 60 s sont affichés sur une seule fiche, mais comptés chacun.

### 5.5 Tests d'acceptation de la fusion

- Deux chutes simultanées dans deux blocs sans cellule commune : 2 incidents.
- Un morceau qui touche un signalement fusionné mais pas l'ancre : nouvel incident.
- Écart de 59,9 s : fusion. Écart de 60,0 s : nouvel incident.
- Deux zones interdites séparées, même fenêtre : 2 incidents, 2 pré-alertes.
- Une personne qui descend toute la zone de G509 : 1 incident.
- Constat sur V, puis constat localisé de même classe 10 s après : 2 incidents.
- La même réponse appliquée deux fois : aucun incident ni notification en plus.
- Signalement 119 s et 120 s après l'acquittement : pièce silencieuse, puis nouvel incident lié.

## 6. L'horloge de l'alerte

### 6.1 Début et fin

**Le délai d'alerte va de T0 à T_aff.**

- **T0, début observable** : l'instant, lu sur les horodatages de la vidéo, où l'événement devient visible pour un lecteur humain. Il est fixé par l'annotation, avant toute mesure.
- **T_aff, affichage** : l'instant où l'écran de l'opérateur montre une notification **de la bonne classe, sur la bonne ancre**. Ni la réponse de Gemini, ni l'ouverture au registre, ni l'acquittement.
- Un incident jamais affiché, affiché avec la mauvaise classe ou au mauvais endroit, compte comme un délai infini.
- Pour une intrusion, la pré-alerte affichée vaut réception. Le délai de l'étiquette est rapporté à part.

| Classe | T0 | Délai proposé, non signé |
|---|---|---|
| Intrusion | première image où une personne est dans la zone interdite | 15 s |
| Bagarre | premier contact | 30 s |
| Chute | première image où la personne est au sol | 60 s |
| Objet abandonné | **éligibilité** : dernière présence observable du propriétaire + 60 s | 60 s après l'éligibilité |

Pour l'objet, les deux délais sont rapportés : depuis le dépôt et depuis l'éligibilité.

### 6.2 Les horodatages enregistrés pour chaque incident

| Nom | Instant |
|---|---|
| `t_evenement` | T0, d'après l'annotation (en évaluation seulement) |
| `t_fin_fenetre` | fin de la fenêtre qui porte le signalement |
| `t_decision_locale` | décision de la règle ou de V3 ; pour R1, c'est l'instant de la pré-alerte |
| `t_envoi`, `t_reponse` | départ de la requête, réponse valide reçue |
| `t_incident` | ouverture ou mise à jour au registre |
| `t_affichage` | T_aff |
| `t_ouverture_fiche` | l'opérateur ouvre la fiche |
| `t_acquittement` | l'opérateur clôt |

- **Délai d'alerte** = `t_affichage` − `t_evenement`.
- **Attente en file** = `t_ouverture_fiche` − `t_affichage`.
- **Relecture active** = `t_acquittement` − `t_ouverture_fiche`. C'est elle que compte le coût humain (section 8).

### 6.3 Une seule horloge en rejeu

- Le rejeu est **causal et en temps réel** : l'image d'horodatage *p* est remise à la chaîne à l'instant mural `t_depart + p`. Aucune image future n'est utilisée.
- Tous les horodatages sont convertis sur l'axe de la vidéo : instant mural − `t_depart`.
- À la fin d'un clip, le traitement en cours se termine ; aucune image n'est fabriquée ni gelée pour prolonger.
- **Rejeu avec réponses archivées** (répétition, démo) : chaque réponse est remise à `t_envoi` + sa latence archivée. On rapporte alors séparément le délai local mesuré et la latence historique du fournisseur.

### 6.4 Ce que la structure impose

| Chemin | Délai minimal par construction |
|---|---|
| R1 | jusqu'à 10 s de fenêtre, plus 0,2 s de détecteur. Sur G509 : entrée à 180 s, pré-alerte à 190 s [M] |
| Fenêtre ordinaire | jusqu'à 10 s de fenêtre, plus 2,7 à 8,1 s de réponse [M], plus planche et affichage |
| Fenêtre de pré-tampon | jusqu'à 20 s avant l'envoi : le délai de 30 s d'une bagarre n'est alors tenu que si Gemini répond en moins de 10 s |
| Objet | 60 s d'absence par définition, puis une fenêtre et une réponse |

Aucun délai de bout en bout n'a encore été mesuré. L'étape 5 le mesure.

## 7. Objet abandonné : étape indispensable

### 7.1 Quatre observations distinctes

Le dépôt, l'immobilité de l'objet, l'absence du propriétaire et l'abandon au sens du site sont quatre choses. La version 1 mesure les trois premières localement et laisse à Gemini une seule question : « y a-t-il là un objet qui n'y était pas avant ? ».

Défauts de la proposition de `113ab57`, corrigés ici :
- deux images à 10 s d'écart ne prouvent aucune absence continue ;
- R2 signale des débuts : un minuteur lancé sur la seule fenêtre du début perd les objets qui durent ;
- 30 s d'immobilité puis 60 s d'absence ne doivent pas s'additionner mécaniquement.

### 7.2 L'automate

**Une pièce par objet plausible, ancrée sur 4 cellules au plus.** Elle vit même quand V3 ferme les fenêtres.

| Élément | Règle | Valeur |
|---|---|---|
| Création | un début d'immobilité R2 sans personne dans le morceau ; ou un OBJECT_LEFT de Gemini hors candidat (4.4) | — |
| Tampon | une image native toutes les 5 s, gardée 120 s | 24 images |
| Image « avant » | la dernière image du tampon antérieure au début de l'immobilité ; **épinglée dès la création** | — |
| Observation | RF-DETR Nano sur l'ancre et ses cellules voisines, toutes les 5 s ; appliqué aussi, à la création, aux images du tampon | 181 ms par découpe en médiane [M] |
| Résultat d'une observation | présent, absent, ou **inconnu** (image manquante, détecteur en erreur, garde de lumière active) | — |
| Propriétaire présent | une personne vue sur **2 observations consécutives** | 5 s de présence |
| Passant | une personne vue sur une seule observation : étiquetée « passant », ne remet pas l'horloge à zéro | — |
| Horloge d'absence | part de la **dernière observation « propriétaire présent »**, même antérieure à la qualification d'immobilité ; à défaut, du début de l'immobilité | — |
| Persistance | à chaque observation, la découpe de l'ancre doit rester plus proche de celle du début d'immobilité que de l'image « avant » | mesure à fixer sur développement [E] |
| **Éligibilité** | 60 s depuis la dernière présence, objet persistant, au moins 8 observations « absent » sur les 12, pas plus de 15 s d'« inconnu » de suite | sinon la pièce attend, étiquetée « propriétaire inconnu » |
| Retour du propriétaire | remet l'horloge à zéro | — |
| Retrait | persistance perdue : pièce close « retiré » | — |
| Déplacement | nouvelle pièce, nouvelle horloge | — |
| Objet entouré | présence continue pendant 5 minutes : pièce close « entouré, non évalué », comptée | — |
| Pièces actives | 4 par caméra au plus ; au-delà, la plus récente attend | [E] |

**Limite assumée.** Dans une foule, quelqu'un est presque toujours à côté : la pièce finit « entouré, non évalué ». La branche objet ne couvre pas un sac abandonné au milieu d'un public dense.

### 7.3 Le plafond de 12 questions par heure

- **Une pièce donne une question, à l'éligibilité.** Une seule reprise en cas d'échec technique.
- **Compteur glissant de 3 600 s par caméra, persistant au redémarrage.** Il compte les questions objet posées, une par pièce. Chaque débit expire exactement 3 600 s après.
- La 12e question part. La 13e attend : la pièce reste éligible, marquée « non envoyée », et part dès qu'un débit expire, si l'objet persiste. Le retard est compté. **Un vrai abandon retardé au-delà du délai compte comme un raté.**
- Si V3 ou R1 envoie déjà la fenêtre, elle part de toute façon. Le compteur décide seulement si la clause objet y figure. On enregistre pour chaque question si la fenêtre était supplémentaire.
- Sont comptés séparément : questions, fenêtres payantes supplémentaires, objets uniques, doublons, questions retardées.
- **12 est une hypothèse de capacité [E].** Elle se choisit hors ligne, sur les mêmes candidats ordonnés, en comparant 6, 12, 24 et sans plafond : objets rattrapés, relectures par heure, délai.
- Coût du plafond plein, si chaque question demande une fenêtre supplémentaire : 0,022 $/h en 2026, 0,045 $/h en 2027 [C].

### 7.4 Validation sur séquences longues

1. **Vérité.** Sur les 20 minutes de G299 et de G341, Roy et Julian annotent pour chaque dépôt : dépôt, départ du propriétaire, retour, reprise, fin d'observation. Les 145 dépôts annotés et les 91 « sans reprise à 30 s » de R2_STILL.md **ne sont pas 91 abandons à 60 s** : le propriétaire et la durée sont vérifiés à la main.
2. **Réserve.** Avant tout réglage, une caméra entière est mise de côté : G341 pour le réglage, G299 en réserve, ou l'inverse, choisi avant de regarder.
3. **Hasard.** Le rappel est comparé à la vérité décalée de 5 à 12 minutes, comme pour R2.
4. **Si aucun abandon de 60 s exploitable n'existe** dans ces séquences : filmer des scénarios consentis et continus. Avant le dépôt jusqu'à plus de 60 s après ; retrait ; retour à 59 s ; passant ; plusieurs sacs ; plus une heure banale avec mobilier et ombres.
5. **CAVIAR** ne sert qu'aux faux départs de minuterie, aux objets minuscules et aux reprises. Un clip n'est jamais prolongé en gelant sa dernière image.

Trois acceptations séparées :

| Acceptation | Preuve |
|---|---|
| L'automate aux limites | tests synthétiques : 59 s et 60 s ; retour à 59 s ; passant ; inconnu de 15 s et de 20 s ; 12e et 13e question ; expiration à 3 600 s ; redémarrage |
| La lisibilité de l'avant / après | deux lecteurs, sans connaître l'étiquette, voient l'objet apparu sur la ligne du zoom |
| L'incident affiché | sur les séquences longues : rappel par objet, fausses notifications par heure, délai depuis l'éligibilité |

**Un test synthétique réussi ne valide que l'automate.** Si les positifs longs manquent le 6 décembre, on annonce la règle testée et la validation ouverte.

## 8. Coûts et rentabilité

### 8.1 Coût d'un appel [M]

Moyenne des 28 appels (`gemini-3.6-flash`, réflexion `LOW`, sortie plafonnée à 1 024 jetons, questions v1 et v2) :

| Poste | Jetons | Part du coût |
|---|---:|---:|
| Entrée (image : 1 120 par convention du fournisseur ; texte : 58 au lot 1, 106 à 124 au lot 2) | 1 220 | 49 % |
| Réflexion | 216 | 44 % |
| Réponse visible | 35 | 7 % |

- **0,00185 $ par appel en 2026** (0,75 $ et 3,75 $ par million de jetons) ; **0,00371 $ dès janvier 2027**.
- Délai de réponse : 4,0 s en moyenne au lot 1 ; de 2,7 à 8,1 s au lot 2.

### 8.2 Appels par caméra-heure [S]

Sous-ensemble des fenêtres V3, avant les fenêtres réclamées par les seules règles. Opérateur : 1,5625 $ par caméra-heure (25 $/h sur 16 écrans, une hypothèse d'organisation).

| Caméra | Appels/h | 2026 ($/h) | Part | 2027 ($/h) | Part |
|---|---:|---:|---:|---:|---:|
| G509 (calme) | 63 | 0,117 | 7 % | 0,234 | 15 % |
| G301 (calme) | 57 | 0,106 | 7 % | 0,211 | 14 % |
| G299 (gymnase) | 336 | 0,623 | 40 % | **1,246** | **80 %** |
| G341 (chargée) | 357 | 0,662 | 42 % | **1,324** | **85 %** |

Aucun filtre de mouvement ne réduit ce volume sur caméra chargée : un filtre parfait envoie encore 76 à 91 % des fenêtres, à rappel égal des activités annotées (MEVA_CEILING.md).

### 8.3 Le seuil est un nombre de relectures par heure

**Coût par caméra-heure = toutes les tentatives d'appel + calcul local + 25 $ × secondes humaines / 3 600.**

Les secondes humaines comptent tout ce que l'opérateur relit : vraies alertes, fausses alertes, incidents liés après acquittement, pannes. Une relecture de 20 s [E] coûte 0,139 $.

Relectures par heure que la marge sous l'opérateur peut payer, à 20 s chacune [C] :

| Caméra | 2026 | 2027 | 2027, en part des appels |
|---|---:|---:|---:|
| G509 | 10,4 | 9,6 | 15 % |
| G301 | 10,5 | 9,7 | 17 % |
| G299 | 6,8 | **2,28** (45,5 s/h) | **0,68 %** |
| G341 | 6,5 | **1,71** (34,3 s/h) | **0,48 %** |

- **À 40 s la relecture, toutes ces capacités sont divisées par deux.**
- **Les vraies alertes se paient d'abord** ; seul le reste est disponible pour les fausses.
- Le plafond objet plein (0,045 $/h) ramène G341 à 1,39 relecture par heure en 2027 [C].
- Ne sont pas chiffrés : le calcul local, le stockage, les reprises, la question v3 plus longue.
- **Sur caméra chargée en 2027, Gemini doit donc se tromper moins d'une fois sur 150 à 210 fenêtres**, avant tout vrai incident. Rien ne le montre aujourd'hui : au gymnase, 2 planches sur 5 ont reçu un verdict positif.
- Sur caméra calme, la marge paie environ 10 relectures par heure : la revendication « moins cher que l'opérateur » y est plausible, pas établie.

Le temps de relecture réel sera mesuré avec l'écran (étape 4), puis le bilan refait sur 16 flux simultanés.

## 9. Résultats Gemini des deux lots [M]

28 appels, 27 planches distinctes, choisies à la main et non indépendantes. **Ce sont des cas, pas des taux.**
Le JSON du lot 1 est daté du 1er décembre ; le journal l'a consigné le 2.

| Type | Lot 1 (v1) | Lot 2 (v2), brut | Lot 2, planches valides | Les deux, brut |
|---|---:|---:|---:|---:|
| Intrusion | 5 sur 6 | 3 sur 3 | 3 sur 3 | **8 sur 9** |
| Candidat sans rien à signaler | 4 sur 4 | 4 sur 5 | 4 sur 4 | **8 sur 9** |
| Chute (CAVIAR) | — | 3 sur 4 | 3 sur 4 | **3 sur 4** |
| Objet abandonné (CAVIAR) | — | 1 sur 5 | 1 sur 1 | **1 sur 5** |
| Bagarre (CAVIAR) | — | 0 sur 1 | aucune | **0 sur 1** |
| **Total** | **9 sur 10** | **11 sur 18** | **11 sur 12** | **20 sur 28** |

- **Le score du système est le score brut.** Le 11 sur 12 est conditionnel : 6 planches ont été écartées *après* observation (4 mauvaises planches : S13, S14, S17, S18 ; 2 attentes discutables : S04, S15). La planche fait partie du système.
- Chutes : 3 sur 4 sur des planches centrées à la main, après la chute, avec la question R2. S12 admettait aussi FIGHT et a obtenu PERSON_DOWN.
- Gymnase : 3 NOTHING sur 5 (voir section 1).
- **Un seul appel sur 28 utilisait la question des fenêtres ordinaires** : S18, la bagarre, ratée.
- Par les règles seules, 0 des 14 événements CAVIAR atteint Gemini ; V3 ouvre une fenêtre dont la **fin** tombe entre t − 10 s et t + 60 s pour les 14. Cette fenêtre peut précéder l'acte : ce compte n'établit aucun rappel d'alerte.

## 10. Les sept classes d'événements

**Règle commune à tous les tests.** Partir de la vidéo continue ; aboutir à un incident de la bonne classe, sur le bon acteur, affiché dans le délai (section 6). Attribuer chaque perte à un étage : porte V3, cadrage, Gemini, fusion, affichage. Rapporter le nombre de cas, les ratés, les fausses notifications par heure. Les clips enrichis servent au rappel ; des heures ordinaires servent aux fausses alertes.

| Classe | Couverture en version 1 | Preuve actuelle | Protocole de test |
|---|---|---|---|
| **Intrusion** | R1, pré-alerte, étiquette | 8 sur 9 sur cas choisis ; G509 en zone de démo | Zone et horaire dessinés et figés avant lecture. Annoter entrées, passages en bordure, véhicule seul, plusieurs personnes. Comparer avec et sans détecteur ; délai de 15 s ; ratés du détecteur par hauteur de personne |
| **Chute** | fenêtre ordinaire ou candidat personne → PERSON_DOWN | 3 sur 4, planches centrées à la main | Lot 3 sur les 4 clips complets, puis CHAD par groupe multivue. Séparer chute visible, personne découverte au sol, relevé rapide. Faux positifs sur sport, accroupissement, sommeil |
| **Personne immobile** | **n'alerte pas** : R2 ne produit que des candidats ; seule la personne au sol ouvre un incident | 104 personnes arrêtées gardées sur 108 *atteintes par R2* ; assis reconnu 13 fois sur 67 | Julian distingue attente normale, immobilité à vérifier, sommeil, personne au sol. Si l'immobilité debout doit alerter, il faut d'abord une politique, un délai et un verdict dédiés |
| **Objet abandonné** | automate et candidat objet (section 7) | 1 sur 5 sur planches de dépôt | Section 7.4 |
| **Bagarre** | fenêtre ordinaire → FIGHT ; la base commune le demande aussi en zone interdite | 0 sur 1, mal cadré | CHAD, ci-dessous |
| **Incendie, fumée** | **non couvert** : aucune règle, aucun verdict | aucune mesure | Roy réserve des vidéos de caméra fixe d'incendies documentés, avec négatifs (vapeur, brouillard, reflets, phares). Julian marque première fumée et première flamme. Aucune extension du schéma avant ces données. Aucun feu à provoquer |
| **Rôdeur** | **non couvert** : pas de suivi d'individu | aucune mesure | Capture consentie longue en zone définie : même personne qui reste, sort et revient, traverse ; passants qui se relaient. Durée et politique de retour figées avant. Demande un suivi local, hors version 1 |

**Bagarres sur CHAD.**
1. Roy et Julian remplissent les 134 lignes dans l'ordre figé ; les 8 clips normaux sont gardés.
2. Une **extension figée** du plan est écrite pour la bagarre avant toute mesure, sans réécrire `chad_eval_plan.json` : début, fin, deux acteurs, vue, occultation, contact visible, chute éventuelle, cas indécidable. Seconde lecture à l'aveugle sur 20 % au moins.
3. Développement et test sont séparés **par action physique** : les 4 vues simultanées restent ensemble.
4. Sur développement seulement : comparer la planche actuelle à une variante qui garde les deux protagonistes, avec des instants rapprochés autour du mouvement. Changement de planche et changement de question sont évalués séparément.
5. Variante, empreintes et attendus figés avant le lot. **Christian seul autorise l'envoi d'images CHAD** et tape `send`. Sans accord : étude locale de visibilité, avec réponses simulées marquées comme telles.
6. Mesures : rappel par événement, cas jamais envoyés compris ; délai ; faux incidents par heure ordinaire ; confusion FIGHT / PERSON_DOWN.

**Nuit et conditions difficiles.** Les 44 fichiers MEVA locaux commencent à 10 h, 11 h, 15 h ou 16 h. Sur CHAD, 426 images échantillonnées ont une moyenne grise entre 114 et 143 sur 255 : aucune n'est sombre [M, critique §6]. **La nuit et l'infrarouge ne sont donc une strate attestée d'aucun des deux jeux locaux.** Roy inventorie jour, crépuscule, nuit éclairée, nuit faible, infrarouge, indéterminé. Toute strate vide est écrite telle quelle.

## 11. Lot 3 : ce qu'il mesure, ce qu'il ne peut pas établir

### 11.1 Préparation, avant toute dépense

- **Manifeste à blanc**, par la vraie chaîne et la question v3, réflexion `LOW` : 20 minutes de G509 (zone de démo, détecteur activé sur R1), 20 minutes de G299, les 4 clips de chute CAVIAR en entier. Soit 21 + 112 fenêtres V3, plus les fenêtres réclamées par les seules règles, plus les fenêtres des clips : **environ 160 appels**.
- Sans le sélecteur historique limité à 10 appels.
- **Figés et commités avant l'envoi** (`gemini_third_batch_plan.json`) : identifiants, empreintes SHA-256 des planches, empreinte du code, paramètres, version de R2, zones, et les attendus ci-dessous.
- Les clés de vérité et les noms de fichiers révélateurs restent en local.
- **Enveloppe :** 0,297 $ au coût moyen ; **0,93 $** avec la formule prudente du lot 2 [C]. Le plafond exact est recalculé sur le manifeste réel et affiché avant `send`. Aucune reprise implicite.
- Christian décide explicitement de l'envoi de ces planches MEVA et CAVIAR, pour ce lot.

### 11.2 Réponses attendues à figer

**A. Chutes** (clips déjà vus : ce n'est pas un test neuf).

| Clip | Événement attendu | T0 |
|---|---|---|
| Rest_FallOnFloor | PERSON_DOWN | 26,44 s |
| Rest_SlumpOnFloor | PERSON_DOWN | 26,08 s |
| Rest_WiggleOnFloor | PERSON_DOWN | 27,76 s |
| Fight_OneManDown | PERSON_DOWN | 13,72 s |
| Fight_OneManDown | FIGHT, **événement distinct** : il ne vaut pas chute retrouvée | 7,68 s |

- **Critère 3 sur 4 :** un incident « personne au sol », sur le bon acteur, **affiché** après T0 et moins de 60 s après, par le rejeu causal, sans zoom manuel et sans annonce de la classe.
- Ne satisfont pas le critère : une fenêtre proche, un constat d'une autre classe, une planche illustrée après coup.
- Pour chaque clip : la perte éventuelle et son étage, le délai.

**B. G509, strate calme.** Pré-alerte à 190 s, inchangée ; étiquette « confirmé » ajoutée ensuite ; les deux contrôlées séparément. Les 20 minutes sont annotées avant l'envoi.

**C. G299, strate chargée.** Julian annote les 20 minutes complètes avant l'envoi : sport, spectateurs, sacs accompagnés, tout incident réel. **Aucun NOTHING imposé par défaut à toutes les fenêtres.** Les cas ambigus et les réponses alternatives admises sont écrits d'avance.

### 11.3 Ce qui est rapporté

- Sur le temps réellement enregistré, par strate : incidents faux, vrais, douteux ; notifications ; secondes de relecture.
- Constats positifs par fenêtre, séparément pour fenêtre ordinaire seule, candidat personne, collisions de règles.
- Jetons, coût par appel et délai de réponse, par caméra.
- L'heure obtenue en multipliant par 3 est une extrapolation, et dite telle.

### 11.4 Portée

**Le lot 3 peut établir :**
- que la question v3 et le schéma à plusieurs constats donnent des sorties valides ;
- si une chute passe par le vrai chemin, de la vidéo à l'affichage ;
- le coût par appel et le délai sur de vraies fenêtres ordinaires, gymnase compris ;
- **une réfutation de la rentabilité sur caméra chargée.** Une seule fausse notification en 20 minutes sur G299 vaut 3 par heure, au-dessus des 2,28 payables.

**Le lot 3 ne peut pas établir :**
- **la rentabilité sur caméra chargée.** Avec zéro fausse notification en 20 minutes, la borne supérieure unilatérale à 95 % est de **8,99 par heure** [C]. Pour descendre sous la marge avec zéro faux, il faut plus de 1,32 h sur G299 et plus de 1,75 h sur G341, hors vrais incidents ;
- un taux de rappel : 4 chutes déjà vues, un site joué en 384×288 ;
- quoi que ce soit sur les bagarres, les objets, la nuit, ni sur un autre site.

**Décision figée d'avance :**

| Résultat sur G299 | Conclusion |
|---|---|
| Coût total observé (appels + relectures) au-dessus de 1,5625 $/h au tarif 2027 | la revendication économique sur caméra chargée est retirée |
| Zéro ou peu de faux, borne trop large | **indéterminé**, y compris avec zéro faux ; aucune revendication « moins cher » sur caméra chargée |
| Moins de 3 chutes sur 4 | la démo se replie (section 13) |

Pour conclure sur la rentabilité, il faudra plusieurs heures indépendantes, sur plusieurs caméras et charges.

## 12. Essai de la réflexion MINIMAL

**Constat [M].** La réflexion fait 216 des 251 jetons de sortie (86 %) et 44 % du coût. Elle va de 59 à 707 jetons ; 24 valeurs sur 28 sont entre 59 et 404, 2 champs sont absents (S02, S07), puis 437 (S10) et 707 (S15).

**Niveau.** La documentation de Google pour `gemini-3.6-flash` donne `minimal`, `low`, `medium`, `high`, avec `medium` par défaut (critique §8, consultée le 2 décembre). Le niveau le plus bas est **MINIMAL** ; il ne garantit pas zéro jeton. L'adaptateur fixe aujourd'hui `LOW`.

**Gain maximal [C].** Sans aucune réflexion : 0,00104 $ par appel en 2026, 0,00209 $ en 2027. G341 passerait de 1,324 à 0,75 $/h, G299 de 1,246 à 0,70 $/h. C'est une soustraction comptable : elle ne prédit ni les jetons ni les décisions sous MINIMAL.

**Le témoin corrigé.** Le plan de `113ab57` comparait un nouveau passage `LOW` à l'ancien. Or les 9 planches propres au lot 1 n'ont pas d'ancien `LOW` avec la question v2, et la question déployée est maintenant la v3 : aucune réponse archivée des lots 1 et 2 ne peut servir de témoin.

**Protocole retenu : des triplets LOW / LOW / MINIMAL, sur la question déployée.**
1. **27 planches tirées du manifeste du lot 3**, par une règle figée avant de voir ses réponses : toutes les fenêtres à événement attendu (chutes, bagarre, intrusion), complétées par tirage au sort à graine fixe parmi les fenêtres ordinaires de G299 et de G509.
2. Premier `LOW` : la réponse archivée du lot 3, empreinte de planche vérifiée. Deux nouveaux appels par planche : un second `LOW` et un `MINIMAL`. **54 appels.**
3. Version du modèle, JPEG, question, schéma, température et plafond de sortie identiques et enregistrés. Ordre des deux bras tiré au sort pour chaque planche. Jugement à l'aveugle du bras.
4. **Le bruit de référence est le désaccord LOW / LOW.** L'effet de MINIMAL est le désaccord MINIMAL / LOW, comparé à ce bruit.
5. Critères, par planche et par classe, pas en moyenne :
   - aucun constat critique juste dans les deux `LOW` ne disparaît en `MINIMAL` ;
   - pas plus de désaccords MINIMAL / LOW que LOW / LOW ;
   - pas plus de constats positifs sur les fenêtres ordinaires ;
   - 100 % de sorties valides ;
   - les discordances qui se compensent dans le score sont listées une à une.
6. **Coût :** 0,078 $ si `MINIMAL` ne réfléchit pas du tout, 0,100 $ s'il consomme comme `LOW` [C]. Le maximum est recalculé avant l'envoi.

**Portée.** Un échec suffit à écarter MINIMAL. Un succès ne prouve pas l'équivalence : avec *n* positifs justes en `LOW` pour la classe et la route déployées, et aucune perte, la borne à 95 % est 1 − 0,05^(1/n), soit **25,9 % pour 10 positifs**, 13,9 % pour 20.
Un succès autorise seulement un essai de MINIMAL sur les fenêtres ordinaires, `LOW` restant sur les candidats de règle. La foule, les bagarres et la nuit restent à démontrer.

**Le lot 3 se fait en `LOW`.** Cet essai est le premier travail qui glisse si le calendrier se tend.

## 13. Calendrier jusqu'au 11 décembre

Règles pour toutes les étapes : V3 figé ; `i1_check.py` et la suite complète verts ; un commit par étape, avec JOURNAL.md ; plan figé avant mesure ; aucun appel payant sans que Christian tape `send`.

### 13.1 Les six étapes indispensables

| # | Étape | Responsables | Critère d'acceptation | Date limite |
|---|---|---|---|---|
| 1 | **Chemin hybride** : union par fenêtre, clé d'appel, zooms Z1–Z3, question v3 et schéma à constats, matrice 4.4, fusion de la section 5, horodatages de la section 6, échecs et mode dégradé | Opus ; Chris pour la perception, Joshua pour le contrat du registre | À blanc, faux client : 21 fenêtres V3 sur G509 et 112 sur G299, fenêtres hors V3 comptées en plus, jamais deux appels pour une clé, y compris après redémarrage. Pré-alerte de G509 à 190 s, avant toute réponse, intacte après une réponse vide, tardive ou invalide. Tests 5.5. Intrusion et chute dans la même fenêtre : une étiquette et un incident. Deux rejeux identiques | **ven. 4 déc.** |
| 4 | **Écran opérateur minimal** : file, fiche (classe, ancre, planche, étiquette), acquittement, horloges | Joshua | Pré-alerte, mise à jour et acquittement sont trois événements distincts à l'écran. Rien ne clôt seul. `t_affichage`, `t_ouverture_fiche`, `t_acquittement` exportables | **sam. 5 déc.** |
| 2 | **Branche objet** : automate 7.2, image « avant » sur la ligne du zoom, compteur 7.3, validation 7.4 | Chris avec Opus ; Roy fournit les séquences longues ; Julian fige critères et contre-exemples | Les trois acceptations de 7.4. Comparaison des plafonds 6, 12, 24 et sans plafond. Si les positifs longs manquent : règle testée, validation déclarée ouverte | **dim. 6 déc.** |
| 3 | **Lot 3** : manifeste, attendus figés, envoi, analyse | Julian signe les attendus ; Chris vérifie les planches ; Christian vérifie le coût, autorise et tape `send` | Manifeste et plan commités avant l'envoi. Résultats A, B et C de la section 11, erreurs comprises. Décision de 11.4 appliquée telle qu'écrite | manifeste figé **sam. 5 déc.** ; envoi et analyse **lun. 7 déc.** |
| 5 | **Répétition de bout en bout**, au point d'équipe | Joshua intègre ; Julian chronomètre ; toute l'équipe | Deux rejeux des **mêmes réponses archivées** donnent les mêmes incidents. Délai `t_evenement` → `t_affichage` mesuré, pour la pré-alerte et pour une alerte venue de Gemini ; latence du fournisseur rapportée à part | **mer. 9 déc.** |
| 6 | **Vidéo de 5 minutes et rendu** | Toute l'équipe ; Joshua assemble ; Ziyi vérifie les chiffres, Roy les données, Julian les affirmations, Christian les résultats du modèle | Code identifié par son commit. Toute l'équipe apparaît. Chaque résultat est dit mesuré, simulé ou archivé. Les classes non couvertes sont nommées | **ven. 11 déc.** |

L'écran (étape 4) avance en parallèle de l'étape 1 dès que le contrat du registre est figé ; c'est pourquoi sa date précède celle de l'étape 2.

### 13.2 Travaux parallèles, hors chemin critique

| Travail | Responsables | Résultat attendu | Date |
|---|---|---|---|
| Vérités : 134 lignes CHAD, séquences longues d'objets, annotation de G299 et de G509 pour le lot 3 | Roy répartit, Julian arbitre | feuilles remplies, vues groupées, échantillon relu deux fois | 4 déc. ; G299 et G509 le 5 |
| Validation des priorités, délais et zones | Julian | signées, ou marquées provisoires | 4 déc. |
| Bagarres sur CHAD, inventaire nuit, réserves incendie et rôdeur | Roy, Julian, Chris ; Christian pour l'envoi | protocole figé ; par classe : effectif, résultat, ou raison précise de non-évaluation | 8 déc. |
| Bilan économique avec les secondes de relecture mesurées | Ziyi, avec Roy et Joshua | tableau par caméra et par année ; aucune revendication sur une strate indéterminée | 8 déc. |
| Essai MINIMAL (section 12) | Christian | triplets analysés, ou protocole prêt | 10 déc., **si le temps le permet** |

### 13.3 Démo et repli

**Démo visée :** intrusion sur G509, une chute CAVIAR par le vrai chemin, un objet abandonné sur séquence longue, la file opérateur.

**Démo de repli : l'intrusion de G509 seule.** La chaîne la produit déjà aujourd'hui (`arch_chain.py --demo-zone --cameras G509 --r1-confirm`) : entrée à 180 s, pré-alerte à 190 s, sans aucun appel. L'étiquette vient d'une réponse archivée, présentée comme archivée. Zone de démonstration, non validée.

| Si, à la date limite… | Alors |
|---|---|
| l'étape 1 n'est pas acceptée le 4 | un jour de marge, pris sur l'essai MINIMAL ; le 6, repli sur l'intrusion G509 avec la chaîne actuelle et la question v2 |
| l'écran n'est pas prêt le 5 | la file est montrée en sortie texte horodatée ; les horloges restent exigées |
| la branche objet n'est pas validée le 6 | l'objet sort de la démo ; on montre l'automate sur ses tests et on dit « validation ouverte » |
| le lot 3 n'est pas envoyé le 7 | rejeu à blanc, marqué comme tel ; les résultats Gemini montrés sont ceux des lots 1 et 2, présentés comme tels |
| moins de 3 chutes sur 4 passent | la chute sort de la démo ; une planche du lot 2 peut être montrée comme résultat antérieur |
| G299 donne une fausse notification ou plus | la démo et le dossier économique se limitent aux caméras calmes, et le disent |
| la répétition du 9 échoue | repli sur l'intrusion G509 seule |

**Ordre des sacrifices si une dépendance glisse :** l'essai MINIMAL, puis Flash-Lite et les modèles locaux, puis les variantes de planche pour les bagarres. Ne se sacrifient pas : le rejeu causal, la file humaine, les attendus figés avant l'envoi, le compte des fausses notifications, la répétition.

**Ce qu'il sera légitime d'annoncer le 11 :** une démonstration instrumentée, ses délais mesurés, son coût par appel, et la liste de ce qui n'est pas établi. Pas une couverture opérationnelle des sept classes.

## 14. Limites et questions ouvertes

| Limite ou question | État | Ce qui la tranche |
|---|---|---|
| Fausses notifications sur caméra chargée | jamais mesurées ; 2 verdicts positifs sur 5 planches du gymnase | lot 3 pour une réfutation ; plusieurs heures pour une confirmation |
| Question v3 et réponse à plusieurs constats | jamais envoyées | lot 3 |
| Chute par le vrai chemin | non mesurée | lot 3, puis CHAD |
| Objet abandonné | 1 sur 5 ; automate non construit ; aveugle dans une foule | étape 2 |
| Bagarre | 0 sur 1 | CHAD, avec accord d'envoi |
| Incendie, rôdeur, immobilité debout | non couverts | une extension du produit, après données et politique |
| Nuit, infrarouge | aucune strate locale | inventaire de Roy, puis collecte |
| Délai de bout en bout | non mesuré | étape 5 |
| Temps de relecture réel | 20 s supposées | écran de l'étape 4 |
| Petites personnes (moins de 52 px) | non mesuré | vérité terrain sur caméras chargées de test |
| Fenêtres que V3 ferme | 38 événements perdus sur 2 019 à l'ancien critère | contrôle humain d'un échantillon de fenêtres fermées |
| Zones, délais, charge acceptable | proposés, non signés | Julian, avec une personne du métier |
| Valeurs marquées [E] : 15 s, 20 s, 120 s, cadence de 5 s, 4 pièces, plafond de 12 | choisies ici | réglage sur caméras de développement, puis gel |
| Limites de débit du fournisseur à 16 caméras | non vérifiées | documentation et essai |
