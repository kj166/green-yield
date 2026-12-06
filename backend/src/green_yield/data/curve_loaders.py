"""Free live sovereign yield curve loaders for USD (FRED) and EUR (ECB)."""

import csv
import io
from datetime import date, timedelta

import httpx

from green_yield.data.db import get_connection, save_curve_snapshot
from green_yield.schemas.common import Currency
from green_yield.schemas.curves import YieldCurvePoint, YieldCurveSnapshot

FRED_SERIES_TENORS: dict[str, float] = {
    "DGS3MO": 0.25,
    "DGS6MO": 0.5,
    "DGS1": 1.0,
    "DGS2": 2.0,
    "DGS3": 3.0,
    "DGS5": 5.0,
    "DGS7": 7.0,
    "DGS10": 10.0,
    "DGS20": 20.0,
    "DGS30": 30.0,
}

ECB_TENOR_MAP: dict[str, float] = {
    "SR_3M": 0.25,
    "SR_6M": 0.5,
    "SR_1Y": 1.0,
    "SR_2Y": 2.0,
    "SR_3Y": 3.0,
    "SR_5Y": 5.0,
    "SR_7Y": 7.0,
    "SR_10Y": 10.0,
    "SR_20Y": 20.0,
    "SR_30Y": 30.0,
}

FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
ECB_CURVE_URL = (
    "https://data-api.ecb.europa.eu/service/data/YC/"
    "B.U2.EUR.4F.G_N_A.SV_C_YM."
    "SR_3M+SR_6M+SR_1Y+SR_2Y+SR_3Y+SR_5Y+SR_7Y+SR_10Y+SR_20Y+SR_30Y"
    "?lastNObservations=1&format=csvdata"
)


def parse_fred_csv(csv_text: str) -> tuple[date, float]:
    """Parse a FRED CSV time series, skipping '.' holiday rows, returning latest (date, decimal)."""
    reader = csv.reader(io.StringIO(csv_text.strip()))
    header = next(reader, None)
    if header is None or len(header) < 2:
        raise ValueError("Invalid FRED CSV response: missing header row.")

    latest_date: date | None = None
    latest_rate: float | None = None
    for row in reader:
        if len(row) < 2:
            continue
        raw_date, raw_val = row[0].strip(), row[1].strip()
        if not raw_date or raw_val in ("", "."):
            continue
        obs_date = date.fromisoformat(raw_date)
        obs_rate = float(raw_val) / 100.0
        if latest_date is None or obs_date >= latest_date:
            latest_date = obs_date
            latest_rate = obs_rate

    if latest_date is None or latest_rate is None:
        raise ValueError("FRED CSV contained no valid numeric observations.")
    return latest_date, latest_rate


def parse_ecb_csv(csv_text: str) -> YieldCurveSnapshot:
    """Parse an ECB Data Portal AAA yield curve CSV into a continuous zero snapshot."""
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    points: list[YieldCurvePoint] = []
    dates: list[date] = []

    for row in reader:
        tenor_code = (row.get("DATA_TYPE_FM") or "").strip()
        raw_date = (row.get("TIME_PERIOD") or "").strip()
        raw_val = (row.get("OBS_VALUE") or "").strip()
        if tenor_code not in ECB_TENOR_MAP or not raw_date or not raw_val:
            continue

        dates.append(date.fromisoformat(raw_date))
        points.append(
            YieldCurvePoint(
                tenor_years=ECB_TENOR_MAP[tenor_code],
                rate=float(raw_val) / 100.0,
            )
        )

    if len(points) < 2:
        raise ValueError("ECB CSV response contained fewer than 2 valid tenor points.")

    return YieldCurveSnapshot(
        currency=Currency.EUR,
        as_of_date=max(dates),
        source="ECB_AAA_SPOT",
        curve_type="zero",
        compounding="continuous",
        points=points,
    )


def fetch_fred_usd_curve(
    lookback_days: int = 45,
    timeout_seconds: float = 20.0,
) -> YieldCurveSnapshot:
    """Fetch the latest US Treasury constant-maturity par yield curve from FRED."""
    cosd = (date.today() - timedelta(days=lookback_days)).isoformat()
    points: list[YieldCurvePoint] = []
    obs_dates: list[date] = []

    with httpx.Client(timeout=timeout_seconds, follow_redirects=True) as client:
        for series_id, tenor in FRED_SERIES_TENORS.items():
            resp = client.get(FRED_CSV_URL, params={"id": series_id, "cosd": cosd})
            resp.raise_for_status()
            obs_date, rate = parse_fred_csv(resp.text)
            obs_dates.append(obs_date)
            points.append(YieldCurvePoint(tenor_years=tenor, rate=rate))

    return YieldCurveSnapshot(
        currency=Currency.USD,
        as_of_date=max(obs_dates),
        source="FRED_UST",
        curve_type="par",
        compounding="semi_annual",
        points=points,
    )


def fetch_ecb_eur_curve(timeout_seconds: float = 20.0) -> YieldCurveSnapshot:
    """Fetch the latest Euro Area AAA sovereign continuous zero spot curve from the ECB."""
    with httpx.Client(timeout=timeout_seconds, follow_redirects=True) as client:
        resp = client.get(ECB_CURVE_URL)
        resp.raise_for_status()
        return parse_ecb_csv(resp.text)


def main() -> None:
    """Fetch live USD (FRED) and EUR (ECB) curves, persist to DuckDB, and summarize."""
    usd_curve = fetch_fred_usd_curve()
    eur_curve = fetch_ecb_eur_curve()

    conn = get_connection()
    try:
        usd_rows = save_curve_snapshot(conn, usd_curve)
        eur_rows = save_curve_snapshot(conn, eur_curve)
    finally:
        conn.close()

    for label, curve, count in [
        ("USD (FRED UST Par, Semi-Annual)", usd_curve, usd_rows),
        ("EUR (ECB AAA Spot, Continuous)", eur_curve, eur_rows),
    ]:
        print(f"\n=== {label} | as_of={curve.as_of_date} | saved={count} rows ===")
        for pt in curve.points:
            print(f"  {pt.tenor_years:>5.2f}Y : {pt.rate * 100:>6.3f}%")


if __name__ == "__main__":
    main()
