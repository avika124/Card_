import { ChevronDown } from "lucide-react";
import { Fragment, useState } from "react";

import { Button } from "@/components/ui/button";
import { FilterTabs } from "@/components/ui/controls";
import { Callout, EmptyState, ErrorState, PageLoading, SkeletonRows } from "@/components/ui/feedback";
import { Field, Select } from "@/components/ui/field";
import { Page, PageHeader } from "@/components/ui/layout";
import { Section, SectionBody, SectionHeader, textLink } from "@/components/ui/section";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { toast } from "@/components/ui/toast";
import type { IndustryCard, IndustryPricing, MarketHealthCard, MarketStat, TierFilter } from "@/lib/api/types";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/cn";
import { formatDate, formatDateTime, formatRelative, plural } from "@/lib/format";

import { useIndustryPricing, useMarketChanges, useMarketHealth, usePricingHistory, useRefreshMarket } from "./api";
import { cardFee, cardRange, formatTerm, GROUP_LABEL, shareOfCards } from "./format";
import { HistoryChart } from "./HistoryChart";

const GROUPS: MarketStat["group"][] = ["rates", "fees", "rewards"];

function Blank() {
  return <span className="text-ink-3">—</span>;
}

/** Median, average and range of each term. A yes-or-no term is a count of cards. */
function StatsTable({ stats, group }: { stats: MarketStat[]; group: MarketStat["group"] }) {
  const rows = stats.filter((stat) => stat.group === group);
  if (rows.length === 0) return null;
  return (
    <Table>
      <caption className="pt-5 pb-1 text-left text-sm font-semibold text-ink">{GROUP_LABEL[group]}</caption>
      <THead>
        <tr>
          <Th className="w-2/5">Term</Th>
          <Th className="text-right">Median</Th>
          <Th className="text-right">Average</Th>
          <Th className="hidden text-right @xl:table-cell">Lowest</Th>
          <Th className="hidden text-right @xl:table-cell">Highest</Th>
          <Th className="text-right">Cards</Th>
        </tr>
      </THead>
      <tbody>
        {rows.map((stat) =>
          stat.unit === "share" ? (
            <Tr key={stat.term}>
              <Td className="text-ink">{stat.label}</Td>
              <Td colSpan={4} className="tabular text-right @max-xl:hidden">
                {shareOfCards(stat)}
              </Td>
              <Td colSpan={2} className="tabular text-right @xl:hidden">
                {shareOfCards(stat)}
              </Td>
              <Td className="tabular text-right">{stat.cards}</Td>
            </Tr>
          ) : (
            <Tr key={stat.term}>
              <Td className="text-ink">{stat.label}</Td>
              <Td className="tabular text-right font-medium whitespace-nowrap text-ink">{formatTerm(stat.unit, stat.median)}</Td>
              <Td className="tabular text-right whitespace-nowrap">{formatTerm(stat.unit, stat.mean)}</Td>
              <Td className="tabular hidden text-right whitespace-nowrap @xl:table-cell">{formatTerm(stat.unit, stat.low)}</Td>
              <Td className="tabular hidden text-right whitespace-nowrap @xl:table-cell">{formatTerm(stat.unit, stat.high)}</Td>
              <Td className="tabular text-right">{stat.cards}</Td>
            </Tr>
          ),
        )}
      </tbody>
    </Table>
  );
}

/** One term over time: a line once there are two days to join, and always the figures as a table. */
function History({ stats, tier }: { stats: MarketStat[]; tier: TierFilter }) {
  const choices = stats.filter((stat) => stat.unit !== "share");
  const [chosen, setChosen] = useState("purchase_apr_low");
  const term = choices.some((stat) => stat.term === chosen) ? chosen : (choices[0]?.term ?? "");
  const history = usePricingHistory(term, tier);
  const points = history.data?.points ?? [];

  if (choices.length === 0) return null;
  return (
    <Section>
      <SectionHeader title="History" description="The median across the cards read each day. A figure moves when an issuer changes it, and when a card is added or cannot be read." />
      <SectionBody className="space-y-4">
        <Field label="Term" className="max-w-sm">
          <Select value={term} onChange={(event) => setChosen(event.target.value)}>
            {choices.map((stat) => (
              <option key={stat.term} value={stat.term}>
                {stat.label}
              </option>
            ))}
          </Select>
        </Field>
        {history.isPending ? (
          <SkeletonRows rows={3} />
        ) : history.isError ? (
          <ErrorState what="the history" error={history.error} onRetry={() => history.refetch()} />
        ) : points.length === 0 ? (
          <p className="text-sm text-ink-2">No history has been recorded for this term yet.</p>
        ) : points.length === 1 ? (
          <p className="max-w-2xl text-sm text-ink-2">
            The history starts on {formatDate(points[0]!.date)}, at a median of{" "}
            <span className="tabular font-medium text-ink">{formatTerm(history.data.unit, points[0]!.median)}</span> across{" "}
            {plural(points[0]!.cards, "card")}. A chart appears here after the next daily read.
          </p>
        ) : (
          <>
            <HistoryChart label={history.data.label} unit={history.data.unit} points={points} />
            <details className="text-sm">
              <summary className={cn(textLink, "inline cursor-pointer")}>Show the figures as a table</summary>
              <Table className="mt-2">
                <caption className="sr-only">{history.data.label}, by day</caption>
                <THead>
                  <tr>
                    <Th>Date</Th>
                    <Th className="text-right">Median</Th>
                    <Th className="text-right">Average</Th>
                    <Th className="text-right">Lowest</Th>
                    <Th className="text-right">Highest</Th>
                    <Th className="text-right">Cards</Th>
                  </tr>
                </THead>
                <tbody>
                  {[...points].reverse().map((point) => (
                    <Tr key={point.date}>
                      <Td>{formatDate(point.date)}</Td>
                      <Td className="tabular text-right text-ink">{formatTerm(history.data.unit, point.median)}</Td>
                      <Td className="tabular text-right">{formatTerm(history.data.unit, point.mean)}</Td>
                      <Td className="tabular text-right">{formatTerm(history.data.unit, point.low)}</Td>
                      <Td className="tabular text-right">{formatTerm(history.data.unit, point.high)}</Td>
                      <Td className="tabular text-right">{point.cards}</Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            </details>
          </>
        )}
      </SectionBody>
    </Section>
  );
}

/** Every figure read for one card, with the wording it was read from and a link to the page. */
function CardTerms({ card, stats }: { card: IndustryCard; stats: MarketStat[] }) {
  const labels = new Map(stats.map((stat) => [stat.term, stat]));
  const rows = Object.entries(card.terms).filter(([term]) => labels.has(term) && labels.get(term)!.unit !== "share");
  const pages = [...new Set(Object.values(card.terms).map((value) => value.source_url))];
  return (
    <div className="mb-4 ml-1 space-y-3 border-l-2 border-line-strong py-1 pl-4">
      <dl className="grid gap-x-8 gap-y-3 @3xl:grid-cols-2">
        {rows.map(([term, value]) => (
          <div key={term}>
            <dt className="text-xs text-ink-3">
              {labels.get(term)!.label}: <span className="tabular font-medium text-ink">{formatTerm(labels.get(term)!.unit, value.value)}</span>
            </dt>
            {value.evidence && (
              <dd className="mt-0.5 font-serif text-sm text-ink-2">
                <q>{value.evidence.trim()}</q>
              </dd>
            )}
          </div>
        ))}
      </dl>
      <p className="flex flex-wrap gap-x-5 gap-y-1 text-xs">
        {pages.map((url, index) => (
          <a key={url} href={url} target="_blank" rel="noreferrer noopener" className={textLink}>
            {pages.length === 1 ? "Open the source page" : `Open source page ${index + 1}`}
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
        ))}
      </p>
    </div>
  );
}

function CardsTable({ data }: { data: IndustryPricing }) {
  const [open, setOpen] = useState<string | null>(null);
  const usd = (card: IndustryCard, term: string) => (card.terms[term] ? formatTerm("usd", card.terms[term].value) : null);
  return (
    <Table>
      <caption className="sr-only">Cards and their advertised pricing</caption>
      <THead>
        <tr>
          <Th>Card</Th>
          <Th>Purchase APR</Th>
          <Th>Annual fee</Th>
          <Th className="hidden @2xl:table-cell">Late fee, up to</Th>
          <Th className="hidden @4xl:table-cell">Balance transfer fee</Th>
          <Th className="hidden @5xl:table-cell">Foreign fee</Th>
          <Th className="hidden @3xl:table-cell">Read from</Th>
          <Th className="w-12">
            <span className="sr-only">Details</span>
          </Th>
        </tr>
      </THead>
      <tbody>
        {data.cards.map((card) => {
          const expanded = open === card.card_key;
          const read = Object.keys(card.terms).length > 0;
          const foreign = card.terms.foreign_fee_pct;
          return (
            <Fragment key={card.card_key}>
              <Tr className={cn(expanded && "border-b-0")}>
                <Td>
                  <p className="font-medium text-ink">{card.card_name}</p>
                  <p className="text-xs text-ink-3">{card.issuer}</p>
                </Td>
                <Td className="tabular whitespace-nowrap">{cardRange(card, "purchase_apr_low", "purchase_apr_high") ?? <Blank />}</Td>
                <Td className="tabular whitespace-nowrap">{usd(card, "annual_fee") ?? <Blank />}</Td>
                <Td className="tabular hidden whitespace-nowrap @2xl:table-cell">{usd(card, "late_fee_max") ?? <Blank />}</Td>
                <Td className="tabular hidden whitespace-nowrap @4xl:table-cell">{cardFee(card, "bt_fee_pct", "bt_fee_min") ?? <Blank />}</Td>
                <Td className="tabular hidden whitespace-nowrap @5xl:table-cell">
                  {foreign ? foreign.value === 0 ? "None" : formatTerm("percent", foreign.value) : <Blank />}
                </Td>
                <Td className={cn("hidden whitespace-nowrap @3xl:table-cell", !read && "font-medium text-danger-700")}>
                  {card.full_table ? "Rates and fees table" : read ? "Card page only" : "Not read"}
                </Td>
                <Td className="align-middle">
                  {read && (
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-expanded={expanded}
                      aria-label={`${expanded ? "Hide" : "Show"} every figure for ${card.card_name}`}
                      onClick={() => setOpen(expanded ? null : card.card_key)}
                    >
                      <ChevronDown className={cn("transition-transform", expanded && "rotate-180")} />
                    </Button>
                  )}
                </Td>
              </Tr>
              {expanded && (
                <tr className="border-b border-line">
                  <td colSpan={8} className="p-0">
                    <CardTerms card={card} stats={data.stats} />
                  </td>
                </tr>
              )}
            </Fragment>
          );
        })}
      </tbody>
    </Table>
  );
}

function Changes() {
  const changes = useMarketChanges(30);
  return (
    <Section>
      <SectionHeader title="What changed" description="Prices issuers changed and clauses they reworded in the last 30 days. Reviewers are notified as each one is found." />
      {changes.isPending ? (
        <SkeletonRows rows={2} className="pt-4" />
      ) : changes.isError ? (
        <ErrorState what="the changes" error={changes.error} onRetry={() => changes.refetch()} />
      ) : changes.data.length === 0 ? (
        <p className="pt-4 text-sm text-ink-2">
          Nothing has changed since the first read. A change appears here once an issuer&apos;s page differs from the day before.
        </p>
      ) : (
        <ul className="divide-y divide-line">
          {changes.data.map((change) => (
            <li key={change.id} className="py-3 text-sm">
              <p className="text-ink">
                <span className="font-medium">{change.card_name}</span>{" "}
                {change.kind === "price" ? (
                  <>
                    changed {change.subject_label.toLowerCase()} from <span className="tabular">{change.old_value}</span> to{" "}
                    <span className="tabular font-medium">{change.new_value}</span>.
                  </>
                ) : (
                  <>reworded “{change.subject_label}”.</>
                )}
              </p>
              {change.kind === "wording" && (
                <div className="mt-1 space-y-1 font-serif text-ink-2">
                  <p>
                    <span className="font-sans text-xs text-ink-3">Before: </span>
                    <q>{change.old_value}</q>
                  </p>
                  <p>
                    <span className="font-sans text-xs text-ink-3">Now: </span>
                    <q>{change.new_value}</q>
                  </p>
                </div>
              )}
              <p className="mt-1 text-xs text-ink-3">
                Found <time dateTime={change.detected_at}>{formatDate(change.detected_at)}</time>
                {change.source_url && (
                  <>
                    {" · "}
                    <a href={change.source_url} target="_blank" rel="noreferrer noopener" className={textLink}>
                      Source page<span className="sr-only"> (opens in a new tab)</span>
                    </a>
                  </>
                )}
              </p>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

/** Which cards could not be read in full, and why. Nothing is hidden: a gap is listed with its reason. */
function DataHealth() {
  const health = useMarketHealth();
  if (health.isPending) return null;
  if (health.isError) return <ErrorState what="the data health" error={health.error} onRetry={() => health.refetch()} />;
  const { summary, cards } = health.data;
  // A card whose table could not be read today keeps its last table for a while: it is still a gap.
  const stale = (card: MarketHealthCard) => card.values_from_table > 0 && card.terms_page?.status === "failed";
  const gaps = cards.filter((card) => card.is_active && (card.values_from_table === 0 || card.held.length > 0 || stale(card)));
  const earlier = cards.filter((card) => card.is_active && stale(card)).length;
  return (
    <Section>
      <SectionHeader
        title="Data health"
        description={`At the last read, ${summary.read} of ${summary.active} cards gave figures and ${summary.full_table - earlier} gave a full rates and fees table${
          earlier ? `; ${earlier} more ${earlier === 1 ? "is" : "are"} using the table from an earlier read` : ""
        }. ${
          summary.held ? `${plural(summary.held, "figure")} failed a check and ${summary.held === 1 ? "is" : "are"} held out of the statistics.` : "No figure is held back."
        }`}
      />
      {gaps.length === 0 ? (
        <p className="pt-4 text-sm text-ink-2">Every card on the list was read in full.</p>
      ) : (
        <Table>
          <caption className="sr-only">Cards that could not be read in full</caption>
          <THead>
            <tr>
              <Th>Card</Th>
              <Th>What is missing</Th>
              <Th>Why</Th>
            </tr>
          </THead>
          <tbody>
            {gaps.map((card) => {
              const pageFailed = card.card_page?.status === "failed" || card.values === 0;
              return (
                <Tr key={card.card_key}>
                  <Td className="font-medium whitespace-nowrap text-ink">{card.card_name}</Td>
                  <Td className={cn(pageFailed && "font-medium text-danger-700")}>
                    {pageFailed
                      ? "Everything"
                      : card.values_from_table === 0
                        ? "The rates and fees table"
                        : stale(card)
                          ? "Today’s rates and fees table"
                          : plural(card.held.length, "held figure")}
                  </Td>
                  <Td>
                    {pageFailed
                      ? card.card_page?.error || "It has not been read yet."
                      : card.values_from_table === 0
                        ? `${card.terms_page?.error || "It has not been read yet"}. Headline figures from the card’s page are still used.`
                        : stale(card)
                          ? `${card.terms_page?.error}. The table from an earlier read is still used, for up to 14 days.`
                          : null}
                    {card.held.map((held) => (
                      <span key={held.term} className="block">
                        {held.label}: {held.reason}.
                      </span>
                    ))}
                  </Td>
                </Tr>
              );
            })}
          </tbody>
        </Table>
      )}
    </Section>
  );
}

export default function IndustryPricingPage() {
  const { isReviewer } = useAuth();
  const [tier, setTier] = useState<TierFilter>("all");
  const pricing = useIndustryPricing(tier);
  const refresh = useRefreshMarket();

  if (pricing.isPending) return <PageLoading />;
  if (pricing.isError) return <ErrorState what="industry pricing" error={pricing.error} onRetry={() => pricing.refetch()} className="py-24" />;

  const data = pricing.data;
  const busy = data.refreshing || refresh.isPending;

  function startRefresh() {
    refresh.mutate(undefined, {
      onSuccess: (reply) => {
        if (reply.started) toast.success("Reading issuers’ pages", "This takes a few minutes. The page updates by itself.");
        else toast.success("A read is already running");
      },
      onError: (error) => toast.error("Could not start the read", error.message),
    });
  }

  const refreshButton = isReviewer && (
    <Button onClick={startRefresh} loading={busy}>
      {data.refreshing ? "Reading pages…" : "Read again now"}
    </Button>
  );

  return (
    <Page>
      <PageHeader title="Industry pricing" actions={refreshButton} />
      <div className="space-y-10">
        <div className="space-y-4">
          {data.cards_read > 0 && (
            <p className="max-w-3xl text-base text-ink-2">
              Advertised rates and fees from {plural(data.cards_read, "card")} at {plural(data.issuers_read, "issuer")}, read from their
              public pages{" "}
              <time dateTime={data.as_of ?? undefined} title={formatDateTime(data.as_of)}>
                {formatRelative(data.as_of)}
              </time>{" "}
              and again every day. {data.cards_with_full_table} of them publish a full rates and fees table that could be read; the
              others give headline figures only.
            </p>
          )}
          <p className="max-w-3xl text-xs text-ink-3">{data.note}</p>
          {data.refreshing && (
            <Callout tone="info" title="Reading issuers’ pages">
              This takes a few minutes. The figures below update when it finishes.
            </Callout>
          )}
        </div>

        <Section>
          <FilterTabs
            className="border-b border-line pb-0"
            label="Filter by card tier"
            value={tier}
            onChange={setTier}
            options={data.tiers.map((option) => ({ value: option.key, label: option.label }))}
          />
          {data.stats.length === 0 ? (
            <EmptyState
              title={tier === "all" ? "No issuer pages have been read yet" : "No card in this tier could be read"}
              description={tier === "all" ? "The first read runs by itself within a day of going live. A reviewer can also start one now." : "See Data health below for the reason."}
              action={tier === "all" ? refreshButton : undefined}
            />
          ) : (
            GROUPS.map((group) => <StatsTable key={group} stats={data.stats} group={group} />)
          )}
        </Section>

        {data.stats.length > 0 && <History stats={data.stats} tier={tier} />}

        {data.cards.length > 0 && (
          <Section>
            <SectionHeader title="Cards" description="Open a row to see every figure read for the card and the wording each one came from." />
            <CardsTable data={data} />
          </Section>
        )}

        <Changes />
        <DataHealth />
      </div>
    </Page>
  );
}
