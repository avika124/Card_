import { Building2, Plus, SearchX, Trash2 } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { FileDrop, FilterTabs, SearchInput } from "@/components/ui/controls";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Callout, EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { StatTile } from "@/components/ui/figures";
import { Page, PageHeader } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Tab, TabPanel, Tabs, TabsList } from "@/components/ui/tabs";
import { toast } from "@/components/ui/toast";
import { useDocTypes } from "@/features/submissions/api";
import type { DocTypes, MemoryDocument } from "@/lib/api/types";
import { useAuth } from "@/lib/auth";
import { formatDate, formatNumber, humanize, plural } from "@/lib/format";

import { useAddMemoryDocument, useDeleteMemoryDocument, useLoadMemorySamples, useMemoryDocuments, useMemoryStats } from "./api";

function AddDocumentDialog({ open, onClose, docTypes }: { open: boolean; onClose: () => void; docTypes: DocTypes | undefined }) {
  const add = useAddMemoryDocument();
  const [kind, setKind] = useState<"file" | "text">("file");
  const [name, setName] = useState("");
  const [docType, setDocType] = useState("marketing");
  const [product, setProduct] = useState("");
  const [date, setDate] = useState("");
  const [version, setVersion] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [text, setText] = useState("");
  const [attempted, setAttempted] = useState(false);

  const problems = {
    name: name.trim() ? "" : "Give the document a name.",
    content: kind === "file" ? (file ? "" : "Choose a file.") : text.trim() ? "" : "Paste the text of the document.",
  };

  function close() {
    onClose();
    setName("");
    setProduct("");
    setDate("");
    setVersion("");
    setFile(null);
    setText("");
    setAttempted(false);
    add.reset();
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    setAttempted(true);
    if (problems.name || problems.content) return;
    const form = new FormData();
    form.append("source", name.trim());
    form.append("doc_type", docType);
    form.append("product", product.trim() || "general");
    form.append("date", date);
    form.append("version", version.trim());
    if (kind === "file" && file) form.append("file", file);
    else form.append("text", text);
    add.mutate(form, {
      onSuccess: (reply) => {
        toast.success("Document added", `${plural(reply.chunks_added, "passage")} stored.`);
        close();
      },
    });
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => !next && !add.isPending && close()}
      title="Add an earlier communication"
      description="Something the company has already sent or published, so new documents can be compared with it."
      size="lg"
      footer={
        <>
          <Button onClick={close} disabled={add.isPending}>
            Cancel
          </Button>
          <Button type="submit" form="add-memory" variant="primary" loading={add.isPending}>
            Add document
          </Button>
        </>
      }
    >
      <form id="add-memory" onSubmit={onSubmit} noValidate className="space-y-5">
        {add.isError && <Callout tone="danger">{add.error.message}</Callout>}
        <Tabs value={kind} onValueChange={(value) => setKind(value as "file" | "text")}>
          <TabsList>
            <Tab value="file">Upload a file</Tab>
            <Tab value="text">Paste text</Tab>
          </TabsList>
          <TabPanel value="file">
            <FileDrop file={file} onChange={setFile} accept=".pdf,.docx,.txt,.md" hint="PDF, Word (.docx) or plain text, up to 10 MB" />
            {attempted && kind === "file" && problems.content && (
              <p className="mt-1.5 text-13 text-danger-700" role="alert">
                {problems.content}
              </p>
            )}
          </TabPanel>
          <TabPanel value="text">
            <Field label="Document text" error={attempted && kind === "text" ? problems.content || undefined : undefined}>
              <Textarea rows={8} value={text} onChange={(event) => setText(event.target.value)} />
            </Field>
          </TabPanel>
        </Tabs>
        <div className="grid gap-5 sm:grid-cols-2">
          <Field label="Name" error={attempted ? problems.name || undefined : undefined} className="sm:col-span-2" hint="How it will be named when a contradiction is found.">
            <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="Spring 2026 welcome email" maxLength={200} />
          </Field>
          <Field label="Type">
            <Select value={docType} onChange={(event) => setDocType(event.target.value)}>
              {Object.entries(docTypes ?? { marketing: "Marketing" }).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Product" optional>
            <Input value={product} onChange={(event) => setProduct(event.target.value)} placeholder="Freedom Unlimited" maxLength={200} />
          </Field>
          <Field label="Date sent or published" optional>
            <Input type="date" value={date} onChange={(event) => setDate(event.target.value)} />
          </Field>
          <Field label="Version" optional>
            <Input value={version} onChange={(event) => setVersion(event.target.value)} placeholder="v2" maxLength={50} />
          </Field>
        </div>
      </form>
    </Dialog>
  );
}

const NONE: MemoryDocument[] = [];

export default function CompanyMemoryPage() {
  const { isReviewer } = useAuth();
  const docTypes = useDocTypes();
  const stats = useMemoryStats();
  const documents = useMemoryDocuments();
  const remove = useDeleteMemoryDocument();
  const samples = useLoadMemorySamples();
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<string | null>(null);
  const [type, setType] = useState("all");
  const [search, setSearch] = useState("");

  const rows = documents.data ?? NONE;
  const types = useMemo(() => [...new Set(rows.map((row) => row.doc_type))], [rows]);
  const label = (value: string) => docTypes.data?.[value] ?? humanize(value);
  const needle = search.trim().toLowerCase();
  const shown = rows.filter(
    (row) => (type === "all" || row.doc_type === type) && (!needle || [row.source, row.product].some((text) => text.toLowerCase().includes(needle))),
  );

  function loadSamples() {
    samples.mutate(undefined, {
      onSuccess: (reply) => toast.success("Sample documents loaded", `${plural(reply.loaded.length, "document")} added.`),
      onError: (error) => toast.error("Could not load the samples", error.message),
    });
  }

  return (
    <Page>
      <PageHeader
        title="Company memory"
        description="Communications the company has already sent or published. When a submission asks for it, the new document is compared with these and contradictions are flagged."
        actions={
          isReviewer && (
            <Button variant="primary" onClick={() => setAdding(true)}>
              <Plus />
              Add a document
            </Button>
          )
        }
      />

      <div className="space-y-6">
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-3">
          <StatTile label="Documents" value={documents.data?.length ?? "—"} icon={Building2} />
          <StatTile label="Passages stored" value={stats.data ? formatNumber(stats.data.total) : "—"} note="A passage is a few paragraphs of one document" />
          <StatTile label="Kinds of document" value={documents.data ? types.length : "—"} className="col-span-2 lg:col-span-1" />
        </div>

        <Card>
          {rows.length > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
              <FilterTabs
                label="Filter by type"
                value={type}
                onChange={setType}
                options={[
                  { value: "all", label: "All", count: rows.length },
                  ...types.map((value) => ({ value, label: label(value), count: rows.filter((row) => row.doc_type === value).length })),
                ]}
              />
              <SearchInput value={search} onChange={setSearch} label="Search company memory" placeholder="Search name or product" className="w-full sm:w-64" />
            </div>
          )}
          {documents.isPending ? (
            <SkeletonRows />
          ) : documents.isError ? (
            <ErrorState what="company memory" error={documents.error} onRetry={() => documents.refetch()} />
          ) : rows.length === 0 ? (
            <EmptyState
              icon={Building2}
              title="Company memory is empty"
              description="Add things the company has already sent out, such as past campaigns, disclosures and scripts, so new documents can be checked for contradictions."
              action={
                isReviewer && (
                  <>
                    <Button variant="primary" onClick={() => setAdding(true)}>
                      Add a document
                    </Button>
                    <Button onClick={loadSamples} loading={samples.isPending}>
                      Load sample documents
                    </Button>
                  </>
                )
              }
            />
          ) : shown.length === 0 ? (
            <EmptyState icon={SearchX} title="Nothing matches" description="Try another type, or clear the search." />
          ) : (
            <Table>
              <caption className="sr-only">Documents in company memory</caption>
              <THead>
                <tr>
                  <Th>Document</Th>
                  <Th>Type</Th>
                  <Th className="hidden @2xl:table-cell">Product</Th>
                  <Th className="hidden @xl:table-cell">Date</Th>
                  <Th className="hidden @4xl:table-cell">Version</Th>
                  {isReviewer && (
                    <Th className="w-12">
                      <span className="sr-only">Remove</span>
                    </Th>
                  )}
                </tr>
              </THead>
              <tbody>
                {shown.map((row) => (
                  <Tr key={row.source}>
                    <Td className="max-w-0 min-w-48 truncate font-medium text-ink" title={row.source}>
                      {row.source}
                    </Td>
                    <Td className="whitespace-nowrap">{label(row.doc_type)}</Td>
                    <Td className="hidden @2xl:table-cell">{row.product === "general" ? <span className="text-ink-3">—</span> : row.product}</Td>
                    <Td className="hidden whitespace-nowrap @xl:table-cell">{formatDate(row.date)}</Td>
                    <Td className="hidden @4xl:table-cell">{row.version || <span className="text-ink-3">—</span>}</Td>
                    {isReviewer && (
                      <Td>
                        <Button variant="danger-ghost" size="icon-sm" aria-label={`Remove ${row.source}`} onClick={() => setRemoving(row.source)}>
                          <Trash2 />
                        </Button>
                      </Td>
                    )}
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>
      </div>

      <AddDocumentDialog open={adding} onClose={() => setAdding(false)} docTypes={docTypes.data} />
      <ConfirmDialog
        open={removing !== null}
        onOpenChange={(open) => !open && setRemoving(null)}
        title="Remove this document?"
        description={
          <>
            <span className="font-medium text-ink">{removing}</span> will be removed from company memory. New documents will
            no longer be compared with it.
          </>
        }
        confirmLabel="Remove document"
        destructive
        loading={remove.isPending}
        onConfirm={() => {
          if (!removing) return;
          remove.mutate(removing, {
            onSuccess: () => {
              toast.success("Document removed");
              setRemoving(null);
            },
            onError: (error) => toast.error("Could not remove the document", error.message),
          });
        }}
      />
    </Page>
  );
}
