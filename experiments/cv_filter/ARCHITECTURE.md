# Architecture, version 1 : chemin hybride (V3, règles locales, planche, Gemini)

Date : 2 décembre 2026, sixième rédaction : rappel tiré au plus 60 incidents par classe pour les bagarres et les personnes au sol (décision de Christian), plafond de 12 $, seuils de décision attendus. Cinquième rédaction : `970fdb3`.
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
7. **Le lot 3 devient un pilote technique** sur des données déjà contaminées : on y corrige les bugs, on n'y règle rien, et ses résultats ne prouvent rien (section 11).
8. **La preuve vient d'une évaluation générale** : système figé (`v1-gel`), données neuves de plusieurs sources, vérité écrite à l'aveugle par Julian, critères de réussite et d'échec écrits d'avance, échecs rapportés comme les réussites (section 15).
9. **La question v3 a été envoyée 5 fois** (test de fumée : 5 sur 5 justes et conformes, 8,4 s de délai moyen). Ces 5 cas sont contaminés : ils ne comptent pas comme preuve.
10. **Incendie et rôdeur ne sont pas couverts par la version 1** ; l'immobilité debout n'alerte pas. Leur protocole de test est écrit, pas leur couverture (section 10).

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
| Lot 3 : attendus figés avant l'envoi, deux expériences, portée limitée | Accepté, puis dépassé : le lot 3 est devenu un pilote technique (section 11) et la mesure se fait dans l'évaluation générale (section 15) |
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
| R1 | pré-alerte ; confirmation par le détecteur en option | construit ; ancre par zone (étape 1) |
| Aiguillage R2 et automate objet | candidats personne et objet | construit (étape 2, `objects.py`) ; **validation ouverte, contrôle de lumière à ajouter (étape 2 bis)** |
| E4 Planche | un JPEG 1440×1080 : jusqu'à 3 zooms et la vue d'ensemble, à 3 instants ; une fenêtre de pré-tampon peut n'avoir aucun zoom | construit, avec les noms Z1–Z3 et l'image « avant » |
| E5 Gemini | liste de constats | construit (`hybrid.py`) ; question v3 envoyée 5 fois (test de fumée) |
| E6 Registre | incidents, étiquettes, horodatages, réponses, états | construit (ALERT_FORMAT.md, version 3) |
| E7 File opérateur | fiches, acquittement, fermeture, horloges | **non construit** (étape 4) |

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
- **Cette question a été envoyée 5 fois** (test de fumée du 2 décembre : 5 réponses justes et conformes au schéma, sur des cas choisis et contaminés). Les 28 appels des lots 1 et 2 utilisaient v1 ou v2, avec un seul verdict ; un seul utilisait la question des fenêtres ordinaires.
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
| **Contrôle de lumière** (étape 2 bis, fait) | à l'éligibilité, avant toute question : l'image « avant » et l'image courante sont comparées sur une copie grise de toute l'image (192 px de large). La pièce est close « changement de lumière », sans question, si le changement est **diffus** (moins de 10 % des pixels changés le sont de plus de 25 niveaux), **non localisé** (part de pixels fortement changés dans l'ancre moins de 2 fois celle de ses voisines) ou **sans contour** (moins de 12 pixels de bord franc dans l'image de différence) | seuils [E] réglés sur les seules caméras de développement et sur des scènes synthétiques (`object_light_check.json`) |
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
| **Chute** | fenêtre ordinaire ou candidat personne → PERSON_DOWN | 3 sur 4, planches centrées à la main | Évaluation générale (section 15) : CHAD par groupe multivue, Le2i, scène filmée ; les 4 clips CAVIAR ne servent plus qu'au pilote. Séparer chute visible, personne découverte au sol, relevé rapide. Faux positifs sur sport, accroupissement, sommeil |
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

## 11. Lot 3 : le pilote

**Le lot 3 n'est plus une mesure : c'est un test pilote.** Il tourne sur des données déjà contaminées (section 15.1). Son seul but est de faire tourner la chaîne réelle avec Gemini à grande échelle et de trouver les problèmes techniques. **Ses résultats ne comptent pas comme preuve de généralité**, quels qu'ils soient.

### 11.1 Ce qui est envoyé

- 20 minutes de G509 (zone de démo, détecteur activé sur R1), 20 minutes de G299, les 4 clips de chute CAVIAR en entier ; question v3, réflexion `LOW`, branche objet active.
- Environ 160 appels : **0,33 $ au coût moyen mesuré avec la question v3 (0,0021 $), 0,94 $ au maximum** (0,0059 $ par appel, sortie au plafond) [C].
- Le script (`gemini_pilot.py`) affiche la liste et le coût maximal, puis attend que Christian tape `send` (15.10). Christian décide explicitement de l'envoi de ces planches MEVA et CAVIAR pour ce lot.

### 11.2 Ce que le pilote vérifie

| Point technique | Critère de passage |
|---|---|
| Plantages | la chaîne et le rejeu vont au bout des trois sources sans exception |
| Schéma | 100 % des réponses valides au schéma de leur appel ; toute réponse rejetée est conservée et expliquée |
| Délais | distribution des délais de réponse (médiane, p95, p99, maximum) ; part des requêtes au-delà de 15 s |
| Journal des appels | relance après interruption : 0 appel répété, mêmes incidents |
| Fusion | aucune fusion en chaîne ; aucun incident dupliqué pour un même événement ; comptes de 5.4 produits |
| Horloges | chaque incident porte ses horodatages ; la pré-alerte de G509 précède toute réponse |
| Mode dégradé | fenêtres non jugées, périmées et reprises comptées ; cohérentes avec les délais mesurés |
| Coût | coût réel par appel et par caméra-heure, comparé à l'estimation |
| Planches | planches lisibles à l'œil sur un tirage de 20 ; ligne « avant » correcte quand elle existe |

**Rapportés à titre d'information seulement :** les constats de Gemini, les chutes retrouvées, les fausses notifications de G299. Ils servent à repérer des bugs, pas à juger le système.

### 11.3 Bug ou réglage : la règle du pilote

**Pendant et après le pilote, on corrige les bugs. On ne modifie ni la question, ni les seuils, ni les paramètres pour améliorer les résultats.**

| Bug : se corrige | Réglage de performance : interdit |
|---|---|
| Le programme plante, se bloque ou perd des données | Changer le texte de la question, d'une clause ou du schéma parce qu'une réponse déplaît |
| Le code ne fait pas ce qu'ARCHITECTURE.md décrit (fusion, matrice 4.4, horloge, plafond, journal) | Changer un seuil ou une durée : V3, R2, détecteur, 60 s, 120 s, plafond de 12, marges |
| Une réponse valide est rejetée, ou une réponse invalide acceptée | Changer le niveau de réflexion, le modèle ou la résolution d'image |
| Un appel est répété, ou une fenêtre envoyée deux fois | Changer le choix ou l'ordre des zooms, la composition de la planche |
| Un horodatage est faux ou absent | Ajouter une règle, un filtre ou une exception pour un cas vu au pilote |
| Une planche est illisible par erreur de code (mauvaise image, mauvais instant) | Retirer une caméra, une classe ou des fenêtres parce qu'elles échouent |

- **Test en cas de doute :** si la correction change ce que le système décide sur une entrée où le code suivait déjà ARCHITECTURE.md, c'est un réglage.
- Chaque correction du pilote est un commit qui dit quel comportement décrit n'était pas respecté.
- **Un seul paramètre peut changer, par une règle écrite d'avance, acceptée telle quelle par Christian le 2 décembre :** la limite de 15 s. Si plus de 5 % des réponses valides du pilote arrivent après 15 s, la limite devient le 99e centile mesuré, arrondi à la seconde supérieure et plafonné à 30 s ; sinon elle reste à 15 s. La péremption (20 s) et le seuil du mode dégradé (30 s) sont alors augmentés du même nombre de secondes. Motif : le test de fumée v3 a mesuré 8,4 s en moyenne et 14,8 s au maximum sur 5 appels.
- Tout autre défaut de performance vu au pilote est noté comme limite, et le système part tel quel à l'évaluation générale.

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

**Décision de Christian (2 décembre) : la réflexion MINIMAL passe en version 2.** Elle n'est ni au pilote, ni à l'évaluation générale.

**Conséquence du gel (15.3).** Le niveau de réflexion fait partie de ce qui est figé avant l'évaluation générale : celle-ci se fait en `LOW`. Passer à MINIMAL est un réglage de performance : il ne peut être décidé ni sur le pilote, ni sur les résultats de l'évaluation générale. S'il est essayé, c'est après, comme une version 2, et il se juge sur un autre jeu neuf. Le délai mesuré au test de fumée (8,4 s en moyenne, 14,8 s au maximum) se traite d'ici là par la seule règle écrite en 11.3 sur la limite de 15 s.

**Le tirage de planches décrit plus haut** (27 planches « du manifeste du lot 3 ») reste valable pour mesurer le bruit LOW / LOW et l'effet de MINIMAL sur des données de mise au point ; il ne prouve rien sur des données neuves.

## 13. Calendrier jusqu'au 11 décembre

Règles pour toutes les étapes : V3 figé ; `i1_check.py` et la suite complète verts ; un commit par étape, avec JOURNAL.md ; plan figé avant mesure ; aucun appel payant sans que Christian tape `send`.

### 13.1 Les étapes, dans l'ordre

| # | Étape | Responsables | Critère d'acceptation | Date limite |
|---|---|---|---|---|
| 1 | ~~Chemin hybride~~ | Opus | **fait à blanc** (`hybrid_dry_run.json`) | fait le 2 déc. |
| 2 | ~~Branche objet~~ | Opus | **automate fait et testé ; validation ouverte** : aucun abandon réel sur MEVA (`object_branch_validation.json`) | fait le 2 déc. |
| 2 bis | ~~Contrôle de lumière de la branche objet~~ | Opus | **fait** : sur G509, 0 question objet au lieu de 3 ; la boîte synthétique, un sac de 4×4 pixels et un sac sombre restent des objets ; tests | fait le 2 déc. |
| P0 | **Scripts du pilote et de l'évaluation générale, et scoreur** (15.6, 15.10) | Opus | Essai à blanc avec faux client sur les données du pilote ; le scoreur redonne les valeurs attendues sur un jeu jouet de 6 incidents | **ven. 4 déc.** |
| D | **Données neuves** : téléchargements dans l'ordre de 15.9 (Le2i d'abord, à la main), tournage, zones MEVA dessinées à l'aveugle, étiquetage à l'aveugle (15.4, 15.5) ; l'étiquetage donne les temps de la découpe | Roy (données, tournage) ; Julian (vérité) | Par source : fichiers en local avec empreintes ; feuille d'étiquetage remplie sans voir le système ; empreinte de la feuille commitée | téléchargements **jeu. 3** ; tournage **ven. 4** ; étiquetage **lun. 7 à 17 h** |
| 4 | **Écran opérateur minimal**, au contrat ALERT_FORMAT.md | Joshua | Pré-alerte, mise à jour, acquittement et fermeture distincts ; horloges exportables | **sam. 5 déc.** |
| 3 | **Pilote (lot 3)** : manifeste figé, envoi, corrections de bugs seulement (section 11) | Chris vérifie les planches ; Christian tape `send` ; Opus corrige | Les critères de 11.2 ; chaque correction justifiée comme bug (11.3) | manifeste **sam. 5** ; envoi **lun. 7 matin** |
| G | **Gel** (15.3) | Opus ; Christian vérifie | Un commit étiqueté `v1-gel` : code, question, schéma, paramètres, zones, scoreur, critères de 15.7, manifestes et empreintes des feuilles de vérité, **sélection sous 7 $ (`general_eval_selection.json`, 15.8)** ; arbre propre | **lun. 7 au soir** |
| E | **Évaluation générale réduite** (15.4 bis) : calcul local lundi soir, envoi mardi matin, mesures mardi après-midi | Opus lance le calcul local ; Christian tape `send` ; Julian et Ziyi lisent les résultats | Le script refuse de partir si le code diffère de `v1-gel` ou si le coût garanti dépasse le plafond ; tableaux de 15.6 avec intervalles ; verdicts de 15.7 appliqués tels qu'écrits | calcul **lun. 7 soir** ; envoi **mar. 8, 9 h** ; résultats **mar. 8 au soir** |
| 5 | **Répétition de bout en bout**, au point d'équipe | Joshua intègre ; Julian chronomètre | Deux rejeux des mêmes réponses archivées donnent les mêmes incidents ; délai mesuré jusqu'à l'affichage | **mer. 9 déc.** |
| 6 | **Vidéo de 5 minutes et rendu** | Toute l'équipe | Les phrases de 15.7, selon les verdicts ; échecs dits au même titre que les réussites | **ven. 11 déc.** |

### 13.2 Si une source n'est pas prête au gel

**Règle : l'évaluation part le mardi 8 sur les sources prêtes. Une source en retard n'arrête rien et ne change rien au système.**

| Source en retard | Ce qu'on fait |
|---|---|
| CHAD non étiqueté, ou accord d'envoi absent | CHAD sort de l'envoi du 8. Les bagarres et les chutes reposent sur UCF-Crime, Le2i et les scènes filmées ; si ces sources manquent aussi, la classe est déclarée « non évaluée » |
| UCF-Crime non téléchargé (extraction vidéo par vidéo, vérifiée possible) | les bagarres reposent sur CHAD ; la base normale perd ses 30 min UCF |
| Le2i non téléchargé (archive unique de 8,95 Go, contrôle anti-robot : à télécharger à la main) | les chutes reposent sur CHAD et la scène filmée |
| PETS 2006 injoignable | ABODA à sa place ; à défaut, les objets reposent sur les seules scènes filmées |
| Tournage impossible le 4 | tournage le 5 ou le 6, étiquetage le 7 ; à défaut, objet abandonné « non évalué sur données neuves » |
| Caméras MEVA neuves non téléchargées (4 caméras, 2,16 Go) | les caméras de test locales suffisent pour les fausses alertes et le coût, avec leur réserve (15.1) |
| Étiquetage en retard | une source sans feuille remplie et empreinte commitée avant l'envoi n'est pas envoyée |

- **Une source en retard peut être évaluée après le 8**, tant que le système est celui du gel et que sa vérité a été écrite à l'aveugle. Elle est rapportée avec sa date.
- **Plancher :** les 5 caméras de test MEVA et les clips CAVIAR non vus sont déjà en local ou à quelques mégaoctets. Avec les scènes filmées, c'est l'évaluation minimale.

### 13.3 Démo et repli

**Démo visée :** intrusion sur G509, une chute, la file opérateur, et les résultats de l'évaluation générale à l'écran.

**Démo de repli : l'intrusion de G509 seule.** La chaîne la produit déjà (`arch_chain.py --demo-zone --cameras G509 --r1-confirm`) : entrée à 180 s, pré-alerte à 190 s, sans aucun appel. Zone de démonstration, non validée.

| Si… | Alors |
|---|---|
| le contrôle de lumière n'est pas accepté le 3 | la branche objet part telle quelle au pilote et au gel, avec sa limite écrite |
| l'écran n'est pas prêt le 5 | la file est montrée en sortie texte horodatée ; les horloges restent exigées |
| le pilote montre un bug non corrigé le 7 au soir | gel repoussé au mardi 8 midi, évaluation le 8 après-midi ; au-delà, on gèle avec le bug écrit comme limite |
| le pilote n'est pas envoyé le 7 | pas d'évaluation générale sans pilote : la vidéo montre la démo de repli et dit que le système n'a pas été évalué sur données neuves |
| l'évaluation générale échoue sur une classe | la classe sort des revendications ; la vidéo le dit (15.7) |
| la répétition du 9 échoue | repli sur l'intrusion G509 seule |

**Ordre des sacrifices :** l'essai MINIMAL, Flash-Lite et les modèles locaux, Le2i, les caméras MEVA neuves. Ne se sacrifient pas : le gel avant l'évaluation, la vérité écrite à l'aveugle, les critères écrits d'avance, le rapport des échecs.

**Ce qu'il sera légitime d'annoncer le 11 :** les verdicts de 15.7, classe par classe, avec leurs intervalles. Pas une couverture opérationnelle, et rien sur une classe « non évaluée ».

## 14. Limites et questions ouvertes

| Limite ou question | État | Ce qui la tranche |
|---|---|---|
| **Généralité** | rien n'est établi sur des données neuves : tout ce qui est mesuré l'a été sur des données de mise au point (15.1) | l'évaluation générale (section 15) |
| Fausses notifications sur caméra chargée | jamais mesurées ; 2 verdicts positifs sur 5 planches du gymnase | évaluation générale, strate chargée (MEVA G424, G339, caméras neuves) |
| Question v3 et réponse à plusieurs constats | 5 envois, 5 justes, sur des cas contaminés ; délai moyen 8,4 s | pilote pour la technique ; évaluation générale pour la justesse |
| Chute par le vrai chemin | 1 cas (V04), contaminé | CHAD, Le2i, scène filmée |
| Objet abandonné | automate construit ; 0 abandon réel repéré sur MEVA ; 3 questions sans objet sur G509 ; aveugle dans une foule | étape 2 bis, puis PETS 2006 ou ABODA et scènes filmées |
| Bagarre | 0 sur 1 (S18), puis 1 sur 1 (V05), contaminés | CHAD avec accord d'envoi, UCF-Crime |
| PETS 2006 | hôtes officiels injoignables depuis cette machine le 2 décembre | réessai depuis un autre réseau ; ABODA en remplacement |
| Aucune caméra chargée neuve | MEVA n'en a plus hors des champs de vue déjà utilisés | la strate chargée repose sur G424 (et G339 à part) ; à dire avec les résultats |
| Le contrôle de lumière prend un objet peu contrasté (moins de 25 niveaux de gris) pour de la lumière | limite écrite dans `objects.py` | scènes filmées : un sac sombre sur sol sombre en fait partie si possible |
| Modèle exposé aux jeux publics | Gemini a pu voir UCF-Crime, PETS, CAVIAR, Le2i à l'entraînement | les scènes filmées, seules certainement inconnues |
| Incendie, rôdeur, immobilité debout | non couverts | une extension du produit, après données et politique |
| Nuit, infrarouge | aucune strate locale | inventaire de Roy, puis collecte |
| Délai de bout en bout | non mesuré | étape 5 |
| Temps de relecture réel | 20 s supposées | écran de l'étape 4 |
| Petites personnes (moins de 52 px) | non mesuré | vérité terrain sur caméras chargées de test |
| Fenêtres que V3 ferme | 38 événements perdus sur 2 019 à l'ancien critère | contrôle humain d'un échantillon de fenêtres fermées |
| Zones, délais, charge acceptable | proposés, non signés | Julian, avec une personne du métier |
| Valeurs marquées [E] : 15 s, 20 s, 120 s, cadence de 5 s, 4 pièces, plafond de 12 | choisies ici | réglage sur caméras de développement, puis gel |
| Limites de débit du fournisseur à 16 caméras | non vérifiées | documentation et essai |

## 15. Évaluation générale

**But.** Savoir si le système marche dans des cas généraux, sur des caméras et des sites qu'il n'a jamais vus. Pas s'il passe les tests sur lesquels il a été réglé.
**Principe.** Un système figé, des données neuves, une vérité écrite par des humains sans voir le système, des critères écrits d'avance, et les échecs rapportés comme les réussites.

### 15.0 Décisions de Christian (2 décembre 2026)

| Décision | Effet |
|---|---|
| La règle d'exception sur la limite de 15 s est **acceptée telle qu'écrite** (11.3) | si plus de 5 % des réponses valides du pilote dépassent 15 s, la limite devient le 99e centile mesuré, plafonné à 30 s ; c'est le seul paramètre qui peut changer après le pilote |
| La réflexion **MINIMAL passe en version 2** | pilote et évaluation générale en `LOW` (section 12) |
| **Accord pour envoyer des images CHAD à Gemini** dans le cadre de l'évaluation générale | le script garde l'option explicite qui l'atteste (15.10) ; l'accord ne vaut pas pour un autre usage |
| Plafond de dépense de l'évaluation générale : 7 $ (premier choix) | remplacé par la décision suivante |
| **Rappel tiré : au plus 60 incidents par classe pour les bagarres et les personnes au sol**, au hasard avec une graine fixe, stratifiés par source ; **tous** les objets abandonnés et toutes les intrusions ; base normale et pièges inchangés. Tirage commité avant toute étiquette et avant le gel | `general_eval_recall_draw.json` (15.4 bis) |
| **Plafond = coût garanti arrondi au dollar supérieur, sans dépasser 12 $** | coût garanti du tirage : 12,54 $ ; la plus petite réduction de la base normale qui tient (vidéos normales UCF de 30 à 12 min) donne 11,995 $ : **plafond 12 $** (15.8) |

### 15.1 Contamination : ce qui ne peut plus servir de preuve

| Donnée | Ce qu'elle a servi à concevoir ou à régler | Statut |
|---|---|---|
| MEVA développement : G301, G509, G505, G299, G341, G423 (2 h) | seuils de V3 ; 12 puis 48 variantes de R2 ; seuil du détecteur ; zones de démo ; composition des planches ; lots 1 et 2 ; acceptation de l'étape 1 ; validation et marges de la branche objet ; contrôle de lumière (étape 2 bis) | **contaminé** |
| MEVA test : G326, G419, G421, G424 (80 min) | choix figé de V3 testé une fois le 27 novembre, aucun paramètre changé ensuite ; analyse du plafond (« 76 % sur G424 »), qui a motivé le chemin hybride ; non-régression de V3 à chaque étape (`i1_check.py`) | **exposé au niveau du filtre seulement.** Jamais vu par les règles, le détecteur, les planches, Gemini ni la branche objet : utilisable pour la chaîne complète. Son taux d'envoi V3 n'est plus une preuve |
| MEVA G339 | montre en arrière-plan le bâtiment de G341 (développement) | rapportée à part |
| CAVIAR, 9 vidéos de développement | réglage du filtre C2, KPI, lots, test de fumée (Rest_FallOnFloor) | **contaminé** |
| CAVIAR, 7 vidéos « de réserve » | KPI ; Rest_SlumpOnFloor, Rest_WiggleOnFloor, Fight_OneManDown et LeftBag_BehindChair ont servi au lot 2 et à son analyse | **contaminé** |
| Planche 4 du lot 1 (= S01) | a motivé la question v2 (dire quelle règle a signalé) | contaminé |
| S18 (bagarre), S12 | ont motivé la réponse à plusieurs constats et le choix de la fenêtre 10–20 s au test de fumée | contaminé |
| S04, S08 (sacs au gymnase) | ont motivé la règle « OBJECT_LEFT n'alerte que sur un candidat objet » | contaminé |
| S13, S14, S15, S17 (objets) | ont motivé l'image « avant » et l'automate objet | contaminé |
| Les 10 planches de l'essai local (I9), les 28 des lots 1 et 2, les 5 du test de fumée v3 | questions v1, v2, v3 ; schéma ; règle de la limite de 15 s (11.3) | contaminé |
| Scène synthétique de la boîte | marge de 5 s de l'image « avant » | contaminé (synthétique) |
| CHAD | métadonnées et points du squelette examinés ; une image vue ; liste de candidats cachée à l'étiqueteur. **La chaîne n'a jamais tourné dessus** | **neuf pour la chaîne** |

Trois réserves qui valent pour tout ce qui suit :
- **Un seul site par jeu déjà utilisé.** Toutes les caméras MEVA sont dans le même centre ; tous les clips CAVIAR dans le même hall. Une caméra MEVA neuve est une caméra jamais vue, pas un site jamais vu.
- **Le modèle lui-même.** UCF-Crime, PETS, CAVIAR et Le2i sont publics : Gemini a pu les voir à l'entraînement. Seules les scènes filmées par l'équipe sont certainement inconnues du modèle.
- **Les lecteurs.** Christian, Chris et les assistants ont vu les planches contaminées. La vérité de l'évaluation est écrite par d'autres (15.5).

**Ce qui reste réellement neuf :**
1. les **4 caméras MEVA jamais utilisées** (G300, G328, G331, G638 ; `meva_general_selection.json`) : neuves à tous les étages, V3 compris. Ce sont les seules : les 769 clips annotés de MEVA sont dans le même lot, et toutes les autres caméras partagent un champ de vue avec une caméra déjà utilisée. **Aucune n'est chargée** (couverture d'activité de 7 % à 43 %) ;
2. les 4 caméras de test MEVA, pour tout ce qui vient après le filtre ;
3. CHAD, une fois étiqueté ;
4. tout jeu jamais ouvert : UCF-Crime, PETS 2006, ABODA, Le2i ;
5. les clips CAVIAR jamais téléchargés (Fight_Chase, Fight_RunAway1, Fight_RunAway2) : clips neufs d'un site vu, rapportés à part ;
6. les scènes filmées par l'équipe.

### 15.2 Le pilote

Section 11. Le pilote tourne sur des données contaminées, ne sert qu'à trouver les problèmes techniques, et ses résultats ne comptent pas. La règle « bug ou réglage » est en 11.3.

### 15.3 Le gel

- **Après le pilote, tout est figé dans un commit étiqueté `v1-gel` :** code, question v3 et schéma, niveau de réflexion, modèle, seuils de V3 et de R2, détecteur, branche objet, plafond, limites de temps, zones, scoreur, critères de 15.7, manifestes des jeux et empreintes des feuilles de vérité.
- **Le script de l'évaluation refuse de partir** si l'arbre de travail n'est pas propre ou si le commit courant n'est pas `v1-gel`. Il écrit ce commit et l'empreinte de chaque planche dans ses résultats.
- **Aucun changement après avoir vu un résultat de l'évaluation générale.** Un bug bloquant trouvé pendant l'évaluation l'arrête : on corrige, on gèle de nouveau (`v1-gel-2`), et on relance **tout**, en le disant. Il n'y a pas de correction partielle.
- **Si un changement de performance paraît nécessaire ensuite**, c'est une version 2. Elle s'évalue sur un autre jeu neuf, jamais sur les données de cette évaluation, qui deviennent contaminées dès qu'on a lu leurs résultats.
- Les zones interdites des caméras neuves font partie du gel : elles sont dessinées avant (15.5).

### 15.4 Données neuves

Disponibilité vérifiée le 2 décembre 2026 depuis cette machine (requêtes d'en-tête ; rien n'a été téléchargé).

| Source | Disponible ? | Classes testables | Taille | Comment l'obtenir | Ce qui manque |
|---|---|---|---|---|---|
| **MEVA, caméras de test** (G326, G419, G421, G424 ; G339 à part) | oui, en local | fausses alertes par heure, coût ; **intrusion**, avec une zone dessinée à l'aveugle | 5 × 20 min | déjà là | aucune chute, bagarre ni abandon annotés ; même centre que le développement |
| **MEVA, 4 caméras jamais utilisées** : G300 (école, calme), G328 (école), G331 (bus), G638 (école) | oui : 16 fichiers de 5 min dans le dépôt public `drops-123-r13` | les mêmes, et le taux d'envoi de V3 | **80 min, 2,157 Go** | règle figée `meva_general_selection.json` (graine 20261208, une suite de 20 min par caméra) ; `meva_run.py` | téléchargement ; même centre ; **aucune caméra chargée** neuve : la strate chargée ne repose que sur G424 (et G339, à part) |
| **CHAD** | oui, en local (142 vidéos, 86 min, 4 caméras d'un même parking) | **bagarre, chute**, autres anomalies ; quelques minutes normales | 134 anormales + 8 normales, 12,2 Go | déjà là | **étiquetage (134 lignes vides) ; accord explicite de Christian pour l'envoi ; réponse de l'université sur la licence** ; clips de 36 s en moyenne : l'objet abandonné n'y est pas testable ; un seul site |
| **UCF-Crime** | **oui** ; **extraction partielle vérifiée** : le répertoire central (1 981 entrées) a été lu à distance, chaque vidéo est un membre compressé à part, avec son décalage | **bagarre** (Fighting, Assault) ; **incendie** (Arson, Explosion : non couvert, descriptif) ; fausses alertes sur vidéos normales | Fighting 50 vidéos (2,00 Go), Assault 50 (0,97 Go), vidéos normales de test tirées jusqu'à 30 min (environ 0,4 Go [E]) : **environ 3,4 Go**. Arson et Explosion ne sont plus pris (15.4 bis) | requêtes de plages sur l'archive, membre par membre (`general_eval_sources.json` donne la liste) | **tri à l'aveugle** (montages, caméras mobiles) ; 320×240 ; la liste de test officielle n'a que 5 Fighting et 3 Assault : on prend aussi l'entraînement (rien n'est entraîné ici) ; durées inconnues avant extraction (en-tête en fin de fichier compressé), estimées d'après la taille [E] |
| **PETS 2006** | **non vérifiable d'ici** : les deux hôtes officiels ne répondent pas (délai dépassé ; le nom ne se résout qu'en IPv6). La page existe en copie archivée (2019), pas la preuve que les archives s'y trouvent | **objet abandonné** : 7 scénarios × 4 caméras, gare de Londres ; S3 = bagage repris (piège) | 7 archives de 0,88 à 1,10 Go | réessayer depuis le réseau de l'ETH ; sinon écrire à l'université de Reading | accès ; **règle PETS = 30 s** : vérifier sur la vérité fournie si la vidéo continue 60 s après le départ du propriétaire, sinon le scénario n'est pas éligible à notre règle |
| **ABODA** (remplaçant de PETS) | **oui** : dépôt GitHub `kevinlin311tw/ABODA` | **objet abandonné** : intérieur, extérieur, foule, nuit, changements de lumière | 11 vidéos, **270,3 Mo, 20,9 min** (39 à 225 s chacune, 640 ou 720×480, 30 i/s ; en-têtes lus à distance) | `git clone` | aucune licence écrite ; **plusieurs vidéos finissent trop tôt pour 60 s d'absence** : la vérité à l'aveugle dira lesquelles restent éligibles ; vérité à écrire par nous |
| **Le2i** (chutes) | oui, mais **le lien de téléchargement est protégé par un contrôle anti-robot** : téléchargement à la main dans un navigateur | **personne au sol** : 4 lieux intérieurs, caméra fixe, chutes jouées, 320×240, 25 i/s | **une archive unique de 8,95 Go** ; tirage de 30 vidéos après extraction | `FallDataset.zip` sur `search-data.ubfc.fr` | pas d'extraction partielle possible d'ici ; licence CC BY-NC-SA ; chutes jouées |
| **CAVIAR, 3 clips jamais téléchargés** | oui : la page répond et liste Fight_Chase, Fight_RunAway1, Fight_RunAway2 | bagarre | environ 1 min en tout | page CAVIAR d'Édimbourg | **site déjà vu** : rapporté à part, jamais dans « sites jamais vus » |
| **Scènes filmées par l'équipe** | à tourner | **objet abandonné** ; intrusion et chute jouées ; fausses alertes | 14 scènes × 2 caméras, plus 2 scènes ordinaires de 10 min | protocole ci-dessous | tournage, consentements, étiquetage |

**Tirage UCF-Crime :** on télécharge les fichiers listés ci-dessus. La réduction aux vidéos réellement envoyées se fait ensuite par le tirage du plafond de 7 $ (15.8). Avant ce tirage, une personne qui ne voit aucun résultat écarte les vidéos sans caméra fixe ou coupées en plans, selon cette seule règle.

**Disque.** Ordre des téléchargements et pic d'espace à chaque étape : 15.9. Le plan réduit (15.4 bis) ne télécharge plus Arson ni Explosion, ni les vidéos normales UCF au-delà du tirage de 30 minutes.

Liste exacte des fichiers, tailles, durées et coûts par source : `general_eval_sources.json` (écrit sans rien télécharger : répertoire de l'archive UCF-Crime, en-têtes AVI d'ABODA et listage du dépôt MEVA lus à distance).

**Protocole de tournage (objet abandonné).**
- **Qui.** Seuls des membres de l'équipe apparaissent, avec un consentement écrit qui couvre l'envoi d'images à Gemini. Aucun passant : salle ou couloir réservé. Les fichiers restent en local et sont effacés à la fin du projet.
- **Matériel.** Deux caméras fixes en même temps (trépied ou appui), 1080p, 25 ou 30 images par seconde, sans zoom ni mise au point automatique pendant la scène : une en hauteur (2,5 à 3 m, plongée de 30 à 45°), une à hauteur d'homme, de biais.
- **Lieux et lumière.** Deux lieux (un intérieur, un extérieur ou un second intérieur) ; lumière du jour et lumière artificielle faible.
- **Durée d'une scène : 4 minutes au moins, en continu.** 60 s de scène vide ou ordinaire avant le dépôt (pour l'image « avant »), le dépôt, le départ, puis **150 s après le départ** (60 s d'éligibilité, 60 s de délai, 30 s de marge). Un signal de la main au début synchronise les deux caméras.
- **6 scènes positives :** P1 sac à dos posé, le propriétaire sort du champ (jour) ; P2 la même en lumière faible ; P3 petit sac posé contre un mur ou un banc ; P4 valise posée, une autre personne passe devant sans s'arrêter ; P5 le propriétaire pose le sac, reste 20 s au téléphone, puis part ; P6 sac posé dans le second lieu.
- **6 scènes pièges :** N1 sac posé puis repris après 20 s ; N2 le propriétaire part, revient à 50 s et reprend le sac ; N3 le propriétaire reste à côté du sac plus de 3 minutes ; N4 une personne s'arrête 2 minutes, sans sac, puis repart ; N5 le propriétaire confie le sac à une seconde personne qui reste ; N6 la lumière change (porte, interrupteur), sans objet.
- **2 scènes pour d'autres classes :** I1 une personne entre dans une zone déclarée interdite avant le tournage ; F1 une personne s'allonge au sol et y reste 30 s (jouée, sans risque).
- **2 scènes ordinaires de 10 minutes**, une par lieu : passages, discussion, quelqu'un assis avec son sac.
- Le responsable du tournage (Roy) tient un carnet des heures. Ce carnet ne sert pas de vérité : Julian étiquette sur la vidéo (15.5).

### 15.4 bis Plan réduit : deux mesures séparées

**Pourquoi.** Envoyer toutes les vidéos coûtait 28 $ garantis, et le plafond de 7 $ obligeait à tirer au hasard parmi les vidéos, donc à perdre des incidents. Le plan réduit sépare les deux mesures et ne perd aucun incident.

**1. Rappel des incidents, sur des découpes.** Toutes les vidéos qui contiennent un incident des classes couvertes sont gardées : UCF-Crime Fighting et Assault, CHAD (clips étiquetés bagarre ou personne au sol), Le2i (toutes les chutes), ABODA, scènes filmées positives, et à part les 3 clips CAVIAR neufs. Chaque vidéo est **découpée autour de chaque incident annoté**, selon la règle figée `general_eval_cut_rule.json`, commitée avant toute étiquette et tout lancement :

| Classe | Début de la découpe | Fin de la découpe |
|---|---|---|
| bagarre, personne au sol, intrusion | début observable − 60 s | fin de l'incident + 60 s |
| objet abandonné | dépôt − 60 s | dernière présence du propriétaire + 60 s (éligibilité) + 60 s (délai) + 30 s (marge) |

- Les découpes sont bornées par la vidéo ; deux découpes qui se touchent fusionnent ; chaque découpe est traitée comme une vidéo neuve.
- Les temps viennent de la feuille de vérité écrite à l'aveugle (15.5), jamais d'une sortie du système. Seule exception, pour le disque : Le2i est découpé avant l'étiquetage, avec les images de chute fournies dans son archive et la même règle (`le2i_prepare.py`) ; Julian étiquette ensuite les découpes.
- **Les fausses alertes ne se mesurent pas sur les découpes** : une découpe est choisie parce qu'il s'y passe quelque chose. Les notifications non appariées des découpes sont rapportées à part, sans taux horaire.
- Les 6 scènes pièges filmées (N1–N6) sont gardées entières, et leurs fausses alertes sont rapportées à part.

**2. Fausses alertes et coût, sur une base de vidéo normale continue (2,9 h).** Ces deux mesures ne se calculent que sur cette base :

| Vidéo | Durée | Pourquoi |
|---|---:|---|
| MEVA, 4 caméras jamais utilisées (G300, G328, G331, G638) | 80 min | caméras neuves ; intrusions mesurées sur des zones dessinées à l'aveugle |
| MEVA G424 (test) | 20 min | la seule caméra chargée disponible (déjà vue par V3, 15.1) |
| MEVA G326 (test) | 20 min | caméra calme |
| CHAD, 8 clips normaux | 24 min | site jamais vu |
| UCF-Crime, vidéos normales de test tirées avec la graine 20261208 jusqu'à 30 min | 30 min | sites réels variés |

**Ce que mesure Le2i (constaté le 2 décembre, `le2i_manifest.json`).** Les vidéos Le2i durent 12 s en moyenne et commencent en médiane 6 s avant la chute. R2 ne peut pas s'y déclencher (30 s d'immobilité), et la chaîne n'a pas de mise en route. **Le2i mesure donc le jugement de Gemini sur une chute vue dans une ou deux fenêtres, pas la chaîne complète.** La chaîne complète sur les chutes se mesure sur CHAD. Les résultats Le2i et CHAD sont rapportés séparément dans la classe personne au sol. Les 60 vidéos sans annotation de Lecture room et d'Office ne sont pas utilisées. L'archive Le2i a été supprimée par Christian ; les 99 découpes et le manifeste restent.

**3. Incendies exclus.** Les 100 vidéos UCF-Crime Arson et Explosion ne sont ni téléchargées ni envoyées : la version 1 ne couvre pas l'incendie, qui est rapporté « non couvert ».

**Tirage du rappel (décision de Christian, `general_eval_recall_draw.json`, commité avant toute étiquette).** Bagarres et personnes au sol : au plus 60 incidents par classe. Objets abandonnés et intrusions : tous.

| Classe | Sources et parts |
|---|---|
| Bagarre (60) | UCF-Crime Fighting 20, UCF-Crime Assault 20, CHAD 20 ; une source qui en a moins donne tout, et le manque passe aux autres dans cet ordre |
| Personne au sol (60) | la scène filmée F1 et toutes les chutes de CHAD (chacune a moins de 20 cas), puis Le2i jusqu'à 60 |
| Objet abandonné | tous : ABODA, scènes filmées P1–P6 |
| Intrusion | toutes : scène filmée I1, entrées dans les zones dessinées à l'aveugle sur la base normale MEVA |

- **Ordre figé maintenant.** UCF-Crime et CHAD : la liste de leurs vidéos, mélangée avec la graine 20261208. Le2i, dont l'archive n'est pas encore là : le rang de chaque vidéo est l'empreinte SHA-256 de « 20261208|le2i|<nom dans l'archive> ».
- **Arrêt mécanique, après l'étiquetage à l'aveugle.** On prend les vidéos dans cet ordre, en sautant celles sans incident de la classe, indécidables ou exclues par la règle unique (caméra non fixe, plans coupés), jusqu'à la part de la source. Un événement CHAD vu par plusieurs caméras compte pour un incident et part avec toutes ses vues.
- Les 3 clips CAVIAR restent à part, hors quota.

**Ce que le plan réduit garde, avant le tirage** (`general_eval_reduced.json` ; [E] tant que les étiquettes à l'aveugle ne sont pas faites) :

| Classe | Incidents gardés |
|---|---|
| Bagarre | UCF-Crime Fighting ≥ 50, Assault ≥ 50, CHAD environ 25 [E] ; et 3 clips CAVIAR à part : **plus de 125** |
| Personne au sol | Le2i 143 chutes jouées, CHAD 6 à 11 chutes probables, 1 scène filmée : **environ 150** |
| Objet abandonné | ABODA environ 11 [E] (plusieurs vidéos peut-être trop courtes), 6 scènes filmées : **environ 17** |
| Intrusion | 1 scène filmée, et les entrées dans les zones dessinées à l'aveugle sur les caméras MEVA de la base : **quelques-unes [E]** |
| Incendie | non couvert |

### 15.5 Vérité terrain, à l'aveugle

- **Qui.** Julian en priorité ; Roy en second lecteur. Ni Christian, ni Chris, ni un assistant : ils ont vu le système.
- **Ce qu'ils voient.** Les vidéos seulement. Jamais une planche, une réponse de Gemini, un incident ni un résultat. Les sorties du système sont écrites dans un dossier qu'ils n'ouvrent pas.
- **Ordre.** Les vidéos de toutes les sources sont mélangées par un tirage à graine fixe ; les noms de classe des fichiers (UCF-Crime, scènes filmées) sont remplacés par un identifiant opaque.
- **Feuille** `data/eval/labels/general_label_sheet.csv`, une ligne par événement, et une ligne « aucun événement » par vidéo sans événement :

| Colonne | Contenu |
|---|---|
| `video_id`, `lecteur` | identifiant opaque ; nom du lecteur |
| `classe` | intrusion, personne_au_sol, bagarre, objet_abandonné, incendie, aucun, indécidable |
| `t0_s` | début observable : première image où l'événement est visible (6.1) |
| `t_dernier_proprietaire_s` | objets : dernière image où le propriétaire est près de l'objet (l'éligibilité est 60 s après) |
| `fin_s` | fin de l'événement, ou fin de la vidéo |
| `cellules` | cases de la grille 4×4 où il se passe, lues sur un calque fourni |
| `visible` | oui, en partie, non (trop petit, occulté) |
| `piege` | pour une ligne « aucun » : ce qui pourrait tromper (sac accompagné, sport, personne assise) |
| `notes` | texte libre |

- **Zones interdites des caméras MEVA.** Julian dessine une zone par caméra sur une seule image vide, avant de voir la vidéo, et écrit son horaire. Les zones sont commitées au gel. Les entrées dans la zone sont ensuite étiquetées comme des intrusions.
- **Second lecteur.** 20 % des vidéos, tirées au sort, étiquetées sans voir la première feuille. On rapporte l'accord sur la classe (kappa) et l'écart médian sur `t0_s`. Les désaccords sont arbitrés avant le gel et consignés.
- **Scellé.** L'empreinte SHA-256 de la feuille est commitée au gel. Toute correction ultérieure d'une étiquette est une ligne datée dans un fichier d'errata, et les résultats sont donnés avec et sans.
- Les annotations fournies par les jeux (UCF-Crime, PETS) servent de contrôle, pas de vérité.

### 15.6 Mesures

**Deux ensembles, jamais mélangés (15.4 bis).** La part signalée dans le délai et le délai d'alerte se calculent sur les découpes du rappel, et aussi sur les incidents de la base normale (intrusions). Les fausses alertes par heure et le coût par caméra-heure se calculent **sur la base normale seulement**.

**Appariement, écrit d'avance.** Un événement de la vérité est « signalé à temps » si un incident de la même classe est reçu par le registre au plus tard au délai métier après `t0_s` (après l'éligibilité pour un objet), et si son ancre touche les cellules étiquetées (un incident plein cadre est accepté). Un incident sert à un seul événement. **Une fenêtre non jugée, périmée ou hors schéma compte comme un raté.** Toute notification (pré-alerte ou alerte) qui n'est appariée à aucun événement est une fausse alerte, doublons compris.

| Mesure | Définition | Découpage |
|---|---|---|
| **Part signalée dans le délai** | événements signalés à temps / événements de la vérité visibles (« oui » ou « en partie ») ; ceux marqués « non » sont rapportés à part | par jeu, par classe, par caméra |
| **Fausses alertes par heure** | notifications non appariées / heures de vidéo | par jeu, par caméra, par strate (calme, chargée) |
| **Délai d'alerte** | réception au registre − `t0_s` : médiane et pire cas ; le délai propre à l'écran est mesuré à l'étape 5 et ajouté | par classe |
| **Coût par caméra-heure** | appels réellement facturés, au tarif 2026 et au tarif 2027 ; puis **avec** 20 s de relecture par notification, vraie ou fausse, à 25 $/h | par jeu et par strate, comparé à 1,56 $/h |
| Technique | fenêtres non jugées, réponses hors schéma, délais de réponse (médiane, p95, maximum), morceaux non montrés, pièces objet par état | par jeu |

- **Classes :** intrusion, personne au sol, objet abandonné, bagarre. **Incendie :** la version 1 n'a ni règle ni verdict pour le feu ; sur les vidéos Arson et Explosion on rapporte donc « non couvert », et, à titre descriptif, ce que le système a signalé à la place.
- **Intervalles à 95 % par bootstrap** (10 000 tirages, graine 20261208), en retirant des unités entières : la caméra pour MEVA, la vidéo pour UCF-Crime et Le2i, le groupe d'événement pour CHAD (les 4 vues ensemble), le scénario pour PETS, la scène pour le tournage (les 2 vues ensemble). Avec moins de 5 unités, on donne les comptes sans intervalle.
- **Deux agrégats, toujours séparés :** « caméras et sites jamais vus » (CHAD, UCF-Crime, PETS ou ABODA, Le2i, scènes filmées) et « caméras neuves d'un site vu » (MEVA, CAVIAR).
- **Horloge.** Les réponses sont collectées d'abord (plusieurs vidéos en parallèle, délai réel de chaque appel enregistré), puis la chaîne est rejouée de façon causale avec ces délais (6.3). Les limites de débit du fournisseur ne sont pas vérifiées : le pilote les éprouve.

**Le scoreur NIST ActEV sur MEVA.** Il sert, et sert déjà (`meva_actev.py`), à une seule chose : vérifier que les fenêtres envoyées par V3 couvrent les activités annotées par MEVA, avec son protocole (recouvrement d'au moins 1 s, appariement un à un, fausses alarmes en temps). On le relance sur les caméras MEVA neuves. **Il ne peut pas noter les alertes** : il note des détections d'activités MEVA (entrer, poser un objet, ouvrir une porte), et MEVA n'annote ni chute, ni bagarre, ni abandon, ni intrusion. Les mesures ci-dessus viennent donc de notre scoreur, écrit et testé sur un jeu jouet avant le gel, et figé avec lui.

### 15.7 Critères de réussite et d'échec, fixés d'avance

Pour chaque classe, sur l'agrégat « caméras et sites jamais vus » :

| Verdict | Condition | Ce qu'on dit dans la vidéo |
|---|---|---|
| **Réussite** | part signalée dans le délai ≥ 90 %, **et** borne basse de l'intervalle ≥ 75 % | « Sur N événements de [classe] jamais vus, filmés sur K sites, le système en a signalé X à temps (intervalle de A à B %). » |
| **Échec** | borne haute de l'intervalle < 90 % | « Le système ne détecte pas de façon fiable [classe] : X sur N. Nous ne revendiquons pas cette classe. » Suivi de la cause principale des ratés (porte V3, planche, Gemini, fusion) |
| **Indéterminé** | tout le reste : trop peu d'événements, ou intervalle trop large | « Nous n'avons pas assez de cas pour conclure : X sur N. » Jamais présenté comme une réussite |
| **Non évalué** | aucune source prête au gel | « Cette classe n'a pas été évaluée sur des données neuves. » |
| **Non couvert** | incendie, rôdeur, immobilité debout | « La version 1 ne couvre pas [classe]. » |

Pour les fausses alertes et le coût, par strate (caméra calme, caméra chargée), sur toutes les vidéos ordinaires :

| Critère | Réussite | Échec | Sinon |
|---|---|---|---|
| Fausses alertes | borne haute ≤ 2 par caméra-heure | borne basse > 2 par caméra-heure | indéterminé |
| Coût total au tarif 2027, relecture comprise | borne haute < 1,56 $ par caméra-heure | borne basse > 1,56 $ | indéterminé |

- Phrases pour le coût : réussite, « sur [strate], le système coûte X $ par caméra-heure, relecture comprise, contre 1,56 $ pour l'opérateur » ; échec, « sur [strate], le système coûte plus cher que l'opérateur : nous ne le recommandons pas pour ces caméras » ; indéterminé, « nous ne savons pas encore s'il est moins cher sur [strate] ».
- **Seuils attendus** (intervalle exact de Clopper-Pearson à 95 %, à titre indicatif ; le bootstrap par groupes de 15.6, utilisé pour le verdict, est un peu plus large) :

  | Incidents | Réussite si | Échec si | Indéterminé |
  |---|---|---|---|
  | 60 (bagarre, personne au sol) | 54 ou plus (90 % : intervalle 79,5 % à 96,2 %) | 48 ou moins (80 %) | 49 à 53 |
  | environ 17 (objet abandonné) | 17 sur 17 seulement (borne basse 80,5 %) | 12 ou moins | 13 à 16 |
  | 11 ou moins (intrusion) | jamais : même 11 sur 11 laisse une borne basse de 71,5 % | 7 ou moins sur 11 | le reste |

  Avec 60 cas, **les critères restent décidables** pour les bagarres et les personnes au sol, sauf si le rappel observé tombe entre 81 % et 89 %. L'objet abandonné ne peut réussir que sans aucun raté. L'intrusion ne peut qu'échouer ou rester indéterminée. Les 48 à 53 chutes de Le2i viennent de 4 pièces : l'intervalle par vidéo ne corrige pas cette ressemblance, ce qui sera dit avec le résultat.
- **Le seuil de 90 %, la borne de 75 %, les 2 alertes par heure et les délais métier sont proposés, non signés.** Julian les fait valider ou les marque provisoires avant le gel ; ils ne changent plus après.
- **Les échecs sont rapportés au même titre que les réussites** : même tableau, même place dans la vidéo, dans l'ordre des classes et non dans l'ordre des résultats.
- Les résultats sur « caméras neuves d'un site vu » sont donnés à côté, jamais fondus dans la phrase sur les sites jamais vus.
- Rien de ce qui vient des données contaminées (lots 1 et 2, test de fumée, pilote) n'est présenté comme une preuve de généralité. Ces résultats peuvent illustrer, avec la mention « cas de mise au point ».

### 15.8 Coût de l'évaluation et plafond

**La règle de Christian reste : le script ne s'arrête jamais au milieu faute de budget, et refuse de partir au-delà du plafond.**

1. **Comptage exact, en local, après le gel.** Le script fait tourner toute la chaîne (V3, règles, branche objet, planches) sur les découpes et sur la base normale. Il en tire le nombre exact d'appels, et compte deux appels pour chaque fenêtre qui porte un candidat de règle (une reprise est possible).
2. **Coût garanti = appels × 0,005 $.** C'est la borne par appel : 1 500 jetons d'entrée et 1 024 de sortie, tarifs de décembre 2026. La dépense réelle ne peut pas la dépasser. Le coût attendu est calculé à 0,0021 $ par appel, la moyenne mesurée avec la question v3.
3. **Si le coût garanti dépasse le plafond, le script ne retire jamais un incident.** Il ne peut réduire que la base normale, par un tirage avec la graine 20261208 qui garde au moins 10 minutes de chaque caméra ou source. Si cela ne suffit pas, il refuse de partir et l'écrit (« Refus : coût garanti X $ au-delà du plafond de P $ ; aucun incident n'est retiré ; rien n'est envoyé »).
4. La sélection finale et ses comptes sont écrits dans `general_eval_selection.json`, commité avant l'envoi.

5. **Reprises.** Pour que la garantie tienne sans compter chaque appel deux fois, une reprise après échec n'est faite que si le budget garanti restant la couvre. Sinon la fenêtre est « non jugée », comptée comme un raté si elle portait un incident, et le script continue : il ne s'arrête jamais au milieu.

**Estimation avec le tirage** (`general_eval_drawn.json`) :

| Ensemble | Minutes de vidéo | Appels | Coût attendu | Coût garanti |
|---|---:|---:|---:|---:|
| Rappel tiré (découpes) | 240 | 1 476 | 3,09 $ | 7,38 $ |
| Pièges filmés | 48 | 288 | 0,60 $ | 1,44 $ |
| Base normale, avant réduction | 174 | 743 | 1,56 $ | 3,71 $ |
| **Total avant réduction** | **462** | **2 507** | **5,25 $** | **12,54 $** |
| Base normale réduite : vidéos UCF normales de 30 à 12 min | 156 | 635 | 1,33 $ | 3,18 $ |
| **Total retenu** | **444** | **2 399** | **5,02 $** | **11,995 $** |

- **Plafond : 12 $** (coût garanti arrondi au dollar supérieur, comme décidé). La dépense attendue est d'environ 5 $.
- **La plus petite réduction qui tient** retire 107 appels, soit 18 minutes de vidéo normale à 6 appels par minute. Je l'ai prise sur les vidéos normales UCF, qui passent de 30 à 12 minutes, au-dessus du plancher de 10 minutes par source. La retirer des clips normaux CHAD coûterait autant.
- La base normale passe à **2,6 h**.
- Les comptes du rappel sont des bornes hautes [E] : tous les clips CHAD de bagarre envoyés (environ 25), 11 clips CHAD de chute, 59 chutes Le2i si CHAD n'en donne aucune. Le comptage exact après le gel les remplace. S'il dépasse 12 $, le script réduit encore la base normale (au plus jusqu'aux planchers), sinon il refuse de partir. Il ne retire jamais un incident tiré.

### 15.8 bis Temps de calcul sur ce CPU

**Mesures sur cette machine** (12 fils, aucune carte graphique) :
- La chaîne complète, branche objet comprise, avec 4 processus de 3 fils en parallèle, prend 7,7 à 8,0 minutes pour 20 minutes de caméra chargée (0,40 fois la durée de la vidéo par processus), et 2,1 à 2,4 minutes pour une caméra calme (validation de l'étape 2 : **8 minutes au total** pour les 4 caméras de 20 minutes).
- Décoder une vidéo 1080p en 384 px à 5 images par seconde prend 11 s pour 180 s ; extraire une image native, 0,23 s.

**Estimation pour le plan réduit**, en comptant toute source inconnue comme une caméra chargée, plus le décodage :

| Travail | Temps |
|---|---:|
| Caches 384 px des 4 caméras MEVA neuves | environ 5 min |
| Chaîne locale (V3, règles, branche objet, planches) sur 444 min de vidéo, 4 processus | environ 50 min |
| Appels Gemini : 2 399 × 8,4 s, 8 requêtes en parallèle (4 si le fournisseur limite, à vérifier au pilote) | 42 à 84 min |
| Rejeu causal, appariement, bootstrap | environ 15 min |
| **Total** | **environ 1 h 50 à 2 h 35** |

**Cela tient dans une journée, sans réduire davantage.** Si le pilote montre des délais ou des limites pires que prévu, deux réductions restent possibles sans perdre d'incident :
- ramener la base normale à environ 1,5 h (tirage du point 3 de 15.8) ;
- lancer le calcul local des sources prêtes dès le gel du lundi soir, puis les appels le mardi matin.

### 15.9 Calendrier, téléchargements et calcul

**Ordre des téléchargements et pic d'espace disque.** 30,70 Go libres le 2 décembre, 8 Go à garder ; les chiffres supposent que rien n'est supprimé.

| Étape | Quand | Ajout sur le disque | Pic pendant l'étape | Libre après |
|---|---|---:|---:|---:|
| 1. Le2i : archive téléchargée à la main dans `data/le2i/`, puis `le2i_prepare.py` (vérifie, garde les découpes autour des chutes) et `--delete-zip` | jeu. 3 | +0,3 Go gardés [E] | +9,3 Go (archive et découpes) | 30,4 Go |
| 2. UCF-Crime : Fighting (2,00 Go) et Assault (0,97 Go) en entier, pour pouvoir sauter une vidéo exclue sans retélécharger ; normales de test tirées, 12 min (environ 0,2 Go [E]) ; membre par membre | jeu. 3 | +3,2 Go | +3,2 Go | 27,2 Go |
| 3. MEVA : 4 caméras neuves (2,16 Go) et leurs caches 384 px (2,0 Go) | jeu. 3 | +4,2 Go | +4,2 Go | 22,8 Go |
| 4. ABODA (0,27 Go), 3 clips CAVIAR (0,02 Go) | jeu. 3 | +0,3 Go | +0,3 Go | 22,5 Go |
| 5. Scènes filmées, transcodées en 720p avant la copie | ven. 4 – sam. 5 | +3,4 Go [E] | +3,4 Go | 19,1 Go |
| 6. Planches et résultats du pilote et de l'évaluation | lun. 7 – mar. 8 | +1,2 Go | +1,2 Go | **17,9 Go** |

- Le pic le plus serré vient si Le2i passe en dernier : 30,70 − 12,4 − 9,3 = 9,0 Go libres, encore au-dessus de 8 Go. **Le2i d'abord** laisse le plus de marge.
- Supprimer les modèles du triage local abandonné libérerait 14,1 Go de plus (décision de Christian, voir JOURNAL.md).

**Répartition du calcul :**

| Quand | Calcul |
|---|---|
| jeu. 3 – sam. 5 | téléchargements ; caches MEVA ; aucun passage de la chaîne sur les sources neuves avant le gel |
| lun. 7, matin | pilote (lot 3) : envoi, réponses en moins d'une heure ; corrections de bugs seulement |
| lun. 7, 18 h | **gel `v1-gel`** : code, question, paramètres, zones, règle de découpe, feuille de vérité (empreinte) |
| lun. 7, soir et nuit | **calcul local** sur toutes les sources prêtes (environ 1 h 20) : découpes, chaîne, planches, comptage exact, coût garanti ; `general_eval_selection.json` commité |
| mar. 8, 9 h | Christian vérifie le coût garanti face au plafond et tape `send` ; réponses en 1 à 2 h 15 |
| mar. 8, après-midi | rejeu, appariement, bootstrap, verdicts de 15.7 |
| mer. 9 | répétition |

Si le gel glisse au mardi matin, le calcul local passe le mardi matin et les appels le mardi midi : le total tient encore dans la journée (15.8 bis). Ce qu'on fait si une source n'est pas prête : 13.2.

### 15.10 Scripts : rien ne part sans `send`

`gemini_pilot.py` et `general_eval.py` suivent la même règle que les lots précédents :
1. `--prepare` construit les planches en local et écrit le manifeste (vidéos, fenêtres, empreintes) ; rien n'est envoyé.
2. Au lancement, le script vérifie le commit (`v1-gel` pour l'évaluation), les empreintes des planches et celle de la feuille de vérité.
3. Il **affiche la liste** des sources avec leur nombre d'appels, le **coût maximal** et le plafond de dépense.
4. Il **attend que Christian tape `send`** dans un terminal interactif ; toute autre entrée n'envoie rien.
5. Il tient le journal des appels : une interruption se reprend sans rien repayer.
6. Il écrit les réponses, les jetons, le coût réel et les délais ; le calcul des mesures est un second script, qui n'appelle rien.
7. Pour CHAD, il exige en plus une option explicite qui atteste l'accord de Christian pour l'envoi de ces images (accord donné le 2 décembre pour l'évaluation générale).
8. Il applique la règle du plafond de 7 $ (15.8) : sélection figée, estimation haute affichée, refus au-delà.
