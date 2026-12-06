"""Pydantic v2 contracts for currency-matched sovereign risk-free yield curves."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from green_yield.schemas.common import Currency


class YieldCurvePoint(BaseModel):
    """Single tenor-rate observation on a yield curve."""

    tenor_years: float = Field(..., gt=0.0, description="Maturity tenor in years.")
    rate: float = Field(
        ...,
        ge=-0.05,
        le=0.30,
        description="Annualized yield in decimal form (negative EUR historical rates allowed).",
    )


class YieldCurveSnapshot(BaseModel):
    """Dated sovereign yield curve snapshot sorted strictly by ascending tenor."""

    currency: Currency
    as_of_date: date
    source: str = Field(..., min_length=1)
    curve_type: Literal["par", "zero"] = "par"
    compounding: Literal["semi_annual", "annual", "continuous"] = Field(
        default="semi_annual",
        description=(
            "Quotation compounding convention: FRED UST par yields are semi-annual, "
            "while ECB SV_C_YM spot rates are continuously compounded zero rates."
        ),
    )
    points: list[YieldCurvePoint] = Field(..., min_length=2)

    @model_validator(mode="after")
    def _validate_unique_and_sort_tenors(self) -> "YieldCurveSnapshot":
        """Ensure tenors are unique and stored in ascending order for interpolation."""
        tenors = [pt.tenor_years for pt in self.points]
        if len(tenors) != len(set(tenors)):
            raise ValueError("YieldCurveSnapshot points must have unique tenor_years values.")
        self.points = sorted(self.points, key=lambda pt: pt.tenor_years)
        return self
