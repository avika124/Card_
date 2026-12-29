import { useQueryClient } from "@tanstack/react-query";
import { BadgeDollarSign, Download, FilePlus2, FileSearch, History } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { FindingCountsLine, PriorityChip, RiskChip, StatusChip } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Callout, EmptyState, ErrorState, PageLoading } from "@/components/ui/feedback";
import { Facts, Page, PageHeader } from "@/components/ui/layout";
import { Spinner } from "@/components/ui/spinner";
import { Tab, TabPanel, Tabs, TabsList } from "@/components/ui/tabs";
import { toast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api/client";
import type { Submission, SubmissionDetail } from "@/lib/api/types";
import { useAuth } from "@/lib/auth";
import { CHANNEL_LABEL, DECISION_LABEL, formatDateTime, formatDuration, humanize } from "@/lib/format";

import { submissionKeys, useDocTypes, useRegulations, useSubmission, useSubmissionProgress } from "./api";
import { DecisionPanel } from "./DecisionPanel";
import { countOpen, riskOf } from "./logic";
import { ConflictsList, FindingsList } from "./Findings";

function Analyzing({ submission }: { submission: Submission }) {
  const queryClient = useQueryClient();
  const progress = useSubmissionProgress(submission.id, true);
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  // When the analysis ends, load the results (or the failure) in place.
  const done = progress.data?.done;
  useEffect(() => {
    if (!done) return;
    void queryClient.invalidateQueries({ queryKey: submissionKeys.all });
    void queryClient.invalidateQueries({ queryKey: submissionKeys.analytics });
  }, [done, queryClient]);

  const started = new Date(submission.submitted_at).getTime();
  const elapsed = Number.isFinite(started) ? Math.max(0, Math.round((now - started) / 1000)) : 0;

  return (
    <Card>
      <div className="flex flex-col items-center px-6 py-14 text-center" role="status">
        <Spinner className="size-8 text-brand-600" />
        <h2 className="mt-5 text-lg font-semibold text-ink">Analysing the document</h2>
        <p className="mt-1 max-w-md text-sm text-ink-3">
          Checking it against {submission.regulations.length}{" "}
          {submission.regulations.length === 1 ? "regulation" : "regulations"}
          {submission.run_conflict ? " and earlier company communications" : ""}. This usually takes one to two minutes.
        </p>
        <p className="tabular mt-4 text-sm font-medium text-ink-2">{formatDuration(elapsed)} so far</p>
        <p className="mt-4 text-13 text-ink-3">
          You can leave this page. The results will be here when you come back, and you will get a notification.
        </p>
        {elapsed > 300 && (
          <Callout tone="warning" className="mt-6 max-w-md text-left" title="This is taking longer than usual">
            Long documents can take several minutes. If it does not finish, an administrator can check System status.
          </Callout>
        )}
      </div>
    </Card>
  );
}

function Failed({ submission }: { submission: Submission }) {
  return (
    <Callout
      tone="danger"
      title="The analysis could not be completed"
      action={
        <Button asChild size="sm">
          <Link to="/submit">
            <FilePlus2 />
            Submit again
          </Link>
        </Button>
      }
    >
      <p>{submission.analysis_error || "The analysis failed."}</p>
      <p className="mt-1">Nothing was assessed, so this document has no findings. Submit it again to retry.</p>
    </Callout>
  );
}

function Results({ data }: { data: SubmissionDetail }) {
  const { submission, findings, conflicts, reviews } = data;
  const { isReviewer } = useAuth();
  const regulations = useRegulations();
  const counts = countOpen(findings);
  const openConflicts = conflicts.filter((conflict) => !conflict.is_false_positive).length;
  const issues = counts.high + counts.medium + counts.low;
  const latest = reviews[0];

  return (
    <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
      <div className="min-w-0 xl:order-1">
        <Tabs defaultValue="findings">
          <TabsList>
            <Tab value="findings" count={issues}>
              Findings
            </Tab>
            <Tab value="conflicts" count={submission.run_conflict ? openConflicts : undefined}>
              Earlier communications
            </Tab>
            <Tab value="document">Document</Tab>
            <Tab value="history" count={reviews.length || undefined}>
              History
            </Tab>
          </TabsList>
          <TabPanel value="findings">
            <FindingsList submissionId={submission.id} findings={findings} regulations={regulations.data} canReview={isReviewer} />
          </TabPanel>
          <TabPanel value="conflicts">
            <ConflictsList submissionId={submission.id} conflicts={conflicts} requested={submission.run_conflict} canReview={isReviewer} />
          </TabPanel>
          <TabPanel value="document">
            <Card>
              <CardHeader title={submission.document_name || "Submitted text"} description="Exactly as it was submitted." />
              <CardBody>
                <pre className="max-h-[40rem] overflow-auto rounded-md bg-neutral-50 p-4 font-sans text-sm leading-relaxed whitespace-pre-wrap text-ink-2" tabIndex={0}>
                  {submission.document_text}
                </pre>
              </CardBody>
            </Card>
          </TabPanel>
          <TabPanel value="history">
            {reviews.length === 0 ? (
              <EmptyState icon={History} title="No decisions yet" description="Decisions and reviewer notes will be listed here." />
            ) : (
              <ol className="space-y-3">
                {reviews.map((review) => (
                  <li key={review.id} className="rounded-lg border border-line bg-surface p-4">
                    <p className="text-sm text-ink-2">
                      <span className="font-medium text-ink">{DECISION_LABEL[review.decision] ?? humanize(review.decision)}</span> by{" "}
                      {review.reviewer_name ?? "a reviewer"}
                      <span className="text-ink-3"> · {formatDateTime(review.reviewed_at)}</span>
                    </p>
                    {review.notes && <p className="mt-2 text-sm whitespace-pre-wrap text-ink-2">{review.notes}</p>}
                  </li>
                ))}
              </ol>
            )}
          </TabPanel>
        </Tabs>
      </div>

      <aside className="space-y-6 xl:sticky xl:top-20 xl:order-2">
        <Card>
          <CardHeader title="Assessment" />
          <CardBody>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
              <RiskChip risk={riskOf(counts)} />
              <FindingCountsLine counts={counts} />
            </div>
            <p className="mt-3 text-13 text-ink-3">
              {issues === 0
                ? "Nothing open against the regulations checked."
                : `Risk is set by the most serious open finding.`}
              {submission.run_conflict && openConflicts > 0 && ` ${openConflicts} contradiction${openConflicts === 1 ? "" : "s"} with earlier communications.`}
            </p>
          </CardBody>
        </Card>

        {isReviewer ? (
          <DecisionPanel submissionId={submission.id} status={submission.status} openHigh={counts.high} latest={latest} />
        ) : (
          latest && (
            <Card>
              <CardHeader title="Decision" />
              <CardBody>
                <p className="text-sm text-ink-2">
                  <span className="font-medium text-ink">{DECISION_LABEL[latest.decision]}</span> by{" "}
                  {latest.reviewer_name ?? "a reviewer"} on {formatDateTime(latest.reviewed_at)}.
                </p>
                {latest.notes && <p className="mt-2 rounded-md bg-neutral-50 p-3 text-sm whitespace-pre-wrap text-ink-2">{latest.notes}</p>}
              </CardBody>
            </Card>
          )
        )}
      </aside>
    </div>
  );
}

function Details({ submission }: { submission: Submission }) {
  const regulations = useRegulations();
  const docTypes = useDocTypes();
  return (
    <Card className="mb-6">
      <CardBody className="grid gap-x-10 gap-y-4 pt-5 md:grid-cols-2">
        <Facts
          items={[
            { label: "Submitted by", value: submission.submitter_name ?? "Unknown" },
            { label: "Submitted", value: formatDateTime(submission.submitted_at) },
            { label: "Type", value: docTypes.data?.[submission.doc_type] ?? humanize(submission.doc_type) },
          ]}
        />
        <Facts
          items={[
            { label: "Product", value: submission.product === "general" ? "Not specified" : submission.product },
            { label: "Channel", value: CHANNEL_LABEL[submission.channel] ?? humanize(submission.channel) },
            {
              label: "Checked against",
              value: (
                <span className="flex flex-wrap gap-1.5">
                  {submission.regulations.map((id) => (
                    <Badge key={id}>{regulations.data?.[id]?.label ?? id.toUpperCase()}</Badge>
                  ))}
                </span>
              ),
            },
          ]}
        />
      </CardBody>
    </Card>
  );
}

export default function SubmissionDetailPage() {
  const { id = "" } = useParams();
  const { isReviewer } = useAuth();
  const detail = useSubmission(id);
  const [downloading, setDownloading] = useState(false);

  const title = detail.data?.submission.title;
  useEffect(() => {
    if (title) document.title = `${title} · ComplyLine`;
  }, [title]);

  if (detail.isPending) return <PageLoading />;
  if (detail.isError) {
    const missing = detail.error instanceof ApiError && (detail.error.status === 404 || detail.error.status === 403);
    return missing ? (
      <EmptyState
        icon={FileSearch}
        title="Submission not found"
        description="It may have been removed, or you may not have access to it."
        action={
          <Button asChild variant="primary">
            <Link to="/submissions">Back to submissions</Link>
          </Button>
        }
        className="py-24"
      />
    ) : (
      <ErrorState what="this submission" error={detail.error} onRetry={() => detail.refetch()} className="py-24" />
    );
  }

  const { submission } = detail.data;
  const assessed = submission.status !== "analyzing" && submission.status !== "failed";

  async function downloadReport() {
    setDownloading(true);
    try {
      const name = submission.title.replace(/[^\w-]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 60) || "submission";
      await api.download(`/submissions/${submission.id}/docx`, `${name}_compliance_report.docx`);
    } catch (cause) {
      toast.error("Could not download the report", cause instanceof Error ? cause.message : undefined);
    } finally {
      setDownloading(false);
    }
  }

  return (
    <Page>
      <PageHeader
        back={{ to: "/submissions", label: "Submissions" }}
        title={submission.title}
        actions={
          assessed && (
            <>
              {isReviewer && (
                <Button asChild>
                  <Link to={`/pricing/check?submission=${submission.id}`}>
                    <BadgeDollarSign />
                    Check pricing
                  </Link>
                </Button>
              )}
              <Button onClick={downloadReport} loading={downloading}>
                {!downloading && <Download />}
                Download report
              </Button>
            </>
          )
        }
      >
        <div className="flex flex-wrap items-center gap-2">
          <StatusChip status={submission.status} />
          <PriorityChip priority={submission.priority} />
        </div>
      </PageHeader>
      <Details submission={submission} />
      {submission.status === "analyzing" ? (
        <Analyzing submission={submission} />
      ) : submission.status === "failed" ? (
        <Failed submission={submission} />
      ) : (
        <Results data={detail.data} />
      )}
    </Page>
  );
}
