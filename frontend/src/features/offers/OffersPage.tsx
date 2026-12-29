import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Callout, EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/field";
import { Page, PageHeader } from "@/components/ui/layout";
import { textLink } from "@/components/ui/section";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import type { CardType, OfferOptions, Tier } from "@/lib/api/types";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/cn";
import { formatDateTime, formatRelative, TIER_LABEL } from "@/lib/format";

import { useCreateOffer, useOfferOptions, useOffers } from "./api";
import { offerStatus } from "./format";

const TONE = { plain: "text-ink-2", waiting: "text-ink", good: "font-medium text-success-700", bad: "font-medium text-danger-700" } as const;

function NewOfferDialog({ open, onClose, options }: { open: boolean; onClose: () => void; options: OfferOptions | undefined }) {
  const create = useCreateOffer();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [cardType, setCardType] = useState<CardType>("cash_back");
  const [tier, setTier] = useState<Tier>("no_fee");
  const [attempted, setAttempted] = useState(false);
  const problem = name.trim() ? "" : "Give the card a name.";

  function close() {
    onClose();
    setName("");
    setAttempted(false);
    create.reset();
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    setAttempted(true);
    if (problem) return;
    create.mutate({ name: name.trim(), tier, card_type: cardType }, { onSuccess: (view) => navigate(`/offers/${view.offer.id}`) });
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => !next && !create.isPending && close()}
      title="Start a new offer"
      description="The offer starts from the template, with every required disclosure in place and pricing at the industry median for its tier."
      footer={
        <>
          <Button onClick={close} disabled={create.isPending}>
            Cancel
          </Button>
          <Button type="submit" form="new-offer" variant="primary" loading={create.isPending}>
            Start the offer
          </Button>
        </>
      }
    >
      <form id="new-offer" onSubmit={onSubmit} noValidate className="grid gap-5 sm:grid-cols-2">
        {create.isError && (
          <Callout tone="danger" className="sm:col-span-2">
            {create.error.message}
          </Callout>
        )}
        <Field label="Card name" className="sm:col-span-2" error={attempted && problem ? problem : undefined}>
          <Input value={name} onChange={(event) => setName(event.target.value)} maxLength={120} autoComplete="off" />
        </Field>
        <Field label="Rewards">
          <Select value={cardType} onChange={(event) => setCardType(event.target.value as CardType)}>
            {(options?.card_types ?? []).map((item) => (
              <option key={item.key} value={item.key}>
                {item.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Tier">
          <Select value={tier} onChange={(event) => setTier(event.target.value as Tier)}>
            {(options?.tiers ?? []).map((item) => (
              <option key={item.key} value={item.key}>
                {item.label}
              </option>
            ))}
          </Select>
        </Field>
      </form>
    </Dialog>
  );
}

export default function OffersPage() {
  const { isReviewer } = useAuth();
  const offers = useOffers();
  const options = useOfferOptions();
  const [starting, setStarting] = useState(false);

  return (
    <Page>
      <PageHeader
        title="Offer builder"
        description="Build a new card offer from a template that already carries the required disclosures. Every figure is checked against its legal limit as you enter it, and the finished draft goes to the review queue."
        actions={
          <Button variant="primary" onClick={() => setStarting(true)}>
            Start a new offer
          </Button>
        }
      />

      {offers.isPending ? (
        <SkeletonRows rows={4} />
      ) : offers.isError ? (
        <ErrorState what="your offers" error={offers.error} onRetry={() => offers.refetch()} />
      ) : offers.data.length === 0 ? (
        <EmptyState
          title="No offers yet"
          description="Start one to get a draft with the rates and fees table, the letter and the notices already in place."
          action={
            <Button variant="primary" onClick={() => setStarting(true)}>
              Start a new offer
            </Button>
          }
        />
      ) : (
        <Table>
          <caption className="sr-only">Offers</caption>
          <THead>
            <tr>
              <Th>Offer</Th>
              <Th className="hidden @2xl:table-cell">Tier</Th>
              <Th>Status</Th>
              {isReviewer && <Th className="hidden @3xl:table-cell">Started by</Th>}
              <Th>Last changed</Th>
            </tr>
          </THead>
          <tbody>
            {offers.data.map((offer) => {
              const status = offerStatus(offer);
              return (
                <Tr key={offer.id}>
                  <Td>
                    <Link to={`/offers/${offer.id}`} className={cn(textLink, "font-medium")}>
                      {offer.name}
                    </Link>
                  </Td>
                  <Td className="hidden whitespace-nowrap @2xl:table-cell">{TIER_LABEL[offer.tier]}</Td>
                  <Td className={cn("whitespace-nowrap", TONE[status.tone])}>{status.text}</Td>
                  {isReviewer && <Td className="hidden @3xl:table-cell">{offer.created_by_name ?? "—"}</Td>}
                  <Td className="whitespace-nowrap">
                    <time dateTime={offer.updated_at} title={formatDateTime(offer.updated_at)}>
                      {formatRelative(offer.updated_at)}
                    </time>
                  </Td>
                </Tr>
              );
            })}
          </tbody>
        </Table>
      )}

      {options.data && <p className="mt-8 max-w-3xl border-l-2 border-line-strong pl-3 text-xs text-ink-3">{options.data.note}</p>}
      <NewOfferDialog open={starting} onClose={() => setStarting(false)} options={options.data} />
    </Page>
  );
}
