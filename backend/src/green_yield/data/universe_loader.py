"""Seed universe loader, DuckDB ingestion, and Greenium league table CLI."""

import json
from pathlib import Path

from green_yield.data.db import (
    get_connection,
    load_latest_curve,
    load_latest_quotes,
    load_slb_bonds,
    load_vanilla_bonds,
    save_universe_bundle,
)
from green_yield.quant.curves import ZeroCurve
from green_yield.quant.greenium import compute_universe_greenium
from green_yield.schemas.common import Currency
from green_yield.schemas.market import IssuerUniverseBundle

DEFAULT_SEED_PATH = (
    Path(__file__).resolve().parents[4] / "data" / "seed" / "slb_universe.json"
)


def load_universe_seed(seed_path: Path | str | None = None) -> IssuerUniverseBundle:
    """Load and strictly validate the benchmark SLB universe seed JSON."""
    path = Path(seed_path) if seed_path is not None else DEFAULT_SEED_PATH
    payload = json.loads(path.read_text(encoding="utf-8"))
    return IssuerUniverseBundle.model_validate(payload)


def ingest_universe_to_db(
    seed_path: Path | str | None = None,
    db_path: Path | str | None = None,
) -> dict[str, int]:
    """Load the seed universe and persist all entities into DuckDB."""
    bundle = load_universe_seed(seed_path)
    conn = get_connection(db_path)
    try:
        return save_universe_bundle(conn, bundle)
    finally:
        conn.close()


def main() -> None:
    """Ingest the 10-issuer universe into DuckDB and print the raw Greenium league table."""
    counts = ingest_universe_to_db()
    print(f"Ingested universe into DuckDB: {counts}")

    conn = get_connection()
    try:
        usd_zc = ZeroCurve.from_snapshot(load_latest_curve(conn, Currency.USD))
        eur_zc = ZeroCurve.from_snapshot(load_latest_curve(conn, Currency.EUR))
        slbs = load_slb_bonds(conn)
        vanillas = load_vanilla_bonds(conn)
        quotes = load_latest_quotes(conn)
    finally:
        conn.close()

    valuation_date = min(usd_zc.as_of_date, eur_zc.as_of_date)
    results = compute_universe_greenium(
        slb_bonds=slbs,
        vanilla_bonds=vanillas,
        quotes=quotes,
        curves_by_currency={Currency.USD: usd_zc, Currency.EUR: eur_zc},
        valuation_date=valuation_date,
    )

    print(f"\n=== Global + APAC SLB Greenium League Table (as_of={valuation_date}) ===")
    header = (
        f"{'Issuer':<22} {'ISIN':<13} {'CCY':<3} {'YTM%':>6} {'SLB Z':>8} "
        f"{'Van Z':>8} {'Greenium':>9} {'Status':<18}"
    )
    print(header)
    print("-" * len(header))
    for r in sorted(results, key=lambda x: x.raw_greenium_z_spread_bps):
        print(
            f"{r.issuer_id:<22} {r.slb_isin:<13} {r.currency.value:<3} "
            f"{r.slb_ytm * 100:>6.2f} {r.slb_z_spread * 10000:>7.1f}b "
            f"{r.interp_vanilla_z_spread * 10000:>7.1f}b "
            f"{r.raw_greenium_z_spread_bps:>+8.1f}b {r.bracket_status.value:<18}"
        )


if __name__ == "__main__":
    main()
