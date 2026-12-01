#!/usr/bin/env python3
"""Entraîne hors ligne les modèles de température par salle.

Depuis la racine du dépôt :
    python training/train_models.py
Les modèles validés sont écrits dans trained_models/.
"""
from __future__ import annotations
import datetime as dt
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from temperature_prediction import (  # noqa: E402
    features, historical_daily, historical_hourly_offsets, weather_daily,
)


def room_filename(room: str, run_stamp: str) -> str:
    slug = "".join(c.lower() if c.isalnum() else "_" for c in room).strip("_")[:48] or "salle"
    digest = hashlib.sha1(room.encode("utf-8")).hexdigest()[:8]
    return f"{slug}_{digest}_{run_stamp}.joblib"


def candidate_models():
    """Algorithmes comparés avec les mêmes données et les mêmes horizons."""
    from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor, RandomForestRegressor
    from sklearn.dummy import DummyRegressor
    return {
        "RandomForest": RandomForestRegressor(
            n_estimators=120, max_depth=8, min_samples_leaf=2,
            random_state=42, n_jobs=-1,
        ),
        "ExtraTrees": ExtraTreesRegressor(
            n_estimators=120, max_depth=8, min_samples_leaf=2,
            random_state=42, n_jobs=-1,
        ),
        "HistGradientBoosting": HistGradientBoostingRegressor(
            max_iter=120, max_leaf_nodes=15, l2_regularization=1.0,
            random_state=42,
        ),
        "Baseline moyenne": DummyRegressor(strategy="mean"),
    }


def evaluate_candidates(X, y):
    """Validation chronologique multi-horizons (1, 7, 14 et 30 jours)."""
    import numpy as np
    from sklearn.base import clone

    horizons = (1, 7, 14, 30)
    candidates = candidate_models()
    results = {name: {"horizons": {}, "mae_values": []} for name in candidates}
    for horizon in horizons:
        if len(y) - horizon < 10:
            continue
        split = len(y) - horizon
        for name, estimator in candidates.items():
            model = clone(estimator)
            model.fit(X[:split], y[:split])
            prediction = model.predict(X[split:])
            mae = float(np.mean(np.abs(prediction - y[split:])))
            results[name]["horizons"][str(horizon)] = {
                "mae_c": round(mae, 3),
                "train_days": int(split),
                "test_days": int(horizon),
            }
            results[name]["mae_values"].append(mae)

    comparable = [
        (sum(item["mae_values"]) / len(item["mae_values"]), name)
        for name, item in results.items() if item["mae_values"]
    ]
    if not comparable:
        return {}, None
    comparable.sort()
    selected = comparable[0][1]
    serialised = {}
    for name, item in results.items():
        values = item["mae_values"]
        if values:
            serialised[name] = {
                "mean_mae_c": round(sum(values) / len(values), 3),
                "horizons": item["horizons"],
            }
    return serialised, selected


def main() -> int:
    try:
        import numpy as np
        import joblib
        import sklearn
    except ImportError as exc:
        print(f"Dépendance manquante : {exc}. Installe backend/requirements.txt")
        return 2

    out = ROOT / "trained_models"
    rooms_dir = out / "rooms"
    rooms_dir.mkdir(parents=True, exist_ok=True)
    print("Lecture des températures historiques…")
    # Limiter strictement l'entraînement aux salles dont le code commence
    # par 03 ou 04 (3e et 4e étages).
    all_histories = historical_daily()
    histories = {
        room: series
        for room, series in all_histories.items()
        if str(room).strip().startswith(("03", "04"))
    }
    excluded_count = len(all_histories) - len(histories)
    print(f"Salles retenues (préfixes 03 et 04) : {len(histories)}")
    print(f"Salles des autres étages ignorées : {excluded_count}")
    if not histories:
        print("Aucune salle commençant par 03 ou 04 trouvée dans les données.")
        return 1

    all_days = [day for values in histories.values() for day in values]
    first, last = min(all_days), max(all_days)
    print(f"Récupération de l'archive météo Open-Meteo ({first} → {last})…")
    weather = weather_daily(first, last, False)

    trained_at = dt.datetime.now(dt.timezone.utc)
    run_stamp = trained_at.strftime("%Y%m%dT%H%M%SZ")
    manifest = {
        "version": 1,
        "trained_at": trained_at.isoformat(),
        "source": "ressources/temperature_clean.xlsx ou TEMPERATURE_CSV",
        "weather_source": "Open-Meteo Archive API",
        "history_start": first,
        "history_end": last,
        "algorithm": "Sélection automatique par MAE multi-horizons",
        "selection_metric": "MAE moyenne sur les horizons 1, 7, 14 et 30 jours",
        "validation_horizons_days": [1, 7, 14, 30],
        "model_comparison": {},
        "sklearn_version": sklearn.__version__,
        "features": ["temperature_2m_mean", "temperature_2m_max", "temperature_2m_min", "month", "weekday", "day_of_year_sin", "day_of_year_cos"],
        "rooms": {},
        "skipped_rooms": {},
        "monthly_weather": {
            str(month): [
                round(sum(row[i] for day, row in weather.items()
                          if dt.date.fromisoformat(day).month == month
                          and all(value is not None for value in row)) /
                      max(1, sum(1 for day, row in weather.items()
                                 if dt.date.fromisoformat(day).month == month
                                 and all(value is not None for value in row))), 2)
                for i in range(3)
            ]
            for month in range(1, 13)
        },
    }

    for room, series in sorted(histories.items()):
        rows = [(day, value) for day, value in series.items()
                if day in weather and all(v is not None for v in weather[day])]
        if len(rows) < 10:
            manifest["skipped_rooms"][room] = f"Seulement {len(rows)} jours avec météo complète (10 minimum)."
            print(f"- {room}: ignorée ({len(rows)} jours exploitables)")
            continue
        rows.sort(key=lambda item: item[0])
        X = np.asarray([features(day, weather) for day, _ in rows], dtype=float)
        y = np.asarray([value for _, value in rows], dtype=float)
        # Comparaison équitable des algorithmes sur les mêmes périodes futures.
        comparison, selected_algorithm = evaluate_candidates(X, y)
        if not selected_algorithm:
            manifest["skipped_rooms"][room] = "Historique insuffisant pour la validation multi-horizons."
            continue
        selected_metrics = comparison[selected_algorithm]
        horizon_metrics = selected_metrics["horizons"]
        metrics = {
            "mae_c": selected_metrics["mean_mae_c"],
            "horizons": horizon_metrics,
            "train_days": len(rows) - max(int(k) for k in horizon_metrics),
            "test_days": max(int(k) for k in horizon_metrics),
        }
        # Réentraînement du modèle gagnant sur tout l'historique disponible.
        model = candidate_models()[selected_algorithm]
        model.fit(X, y)
        manifest["model_comparison"][room] = {
            "selected_algorithm": selected_algorithm,
            "algorithms": comparison,
            "selection_metric": "MAE moyenne sur les horizons évalués",
        }
        filename = room_filename(room, run_stamp)
        target = rooms_dir / filename
        fd, tmp = tempfile.mkstemp(prefix=filename, suffix=".tmp", dir=rooms_dir)
        os.close(fd)
        try:
            joblib.dump(model, tmp)
            os.replace(tmp, target)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        manifest["rooms"][room] = {"file": f"rooms/{filename}",
            "algorithm": selected_algorithm,
            "training_days": len(rows), "metrics": metrics}
        print(f"- {room}: {selected_algorithm} sélectionné, MAE moyenne {metrics['mae_c']} °C")

    # Ne sauvegarder les profils horaires que pour les mêmes étages.
    profiles = historical_hourly_offsets()
    serial_profiles = {room: {str(hour): round(float(value), 5)
                              for hour, value in profile.items()}
                       for room, profile in profiles.items()
                       if str(room).strip().startswith(("03", "04"))}
    out.mkdir(parents=True, exist_ok=True)
    (out / "hourly_profiles.json").write_text(
        json.dumps(serial_profiles, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest_path = out / "manifest.json"
    tmp_manifest = out / "manifest.json.tmp"
    tmp_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_manifest, manifest_path)
    print(f"\nTerminé : {len(manifest['rooms'])} modèles sauvegardés dans {out}")
    print("Comparaison terminée : RandomForest, ExtraTrees, HistGradientBoosting et baseline moyenne.")
    print("Validation chronologique réalisée sur les horizons disponibles : 1, 7, 14 et 30 jours.")
    print("Les fichiers des entraînements précédents sont conservés ; le manifeste actif a été remplacé atomiquement.")
    if manifest["skipped_rooms"]:
        print(f"{len(manifest['skipped_rooms'])} salle(s) sans assez de données pour un modèle.")
    print("Relance le backend pour recharger le manifeste si celui-ci tournait déjà.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
