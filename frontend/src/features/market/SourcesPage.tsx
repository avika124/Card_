import { useState, type FormEvent } from "react";

import { TabIntro } from "@/app/SectionTabs";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Callout, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/field";
import { textLink } from "@/components/ui/section";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { toast } from "@/components/ui/toast";
import type { MarketHealthCard, Tier } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDateTime, formatRelative, TIER_LABEL } from "@/lib/format";

import { useAddSource, useMarketHealth, useSetSourceActive } from "./api";

const isHttps = (value: string) => /^https:\/\/[^\s/]+\.[^\s/]+/i.test(value.trim());

function AddCardDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const add = useAddSource();
  const [issuer, setIssuer] = useState("");
  const [name, setName] = useState("");
  const [tier, setTier] = useState<Tier>("no_fee");
  const [page, setPage] = useState("");
  const [terms, setTerms] = useState("");
  const [attempted, setAttempted] = useState(false);

  const problems = {
    issuer: issuer.trim() ? "" : "Enter the issuer.",
    name: name.trim() ? "" : "Enter the name of the card.",
    page: isHttps(page) ? "" : "Enter the full address, starting with https://",
    terms: !terms.trim() || isHttps(terms) ? "" : "Enter the full address, starting with https://",
  };

  function close() {
    onClose();
    setIssuer("");
    setName("");
    setTier("no_fee");
    setPage("");
    setTerms("");
    setAttempted(false);
    add.reset();
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    setAttempted(true);
    if (Object.values(problems).some(Boolean)) return;
    add.mutate(
      { issuer: issuer.trim(), card_name: name.trim(), tier, marketing_url: page.trim(), terms_url: terms.trim() },
      {
        onSuccess: () => {
          toast.success("Card added", "It is read at the next daily read, or sooner if you start one from Industry pricing.");
          close();
        },
      },
    );
  }

  const show = (problem: string) => (attempted && problem ? problem : undefined);

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => !next && !add.isPending && close()}
      title="Add a card"
      description="Only public pages are read, once a day, and only on the issuer’s own site."
      footer={
        <>
          <Button onClick={close} disabled={add.isPending}>
            Cancel
          </Button>
          <Button type="submit" form="add-card" variant="primary" loading={add.isPending}>
            Add card
          </Button>
        </>
      }
    >
      <form id="add-card" onSubmit={onSubmit} noValidate className="grid gap-5 sm:grid-cols-2">
        {add.isError && (
          <Callout tone="danger" className="sm:col-span-2">
            {add.error.message}
          </Callout>
        )}
        <Field label="Issuer" error={show(problems.issuer)}>
          <Input value={issuer} onChange={(event) => setIssuer(event.target.value)} maxLength={100} autoComplete="off" />
        </Field>
        <Field label="Card name" error={show(problems.name)}>
          <Input value={name} onChange={(event) => setName(event.target.value)} maxLength={200} autoComplete="off" />
        </Field>
        <Field label="Tier" className="sm:col-span-2" hint="By annual fee: none, under $150, $150 to $499, or $500 and over.">
          <Select value={tier} onChange={(event) => setTier(event.target.value as Tier)}>
            {(Object.keys(TIER_LABEL) as Tier[]).map((value) => (
              <option key={value} value={value}>
                {TIER_LABEL[value]}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="The card’s page" className="sm:col-span-2" error={show(problems.page)}>
          <Input type="url" value={page} onChange={(event) => setPage(event.target.value)} placeholder="https://" maxLength={2000} />
        </Field>
        <Field
          label="Rates and fees page"
          optional
          className="sm:col-span-2"
          error={show(problems.terms)}
          hint="Leave empty to follow the “Pricing & Terms” or “Rates & Fees” link on the card’s page. A PDF works too."
        >
          <Input type="url" value={terms} onChange={(event) => setTerms(event.target.value)} placeholder="https://" maxLength={2000} />
        </Field>
      </form>
    </Dialog>
  );
}

function reading(card: MarketHealthCard): { text: string; bad: boolean } {
  if (!card.is_active) return { text: "Paused", bad: false };
  if (!card.last_read_at) return { text: "Not read yet", bad: false };
  if (card.values === 0) return { text: `Not read: ${card.card_page?.error || "nothing could be read"}`, bad: true };
  if (card.values_from_table === 0) return { text: `Headline figures only (${card.values})`, bad: false };
  if (card.terms_page?.status === "failed") return { text: `Table from an earlier read (${card.values} figures)`, bad: false };
  return { text: `Full table (${card.values} figures)`, bad: false };
}

export default function SourcesPage() {
  const health = useMarketHealth();
  const setActive = useSetSourceActive();
  const [adding, setAdding] = useState(false);

  function change(card: MarketHealthCard, active: boolean) {
    setActive.mutate(
      { cardKey: card.card_key, active },
      {
        onSuccess: () => toast.success(active ? `${card.card_name} will be read again` : `${card.card_name} paused`),
        onError: (error) => toast.error(`Could not update ${card.card_name}`, error.message),
      },
    );
  }

  return (
    <>
      <TabIntro
        actions={
          <Button variant="primary" onClick={() => setAdding(true)}>
            Add a card
          </Button>
        }
      >
        The cards whose public pages are read every day for Industry pricing and Industry wording. A paused card keeps its
        history but leaves the statistics.
      </TabIntro>

      {health.isPending ? (
        <SkeletonRows rows={6} />
      ) : health.isError ? (
        <ErrorState what="the list of cards" error={health.error} onRetry={() => health.refetch()} />
      ) : (
        <Table>
          <caption className="sr-only">Cards read for market data</caption>
          <THead>
            <tr>
              <Th>Card</Th>
              <Th className="hidden @3xl:table-cell">Tier</Th>
              <Th>Last read</Th>
              <Th className="hidden @2xl:table-cell">Result</Th>
              <Th className="text-right">
                <span className="sr-only">Actions</span>
              </Th>
            </tr>
          </THead>
          <tbody>
            {health.data.cards.map((card) => {
              const result = reading(card);
              return (
                <Tr key={card.card_key} className={cn(!card.is_active && "text-ink-3")}>
                  <Td>
                    <a href={card.marketing_url} target="_blank" rel="noreferrer noopener" className={cn(textLink, "font-medium")}>
                      {card.card_name}
                      <span className="sr-only"> (opens the card’s page in a new tab)</span>
                    </a>
                    <p className="text-xs text-ink-3">
                      {card.issuer}
                      {!card.is_builtin && " · added by your organisation"}
                    </p>
                  </Td>
                  <Td className="hidden whitespace-nowrap @3xl:table-cell">{TIER_LABEL[card.tier]}</Td>
                  <Td className="whitespace-nowrap">
                    {card.last_read_at ? <time dateTime={card.last_read_at} title={formatDateTime(card.last_read_at)}>{formatRelative(card.last_read_at)}</time> : "—"}
                  </Td>
                  <Td className={cn("hidden @2xl:table-cell", result.bad && "font-medium text-danger-700")}>{result.text}</Td>
                  <Td className="text-right whitespace-nowrap">
                    <Button variant="link" disabled={setActive.isPending} onClick={() => change(card, !card.is_active)} aria-label={`${card.is_active ? "Pause" : "Resume"} ${card.card_name}`}>
                      {card.is_active ? "Pause" : "Resume"}
                    </Button>
                  </Td>
                </Tr>
              );
            })}
          </tbody>
        </Table>
      )}
      <AddCardDialog open={adding} onClose={() => setAdding(false)} />
    </>
  );
}
