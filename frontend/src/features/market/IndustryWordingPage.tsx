import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Callout, EmptyState, ErrorState, PageLoading } from "@/components/ui/feedback";
import { Field, Select, Textarea } from "@/components/ui/field";
import { Page, PageHeader } from "@/components/ui/layout";
import { Section, SectionBody, SectionHeader, textLink } from "@/components/ui/section";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import type { WordingType } from "@/lib/api/types";
import { formatDateTime, formatRelative, plural } from "@/lib/format";

import { useCompareWording, useWordingOverview } from "./api";
import { closeness, usedBy } from "./format";

/** Paste a clause and see the closest industry phrasings beside it. */
function Compare({ types }: { types: WordingType[] }) {
  const compare = useCompareWording();
  const [text, setText] = useState("");
  const [clauseType, setClauseType] = useState("");
  const [attempted, setAttempted] = useState(false);
  const tooShort = text.trim().length < 8;

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    setAttempted(true);
    if (tooShort) return;
    compare.mutate({ text: text.trim(), ...(clauseType ? { clause_type: clauseType } : {}) });
  }

  return (
    <Section>
      <SectionHeader title="Compare your own clause" description="Paste one sentence from a draft to see how issuers word the same thing. Your text is compared here and is not saved." />
      <SectionBody>
        <form onSubmit={onSubmit} noValidate className="grid max-w-3xl gap-4">
          <Field label="Your clause" error={attempted && tooShort ? "Paste a full clause to compare." : undefined}>
            <Textarea
              rows={3}
              maxLength={2000}
              value={text}
              onChange={(event) => setText(event.target.value)}
              placeholder="Your due date is at least 23 days after the close of each billing cycle."
            />
          </Field>
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Part of the offer" className="min-w-56 flex-1">
              <Select value={clauseType} onChange={(event) => setClauseType(event.target.value)}>
                <option value="">Any part</option>
                {types
                  .filter((type) => type.phrasings > 0)
                  .map((type) => (
                    <option key={type.key} value={type.key}>
                      {type.label}
                    </option>
                  ))}
              </Select>
            </Field>
            <Button type="submit" variant="primary" loading={compare.isPending}>
              Find the closest wording
            </Button>
          </div>
        </form>

        {compare.isError && (
          <Callout tone="danger" className="mt-4 max-w-3xl">
            {compare.error.message}
          </Callout>
        )}
        {compare.isSuccess && (
          <div className="mt-6" aria-live="polite">
            {compare.data.matches.length === 0 ? (
              <p className="text-sm text-ink-2">No industry wording has been read for that part of an offer yet.</p>
            ) : (
              <>
                <h3 className="text-sm font-semibold text-ink">Closest industry wording</h3>
                <ol className="mt-1 divide-y divide-line">
                  {compare.data.matches.map((match) => (
                    <li key={`${match.clause_type}:${match.template}`} className="py-3">
                      <p className="font-serif text-base text-ink">{match.template}</p>
                      <p className="mt-1 text-13 text-ink-3">
                        <span className="font-medium text-ink-2">{closeness(match.score)}</span> · {usedBy(match.issuer_count, match.issuers_total)} ·{" "}
                        <Link to={`/market/wording/${match.clause_type}`} className={textLink}>
                          {match.clause_label}
                        </Link>
                      </p>
                    </li>
                  ))}
                </ol>
              </>
            )}
          </div>
        )}
      </SectionBody>
    </Section>
  );
}

export default function IndustryWordingPage() {
  const overview = useWordingOverview();
  if (overview.isPending) return <PageLoading />;
  if (overview.isError) return <ErrorState what="industry wording" error={overview.error} onRetry={() => overview.refetch()} className="py-24" />;

  const { types, issuers_read: issuers, as_of: asOf, note } = overview.data;
  const groups = [...new Set(types.map((type) => type.group))];
  const empty = types.every((type) => type.phrasings === 0);

  return (
    <Page>
      <PageHeader title="Industry wording" />
      <div className="space-y-10">
        <div className="space-y-4">
          {!empty && (
            <p className="max-w-3xl text-base text-ink-2">
              How {plural(issuers, "issuer")} word each part of a card offer, read from their public pages{" "}
              <time dateTime={asOf ?? undefined} title={formatDateTime(asOf)}>
                {formatRelative(asOf)}
              </time>{" "}
              and again every day. The most widely used wording comes first.
            </p>
          )}
          <p className="max-w-3xl text-13 text-ink-3">{note}</p>
        </div>

        {empty ? (
          <EmptyState title="No issuer wording has been read yet" description="The first read runs by itself within a day of going live. A reviewer can start one from Industry pricing." />
        ) : (
          <>
            <Compare types={types} />
            {groups.map((group) => (
              <Section key={group}>
                <SectionHeader title={group} />
                <Table>
                  <caption className="sr-only">{group}: the most used wording for each part of an offer</caption>
                  <THead>
                    <tr>
                      <Th className="w-1/4">Part of the offer</Th>
                      <Th>Most used wording</Th>
                      <Th className="hidden @2xl:table-cell">Used by</Th>
                      <Th className="text-right">All wordings</Th>
                    </tr>
                  </THead>
                  <tbody>
                    {types
                      .filter((type) => type.group === group)
                      .map((type) => (
                        <Tr key={type.key}>
                          <Td className="font-medium text-ink">{type.label}</Td>
                          <Td className="font-serif text-base text-ink-2">{type.top ? type.top.template : <span className="font-sans text-sm text-ink-3">Not read from any issuer yet</span>}</Td>
                          <Td className="hidden whitespace-nowrap @2xl:table-cell">
                            {type.top ? `${type.top.issuer_count} of ${type.issuers_total} ${type.issuers_total === 1 ? "issuer" : "issuers"}` : "—"}
                          </Td>
                          <Td className="text-right whitespace-nowrap">
                            {type.phrasings > 0 ? (
                              <Link to={`/market/wording/${type.key}`} className={textLink} aria-label={`${type.label}: see all ${type.phrasings} wordings`}>
                                See all {type.phrasings}
                              </Link>
                            ) : (
                              "—"
                            )}
                          </Td>
                        </Tr>
                      ))}
                  </tbody>
                </Table>
              </Section>
            ))}
          </>
        )}
      </div>
    </Page>
  );
}
