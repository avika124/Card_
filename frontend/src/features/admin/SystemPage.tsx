import { CalendarClock, CircleCheck } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Callout, EmptyState, ErrorState, PageLoading } from "@/components/ui/feedback";
import { StatTile } from "@/components/ui/figures";
import { Page, PageHeader } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { formatDateTime, formatRelative, humanize } from "@/lib/format";

import { useOperations } from "./api";

const JOBS: Record<string, string> = {
  "compliance.analyze_submission": "Document analysis",
  "market.refresh": "Competitor pricing refresh",
  "regulations.check_all": "Regulator page check",
};
const SCHEDULES: Record<string, string> = {
  "market-pricing-daily": "Competitor pricing",
  "regulations-daily": "Regulator monitor",
};
const jobLabel = (kind: string) => JOBS[kind] ?? humanize(kind.replace(/\./g, " "));

/** A worker that has not reported for this long is treated as stopped. */
const STALE_MS = 2 * 60 * 1000;

export default function SystemPage() {
  const operations = useOperations();

  if (operations.isPending) return <PageLoading />;
  if (operations.isError) return <ErrorState what="the system status" error={operations.error} onRetry={() => operations.refetch()} className="py-24" />;

  const { workers, queue, schedules, failed_jobs: failed } = operations.data;
  const alive = workers.filter((worker) => Date.now() - new Date(worker.last_seen_at).getTime() < STALE_MS);
  const dedicated = alive.some((worker) => worker.kind !== "embedded");

  return (
    <Page>
      <PageHeader title="System status" description="The background work behind analyses and the daily updates. This page refreshes every ten seconds." />
      <div className="space-y-6">
        {alive.length === 0 ? (
          <Callout tone="danger" title="No background worker is running">
            Submitted documents will wait in the queue and the daily updates will not run until a worker starts. Restart
            the service, or check the worker in your hosting dashboard.
          </Callout>
        ) : (
          <Callout tone="success" title="Background work is running">
            {dedicated
              ? "A dedicated worker is handling analyses and the daily updates."
              : "Analyses and the daily updates are running inside the web service. A separate worker is recommended for heavier use."}
          </Callout>
        )}

        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <StatTile label="Workers running" value={alive.length} note={alive[0] ? `Last heard from ${formatRelative(alive[0].last_seen_at)}` : undefined} />
          <StatTile label="Jobs waiting" value={queue.queued ?? 0} />
          <StatTile label="Jobs running now" value={queue.running ?? 0} />
          <StatTile label="Failed jobs" value={failed.length} note={failed.length ? "Listed below" : "None"} />
        </div>

        <Card>
          <CardHeader title="Daily updates" description="Times are shown in your local time." />
          {schedules.length === 0 ? (
            <EmptyState icon={CalendarClock} title="No daily updates are set up" />
          ) : (
            <div className="border-t border-line">
              <Table>
                <caption className="sr-only">Scheduled daily updates</caption>
                <THead>
                  <tr>
                    <Th>Update</Th>
                    <Th>Next run</Th>
                    <Th>Last run</Th>
                    <Th>State</Th>
                  </tr>
                </THead>
                <tbody>
                  {schedules.map((schedule) => (
                    <Tr key={schedule.name}>
                      <Td className="font-medium text-ink">{SCHEDULES[schedule.name] ?? humanize(schedule.name)}</Td>
                      <Td className="whitespace-nowrap">{formatDateTime(schedule.next_run_at)}</Td>
                      <Td className="whitespace-nowrap">{schedule.last_run_at ? formatDateTime(schedule.last_run_at) : <span className="text-ink-3">Not yet</span>}</Td>
                      <Td>{schedule.enabled ? <Badge tone="success">On</Badge> : <Badge>Off</Badge>}</Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            </div>
          )}
        </Card>

        <Card>
          <CardHeader title="Failed jobs" description="Work that was retried and then given up on. The person who started it has already been told." />
          {failed.length === 0 ? (
            <CardBody>
              <p className="inline-flex items-center gap-2 text-sm text-ink-2">
                <CircleCheck className="size-4 text-success-500" aria-hidden />
                Nothing has failed.
              </p>
            </CardBody>
          ) : (
            <div className="border-t border-line">
              <Table>
                <caption className="sr-only">Failed background jobs</caption>
                <THead>
                  <tr>
                    <Th>Job</Th>
                    <Th>Failed</Th>
                    <Th>Attempts</Th>
                    <Th>Reason</Th>
                  </tr>
                </THead>
                <tbody>
                  {failed.map((job) => (
                    <Tr key={job.id}>
                      <Td className="font-medium whitespace-nowrap text-ink">{jobLabel(job.kind)}</Td>
                      <Td className="whitespace-nowrap">{formatDateTime(job.finished_at ?? job.created_at)}</Td>
                      <Td className="tabular">{job.attempts}</Td>
                      <Td className="min-w-48">{job.last_error || <span className="text-ink-3">Not shown (shared job)</span>}</Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            </div>
          )}
        </Card>
      </div>
    </Page>
  );
}
