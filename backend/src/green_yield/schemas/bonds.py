"""Pydantic v2 financial contracts for vanilla corporate bonds and SLBs."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from green_yield.schemas.common import (
    Citation,
    CouponFrequency,
    Currency,
    DayCountConvention,
    PayoutType,
)


class VanillaBond(BaseModel):
    """Standard fixed-rate corporate bond used for pricing and issuer-curve matching."""

    isin: str = Field(
        ...,
        pattern=r"^[A-Z0-9]{12}$",
        description="12-character uppercase alphanumeric ISIN identifier.",
    )
    issuer_id: str = Field(..., min_length=1)
    issuer_name: str = Field(..., min_length=1)
    sector: str = Field(..., min_length=1)
    currency: Currency
    issue_date: date
    maturity_date: date
    coupon_rate: float = Field(
        ...,
        ge=0.0,
        le=0.30,
        description="Annualized fixed coupon rate in decimal form (e.g., 0.045 for 4.5%).",
    )
    frequency: CouponFrequency
    day_count: DayCountConvention
    face_value: float = Field(default=100.0, gt=0.0)
    amount_issued_millions: float | None = Field(default=None, gt=0.0)
    callable: bool = False
    first_call_date: date | None = None
    call_price: float | None = Field(default=None, gt=0.0)

    @field_validator("coupon_rate", mode="before")
    @classmethod
    def _reject_percentage_coupon(cls, value: float) -> float:
        """Catch common unit errors where coupons are passed in percent (e.g. 4.5 vs 0.045)."""
        if isinstance(value, (int, float)) and value > 0.30:
            raise ValueError(
                f"coupon_rate={value} exceeds 0.30 (30%). Pass decimal form "
                "(e.g., 0.045 for 4.5%, not 4.5)."
            )
        return value

    @model_validator(mode="after")
    def _validate_dates_and_call_terms(self) -> "VanillaBond":
        """Ensure maturity follows issue date and call parameters are internally consistent."""
        if self.maturity_date <= self.issue_date:
            raise ValueError("maturity_date must be strictly after issue_date.")

        if self.callable:
            if self.first_call_date is None:
                raise ValueError("callable=True requires first_call_date to be provided.")
            if not (self.issue_date < self.first_call_date < self.maturity_date):
                raise ValueError(
                    "first_call_date must lie strictly between issue_date and maturity_date."
                )
        return self


class SPTClause(BaseModel):
    """Sustainability Performance Target (SPT) and step-up trigger contract."""

    kpi_name: str = Field(..., min_length=1)
    kpi_unit: str = Field(..., min_length=1)
    baseline_year: int = Field(..., ge=1990, le=2100)
    baseline_value: float
    target_value: float
    direction: Literal["decrease", "increase"] = "decrease"
    target_observation_date: date
    step_up_bps: float = Field(
        ...,
        gt=0.0,
        le=500.0,
        description="Coupon step-up or premium in basis points (e.g., 25.0 = +0.25%).",
    )
    step_up_effective_date: date
    payout_type: PayoutType = PayoutType.COUPON_STEP_UP
    citations: list[Citation] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_effective_date(self) -> "SPTClause":
        """Step-up effective date cannot precede the target observation date."""
        if self.step_up_effective_date < self.target_observation_date:
            raise ValueError(
                "step_up_effective_date must be on or after target_observation_date."
            )
        return self


class SLBBond(VanillaBond):
    """Sustainability-Linked Bond extending VanillaBond with one or more SPT triggers."""

    spts: list[SPTClause] = Field(..., min_length=1)

    @model_validator(mode="after")
    def _validate_spt_timeline(self) -> "SLBBond":
        """Verify every SPT observation and effective date fits inside the bond's life."""
        for idx, spt in enumerate(self.spts):
            if not (self.issue_date < spt.target_observation_date < self.maturity_date):
                raise ValueError(
                    f"spts[{idx}].target_observation_date must lie strictly between "
                    "issue_date and maturity_date."
                )
            if spt.step_up_effective_date > self.maturity_date:
                raise ValueError(
                    f"spts[{idx}].step_up_effective_date cannot exceed maturity_date."
                )
        return self

    @property
    def has_call_before_step_up_risk(self) -> bool:
        """True if the issuer can call the bond on or before the earliest step-up date."""
        if not self.callable or self.first_call_date is None:
            return False
        earliest_step_up = min(spt.step_up_effective_date for spt in self.spts)
        return self.first_call_date <= earliest_step_up
