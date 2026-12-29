import { ChevronDown, ExternalLink, Landmark, RefreshCw } from "lucide-react";
import { Fragment, useState } from "react";

import { Badge, type Tone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { FilterTabs } from "@/components/ui/controls";
import { Callout, EmptyState, ErrorState, PageLoading } from "@/components/ui/feedback";
import { Page, PageHeader } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { toast } from "@/components/ui/toast";
import type { MarketCard, MarketSnapshot, Tier } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDateTime, formatRelative, formatUsd, TIER_LABEL } from "@/lib/format";

import { useMarket, useRefreshMarket } from "./api";

const TIERS: Tier[] = ["no_fee", "mid_fee", "premium", "super_premium"];

const READ: Record<MarketCard["status"], { label: string; tone: Tone }> = {
  ok: { label: "Read in full", tone: "success" },
  partial: { label: "Partly read", tone: "warning" },
  failed: { label: "Not read", tone: "danger" },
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

function TierCards({ market }: { market: MarketSnapshot }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {TIERS.map((tier) => {
        const data = market.tiers[tier];
        const from = market.source?.per_tier?.[tier];
        const live = (text: string | undefined) => Boolean(text?.startsWith("live"));
        return (
          <Card key={tier} className="p-4">
            <h3 className="text-sm font-semibold text-ink">{TIER_LABEL[tier]}</h3>
            <dl className="mt-3 space-y-3">
              <div>
                <dt className="text-13 text-ink-3">Typical purchase APR</dt>
                <dd className="mt-0.5 text-lg font-semibold tracking-tight text-ink">{range(data.purchase_apr_typical)}</dd>
                <dd className="text-xs text-ink-3">{live(from?.purchase_apr) ? `From ${from!.purchase_apr.replace(/^live \(|\)$/g, "")}` : "Built-in reference figure"}</dd>
              </div>
              <div>
                <dt className="text-13 text-ink-3">Typical flat cash back</dt>
                <dd className="mt-0.5 text-lg font-semibold tracking-tight text-ink">{range(data.cash_back_typical)}</dd>
                <dd className="text-xs text-ink-3">{live(from?.cash_back) ? `From ${from!.cash_back.replace(/^live \(|\)$/g, "")}` : "Built-in reference figure"}</dd>
              </div>
            </dl>
          </Card>
        );
      })}
    </div>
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
    <div className="space-y-3 bg-neutral-50 px-5 py-4">
      {card.error && <p className="text-sm text-danger-700">{card.error}</p>}
      {found.length === 0 ? (
        <p className="text-sm text-ink-3">No wording was captured from this page.</p>
      ) : (
        <dl className="space-y-3">
          {found.map(([label, quote]) => (
            <div key={label}>
              <dt className="text-xs font-medium tracking-wide text-ink-3 uppercase">{label}: wording on the page</dt>
              <dd className="mt-0.5 text-sm text-ink-2">
                <q>…{quote.trim()}…</q>
              </dd>
            </div>
          ))}
        </dl>
      )}
      <a href={card.source_url} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-1.5 text-13 font-medium text-brand-600 hover:underline">
        Open the source page
        <ExternalLink className="size-3.5" aria-hidden />
        <span className="sr-only">(opens in a new tab)</span>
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
        description="Advertised rates and fees, read from issuers' public card pages once a day. These are the market figures the pricing check compares against."
        actions={
          <Button onClick={startRefresh} loading={busy}>
            {!busy && <RefreshCw />}
            {data.refreshing ? "Reading pages…" : "Refresh now"}
          </Button>
        }
      />

      <div className="space-y-6">
        {data.refreshing && (
          <Callout tone="info" title="Reading competitor pages">
            This takes about a minute. The figures below update when it finishes.
          </Callout>
        )}
        {source?.mode === "live" ? (
          <p className="text-sm text-ink-2">
            <Badge tone="success" className="mr-2 align-middle">
              Live data
            </Badge>
            {source.cards_read} of {source.cards_configured} pages read {formatRelative(source.as_of)} ({formatDateTime(source.as_of)}).
          </p>
        ) : (
          <Callout tone="warning" title="Using the built-in reference table">
            {source?.note || "Not enough competitor pages could be read, so the pricing check is using fixed reference figures."}{" "}
            {source?.last_attempt && `Last attempt ${formatRelative(source.last_attempt)}.`}
          </Callout>
        )}

        <section aria-labelledby="tiers-heading">
          <h2 id="tiers-heading" className="mb-3 text-base font-semibold text-ink">
            Typical pricing by card tier
          </h2>
          <TierCards market={data} />
        </section>

        <Card>
          <CardHeader
            title="Cards read"
            description="Advertised ranges from marketing pages, not the rates issuers actually book. Open a row to see the wording each figure was read from."
          />
          {data.cards.length === 0 ? (
            <EmptyState
              icon={Landmark}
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
              <div className="border-t border-line px-5 py-3">
                <FilterTabs
                  label="Filter by card tier"
                  value={tier}
                  onChange={setTier}
                  options={[
                    { value: "all" as const, label: "All tiers", count: data.cards.length },
                    ...TIERS.map((name) => ({ value: name, label: TIER_LABEL[name], count: data.cards.filter((card) => card.tier === name).length })),
                  ]}
                />
              </div>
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
                          <Td className="hidden @2xl:table-cell">
                            <Badge tone={read.tone}>{read.label}</Badge>
                          </Td>
                          <Td>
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
                          <tr className="border-b border-line last:border-b-0">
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
        </Card>
        <CardBody className="px-0 pb-0 text-13 text-ink-3">
          Late fees and other penalty fees are not read from competitor pages. Legal limits in the pricing check never come
          from this data; they are fixed in the rules.
        </CardBody>
      </div>
    </Page>
  );
}
