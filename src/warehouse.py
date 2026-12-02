"""Gold : modèle en étoile (6 tables), export CSV pour Power BI et chargement SQLite."""
import logging
import sqlite3

import pandas as pd

from config import DB, MARTS

log = logging.getLogger(__name__)
ORDRE = ["dim_temps", "dim_pays", "dim_produit", "dim_client",
         "fait_ventes", "fait_annulations"]


def _date_id(s: pd.Series) -> pd.Series:
    return s.dt.strftime("%Y%m%d").astype("int64")


def build_dim_temps(ventes, annulations):
    """Calendrier CONTINU : exigé par Power BI pour marquer une table de dates
    et pour DATEADD (le TP 4 en dépend). Distinct des dates de ventes = trous."""
    d0 = min(ventes["date_facture"].min(), annulations["date_facture"].min()).normalize()
    d1 = max(ventes["date_facture"].max(), annulations["date_facture"].max()).normalize()
    t = pd.DataFrame({"date": pd.date_range(d0, d1, freq="D")})
    t.insert(0, "date_id", _date_id(t["date"]))
    t["annee"], t["mois"] = t["date"].dt.year, t["date"].dt.month
    t["annee_mois"] = t["date"].dt.strftime("%Y-%m")
    t["trimestre"] = t["date"].dt.quarter
    return t


def build_dim_pays(ventes, annulations):
    pays = (pd.concat([ventes["pays"], annulations["pays"]]).dropna()
            .drop_duplicates().sort_values().reset_index(drop=True))
    return pd.DataFrame({"pays_id": range(1, len(pays) + 1), "pays": pays})


def _mode(s: pd.Series) -> str:
    m = s[s != ""].mode()
    return m.iat[0] if len(m) else "INCONNU"


def build_dim_produit(ventes):
    d = ventes.groupby("code_produit")["description"].agg(_mode).reset_index()
    d.insert(0, "produit_id", range(1, len(d) + 1))   # tri par code : ids stables
    return d


def build_dim_client(ventes, annulations):
    ids = sorted(set(ventes["client_id"]) | set(annulations["client_id"]) | {0})
    d = pd.DataFrame({"client_id": ids})
    d["libelle"] = d["client_id"].map(lambda i: "Client inconnu" if i == 0 else f"Client {i}")
    return d


def _cle(serie, dim, nom_col, nom_id, table):
    """Traduit une clé naturelle en clé technique ; refuse toute clé orpheline."""
    res = serie.map(dict(zip(dim[nom_col], dim[nom_id])))
    if res.isna().any():
        raise ValueError(f"{table} : {res.isna().sum()} lignes sans correspondance sur {nom_col}")
    return res.astype("int64")


def build_fait_ventes(ventes, dim_pays, dim_produit):
    """Grain : une ligne de facture."""
    return pd.DataFrame({
        "facture": ventes["facture"],
        "date_id": _date_id(ventes["date_facture"]),
        "pays_id": _cle(ventes["pays"], dim_pays, "pays", "pays_id", "fait_ventes"),
        "produit_id": _cle(ventes["code_produit"], dim_produit, "code_produit",
                           "produit_id", "fait_ventes"),
        "client_id": ventes["client_id"],
        "quantite": ventes["quantite"],
        "prix_unitaire": ventes["prix_unitaire"],
        "montant": ventes["montant"],
    }).reset_index(drop=True)


def build_fait_annulations(annulations, dim_pays):
    """Grain : une facture annulée (autre grain que fait_ventes)."""
    return pd.DataFrame({
        "facture": annulations["facture"],
        "date_id": _date_id(annulations["date_facture"]),
        "pays_id": _cle(annulations["pays"], dim_pays, "pays", "pays_id", "fait_annulations"),
        "client_id": annulations["client_id"],
        "montant": annulations["montant"],
    }).reset_index(drop=True)


def build_marts(ventes, annulations) -> dict:
    dim_temps = build_dim_temps(ventes, annulations)
    dim_pays = build_dim_pays(ventes, annulations)
    dim_produit = build_dim_produit(ventes)
    dim_client = build_dim_client(ventes, annulations)
    marts = {
        "dim_temps": dim_temps, "dim_pays": dim_pays,
        "dim_produit": dim_produit, "dim_client": dim_client,
        "fait_ventes": build_fait_ventes(ventes, dim_pays, dim_produit),
        "fait_annulations": build_fait_annulations(annulations, dim_pays),
    }
    for nom in ORDRE:
        log.info("mart %s : %d lignes", nom, len(marts[nom]))
    return marts


def _export(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for c in out.select_dtypes("datetime").columns:
        out[c] = out[c].dt.strftime("%Y-%m-%d")      # ISO : lu partout, y compris Power BI
    return out


def save_marts_csv(marts: dict) -> None:
    MARTS.mkdir(parents=True, exist_ok=True)
    for nom in ORDRE:
        _export(marts[nom]).to_csv(MARTS / f"{nom}.csv", index=False)
    log.info("6 CSV écrits dans %s", MARTS)


DDL = """
CREATE TABLE dim_temps (date_id INTEGER PRIMARY KEY, date TEXT NOT NULL UNIQUE,
    annee INTEGER, mois INTEGER, annee_mois TEXT, trimestre INTEGER);
CREATE TABLE dim_pays (pays_id INTEGER PRIMARY KEY, pays TEXT NOT NULL UNIQUE);
CREATE TABLE dim_produit (produit_id INTEGER PRIMARY KEY,
    code_produit TEXT NOT NULL UNIQUE, description TEXT);
CREATE TABLE dim_client (client_id INTEGER PRIMARY KEY, libelle TEXT NOT NULL);
CREATE TABLE fait_ventes (
    vente_id INTEGER PRIMARY KEY AUTOINCREMENT,
    facture TEXT NOT NULL, date_id INTEGER NOT NULL, pays_id INTEGER NOT NULL,
    produit_id INTEGER NOT NULL, client_id INTEGER NOT NULL,
    quantite INTEGER NOT NULL, prix_unitaire REAL NOT NULL, montant REAL NOT NULL,
    FOREIGN KEY (date_id) REFERENCES dim_temps(date_id),
    FOREIGN KEY (pays_id) REFERENCES dim_pays(pays_id),
    FOREIGN KEY (produit_id) REFERENCES dim_produit(produit_id),
    FOREIGN KEY (client_id) REFERENCES dim_client(client_id));
CREATE TABLE fait_annulations (
    annulation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    facture TEXT NOT NULL UNIQUE, date_id INTEGER NOT NULL, pays_id INTEGER NOT NULL,
    client_id INTEGER NOT NULL, montant REAL NOT NULL,
    FOREIGN KEY (date_id) REFERENCES dim_temps(date_id),
    FOREIGN KEY (pays_id) REFERENCES dim_pays(pays_id),
    FOREIGN KEY (client_id) REFERENCES dim_client(client_id));
CREATE INDEX idx_fv_date ON fait_ventes(date_id);
CREATE INDEX idx_fv_pays ON fait_ventes(pays_id);
CREATE INDEX idx_fv_produit ON fait_ventes(produit_id);
CREATE INDEX idx_fv_client ON fait_ventes(client_id);
"""


def load_sqlite(marts: dict, ventes: pd.DataFrame, annulations: pd.DataFrame) -> None:
    """Reconstruction dans un fichier temporaire vérifié, puis publication atomique."""
    DB.parent.mkdir(parents=True, exist_ok=True)
    tmp = DB.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    try:
        con.execute("PRAGMA foreign_keys = ON")
        con.executescript(DDL)
        for nom in ORDRE:                      # dimensions d'abord, faits ensuite
            _export(marts[nom]).to_sql(nom, con, if_exists="append", index=False,
                                       chunksize=50_000)
        ventes.to_sql("ventes", con, if_exists="replace", index=False)       # silver,
        annulations.to_sql("annulations", con, if_exists="replace", index=False)  # pour le SQL de la partie 2
        if con.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError("clés étrangères orphelines dans SQLite")
        if con.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise RuntimeError("intégrité SQLite invalide avant publication")
        con.commit()
    finally:
        con.close()

    if DB.exists():
        existing = sqlite3.connect(DB)
        try:
            existing.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
            existing.execute("PRAGMA journal_mode = DELETE").fetchone()
        finally:
            existing.close()
        sidecars = [DB.with_name(DB.name + suffix) for suffix in ("-journal", "-wal", "-shm")]
        remaining = [str(path) for path in sidecars if path.exists()]
        if remaining:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(f"journaux SQLite encore présents, publication annulée : {remaining}")

    tmp.replace(DB)
    log.info("SQLite reconstruit : %s", DB)
