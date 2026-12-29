import { Files, SearchX } from "lucide-react";
import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { FilterTabs, SearchInput } from "@/components/ui/controls";
import { EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Checkbox } from "@/components/ui/field";
import { Page, PageHeader } from "@/components/ui/layout";
import type { SubmissionStatus, SubmissionSummary } from "@/lib/api/types";
import { useAuth, useUser } from "@/lib/auth";

import { useSubmissions } from "./api";
import { SubmissionsTable } from "./SubmissionsTable";

type Filter = "all" | "open" | "decided" | "approved" | "rejected" | "escalated" | "failed";

const MATCHES: Record<Filter, (status: SubmissionStatus) => boolean> = {
  all: () => true,
  open: (status) => status === "pending" || status === "in_review" || status === "analyzing",
  decided: (status) => status === "approved" || status === "rejected" || status === "escalated",
  approved: (status) => status === "approved",
  rejected: (status) => status === "rejected",
  escalated: (status) => status === "escalated",
  failed: (status) => status === "failed",
};

const LABELS: Record<Filter, string> = {
  all: "All",
  open: "Open",
  decided: "Decided",
  approved: "Approved",
  rejected: "Rejected",
  escalated: "Escalated",
  failed: "Analysis failed",
};

function isFilter(value: string | null): value is Filter {
  return value !== null && value in MATCHES;
}

export default function SubmissionsPage() {
  const user = useUser();
  const { isReviewer } = useAuth();
  const submissions = useSubmissions();
  const [params, setParams] = useSearchParams();

  const requested = params.get("status");
  const filter: Filter = isFilter(requested) ? requested : "all";
  const search = params.get("q") ?? "";
  const mineOnly = params.get("mine") === "1";

  function update(changes: Record<string, string | null>) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    setParams(next, { replace: true });
  }

  const { scoped, shown } = useMemo(() => {
    const needle = search.trim().toLowerCase();
    const scopedRows = (submissions.data ?? []).filter(
      (row: SubmissionSummary) =>
        (!mineOnly || row.submitted_by === user.id) &&
        (!needle || [row.title, row.product, row.submitter_name ?? ""].some((text) => text.toLowerCase().includes(needle))),
    );
    return { scoped: scopedRows, shown: scopedRows.filter((row) => MATCHES[filter](row.status)) };
  }, [submissions.data, search, mineOnly, filter, user.id]);

  const count = (name: Filter) => scoped.filter((row) => MATCHES[name](row.status)).length;
  const filters: Filter[] = ["all", "open", "approved", "rejected", "escalated"];
  if (filter === "decided") filters.splice(2, 0, "decided");
  if (count("failed") > 0 || filter === "failed") filters.push("failed");
  const nothingYet = submissions.isSuccess && submissions.data.length === 0;

  return (
    <Page>
      <PageHeader
        title={isReviewer ? "All submissions" : "My submissions"}
        description={
          isReviewer
            ? "Every document submitted in your organisation, newest first."
            : "The documents you have submitted, newest first."
        }
      />
      <Card>
        {!nothingYet && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
            <FilterTabs
              label="Filter by status"
              value={filter}
              onChange={(value) => update({ status: value === "all" ? null : value })}
              options={filters.map((name) => ({ value: name, label: LABELS[name], count: count(name) }))}
            />
            <div className="flex w-full flex-wrap items-center gap-4 sm:w-auto">
              {isReviewer && (
                <label className="inline-flex items-center gap-2 text-13 text-ink-2">
                  <Checkbox checked={mineOnly} onChange={(event) => update({ mine: event.target.checked ? "1" : null })} />
                  Submitted by me
                </label>
              )}
              <SearchInput
                value={search}
                onChange={(value) => update({ q: value || null })}
                label="Search submissions"
                placeholder="Search title, product or person"
                className="min-w-56 flex-1 sm:w-72"
              />
            </div>
          </div>
        )}
        {submissions.isPending ? (
          <SkeletonRows rows={6} />
        ) : submissions.isError ? (
          <ErrorState what="submissions" error={submissions.error} onRetry={() => submissions.refetch()} />
        ) : nothingYet ? (
          <EmptyState
            icon={Files}
            title="No submissions yet"
            description="Submit a document to have it checked against the regulations you choose."
            action={
              <Button asChild variant="primary">
                <Link to="/submit">Submit a document</Link>
              </Button>
            }
          />
        ) : shown.length === 0 ? (
          <EmptyState
            icon={SearchX}
            title="Nothing matches these filters"
            description="Try another status, or clear the search."
            action={<Button onClick={() => setParams({}, { replace: true })}>Clear filters</Button>}
          />
        ) : (
          <SubmissionsTable rows={shown} showSubmitter={isReviewer} caption={isReviewer ? "All submissions" : "My submissions"} />
        )}
      </Card>
    </Page>
  );
}
