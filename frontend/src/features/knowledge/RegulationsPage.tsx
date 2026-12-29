import { useState, type FormEvent } from "react";

import { TabIntro } from "@/app/SectionTabs";

import { Button } from "@/components/ui/button";
import { FileDrop } from "@/components/ui/controls";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Callout, EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/field";
import { Section, SectionBody, SectionHeader, textLink } from "@/components/ui/section";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Tab, TabPanel, Tabs, TabsList } from "@/components/ui/tabs";
import { toast } from "@/components/ui/toast";
import { useRegulations } from "@/features/submissions/api";
import type { RegulationCatalog } from "@/lib/api/types";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/cn";
import { plural } from "@/lib/format";

import {
  useAddKnowledgeFile,
  useAddKnowledgeUrl,
  useDeleteKnowledgeSource,
  useKnowledgePresets,
  useKnowledgeSearch,
  useKnowledgeSources,
  useKnowledgeStats,
  useLoadPreset,
} from "./api";

const host = (url: string) => {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
};

function AddSourceDialog({ open, onClose, regulations }: { open: boolean; onClose: () => void; regulations: RegulationCatalog | undefined }) {
  const addFile = useAddKnowledgeFile();
  const addUrl = useAddKnowledgeUrl();
  const [kind, setKind] = useState<"file" | "url">("file");
  const [name, setName] = useState("");
  const [regulation, setRegulation] = useState("general");
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [attempted, setAttempted] = useState(false);
  const pending = addFile.isPending || addUrl.isPending;
  const failure = kind === "file" ? addFile.error : addUrl.error;

  const problems = {
    name: name.trim() ? "" : "Give the source a name.",
    content: kind === "file" ? (file ? "" : "Choose a file.") : /^https?:\/\/\S+$/i.test(url.trim()) ? "" : "Enter a full web address, starting with https://",
  };

  function close() {
    onClose();
    setName("");
    setFile(null);
    setUrl("");
    setAttempted(false);
    addFile.reset();
    addUrl.reset();
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    setAttempted(true);
    if (problems.name || problems.content) return;
    const done = (reply: { chunks_added: number }) => {
      toast.success("Source added", `${plural(reply.chunks_added, "passage")} stored.`);
      close();
    };
    if (kind === "file" && file) {
      const form = new FormData();
      form.append("file", file);
      form.append("source", name.trim());
      form.append("regulation", regulation);
      addFile.mutate(form, { onSuccess: done });
    } else {
      addUrl.mutate({ url: url.trim(), source: name.trim(), regulation }, { onSuccess: done });
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => !next && !pending && close()}
      title="Add a source"
      description="Add a regulation, guidance document or internal policy for the analysis to quote from."
      footer={
        <>
          <Button onClick={close} disabled={pending}>
            Cancel
          </Button>
          <Button type="submit" form="add-source" variant="primary" loading={pending}>
            Add source
          </Button>
        </>
      }
    >
      <form id="add-source" onSubmit={onSubmit} noValidate className="space-y-5">
        {failure && <Callout tone="danger">{failure.message}</Callout>}
        <Tabs value={kind} onValueChange={(value) => setKind(value as "file" | "url")}>
          <TabsList>
            <Tab value="file">Upload a file</Tab>
            <Tab value="url">From a web page</Tab>
          </TabsList>
          <TabPanel value="file">
            <FileDrop file={file} onChange={setFile} accept=".pdf,.docx,.txt,.md" hint="PDF, Word (.docx) or plain text, up to 10 MB" />
            {attempted && kind === "file" && problems.content && (
              <p className="mt-1.5 text-13 text-danger-700" role="alert">
                {problems.content}
              </p>
            )}
          </TabPanel>
          <TabPanel value="url">
            <Field label="Web address" error={attempted && kind === "url" ? problems.content || undefined : undefined} hint="The page is read once, now. It is not re-read later.">
              <Input type="url" value={url} onChange={(event) => setUrl(event.target.value)} placeholder="https://www.consumerfinance.gov/…" />
            </Field>
          </TabPanel>
        </Tabs>
        <Field label="Name" error={attempted ? problems.name || undefined : undefined} hint="How it will be cited in findings.">
          <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="Regulation Z, Subpart B" maxLength={200} />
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

function TestSearch({ regulations }: { regulations: RegulationCatalog | undefined }) {
  const search = useKnowledgeSearch();
  const [query, setQuery] = useState("");
  return (
    <Section>
      <SectionHeader title="Test the library" description="Ask a question to see which passages the analysis would find." />
      <SectionBody>
        <form
          className="flex max-w-2xl flex-wrap gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (query.trim()) search.mutate(query.trim());
          }}
        >
          <Input
            aria-label="Question or phrase"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="What is the maximum late fee?"
            className="min-w-56 flex-1"
          />
          <Button type="submit" loading={search.isPending} disabled={!query.trim()}>
            Search
          </Button>
        </form>
        <div className="mt-4" aria-live="polite">
          {search.isError && <Callout tone="danger">{search.error.message}</Callout>}
          {search.data?.length === 0 && <p className="text-sm text-ink-3">No matching passages. Try other words, or add the source that covers this.</p>}
          {search.data && search.data.length > 0 && (
            <ol className="border-t border-line">
              {search.data.map((hit, index) => (
                <li key={index} className="border-b border-line px-1 py-3">
                  <p className="text-sm font-medium text-ink">
                    {hit.source}
                    <span className="font-normal text-ink-3"> · {regulations?.[hit.regulation]?.label ?? hit.regulation}</span>
                  </p>
                  <p className="mt-1 line-clamp-4 max-w-3xl font-serif text-base text-ink-2">{hit.text}</p>
                </li>
              ))}
            </ol>
          )}
        </div>
      </SectionBody>
    </Section>
  );
}

export default function RegulationsPage() {
  const { isReviewer } = useAuth();
  const regulations = useRegulations();
  const stats = useKnowledgeStats();
  const sources = useKnowledgeSources();
  const presets = useKnowledgePresets();
  const loadPreset = useLoadPreset();
  const remove = useDeleteKnowledgeSource();
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<string | null>(null);
  const [loading, setLoading] = useState<string | null>(null);

  const loaded = new Set(sources.data ?? []);
  const presetNames = new Set((presets.data ?? []).map((preset) => preset.name));
  const missing = (presets.data ?? []).filter((preset) => !loaded.has(preset.name));

  function load(name: string) {
    setLoading(name);
    loadPreset.mutate(name, {
      onSuccess: (reply) => toast.success(`${name} loaded`, `${plural(reply.chunks_added, "passage")} stored.`),
      onError: (error) => toast.error(`Could not load ${name}`, error.message),
      onSettled: () => setLoading(null),
    });
  }

  const total = presets.data?.length ?? 0;

  return (
    <>
      <TabIntro
        actions={
          isReviewer && (
            <Button variant="primary" onClick={() => setAdding(true)}>
              Add a source
            </Button>
          )
        }
      >
        The regulatory texts the analysis quotes from. The more complete this is, the more precisely a finding can cite its
        rule.
        {sources.isSuccess && stats.isSuccess && presets.isSuccess && stats.data.total_chunks > 0 && (
          <>
            {" "}
            It holds {plural(sources.data.length, "source")} in {plural(stats.data.total_chunks, "passage")}; {total - missing.length} of the{" "}
            {total} official sources are loaded.
          </>
        )}
      </TabIntro>

      <div className="space-y-10">
        {stats.isSuccess && stats.data.total_chunks === 0 && (
          <Callout tone="warning" title="The library is empty">
            The analysis still runs, but it cannot quote the regulations. {isReviewer ? "Load the official sources below to fix that." : "Ask a reviewer to load the official sources."}
          </Callout>
        )}

        <Section>
          <SectionHeader title="Official sources" description="Regulator pages that can be loaded with one click. The text is copied as it is; no AI is involved." />
          {presets.isPending || sources.isPending ? (
            <SkeletonRows rows={4} />
          ) : presets.isError ? (
            <ErrorState what="the official sources" error={presets.error} onRetry={() => presets.refetch()} />
          ) : (
            <ul className="mt-2 border-t border-line">
              {presets.data.map((preset) => (
                <li key={preset.name} className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-line px-1 py-3">
                  <div className="min-w-0 flex-1 basis-64">
                    <p className="text-sm font-medium text-ink">{preset.name}</p>
                    <p className="text-13 text-ink-3">
                      {regulations.data?.[preset.regulation]?.label ?? preset.regulation} ·{" "}
                      <a href={preset.url} target="_blank" rel="noreferrer noopener" className="rounded-sm underline decoration-line-strong underline-offset-4 hover:text-ink">
                        {host(preset.url)}
                        <span className="sr-only"> (opens in a new tab)</span>
                      </a>
                    </p>
                  </div>
                  {loaded.has(preset.name) ? (
                    <span className="flex items-center gap-4">
                      <span className="text-sm font-medium text-success-700">Loaded</span>
                      {isReviewer && (
                        // Fetches the page again and replaces the stored copy, for when the regulator changes it.
                        <Button variant="link" size="sm" aria-label={`Reload ${preset.name}`} onClick={() => load(preset.name)} loading={loading === preset.name} disabled={loading !== null && loading !== preset.name}>
                          Reload
                        </Button>
                      )}
                    </span>
                  ) : isReviewer ? (
                    <Button size="sm" onClick={() => load(preset.name)} loading={loading === preset.name} disabled={loading !== null && loading !== preset.name}>
                      Load
                    </Button>
                  ) : (
                    <span className="text-sm text-ink-3">Not loaded</span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Section>

        <Section>
          <SectionHeader title="Everything in the library" description="Official sources plus anything your organisation has added." />
          {sources.isPending ? (
            <SkeletonRows rows={3} />
          ) : sources.isError ? (
            <ErrorState what="the library" error={sources.error} onRetry={() => sources.refetch()} />
          ) : sources.data.length === 0 ? (
            <EmptyState title="Nothing in the library yet" description="Load an official source above, or add your own." />
          ) : (
            <Table>
              <caption className="sr-only">Sources in the library</caption>
              <THead>
                <tr>
                  <Th>Source</Th>
                  <Th>Kind</Th>
                  {isReviewer && (
                    <Th className="w-20">
                      <span className="sr-only">Remove</span>
                    </Th>
                  )}
                </tr>
              </THead>
              <tbody>
                {sources.data.map((name) => (
                  <Tr key={name}>
                    <Td className="font-medium text-ink">{name}</Td>
                    <Td>{presetNames.has(name) ? "Official source" : "Added by your organisation"}</Td>
                    {isReviewer && (
                      <Td className="text-right">
                        <button type="button" className={cn(textLink, "text-13 text-danger-700 decoration-danger-200 hover:decoration-danger-700")} aria-label={`Remove ${name}`} onClick={() => setRemoving(name)}>
                          Remove
                        </button>
                      </Td>
                    )}
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}
        </Section>

        <TestSearch regulations={regulations.data} />
      </div>

      <AddSourceDialog open={adding} onClose={() => setAdding(false)} regulations={regulations.data} />
      <ConfirmDialog
        open={removing !== null}
        onOpenChange={(open) => !open && setRemoving(null)}
        title="Remove this source?"
        description={
          <>
            <span className="font-medium text-ink">{removing}</span> will be removed from the library. Later analyses will no
            longer quote from it. Past findings are not changed.
          </>
        }
        confirmLabel="Remove source"
        destructive
        loading={remove.isPending}
        onConfirm={() => {
          if (!removing) return;
          remove.mutate(removing, {
            onSuccess: () => {
              toast.success("Source removed");
              setRemoving(null);
            },
            onError: (error) => toast.error("Could not remove the source", error.message),
          });
        }}
      />
    </>
  );
}
