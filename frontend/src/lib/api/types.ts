/** Shapes returned by the ComplyLine API. Kept in step with the api.py files under backend/app. */

export type Role = "submitter" | "compliance" | "legal" | "admin";

export interface User {
  id: string;
  org_id: string;
  email: string;
  name: string;
  role: Role;
  department: string;
  company: string;
  created_at: string;
  last_login: string | null;
  is_active: boolean;
  must_change_password: boolean;
}

export interface Session {
  token: string;
  user: User;
}

export type SubmissionStatus =
  | "analyzing"
  | "pending"
  | "in_review"
  | "approved"
  | "rejected"
  | "escalated"
  | "failed";

export type Severity = "high" | "medium" | "low" | "pass";
export type Priority = "normal" | "high" | "urgent";
export type Decision = "approved" | "rejected" | "escalated" | "in_review";

export interface FindingCounts {
  high: number;
  medium: number;
  low: number;
  pass: number;
}

/** A row in a list of submissions (no document text). */
export interface SubmissionSummary {
  id: string;
  title: string;
  document_name: string;
  doc_type: string;
  product: string;
  channel: string;
  submitted_by: string;
  submitter_name: string | null;
  submitter_email: string | null;
  status: SubmissionStatus;
  priority: Priority;
  regulations: string[];
  run_conflict: boolean;
  submitted_at: string;
  reviewed_at: string | null;
  analysis_error: string;
  /** Absent only while an older API version is still being replaced during a deploy. */
  finding_counts?: FindingCounts;
  conflict_count?: number;
  /** null when the document was never assessed (still analysing, or the analysis failed). */
  overall_risk?: Severity | null;
}

export interface Submission extends SubmissionSummary {
  document_text: string;
}

export interface Finding {
  id: string;
  regulation: string;
  severity: Severity;
  issue: string;
  detail: string;
  regulatory_citation: string;
  excerpt: string;
  recommendation: string;
  is_false_positive: boolean;
}

export interface Conflict {
  id: string;
  severity: Exclude<Severity, "pass">;
  category: string;
  title: string;
  new_doc_says: string;
  prior_says: string;
  prior_source: string;
  explanation: string;
  recommendation: string;
  is_false_positive: boolean;
}

export interface Review {
  id: string;
  decision: Decision;
  notes: string;
  reviewer_name: string | null;
  reviewed_at: string;
}

export interface SubmissionDetail {
  submission: Submission;
  findings: Finding[];
  conflicts: Conflict[];
  reviews: Review[];
}

export interface SubmissionProgress {
  id: string;
  status: SubmissionStatus;
  done: boolean;
  error?: string;
  finding_count?: number;
  conflict_count?: number;
  overall_risk?: Severity;
}

export interface Analytics {
  total_submissions: number;
  pending: number;
  total_conflicts: number;
  by_status: Partial<Record<SubmissionStatus, number>>;
  by_risk: Partial<Record<Severity, number>>;
  top_regulations: { regulation: string; severity: Severity; cnt: number }[];
}

export interface Notification {
  id: string;
  type: string;
  title: string;
  message: string;
  link: string;
  is_read: boolean;
  created_at: string;
}

export interface AuditEntry {
  id: string;
  user_email: string | null;
  action: string;
  entity_type: string;
  entity_id: string;
  detail: string;
  ip_address: string;
  timestamp: string;
}

export type RegulationCatalog = Record<string, { label: string; description: string }>;
export type DocTypes = Record<string, string>;

export interface MemoryDocument {
  source: string;
  doc_type: string;
  product: string;
  date: string;
  version: string;
}

export type MemoryStats = Record<string, number | string> & { total: number };

export interface KnowledgeStats {
  regulations: number;
  policies: number;
  agreements: number;
  total_chunks: number;
}

export interface KnowledgePreset {
  name: string;
  url: string;
  regulation: string;
}

export interface KnowledgeHit {
  score: number;
  source: string;
  regulation: string;
  text: string;
}

export interface Watch {
  id: string;
  regulation: string;
  source_url: string;
  source_name: string;
  last_checked: string | null;
  is_active: boolean;
  created_at: string;
}

export interface MonitorRun {
  checked: number;
  changed: number;
  errors: number;
}

export type Tier = "no_fee" | "mid_fee" | "premium" | "super_premium";

export interface BenchmarkSource {
  mode: "live" | "static";
  as_of: string | null;
  last_attempt: string | null;
  cards_read: number;
  cards_configured: number;
  per_tier: Record<Tier, { purchase_apr: string; comparables: string; cash_back: string; cards_used: string[] }>;
  note: string;
}

export type PricingStatus =
  | "EXCEEDS_CAP"
  | "NEAR_CAP"
  | "UNVERIFIED"
  | "BELOW_MARKET"
  | "GAP"
  | "AT_CAP"
  | "AT_MARKET"
  | "ABOVE_MARKET";

export interface PricingFinding {
  item: string;
  status: PricingStatus | string;
  current_value: string;
  benchmark: string;
  regulatory_max: string;
  revenue_opportunity: string;
  recommendation: string;
  impact_note?: string;
  risk?: string;
  annual_impact_usd?: number | null;
}

export interface PricingResult {
  tier: Tier;
  comparables: string[];
  benchmark_source: BenchmarkSource | null;
  accounts_assumed: number;
  initial_credit_line: number | null;
  summary: { findings: number; violations: number; constrained: number; quantified_upside_usd: number };
  findings: PricingFinding[];
  disclaimer: string;
}

export interface Operations {
  workers: { kind: string; last_seen_at: string }[];
  queue: Record<string, number>;
  schedules: { name: string; kind: string; next_run_at: string | null; last_run_at: string | null; enabled: boolean }[];
  failed_jobs: {
    id: string;
    kind: string;
    status: string;
    attempts: number;
    created_at: string;
    finished_at: string | null;
    last_error: string;
  }[];
}

/** Market intelligence: what issuers publish, read from their public pages. */
export type TermUnit = "percent" | "usd" | "months" | "days" | "share";
export type TierFilter = Tier | "all";

export interface MarketStat {
  term: string;
  label: string;
  unit: TermUnit;
  group: "rates" | "fees" | "rewards";
  cards: number;
  median: number;
  mean: number;
  low: number;
  high: number;
}

export interface MarketTermValue {
  value: number;
  /** The wording on the page that the value was read from. */
  evidence: string;
  source_url: string;
  source_kind: "terms" | "marketing";
  fetched_at: string;
}

export interface IndustryCard {
  card_key: string;
  issuer: string;
  card_name: string;
  tier: Tier;
  terms: Record<string, MarketTermValue>;
  /** Whether the card's full rates-and-fees table could be read, not only its headline figures. */
  full_table: boolean;
}

export interface IndustryPricing {
  tier: TierFilter;
  tiers: { key: TierFilter; label: string }[];
  as_of: string | null;
  last_attempt: string | null;
  refreshing: boolean;
  cards_configured: number;
  cards_read: number;
  cards_with_full_table: number;
  issuers_read: number;
  history_days: number;
  stats: MarketStat[];
  cards: IndustryCard[];
  note: string;
}

export interface HistoryPoint {
  date: string;
  cards: number;
  median: number;
  mean: number;
  low: number;
  high: number;
}

export interface PricingHistory {
  term: string;
  label: string;
  unit: TermUnit;
  tier: TierFilter;
  points: HistoryPoint[];
}

export interface WordingType {
  key: string;
  label: string;
  group: string;
  source: "terms" | "marketing";
  issuers: number;
  issuers_total: number;
  phrasings: number;
  top: { template: string; issuer_count: number } | null;
}

export interface WordingOverview {
  types: WordingType[];
  as_of: string | null;
  issuers_read: number;
  note: string;
}

export interface WordingExample {
  issuer: string;
  card_name: string;
  text: string;
  source_url: string;
  first_seen_at: string | null;
  last_seen_at: string | null;
}

export interface WordingGroup {
  /** The phrasing with its numbers shown as {N}. */
  template: string;
  issuers: string[];
  issuer_count: number;
  issuers_total: number;
  variants: number;
  examples: WordingExample[];
}

export interface WordingDetail {
  key: string;
  label: string;
  group: string;
  source: "terms" | "marketing";
  issuers_total: number;
  groups: WordingGroup[];
  note: string;
}

export interface WordingMatch extends WordingGroup {
  /** 0 to 1: how alike the pasted clause and this phrasing are. */
  score: number;
  clause_type: string;
  clause_label: string;
}

export interface WordingComparison {
  template: string;
  matches: WordingMatch[];
}

export interface MarketChange {
  id: string;
  detected_at: string;
  issuer: string;
  card_name: string;
  kind: "price" | "wording";
  subject: string;
  subject_label: string;
  old_value: string;
  new_value: string;
  source_url: string;
}

export interface MarketHealthCard {
  card_key: string;
  issuer: string;
  card_name: string;
  tier: Tier;
  marketing_url: string;
  terms_url: string;
  is_active: boolean;
  is_builtin: boolean;
  last_read_at: string | null;
  card_page: { status: "ok" | "failed"; error: string } | null;
  terms_page: { status: "ok" | "failed"; error: string; url: string } | null;
  values: number;
  values_from_table: number;
  clauses: number;
  held: { term: string; label: string; reason: string }[];
}

export interface MarketHealth {
  last_attempt: string | null;
  refreshing: boolean;
  cards: MarketHealthCard[];
  summary: { active: number; read: number; full_table: number; not_read: number; held: number };
}
