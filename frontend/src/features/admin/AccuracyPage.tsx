import { useState } from "react";
import { Link } from "react-router-dom";

import { TabIntro } from "@/app/SectionTabs";
import { SeverityText } from "@/components/status";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Callout, EmptyState, ErrorState, PageLoading } from "@/components/ui/feedback";
import { Section, SectionBody, SectionHeader, textLink } from "@/components/ui/section";
import { Spinner } from "@/components/ui/spinner";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { toast } from "@/components/ui/toast";
import type { AccuracyFinding, AccuracyOverview, AccuracyResult, AccuracyRun, AccuracySummary } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDateTime, plural } from "@/lib/format";

import { useAccuracy, useStartAccuracyRun } from "./api";

/** "21 of 22" with the share, for the figures at the top. */
function share(part: number, whole: number): string {
  return whole === 0 ? "—" : `${part} of ${whole}`;
}

function headline(summary: AccuracySummary): string {
  const found = `${summary.caught} of ${summary.planted} planted problems were found`;
  const clean =
    summary.false_alarms === 0
      ? `nothing serious was raised on the ${summary.controls} clean documents`
      : `${plural(summary.false_alarms, "false alarm was", "false alarms were")} raised on ${summary.controls} clean documents`;
  return `${found}, and ${clean}.`;
}

function Figure({ label, value, note, tone }: { label: string; value: string; note?: string; tone?: "danger" | "success" }) {
  return (
    <div className="border-r border-b border-line px-3 py-2">
      <dt className="text-xs text-ink-3">{label}</dt>
      <dd className={cn("tabular mt-0.5 text-xl font-semibold", tone === "danger" ? "text-danger-700" : tone === "success" ? "text-success-700" : "text-ink")}>
        {value}
      </dd>
      {note && <dd className="mt-0.5 text-2xs text-ink-3">{note}</dd>}
    </div>
  );
}

function FindingLine({ finding }: { finding: AccuracyFinding }) {
  return (
    <span>
      <SeverityText severity={finding.severity} /> · {finding.regulation}: <span className="text-ink">{finding.issue}</span>
      {finding.excerpt && <span className="font-serif text-ink-2"> “{finding.excerpt}”</span>}
    </span>
  );
}

function Problems({ results }: { results: AccuracyResult[] }) {
  // Missed first: they are what a reader came for.
  const rows = results
    .flatMap((result) => result.problems.map((problem) => ({ result, problem })))
    .sort((a, b) => Number(a.problem.caught) - Number(b.problem.caught));
  return (
    <Table>
      <caption className="sr-only">Each planted problem and whether the analysis found it</caption>
      <THead>
        <tr>
          <Th className="w-24 @3xl:w-36">Result</Th>
          <Th>Planted problem</Th>
          <Th className="hidden w-[24%] @3xl:table-cell">Document</Th>
          <Th className="hidden w-56 @3xl:table-cell">Rule</Th>
        </tr>
      </THead>
      <tbody>
        {rows.map(({ result, problem }) => (
          <Tr key={problem.key}>
            <Td className="align-top whitespace-nowrap">
              {problem.caught ? (
                <span className="font-semibold text-success-700">Found</span>
              ) : (
                <span className="font-semibold text-danger-700">Missed</span>
              )}
              {problem.caught && problem.severity && (
                <span className="block text-xs text-ink-3">
                  rated <SeverityText severity={problem.severity} />
                </span>
              )}
            </Td>
            <Td className="align-top">
              <span className="text-ink">{problem.what}</span>
              {/* On a narrow screen the document and rule columns fold in here. */}
              <span className="mt-0.5 block text-xs text-ink-3 @3xl:hidden">
                {result.title} · <span className="font-mono">{problem.citation}</span>
              </span>
              {problem.caught && problem.filed_as_expected === false && problem.finding && (
                <span className="mt-0.5 block text-xs text-ink-3">
                  Filed under {problem.finding.regulation}, not {problem.regulation}.
                </span>
              )}
              {problem.caught && problem.finding && (
                <span className="mt-0.5 block text-xs text-ink-3">The analysis said: {problem.finding.issue}</span>
              )}
            </Td>
            <Td className="hidden align-top text-ink-2 @3xl:table-cell">{result.title}</Td>
            <Td className="hidden align-top font-mono text-xs text-ink-2 @3xl:table-cell">{problem.citation}</Td>
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}

function Latest({ run, overview }: { run: AccuracyRun; overview: AccuracyOverview }) {
  const summary = run.summary;
  if (!summary) return null;
  const failed = run.results.filter((result) => result.status === "error");
  const alarms = run.results.filter((result) => result.false_alarms.length > 0);
  const unjudged = run.results.filter((result) => result.not_judged.length > 0);
  const older = run.set_version !== overview.set.version;

  return (
    <>
      <div>
        <h2 className="text-lg font-semibold text-ink">{headline(summary).replace(/^./, (first) => first.toUpperCase())}</h2>
        <p className="mt-1 text-xs text-ink-3">
          Checked {formatDateTime(run.started_at)}
          {run.started_by_name && ` by ${run.started_by_name}`} · model <span className="font-mono">{run.model}</span> · regulation library{" "}
          {run.library_loaded ? "loaded" : "empty"} · test set <span className="font-mono">{run.set_version}</span>
        </p>
      </div>

      {older && (
        <Callout tone="warning" title="The test documents have changed since this run">
          This result is for set {run.set_version}; the current set is {overview.set.version}. Run the check again before comparing.
        </Callout>
      )}
      {failed.length > 0 && (
        <Callout tone="danger" title={`${plural(failed.length, "document")} could not be analysed`}>
          {failed.map((result) => result.title).join("; ")}. They are left out of the figures below. Run the check again.
        </Callout>
      )}

      <dl className="grid grid-cols-2 border-t border-l border-line lg:grid-cols-4">
        <Figure
          label="Planted problems found"
          value={share(summary.caught, summary.planted)}
          tone={summary.missed > 0 ? "danger" : "success"}
          note={summary.missed > 0 ? `${summary.missed} missed` : "None missed"}
        />
        <Figure
          label="Found and rated high or medium"
          value={share(summary.caught_as_serious, summary.caught)}
          note="Of the problems that were found"
        />
        <Figure
          label="Clean documents with nothing serious raised"
          value={share(summary.controls_clean, summary.controls)}
          tone={summary.false_alarms > 0 ? "danger" : "success"}
          note={summary.false_alarms > 0 ? plural(summary.false_alarms, "false alarm") : "No false alarms"}
        />
        <Figure label="Other findings, not judged" value={String(summary.not_judged)} note="Raised, but not in the answers" />
      </dl>

      <Section>
        <SectionHeader
          title="Planted problems"
          description="A problem counts as found when a finding quotes the passage, or describes what is missing under the expected regulation. Fixed rules decide this; no AI marks the AI."
        />
        <SectionBody className="pt-2">
          <Problems results={run.results} />
        </SectionBody>
      </Section>

      <Section>
        <SectionHeader
          title="False alarms"
          description="High or medium findings on the documents written to contain no problems."
        />
        <SectionBody>
          {alarms.length === 0 ? (
            <p className="text-sm text-ink-2">None. Nothing serious was raised on a clean document.</p>
          ) : (
            <ul className="space-y-3 text-sm text-ink-2">
              {alarms.map((result) => (
                <li key={result.key}>
                  <p className="font-semibold text-ink">{result.title}</p>
                  <ul className="mt-1 space-y-1">
                    {result.false_alarms.map((finding, index) => (
                      <li key={index}>
                        <FindingLine finding={finding} />
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          )}
        </SectionBody>
      </Section>

      {unjudged.length > 0 && (
        <Section>
          <SectionHeader
            title="Other findings, not judged"
            description="Raised on a document with planted problems, but not one of them. They may be right. Read them: a good one belongs in the answers, a bad one is a false alarm."
          />
          <SectionBody>
            <ul className="space-y-3 text-sm text-ink-2">
              {unjudged.map((result) => (
                <li key={result.key}>
                  <p className="font-semibold text-ink">{result.title}</p>
                  <ul className="mt-1 space-y-1">
                    {result.not_judged.map((finding, index) => (
                      <li key={index}>
                        <FindingLine finding={finding} />
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          </SectionBody>
        </Section>
      )}
    </>
  );
}

function History({ overview }: { overview: AccuracyOverview }) {
  const finished = overview.history.filter((run) => run.status !== "running");
  if (finished.length < 2) return null;
  return (
    <Section>
      <SectionHeader title="Earlier runs" description="Compare runs only when the test set is the same. A change of model or of the regulation library can move the result." />
      <SectionBody className="pt-2">
        <Table>
          <caption className="sr-only">Earlier runs of the accuracy check</caption>
          <THead>
            <tr>
              <Th>When</Th>
              <Th>By</Th>
              <Th>Problems found</Th>
              <Th>False alarms</Th>
              <Th>Model</Th>
              <Th>Library</Th>
              <Th>Set</Th>
            </tr>
          </THead>
          <tbody>
            {finished.map((run) => (
              <Tr key={run.id}>
                <Td className="whitespace-nowrap">{formatDateTime(run.started_at)}</Td>
                <Td>{run.started_by_name ?? "—"}</Td>
                {run.summary ? (
                  <>
                    <Td className="tabular">{share(run.summary.caught, run.summary.planted)}</Td>
                    <Td className="tabular">{run.summary.false_alarms}</Td>
                  </>
                ) : (
                  <Td colSpan={2} className="text-danger-700">
                    Did not finish{run.error && `: ${run.error}`}
                  </Td>
                )}
                <Td className="font-mono text-xs">{run.model}</Td>
                <Td>{run.library_loaded ? "Loaded" : "Empty"}</Td>
                <Td className="font-mono text-xs">{run.set_version}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      </SectionBody>
    </Section>
  );
}

function TestSet({ overview }: { overview: AccuracyOverview }) {
  return (
    <Section>
      <SectionHeader
        title="The test documents"
        description={`Set ${overview.set.version}: ${overview.set.documents} short documents written for this check. ${overview.set.planted} problems are planted in ${overview.set.documents - overview.set.controls} of them; ${overview.set.controls} are written to be clean. Every name in them is invented.`}
      />
      <SectionBody className="pt-1">
        <ul className="divide-y divide-line border-b border-line">
          {overview.set.cases.map((item) => (
            <li key={item.key}>
              <details className="group">
                <summary className="flex cursor-pointer items-baseline justify-between gap-4 px-3 py-2 text-sm hover:bg-sunken">
                  <span className="font-medium text-ink">{item.title}</span>
                  <span className="shrink-0 text-xs text-ink-3">
                    {item.control ? "Clean" : plural(item.planted.length, "planted problem")}
                  </span>
                </summary>
                <div className="grid gap-4 px-3 pt-1 pb-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
                  <p className="border border-line bg-surface px-4 py-3 font-serif text-sm leading-relaxed whitespace-pre-wrap text-ink">{item.text}</p>
                  <div className="text-sm text-ink-2">
                    {item.control ? (
                      <p>Written to contain no problems. A high or medium finding here counts as a false alarm.</p>
                    ) : (
                      <ol className="list-decimal space-y-2 pl-5">
                        {item.planted.map((problem) => (
                          <li key={problem.key}>
                            <span className="text-ink">{problem.what}</span>
                            <span className="mt-0.5 block text-xs text-ink-3">
                              {problem.regulation} · <span className="font-mono">{problem.citation}</span>
                            </span>
                          </li>
                        ))}
                      </ol>
                    )}
                  </div>
                </div>
              </details>
            </li>
          ))}
        </ul>
      </SectionBody>
    </Section>
  );
}

export default function AccuracyPage() {
  const accuracy = useAccuracy();
  const start = useStartAccuracyRun();
  const [asking, setAsking] = useState(false);

  if (accuracy.isPending) return <PageLoading />;
  if (accuracy.isError) return <ErrorState what="the accuracy check" error={accuracy.error} onRetry={() => accuracy.refetch()} />;

  const overview = accuracy.data;
  const { running, latest } = overview;
  const lastFailed = !running && overview.history[0]?.status === "failed" ? overview.history[0] : null;

  const run = () =>
    start.mutate(undefined, {
      onSuccess: () => toast.success("Accuracy check started", "It takes five to ten minutes. You can leave this page."),
      onError: (error) => toast.error("The check could not be started", error.message),
      onSettled: () => setAsking(false),
    });

  return (
    <div className="space-y-6">
      <TabIntro
        actions={
          <Button variant="primary" onClick={() => setAsking(true)} disabled={Boolean(running)} loading={start.isPending}>
            {latest ? "Run the check again" : "Run the check"}
          </Button>
        }
      >
        How well the analysis does on documents whose problems are known in advance. It runs {overview.set.documents} test documents through
        the same analysis as a submitted document and counts what was found, what was missed and what was raised wrongly.
      </TabIntro>

      {running && (
        <Callout tone="info" title="The check is running">
          <span className="inline-flex items-center gap-2" role="status">
            <Spinner className="size-4" />
            {running.documents_done} of {overview.set.documents} documents analysed. This page updates by itself.
          </span>
        </Callout>
      )}
      {lastFailed && (
        <Callout tone="danger" title="The last check did not finish">
          {lastFailed.error || "The analysis could not be completed."} Nothing was scored. Run it again.
        </Callout>
      )}
      {!overview.library_loaded && (
        <Callout tone="warning" title="The regulation library is empty">
          The check will run without the regulations' text, as a submitted document would right now.{" "}
          <Link to="/library/regulations" className={textLink}>
            Load the regulations
          </Link>{" "}
          first for a result that reflects normal use.
        </Callout>
      )}

      {latest ? (
        <Latest run={latest} overview={overview} />
      ) : (
        !running && (
          <EmptyState
            title="The check has not been run yet"
            description={`It analyses ${overview.set.documents} short test documents with the AI, about the same use as ${overview.set.documents} submissions, and takes five to ten minutes.`}
            action={
              <Button variant="primary" onClick={() => setAsking(true)}>
                Run the check
              </Button>
            }
          />
        )
      )}

      <Callout tone="warning" title="What this result does and does not tell you">
        {overview.limits}
      </Callout>

      <History overview={overview} />
      <TestSet overview={overview} />

      <ConfirmDialog
        open={asking}
        onOpenChange={setAsking}
        title="Run the accuracy check?"
        description={`${overview.set.documents} short test documents are analysed by the AI (model ${overview.model}), about the same use as ${overview.set.documents} submissions. It takes five to ten minutes and the result is kept with the date and the model.`}
        confirmLabel="Run the check"
        loading={start.isPending}
        onConfirm={run}
      />
    </div>
  );
}
