import os
import sqlite3

import numpy as np
import pandas as pd
import pytest

import config
import warehouse

CLES = [("dim_temps", "date_id"), ("dim_pays", "pays_id"),
        ("dim_produit", "produit_id"), ("dim_client", "client_id")]


@pytest.fixture(scope="module")
def ventes():
    return pd.read_csv(config.CLEAN / "ventes.csv", dtype={"code_produit": str},
                       parse_dates=["date_facture"])


@pytest.fixture(scope="module")
def marts():
    noms = ["dim_temps", "dim_pays", "dim_produit", "dim_client",
            "fait_ventes", "fait_annulations"]
    return {n: pd.read_csv(config.MARTS / f"{n}.csv", dtype={"code_produit": str}) for n in noms}


# --- Silver ---
def test_aucun_doublon(ventes):
    assert not ventes.duplicated().any()

def test_quantite_positive(ventes):
    assert (ventes["quantite"] > 0).all()

def test_prix_positif(ventes):
    assert (ventes["prix_unitaire"] > 0).all()

def test_montant_coherent(ventes):
    assert np.allclose(ventes["montant"], ventes["quantite"] * ventes["prix_unitaire"])

def test_client_renseigne(ventes):
    assert ventes["client_id"].notna().all()

def test_periode(ventes):
    assert ventes["date_facture"].min() >= pd.Timestamp("2010-12-01")
    assert ventes["date_facture"].max() < pd.Timestamp("2011-12-11")

def test_code_produit_valide(ventes):
    assert ventes["code_produit"].str.match(r"^\d{5}").all()


# --- Gold ---
def test_cles_etrangeres(marts):
    for fait in ("fait_ventes", "fait_annulations"):
        for dim, cle in CLES:
            if cle in marts[fait]:
                assert marts[fait][cle].isin(marts[dim][cle]).all(), f"{fait}.{cle} orpheline"

def test_cles_dimensions_uniques(marts):
    for dim, cle in CLES:
        assert marts[dim][cle].is_unique

def test_dim_temps_continue(marts):
    """Power BI exige un calendrier sans trou pour DATEADD."""
    d = pd.to_datetime(marts["dim_temps"]["date"])
    assert d.diff().dropna().eq(pd.Timedelta(days=1)).all()


def test_load_sqlite_recharge_et_reste_lisible(tmp_path, monkeypatch):
    db = tmp_path / "retail.db"
    monkeypatch.setattr(warehouse, "DB", db)
    marts = {
        "dim_temps": pd.DataFrame([{
            "date_id": 20101201, "date": "2010-12-01", "annee": 2010,
            "mois": 12, "annee_mois": "2010-12", "trimestre": 4,
        }]),
        "dim_pays": pd.DataFrame([{"pays_id": 1, "pays": "France"}]),
        "dim_produit": pd.DataFrame([{
            "produit_id": 1, "code_produit": "12345", "description": "PRODUIT",
        }]),
        "dim_client": pd.DataFrame([{"client_id": 1, "libelle": "Client 1"}]),
        "fait_ventes": pd.DataFrame([{
            "facture": "F1", "date_id": 20101201, "pays_id": 1,
            "produit_id": 1, "client_id": 1, "quantite": 1,
            "prix_unitaire": 2.5, "montant": 2.5,
        }]),
        "fait_annulations": pd.DataFrame(columns=[
            "facture", "date_id", "pays_id", "client_id", "montant",
        ]),
    }
    ventes = pd.DataFrame({"facture": ["F1"]})
    annulations = pd.DataFrame({"facture": pd.Series(dtype=str)})

    warehouse.load_sqlite(marts, ventes, annulations)
    warehouse.load_sqlite(marts, ventes, annulations)

    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        assert con.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert con.execute("PRAGMA foreign_key_check").fetchall() == []
        assert con.execute("SELECT COUNT(*) FROM fait_ventes").fetchone() == (1,)
        assert con.execute("SELECT COUNT(*) FROM annulations").fetchone() == (0,)
    finally:
        con.close()


# Valeurs de référence du vrai jeu de données (ignorées sur les données de démonstration)
@pytest.mark.skipif(bool(os.environ.get("RETAIL_SYNTHETIC")), reason="jeu de démonstration")
def test_kpi_de_controle(marts):
    ca = marts["fait_ventes"]["montant"].sum()
    assert ca == pytest.approx(10_246_820.87, abs=1)
    n_v = marts["fait_ventes"]["facture"].nunique()
    n_a = marts["fait_annulations"]["facture"].nunique()
    assert 100 * n_a / (n_a + n_v) == pytest.approx(16.25, abs=0.01)
