"""Data ingestion, yield curve loaders, and DuckDB persistence."""

from green_yield.data.curve_loaders import (
    fetch_ecb_eur_curve,
    fetch_fred_usd_curve,
    parse_ecb_csv,
    parse_fred_csv,
)
from green_yield.data.db import (
    get_connection,
    init_db,
    load_emissions_history,
    load_issuers,
    load_latest_curve,
    load_latest_quotes,
    load_slb_bonds,
    load_vanilla_bonds,
    save_curve_snapshot,
    save_universe_bundle,
)

__all__ = [
    "fetch_ecb_eur_curve",
    "fetch_fred_usd_curve",
    "get_connection",
    "init_db",
    "load_emissions_history",
    "load_issuers",
    "load_latest_curve",
    "load_latest_quotes",
    "load_slb_bonds",
    "load_vanilla_bonds",
    "parse_ecb_csv",
    "parse_fred_csv",
    "save_curve_snapshot",
    "save_universe_bundle",
]
