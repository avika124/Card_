import { EmptyState, ErrorState, PageLoading } from "@/components/ui/feedback";
import { Section, SectionHeader } from "@/components/ui/section";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { formatDateTime, formatRelative, humanize, plural } from "@/lib/format";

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
  if (operations.isError) return <ErrorState what="the system status" error={operations.error} onRetry={() => operations.refetch()} />;

  const { workers, queue, schedules, failed_jobs: failed } = operations.data;
  const alive = workers.filter((worker) => Date.now() - new Date(worker.last_seen_at).getTime() < STALE_MS);
  const dedicated = alive.some((worker) => worker.kind !== "embedded");

  return (
    <div className="space-y-10">
      <div>
        <h2 className={alive.length === 0 ? "font-serif text-xl font-semibold text-danger-700" : "font-serif text-xl font-semibold text-ink"}>
          {alive.length === 0 ? "No background worker is running" : "Background work is running"}
        </h2>
        <p className="mt-2 max-w-3xl text-sm text-ink-2">
          {alive.length === 0
            ? "Submitted documents will wait in the queue and the daily updates will not run until a worker starts. Restart the service, or check the worker in your hosting dashboard."
            : dedicated
              ? "A dedicated worker is handling analyses and the daily updates."
              : "Analyses and the daily updates are running inside the web service. A separate worker is recommended for heavier use."}{" "}
          {alive[0] && `It was last heard from ${formatRelative(alive[0].last_seen_at)}. `}
          {plural(queue.queued ?? 0, "job is", "jobs are")} waiting, {queue.running ?? 0} running now, and{" "}
          {failed.length === 0 ? "none has failed" : `${plural(failed.length, "has", "have")} failed`}. This page refreshes
          every ten seconds.
        </p>
      </div>

      <Section>
        <SectionHeader title="Daily updates" description="Times are shown in your local time." />
        {schedules.length === 0 ? (
          <EmptyState title="No daily updates are set up" />
        ) : (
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
                  <Td>{schedule.enabled ? "On" : <span className="font-medium text-warning-700">Off</span>}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>

      <Section>
        <SectionHeader title="Failed jobs" description="Work that was retried and then given up on. The person who started it has already been told." />
        {failed.length === 0 ? (
          <p className="pt-4 text-sm text-ink-2">Nothing has failed.</p>
        ) : (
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
        )}
      </Section>
    </div>
  );
}
