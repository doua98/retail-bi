"""Configuration centrale : chemins et seuils (un seul endroit à modifier)."""
import os
from pathlib import Path

# Chemins absolus : le pipeline marche quel que soit le dossier de lancement
# (piège classique des planificateurs de tâches).
BASE = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("RETAIL_DATA_DIR", BASE / "data"))
RAW, CLEAN, MARTS = DATA / "raw", DATA / "clean", DATA / "marts"
RAW_CSV = RAW / "online_retail.csv"
DB = DATA / "retail.db"
LOGS = BASE / "logs"

URL = "https://archive.ics.uci.edu/static/public/352/online+retail.zip"

# Attendu après nettoyage : 522 504 ventes. En dessous du seuil, on s'arrête.
MIN_VENTES = int(os.environ.get("RETAIL_MIN_VENTES", 500_000))