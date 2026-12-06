export type Currency = "USD" | "EUR";

export type QuadrantCategory =
  | "credible_alpha"
  | "cheap_with_loopholes"
  | "credible_rich"
  | "overpriced_greenwash";

export type ForensicStatus = "pass" | "warn" | "fail";

export type SPTResolutionStatus =
  | "projected"
  | "pending_verification"
  | "resolved_missed"
  | "resolved_achieved";

export type BracketStatus =
  | "bracketed"
  | "extrapolated_short"
  | "extrapolated_long"
  | "single_pair";

export interface YieldCurvePoint {
  tenor_years: number;
  rate: number;
}

export interface CurveResponse {
  currency: Currency;
  as_of_date: string;
  source: string;
  curve_type: string;
  compounding: string;
  raw_points: YieldCurvePoint[];
  bootstrapped_zero_points: YieldCurvePoint[];
}

export interface UniverseIssuerSummary {
  issuer_id: string;
  issuer_name: string;
  region: string;
  country: string;
  sector: string;
  credit_rating: string;
  slb_isin: string;
  currency: Currency;
  maturity_date: string;
  coupon_rate: number;
  step_up_bps: number;
  p_miss: number;
  resolution_status: SPTResolutionStatus;
  raw_greenium_z_spread_bps: number;
  option_value_bps: number;
  option_adjusted_mispricing_bps: number;
  relative_value_signal: "CHEAP_BUY_SLB" | "FAIR_VALUE" | "RICH_AVOID_SLB";
  credibility_score: number;
  quadrant: QuadrantCategory;
  cfo_incentive_ratio: number | null;
  red_flags: string[];
}

export interface UniverseResponse {
  valuation_date: string;
  total_issuers: number;
  issuers: UniverseIssuerSummary[];
}

export interface Citation {
  document_title: string;
  document_url: string | null;
  page_number: number;
  verbatim_quote: string;
}

export interface SPTClause {
  kpi_name: string;
  kpi_unit: string;
  baseline_year: number;
  baseline_value: number;
  target_value: number;
  direction: "decrease" | "increase";
  target_observation_date: string;
  step_up_bps: number;
  step_up_effective_date: string;
  payout_type: "coupon_step_up" | "redemption_premium";
  citations: Citation[];
}

export interface SLBBond {
  isin: string;
  issuer_id: string;
  issuer_name: string;
  sector: string;
  currency: Currency;
  issue_date: string;
  maturity_date: string;
  coupon_rate: number;
  frequency: number;
  day_count: string;
  face_value: number;
  amount_issued_millions: number | null;
  callable: boolean;
  first_call_date: string | null;
  call_price: number | null;
  spts: SPTClause[];
}

export interface IssuerProfile {
  issuer_id: string;
  issuer_name: string;
  region: "APAC" | "Europe" | "Americas";
  country: string;
  sector: string;
  credit_rating: string;
  estimated_abatement_capex_millions: number | null;
  sbti_aligned: boolean;
  scope3_material_excluded: boolean;
  notes: string;
}

export interface MarketQuote {
  isin: string;
  quote_date: string;
  clean_price: number;
  source: string;
  is_indicative: boolean;
}

export interface EmissionsObservation {
  issuer_id: string;
  year: number;
  kpi_name: string;
  kpi_unit: string;
  value: number;
  verified: boolean;
  source: string;
}

export interface VanillaCurvePoint {
  isin: string;
  maturity_date: string;
  years_to_maturity: number;
  clean_price: number;
  ytm: number;
  z_spread: number;
  modified_duration: number;
}

export interface GreeniumSummary {
  slb_isin: string;
  issuer_id: string;
  issuer_name: string;
  currency: Currency;
  valuation_date: string;
  slb_years_to_maturity: number;
  slb_clean_price: number;
  slb_ytm: number;
  slb_z_spread: number;
  interp_vanilla_ytm: number;
  interp_vanilla_z_spread: number;
  raw_greenium_ytm_bps: number;
  raw_greenium_z_spread_bps: number;
  bracket_status: BracketStatus;
  nearest_maturity_gap_years: number;
  vanilla_points: VanillaCurvePoint[];
}

export interface PercentileBand {
  year: number;
  p10: number;
  p25: number;
  p50: number;
  p75: number;
  p90: number;
}

export interface SPTSimulationResult {
  kpi_name: string;
  kpi_unit: string;
  direction: "decrease" | "increase";
  target_value: number;
  target_year: number;
  resolution_status: SPTResolutionStatus;
  last_observed_year: number;
  last_observed_value: number;
  calibrated_drift: number;
  calibrated_volatility: number;
  process_type: "gbm" | "bounded_linear";
  n_paths: number;
  p_miss: number;
  median_at_target: number;
  bau_achievable: boolean;
  fan_chart: PercentileBand[];
}

export interface SPTOptionBreakdown {
  kpi_name: string;
  payout_type: "coupon_step_up" | "redemption_premium";
  step_up_bps: number;
  p_miss: number;
  resolution_status: SPTResolutionStatus;
  conditional_penalty_pv_per_100: number;
  expected_option_pv_per_100: number;
  conditional_penalty_pv_millions: number | null;
  remaining_step_up_periods: number;
  penalty_tail_years: number;
}

export interface SLBValuationResult {
  slb_isin: string;
  issuer_id: string;
  issuer_name: string;
  currency: Currency;
  valuation_date: string;
  market_slb_z_spread_bps: number;
  vanilla_interp_z_spread_bps: number;
  raw_greenium_z_spread_bps: number;
  total_option_pv_per_100: number;
  option_value_bps: number;
  fair_slb_z_spread_bps: number;
  option_adjusted_mispricing_bps: number;
  relative_value_signal: "CHEAP_BUY_SLB" | "FAIR_VALUE" | "RICH_AVOID_SLB";
  spt_breakdowns: SPTOptionBreakdown[];
  simulations: SPTSimulationResult[];
}

export interface ForensicCheck {
  code: string;
  title: string;
  status: ForensicStatus;
  score: number;
  max_score: number;
  metric_value: string;
  explanation: string;
}

export interface ForensicsReport {
  slb_isin: string;
  issuer_id: string;
  credibility_score: number;
  quadrant: QuadrantCategory;
  cfo_incentive_ratio: number | null;
  total_conditional_penalty_pv_millions: number | null;
  estimated_abatement_capex_millions: number | null;
  original_tail_ratio: number;
  has_call_before_step_up_risk: boolean;
  scope3_material_excluded: boolean;
  bau_achievable: boolean;
  checks: ForensicCheck[];
  red_flags: string[];
}

export interface BacktestSummary {
  as_of_year: number;
  target_year: number;
  target_value: number;
  actual_outcome_value: number;
  actual_missed: boolean;
  out_of_sample_p_miss: number;
  out_of_sample_median: number;
  simulation: SPTSimulationResult;
}

export interface IssuerDetailResponse {
  issuer: IssuerProfile;
  slb: SLBBond;
  quote: MarketQuote;
  greenium: GreeniumSummary;
  valuation: SLBValuationResult;
  forensics: ForensicsReport;
  emissions_history: EmissionsObservation[];
  backtest: BacktestSummary | null;
}

export interface DCMSandboxParams {
  step_up_bps?: number;
  observation_year?: number;
  target_value?: number;
  remove_call_before_step_up?: boolean;
  drift_shift?: number;
  vol_multiplier?: number;
}

export interface DCMStructureEvaluation {
  proposed_step_up_bps: number;
  proposed_observation_date: string;
  proposed_step_up_effective_date: string;
  proposed_target_value: number;
  call_protected: boolean;
  p_miss: number;
  option_value_bps: number;
  fair_issue_z_spread_bps: number;
  conditional_penalty_pv_per_100: number;
  conditional_penalty_pv_millions: number | null;
  cfo_incentive_ratio: number | null;
  original_tail_ratio: number;
  credibility_score: number;
  passes_icma_credibility: boolean;
  forensics: ForensicsReport;
  fan_chart: PercentileBand[];
}

export interface DCMOptimizationResult {
  issuer_id: string;
  slb_isin: string;
  current: DCMStructureEvaluation;
  recommended: DCMStructureEvaluation;
  recommendations: string[];
}

export interface CitationAuditEntry {
  field_name: string;
  citation: Citation;
  status:
    | "verified_exact"
    | "verified_fuzzy"
    | "page_mismatch"
    | "hallucinated_unverified";
  match_score: number;
  detected_page: number | null;
  numeric_grounded: boolean;
  message: string;
}

export interface ExtractionAuditReport {
  document_title: string;
  total_pages: number;
  pages_scanned: number[];
  backend_name: string;
  verification_status: "PASSED" | "NEEDS_REVIEW" | "REJECTED";
  verified_citations_ratio: number;
  spts: SPTClause[];
  callable_detected: boolean;
  first_call_date: string | null;
  call_citations: Citation[];
  citation_audits: CitationAuditEntry[];
  audit_flags: string[];
}

export interface StaticSnapshot {
  curves: CurveResponse[];
  universe: UniverseResponse;
  issuers: Record<string, IssuerDetailResponse>;
}
