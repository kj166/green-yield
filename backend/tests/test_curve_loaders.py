"""Offline unit tests for FRED/ECB curve parsers and DuckDB persistence."""

from datetime import date
from pathlib import Path

from green_yield.data import (
    get_connection,
    load_latest_curve,
    parse_ecb_csv,
    parse_fred_csv,
    save_curve_snapshot,
)
from green_yield.schemas import Currency, YieldCurvePoint, YieldCurveSnapshot


def test_parse_fred_csv_skips_missing_dots() -> None:
    sample_csv = (
        "observation_date,DGS10\n"
        "2026-12-01,5.06\n"
        "2026-12-02,.\n"
        "2026-12-03,5.08\n"
        "2026-12-04,.\n"
    )
    obs_date, rate = parse_fred_csv(sample_csv)
    assert obs_date == date(2026, 12, 3)
    assert rate == 0.0508


def test_parse_ecb_csv_extracts_continuous_spot_curve() -> None:
    sample_csv = (
        "KEY,FREQ,DATA_TYPE_FM,TIME_PERIOD,OBS_VALUE,UNIT\n"
        "YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y,B,SR_10Y,2026-12-03,3.3089,PCPA\n"
        "YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_1Y,B,SR_1Y,2026-12-03,2.9783,PCPA\n"
        "YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_5Y,B,SR_5Y,2026-12-03,3.0613,PCPA\n"
    )
    snap = parse_ecb_csv(sample_csv)
    assert snap.currency == Currency.EUR
    assert snap.as_of_date == date(2026, 12, 3)
    assert snap.curve_type == "zero"
    assert snap.compounding == "continuous"
    assert [pt.tenor_years for pt in snap.points] == [1.0, 5.0, 10.0]
    assert abs(snap.points[0].rate - 0.029783) < 1e-9


def test_duckdb_save_and_load_latest_curve_roundtrip(tmp_path: Path) -> None:
    db_file = tmp_path / "test_green_yield.duckdb"
    conn = get_connection(db_file)
    try:
        older = YieldCurveSnapshot(
            currency=Currency.USD,
            as_of_date=date(2026, 12, 2),
            source="FRED_UST",
            curve_type="par",
            compounding="semi_annual",
            points=[
                YieldCurvePoint(tenor_years=1.0, rate=0.041),
                YieldCurvePoint(tenor_years=10.0, rate=0.049),
            ],
        )
        newer = YieldCurveSnapshot(
            currency=Currency.USD,
            as_of_date=date(2026, 12, 3),
            source="FRED_UST",
            curve_type="par",
            compounding="semi_annual",
            points=[
                YieldCurvePoint(tenor_years=1.0, rate=0.042),
                YieldCurvePoint(tenor_years=10.0, rate=0.0508),
            ],
        )
        assert save_curve_snapshot(conn, older) == 2
        assert save_curve_snapshot(conn, newer) == 2
        # Idempotent re-save of same date
        assert save_curve_snapshot(conn, newer) == 2

        loaded = load_latest_curve(conn, Currency.USD)
        assert loaded.as_of_date == date(2026, 12, 3)
        assert loaded.compounding == "semi_annual"
        assert loaded.points[1].rate == 0.0508
    finally:
        conn.close()
