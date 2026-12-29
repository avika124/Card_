import { useMemo, useState } from "react";

import { SearchInput } from "@/components/ui/controls";
import { EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Page, PageHeader } from "@/components/ui/layout";
import { Toolbar } from "@/components/ui/section";
import { plural } from "@/lib/format";

import { useSubmissions } from "./api";
import { byUrgency } from "./logic";
import { SubmissionsTable } from "./SubmissionsTable";

export default function QueuePage() {
  const submissions = useSubmissions();
  const [search, setSearch] = useState("");

  const waiting = useMemo(
    () => (submissions.data ?? []).filter((row) => row.status === "pending" || row.status === "in_review").sort(byUrgency),
    [submissions.data],
  );
  const needle = search.trim().toLowerCase();
  const shown = needle
    ? waiting.filter((row) =>
        [row.title, row.product, row.submitter_name ?? ""].some((text) => text.toLowerCase().includes(needle)),
      )
    : waiting;

  return (
    <Page>
      <PageHeader title="Review queue" />
      <Toolbar>
        <p className="text-sm text-ink-2" aria-live="polite">
          {submissions.isSuccess ? `${plural(shown.length, "document")} waiting. Most urgent first, then longest waiting.` : " "}
        </p>
        <SearchInput value={search} onChange={setSearch} label="Search the queue" placeholder="Search title, product or person" className="w-full sm:w-72" />
      </Toolbar>
      {submissions.isPending ? (
        <SkeletonRows />
      ) : submissions.isError ? (
        <ErrorState what="the review queue" error={submissions.error} onRetry={() => submissions.refetch()} />
      ) : waiting.length === 0 ? (
        <EmptyState title="The queue is clear" description="Nothing is waiting for review. New submissions will appear here." />
      ) : shown.length === 0 ? (
        <EmptyState title="Nothing matches that search" description="Try a different word, or clear the search." />
      ) : (
        <SubmissionsTable rows={shown} caption="Documents waiting for review" />
      )}
    </Page>
  );
}
