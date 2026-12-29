import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { FileDrop, Switch } from "@/components/ui/controls";
import { Callout, ErrorState, PageLoading } from "@/components/ui/feedback";
import { Checkbox, Field, Input, Select, Textarea } from "@/components/ui/field";
import { Page, PageHeader } from "@/components/ui/layout";
import { textLink } from "@/components/ui/section";
import { Tab, TabPanel, Tabs, TabsList } from "@/components/ui/tabs";
import { toast } from "@/components/ui/toast";
import { useMemoryStats } from "@/features/knowledge/api";
import type { Priority } from "@/lib/api/types";
import { CHANNEL_LABEL, CHANNELS, formatNumber, PRIORITY_LABEL } from "@/lib/format";

import { useDocTypes, useRegulations, useSubmitDocument } from "./api";

const MAX_CHARACTERS = 400_000;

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
  const [choosing, setChoosing] = useState(false);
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
      <Page narrow>
        <ErrorState
          what="the submission form"
          error={regulations.error ?? docTypes.error}
          onRetry={() => {
            void regulations.refetch();
            void docTypes.refetch();
          }}
        />
      </Page>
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
  const everything = chosen.size === ids.length;

  function toggle(id: string, on: boolean) {
    const next = new Set(chosen);
    if (on) next.add(id);
    else next.delete(id);
    setSelected(next);
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    setAttempted(true);
    // A problem inside the closed part of the form has to be seen to be fixed.
    if (problems.regulations) setChoosing(true);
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
    <Page narrow>
      <PageHeader title="Submit a document" />
      <form onSubmit={onSubmit} noValidate className="space-y-8">
        <Tabs value={source} onValueChange={(value) => setSource(value as "text" | "file")}>
          <TabsList>
            <Tab value="text">Paste text</Tab>
            <Tab value="file">Upload a file</Tab>
          </TabsList>
          <TabPanel value="text">
            <Field
              label="Document text"
              error={show(source === "text" ? problems.content : "")}
              hint={text ? `${formatNumber(text.length)} characters` : "Marketing copy, a disclosure, a script or a policy."}
            >
              <Textarea rows={11} value={text} onChange={(event) => setText(event.target.value)} className="font-serif text-base" />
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

        <div className="grid gap-5 sm:grid-cols-4">
          <Field label="Title" error={show(problems.title)} className="sm:col-span-4">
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
          <Field label="Channel">
            <Select value={channel} onChange={(event) => setChannel(event.target.value)}>
              {CHANNELS.map((value) => (
                <option key={value} value={value}>
                  {CHANNEL_LABEL[value]}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Priority">
            <Select value={priority} onChange={(event) => setPriority(event.target.value as Priority)}>
              {(Object.keys(PRIORITY_LABEL) as Priority[]).map((value) => (
                <option key={value} value={value}>
                  {PRIORITY_LABEL[value]}
                </option>
              ))}
            </Select>
          </Field>
        </div>

        <div className="border-t border-line pt-5">
          <p className="text-sm text-ink-2">
            {chosen.size === 0
              ? "No regulation is selected."
              : everything
                ? `Checked against all ${ids.length} regulations.`
                : `Checked against ${chosen.size} of ${ids.length} regulations.`}{" "}
            {compare ? "Also compared with earlier company communications." : "Not compared with earlier company communications."}{" "}
            <button type="button" className={textLink} aria-expanded={choosing} aria-controls="what-is-checked" onClick={() => setChoosing(!choosing)}>
              {choosing ? "Hide the choices" : "Change what\u2019s checked"}
            </button>
          </p>

          <div id="what-is-checked" hidden={!choosing} className="mt-5">
            <fieldset>
              <legend className="flex w-full flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-13 font-semibold text-ink">
                Regulations
                <span className="flex gap-4 font-normal">
                  <button type="button" className={textLink} onClick={() => setSelected(new Set(ids))} disabled={everything}>
                    Select all
                  </button>
                  <button type="button" className={textLink} onClick={() => setSelected(new Set())} disabled={chosen.size === 0}>
                    Clear
                  </button>
                </span>
              </legend>
              <div className="mt-2 grid gap-x-8 sm:grid-cols-2">
                {Object.entries(regulations.data).map(([id, regulation]) => (
                  <label key={id} className="flex cursor-pointer items-start gap-3 border-t border-line py-2.5">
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
            <div className="mt-5">
              <Switch
                checked={compare}
                onCheckedChange={setCompare}
                label="Also compare with earlier company communications"
                description="Flags statements that contradict documents stored in Company memory. Adds about a minute."
              />
              {compare && memoryEmpty && (
                <Callout tone="warning" className="mt-3" title="Company memory is empty">
                  There is nothing to compare against yet.{" "}
                  <Link to="/library/company-memory" className={textLink}>
                    Add earlier documents
                  </Link>{" "}
                  first, or leave this off.
                </Callout>
              )}
            </div>
          </div>
        </div>

        {submit.isError && (
          <Callout tone="danger" title="The document could not be submitted">
            {submit.error.message}
          </Callout>
        )}
        <div>
          <Button type="submit" variant="primary" size="lg" loading={submit.isPending}>
            Submit for analysis
          </Button>
          <p className="mt-3 max-w-2xl text-13 text-ink-3">
            Usually takes one to two minutes; you can leave the page while it runs. A reviewer in Compliance or Legal then
            makes the decision. The analysis supports their judgement and is not legal advice.
          </p>
        </div>
      </form>
    </Page>
  );
}
