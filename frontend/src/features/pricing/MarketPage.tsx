import { ChevronDown } from "lucide-react";
import { Fragment, useState } from "react";

import { Button } from "@/components/ui/button";
import { FilterTabs } from "@/components/ui/controls";
import { Callout, EmptyState, ErrorState, PageLoading } from "@/components/ui/feedback";
import { Page, PageHeader } from "@/components/ui/layout";
import { Section, SectionHeader, textLink } from "@/components/ui/section";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { toast } from "@/components/ui/toast";
import type { MarketCard, MarketSnapshot, Tier } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDateTime, formatRelative, formatUsd, TIER_LABEL } from "@/lib/format";

import { useMarket, useRefreshMarket } from "./api";

const TIERS: Tier[] = ["no_fee", "mid_fee", "premium", "super_premium"];

const READ: Record<MarketCard["status"], { label: string; ink: string }> = {
  ok: { label: "Read in full", ink: "text-ink-2" },
  partial: { label: "Partly read", ink: "font-medium text-warning-700" },
  failed: { label: "Not read", ink: "font-medium text-danger-700" },
};

const percent = (value: number) => `${value.toFixed(2).replace(/\.?0+$/, "")}%`;
const range = ([low, high]: [number, number]) => (low === high ? percent(low) : `${percent(low)} – ${percent(high)}`);

function apr(card: MarketCard): string | null {
  if (card.purchase_apr_low === null || card.purchase_apr_high === null) return null;
  return range([card.purchase_apr_low, card.purchase_apr_high]);
}

function Missing() {
  return <span className="text-ink-3">Not shown on page</span>;
}

/** Typical pricing for each tier of card, with where each figure came from. */
function TierTable({ market }: { market: MarketSnapshot }) {
  const origin = (text: string | undefined) => (text?.startsWith("live") ? `From ${text.replace(/^live \(|\)$/g, "")}` : "Built-in reference figure");
  return (
    <Table>
      <caption className="sr-only">Typical pricing by card tier</caption>
      <THead>
        <tr>
          <Th>Card tier</Th>
          <Th>Typical purchase APR</Th>
          <Th>Typical flat cash back</Th>
        </tr>
      </THead>
      <tbody>
        {TIERS.map((tier) => {
          const data = market.tiers[tier];
          const from = market.source?.per_tier?.[tier];
          return (
            <Tr key={tier}>
              <Td className="font-medium whitespace-nowrap text-ink">{TIER_LABEL[tier]}</Td>
              <Td>
                <span className="tabular block text-base font-medium whitespace-nowrap text-ink">{range(data.purchase_apr_typical)}</span>
                <span className="block text-13 text-ink-3">{origin(from?.purchase_apr)}</span>
              </Td>
              <Td>
                <span className="tabular block text-base font-medium whitespace-nowrap text-ink">{range(data.cash_back_typical)}</span>
                <span className="block text-13 text-ink-3">{origin(from?.cash_back)}</span>
              </Td>
            </Tr>
          );
        })}
      </tbody>
    </Table>
  );
}

function Evidence({ card }: { card: MarketCard }) {
  const quotes: [string, string | undefined][] = [
    ["Purchase APR", card.evidence?.purchase_apr],
    ["Annual fee", card.evidence?.annual_fee],
    ["Cash back", card.evidence?.base_rewards_rate],
  ];
  const found = quotes.filter((quote): quote is [string, string] => Boolean(quote[1]));
  return (
    <div className="space-y-3 border-l-2 border-line-strong py-1 pl-4 mb-4 ml-1">
      {card.error && <p className="text-sm text-danger-700">{card.error}</p>}
      {found.length === 0 ? (
        <p className="text-sm text-ink-3">No wording was captured from this page.</p>
      ) : (
        <dl className="space-y-3">
          {found.map(([label, quote]) => (
            <div key={label}>
              <dt className="text-13 text-ink-3">{label}, as worded on the page</dt>
              <dd className="mt-0.5 font-serif text-base text-ink-2">
                <q>…{quote.trim()}…</q>
              </dd>
            </div>
          ))}
        </dl>
      )}
      <a href={card.source_url} target="_blank" rel="noreferrer noopener" className={cn(textLink, "inline-block text-13")}>
        Open the source page<span className="sr-only"> (opens in a new tab)</span>
      </a>
    </div>
  );
}

export default function MarketPage() {
  const market = useMarket();
  const refresh = useRefreshMarket();
  const [tier, setTier] = useState<Tier | "all">("all");
  const [open, setOpen] = useState<string | null>(null);

  if (market.isPending) return <PageLoading />;
  if (market.isError) return <ErrorState what="competitor pricing" error={market.error} onRetry={() => market.refetch()} className="py-24" />;

  const data = market.data;
  const busy = data.refreshing || refresh.isPending;
  const cards = tier === "all" ? data.cards : data.cards.filter((card) => card.tier === tier);
  const source = data.source;

  function startRefresh() {
    refresh.mutate(undefined, {
      onSuccess: (reply) => {
        if (reply.started) toast.success("Reading competitor pages", "This takes about a minute. The page updates by itself.");
        else toast.success("A refresh is already running");
      },
      onError: (error) => toast.error("Could not start the refresh", error.message),
    });
  }

  return (
    <Page>
      <PageHeader
        title="Competitor pricing"
        actions={
          <Button onClick={startRefresh} loading={busy}>
            {data.refreshing ? "Reading pages…" : "Refresh now"}
          </Button>
        }
      />

      <div className="space-y-10">
        <div className="space-y-4">
          <p className="max-w-3xl text-base text-ink-2">
            Advertised rates and fees, read from issuers&apos; public card pages once a day. The pricing check compares offers
            against these figures.{" "}
            {source?.mode === "live" && (
              <>
                {source.cards_read} of {source.cards_configured} pages were read{" "}
                <time dateTime={source.as_of ?? undefined} title={formatDateTime(source.as_of)}>
                  {formatRelative(source.as_of)}
                </time>
                .
              </>
            )}
          </p>
          {data.refreshing && (
            <Callout tone="info" title="Reading competitor pages">
              This takes about a minute. The figures below update when it finishes.
            </Callout>
          )}
          {source?.mode !== "live" && (
            <Callout tone="warning" title="Using the built-in reference table">
              {source?.note || "Not enough competitor pages could be read, so the pricing check is using fixed reference figures."}{" "}
              {source?.last_attempt && `Last attempt ${formatRelative(source.last_attempt)}.`}
            </Callout>
          )}
        </div>

        <Section>
          <SectionHeader title="Typical pricing by card tier" />
          <TierTable market={data} />
        </Section>

        <Section>
          <SectionHeader
            title="Cards read"
            description="Advertised ranges from marketing pages, not the rates issuers actually book. Open a row to see the wording each figure was read from."
          />
          {data.cards.length === 0 ? (
            <EmptyState
              title="No competitor pages have been read yet"
              description="Start a refresh to read them now. It also runs by itself once a day."
              action={
                <Button variant="primary" onClick={startRefresh} loading={busy}>
                  Refresh now
                </Button>
              }
            />
          ) : (
            <>
              <FilterTabs
                className="mt-3 border-b border-line"
                label="Filter by card tier"
                value={tier}
                onChange={setTier}
                options={[
                  { value: "all" as const, label: "All tiers", count: data.cards.length },
                  ...TIERS.map((name) => ({ value: name, label: TIER_LABEL[name], count: data.cards.filter((card) => card.tier === name).length })),
                ]}
              />
              <Table>
                <caption className="sr-only">Competitor cards and their advertised pricing</caption>
                <THead>
                  <tr>
                    <Th>Card</Th>
                    <Th className="hidden @4xl:table-cell">Tier</Th>
                    <Th>Purchase APR</Th>
                    <Th>Annual fee</Th>
                    <Th className="hidden @3xl:table-cell">Flat cash back</Th>
                    <Th className="hidden @2xl:table-cell">Page</Th>
                    <Th className="w-12">
                      <span className="sr-only">Evidence</span>
                    </Th>
                  </tr>
                </THead>
                <tbody>
                  {cards.map((card) => {
                    const expanded = open === card.card_key;
                    const read = READ[card.status] ?? READ.failed;
                    return (
                      <Fragment key={card.card_key}>
                        <Tr className={cn(expanded && "border-b-0")}>
                          <Td>
                            <p className="font-medium text-ink">{card.card_name}</p>
                            <p className="text-13 text-ink-3">{card.issuer}</p>
                          </Td>
                          <Td className="hidden whitespace-nowrap @4xl:table-cell">{TIER_LABEL[card.tier]}</Td>
                          <Td className="tabular whitespace-nowrap">{apr(card) ?? <Missing />}</Td>
                          <Td className="tabular whitespace-nowrap">{card.annual_fee === null ? <Missing /> : formatUsd(card.annual_fee)}</Td>
                          <Td className="tabular hidden whitespace-nowrap @3xl:table-cell">
                            {card.base_rewards_rate === null ? <span className="text-ink-3">—</span> : percent(card.base_rewards_rate)}
                          </Td>
                          <Td className={cn("hidden whitespace-nowrap @2xl:table-cell", read.ink)}>{read.label}</Td>
                          <Td className="align-middle">
                            <Button
                              variant="ghost"
                              size="icon-sm"
                              aria-expanded={expanded}
                              aria-label={`${expanded ? "Hide" : "Show"} the source wording for ${card.card_name}`}
                              onClick={() => setOpen(expanded ? null : card.card_key)}
                            >
                              <ChevronDown className={cn("transition-transform", expanded && "rotate-180")} />
                            </Button>
                          </Td>
                        </Tr>
                        {expanded && (
                          <tr className="border-b border-line">
                            <td colSpan={7} className="p-0">
                              <Evidence card={card} />
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </Table>
            </>
          )}
        </Section>
        <p className="max-w-3xl text-13 text-ink-3">
          Late fees and other penalty fees are not read from competitor pages. Legal limits in the pricing check never come
          from this data; they are fixed in the rules.
        </p>
      </div>
    </Page>
  );
}
