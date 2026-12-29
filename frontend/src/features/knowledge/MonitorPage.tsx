import { ExternalLink, Plus, Radar, RefreshCw } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Callout, EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/field";
import { Page, PageHeader } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { toast } from "@/components/ui/toast";
import { useRegulations } from "@/features/submissions/api";
import type { MonitorRun, RegulationCatalog } from "@/lib/api/types";
import { useAuth } from "@/lib/auth";
import { formatDateTime, formatRelative, plural } from "@/lib/format";

import { useAddWatch, useRunMonitor, useSeedWatches, useWatches } from "./api";

const host = (url: string) => {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
};

function AddWatchDialog({ open, onClose, regulations }: { open: boolean; onClose: () => void; regulations: RegulationCatalog | undefined }) {
  const add = useAddWatch();
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [regulation, setRegulation] = useState("general");
  const [attempted, setAttempted] = useState(false);
  const problems = {
    name: name.trim() ? "" : "Give the page a name.",
    url: /^https?:\/\/\S+$/i.test(url.trim()) ? "" : "Enter a full web address, starting with https://",
  };

  function close() {
    onClose();
    setName("");
    setUrl("");
    setAttempted(false);
    add.reset();
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    setAttempted(true);
    if (problems.name || problems.url) return;
    add.mutate(
      { name: name.trim(), url: url.trim(), regulation },
      {
        onSuccess: () => {
          toast.success("Page added", "It will be checked with the others every day.");
          close();
        },
      },
    );
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => !next && !add.isPending && close()}
      title="Watch another page"
      description="A public page on a regulator's website. It is checked for changes once a day."
      footer={
        <>
          <Button onClick={close} disabled={add.isPending}>
            Cancel
          </Button>
          <Button type="submit" form="add-watch" variant="primary" loading={add.isPending}>
            Add page
          </Button>
        </>
      }
    >
      <form id="add-watch" onSubmit={onSubmit} noValidate className="space-y-5">
        {add.isError && <Callout tone="danger">{add.error.message}</Callout>}
        <Field label="Name" error={attempted ? problems.name || undefined : undefined}>
          <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="CFPB Regulation Z" maxLength={200} />
        </Field>
        <Field label="Web address" error={attempted ? problems.url || undefined : undefined}>
          <Input type="url" value={url} onChange={(event) => setUrl(event.target.value)} placeholder="https://www.consumerfinance.gov/…" />
        </Field>
        <Field label="Regulation it belongs to">
          <Select value={regulation} onChange={(event) => setRegulation(event.target.value)}>
            <option value="general">General (not one regulation)</option>
            {Object.entries(regulations ?? {}).map(([id, item]) => (
              <option key={id} value={id}>
                {item.label}
              </option>
            ))}
          </Select>
        </Field>
      </form>
    </Dialog>
  );
}

function RunResult({ run }: { run: MonitorRun }) {
  const tone = run.errors > 0 ? "warning" : run.changed > 0 ? "info" : "success";
  return (
    <Callout tone={tone} title={`Checked ${plural(run.checked + run.errors, "page")}`}>
      {run.changed > 0
        ? `${plural(run.changed, "page")} changed since the last check. Reviewers have been notified.`
        : "No page has changed since the last check."}
      {run.errors > 0 && ` ${plural(run.errors, "page")} could not be reached; they will be tried again at the next check.`}
    </Callout>
  );
}

export default function MonitorPage() {
  const { isReviewer } = useAuth();
  const regulations = useRegulations();
  const watches = useWatches();
  const run = useRunMonitor();
  const seed = useSeedWatches();
  const [adding, setAdding] = useState(false);
  const rows = watches.data ?? [];

  return (
    <Page>
      <PageHeader
        title="Regulator monitor"
        description="Pages on regulators' websites that are checked for changes once a day. When one changes, reviewers get a notification so the rule can be re-read."
        actions={
          isReviewer &&
          rows.length > 0 && (
            <>
              <Button onClick={() => setAdding(true)}>
                <Plus />
                Add a page
              </Button>
              <Button variant="primary" loading={run.isPending} onClick={() => run.mutate(undefined, { onError: (error) => toast.error("The check could not be run", error.message) })}>
                {!run.isPending && <RefreshCw />}
                {run.isPending ? "Checking…" : "Check now"}
              </Button>
            </>
          )
        }
      />

      <div className="space-y-6">
        {run.isPending && (
          <Callout tone="info" title="Checking every page">
            This takes about a minute, because the pages are read one at a time. Please keep this page open.
          </Callout>
        )}
        {run.data && !run.isPending && <RunResult run={run.data} />}

        <Card>
          {watches.isPending ? (
            <SkeletonRows />
          ) : watches.isError ? (
            <ErrorState what="the watched pages" error={watches.error} onRetry={() => watches.refetch()} />
          ) : rows.length === 0 ? (
            <EmptyState
              icon={Radar}
              title="No pages are being watched"
              description="Start with the standard set: the CFPB, Federal Reserve, FFIEC, FDIC, OCC and PCI pages that cover the regulations ComplyLine checks."
              action={
                isReviewer && (
                  <>
                    <Button variant="primary" loading={seed.isPending} onClick={() => seed.mutate(undefined, { onError: (error) => toast.error("Could not add the standard set", error.message) })}>
                      Add the standard set
                    </Button>
                    <Button onClick={() => setAdding(true)}>Add a page</Button>
                  </>
                )
              }
            />
          ) : (
            <Table>
              <caption className="sr-only">Watched regulator pages</caption>
              <THead>
                <tr>
                  <Th>Page</Th>
                  <Th>Regulation</Th>
                  <Th>Last checked</Th>
                </tr>
              </THead>
              <tbody>
                {rows.map((watch) => (
                  <Tr key={watch.id}>
                    <Td>
                      <p className="font-medium text-ink">{watch.source_name}</p>
                      <a href={watch.source_url} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-1 text-13 text-ink-3 hover:text-brand-600">
                        {host(watch.source_url)}
                        <ExternalLink className="size-3" aria-hidden />
                        <span className="sr-only">(opens in a new tab)</span>
                      </a>
                    </Td>
                    <Td>
                      <Badge>{regulations.data?.[watch.regulation]?.label ?? watch.regulation}</Badge>
                    </Td>
                    <Td className="whitespace-nowrap">
                      {watch.last_checked ? (
                        <time dateTime={watch.last_checked} title={formatDateTime(watch.last_checked)}>
                          {formatRelative(watch.last_checked)}
                        </time>
                      ) : (
                        <span className="text-ink-3">Not checked yet</span>
                      )}
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>
        {rows.length > 0 && (
          <p className="text-13 text-ink-3">
            A change means the page&apos;s text is different from the last check. It can be a new rule or only an edit to the
            page, so a person should read it before acting.
          </p>
        )}
      </div>

      <AddWatchDialog open={adding} onClose={() => setAdding(false)} regulations={regulations.data} />
    </Page>
  );
}
