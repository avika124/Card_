import { Send } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { FileDrop, Switch } from "@/components/ui/controls";
import { Callout, ErrorState, PageLoading } from "@/components/ui/feedback";
import { Checkbox, Field, Input, Select, Textarea } from "@/components/ui/field";
import { Page, PageHeader } from "@/components/ui/layout";
import { Tab, TabPanel, Tabs, TabsList } from "@/components/ui/tabs";
import { toast } from "@/components/ui/toast";
import { useMemoryStats } from "@/features/knowledge/api";
import type { Priority } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { CHANNEL_LABEL, CHANNELS, formatNumber, PRIORITY_LABEL } from "@/lib/format";

import { useDocTypes, useRegulations, useSubmitDocument } from "./api";

const MAX_CHARACTERS = 400_000;
const STEPS = [
  "The document is checked against each regulation you select.",
  "Every finding cites the rule and quotes the wording it concerns.",
  "A reviewer in Compliance or Legal makes the decision.",
];

export default function SubmitPage() {
  const navigate = useNavigate();
  const regulations = useRegulations();
  const docTypes = useDocTypes();
  const memory = useMemoryStats();
  const submit = useSubmitDocument();

  const [title, setTitle] = useState("");
  const [product, setProduct] = useState("");
  const [docType, setDocType] = useState("marketing");
  const [channel, setChannel] = useState<string>("email");
  const [priority, setPriority] = useState<Priority>("normal");
  const [source, setSource] = useState<"text" | "file">("text");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [selected, setSelected] = useState<Set<string> | null>(null);
  const [compare, setCompare] = useState(false);
  const [attempted, setAttempted] = useState(false);

  // Every regulation is selected to begin with.
  const ids = regulations.data ? Object.keys(regulations.data) : [];
  useEffect(() => {
    if (regulations.data && selected === null) setSelected(new Set(Object.keys(regulations.data)));
  }, [regulations.data, selected]);
  const chosen = selected ?? new Set<string>();

  if (regulations.isPending || docTypes.isPending) return <PageLoading />;
  if (regulations.isError || docTypes.isError) {
    return (
      <ErrorState
        what="the submission form"
        error={regulations.error ?? docTypes.error}
        onRetry={() => {
          void regulations.refetch();
          void docTypes.refetch();
        }}
        className="py-24"
      />
    );
  }

  const problems = {
    title: !title.trim() ? "Give the document a title." : title.length > 300 ? "Keep the title under 300 characters." : "",
    content:
      source === "text"
        ? !text.trim()
          ? "Paste the text of the document."
          : text.length > MAX_CHARACTERS
            ? `The text is too long (${formatNumber(MAX_CHARACTERS)} characters at most).`
            : ""
        : !file
          ? "Choose a file to upload."
          : "",
    regulations: chosen.size === 0 ? "Select at least one regulation." : "",
  };
  const show = (problem: string) => (attempted && problem ? problem : undefined);
  const memoryEmpty = memory.isSuccess && memory.data.total === 0;

  function toggle(id: string, on: boolean) {
    const next = new Set(chosen);
    if (on) next.add(id);
    else next.delete(id);
    setSelected(next);
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    setAttempted(true);
    if (problems.title || problems.content || problems.regulations) return;
    const form = new FormData();
    form.append("title", title.trim());
    form.append("doc_type", docType);
    form.append("product", product.trim() || "general");
    form.append("channel", channel);
    form.append("priority", priority);
    form.append("regulations", ids.filter((id) => chosen.has(id)).join(","));
    form.append("run_conflict", String(compare));
    if (source === "text") form.append("text", text);
    else if (file) form.append("file", file);
    submit.mutate(form, {
      onSuccess: ({ id }) => {
        toast.success("Document submitted", "The analysis has started.");
        navigate(`/submissions/${id}`);
      },
    });
  }

  return (
    <Page>
      <PageHeader
        title="Submit a document"
        description="Have marketing copy, a disclosure, a script or a policy checked before it goes out."
      />
      <form onSubmit={onSubmit} noValidate className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="space-y-6">
          <Card>
            <CardHeader title="About the document" />
            <CardBody className="grid gap-5 sm:grid-cols-2">
              <Field label="Title" error={show(problems.title)} className="sm:col-span-2">
                <Input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Q2 Freedom Unlimited email campaign" />
              </Field>
              <Field label="Product" optional>
                <Input value={product} onChange={(event) => setProduct(event.target.value)} placeholder="Freedom Unlimited" maxLength={200} />
              </Field>
              <Field label="Document type">
                <Select value={docType} onChange={(event) => setDocType(event.target.value)}>
                  {Object.entries(docTypes.data).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Channel" hint="Where customers will see or hear it.">
                <Select value={channel} onChange={(event) => setChannel(event.target.value)}>
                  {CHANNELS.map((value) => (
                    <option key={value} value={value}>
                      {CHANNEL_LABEL[value]}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Priority" hint="Urgent and high-priority documents go to the top of the review queue.">
                <Select value={priority} onChange={(event) => setPriority(event.target.value as Priority)}>
                  {(Object.keys(PRIORITY_LABEL) as Priority[]).map((value) => (
                    <option key={value} value={value}>
                      {PRIORITY_LABEL[value]}
                    </option>
                  ))}
                </Select>
              </Field>
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="Content" description="Paste the wording, or upload the file." />
            <CardBody>
              <Tabs value={source} onValueChange={(value) => setSource(value as "text" | "file")}>
                <TabsList>
                  <Tab value="text">Paste text</Tab>
                  <Tab value="file">Upload a file</Tab>
                </TabsList>
                <TabPanel value="text">
                  <Field
                    label="Document text"
                    error={show(source === "text" ? problems.content : "")}
                    hint={text ? `${formatNumber(text.length)} characters` : undefined}
                  >
                    <Textarea
                      rows={12}
                      value={text}
                      onChange={(event) => setText(event.target.value)}
                      placeholder="Paste the marketing copy, agreement, policy or script here."
                    />
                  </Field>
                </TabPanel>
                <TabPanel value="file">
                  <FileDrop file={file} onChange={setFile} accept=".pdf,.docx,.txt" hint="PDF, Word (.docx) or plain text, up to 10 MB" />
                  {show(source === "file" ? problems.content : "") && (
                    <p className="mt-1.5 text-13 text-danger-700" role="alert">
                      {problems.content}
                    </p>
                  )}
                </TabPanel>
              </Tabs>
            </CardBody>
          </Card>

          <Card>
            <CardHeader
              title="Regulations to check against"
              description={`${chosen.size} of ${ids.length} selected. Fewer regulations give a faster, more focused result.`}
              actions={
                <>
                  <Button size="sm" variant="ghost" onClick={() => setSelected(new Set(ids))} disabled={chosen.size === ids.length}>
                    Select all
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())} disabled={chosen.size === 0}>
                    Clear
                  </Button>
                </>
              }
            />
            <CardBody>
              <fieldset>
                <legend className="sr-only">Regulations</legend>
                <div className="grid gap-2 sm:grid-cols-2">
                  {Object.entries(regulations.data).map(([id, regulation]) => (
                    <label
                      key={id}
                      className={cn(
                        "flex cursor-pointer items-start gap-3 rounded-md border px-3 py-2.5 transition-colors",
                        chosen.has(id) ? "border-brand-200 bg-brand-50" : "border-line hover:bg-neutral-50",
                      )}
                    >
                      <Checkbox className="mt-0.5" checked={chosen.has(id)} onChange={(event) => toggle(id, event.target.checked)} />
                      <span className="min-w-0">
                        <span className="block text-sm font-medium text-ink">{regulation.label}</span>
                        <span className="block text-13 text-ink-3">{regulation.description}</span>
                      </span>
                    </label>
                  ))}
                </div>
                {show(problems.regulations) && (
                  <p className="mt-2 text-13 text-danger-700" role="alert">
                    {problems.regulations}
                  </p>
                )}
              </fieldset>
              <div className="mt-5 border-t border-line pt-5">
                <Switch
                  checked={compare}
                  onCheckedChange={setCompare}
                  label="Also compare with earlier company communications"
                  description="Flags statements that contradict documents stored in Company memory. Adds about a minute."
                />
                {compare && memoryEmpty && (
                  <Callout tone="warning" className="mt-3" title="Company memory is empty">
                    There is nothing to compare against yet.{" "}
                    <Link to="/knowledge/company-memory" className="font-medium text-brand-600 hover:underline">
                      Add earlier documents
                    </Link>{" "}
                    first, or leave this off.
                  </Callout>
                )}
              </div>
            </CardBody>
          </Card>

          {submit.isError && (
            <Callout tone="danger" title="The document could not be submitted">
              {submit.error.message}
            </Callout>
          )}
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <Button type="submit" variant="primary" size="lg" loading={submit.isPending}>
              {!submit.isPending && <Send />}
              Submit for analysis
            </Button>
            <p className="text-13 text-ink-3">Usually takes one to two minutes. You can leave the page while it runs.</p>
          </div>
        </div>

        <aside className="xl:sticky xl:top-20">
          <Card>
            <CardHeader title="What happens next" />
            <CardBody>
              <ol className="space-y-4">
                {STEPS.map((step, index) => (
                  <li key={step} className="flex gap-3 text-sm text-ink-2">
                    <span className="tabular flex size-6 shrink-0 items-center justify-center rounded-full bg-brand-50 text-xs font-semibold text-brand-700">
                      {index + 1}
                    </span>
                    {step}
                  </li>
                ))}
              </ol>
              <p className="mt-5 border-t border-line pt-4 text-13 text-ink-3">
                The analysis supports a reviewer&apos;s judgement. It does not replace it, and it is not legal advice.
              </p>
            </CardBody>
          </Card>
        </aside>
      </form>
    </Page>
  );
}
