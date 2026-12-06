"""Pydantic v2 contracts for market quotes, emissions history, and issuer universes."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from green_yield.schemas.bonds import SLBBond, VanillaBond


class MarketQuote(BaseModel):
    """Observed or calibrated clean market price quote for a single bond ISIN."""

    isin: str = Field(
        ...,
        pattern=r"^[A-Z0-9]{12}$",
        description="12-character uppercase alphanumeric ISIN identifier.",
    )
    quote_date: date
    clean_price: float = Field(
        ...,
        gt=10.0,
        lt=200.0,
        description="Clean price per 100 face value.",
    )
    source: str = Field(
        ...,
        min_length=1,
        description="Quote provenance (e.g., FINRA_TRACE, BOERSE_FRANKFURT, CALIBRATED_BENCHMARK).",
    )
    is_indicative: bool = Field(
        default=False,
        description="True when quote is calibrated/indicative rather than a live trade print.",
    )


class EmissionsObservation(BaseModel):
    """Historical or projected issuer KPI measurement used for trajectory calibration."""

    issuer_id: str = Field(..., min_length=1)
    year: int = Field(..., ge=1990, le=2100)
    kpi_name: str = Field(..., min_length=1)
    kpi_unit: str = Field(..., min_length=1)
    value: float
    verified: bool = True
    source: str = Field(..., min_length=1)


class IssuerProfile(BaseModel):
    """Corporate issuer metadata, credit tier, and transition context."""

    issuer_id: str = Field(..., min_length=1)
    issuer_name: str = Field(..., min_length=1)
    region: Literal["APAC", "Europe", "Americas"]
    country: str = Field(..., min_length=1)
    sector: str = Field(..., min_length=1)
    credit_rating: str = Field(..., min_length=1)
    estimated_abatement_capex_millions: float | None = Field(
        default=None,
        gt=0.0,
        description="Estimated transition CapEx (USDm/EURm) needed to meet the SPT.",
    )
    sbti_aligned: bool = False
    scope3_material_excluded: bool = False
    notes: str = ""


class IssuerUniverseBundle(BaseModel):
    """Validated self-consistent bundle of issuers, SLBs, vanillas, quotes, and KPIs."""

    issuers: list[IssuerProfile] = Field(..., min_length=1)
    slb_bonds: list[SLBBond] = Field(..., min_length=1)
    vanilla_bonds: list[VanillaBond] = Field(..., min_length=1)
    quotes: list[MarketQuote] = Field(..., min_length=1)
    emissions_history: list[EmissionsObservation] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_referential_integrity(self) -> "IssuerUniverseBundle":
        """Ensure unique ISINs and valid foreign keys across issuers, bonds, and quotes."""
        issuer_ids = {iss.issuer_id for iss in self.issuers}
        if len(issuer_ids) != len(self.issuers):
            raise ValueError("Duplicate issuer_id found in issuers list.")

        all_isins: set[str] = set()
        for bond in [*self.slb_bonds, *self.vanilla_bonds]:
            if bond.isin in all_isins:
                raise ValueError(f"Duplicate ISIN '{bond.isin}' across slb_bonds and vanilla_bonds.")
            all_isins.add(bond.isin)
            if bond.issuer_id not in issuer_ids:
                raise ValueError(
                    f"Bond {bond.isin} references unknown issuer_id '{bond.issuer_id}'."
                )

        for quote in self.quotes:
            if quote.isin not in all_isins:
                raise ValueError(
                    f"Quote for ISIN '{quote.isin}' does not match any bond in bundle."
                )

        for obs in self.emissions_history:
            if obs.issuer_id not in issuer_ids:
                raise ValueError(
                    f"EmissionsObservation references unknown issuer_id '{obs.issuer_id}'."
                )

        return self
