"""Sauvegarde : exporte chaque onglet du Sheet en CSV (stockage persistant = Google Sheets ; ceci est une copie de sécurité)."""
import csv
import os
from datetime import datetime, timezone
from database.google_sheets import Backend
from database.schemas import SHEETS


def export_backend(backend: Backend, out_dir: str) -> list[str]:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    folder = os.path.join(out_dir, stamp)
    os.makedirs(folder, exist_ok=True)
    paths = []
    for tab, header in SHEETS.items():
        try:
            rows = backend.read_all(tab)
        except Exception:  # noqa: BLE001  (onglet absent : on continue avec les autres)
            continue
        path = os.path.join(folder, f"{tab}.csv")
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
        paths.append(path)
    return paths
