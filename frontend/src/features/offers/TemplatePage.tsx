import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Callout, ErrorState, PageLoading } from "@/components/ui/feedback";
import { Field, Textarea } from "@/components/ui/field";
import { Page, PageHeader } from "@/components/ui/layout";
import { Section, SectionBody, SectionHeader } from "@/components/ui/section";
import { toast } from "@/components/ui/toast";
import type { TemplateBlock } from "@/lib/api/types";
import { useAuth } from "@/lib/auth";
import { formatDate } from "@/lib/format";

import { useAddWording, useOfferTemplate, useRemoveWording } from "./api";
import { REQUIREMENT_LABEL, usage } from "./format";

const figure = (name: string) => `{${name}}`;

function AddWordingDialog({ block, onClose }: { block: TemplateBlock | null; onClose: () => void }) {
  const add = useAddWording();
  const [text, setText] = useState("");

  function close() {
    onClose();
    setText("");
    add.reset();
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!block) return;
    add.mutate(
      { block_key: block.key, text },
      {
        onSuccess: () => {
          toast.success("Wording added", "It is now a choice in the offer builder.");
          close();
        },
      },
    );
  }

  return (
    <Dialog
      open={block !== null}
      onOpenChange={(next) => !next && !add.isPending && close()}
      title={`Your wording for “${block?.title ?? ""}”`}
      description="Wording your organisation has approved. Writers can then choose it instead of the template’s."
      footer={
        <>
          <Button onClick={close} disabled={add.isPending}>
            Cancel
          </Button>
          <Button type="submit" form="add-wording" variant="primary" loading={add.isPending}>
            Add wording
          </Button>
        </>
      }
    >
      <form id="add-wording" onSubmit={onSubmit} noValidate>
        <Field
          label="Wording"
          error={add.isError ? add.error.message : undefined}
          hint={
            block && (
              <>
                Write each figure as a placeholder so it is filled in from the offer. This block must include {block.needs.map(figure).join(", ")}. Numbers typed
                directly are refused.
              </>
            )
          }
        >
          <Textarea rows={5} value={text} onChange={(event) => setText(event.target.value)} maxLength={600} className="font-serif text-base" />
        </Field>
      </form>
    </Dialog>
  );
}

function Block({ block, canEdit, onAdd, onRemove }: { block: TemplateBlock; canEdit: boolean; onAdd: () => void; onRemove: (id: string) => void }) {
  return (
    <li className="grid gap-x-8 gap-y-2 py-5 @3xl:grid-cols-[16rem_minmax(0,1fr)]">
      <div>
        <h3 className="text-sm font-semibold text-ink">{block.title}</h3>
        <p className="mt-0.5 text-xs text-ink-2">
          {REQUIREMENT_LABEL[block.requirement]}
          {block.when && <span className="text-ink-3">: {block.when}</span>}
        </p>
        {block.citation && <p className="mt-0.5 text-xs text-ink-3">{block.citation}</p>}
      </div>
      <div className="min-w-0">
        {block.why && <p className="mb-3 text-sm text-ink-2">{block.why}</p>}
        {block.free_text ? (
          <p className="text-sm text-ink-3">Written by the person building the offer, or drafted by AI. Fixed rules check it for rates, figures and risky claims.</p>
        ) : (
          <ul className="space-y-3">
            {block.variants.map((variant) => (
              <li key={variant.key}>
                <p className="font-serif text-base leading-relaxed wrap-anywhere text-ink">{variant.text}</p>
                <p className="mt-0.5 text-xs text-ink-3">
                  {block.variants.length > 1 ? `${variant.label}. ` : ""}
                  {usage(variant.usage)}
                </p>
              </li>
            ))}
            {block.house_wordings.map((wording) => (
              <li key={wording.id}>
                <p className="font-serif text-base leading-relaxed wrap-anywhere text-ink">{wording.text}</p>
                <p className="mt-0.5 flex flex-wrap items-baseline gap-x-3 text-xs text-ink-3">
                  <span>
                    Your wording, added {formatDate(wording.created_at)}
                    {wording.created_by_name ? ` by ${wording.created_by_name}` : ""}
                  </span>
                  {wording.problem && <span className="font-medium text-danger-700">Not offered: {wording.problem}</span>}
                  {canEdit && (
                    <Button variant="link" onClick={() => onRemove(wording.id)} aria-label={`Remove your wording for ${block.title}`}>
                      Remove
                    </Button>
                  )}
                </p>
              </li>
            ))}
          </ul>
        )}
        {block.chosen_by_pricing && block.variants.length > 1 && <p className="mt-3 text-xs text-ink-3">Which of these is used follows from the pricing entered.</p>}
        {block.house && canEdit && (
          <Button variant="link" className="mt-3" onClick={onAdd} aria-label={`Add your wording for ${block.title}`}>
            Add your wording
          </Button>
        )}
      </div>
    </li>
  );
}

export default function TemplatePage() {
  const { isReviewer } = useAuth();
  const template = useOfferTemplate();
  const remove = useRemoveWording();
  const [adding, setAdding] = useState<TemplateBlock | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);

  if (template.isPending) return <PageLoading label="Loading the template" />;
  if (template.isError) {
    return (
      <Page>
        <ErrorState what="the template" error={template.error} onRetry={() => template.refetch()} />
      </Page>
    );
  }
  const data = template.data;

  return (
    <Page>
      <PageHeader
        title="Offer template"
        description={`Version ${data.version}, checked by rules version ${data.rules_version}. Every block of a built offer, the rule that requires it, and the wording it uses. The rates and fees table follows the model forms in Regulation Z, Appendix G.`}
      />
      <Callout tone="info" className="mb-8">
        {data.note}
      </Callout>
      <div className="space-y-10">
        {data.sections.map((section) => (
          <Section key={section.key}>
            <SectionHeader title={section.title} />
            <SectionBody className="pt-0">
              <ul className="divide-y divide-line">
                {section.blocks.map((block) => (
                  <Block key={block.key} block={block} canEdit={isReviewer} onAdd={() => setAdding(block)} onRemove={setRemoving} />
                ))}
              </ul>
            </SectionBody>
          </Section>
        ))}
      </div>
      <p className="mt-8 text-xs text-ink-3">
        {data.wording_as_of
          ? `How issuers word each clause is taken from their public pages as read on ${formatDate(data.wording_as_of)}.`
          : "Issuers’ pages have not been read yet, so no industry usage is shown."}
      </p>
      <AddWordingDialog block={adding} onClose={() => setAdding(null)} />
      <ConfirmDialog
        open={removing !== null}
        onOpenChange={(open) => !open && setRemoving(null)}
        title="Remove this wording?"
        description="Draft offers that use it go back to the template’s wording. Offers already sent for review keep what was sent."
        confirmLabel="Remove wording"
        destructive
        loading={remove.isPending}
        onConfirm={() =>
          removing &&
          remove.mutate(removing, {
            onSuccess: () => toast.success("Wording removed"),
            onError: (error) => toast.error("Could not remove the wording", error.message),
            onSettled: () => setRemoving(null),
          })
        }
      />
    </Page>
  );
}
