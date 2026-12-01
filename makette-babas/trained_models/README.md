# Modèles entraînés, comparaison et validation

Depuis la racine du projet, lancer :

```bash
pip install -r backend/requirements.txt
python training/train_models.py
```

Le script entraîne les modèles pour les salles des étages 03 et 04 et réalise
automatiquement une comparaison reproductible entre :

- Random Forest ;
- Extra Trees ;
- HistGradientBoosting ;
- une baseline qui prédit la moyenne d'entraînement.

Les algorithmes sont évalués sur les mêmes découpages chronologiques, avec des
tests sur les 1, 7, 14 et 30 derniers jours disponibles (lorsque l'historique
le permet). La métrique utilisée est la MAE en degrés Celsius. Pour chaque
salle, l'algorithme ayant la plus faible MAE moyenne sur les horizons évalués
est sélectionné, puis réentraîné sur tout l'historique disponible.

Le manifeste `manifest.json` contient :
- le modèle retenu par salle ;
- les scores MAE de chaque algorithme ;
- les scores détaillés par horizon ;
- les dates et volumes d'entraînement/test.

Le tableau de bord « Prédiction thermique » affiche ces résultats dans la
section « Comparaison et validation des modèles ». Après une nouvelle exécution
du script, redémarrer le backend pour recharger le manifeste.

Les modèles `.joblib`, le manifeste et les profils horaires sont générés à cet
emplacement. Ne déplace pas les fichiers séparément : le backend attend cette
structure.
