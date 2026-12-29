import { BadgeDollarSign, CircleAlert, CircleCheck, Info, Minus, TriangleAlert, type LucideIcon } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { Badge, type Tone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Callout, EmptyState } from "@/components/ui/feedback";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { StatTile } from "@/components/ui/figures";
import { Page, PageHeader } from "@/components/ui/layout";
import { Tab, TabPanel, Tabs, TabsList } from "@/components/ui/tabs";
import { useSubmissions } from "@/features/submissions/api";
import type { BenchmarkSource, PricingFinding, PricingResult } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDateTime, formatNumber, formatUsd, humanize, TIER_LABEL } from "@/lib/format";

import { useCheckPricing } from "./api";

type Group = "violation" | "attention" | "opportunity" | "fine";

const STATUS: Record<string, { label: string; tone: Tone; icon: LucideIcon; group: Group }> = {
  EXCEEDS_CAP: { label: "Over the legal limit", tone: "danger", icon: CircleAlert, group: "violation" },
  NEAR_CAP: { label: "Close to the legal limit", tone: "warning", icon: TriangleAlert, group: "attention" },
  UNVERIFIED: { label: "Could not be verified", tone: "warning", icon: TriangleAlert, group: "attention" },
  BELOW_MARKET: { label: "Below market", tone: "info", icon: Info, group: "opportunity" },
  GAP: { label: "Not in the offer", tone: "info", icon: Info, group: "opportunity" },
  AT_CAP: { label: "At the legal limit", tone: "neutral", icon: Minus, group: "fine" },
  AT_MARKET: { label: "In line with the market", tone: "success", icon: CircleCheck, group: "fine" },
  ABOVE_MARKET: { label: "Above market", tone: "neutral", icon: Minus, group: "fine" },
};

const GROUPS: { key: Group; title: string; description: string }[] = [
  { key: "violation", title: "Over a legal limit", description: "These must be fixed before the offer goes out." },
  { key: "attention", title: "Needs a closer look", description: "Close to a limit, or a term the check could not read." },
  { key: "opportunity", title: "Room to adjust", description: "Priced below comparable cards, or a fee comparable cards charge that this offer does not." },
  { key: "fine", title: "No change indicated", description: "Within legal limits and in line with comparable cards." },
];

const EDGE: Record<Group, string> = {
  violation: "border-l-danger-500",
  attention: "border-l-warning-500",
  opportunity: "border-l-info-500",
  fine: "border-l-neutral-200",
};

function describe(status: string) {
  return STATUS[status] ?? { label: humanize(status.toLowerCase()), tone: "neutral" as Tone, icon: Minus, group: "fine" as Group };
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs font-medium tracking-wide text-ink-3 uppercase">{label}</dt>
      <dd className="mt-0.5 text-sm break-words text-ink">{value || "—"}</dd>
    </div>
  );
}

function FindingRow({ finding, group }: { finding: PricingFinding; group: Group }) {
  const status = describe(finding.status);
  const noAction = /^no change indicated\.?$/i.test(finding.recommendation.trim());
  return (
    <li className={cn("rounded-lg border border-l-4 border-line bg-surface p-4", EDGE[group])}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-ink">{finding.item}</h3>
        <Badge tone={status.tone} icon={status.icon}>
          {status.label}
        </Badge>
      </div>
      <dl className="mt-3 grid gap-x-6 gap-y-3 sm:grid-cols-3">
        <Fact label="In this offer" value={finding.current_value} />
        <Fact label="Comparable cards" value={finding.benchmark} />
        <Fact label="Legal limit" value={finding.regulatory_max} />
      </dl>
      {(finding.revenue_opportunity || !noAction) && (
        <div className="mt-3 space-y-1 border-t border-line pt-3 text-sm text-ink-2">
          {finding.revenue_opportunity && <p>{finding.revenue_opportunity}</p>}
          {!noAction && (
            <p>
              <span className="font-medium text-ink">Suggested: </span>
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
      <p className="text-13 text-ink-3">
        Market figures were read from {source.cards_read} competitor card pages on {formatDateTime(source.as_of)}.{" "}
        <Link to="/pricing/market" className="font-medium text-brand-600 hover:underline">
          See the sources
        </Link>
      </p>
    );
  }
  return (
    <p className="text-13 text-ink-3">
      Market figures come from the built-in reference table, because live competitor data was not available.{" "}
      <Link to="/pricing/market" className="font-medium text-brand-600 hover:underline">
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
  const upside = result.summary.quantified_upside_usd;

  return (
    <div className="space-y-6">
      {result.summary.violations > 0 ? (
        <Callout
          tone="danger"
          title={`${result.summary.violations} ${result.summary.violations === 1 ? "term is" : "terms are"} over a legal limit`}
        >
          Do not send this offer until {result.summary.violations === 1 ? "it is" : "they are"} corrected.
        </Callout>
      ) : (
        <Callout tone="success" title="No term is over a legal limit">
          Every rate and fee the check could read is within the limits it tests.
        </Callout>
      )}

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatTile label="Over a legal limit" value={result.summary.violations} />
        <StatTile label="Terms checked" value={result.summary.findings} />
        <StatTile
          label="Estimated upside per year"
          value={upside > 0 ? formatUsd(upside, true) : "None found"}
          note={`Assuming ${formatNumber(result.accounts_assumed)} accounts`}
        />
        <StatTile
          label="Compared with"
          value={TIER_LABEL[result.tier] ?? humanize(result.tier)}
          note={result.initial_credit_line ? `Credit line ${formatUsd(result.initial_credit_line)}` : "Credit line not stated"}
        />
      </div>

      {grouped.map((group) => (
        <section key={group.key} aria-labelledby={`group-${group.key}`}>
          <h2 id={`group-${group.key}`} className="text-base font-semibold text-ink">
            {group.title} <span className="tabular font-normal text-ink-3">({group.findings.length})</span>
          </h2>
          <p className="mt-0.5 text-13 text-ink-3">{group.description}</p>
          <ul className="mt-3 space-y-3">
            {group.findings.map((finding) => (
              <FindingRow key={finding.item} finding={finding} group={group.key} />
            ))}
          </ul>
        </section>
      ))}

      <div className="space-y-2 border-t border-line pt-4">
        {result.comparables.length > 0 && (
          <p className="text-13 text-ink-3">Comparable cards: {result.comparables.join(", ")}.</p>
        )}
        <BenchmarkNote source={result.benchmark_source} />
        <p className="text-13 text-ink-3">{result.disclaimer}</p>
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
        description="Checks an offer's rates and fees against legal limits and against comparable cards. It uses fixed rules and arithmetic only; no AI is involved in any number."
      />
      <form onSubmit={onSubmit} noValidate>
        <Card>
          <CardHeader title="The offer" />
          <CardBody>
            <Tabs value={source} onValueChange={(value) => setSource(value as "text" | "submission")}>
              <TabsList>
                <Tab value="text">Paste the terms</Tab>
                <Tab value="submission">Use a submission</Tab>
              </TabsList>
              <TabPanel value="text">
                <Field label="Pricing and terms" error={attempted && source === "text" ? problems.content || undefined : undefined} hint="The rates-and-fees table from the offer works best.">
                  <Textarea rows={10} value={text} onChange={(event) => setText(event.target.value)} placeholder="Annual Percentage Rate (APR) for Purchases 18.99% to 27.99%…" />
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
            <div className="mt-5 flex flex-wrap items-end gap-4 border-t border-line pt-5">
              <Field
                label="Number of accounts"
                hint="Used only to estimate yearly revenue impact."
                error={attempted ? problems.accounts || undefined : undefined}
                className="w-56"
              >
                <Input type="number" inputMode="numeric" min={1} step={1000} value={accounts} onChange={(event) => setAccounts(event.target.value)} />
              </Field>
              <Button type="submit" variant="primary" loading={check.isPending} className="mb-[1.625rem]">
                {!check.isPending && <BadgeDollarSign />}
                Check pricing
              </Button>
            </div>
          </CardBody>
        </Card>
      </form>

      <div ref={results} className="mt-6 scroll-mt-20" aria-live="polite">
        {check.isError ? (
          <Callout tone="danger" title="The pricing check could not be run">
            {check.error.message}
          </Callout>
        ) : check.data ? (
          <Results result={check.data} />
        ) : (
          !check.isPending && (
            <Card>
              <EmptyState
                icon={BadgeDollarSign}
                title="No check run yet"
                description="Paste an offer's terms or choose a submission, then run the check. Results appear here."
              />
            </Card>
          )
        )}
      </div>
    </Page>
  );
}
