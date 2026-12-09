"""Helpers d'interface Streamlit partagés : configuration, barre latérale, formatage.

Les fichiers de page ne contiennent que la mise en page.
Voir docs/DASHBOARD_AGENT_BRIEF.md section 9.
"""

from __future__ import annotations

import sqlite3
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd
import streamlit as st

from src.config import load_config
from src.model import loader
from src.storage import database, repository

ROOT = Path(__file__).resolve().parents[1]

APP_TITLE = "Tableau de bord réseau · Projet INDIA"

SCENARIOS = ["faible", "moyen", "fort"]
PARTITIONS = ["entrainement", "validation", "test"]
PARTITION_LABELS = {"entrainement": "Entraînement", "validation": "Validation", "test": "Test"}
SYNTHETIC_BANNER = (
    "DONNÉES DE DÉMONSTRATION SYNTHÉTIQUES, non mesurées. "
    "À remplacer par les livrables de la Personne 1 / Personne 2."
)

# Volontairement minimal : pas de bannière en dégradé ni de cartes flottantes.
_CSS = """
<style>
  #MainMenu, footer, [data-testid="stToolbar"] {display: none !important;}
  .block-container {padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1100px;}
  [data-testid="stSidebar"] .block-container {padding-top: 1.2rem;}
  [data-testid="stSidebar"] {border-right: 1px solid #e5e7eb;}
  h1, h2, h3 {letter-spacing: -0.01em;}
</style>
"""


def configure() -> None:
    """À appeler une fois dans le script d'entrée, avant la navigation."""
    st.set_page_config(page_title=APP_TITLE, layout="wide")
    st.markdown(_CSS, unsafe_allow_html=True)


def page_header(title: str) -> None:
    """Titre de page. Un seul titre, rien empilé au-dessus."""
    st.title(title)


def get_context():
    """Return ``(conn, cfg)`` for this browser session.

    Each session opens its own SQLite connection. This avoids sharing one
    connection across concurrent sessions.
    """
    cfg = load_config()
    if "db_conn" not in st.session_state:
        conn = database.connect(ROOT / cfg["data"]["database"])
        database.create_schema(conn)
        st.session_state["db_conn"] = conn
    return st.session_state["db_conn"], cfg


def read_table(conn, table: str) -> pd.DataFrame:
    """Read a whole table. A missing table returns an empty frame."""
    try:
        return pd.read_sql_query(f'SELECT * FROM "{table}"', conn)
    except sqlite3.OperationalError:
        return pd.DataFrame()


def session_labels(raw: pd.DataFrame) -> dict[str, str]:
    """Associe run_id -> 'Session N', trié par premier horodatage (section 9)."""
    if raw.empty:
        return {}
    order = raw.groupby("run_id")["debut_utc"].min().sort_values().index.tolist()
    return {rid: f"Session {i + 1}" for i, rid in enumerate(order)}


def sidebar(conn, cfg, show_partition: bool = True):
    """Barre latérale partagée ; renvoie (sessions, scénarios, partitions)."""
    st.sidebar.subheader("Filtres")
    raw = read_table(conn, "raw_windows")
    labels = session_labels(raw)
    sessions = st.sidebar.multiselect(
        "Session", list(labels), format_func=lambda r: labels.get(r, r), default=list(labels)
    )
    scenarios = st.sidebar.multiselect("Scénario", SCENARIOS, default=SCENARIOS)
    partitions = None
    if show_partition:
        partitions = st.sidebar.multiselect(
            "Partition", PARTITIONS, format_func=lambda p: PARTITION_LABELS.get(p, p), default=PARTITIONS
        )
    data_status(conn, cfg)
    return sessions, scenarios, partitions


def data_status(conn, cfg) -> None:
    st.sidebar.divider()
    st.sidebar.subheader("État des données")
    for table, n in repository.table_counts(conn).items():
        st.sidebar.markdown(f"`{table}` · **{n}**")
    last = repository.last_ingest(conn)
    if last:
        st.sidebar.caption(f"Dernier import · {last['ran_at']}")
    try:
        m = loader.load_model()
        st.sidebar.caption(f"Modèle · {type(m.model).__name__} · scikit-learn {m.installed_sklearn_version}")
    except Exception as exc:  # modèle absent -> message, jamais de trace
        st.sidebar.warning(f"Modèle indisponible : {exc}")
    if repository.has_synthetic(conn):
        st.sidebar.warning("Données synthétiques présentes")


def synthetic_banner(conn) -> None:
    if repository.has_synthetic(conn):
        st.warning(SYNTHETIC_BANNER)


def round_half_up(value: float, ndigits: int = 3) -> float:
    """Arrondi demi-vers-le-haut, pour que les médianes collent à ``resultats.md``."""
    if value is None or pd.isna(value):
        return value
    quantum = Decimal(1).scaleb(-ndigits)
    return float(Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP))


def format_table(df: pd.DataFrame, ndigits: int = 3) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_float_dtype(out[col]):
            out[col] = out[col].map(lambda v: round_half_up(v, ndigits))
    return out
