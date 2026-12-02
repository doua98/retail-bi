"""Extraction et transformation : Bronze -> Silver."""
import io
import logging
import zipfile

import pandas as pd
import requests

from config import CLEAN, RAW, RAW_CSV, URL

log = logging.getLogger(__name__)
DTYPES = {"InvoiceNo": str, "StockCode": str}  # codes lus en texte (ex. 85123A)


def _telecharger() -> pd.DataFrame:
    log.info("téléchargement : %s", URL)
    r = requests.get(URL, timeout=120)
    r.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        nom = next(n for n in z.namelist() if n.lower().endswith(".xlsx"))
        return pd.read_excel(io.BytesIO(z.read(nom)), dtype=DTYPES)


def extract() -> pd.DataFrame:
    """Bronze : télécharge une seule fois, puis relit toujours le CSV brut."""
    RAW.mkdir(parents=True, exist_ok=True)
    if not RAW_CSV.exists() or RAW_CSV.stat().st_size == 0:
        df = _telecharger()
        tmp = RAW_CSV.with_suffix(".tmp")      # écriture atomique : jamais
        df.to_csv(tmp, index=False)            # de fichier brut à moitié écrit
        tmp.replace(RAW_CSV)
        log.info("Bronze écrit : %d lignes", len(df))
    df = pd.read_csv(RAW_CSV, dtype=DTYPES, parse_dates=["InvoiceDate"])
    log.info("extract : %d lignes lues (%s)", len(df), RAW_CSV.name)
    return df


def transform(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Silver : nettoyage du TP 1.2, une ligne de log par décision."""
    n = len(df)
    df = df.drop_duplicates()
    log.info("doublons retirés : %d (reste %d)", n - len(df), len(df))

    est_annul = df["InvoiceNo"].str.startswith("C", na=False)
    annul, v = df[est_annul], df[~est_annul]
    log.info("annulations mises de côté : %d (reste %d ventes)", len(annul), len(v))

    n = len(v)
    v = v[(v["Quantity"] > 0) & (v["UnitPrice"] > 0)]
    log.info("quantité/prix invalides retirés : %d (reste %d)", n - len(v), len(v))

    n = len(v)
    # Commence par 5 chiffres : garde 85123A, écarte POST, DOT, BANK CHARGES...
    v = v[v["StockCode"].str.strip().str.match(r"^\d{5}", na=False)]
    log.info("codes techniques retirés : %d (reste %d)", n - len(v), len(v))

    ventes = pd.DataFrame({
        "facture": v["InvoiceNo"],
        "code_produit": v["StockCode"].str.strip(),
        "description": (v["Description"].fillna("").astype(str)
                        .str.upper().str.replace(r"\s+", " ", regex=True).str.strip()),
        "quantite": v["Quantity"],
        "prix_unitaire": v["UnitPrice"],
        "date_facture": v["InvoiceDate"],
        "client_id": v["CustomerID"].fillna(0).astype("int64"),   # 0 = client inconnu
        "pays": v["Country"],
    })
    ventes["montant"] = ventes["quantite"] * ventes["prix_unitaire"]
    log.info("clients inconnus (id 0) conservés : %d lignes",
             (ventes["client_id"] == 0).sum())

    a = annul.assign(client_id=annul["CustomerID"].fillna(0).astype("int64"),
                     montant=annul["Quantity"] * annul["UnitPrice"])
    annulations = (a.groupby("InvoiceNo", as_index=False)         # 1 ligne / facture
                   .agg(date_facture=("InvoiceDate", "min"),
                        client_id=("client_id", "first"),
                        pays=("Country", "first"),
                        montant=("montant", "sum"))
                   .rename(columns={"InvoiceNo": "facture"}))
    log.info("transform : %d ventes, %d factures annulées", len(ventes), len(annulations))
    return ventes, annulations


def save_silver(ventes: pd.DataFrame, annulations: pd.DataFrame) -> None:
    CLEAN.mkdir(parents=True, exist_ok=True)
    ventes.to_csv(CLEAN / "ventes.csv", index=False)
    annulations.to_csv(CLEAN / "annulations.csv", index=False)
    log.info("silver écrit dans %s", CLEAN)
