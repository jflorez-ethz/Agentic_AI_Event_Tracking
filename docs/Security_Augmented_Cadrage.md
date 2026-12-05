# Security, Augmented — Project framing and direction

Note de cadrage proposée, 27 novembre 2026. Base de discussion, non décision collective.

## 1. Point de départ

Security, Augmented est un projet ETH Zürich du cours Building Agentic AI Systems for Industry Transformation. L'équipe de cinq personnes cherche à démontrer une transformation concrète du travail des professionnels de la sécurité grâce à l'IA agentique. Le rendu du code et de la vidéo de cinq minutes est prévu le 11 décembre ; la présentation des projets sélectionnés, le 16 décembre.

Le document du 20 novembre, *Security, Augmented: project concept and work plan*, propose une couche intelligente sur les CCTV existantes : détection, vérification des alertes, recherche vidéo à la demande, rapports et mémoire du site. Les rondes virtuelles sont optionnelles (pp. 7–9). Le document du 26 novembre, *One plan from five explorations*, propose de réunir les prototypes de perception vidéo et de triage contextualisé, de construire un trigger économique et de mesurer la chaîne commune (slides 9–14). Il reporte notamment la recherche avancée et le tracking, et met en avant les Standing Orders.

Cette évolution est utile : elle s'appuie sur des essais plutôt que sur une architecture purement théorique. Elle risque toutefois de réduire la vision du produit au traitement d'alertes déjà produites. Le plan cible prévoit bien leur détection en amont ; il ne faut donc pas caricaturer ce plan comme un simple classificateur d'alertes.

## 2. Problème industriel et objectif

Un opérateur peut devoir surveiller plusieurs caméras, reconnaître les événements pertinents, interpréter leur signification selon les règles du site, rechercher des preuves et rédiger des rapports. L'attention humaine est limitée ; la surveillance répétitive mobilise du temps qui pourrait être consacré à des interventions ou à des investigations. L'analyse exhaustive des images par un modèle multimodal coûteux risque, quant à elle, de rendre l'automatisation économiquement non viable.

L'objectif est d'augmenter les capacités de l'opérateur, pas de présupposer sa suppression. Il s'agit de faciliter son travail, de réduire les tâches répétitives et d'améliorer, si les mesures le confirment, la fiabilité de la surveillance. L'humain conserve les décisions d'intervention et peut vérifier ou contester les conclusions.

**Problem statement:** How can we augment human CCTV operators through cost-effective, context-aware monitoring of multiple camera streams, selectively invoking agentic reasoning to investigate security-relevant events and deliver timely, actionable, evidence-grounded information, while reducing routine workload and maintaining or improving operational reliability?

## 3. Principe architectural

La surveillance doit être continue, mais le raisonnement agentique doit être sélectif. L'analogie avec l'attention d'un garde est une inspiration fonctionnelle, pas une affirmation sur le fonctionnement exact de la cognition humaine.

- **Observation permanente (Rest)** : traitement local économique, état minimal par caméra, contrôle du mouvement et de changements persistants, checkpoints périodiques. Une absence de mouvement n'est pas une preuve de normalité. Un état de référence doit éviter d'absorber silencieusement un objet abandonné ou une personne immobile. Détecter et signaler également les flux indisponibles.
- **Attention sélective (Look)** : sélectionner une fenêtre avec tampon avant/après ; première perception multimodale économique ; fusionner les déclenchements redondants. La politique peut dépendre de la zone, de l'horaire et des risques, sans supprimer les garde-fous critiques. Le trigger computationnel n'est pas une alerte humaine.
- **Investigation (Investigate)** : mobiliser les agents existants lorsque le contexte, le risque ou l'incertitude le justifient. Ils choisissent les outils et preuves à consulter : clip antérieur, nouvelles images, autre caméra pertinente, procédure, registre d'accès ou planning. Des limites de temps, de coût et de nombre d'appels encadrent les boucles. Une urgence peut être signalée avant la fin du rapport.
- **Restitution** : journaliser les événements pertinents, prioriser les alertes et fournir un descriptif, une chronologie, des preuves horodatées, la règle concernée et les incertitudes. Permettre des questions de suivi sur le dossier, sans exiger un moteur de recherche global pour le MVP.

Les méthodes de filtrage, modèles, fréquences et seuils sont des hypothèses à comparer, non des choix démontrés. Un filtre trop restrictif crée des faux négatifs irrécupérables en aval ; un filtre trop permissif annule les économies. Une couche bon marché n'a pas besoin d'être agentique.

## 4. Connaissance du site

Le système doit connaître la configuration des caméras et des zones, les horaires, activités attendues, exceptions, procédures, niveaux de gravité et, si disponibles, registres pertinents. Les données doivent être datées et leurs sources identifiables. Une présence à 02:00 peut avoir une signification différente dans un hôpital et dans des bureaux fermés ; une activité habituelle n'est pas nécessairement autorisée. Un badge valide ne prouve pas à lui seul l'identité de la personne visible ni l'absence d'incident. Une information manquante doit rester inconnue.

Le contexte intervient dans le triage et potentiellement dans la politique d'attention. Les Standing Orders constituent une extension utile : proposer des règles à partir des retours humains, les faire approuver, les tester sur des cas indépendants et permettre leur révocation. Elles ne doivent jamais contourner les exigences d'escalade critique. L'apprentissage automatique de la normalité n'est pas requis pour le MVP.

## 5. Valeur spécifique de l'IA agentique

Conserver une architecture multi-agent, exigence pédagogique. Une organisation possible réutilise Investigation (choix dynamique des preuves et contextualisation), Verification (contestation des hypothèses, nouvelle inspection visuelle si nécessaire) et Reporting (synthèse fondée sur les preuves), avec le triage intégré ou orchestré via le travail de Joshua. Les rôles exacts doivent être convenus avec l'équipe ; ne pas ajouter des agents simplement pour leur nombre. Partager un état d'enquête et une provenance des preuves. Les agents doivent pouvoir choisir des actions différentes selon le cas, plutôt que suivre uniquement une chaîne fixe de prompts.

Comparer à un système utilisant la même perception avec des règles fixes, afin d'isoler la valeur du raisonnement agentique. Un rapport bien écrit ne suffit pas : il doit être factuellement correct et utile à la décision.

## 6. État des preuves au 26 novembre

D'après les slides 6–9 : le prototype CAVIAR a remonté 3/3 chutes mais seulement 3/5 événements critiques sur les clips jamais vus, dont 0/2 événements d'objet. Les 126/126 citations pointent vers des frames existantes sur les deux ensembles ; cela ne démontre pas que toutes les affirmations sont correctes. La latence médiane rapportée est de 63 à 135 secondes ; le coût extrapolé de l'analyse de toute la vidéo atteint environ 8 500 USD par caméra et par mois sur les clips jamais vus.

Le CCTV Playground conserve 10/10 événements réels sur 17 alertes, avec 14/17 verdicts corrects, environ 22–25 secondes et 0,01 USD par alerte. Son détecteur de substitution lit les annotations ; ce résultat est donc conditionnel aux alertes fournies. Les deux prototypes utilisent des données et protocoles distincts. La chaîne intégrée, les coûts réels de filtrage et le gain de temps humain restent à valider. Les Standing Orders sont proposées, non démontrées.

## 7. Évaluation et business case

Mesurer sur des séquences continues incluant des périodes normales, avec un jeu commun, annotations indépendantes, séparation développement/test et réglages gelés avant le test. Ne jamais fournir les labels au système en fonctionnement. Tester événements brefs, statiques, petits objets, occultations, changements d'éclairage et simultanéité des événements.

Comparer C0 (analyse systématique par fenêtres), C1 (motion trigger) et C2 (motion trigger + checkpoints), avec perception et agents identiques en aval. Tester séparément l'apport du contexte à la sélection, puis celui des agents face aux règles fixes. Mesurer les incidents récupérés uniquement par les checkpoints et leur coût marginal. C0 n'est pas une vérité terrain.

| Mesure | Définition / intérêt |
|---|---|
| Recall end-to-end par famille | Incidents annotés effectivement transmis / tous les incidents pertinents, y compris ceux ratés par le trigger |
| Faux positifs | Fausses alertes humaines par caméra-heure ; déduplication définie à l'avance |
| Latence | Début de l'événement jusqu'à l'alerte exploitable ; médiane et percentiles, incidents manqués séparés |
| Coût | Détection, appels, tokens, stockage et calcul par caméra-heure ; coûts d'exploitation extrapolés séparément |
| Effort humain | Temps de surveillance active, revue des alertes, recherche et correction des rapports ; éviter le double comptage |
| Qualité des preuves | Exactitude des affirmations, support visuel réel, complétude, incertitudes et utilité pour l'opérateur |
| Efficacité de sélection | Part de vidéo envoyée au VLM, nombre d'appels et taux de récupération des incidents |

Les cibles du groupe (50 % de réduction d'alertes pour la démonstration, 30 s, 70 % de réduction de temps de reporting, garde-fou de 90 % par famille) sont des propositions, pas des résultats. Réconcilier explicitement le garde-fou de 90 % avec l'exigence de ne perdre aucun événement critique. La réduction d'alertes dépend de la proportion de faux positifs initiale.

Le business case doit relier les heures effectivement libérées au coût horaire chargé, déduire le coût complet de la solution et proposer des scénarios de charge. Distinguer capacité libérée et économies salariales réalisées. Une baisse de 50 % des alertes n'implique pas une baisse de 50 % des heures de surveillance. Des essais avec des coéquipiers sont utiles mais ne remplacent pas une validation auprès de professionnels. Sans pilote réel, ne pas annoncer la suppression d'un poste.

## 8. Priorités jusqu'au rendu

Conserver la répartition existante : Chris (perception/trigger), Joshua (intégration et contexte/interface), Roy (données), Julian (validation), Ziyi avec Roy (business case). D'ici au 2 décembre, stabiliser interfaces, dataset et scoring ; d'ici au 9 décembre, intégrer et tester les baselines, mesurer les coûts et l'effort humain ; avant le 11 décembre, figer les résultats et enregistrer la vidéo avec les cinq membres. Le 16 décembre est une présentation éventuelle, pas la date de remise du code.

Priorité : chaîne vidéo-vers-opérateur sans accès aux labels, alertes contextualisées, investigation et vérification visuelles, rapports exploitables, tests de sélection et valeur agentique. Reporter Marengo, tracking avancé et apprentissage autonome ; n'intégrer les Standing Orders que si la chaîne centrale est fiable et le temps suffisant. Préserver la confidentialité, l'absence d'identification biométrique, la rétention limitée et la validation humaine. Les règles juridiques exactes nécessitent une vérification avant déploiement.

## 9. Positionnement produit proposé

Security, Augmented helps security operators monitor multiple CCTV streams through low-cost continuous observation and selective, context-aware agentic investigation. It surfaces relevant events with verifiable evidence and concise reports, allowing operators to focus on informed decisions and interventions rather than routine screen monitoring.

## Sources internes

- *Security, Augmented: project concept and work plan*, 20 novembre 2026, pp. 1, 4–10.
- *Security, augmented — One plan from five explorations*, 26 novembre 2026, slides 3–14, 17–25.
- Discussion de cadrage du 27 novembre : augmentation humaine, attention sélective, distinction trigger/alerte et calendrier de rendu.

Aucune nouvelle expérience ni vérification externe n'a été réalisée pour cette note.
