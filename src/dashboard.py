"""Tableau de bord Streamlit connecté aux tables Gold de SQLite."""
import sqlite3
from contextlib import closing
from datetime import date

import pandas as pd
import streamlit as st

import config


st.set_page_config(page_title="Retail BI", page_icon="📊", layout="wide")

st.markdown(
    """
    <style>
    :root {
        --retail-ink: #172b4d;
        --retail-muted: #68778c;
        --retail-accent: #1d7a83;
        --retail-border: #e3e9f1;
        --retail-canvas: #f5f7fb;
    }

    .stApp {
        background: var(--retail-canvas);
        color: var(--retail-ink);
    }

    .block-container {
        max-width: 1400px;
        padding-top: 2rem;
        padding-bottom: 3rem;
    }

    h1 {
        color: var(--retail-ink);
        font-weight: 750;
        letter-spacing: -0.035em;
    }

    h2, h3 {
        color: #263d5a;
        font-weight: 650;
    }

    [data-testid="stCaptionContainer"] {
        color: var(--retail-muted);
    }

    [data-testid="stSidebar"] {
        background: #ffffff;
        border-right: 1px solid var(--retail-border);
    }

    [data-testid="stMetric"] {
        min-height: 105px;
        justify-content: center;
        padding: 1rem 1.15rem;
        background: #ffffff;
        border: 1px solid var(--retail-border);
        border-radius: 12px;
        box-shadow: 0 2px 8px rgba(23, 43, 77, 0.045);
    }

    [data-testid="stMetricLabel"] p {
        color: var(--retail-muted);
        font-size: 0.9rem;
    }

    [data-testid="stMetricValue"] {
        color: var(--retail-accent);
        font-weight: 700;
    }

    [data-testid="stVerticalBlockBorderWrapper"] {
        background: #ffffff;
        border-color: var(--retail-border);
        border-radius: 14px;
        box-shadow: 0 2px 8px rgba(23, 43, 77, 0.04);
    }

    .stButton > button {
        border: 1px solid var(--retail-border);
        border-radius: 8px;
        color: var(--retail-ink);
        font-weight: 600;
        transition: border-color 120ms ease, color 120ms ease;
    }

    .stButton > button:hover {
        border-color: var(--retail-accent);
        color: var(--retail-accent);
    }

    @media (max-width: 700px) {
        .block-container {
            padding: 1.25rem 1rem 2rem;
        }

        [data-testid="stMetricValue"] {
            font-size: 1.25rem;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _connect() -> sqlite3.Connection:
    return sqlite3.connect(f"file:{config.DB.as_posix()}?mode=ro", uri=True)


@st.cache_data(ttl=300)
def load_filter_options() -> tuple[list[str], str, str]:
    with closing(_connect()) as con:
        countries = pd.read_sql_query(
            "SELECT pays FROM dim_pays ORDER BY pays", con
        )["pays"].tolist()
        dates = pd.read_sql_query(
            "SELECT MIN(date) AS debut, MAX(date) AS fin FROM dim_temps", con
        ).iloc[0]
    return countries, dates["debut"], dates["fin"]


def _where_clause(
    debut: date, fin: date, countries: tuple[str, ...]
) -> tuple[str, list[str]]:
    conditions = ["t.date >= ?", "t.date <= ?"]
    params = [debut.isoformat(), fin.isoformat()]
    if countries:
        placeholders = ", ".join("?" for _ in countries)
        conditions.append(f"p.pays IN ({placeholders})")
        params.extend(countries)
    return " AND ".join(conditions), params


@st.cache_data(ttl=300)
def load_dashboard_data(
    debut: date, fin: date, countries: tuple[str, ...]
) -> dict[str, pd.DataFrame]:
    where, params = _where_clause(debut, fin, countries)
    with closing(_connect()) as con:
        ventes = """
            FROM fait_ventes AS f
            JOIN dim_temps AS t ON t.date_id = f.date_id
            JOIN dim_pays AS p ON p.pays_id = f.pays_id
            WHERE {where}
        """.format(where=where)
        annulations = """
            FROM fait_annulations AS a
            JOIN dim_temps AS t ON t.date_id = a.date_id
            JOIN dim_pays AS p ON p.pays_id = a.pays_id
            WHERE {where}
        """.format(where=where)
        return {
            "kpis": pd.read_sql_query(
                f"""
                SELECT COALESCE(SUM(f.montant), 0) AS chiffre_affaires,
                       COUNT(DISTINCT f.facture) AS factures,
                       COALESCE(SUM(f.quantite), 0) AS unites
                {ventes}
                """,
                con,
                params=params,
            ),
            "annulations": pd.read_sql_query(
                f"""
                SELECT COUNT(*) AS factures_annulees,
                       COALESCE(SUM(ABS(a.montant)), 0) AS montant_annule
                {annulations}
                """,
                con,
                params=params,
            ),
            "mensuel": pd.read_sql_query(
                f"""
                SELECT t.annee_mois AS mois, SUM(f.montant) AS chiffre_affaires
                {ventes}
                GROUP BY t.annee_mois
                ORDER BY t.annee_mois
                """,
                con,
                params=params,
            ),
            "pays": pd.read_sql_query(
                f"""
                SELECT p.pays, SUM(f.montant) AS chiffre_affaires
                {ventes}
                GROUP BY p.pays
                ORDER BY chiffre_affaires DESC
                LIMIT 10
                """,
                con,
                params=params,
            ),
            "produits": pd.read_sql_query(
                f"""
                SELECT pr.code_produit, pr.description,
                       SUM(f.quantite) AS unites,
                       SUM(f.montant) AS chiffre_affaires
                FROM fait_ventes AS f
                JOIN dim_temps AS t ON t.date_id = f.date_id
                JOIN dim_pays AS p ON p.pays_id = f.pays_id
                JOIN dim_produit AS pr ON pr.produit_id = f.produit_id
                WHERE {where}
                GROUP BY pr.code_produit, pr.description
                ORDER BY chiffre_affaires DESC
                LIMIT 10
                """,
                con,
                params=params,
            ),
        }


def _euros(value: float) -> str:
    return f"{value:,.2f} €".replace(",", " ").replace(".", ",")


def _entier(value: float) -> str:
    return f"{int(value):,}".replace(",", " ")


st.title("Retail BI")
st.caption("Analyse des ventes et des annulations — données Gold de SQLite")

if not config.DB.exists():
    st.error("La base SQLite est absente. Exécutez d’abord le pipeline BI.")
    st.stop()

countries, first_day, last_day = load_filter_options()
if not first_day or not last_day:
    st.error("La dimension calendrier ne contient aucune date.")
    st.stop()

with st.sidebar:
    st.header("Filtres")
    selected_countries = st.multiselect(
        "Pays (vide = tous)", countries, help="Choisissez un ou plusieurs pays."
    )
    date_range = st.date_input(
        "Période",
        value=(date.fromisoformat(first_day), date.fromisoformat(last_day)),
        min_value=date.fromisoformat(first_day),
        max_value=date.fromisoformat(last_day),
        format="DD/MM/YYYY",
    )
    if st.button("Recharger les données", help="Efface le cache et relit SQLite."):
        load_filter_options.clear()
        load_dashboard_data.clear()
        st.rerun()

if (
    not isinstance(date_range, tuple)
    or len(date_range) != 2
    or any(day is None for day in date_range)
):
    st.info("Sélectionnez une date de début et une date de fin.")
    st.stop()

start_date, end_date = date_range
if start_date > end_date:
    st.warning("La date de début doit précéder la date de fin.")
    st.stop()

data = load_dashboard_data(start_date, end_date, tuple(selected_countries))
kpis = data["kpis"].iloc[0]
cancellations = data["annulations"].iloc[0]
denominator = kpis["factures"] + cancellations["factures_annulees"]
cancel_rate = (
    100 * cancellations["factures_annulees"] / denominator if denominator else 0
)

st.caption(
    f"Période : {start_date:%d/%m/%Y} – {end_date:%d/%m/%Y} · "
    f"{len(selected_countries) if selected_countries else len(countries)} pays inclus"
)

primary_metrics = st.columns(2)
primary_metrics[0].metric("Chiffre d’affaires", _euros(kpis["chiffre_affaires"]))
primary_metrics[1].metric("Taux d’annulation", f"{cancel_rate:.2f} %")

sales_metrics = st.columns(2)
sales_metrics[0].metric("Factures de vente", _entier(kpis["factures"]))
sales_metrics[1].metric("Unités vendues", _entier(kpis["unites"]))

cancellation_metrics = st.columns(2)
cancellation_metrics[0].metric(
    "Factures annulées", _entier(cancellations["factures_annulees"])
)
cancellation_metrics[1].metric(
    "Montant annulé", _euros(cancellations["montant_annule"])
)
st.caption("Taux = factures annulées / (factures de vente + factures annulées).")

if data["mensuel"].empty:
    st.info("Aucune vente ne correspond aux filtres sélectionnés.")
else:
    left, right = st.columns(2)
    with left:
        with st.container(border=True):
            st.subheader("Chiffre d’affaires mensuel")
            st.line_chart(data["mensuel"].set_index("mois")["chiffre_affaires"])
    with right:
        with st.container(border=True):
            st.subheader("Chiffre d’affaires par pays")
            st.bar_chart(
                data["pays"].set_index("pays")["chiffre_affaires"],
                horizontal=True,
                height=360,
            )

    with st.container(border=True):
        st.subheader("Top 10 des produits")
        st.dataframe(
            data["produits"],
            hide_index=True,
            column_config={
                "code_produit": "Code",
                "description": "Produit",
                "unites": st.column_config.NumberColumn("Unités", format="%d"),
                "chiffre_affaires": st.column_config.NumberColumn(
                    "Chiffre d’affaires", format="%.2f €"
                ),
            },
        )
