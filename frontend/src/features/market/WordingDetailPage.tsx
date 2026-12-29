import { useParams } from "react-router-dom";

import { EmptyState, ErrorState, PageLoading } from "@/components/ui/feedback";
import { Page, PageHeader } from "@/components/ui/layout";
import { textLink } from "@/components/ui/section";
import { toast } from "@/components/ui/toast";
import type { WordingGroup } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDate, plural } from "@/lib/format";

import { useWordingDetail } from "./api";
import { usedBy } from "./format";

async function copy(text: string) {
  try {
    await navigator.clipboard.writeText(text);
    toast.success("Copied", "The wording is on your clipboard. Replace each {N} with your own figure.");
  } catch {
    toast.error("Could not copy", "Select the text and copy it by hand.");
  }
}

const action = "rounded-sm text-xs font-medium text-brand-700 underline decoration-brand-200 underline-offset-2 hover:decoration-brand-700";

function Phrasing({ group, rank }: { group: WordingGroup; rank: number }) {
  return (
    <li className="border-b border-line py-5">
      <p className="text-xs text-ink-3">
        <span className="tabular">{rank}.</span> <span className="font-medium text-ink-2">{usedBy(group.issuer_count, group.issuers_total)}</span>
        {" · "}
        {group.issuers.join(", ")}
      </p>
      <p className="mt-1.5 max-w-4xl font-serif text-lg text-ink">{group.template}</p>
      <div className="mt-2 flex flex-wrap items-baseline gap-x-5 gap-y-1">
        <button type="button" className={action} onClick={() => void copy(group.template)}>
          Copy the wording
        </button>
        {group.variants > 1 && <span className="text-xs text-ink-3">{plural(group.variants, "small variation")} grouped here</span>}
      </div>
      <details className="mt-2 text-sm">
        <summary className={cn(textLink, "inline cursor-pointer text-xs")}>
          {group.examples.length === 1 ? "The issuer’s own words" : "Each issuer’s own words"}
        </summary>
        <ul className="mt-2 space-y-3 border-l-2 border-line-strong pl-4">
          {group.examples.map((example) => (
            <li key={example.issuer}>
              <p className="font-serif text-base text-ink-2">
                <q>{example.text}</q>
              </p>
              <p className="mt-0.5 text-xs text-ink-3">
                {example.issuer}, {example.card_name}
                {example.first_seen_at && <> · first seen {formatDate(example.first_seen_at)}</>}
                {" · "}
                <a href={example.source_url} target="_blank" rel="noreferrer noopener" className={textLink}>
                  Source page<span className="sr-only"> for {example.issuer} (opens in a new tab)</span>
                </a>
              </p>
            </li>
          ))}
        </ul>
      </details>
    </li>
  );
}

export default function WordingDetailPage() {
  const { type = "" } = useParams();
  const detail = useWordingDetail(type);
  if (detail.isPending) return <PageLoading />;
  if (detail.isError) return <ErrorState what="this wording" error={detail.error} onRetry={() => detail.refetch()} className="py-24" />;

  const data = detail.data;
  return (
    <Page>
      <PageHeader
        title={data.label}
        back={{ to: "/market/wording", label: "Industry wording" }}
        description={
          data.groups.length > 0
            ? `${plural(data.groups.length, "wording")} read from ${plural(data.issuers_total, "issuer")}’ ${
                data.source === "terms" ? "rates and fees tables" : "card pages"
              }, most widely used first. {N} stands for a number.`
            : undefined
        }
      />
      {data.groups.length === 0 ? (
        <EmptyState title="No issuer wording has been read for this yet" description="It fills in after the next daily read." />
      ) : (
        <>
          <ol className="border-t border-line">
            {data.groups.map((group, index) => (
              <Phrasing key={group.template} group={group} rank={index + 1} />
            ))}
          </ol>
          <p className="mt-6 max-w-3xl text-xs text-ink-3">
            {data.note} Widely used wording is not approved wording: submit your draft for a compliance check before it is used.
          </p>
        </>
      )}
    </Page>
  );
}
