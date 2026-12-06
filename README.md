# Green-Yield

**Institutional Sustainability-Linked Bond (SLB) Option Pricing, Greenwashing Forensics, Auditable Document AI & Sell-Side DCM Structuring Platform**

[![Tests](https://img.shields.io/badge/QuantLib%20Verified-68%20Tests%20Passing-059669)](#testing--verification)
[![Python](https://img.shields.io/badge/Backend-Python%203.12%20%7C%20FastAPI%20%7C%20DuckDB-13294b)](#architecture)
[![Frontend](https://img.shields.io/badge/Frontend-Next.js%2015%20%7C%20TypeScript%20%7C%20ECharts-2563eb)](#quickstart)

---

## Why Green-Yield?

Most ESG tools reduce corporate transition risk to opaque 0–100 scores. **Green-Yield** translates sustainability commitments into **basis points, option value, credit spreads, and CFO economic incentives** across both sides of Sustainable Investment Banking:

* **Buy-Side ESG Credit Lens:** Prices the embedded digital step-up option inside SLBs over currency-matched sovereign curves (**FRED USD** bootstrapped par-to-zero & **ECB EUR** AAA continuous spot) and issuer-matched vanilla credit curves—isolating **Option-Adjusted Mispricing** (`CHEAP_BUY_SLB` vs `RICH_AVOID_SLB`).
* **Sell-Side Sustainable DCM Sandbox:** Audits 4 contractual greenwashing vectors (**CFO CapEx Arbitrage**, **Penalty Tail Coverage**, **Call-Before-Step-Up Escape Hatches**, **Scope 3 / BAU Materiality**) and solves the inverse structuring problem—recommending the minimum step-up bps, observation date, and call protection required to clear institutional standards.
* **Auditable Document AI:** Extracts SPT and call clauses from raw PDF offering circulars via `PyMuPDF` + Gemini/deterministic backends and enforces programmatic text, page, and numeric grounding (`CitationVerifier`) before data enters DuckDB.

> **Deep-Dive Manual:** See [docs/GUIDE_AND_METHODOLOGY.md](docs/GUIDE_AND_METHODOLOGY.md) for the complete mathematical methodology, data provenance, dashboard walkthrough, and industry demo playbook.

---

## Out-of-Sample Historical Validation

Without any future look-ahead (`as_of_year` freeze), the stochastic KPI engine flagged high miss probabilities ahead of both landmark real-world SLB step-up triggers:

| Issuer | Cutoff Year | Target Observation | Out-of-Sample $P(\text{Miss})$ | Realized Outcome | Contract Trigger |
| :--- | :---: | :---: | :---: | :--- | :--- |
| **Enel Finance Intl** (`US29278GAQ10`) | `2022` | `2023-12-31` (`<= 148 gCO2eq/kWh`) | **`97.1%`** (Median `206.1`) | **`160.0`** (Missed) | **`+25 bps`** triggered |
| **Suzano Austria** (`US87034CAB41`) | `2024` | `2025-12-31` (`<= 0.190 tCO2e/t`) | **`67.3%`** (Median `0.1925`) | **`0.194`** (Missed) | **`+25 bps`** triggered (Mar 2026) |

---

## Architecture

```text
green-yield/
├── backend/
│   ├── pyproject.toml                  # uv-managed Python 3.12 + QuantLib + FastAPI + DuckDB + PyMuPDF
│   ├── src/green_yield/
│   │   ├── schemas/                    # Pydantic v2 contracts (VanillaBond, SLBBond, SPTClause, Curves, Market)
│   │   ├── quant/                      # Day-count, bond pricer, zero bootstrapping, greenium, MC, option, forensics, DCM optimizer
│   │   ├── data/                       # FRED & ECB live curve loaders, DuckDB persistence, 10-issuer seed loader
│   │   ├── extraction/                 # PyMuPDF parser, keyword page selector, Gemini/regex extractors, CitationVerifier
│   │   └── api/                        # FastAPI REST endpoints + pre-computed snapshot exporter
│   └── tests/                          # 68 pytest assertions cross-checked against QuantLib 1.44
├── frontend/                           # Next.js 15 + TypeScript + Tailwind v4 + Apache ECharts Light BI Suite
│   ├── public/data/snapshot.json       # Pre-computed DuckDB snapshot for zero-lag startup
│   └── src/                            # Portfolio Summary, Dual-Lens Issuer Workbench, Citation Drawer, Tear-Sheet, PDF Auditor
├── data/seed/slb_universe.json         # 10 Global + APAC issuers (30 bonds, 68 KPI observations)
└── docs/GUIDE_AND_METHODOLOGY.md       # Full workflow, math formulas, usage guide & MD presentation script
```

---

## Quickstart

### 1. Run Backend & QuantLib Test Suite

```bash
cd backend
uv sync
uv run pytest -v
uv run uvicorn green_yield.api.app:app --reload
```

### 2. Run Executive BI Frontend

```bash
cd frontend
npm install
npm run dev
```

Open **`http://localhost:3000`**. *(The UI automatically connects to FastAPI on `:8000` for live DCM Sandbox & PDF uploads, or serves the bundled DuckDB snapshot when offline.)*

---

## Data Provenance Note

* **Sovereign Curves:** Live public data from **FRED** (US Treasury par yields) and **ECB Data Portal** (Euro Area AAA continuous zero spot rates).
* **SLB Terms & KPI History:** Sourced from official SLB frameworks, offering circulars, and sustainability reports with page-level `Citation` metadata.
* **Bond Clean Prices:** Seeded prices in `data/seed/slb_universe.json` are transparently tagged `source="CALIBRATED_BENCHMARK"`, `is_indicative=true` for zero-paywall reproducibility; live FINRA TRACE, Börse Frankfurt, or Bloomberg/Refinitiv quotes ingest directly into DuckDB's `market_quotes` table with zero code changes.
