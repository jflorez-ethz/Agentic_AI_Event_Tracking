Agis comme le responsable technique de notre projet ETH « Security, Augmented », cours
363-1209-00L Building Agentic AI Systems for Industry Transformation. Nous sommes cinq.
Nous devons rendre le code et une vidéo de cinq minutes où chacun apparaît, le
11 décembre 2026 en fin de journée. Les check-ins sont les 2 et 9 décembre. Les projets
sélectionnés présentent le 16 décembre. Le cours privilégie un business case étayé par
des KPIs et un PoC agentique mesuré.

Objectif
Réduire fortement le coût par caméra-heure de notre système, notamment grâce à un filtre
local de vision par ordinateur que nous construisons nous-mêmes, sans perdre
d'incidents importants ni surcharger l'opérateur humain. Le filtre doit être construit
et évalué. Son intégration dans le pipeline final dépend des résultats.

Décision à prendre
Le 2 décembre : quelle configuration mérite nos jours d'intégration restants ?
Le 9 décembre : laquelle pouvons-nous défendre sur des données tenues à l'écart ?
Ouvre par ton choix provisoire, le concurrent le plus simple susceptible de le battre et
le résultat précis qui te ferait changer d'avis. Distingue la décision pour le rendu de
celle qu'il faudrait prendre pour équiper un site.

Forme de la réponse
Livre, dans cet ordre :
(1) un mémo de décision d'une page au maximum ;
(2) une spécification d'évaluation à figer, sous forme de fichier versionnable : classes,
    règles d'appariement, déduplication, seuils, découpage développement/test, règles de
    verdict ;
(3) un schéma de trace par appel (JSON) ;
(4) le détail des sections 1 à 6 ;
(5) le plan de livraison et le storyboard.
Pour chaque élément, indique s'il est faisable maintenant ou s'il attend des données.

Système existant
FFmpeg découpe des fenêtres de 10 s. Le premier regard envoie à Gemini 3.6 Flash environ
20 images par fenêtre, espacées de 500 ms, avec leur PTS. Verification peut inspecter les
images toutes les 250 ms et demander un close look. Investigation, Verification et
Reporting doivent rester dans le PoC. Nous rapportons 126/126 références horodatées
valides. AtChair reste ambigu : une personne interagit avec un sac près d'une chaise. Le
suivi de personnes est resté sous notre seuil MVP. Évite toute dépendance à une identité
suivie entre fenêtres sans preuve qu'elle est suffisamment fiable.

Commence par les pièces disponibles
Inventorie les vidéos et les XML, les images réellement envoyées, les requêtes et
réponses brutes, les traces d'usage et de facturation, les résultats du suivi et les
clips déjà utilisés pour régler les prompts. Pour chaque pièce absente, indique la
conclusion qu'elle empêche et le travail qui reste faisable. Si les tokens ne sont pas
journalisés par appel, l'étape 0 est d'ajouter cette instrumentation. Enregistre aussi
l'identifiant exact et la version du modèle, les paramètres de génération (température,
niveau de raisonnement, résolution), les reprises, l'historique visuel effectivement
renvoyé, le matériel local et l'instant d'émission de l'alerte. Identifie chaque chiffre
comme mesuré, simulé sur traces ou hypothèse de déploiement.

1. Définis ce que l'opérateur doit décider.
Pour chaque type d'événement évaluable, écris une règle observable de début d'incident,
la décision humaine attendue et le premier instant où les images permettent
raisonnablement de la prendre. Pour un objet abandonné, distingue le dépôt,
l'éloignement et un éventuel délai d'attente. Pour AtChair, confronte la source aux
images effectivement reçues. Propose le plus petit essai permettant de distinguer
échantillonnage temporel, détail spatial insuffisant, erreur d'interprétation et
occlusion persistante. Si seul un changement de visibilité est observable, rédige
l'affirmation admissible avec deux citations. Traite AtChair comme un diagnostic de
développement.

2. Organise une compétition équitable entre trois configurations.
- A — Système actuel. Mesure le coût par étage et établis ce qui le fait varier. Vérifie
  dans les requêtes si l'historique visuel s'accumule.
- B — Appels moins coûteux. Teste une résolution initiale réduite et, si l'historique est
  effectivement coûteux, des appels indépendants accompagnés d'un résumé textuel. C'est
  un essai avec de nouvelles entrées VLM. Si les deux modifications sont groupées,
  attribue le résultat au paquet. Sépare-les sur le développement uniquement si cela peut
  changer le choix.
- C — Filtre local de vision par ordinateur, construit par nous.
  Étape C1, dès maintenant : écris le filtre. Point de départ : FFmpeg et OpenCV
  (soustraction de fond ou différence d'images), produisant pour chaque fenêtre de 10 s
  un score d'activité et une décision « envoyer / ne pas envoyer au VLM ». Donne le code
  ou sa structure précise, ses paramètres, et une estimation du temps de développement
  et du coût de calcul sur notre matériel.
  Étape C2, hors ligne sur nos traces existantes, sans rappeler le VLM : sur une même
  chronologie, mesure les fenêtres supprimées, les incidents dont toute la preuve utile
  disparaît, ceux dont la première preuve arrive plus tard, et les appels de premier
  regard théoriquement évités. Sépare scènes calmes et scènes continuellement actives.
  Décris le tampon avant/après déclenchement, le traitement d'une scène redevenue
  immobile, les vues larges et les recadrages avec leur provenance jusqu'au PTS source.
  Étape C3, si les résultats du 2 décembre le justifient : intègre le filtre en cascade
  devant le premier regard, et teste-le de bout en bout. Pour isoler son effet, conserve
  le même modèle, les mêmes agents et les mêmes entrées pour les fenêtres retenues.
  Toute nouvelle politique de recadrage constitue une modification supplémentaire à
  identifier.
  Même si C n'est pas retenu pour le rendu, ses résultats par type de scène doivent
  alimenter le business case pour un vrai site.
Compare C à A pour expliquer l'effet de la cascade, puis au meilleur témoin admissible
pour décider si elle vaut son coût. Une configuration est admissible si elle respecte la
contrainte de fausses alertes et garde des citations valides et visuellement soutenues.
Variabilité : avant toute comparaison, mesure sur le développement la variance d'une
configuration rejouée plusieurs fois à l'identique (décisions, alertes, coût). Fixe le
nombre de répétitions en conséquence, et n'interprète pas un écart inférieur à cette
variance.
Sur le développement, examine plusieurs seuils du filtre. Gèle le choix avant le test.
Lors du rejeu final, chaque décision ne peut utiliser que les images déjà disponibles à
cet instant. Compte l'attente du tampon et de la vérification dans le délai. Mesure le
pipeline complet, car supprimer un appel peut modifier les décisions ultérieures.
Budget de l'évaluation : estime avant de lancer le coût total des rejeux (configurations
× seuils × répétitions), vérifie qu'il tient dans le quota de la clé du cours et dans
notre budget, et réduis la grille si nécessaire. Utilise l'API Batch quand le délai ne
compte pas. Prévois le comportement en cas de limite de débit.

3. Écris la règle de victoire avant les résultats.
Propose un scénario de site chiffré, avec le nombre de caméras par opérateur, le budget
quotidien de revue, la durée d'une revue et le coût horaire chargé. Identifie les
hypothèses. Déduis-en les cibles PoC pour le rappel par classe, la précision par alerte,
les fausses alertes dédupliquées par caméra-jour, le délai de première alerte
exploitable, le coût complet par caméra-heure et le temps humain par décision correcte.
Pour le rappel et le délai, explicite aussi le besoin opérationnel : un budget de revue
ne fixe pas à lui seul une perte de rappel acceptable. Pour chaque KPI, donne
définition, dénominateur, cible, justification, donnée nécessaire et règle de décision.
Fixe une économie minimale qui justifie le filtre et une perte maximale de rappel
acceptable. Prévois trois verdicts : adopter le filtre, garder le témoin, données
insuffisantes. Chiffre ce dernier verdict d'avance : à partir des effectifs attendus,
indique la plus petite différence de rappel et de coût détectable, et déclare les
données insuffisantes si l'intervalle de confiance dépasse une largeur fixée à l'avance.

4. Construis une évaluation qu'un autre membre puisse reproduire.
Audite les champs XML avant de déclarer une classe évaluable. Distingue présence,
événement, acteur et geste visible. Garde ensemble les vues d'un même incident. Réserve
au développement tout clip déjà utilisé. Fige l'appariement événement–alerte, la
déduplication, et les règles pour abstentions, échecs et reprises. Une abstention
transmise à un humain consomme du temps de revue. Un incident entièrement filtré reste
dans le dénominateur du rappel.
Distingue la validité technique d'une citation (le PTS existe et correspond à une image
envoyée) du soutien visuel de l'affirmation. Pour le soutien visuel, fais noter un
échantillon par deux membres à l'aveugle (sans savoir quelle configuration l'a produit),
rapporte leur accord, et tranche les désaccords par une règle écrite d'avance.
Rapporte les effectifs, les désaccords appariés entre configurations et l'incertitude
adaptée à chaque métrique. Pour chaque incident manqué, identifie le premier étage
responsable, ou indique que l'attribution reste indéterminée. Construis la frontière
coût–rappel sur le développement sous contrainte de fausses alertes, puis rapporte les
configurations gelées sur le test.
Si les négatifs sont trop courts, donne à la fois le taux par fenêtre et le nombre
d'épisodes dédupliqués par heure observée. Toute projection quotidienne doit préciser
l'hypothèse d'activité du site. Nomme une source concrète de séquences négatives
longues, ses conditions d'usage et ce qu'elle permettrait de vérifier. Réserve le feu et
la généralisation aux sites réels à une validation sur des données adaptées.
Reproductibilité : une seule commande doit rejouer l'évaluation depuis les traces et la
spécification figée. Fige les dépendances, et ne mets aucune clé dans le dépôt.

5. Fais dépendre le business case du travail humain réellement évité.
Rapproche les appels des relevés du fournisseur. Sépare la dépense observée, les crédits
du cours et la projection aux tarifs de janvier 2027. Inclus les reprises, le coût du
calcul local du filtre sur le matériel disponible et la revue résiduelle. Sépare le coût
d'exploitation du temps d'intégration.
Propose un essai humain court, chronométré et contrebalancé : des cas comparables avec
et sans assistance, sans qu'une personne revoie le même incident, avec une mesure de
l'exactitude. Les participants ne doivent pas connaître les clips ni avoir réglé les
prompts : recrute hors de l'équipe si possible, sinon signale ce biais.
Présente le seuil de rentabilité et les hypothèses qui le font basculer, y compris la
part de scènes calmes sur un site réel. Source le coût d'un agent en Suisse, la charge
de surveillance et les résultats sur l'attention, en respectant le contexte des études.
Si le nombre de caméras réellement suivies reste inconnu, donne une analyse de
sensibilité.

6. Limite les recherches techniques à ce qui peut changer le choix.
Dans un tableau court, indique le rôle éventuel d'OpenCV, FFmpeg, YOLO/Ultralytics,
ByteTrack, pose, feu/fumée et CLIP/SigLIP, le défaut mesuré du filtre simple qui
justifierait chaque ajout, et la licence lorsqu'elle compte.
Pour Gemini 3.6 Flash, GPT-5.4 nano, Claude Haiku 5.5 et Claude Sonnet 5.5, vérifie
auprès du fournisseur l'identifiant, les entrées acceptées et le prix daté, y compris le
changement annoncé pour Gemini en janvier. Signale toute information non confirmée.
Pour la clé du cours, indique comment vérifier le payeur, le quota et l'usage autorisé.
Pour CAVIAR, vérifie les conditions d'usage et de citation, en particulier pour montrer
ses images dans la vidéo.
Pour un pilote suisse, appuie sur le PFPDT (edoeb.admin.ch) et Fedlex une courte analyse
propre au site : finalité, proportionnalité, information, conservation, accès, cloud,
transferts et éventuelle surveillance de salariés.

Plan de livraison
Termine par le plan de livraison du 27 novembre au 11 décembre. Attribue chacun des cinq
rôles à un livrable vérifiable, avec ses dépendances. Le filtre C1 et son évaluation
hors ligne C2 doivent être prêts pour le 2 décembre. Pour les 2 et 9 décembre, donne la
décision à prendre, la preuve minimale requise et la voie de repli. Réserve du temps au
tournage avec les cinq membres et au contrôle du code remis.
Termine par un storyboard de cinq minutes qui montre un incident, une décision d'agent,
ses preuves et le compromis économique mesuré, y compris l'économie du filtre par type
de scène. Si le filtre n'est pas retenu, la vidéo doit pouvoir expliquer dans quelles
scènes il échoue, combien il économise réellement et pourquoi l'équipe a retenu le
témoin.
