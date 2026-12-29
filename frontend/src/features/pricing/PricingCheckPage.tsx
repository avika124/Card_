import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/feedback";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { Page, PageHeader } from "@/components/ui/layout";
import { Section, SectionHeader, textLink } from "@/components/ui/section";
import { Tab, TabPanel, Tabs, TabsList } from "@/components/ui/tabs";
import { useSubmissions } from "@/features/submissions/api";
import type { BenchmarkSource, PricingFinding, PricingResult } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDateTime, formatNumber, formatUsd, humanize, plural, TIER_LABEL } from "@/lib/format";

import { useCheckPricing } from "./api";

type Group = "violation" | "attention" | "opportunity" | "fine";

const STATUS: Record<string, { label: string; group: Group }> = {
  EXCEEDS_CAP: { label: "Over the legal limit", group: "violation" },
  NEAR_CAP: { label: "Close to the legal limit", group: "attention" },
  UNVERIFIED: { label: "Could not be verified", group: "attention" },
  BELOW_MARKET: { label: "Below market", group: "opportunity" },
  GAP: { label: "Not in the offer", group: "opportunity" },
  AT_CAP: { label: "At the legal limit", group: "fine" },
  AT_MARKET: { label: "In line with the market", group: "fine" },
  ABOVE_MARKET: { label: "Above market", group: "fine" },
};

const GROUPS: { key: Group; title: string; description: string }[] = [
  { key: "violation", title: "Over a legal limit", description: "These must be fixed before the offer goes out." },
  { key: "attention", title: "Needs a closer look", description: "Close to a limit, or a term the check could not read." },
  { key: "opportunity", title: "Room to adjust", description: "Priced below comparable cards, or a fee comparable cards charge that this offer does not." },
  { key: "fine", title: "No change indicated", description: "Within legal limits and in line with comparable cards." },
];

const INK: Record<Group, string> = {
  violation: "text-danger-700",
  attention: "text-warning-700",
  opportunity: "text-info-700",
  fine: "text-ink-3",
};
const MARK: Record<Group, string> = {
  violation: "bg-danger-500",
  attention: "bg-warning-500",
  opportunity: "bg-info-500",
  fine: "bg-neutral-500",
};

function describe(status: string) {
  return STATUS[status] ?? { label: humanize(status.toLowerCase()), group: "fine" as Group };
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-13 text-ink-3">{label}</dt>
      <dd className="mt-0.5 text-sm break-words text-ink">{value || "—"}</dd>
    </div>
  );
}

function FindingRow({ finding, group }: { finding: PricingFinding; group: Group }) {
  const status = describe(finding.status);
  const noAction = /^no change indicated\.?$/i.test(finding.recommendation.trim());
  return (
    <li className="border-b border-line px-1 py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h3 className="text-base font-semibold text-ink">{finding.item}</h3>
        <p className={cn("inline-flex items-center gap-1.5 text-sm font-medium", INK[group])}>
          <span className={cn("size-2 shrink-0", MARK[group])} aria-hidden />
          {status.label}
        </p>
      </div>
      <dl className="mt-2 grid gap-x-8 gap-y-3 sm:grid-cols-3">
        <Fact label="In this offer" value={finding.current_value} />
        <Fact label="Comparable cards" value={finding.benchmark} />
        <Fact label="Legal limit" value={finding.regulatory_max} />
      </dl>
      {(finding.revenue_opportunity || !noAction) && (
        <div className="mt-3 max-w-3xl space-y-1 text-sm text-ink-2">
          {finding.revenue_opportunity && <p>{finding.revenue_opportunity}</p>}
          {!noAction && (
            <p>
              <span className="font-semibold text-ink">Suggested: </span>
              {finding.recommendation}
            </p>
          )}
          {/* "Not quantified" notes are instructions for the engine's own tooling, not for a reviewer. */}
          {finding.impact_note && !/^not quantified/i.test(finding.impact_note) && <p className="text-13 text-ink-3">{finding.impact_note}</p>}
          {finding.risk && <p className="text-13 text-ink-3">Risk: {finding.risk}</p>}
        </div>
      )}
    </li>
  );
}

function BenchmarkNote({ source }: { source: BenchmarkSource | null }) {
  if (source?.mode === "live") {
    return (
      <p>
        Market figures were read from {source.cards_read} competitor card pages on {formatDateTime(source.as_of)}.{" "}
        <Link to="/pricing/market" className={textLink}>
          See the sources
        </Link>
      </p>
    );
  }
  return (
    <p>
      Market figures come from the built-in reference table, because live competitor data was not available.{" "}
      <Link to="/pricing/market" className={textLink}>
        Competitor pricing
      </Link>
    </p>
  );
}

function Results({ result }: { result: PricingResult }) {
  const grouped = GROUPS.map((group) => ({
    ...group,
    findings: result.findings.filter((finding) => describe(finding.status).group === group.key),
  })).filter((group) => group.findings.length > 0);
  const { violations, findings: checked, quantified_upside_usd: upside } = result.summary;

  return (
    <div className="space-y-10">
      <div>
        <h2 className={cn("font-serif text-2xl font-semibold tracking-tight", violations > 0 ? "text-danger-700" : "text-ink")}>
          {violations > 0 ? `${plural(violations, "term is", "terms are")} over a legal limit` : "No term is over a legal limit"}
        </h2>
        <p className="mt-2 max-w-3xl text-base text-ink-2">
          {violations > 0
            ? `Do not send this offer until ${violations === 1 ? "it is" : "they are"} corrected. `
            : "Every rate and fee the check could read is within the limits it tests. "}
          {plural(checked, "term was", "terms were")} checked and compared with {(TIER_LABEL[result.tier] ?? humanize(result.tier)).toLowerCase()} cards
          {result.initial_credit_line ? `, at a credit line of ${formatUsd(result.initial_credit_line)}` : "; the credit line is not stated"}.{" "}
          {upside > 0
            ? `Estimated upside: ${formatUsd(upside, true)} a year, assuming ${formatNumber(result.accounts_assumed)} accounts.`
            : "No revenue upside was found."}
        </p>
      </div>

      {grouped.map((group) => (
        <Section key={group.key} aria-labelledby={`group-${group.key}`}>
          <SectionHeader
            title={
              <span id={`group-${group.key}`}>
                {group.title} <span className="tabular font-sans text-sm font-normal text-ink-3">{group.findings.length}</span>
              </span>
            }
            description={group.description}
          />
          <ul className="mt-2 border-t border-line">
            {group.findings.map((finding) => (
              <FindingRow key={finding.item} finding={finding} group={group.key} />
            ))}
          </ul>
        </Section>
      ))}

      <div className="max-w-3xl space-y-2 text-13 text-ink-3">
        {result.comparables.length > 0 && <p>Comparable cards: {result.comparables.join(", ")}.</p>}
        <BenchmarkNote source={result.benchmark_source} />
        <p>{result.disclaimer}</p>
      </div>
    </div>
  );
}

export default function PricingCheckPage() {
  const [params] = useSearchParams();
  const fromSubmission = params.get("submission") ?? "";
  const submissions = useSubmissions();
  const check = useCheckPricing();

  const [source, setSource] = useState<"text" | "submission">(fromSubmission ? "submission" : "text");
  const [text, setText] = useState("");
  const [submissionId, setSubmissionId] = useState(fromSubmission);
  const [accounts, setAccounts] = useState("100000");
  const [attempted, setAttempted] = useState(false);
  const results = useRef<HTMLDivElement>(null);

  const usable = (submissions.data ?? []).filter((row) => row.status !== "analyzing");
  const accountsNumber = Number(accounts);
  const problems = {
    content: source === "text" ? (text.trim() ? "" : "Paste the offer's pricing and terms.") : submissionId ? "" : "Choose a submission.",
    accounts: Number.isInteger(accountsNumber) && accountsNumber >= 1 ? "" : "Enter a whole number of accounts.",
  };

  const { mutate } = check;
  function run() {
    setAttempted(true);
    if (problems.content || problems.accounts) return;
    mutate(source === "text" ? { text, accounts: accountsNumber } : { submission_id: submissionId, accounts: accountsNumber }, {
      onSuccess: () => window.setTimeout(() => results.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50),
    });
  }

  // Arriving from a submission's "Check pricing" button runs the check straight away.
  const autoRan = useRef(false);
  useEffect(() => {
    if (!fromSubmission || autoRan.current) return;
    autoRan.current = true;
    mutate({ submission_id: fromSubmission, accounts: 100_000 });
  }, [fromSubmission, mutate]);

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    run();
  }

  return (
    <Page>
      <PageHeader
        title="Pricing check"
        description="Checks an offer's rates and fees against legal limits and comparable cards. Fixed rules and arithmetic only: no AI is involved in any number."
      />
      <form onSubmit={onSubmit} noValidate className="max-w-4xl">
        <Tabs value={source} onValueChange={(value) => setSource(value as "text" | "submission")}>
          <TabsList>
            <Tab value="text">Paste the terms</Tab>
            <Tab value="submission">Use a submission</Tab>
          </TabsList>
          <TabPanel value="text">
            <Field label="Pricing and terms" error={attempted && source === "text" ? problems.content || undefined : undefined} hint="The rates-and-fees table from the offer works best.">
              <Textarea rows={9} value={text} onChange={(event) => setText(event.target.value)} placeholder="Annual Percentage Rate (APR) for Purchases 18.99% to 27.99%…" />
            </Field>
          </TabPanel>
          <TabPanel value="submission">
            <Field
              label="Submission"
              error={attempted && source === "submission" ? problems.content || undefined : undefined}
              hint={submissions.isSuccess && usable.length === 0 ? "There are no submissions yet." : undefined}
            >
              <Select value={submissionId} onChange={(event) => setSubmissionId(event.target.value)} disabled={submissions.isPending}>
                <option value="">{submissions.isPending ? "Loading…" : "Choose a submission"}</option>
                {usable.map((row) => (
                  <option key={row.id} value={row.id}>
                    {row.title}
                  </option>
                ))}
              </Select>
            </Field>
          </TabPanel>
        </Tabs>
        <div className="mt-5 flex flex-wrap items-end gap-4">
          <Field
            label="Number of accounts"
            hint="Used only to estimate yearly revenue impact."
            error={attempted ? problems.accounts || undefined : undefined}
            className="w-56"
          >
            <Input type="number" inputMode="numeric" min={1} step={1000} value={accounts} onChange={(event) => setAccounts(event.target.value)} />
          </Field>
          <Button type="submit" variant="primary" loading={check.isPending} className="mb-[1.625rem]">
            Check pricing
          </Button>
        </div>
      </form>

      <div ref={results} className="mt-10 scroll-mt-20" aria-live="polite">
        {check.isError ? (
          <Callout tone="danger" title="The pricing check could not be run">
            {check.error.message}
          </Callout>
        ) : check.data ? (
          <Results result={check.data} />
        ) : null}
      </div>
    </Page>
  );
}
