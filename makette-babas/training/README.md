# Entraînement des modèles de température

Ce dossier contient les scripts d'entraînement, séparés du démarrage de l'application.

Depuis la racine du projet, après installation des dépendances backend :

```powershell
# Windows
backend/.venv/Scripts/python.exe training/train_models.py

# Ou, si Python est installé dans le PATH
python training/train_models.py
```

Le script lit en priorité le fichier défini par `TEMPERATURE_CSV` (par exemple
`ressources/temperature_clean.csv`), sinon `ressources/temperature_clean.xlsx`, récupère les observations météo historiques auprès d'Open-Meteo,
ne conserve que les salles dont le code commence par `03` ou `04` (3e et 4e
étages). Toutes les autres salles sont ignorées. Pour chaque salle disposant
d'au moins 10 journées exploitables, le script compare quatre candidats :
`RandomForest`, `ExtraTrees`, `HistGradientBoosting` et une baseline
`Baseline moyenne`. L'évaluation est chronologique et porte sur les horizons
de 1, 7, 14 et 30 jours. L'algorithme retenu pour chaque salle est celui qui
obtient la plus faible MAE moyenne sur les horizons évalués. Le modèle choisi
est ensuite réentraîné sur tout l'historique disponible pour cette salle.
Les profils horaires sauvegardés sont également limités à ces deux étages.
Les modèles sont enregistrés dans `trained_models/`. Les modèles précédents
sont conservés ; le manifeste actif est remplacé uniquement lorsque le nouvel
entraînement est terminé.

L'application ne lance jamais ce script automatiquement. Au démarrage du backend,
elle charge en mémoire les modèles `.joblib` référencés par `trained_models/manifest.json`.
Les demandes de prédiction réutilisent ces modèles sans réentraînement. Si un modèle
individuel manque, la prédiction utilise la moyenne des 21 dernières journées connues
(ou moins si l'historique est court).

Pour réentraîner après ajout de mesures, relancer la commande. Le manifeste n'est
mis à jour qu'à la fin de l'entraînement. Les fichiers `.joblib` doivent provenir
d'une source de confiance : leur chargement peut exécuter du code.


Les moyennes météo mensuelles sont également calculées pendant l'entraînement et
enregistrées dans `trained_models/manifest.json`. Ainsi, une prédiction à plus de
15 jours n'effectue pas de téléchargement d'archive pluriannuelle.
Les réponses météo unitaires sont mises en cache dans `trained_models/weather_cache/`.

## Reproductibilité de l'entraînement livré

Le manifeste livré avec le projet indique un historique d'entraînement allant
du **1er janvier au 30 juin 2026** (`history_start: 2026-01-01`,
`history_end: 2026-06-30`). Les modèles enregistrés ont donc été entraînés sur
un historique complet de six mois. Le fichier `ressources/temperature_clean.xlsx`
fourni dans le projet ne contient qu'une partie du mois de janvier : il ne
permet pas, à lui seul, de reproduire cet entraînement.

Pour reproduire exactement l'expérience ayant produit les modèles livrés,
il faut conserver et fournir les **six CSV mensuels** de janvier à juin 2026
qui ont servi de source à l'entraînement, puis configurer `TEMPERATURE_CSV`
ou placer les fichiers dans `ressources/` selon le mécanisme de chargement.
Conserver également le manifeste livré et les dépendances utilisées. Sans ces
six fichiers sources (et leurs contenus exacts), l'expérience d'entraînement
ne peut pas être reproduite à l'identique.
