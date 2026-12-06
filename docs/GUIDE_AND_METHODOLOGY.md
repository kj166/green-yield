# Green-Yield: Complete Engineering, Quantitative Methodology & Industry Presentation Guide

> **Author:** Lee Pak Kiu Jeff (`github.com/kj166`)  
> **Purpose:** Reference manual covering the end-to-end architecture, financial mathematics, data provenance, dashboard operations, and executive presentation strategy for **Green-Yield** — a full-stack Sustainability-Linked Bond (SLB) Option Pricing, Greenwashing Forensics, Auditable Document AI, and Sell-Side DCM Structuring platform.

---

## Table of Contents

1. [Core Thesis & Commercial Value Proposition](#1-core-thesis--commercial-value-proposition)
2. [End-to-End Building Workflow (Milestones 1–4)](#2-end-to-end-building-workflow-milestones-14)
3. [Data Sources & Provenance Transparency](#3-data-sources--provenance-transparency)
4. [Quantitative Logic & Mathematical Methodology](#4-quantitative-logic--mathematical-methodology)
5. [How to Run & Use Every Screen of the Dashboard](#5-how-to-run--use-every-screen-of-the-dashboard)
6. [Industry Presentation Playbook (For MDs, VPs & Recruiters)](#6-industry-presentation-playbook-for-mds-vps--recruiters)

---

## 1. Core Thesis & Commercial Value Proposition

### The Institutional Problem
In Sustainable Fixed Income and Investment Banking Debt Capital Markets (DCM), Sustainability-Linked Bonds (SLBs) create a pricing and governance blind spot for both sides of the market:
- **Buy-Side ESG Credit Analysts** often evaluate SLBs using static ESG ratings or naive "raw greenium" (`SLB Yield - Vanilla Yield`), ignoring the fact that **an SLB contains an embedded digital option** paying extra cash flows if the issuer misses its Sustainability Performance Target (SPT). Buying a bond at `-5 bps` greenium can actually be **cheap ("free option")** if the expected step-up is worth `+60 bps`, whereas buying at `-9 bps` can be **overpriced greenwash** if a late observation date caps the option at `+2.6 bps`.
- **Sell-Side Sustainable DCM Bankers** need to defend SLB structures in front of skeptical institutional investors and internal reputational risk committees. Many early SLBs suffered from four structural flaws: (1) trivial penalties relative to transition CapEx, (2) late observation dates creating tiny penalty tails, (3) call dates occurring *before* the step-up effective date, and (4) excluding material Scope 3 emissions.

### The Green-Yield Solution
Green-Yield bridges **Buy-Side Credit Alpha** and **Sell-Side DCM Structuring** in one unified analytical engine:
1. **Values the hidden step-up option** in basis points over currency-matched sovereign curves (`FRED UST` for USD, `ECB AAA` for EUR) and issuer-matched vanilla credit curves.
2. **Quantifies greenwashing structurally** using a deterministic, transparent 0–100 **Economic Credibility Score** anchored to contract terms and CFO CapEx arbitrage.
3. **Inverts the model for Sell-Side DCM**, letting bankers adjust sliders or solve algorithmically for the minimum step-up, observation year, and call protection needed to clear institutional standards.
4. **Automates prospectus ingestion with zero black-box hallucinations** using `PyMuPDF` + `CitationVerifier` (text + page + numeric grounding), directly reusable for Phase 2 (HKEX / APAC IFRS S2 transition debt origination).

---

## 2. End-to-End Building Workflow (Milestones 1–4)

Green-Yield was engineered sequentially from financial first principles upward, validating every mathematical layer before wiring the API and UI.

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                    PUBLIC DATA & DOCUMENT INGESTION                     │
│  FRED API (USD UST Par) · ECB Data Portal (EUR AAA Spot) · SLB Seed     │
│  Raw Offering Circular PDFs ──► PyMuPDF + Keyword Filter + Verifier     │
└───────────────────────────────┬─────────────────────────────────────────┘
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                 DUCKDB + PYDANTIC v2 DATA CONTRACTS                     │
│  yield_curves · issuers · bonds · slb_spts · market_quotes · emissions  │
└───────────────────────────────┬─────────────────────────────────────────┘
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│             PYTHON QUANT ENGINE (Validated vs QuantLib 1.44)            │
│  1. Day-Count & Bond Pricer (30/360, ACT/ACT ICMA/ISDA, YTM, DV01)      │
│  2. Zero-Curve Bootstrapper (Par→Zero) + PCHIP + G-Spread / Z-Spread    │
│  3. Issuer-Matched Vanilla Curve Interpolation & Raw Greenium           │
│  4. Antithetic Monte Carlo SPT Simulator (GBM & Bounded Linear)         │
│  5. Credit-Contingent Binary Option Pricer & OA Mispricing Signal       │
│  6. 4-Factor Forensics + Inverse Sell-Side DCM Structuring Optimizer    │
└───────────────────────────────┬─────────────────────────────────────────┘
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│         FASTAPI MICROSERVICE  ──►  NEXT.JS 15 + ECHARTS BI SUITE        │
│  Live REST API (/api/*) + Pre-computed static snapshot.json fallback    │
└─────────────────────────────────────────────────────────────────────────┘
```

### Milestone Progression & Key Engineering Decisions

| Milestone | What Was Built | Why Each Technical Choice Was Made | Key Files |
| :--- | :--- | :--- | :--- |
| **M1.1 — Contracts & Day-Count Math** | Monorepo (`backend/`, `frontend/`, `data/`), `uv` Python environment, `Pydantic v2` schemas, pure-Python day-count engine. | `Pydantic` prevents silent unit bugs (e.g., passing `5.0` instead of `0.05` for a 5% coupon). `SLBBond` subclasses `VanillaBond` so every vanilla pricing function works natively on SLBs. Every `SPTClause` requires `Citation` objects from Day 1. | `backend/src/green_yield/schemas/`<br>`backend/src/green_yield/quant/day_count.py` |
| **M1.2 — Bond Pricer, Curves & DuckDB** | Backward coupon schedule, clean/dirty price, `brentq` YTM, duration/DV01/convexity, Par→Zero bootstrapping, Z/G-spreads, FRED & ECB loaders, DuckDB persistence. | Writing pricing math from scratch then cross-checking against **QuantLib 1.44** via `pytest` proves institutional accuracy while ensuring full mastery of the equations. Checking live API metadata caught that FRED publishes semi-annual **par** yields while ECB publishes **continuous zero** rates. | `backend/src/green_yield/quant/bond_pricer.py`<br>`backend/src/green_yield/quant/curves.py`<br>`backend/src/green_yield/data/curve_loaders.py`<br>`backend/src/green_yield/data/db.py` |
| **M2.1 — Benchmark Universe & Greenium** | 10-issuer Global + APAC USD/EUR seed universe (30 bonds, 68 emissions rows) + Issuer-Matched Vanilla Z-Spread Interpolator. | Interpolating **Z-spreads** (not raw YTMs) isolates pure relative credit pricing from coupon and sovereign-slope effects. Strict `issuer_id + currency` filtering prevents cross-currency curve contamination. | `data/seed/slb_universe.json`<br>`backend/src/green_yield/data/universe_loader.py`<br>`backend/src/green_yield/quant/greenium.py` |
| **M2.2 — Auditable PDF AI Pipeline** | `PyMuPDF` page-indexed parser, keyword page filter, `DeterministicSLBExtractor` + `GeminiSLBExtractor`, programmatic `CitationVerifier`. | Pre-filtering 150-page PDFs prevents LLM context dilution. `CitationVerifier` rejects hallucinated quotes, flags page mismatches, and enforces **numeric grounding** (accepting `25 bps` or `0.25%`) before anything enters DuckDB. | `backend/src/green_yield/extraction/pdf_parser.py`<br>`backend/src/green_yield/extraction/slb_extractor.py`<br>`backend/src/green_yield/extraction/verifier.py` |
| **M3.1 — Stochastic SPT & Option Pricer** | Antithetic Monte Carlo simulator (`gbm` + `bounded_linear`), historical out-of-sample `as_of_year` backtester, binary step-up option pricer. | `gbm` keeps carbon intensity strictly positive; `bounded_linear` keeps `%` KPIs in `[0, 100]`. Discounting step-ups at `r(t) + z_vanilla` prices credit-contingency accurately. | `backend/src/green_yield/quant/spt_simulator.py`<br>`backend/src/green_yield/quant/slb_option.py` |
| **M3.2 — Forensics, Optimizer & FastAPI** | 4-Factor Credibility Score (0–100), inverse Sell-Side DCM Optimizer, FastAPI REST endpoints + static JSON snapshot exporter. | Closed-form PV scaling rounded to `5 bps` IB increments gives instant optimization; `snapshot.json` eliminates cold-start lag on static deployments. | `backend/src/green_yield/quant/forensics.py`<br>`backend/src/green_yield/quant/structuring.py`<br>`backend/src/green_yield/api/` |
| **M4 — Light Executive BI Frontend** | Next.js 15 + TypeScript + Tailwind v4 + Apache ECharts Light BI Suite: Portfolio Summary, Dual-Lens Workbench, Citation Drawer, Print Tear-Sheet, PDF Auditor. | Mirrored TypeScript contracts catch schema drift at compile time; Light Executive BI design (`#f3f5f9` canvas, `#13294b` navy headers, inline data bars) mirrors corporate portfolio suites. | `frontend/src/types/greenYield.ts`<br>`frontend/src/components/`<br>`frontend/src/app/` |

---

## 3. Data Sources & Provenance Transparency

Every input in Green-Yield is tracked with explicit provenance—zero hidden assumptions:

| Data Layer | Source | Format & Convention | Refresh / Provenance Notes |
| :--- | :--- | :--- | :--- |
| **USD Risk-Free Curve** | **FRED** (`DGS3MO`–`DGS30`) | Semi-annual constant-maturity **par yields** | Live HTTP CSV fetch via `curve_loaders.py`; skips `.` US holiday entries; bootstrapped to continuous zero rates. |
| **EUR Risk-Free Curve** | **ECB Data Portal** (`YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_*`) | **Continuously compounded zero** spot rates (AAA sovereigns) | Live single-call SDMX CSV fetch (`3M`–`30Y`); directly ingested as continuous zero rates without double-conversion. |
| **SLB Terms & SPT Clauses** | Official Offering Circulars, SLB Frameworks & Trigger Notices | KPI, baseline, target, observation date, step-up bps, call dates | Real-world structures for 10 Global + APAC issuers, each anchored by `Citation` objects (`document_title`, `page_number`, `verbatim_quote`). |
| **Historical KPI Trajectories** | Issuer Sustainability & SLB Progress Reports (`2017–2025`) | Annual verified observations (`68` rows) | Includes real-world miss trajectories (**Enel** `411 → 160` in 2023 vs `148` target; **Suzano** `0.208 → 0.194` in 2025 vs `0.190` target). |
| **Secondary Bond Prices** | Seeded benchmark dataset (`slb_universe.json`) | Clean prices per `100` face (`as_of = 2026-12-03`) | Explicitly tagged `source = "CALIBRATED_BENCHMARK"`, `is_indicative = True`. Designed so live **FINRA TRACE**, **Börse Frankfurt**, or **Bloomberg/Refinitiv** prints drop straight into `market_quotes` with zero code changes. |

### The 10-Issuer Global + APAC Benchmark Universe

| Issuer | Region / Sector | CCY | SLB ISIN | Step-Up | Key Analytical / Structural Highlight |
| :--- | :--- | :---: | :--- | :---: | :--- |
| **Enel Finance Intl** | Europe / Utilities | USD | `US29278GAQ10` | `+25 bps` | **Real 2023 Miss Case Study:** Out-of-sample `as_of=2022` predicts `97.1%` miss probability prior to actual `160 vs 148 gCO2eq/kWh` miss. |
| **Suzano Austria** | Americas / Materials | USD | `US87034CAB41` | `+25 bps` | **Real 2026 Miss Case Study:** Out-of-sample `as_of=2024` predicts `67.3%` miss probability prior to March 2026 step-up trigger. |
| **SK Hynix** | APAC / Semis | USD | `USY8085FBK58` | `+75 bps` | **Hidden Buy-Side Alpha:** Trades `-4.7 bps` tighter raw, but `+75 bps` option is worth `+64.1 bps` (`+59.4 bps` cheap). |
| **New World Dev.** | APAC / Real Estate | USD | `XS2243641770` | `+25 bps` | **Bounded `%` KPI:** Models `% Renewable` using `bounded_linear` in `[0, 100]`; HK high-yield credit (`~495 bps` Z-spread). |
| **UltraTech Cement** | APAC / Materials | USD | `USY9048BAA18` | `+75 bps` | **Short Penalty Tail Trap:** March 2030 observation leaves just `0.5y / 10.0y` (`5.0%`) tail → `RICH_AVOID_SLB` (`-6.4 bps`). |
| **Holcim Finance** | Europe / Materials | EUR | `XS2261215011` | `+75 bps` | **Final-Period Step-Up:** Dec 2030 test on April 2031 bond (`3.1%` tail); EUR `ACT/ACT (ICMA)` convention. |
| **Chanel Ceres** | Europe / Luxury | EUR | `XS2239845253` | `+75 bps` | **Redemption Premium Payout:** Bullet maturity premium rather than running coupon; on track (`0%` miss) while `-11 bps` tight (`RICH`). |
| **Tesco Corp. Treas.** | Europe / Retail | EUR | `XS2297594333` | `+25 bps` | **Achieved Historical Target:** FY2025/26 target achieved (`955 <= 980 ktCO2e`); BAU-achievable & Scope 3 excluded (`47/100`). |
| **JBS USA Lux** | Americas / Food | USD | `US46590XAP15` | `+25 bps` | **Classic Greenwash Flag:** Material Scope 3 excluded, `0.15%` CFO CapEx bite (`$1.8M` vs `$1,150M`), `9.5%` tail (`40/100`). |
| **Teva Pharm.** | Global / Healthcare | USD | `US88167AAS06` | `+25 bps` | **Call-Before-Step-Up Escape Hatch:** Par call (`2028-09-15`) precedes step-up (`2029-03-15`), scoring `0/25` on call protection (`35/100`). |

---

## 4. Quantitative Logic & Mathematical Methodology

### 4.1 Day-Count Conventions & Bond Cash Flows
- **Backward Schedule Generation:** Coupon dates step backward from `maturity_date` via `relativedelta` so day-of-month anchors match QuantLib `DateGeneration.Backward`.
- **Day-Count Conventions (`year_fraction`):**
  - **USD Corporates (`30/360 Bond Basis`):** $\frac{360(y_2 - y_1) + 30(m_2 - m_1) + (d_2 - d_1)}{360}$ with month-end `31 → 30` snapping.
  - **EUR Corporates (`ACT/ACT ICMA`):** $\frac{1}{f} \times \frac{\text{days}(t_1, t_2)}{\text{days}(\text{ref\_start}, \text{ref\_end})}$.
  - **Time-to-Cash-Flow (`ACT/ACT ISDA`):** Splits calendar intervals across Jan 1 boundaries using `366` for leap years and `365` for non-leap years.
- **Price, Yield & Risk Sensitivities:**
  $$\text{Dirty Price} = \text{Clean Price} + \text{Accrued Interest} = \sum_{k=0}^{N-1} CF_k \left(1 + \frac{y}{f}\right)^{-(w + k)}$$
  where $w$ is the fractional remaining period from settlement to the next coupon date. `ytm_from_clean_price` solves via `scipy.optimize.brentq` (`xtol = 1e-12`). Central finite differences (`±1 bp`) compute **DV01** and **Convexity**.

### 4.2 Sovereign Curve Bootstrapping, G-Spread & Z-Spread
- **Par-to-Zero Bootstrapping (USD FRED):** Given semi-annual par coupon $c_T$ interpolated via monotonicity-preserving **PCHIP**, the zero discount factor at semi-annual tenor $T$ is solved recursively:
  $$DF(T) = \frac{1 - \frac{c_T}{2} \sum_{j < T} DF(t_j)}{1 + \frac{c_T}{2}}, \qquad r_{\text{zero}}(T) = -\frac{\ln DF(T)}{T}$$
- **Continuous Zero Ingestion (EUR ECB):** ECB `SV_C_YM.SR_*` spot rates are already continuously compounded, so $DF(T) = e^{-r_{\text{zero}}(T) \cdot T}$.
- **Z-Spread vs. G-Spread:**
  - **G-Spread** $= \text{YTM}_{\text{bond}} - y_{\text{par}}(T_{\text{mat}})$ (shortcut at maturity).
  - **Z-Spread** solves for the constant shift $z$ across the entire currency-matched zero curve:
    $$\text{Dirty Price} = \sum_k CF_k \cdot e^{-(r_{\text{zero}}(t_k) + z) t_k}$$

### 4.3 Issuer-Matched Vanilla Curve & Raw Greenium
For each SLB, we filter `vanilla_bonds` strictly by `issuer_id` and `currency`, compute each vanilla bond's Z-spread, sort by `years_to_maturity`, and linearly interpolate (or extrapolate if unbracketed, flagged via `BracketStatus`) to obtain $z_{\text{vanilla}}(T_{\text{SLB}})$:
$$\text{Raw Greenium (bps)} = \left(z_{\text{SLB, market}} - z_{\text{vanilla}}(T_{\text{SLB}})\right) \times 10{,}000$$
- **Negative (`< 0`):** SLB trades *tighter* than the vanilla curve (issuer enjoys a greenium discount).
- **Positive (`> 0`):** SLB trades *wider* (cheaper) than the vanilla curve.

### 4.4 Stochastic KPI Simulation & Out-of-Sample Backtesting
- **GBM Process (Positive Intensity / Absolute Emissions):** From historical observations $(y_i, V_i)$, compute annualized log-changes $g_i = \frac{\ln(V_i / V_{i-1})}{y_i - y_{i-1}}$:
  $$\hat{\mu}_{\log} = \bar{g} + \Delta_{\text{drift}}, \qquad \hat{\sigma} = \max\left(s_g, 0.03\right) \times m_{\text{vol}}$$
  Paths evolve annually via $V_{t+1} = V_t \exp(\hat{\mu}_{\log} + \hat{\sigma} Z)$ using **antithetic variates** (`5,000` normals paired with `-Z` → `10,000` symmetric paths).
- **Bounded Linear Process (`%` Increase KPIs):** Annual increments clipped strictly to `[0, 100]`, with `min_sigma = 3.0` percentage points.
- **Miss Probability:** $P(\text{Miss}) = \frac{1}{N}\sum_{m=1}^{N} \mathbb{I}(V_T^{(m)} \text{ misses SPT})$. When `as_of_year` is passed, history is truncated at `as_of_year` for zero look-ahead backtesting; when `valuation_date` is past a resolved observation with reported actuals, `resolution_status` resolves deterministically (`1.0` or `0.0`).

### 4.5 Embedded Digital Option Valuation & Mispricing Signal
An SLB decomposes into a vanilla bond plus a credit-contingent digital option on the SPT trigger. Conditional on missing, the extra step-up cash flows $\Delta CF_k$ are discounted at the **issuer's own credit curve** $r_{\text{zero}}(t_k) + z_{\text{vanilla}}$:
$$\text{Option PV} = P(\text{Miss}) \times \sum_k \Delta CF_k \cdot e^{-(r_{\text{zero}}(t_k) + z_{\text{vanilla}}) t_k}$$
Adding `Option PV` to the vanilla-fair dirty price of the SLB's base cash flows produces `fair_slb_clean`, whose implied base Z-spread $z_{\text{fair}}$ defines:
$$\text{Option Value (bps)} = (z_{\text{vanilla}} - z_{\text{fair}}) \times 10{,}000$$
$$\text{Option-Adjusted Mispricing (bps)} = (z_{\text{SLB, market}} - z_{\text{fair}}) \times 10{,}000 \approx \text{Raw Greenium} + \text{Option Value}$$
- `> +3.0 bps` → **`CHEAP_BUY_SLB`**
- `< -3.0 bps` → **`RICH_AVOID_SLB`**
- `[-3.0, +3.0] bps` → **`FAIR_VALUE`**

### 4.6 4-Factor Greenwashing Forensics (0–100 Credibility Score)
Each pillar contributes **0 to 25 points**:
1. **CFO Economic Arbitrage (`CFO_ARBITRAGE`):** $\text{Incentive Ratio} = \frac{\text{PV(Max Conditional Penalty \$M)}}{\text{Estimated Abatement CapEx \$M}}$. `< 0.5%` (or `< 0.50` pts/100) → `FAIL (5 pts)`; `0.5%–2.0%` → `WARN (15 pts)`; `>= 2.0%` → `PASS (25 pts)`.
2. **Penalty Tail Coverage (`PENALTY_TAIL`):** $\text{Tail Ratio} = \frac{\text{Years from Step-Up Effective Date to Maturity}}{\text{Total Bond Tenor}}$. `< 15%` → `FAIL (5 pts)`; `15%–30%` → `WARN (15 pts)`; `>= 30%` → `PASS (25 pts)`. (Bullet redemption premiums `>= 75 bps` → `WARN 18 pts`).
3. **Call-Before-Step-Up Protection (`CALL_BEFORE_STEP_UP`):** If `first_call_date <= step_up_effective_date` → `FAIL (0 pts)`; else `PASS (25 pts)`.
4. **KPI Materiality & Ambition (`MATERIALITY_AMBITION`):** Starts at `25 pts`; deducts `15` if material Scope 3 is excluded, `8` if BAU-achievable (`p_miss < 15%`), `5` if not SBTi-validated.

Crossing **Credibility `= 55`** (X-axis) and **OA Mispricing `= 0 bps`** (Y-axis) forms the **2×2 Command Center Quadrant**.

### 4.7 Inverse Sell-Side DCM Structuring Optimizer
`solve_optimal_dcm_structure` repairs weak structures in three deterministic steps:
1. Removes any pre-step-up call escape hatch.
2. Shifts `target_observation_date` earlier until the penalty tail covers `>= 35%` of bond tenor.
3. Scales `step_up_bps` linearly (rounded up to standard `5 bps` IB increments) so `PV(Penalty) >= max(1.50 pts/100, 2.0% × Abatement CapEx)`.

### 4.8 Programmatic Anti-Hallucination Citation Verification
`CitationVerifier` audits every extracted clause against raw `PyMuPDF` pages:
- **Text Check:** Exact normalized substring (`VERIFIED_EXACT`) → sliding-window `SequenceMatcher >= 0.85` (`VERIFIED_FUZZY`) → cross-page search (`PAGE_MISMATCH`) → `HALLUCINATED_UNVERIFIED` (`REJECTED`).
- **Numeric Grounding:** Verifies `target_value` and `step_up_bps` (accepting either bps or `%` equivalent, e.g., `25` or `0.25`) appear as parsed numeric tokens inside the cited quote (`UNGROUNDED_NUMBER` → `REJECTED`).

---

## 5. How to Run & Use Every Screen of the Dashboard

### Starting Locally (2 Terminals)

```bash
# Terminal 1: FastAPI Quant & PDF Extraction Engine (port 8000)
cd /Users/jeff/.gemini/antigravity/scratch/green-yield/backend
uv run uvicorn green_yield.api.app:app --reload

# Terminal 2: Next.js Executive BI Dashboard (port 3000)
cd /Users/jeff/.gemini/antigravity/scratch/green-yield/frontend
npm run dev
```

Open **`http://localhost:3000`**. Confirm the top-right status pill displays **`Live FastAPI Engine`** (green dot). *(If FastAPI is stopped, the UI automatically falls back to `Snapshot Mode` using `frontend/public/data/snapshot.json`.)*

*(Optional refresh command if you want to pull newer FRED/ECB curves and re-export `snapshot.json`:)*
```bash
cd /Users/jeff/.gemini/antigravity/scratch/green-yield/backend
uv run python -m green_yield.data.curve_loaders
uv run python -m green_yield.data.universe_loader
uv run python -c "from green_yield.api import GreenYieldService; GreenYieldService().export_static_snapshot('../frontend/public/data/snapshot.json')"
```

### Screen-by-Screen User Guide
1. **Portfolio Summary (`/`):**
   - **Header Bar:** Displays live `FRED UST (5Y / 10Y)` and `ECB AAA (5Y / 10Y)` sovereign rates and valuation date.
   - **Filter & Range Ribbon:** Slice the universe by `Region`, `Currency`, `Sector`, `Quadrant`, `Red Flags Only`, `Min Credibility Score`, and `Min Step-Up (bps)`.
   - **Portfolio BI Row:** Compare issuers side-by-side via inline Option Value bars, Sector Avg Mispricing bar chart, and Quadrant Mix donut.
   - **2×2 Quadrant & Screener Table:** Click any bubble or table row to jump into that issuer's workbench.
2. **Issuer Workbench (`/issuers/[issuerId]`):**
   - **Buy-Side Credit Lens:** Inspect the matched Vanilla Curve vs. SLB Spread plot, 10,000-path Monte Carlo cone, CFO Arbitrage meter, and 4-Factor Scorecard. On **ENEL**, **SUZANO**, or **TESCO**, click **"Run Out-of-Sample Backtest"** to freeze history prior to the observation date and compare pre-event predictions against realized outcomes.
   - **Sell-Side DCM Structuring Sandbox:** Switch tabs to drag step-up bps, observation year, target ambition, emissions drift shock, volatility multiplier, and call protection—or click **"Solve Optimal ICMA Structure"** to auto-generate a credible restructuring pitch.
   - **Prospectus Citations Drawer & 1-Page IB Tear-Sheet:** Click **Prospectus Citations** to verify page-grounded source text, or **Export 1-Page IB Tear-Sheet** (`window.print()`) for a clean Investment Committee PDF.
3. **PDF Citation Auditor (`/auditor`):**
   - Upload any SLB PDF (`POST /api/extraction/audit-pdf`) or click the two **Interactive Audit Gate Demos** (`PASSED` vs `REJECTED`) to demonstrate how `CitationVerifier` blocks hallucinated quotes and ungrounded numbers.

---

## 6. Industry Presentation Playbook (For MDs, VPs & Recruiters)

### The 3-Minute Live Demo Script

1. **Hook (20 sec — Portfolio Summary `/`):**  
   *"I noticed most ESG tools just output arbitrary 0–100 scores. I wanted to price Sustainability-Linked Bonds the way a credit trading desk and a DCM team actually look at them—in basis points, option value, and CFO incentives. Here on the landing page, every issuer is priced over live FRED USD and ECB EUR sovereign curves and mapped onto Credibility vs. Option-Adjusted Mispricing."*
2. **Buy-Side Alpha Insight (40 sec — Point to `SKHYNIX` vs. `ULTRATECH`):**  
   *"Look at SK Hynix: on a naive raw greenium basis, it trades `4.7 bps` tighter than its vanilla curve. But our Monte Carlo model prices its `+75 bps` step-up option at `+64.1 bps`, making it `+59.4 bps` cheap (`BUY SLB`). Meanwhile UltraTech trades `9.0 bps` tight, yet its late 2030 observation leaves only a 6-month penalty tail worth `2.6 bps`—flagging it `AVOID (RICH)`."*
3. **Model Validation Proof (45 sec — Open `ENEL` → Click Out-of-Sample Backtest):**  
   *"To prove the trajectory engine isn't curve-fitting, here is Enel's real 2023 step-up miss. When we freeze the model out-of-sample in `2022` with zero look-ahead, it assigns a **`97.1%` probability of missing** the `148` target before Enel actually reported `160` in 2023—and does the same on Suzano ahead of its March 2026 miss."*
4. **Sell-Side DCM Pitch (45 sec — Switch to `TEVA` → `Sell-Side DCM Sandbox` → Click `Solve Optimal ICMA Structure`):**  
   *"Switching hats to Sell-Side DCM: Teva scores `35/100` because it has a par call in `2028-09` six months before its `2029-03` step-up, plus a `0.21%` CFO CapEx bite. Clicking **Solve Optimal ICMA Structure** removes the call escape, shifts observation to `2026`, and sizes the step-up to `+90 bps`, lifting credibility from `35` to `100` and solving the fair new-issue Z-spread. One click exports a 1-page IC/Client Memo."*
5. **Auditability & Scalability (30 sec — Open `Citation Drawer` or `/auditor` Hallucination Demo):**  
   *"Every extracted parameter links back to its PDF page, and our programmatic verifier rejects LLM numeric hallucinations—the exact pipeline I'm extending in Phase 2 to screen HKEX IFRS S2 filings for transition debt origination."*

### Tailoring Your Pitch by Role
- **Sell-Side IB (Sustainable Finance / DCM / LevFin):** Emphasize the **Sell-Side DCM Sandbox**, **Call-Before-Step-Up loophole detection**, **CFO CapEx Arbitrage**, and **1-Page Deal Memo export**.
- **Buy-Side Fixed Income / ESG Credit:** Emphasize **currency-matched Z-spread bootstrapping**, **Issuer-Matched Vanilla Interpolation (`BracketStatus`)**, **Option-Adjusted Mispricing rankings**, and **Enel/Suzano Out-of-Sample Backtests**.
- **ESG Quant / Risk / Data Science:** Emphasize **QuantLib cross-verification (`68/68` tests)**, **antithetic Monte Carlo (`gbm` vs `bounded_linear`)**, **DuckDB + Pydantic v2 contracts**, and **programmatic numeric-grounding citation audit**.

### Top 6 Tough MD Questions & How to Answer Them Confidently

1. **Q: "Where did you get your bond prices without Bloomberg?"**  
   *Answer:* *"Risk-free curves are pulled live from FRED (USD par yields, bootstrapped to zero) and ECB (EUR AAA continuous spot). Because live corporate bond feeds sit behind terminal paywalls, the 30 clean prices in the demo seed are transparently tagged `CALIBRATED_BENCHMARK` (`is_indicative=true`) at realistic rating-matched spreads, while the `market_quotes` DuckDB schema is ready to ingest live FINRA TRACE, Börse Frankfurt, or a single CSV export from Bloomberg with zero code changes."*
2. **Q: "Isn't 5–7 annual emissions observations too short to calibrate GBM volatility?"**  
   *Answer:* *"Yes—which is exactly why we enforce a `3%` annualized volatility floor (`min_sigma=0.03`, `3.0` pts for percentages) so low-sample issuers never look spuriously certain, use antithetic variates for variance reduction, and expose Drift Shock and Volatility Multiplier sliders in the Sandbox so a banker can stress-test structural breaks rather than blindly trusting historical drift."*
3. **Q: "Why discount the step-up cash flows at `r(t) + z_vanilla` instead of the Treasury curve?"**  
   *Answer:* *"Because the step-up coupon is credit-contingent—if the issuer defaults before the step-up date, the bondholder doesn't receive those extra 25 bps. Discounting at the issuer's matched vanilla credit curve prices survival probability consistently."*
4. **Q: "How did you verify your bond math isn't buggy?"**  
   *Answer:* *"Every core primitive—`30/360`, `ACT/ACT ISDA`, `ACT/ACT ICMA`, clean/dirty price, YTM, duration, DV01, convexity, and Z-spread—was written from first principles in Python and cross-checked directly against `QuantLib 1.44` across 68 automated `pytest` assertions."*
5. **Q: "Why build a deterministic citation verifier on top of Gemini?"**  
   *Answer:* *"In banking, an LLM that gets a step-up wrong (`75 bps` vs `25 bps`) is worse than useless—it's a liability. Our `CitationVerifier` treats LLM output as untrusted until it passes substring/fuzzy matching on the cited page AND numeric token grounding against the exact quote."*
6. **Q: "How does this scale to provide ongoing commercial value to a bank?"**  
   *Answer:* *"The exact same `PyMuPDF → CitationVerifier → DuckDB → Quant Engine` pipeline scales horizontally from 10 SLB prospectuses to 100+ HKEX IFRS S2 corporate filings—automatically flagging issuers with heavy transition CapEx gaps and feeding them directly into the DCM Structuring Sandbox as origination pitch candidates."*

### CV-Ready Project Bullets (Tailored to Your CV)
- **Green-Yield — SLB Option Pricing, Greenwashing Forensics & DCM Structuring Platform** | *Python, QuantLib, FastAPI, DuckDB, Next.js, ECharts*
  - Engineered a full-stack sustainable fixed-income platform pricing embedded SLB step-up options over live currency-matched sovereign curves (FRED USD bootstrapped par-to-zero; ECB EUR continuous spot), verifying custom bond, DV01, and Z-spread math against QuantLib (`68/68` unit tests).
  - Calibrated an antithetic Monte Carlo KPI trajectory engine (`10,000` paths; GBM & bounded linear) across 10 Global/APAC USD & EUR issuers; validated out-of-sample miss signals ahead of real-world step-ups on Enel (`97.1%` `as_of=2022`) and Suzano (`67.3%` `as_of=2024`).
  - Built a 4-factor greenwashing forensics scorecard (CFO penalty-vs-CapEx arbitrage, penalty tail coverage, call-before-step-up detection, Scope 3 materiality), an inverse Sell-Side DCM optimizer, a `PyMuPDF` + Gemini numeric-grounding citation auditor, and an interactive Next.js + ECharts BI workbench with 1-click IC tear-sheet export.
