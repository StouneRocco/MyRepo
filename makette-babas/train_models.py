#!/usr/bin/env python3
"""Point d'entrée pratique pour l'entraînement et l'évaluation des modèles."""
from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(
        str(Path(__file__).resolve().parent / "training" / "train_models.py"),
        run_name="__main__",
    )
