"""DuckDB persistence layer for Green-Yield curves, bonds, quotes, and emissions."""

import json
from datetime import date
from pathlib import Path

import duckdb

from green_yield.schemas.bonds import SLBBond, SPTClause, VanillaBond
from green_yield.schemas.common import (
    Citation,
    CouponFrequency,
    Currency,
    DayCountConvention,
    PayoutType,
)
from green_yield.schemas.curves import YieldCurvePoint, YieldCurveSnapshot
from green_yield.schemas.market import (
    EmissionsObservation,
    IssuerProfile,
    IssuerUniverseBundle,
    MarketQuote,
)

DEFAULT_DB_PATH = (
    Path(__file__).resolve().parents[4] / "data" / "duckdb" / "green_yield.duckdb"
)


def _to_date(val: date | str | None) -> date | None:
    if val is None or isinstance(val, date):
        return val
    return date.fromisoformat(val)


def get_connection(db_path: Path | str | None = None) -> duckdb.DuckDBPyConnection:
    """Open a DuckDB connection and ensure core schema tables exist."""
    target = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    if str(target) != ":memory:":
        target.parent.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(str(target))
    init_db(conn)
    return conn


def init_db(conn: duckdb.DuckDBPyConnection) -> None:
    """Create Green-Yield analytical tables if they do not already exist."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS yield_curves (
            currency VARCHAR NOT NULL,
            as_of_date DATE NOT NULL,
            source VARCHAR NOT NULL,
            curve_type VARCHAR NOT NULL,
            compounding VARCHAR NOT NULL,
            tenor_years DOUBLE NOT NULL,
            rate DOUBLE NOT NULL,
            PRIMARY KEY (currency, as_of_date, source, tenor_years)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS issuers (
            issuer_id VARCHAR PRIMARY KEY,
            issuer_name VARCHAR NOT NULL,
            region VARCHAR NOT NULL,
            country VARCHAR NOT NULL,
            sector VARCHAR NOT NULL,
            credit_rating VARCHAR NOT NULL,
            estimated_abatement_capex_millions DOUBLE,
            sbti_aligned BOOLEAN NOT NULL,
            scope3_material_excluded BOOLEAN NOT NULL,
            notes VARCHAR NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS bonds (
            isin VARCHAR PRIMARY KEY,
            is_slb BOOLEAN NOT NULL,
            issuer_id VARCHAR NOT NULL,
            issuer_name VARCHAR NOT NULL,
            sector VARCHAR NOT NULL,
            currency VARCHAR NOT NULL,
            issue_date DATE NOT NULL,
            maturity_date DATE NOT NULL,
            coupon_rate DOUBLE NOT NULL,
            frequency INTEGER NOT NULL,
            day_count VARCHAR NOT NULL,
            face_value DOUBLE NOT NULL,
            amount_issued_millions DOUBLE,
            callable BOOLEAN NOT NULL,
            first_call_date DATE,
            call_price DOUBLE
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS slb_spts (
            isin VARCHAR NOT NULL,
            spt_index INTEGER NOT NULL,
            kpi_name VARCHAR NOT NULL,
            kpi_unit VARCHAR NOT NULL,
            baseline_year INTEGER NOT NULL,
            baseline_value DOUBLE NOT NULL,
            target_value DOUBLE NOT NULL,
            direction VARCHAR NOT NULL,
            target_observation_date DATE NOT NULL,
            step_up_bps DOUBLE NOT NULL,
            step_up_effective_date DATE NOT NULL,
            payout_type VARCHAR NOT NULL,
            citations_json VARCHAR NOT NULL,
            PRIMARY KEY (isin, spt_index)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS market_quotes (
            isin VARCHAR NOT NULL,
            quote_date DATE NOT NULL,
            clean_price DOUBLE NOT NULL,
            source VARCHAR NOT NULL,
            is_indicative BOOLEAN NOT NULL,
            PRIMARY KEY (isin, quote_date, source)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS emissions_history (
            issuer_id VARCHAR NOT NULL,
            year INTEGER NOT NULL,
            kpi_name VARCHAR NOT NULL,
            kpi_unit VARCHAR NOT NULL,
            value DOUBLE NOT NULL,
            verified BOOLEAN NOT NULL,
            source VARCHAR NOT NULL,
            PRIMARY KEY (issuer_id, year, kpi_name)
        )
        """
    )


def save_curve_snapshot(
    conn: duckdb.DuckDBPyConnection,
    snapshot: YieldCurveSnapshot,
) -> int:
    """Persist a ``YieldCurveSnapshot`` idempotently and return rows written."""
    rows = [
        (
            snapshot.currency.value,
            snapshot.as_of_date,
            snapshot.source,
            snapshot.curve_type,
            snapshot.compounding,
            pt.tenor_years,
            pt.rate,
        )
        for pt in snapshot.points
    ]
    conn.executemany(
        """
        INSERT OR REPLACE INTO yield_curves (
            currency, as_of_date, source, curve_type, compounding, tenor_years, rate
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    return len(rows)


def load_latest_curve(
    conn: duckdb.DuckDBPyConnection,
    currency: Currency,
    source: str | None = None,
) -> YieldCurveSnapshot:
    """Load the most recent stored yield curve snapshot for ``currency``."""
    if source is not None:
        meta = conn.execute(
            """
            SELECT as_of_date, source, curve_type, compounding
            FROM yield_curves
            WHERE currency = ? AND source = ?
            ORDER BY as_of_date DESC
            LIMIT 1
            """,
            [currency.value, source],
        ).fetchone()
    else:
        meta = conn.execute(
            """
            SELECT as_of_date, source, curve_type, compounding
            FROM yield_curves
            WHERE currency = ?
            ORDER BY as_of_date DESC, source ASC
            LIMIT 1
            """,
            [currency.value],
        ).fetchone()

    if meta is None:
        raise LookupError(f"No yield curve found in DuckDB for currency={currency.value}.")

    as_of_date, resolved_source, curve_type, compounding = meta
    resolved_date = _to_date(as_of_date)
    assert resolved_date is not None

    rows = conn.execute(
        """
        SELECT tenor_years, rate
        FROM yield_curves
        WHERE currency = ? AND as_of_date = ? AND source = ?
        ORDER BY tenor_years ASC
        """,
        [currency.value, resolved_date, resolved_source],
    ).fetchall()

    return YieldCurveSnapshot(
        currency=currency,
        as_of_date=resolved_date,
        source=resolved_source,
        curve_type=curve_type,
        compounding=compounding,
        points=[YieldCurvePoint(tenor_years=r[0], rate=r[1]) for r in rows],
    )


def save_universe_bundle(
    conn: duckdb.DuckDBPyConnection,
    bundle: IssuerUniverseBundle,
) -> dict[str, int]:
    """Persist an ``IssuerUniverseBundle`` idempotently across DuckDB tables."""
    issuer_rows = [
        (
            iss.issuer_id,
            iss.issuer_name,
            iss.region,
            iss.country,
            iss.sector,
            iss.credit_rating,
            iss.estimated_abatement_capex_millions,
            iss.sbti_aligned,
            iss.scope3_material_excluded,
            iss.notes,
        )
        for iss in bundle.issuers
    ]
    conn.executemany(
        """
        INSERT OR REPLACE INTO issuers (
            issuer_id, issuer_name, region, country, sector, credit_rating,
            estimated_abatement_capex_millions, sbti_aligned,
            scope3_material_excluded, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        issuer_rows,
    )

    bond_rows = [
        (
            b.isin,
            isinstance(b, SLBBond),
            b.issuer_id,
            b.issuer_name,
            b.sector,
            b.currency.value,
            b.issue_date,
            b.maturity_date,
            b.coupon_rate,
            b.frequency.value,
            b.day_count.value,
            b.face_value,
            b.amount_issued_millions,
            b.callable,
            b.first_call_date,
            b.call_price,
        )
        for b in [*bundle.slb_bonds, *bundle.vanilla_bonds]
    ]
    conn.executemany(
        """
        INSERT OR REPLACE INTO bonds (
            isin, is_slb, issuer_id, issuer_name, sector, currency, issue_date,
            maturity_date, coupon_rate, frequency, day_count, face_value,
            amount_issued_millions, callable, first_call_date, call_price
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        bond_rows,
    )

    slb_isins = [(slb.isin,) for slb in bundle.slb_bonds]
    conn.executemany("DELETE FROM slb_spts WHERE isin = ?", slb_isins)

    spt_rows = []
    for slb in bundle.slb_bonds:
        for idx, spt in enumerate(slb.spts):
            citations_json = json.dumps(
                [c.model_dump(mode="json") for c in spt.citations]
            )
            spt_rows.append(
                (
                    slb.isin,
                    idx,
                    spt.kpi_name,
                    spt.kpi_unit,
                    spt.baseline_year,
                    spt.baseline_value,
                    spt.target_value,
                    spt.direction,
                    spt.target_observation_date,
                    spt.step_up_bps,
                    spt.step_up_effective_date,
                    spt.payout_type.value,
                    citations_json,
                )
            )
    if spt_rows:
        conn.executemany(
            """
            INSERT OR REPLACE INTO slb_spts (
                isin, spt_index, kpi_name, kpi_unit, baseline_year, baseline_value,
                target_value, direction, target_observation_date, step_up_bps,
                step_up_effective_date, payout_type, citations_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            spt_rows,
        )

    quote_rows = [
        (q.isin, q.quote_date, q.clean_price, q.source, q.is_indicative)
        for q in bundle.quotes
    ]
    conn.executemany(
        """
        INSERT OR REPLACE INTO market_quotes (
            isin, quote_date, clean_price, source, is_indicative
        ) VALUES (?, ?, ?, ?, ?)
        """,
        quote_rows,
    )

    emissions_rows = [
        (e.issuer_id, e.year, e.kpi_name, e.kpi_unit, e.value, e.verified, e.source)
        for e in bundle.emissions_history
    ]
    if emissions_rows:
        conn.executemany(
            """
            INSERT OR REPLACE INTO emissions_history (
                issuer_id, year, kpi_name, kpi_unit, value, verified, source
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            emissions_rows,
        )

    return {
        "issuers": len(issuer_rows),
        "slb_bonds": len(bundle.slb_bonds),
        "vanilla_bonds": len(bundle.vanilla_bonds),
        "spts": len(spt_rows),
        "quotes": len(quote_rows),
        "emissions_history": len(emissions_rows),
    }


def load_issuers(conn: duckdb.DuckDBPyConnection) -> dict[str, IssuerProfile]:
    """Load all persisted issuer profiles keyed by ``issuer_id``."""
    rows = conn.execute(
        """
        SELECT issuer_id, issuer_name, region, country, sector, credit_rating,
               estimated_abatement_capex_millions, sbti_aligned,
               scope3_material_excluded, notes
        FROM issuers
        ORDER BY issuer_id ASC
        """
    ).fetchall()
    return {
        r[0]: IssuerProfile(
            issuer_id=r[0],
            issuer_name=r[1],
            region=r[2],
            country=r[3],
            sector=r[4],
            credit_rating=r[5],
            estimated_abatement_capex_millions=r[6],
            sbti_aligned=r[7],
            scope3_material_excluded=r[8],
            notes=r[9],
        )
        for r in rows
    }


def _row_to_vanilla_kwargs(row: tuple) -> dict:
    return {
        "isin": row[0],
        "issuer_id": row[1],
        "issuer_name": row[2],
        "sector": row[3],
        "currency": Currency(row[4]),
        "issue_date": _to_date(row[5]),
        "maturity_date": _to_date(row[6]),
        "coupon_rate": row[7],
        "frequency": CouponFrequency(row[8]),
        "day_count": DayCountConvention(row[9]),
        "face_value": row[10],
        "amount_issued_millions": row[11],
        "callable": row[12],
        "first_call_date": _to_date(row[13]),
        "call_price": row[14],
    }


def load_vanilla_bonds(
    conn: duckdb.DuckDBPyConnection,
    issuer_id: str | None = None,
    currency: Currency | None = None,
) -> list[VanillaBond]:
    """Load vanilla (non-SLB) bonds, optionally filtered by issuer and currency."""
    clauses = ["is_slb = FALSE"]
    params: list = []
    if issuer_id is not None:
        clauses.append("issuer_id = ?")
        params.append(issuer_id)
    if currency is not None:
        clauses.append("currency = ?")
        params.append(currency.value)

    where_sql = " AND ".join(clauses)
    rows = conn.execute(
        f"""
        SELECT isin, issuer_id, issuer_name, sector, currency, issue_date,
               maturity_date, coupon_rate, frequency, day_count, face_value,
               amount_issued_millions, callable, first_call_date, call_price
        FROM bonds
        WHERE {where_sql}
        ORDER BY issuer_id ASC, maturity_date ASC
        """,
        params,
    ).fetchall()
    return [VanillaBond(**_row_to_vanilla_kwargs(r)) for r in rows]


def load_slb_bonds(conn: duckdb.DuckDBPyConnection) -> list[SLBBond]:
    """Load all SLB bonds along with their SPT clauses and citations."""
    bond_rows = conn.execute(
        """
        SELECT isin, issuer_id, issuer_name, sector, currency, issue_date,
               maturity_date, coupon_rate, frequency, day_count, face_value,
               amount_issued_millions, callable, first_call_date, call_price
        FROM bonds
        WHERE is_slb = TRUE
        ORDER BY issuer_id ASC, maturity_date ASC
        """
    ).fetchall()

    spt_rows = conn.execute(
        """
        SELECT isin, kpi_name, kpi_unit, baseline_year, baseline_value,
               target_value, direction, target_observation_date, step_up_bps,
               step_up_effective_date, payout_type, citations_json
        FROM slb_spts
        ORDER BY isin ASC, spt_index ASC
        """
    ).fetchall()

    spts_by_isin: dict[str, list[SPTClause]] = {}
    for r in spt_rows:
        citations = [Citation(**c) for c in json.loads(r[11])]
        clause = SPTClause(
            kpi_name=r[1],
            kpi_unit=r[2],
            baseline_year=r[3],
            baseline_value=r[4],
            target_value=r[5],
            direction=r[6],
            target_observation_date=_to_date(r[7]),
            step_up_bps=r[8],
            step_up_effective_date=_to_date(r[9]),
            payout_type=PayoutType(r[10]),
            citations=citations,
        )
        spts_by_isin.setdefault(r[0], []).append(clause)

    return [
        SLBBond(**_row_to_vanilla_kwargs(r), spts=spts_by_isin[r[0]])
        for r in bond_rows
    ]


def load_latest_quotes(conn: duckdb.DuckDBPyConnection) -> dict[str, MarketQuote]:
    """Load the latest market quote per ISIN."""
    rows = conn.execute(
        """
        SELECT isin, quote_date, clean_price, source, is_indicative
        FROM (
            SELECT *,
                   ROW_NUMBER() OVER (
                       PARTITION BY isin
                       ORDER BY quote_date DESC, is_indicative ASC, source ASC
                   ) AS rn
            FROM market_quotes
        )
        WHERE rn = 1
        ORDER BY isin ASC
        """
    ).fetchall()
    return {
        r[0]: MarketQuote(
            isin=r[0],
            quote_date=_to_date(r[1]),
            clean_price=r[2],
            source=r[3],
            is_indicative=r[4],
        )
        for r in rows
    }


def load_emissions_history(
    conn: duckdb.DuckDBPyConnection,
    issuer_id: str,
) -> list[EmissionsObservation]:
    """Load chronological KPI emissions history for a single issuer."""
    rows = conn.execute(
        """
        SELECT issuer_id, year, kpi_name, kpi_unit, value, verified, source
        FROM emissions_history
        WHERE issuer_id = ?
        ORDER BY year ASC, kpi_name ASC
        """,
        [issuer_id],
    ).fetchall()
    return [
        EmissionsObservation(
            issuer_id=r[0],
            year=r[1],
            kpi_name=r[2],
            kpi_unit=r[3],
            value=r[4],
            verified=r[5],
            source=r[6],
        )
        for r in rows
    ]
