import { ArrowRight, CircleCheck, Files, Hourglass, Inbox, TriangleAlert } from "lucide-react";
import { useMemo } from "react";
import { Link } from "react-router-dom";

import { StatusChip } from "@/components/status";
import { SEVERITY_FIGURE_TONE } from "@/components/status-tones";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { EmptyState, ErrorState, Skeleton, SkeletonRows } from "@/components/ui/feedback";
import { SegmentedBar, StatTile, type Part } from "@/components/ui/figures";
import { Page, PageHeader } from "@/components/ui/layout";
import { useAnalytics, useSubmissions } from "@/features/submissions/api";
import { byUrgency } from "@/features/submissions/logic";
import { SubmissionsTable } from "@/features/submissions/SubmissionsTable";
import type { Severity, SubmissionSummary } from "@/lib/api/types";
import { useAuth, useUser } from "@/lib/auth";
import { formatRelative, RISK_LABEL } from "@/lib/format";

function Tiles({ children }: { children: React.ReactNode }) {
  return <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">{children}</div>;
}

function TileSkeletons() {
  return (
    <Tiles>
      {Array.from({ length: 4 }, (_, index) => (
        <Skeleton key={index} className="h-[6.5rem] rounded-lg" />
      ))}
    </Tiles>
  );
}

function ReviewerDashboard({ rows }: { rows: SubmissionSummary[] }) {
  const analytics = useAnalytics();
  const waiting = useMemo(() => rows.filter((row) => row.status === "pending" || row.status === "in_review").sort(byUrgency), [rows]);
  const decided = rows.filter((row) => row.status === "approved" || row.status === "rejected" || row.status === "escalated");
  const highRisk = waiting.filter((row) => row.overall_risk === "high").length;
  const oldest = waiting.reduce<string | null>((first, row) => (!first || row.submitted_at < first ? row.submitted_at : first), null);

  const assessed = rows.filter((row) => row.overall_risk);
  const parts: Part[] = (["high", "medium", "low", "pass"] as Severity[]).map((level) => ({
    key: level,
    label: RISK_LABEL[level],
    value: assessed.filter((row) => row.overall_risk === level).length,
    tone: SEVERITY_FIGURE_TONE[level],
  }));

  return (
    <>
      <Tiles>
        <StatTile
          label="Waiting for review"
          value={waiting.length}
          icon={Inbox}
          to="/queue"
          note={oldest ? `Oldest submitted ${formatRelative(oldest)}` : "The queue is clear"}
        />
        <StatTile label="High risk in the queue" value={highRisk} icon={TriangleAlert} to="/queue" note="Have at least one high-severity finding" />
        <StatTile label="Decided" value={decided.length} icon={CircleCheck} to="/submissions?status=decided" note={`${rows.filter((row) => row.status === "approved").length} approved`} />
        <StatTile
          label="All submissions"
          value={analytics.data?.total_submissions ?? rows.length}
          icon={Files}
          to="/submissions"
          note={`${rows.filter((row) => row.status === "analyzing").length} being analysed`}
        />
      </Tiles>

      <div className="mt-6 grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <Card>
          <CardHeader
            title="Next in the queue"
            description="Most urgent first."
            actions={
              waiting.length > 0 && (
                <Button asChild variant="ghost" size="sm">
                  <Link to="/queue">
                    Open the queue
                    <ArrowRight />
                  </Link>
                </Button>
              )
            }
          />
          {waiting.length === 0 ? (
            <EmptyState icon={CircleCheck} title="Nothing is waiting" description="New submissions will appear here once they have been analysed." />
          ) : (
            <div className="border-t border-line">
              <SubmissionsTable rows={waiting.slice(0, 6)} caption="The next documents waiting for review" />
            </div>
          )}
        </Card>
        <Card>
          <CardHeader title="Risk across submissions" description={`${assessed.length} assessed documents, by their most serious open finding.`} />
          <CardBody>
            <SegmentedBar label="Assessed submissions by risk" parts={parts} />
          </CardBody>
        </Card>
      </div>
    </>
  );
}

function SubmitterDashboard({ rows }: { rows: SubmissionSummary[] }) {
  const count = (...statuses: SubmissionSummary["status"][]) => rows.filter((row) => statuses.includes(row.status)).length;
  const recent = rows.slice(0, 6);
  return (
    <>
      <Tiles>
        <StatTile label="Submitted" value={rows.length} icon={Files} to="/submissions" />
        <StatTile label="Waiting for a decision" value={count("pending", "in_review", "analyzing")} icon={Hourglass} to="/submissions?status=open" />
        <StatTile label="Approved" value={count("approved")} icon={CircleCheck} to="/submissions?status=approved" />
        <StatTile label="Rejected or escalated" value={count("rejected", "escalated")} icon={TriangleAlert} to="/submissions?status=decided" note="Open one to read the reviewer's notes" />
      </Tiles>
      <Card className="mt-6">
        <CardHeader
          title="Your recent submissions"
          actions={
            rows.length > recent.length && (
              <Button asChild variant="ghost" size="sm">
                <Link to="/submissions">
                  See all
                  <ArrowRight />
                </Link>
              </Button>
            )
          }
        />
        {rows.length === 0 ? (
          <EmptyState
            icon={Files}
            title="Nothing submitted yet"
            description="Submit marketing copy, a disclosure, a script or a policy to have it checked before it goes out."
            action={
              <Button asChild variant="primary">
                <Link to="/submit">Submit a document</Link>
              </Button>
            }
          />
        ) : (
          <div className="border-t border-line">
            <SubmissionsTable rows={recent} showSubmitter={false} caption="Your recent submissions" />
          </div>
        )}
      </Card>
    </>
  );
}

export default function DashboardPage() {
  const user = useUser();
  const { isReviewer } = useAuth();
  const submissions = useSubmissions();
  const firstName = user.name.trim().split(/\s+/)[0];
  const analyzing = (submissions.data ?? []).filter((row) => row.status === "analyzing");

  return (
    <Page>
      <PageHeader
        title={`Welcome back, ${firstName}`}
        description={isReviewer ? "What needs a decision, and where the risk is." : "Where your documents stand."}
      />
      {submissions.isPending ? (
        <>
          <TileSkeletons />
          <Card className="mt-6">
            <SkeletonRows />
          </Card>
        </>
      ) : submissions.isError ? (
        <Card>
          <ErrorState what="the dashboard" error={submissions.error} onRetry={() => submissions.refetch()} />
        </Card>
      ) : (
        <>
          {analyzing.length > 0 && (
            <div className="mb-6 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg border border-info-200 bg-info-50 px-4 py-3 text-sm text-ink-2">
              <StatusChip status="analyzing" />
              {analyzing.length === 1 ? (
                <span>
                  <Link to={`/submissions/${analyzing[0]!.id}`} className="font-medium text-brand-700 hover:underline">
                    {analyzing[0]!.title}
                  </Link>{" "}
                  is being analysed.
                </span>
              ) : (
                <span>{analyzing.length} documents are being analysed.</span>
              )}
            </div>
          )}
          {isReviewer ? <ReviewerDashboard rows={submissions.data} /> : <SubmitterDashboard rows={submissions.data} />}
        </>
      )}
    </Page>
  );
}
