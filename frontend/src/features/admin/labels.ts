import type { AuditEntry, Decision } from "@/lib/api/types";
import { DECISION_LABEL, humanize } from "@/lib/format";

const ACTIONS: Record<string, string> = {
  login: "Signed in",
  login_failed: "Failed sign-in",
  login_blocked: "Sign-in blocked (too many attempts)",
  login_blocked_default_password: "Sign-in blocked (default password)",
  logout: "Signed out",
  change_password: "Changed own password",
  change_password_failed: "Failed password change",
  submit: "Submitted a document",
  submit_failed: "Submission failed",
  review_decision: "Recorded a decision",
  flag_false_positive: "Set a finding aside",
  create_user: "Added a user",
  activate_user: "Reactivated a user",
  deactivate_user: "Deactivated a user",
  reset_password: "Reset a password",
  run_revenue_analysis: "Ran a pricing check",
  refresh_market_pricing: "Refreshed competitor pricing",
  add_company_memory: "Added to company memory",
  delete_company_memory: "Removed from company memory",
  bulk_load_company_memory: "Loaded sample documents",
  kb_ingest: "Added a regulation source",
  kb_ingest_url: "Added a regulation source from the web",
  kb_load_preset: "Loaded an official source",
  kb_delete_source: "Removed a regulation source",
  add_reg_watch: "Added a watched page",
  run_reg_monitor_check: "Checked regulator pages",
  regulatory_change_detected: "Regulator page changed",
  regulatory_monitor_fetch_error: "Regulator page could not be read",
};

export const actionLabel = (action: string) => ACTIONS[action] ?? humanize(action);

/** The detail of an entry in words: a decision is stored as its code ("in_review"). */
export function detailText(entry: AuditEntry): string {
  if (entry.action === "review_decision") return DECISION_LABEL[entry.detail as Decision] ?? entry.detail;
  return entry.detail;
}
