"""Shared enums and auditability contracts used across Green-Yield."""

from enum import Enum

from pydantic import BaseModel, Field


class Currency(str, Enum):
    """Supported settlement and yield-curve currencies."""

    USD = "USD"
    EUR = "EUR"


class DayCountConvention(str, Enum):
    """Standard fixed-income day-count conventions for accrual and discounting."""

    THIRTY_360_BOND = "30/360"
    ACT_ACT_ISDA = "ACT/ACT (ISDA)"
    ACT_ACT_ICMA = "ACT/ACT (ICMA)"
    ACT_360 = "ACT/360"
    ACT_365 = "ACT/365"


class CouponFrequency(int, Enum):
    """Annual coupon payment frequency."""

    ANNUAL = 1
    SEMI_ANNUAL = 2
    QUARTERLY = 4


class PayoutType(str, Enum):
    """Mechanism by which an SLB financial adjustment is paid upon an SPT miss."""

    COUPON_STEP_UP = "coupon_step_up"
    REDEMPTION_PREMIUM = "redemption_premium"


class Citation(BaseModel):
    """Auditable source reference linking any extracted metric back to its filing page."""

    document_title: str = Field(..., min_length=1)
    document_url: str | None = None
    page_number: int = Field(..., ge=1, description="1-indexed PDF page number.")
    verbatim_quote: str = Field(
        ...,
        min_length=5,
        description="Exact verbatim text excerpt supporting the extracted parameter.",
    )
