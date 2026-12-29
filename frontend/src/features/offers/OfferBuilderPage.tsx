import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState, type ComponentProps, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/controls";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Callout, ErrorState, PageLoading } from "@/components/ui/feedback";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { Page, PageHeader } from "@/components/ui/layout";
import { Section, SectionBody, SectionHeader, textLink } from "@/components/ui/section";
import { toast } from "@/components/ui/toast";
import type { CardType, OfferChoice, OfferData, OfferField, OfferFieldUnit, OfferOptions, OfferView, Tier } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDate } from "@/lib/format";

import { exportOffer, offerKey, saveOffer, useDeleteOffer, useDraftCopy, useOffer, useOfferOptions, useReopenOffer, useSubmitOffer } from "./api";
import { CheckItem, CheckList } from "./Checks";
import { checksSentence, fieldProblem, industryNote, limitNote, UNIT_AFFIX, usage } from "./format";
import { OfferDocument } from "./OfferDocument";

const STEPS = ["Product", "Pricing", "Features and wording", "Check and send"] as const;
const RATE_FIELDS = ["purchase_apr_low", "purchase_apr_high", "bt_apr_low", "bt_apr_high", "cash_advance_apr", "penalty_apr", "grace_days", "min_interest_charge"];
const FEE_FIELDS = ["annual_fee", "min_credit_line", "bt_fee_pct", "bt_fee_min", "cash_advance_fee_pct", "cash_advance_fee_min", "foreign_fee_pct", "late_fee_max", "returned_payment_fee_max"];

type Affix = { before?: string; after?: string };

/** A number box with its unit shown inside it. */
function FigureInput({ before, after, className, ...props }: ComponentProps<"input"> & Affix) {
  return (
    <div className="relative">
      {before && <span className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-sm text-ink-3">{before}</span>}
      <Input inputMode="decimal" autoComplete="off" className={cn("tabular", before && "pl-7", after && "pr-16", className)} {...props} />
      {after && <span className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-13 text-ink-3">{after}</span>}
    </div>
  );
}

interface FigureFieldProps {
  field: OfferField;
  value: number | null;
  onChange: (value: number | null) => void;
  /** Lines under the box: the industry figure and the legal limit. */
  notes?: string[];
  problem?: string;
  label?: string;
  affix?: Affix;
  className?: string;
}

function FigureField({ field, value, onChange, notes = [], problem, label, affix, className }: FigureFieldProps) {
  const [text, setText] = useState(value === null ? "" : String(value));
  const shown = notes.filter(Boolean);
  return (
    <Field
      label={label ?? field.label}
      className={className}
      error={problem}
      hint={
        shown.length > 0 && (
          <>
            {shown.map((note) => (
              <span key={note} className="block">
                {note}
              </span>
            ))}
          </>
        )
      }
    >
      <FigureInput
        {...(affix ?? UNIT_AFFIX[field.unit])}
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          const cleaned = event.target.value.replace(/[$,%\s]/g, "");
          const parsed = cleaned === "" ? null : Number(cleaned);
          onChange(parsed === null || Number.isNaN(parsed) ? null : parsed);
        }}
      />
    </Field>
  );
}

/** `chosen` is what the writer picked on screen, so the choice shows at once, before the save returns. */
function WordingChoice({ choice, chosen, onChoose }: { choice: OfferChoice; chosen: string; onChoose: (key: string) => void }) {
  return (
    <fieldset>
      <legend className="text-sm font-semibold text-ink">{choice.title}</legend>
      <div className="mt-2 divide-y divide-line border-y border-line">
        {choice.options.map((option) => (
          <label key={option.key} className="flex cursor-pointer items-start gap-3 py-3 has-checked:bg-brand-50/60">
            <input
              type="radio"
              name={`wording-${choice.block}`}
              className="mt-1.5 size-4 shrink-0 accent-brand-600"
              checked={chosen === option.key}
              onChange={() => onChoose(option.key)}
            />
            <span className="min-w-0">
              <span className="block font-serif text-base leading-relaxed text-ink">{option.text}</span>
              <span className="mt-0.5 block text-13 text-ink-3">
                {option.source === "house" ? "Your organisation’s approved wording" : usage(option.usage) || option.label}
              </span>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function ExportButtons({ view }: { view: OfferView }) {
  const [busy, setBusy] = useState<"docx" | "pdf" | null>(null);
  const approved = view.offer.approval !== null;

  async function download(format: "docx" | "pdf") {
    setBusy(format);
    try {
      await exportOffer(view.offer.id, view.offer.name, format, approved);
    } catch (error) {
      toast.error("Could not export the offer", error instanceof Error ? error.message : undefined);
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <Button loading={busy === "docx"} disabled={busy !== null} onClick={() => download("docx")}>
        {approved ? "Download Word" : "Download Word draft"}
      </Button>
      <Button loading={busy === "pdf"} disabled={busy !== null} onClick={() => download("pdf")}>
        {approved ? "Download PDF" : "Download PDF draft"}
      </Button>
    </>
  );
}

function versions(view: OfferView): string {
  return `Template ${view.offer.template_version}, rules ${view.offer.rules_version}`;
}

// ── A draft: the four steps ──────────────────────────────────────────────────

function Builder({ initial, options }: { initial: OfferView; options: OfferOptions }) {
  const id = initial.offer.id;
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [data, setData] = useState<OfferData>(initial.offer.data);
  const [view, setView] = useState(initial);
  const [saving, setSaving] = useState<"saved" | "saving" | "error">("saved");
  const [saveError, setSaveError] = useState("");
  const [step, setStep] = useState(0);
  const [deleting, setDeleting] = useState(false);
  const turn = useRef(0);
  const unsaved = useRef<OfferData | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const submit = useSubmitOffer(id);
  const remove = useDeleteOffer();
  const draftCopy = useDraftCopy(id);

  const save = useCallback(
    (next: OfferData) => {
      const mine = ++turn.current;
      saveOffer(id, next).then(
        (reply) => {
          if (mine !== turn.current) return; // a later change is already on its way
          unsaved.current = null;
          setView(reply);
          setSaving("saved");
          queryClient.setQueryData(offerKey(id), reply);
        },
        (error: Error) => {
          if (mine !== turn.current) return;
          setSaving("error");
          setSaveError(error.message);
        },
      );
    },
    [id, queryClient],
  );

  // Save shortly after the last change; the reply brings the checks and the document for it.
  useEffect(() => {
    if (unsaved.current !== data) return;
    const timer = setTimeout(() => save(data), 500);
    return () => clearTimeout(timer);
  }, [data, save]);

  // Leaving the page with a change still waiting: send it, and keep what was typed for coming back.
  useEffect(
    () => () => {
      const pending = unsaved.current;
      if (!pending) return;
      queryClient.setQueryData<OfferView>(offerKey(id), (old) => old && { ...old, offer: { ...old.offer, data: pending } });
      saveOffer(id, pending).then(
        (reply) => queryClient.setQueryData(offerKey(id), reply),
        () => {},
      );
    },
    [id, queryClient],
  );

  function change(next: OfferData) {
    unsaved.current = next;
    setData(next);
    setSaving("saving");
  }

  function go(next: number) {
    setStep(next);
    // Move reading position to the new step for keyboard and screen-reader users.
    requestAnimationFrame(() => heading.current?.focus());
  }

  const fields = Object.fromEntries(options.fields.map((field) => [field.key, field])) as Record<string, OfferField>;
  const checks = view.checks;
  const failing = checks.filter((check) => check.status === "fail");
  const settled = saving === "saved";
  const isCash = data.product.card_type === "cash_back";
  const hasRewards = data.product.card_type !== "none";

  const setProduct = (patch: Partial<OfferData["product"]>) => change({ ...data, product: { ...data.product, ...patch } });
  const setPricing = (key: string, value: number | null) => change({ ...data, pricing: { ...data.pricing, [key]: value } });
  const setIntro = (group: "intro_purchase" | "intro_bt", patch: Partial<OfferData["features"]["intro_purchase"]>) =>
    change({ ...data, features: { ...data.features, [group]: { ...data.features[group], ...patch } } });
  const setRewards = (patch: Partial<OfferData["features"]["rewards"]>) => change({ ...data, features: { ...data.features, rewards: { ...data.features.rewards, ...patch } } });
  const setCopy = (patch: Partial<OfferData["copy"]>) => {
    const copy = { ...data.copy, ...patch };
    change({ ...data, copy: { ...copy, ai_drafted: copy.ai_drafted && (copy.headline !== "" || copy.opening !== "") } });
  };

  function pricingField(key: string) {
    const field = fields[key];
    if (!field) return null;
    return (
      <FigureField
        key={key}
        field={field}
        value={data.pricing[key] ?? null}
        onChange={(value) => setPricing(key, value)}
        problem={fieldProblem(checks, key)}
        notes={[industryNote(field, view.industry.fields[key]), limitNote(field)]}
      />
    );
  }

  function featureField(key: string, value: number | null, onChange: (value: number | null) => void, extra: { label?: string; affix?: Affix; unit?: OfferFieldUnit } = {}) {
    const field = fields[key];
    if (!field) return null;
    const shown = extra.unit ? { ...field, unit: extra.unit } : field;
    return (
      <FigureField
        field={shown}
        value={value}
        onChange={onChange}
        label={extra.label}
        affix={extra.affix}
        problem={fieldProblem(checks, key)}
        notes={[extra.unit ? "" : industryNote(field, view.industry.fields[key]), limitNote(field)]}
      />
    );
  }

  function intro(group: "intro_purchase" | "intro_bt", label: string, description: string) {
    const item = data.features[group];
    return (
      <div>
        <Switch checked={item.enabled} onCheckedChange={(enabled) => setIntro(group, { enabled })} label={label} description={description} />
        {item.enabled && (
          <div className="mt-4 grid gap-5 sm:grid-cols-2">
            {featureField(`${group}.apr`, item.apr, (apr) => setIntro(group, { apr }), { label: "Introductory APR" })}
            {featureField(`${group}.months`, item.months, (months) => setIntro(group, { months }))}
          </div>
        )}
      </div>
    );
  }

  let body: ReactNode;
  if (step === 0) {
    body = (
      <Section>
        <SectionHeader title="The card" />
        <SectionBody className="grid gap-5 sm:grid-cols-2">
          <Field label="Card name" error={fieldProblem(checks, "name")}>
            <Input value={data.product.name} onChange={(event) => setProduct({ name: event.target.value })} maxLength={120} autoComplete="off" />
          </Field>
          <Field label="Issuer" hint="The name the offer is made in." error={fieldProblem(checks, "issuer")}>
            <Input value={data.product.issuer} onChange={(event) => setProduct({ issuer: event.target.value })} maxLength={120} autoComplete="off" />
          </Field>
          <Field label="Rewards" hint="Decides which rewards blocks the offer carries.">
            <Select value={data.product.card_type} onChange={(event) => setProduct({ card_type: event.target.value as CardType })}>
              {options.card_types.map((item) => (
                <option key={item.key} value={item.key}>
                  {item.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Tier" hint="Decides which cards the industry figures beside each price come from. Changing it does not change your prices.">
            <Select value={data.product.tier} onChange={(event) => setProduct({ tier: event.target.value as Tier })}>
              {options.tiers.map((item) => (
                <option key={item.key} value={item.key}>
                  {item.label}
                </option>
              ))}
            </Select>
          </Field>
          <div className="sm:col-span-2">
            <Switch
              checked={data.product.prescreened}
              onCheckedChange={(prescreened) => setProduct({ prescreened })}
              label="This offer goes to a prescreened list"
              description="A list chosen from credit reports. The two opt-out notices the Fair Credit Reporting Act requires are then added, and “pre-approved” may be used."
            />
          </div>
        </SectionBody>
      </Section>
    );
  } else if (step === 1) {
    body = (
      <div className="space-y-10">
        <p className="max-w-3xl text-sm text-ink-2">
          {view.industry.as_of
            ? `Each price started at the industry median for this tier, from issuers’ public pages as read on ${formatDate(view.industry.as_of)}. Change any of them: the industry figure and the legal limit stay beside each one.`
            : "Issuers’ pages have not been read yet, so prices started at fixed defaults and no industry figures are shown. The legal limit is beside each price that has one."}
        </p>
        <Section>
          <SectionHeader title="Interest rates" />
          <SectionBody className="grid gap-x-5 gap-y-6 sm:grid-cols-2">{RATE_FIELDS.map(pricingField)}</SectionBody>
        </Section>
        <Section>
          <SectionHeader title="Fees" description="Over-the-limit fees are not offered: the template always states “None”." />
          <SectionBody className="grid gap-x-5 gap-y-6 sm:grid-cols-2">{FEE_FIELDS.map(pricingField)}</SectionBody>
        </Section>
      </div>
    );
  } else if (step === 2) {
    const rewards = data.features.rewards;
    body = (
      <div className="space-y-10">
        {hasRewards && (
          <Section>
            <SectionHeader title="Rewards" />
            <SectionBody className="grid gap-x-5 gap-y-6 sm:grid-cols-2">
              {featureField("rewards.rate", rewards.rate, (rate) => setRewards({ rate }), isCash ? { label: "Cash back on every purchase" } : { label: "Points on every purchase", affix: { after: "per $1" }, unit: "amount" })}
              {featureField("rewards.bonus_amount", rewards.bonus_amount, (bonus_amount) => setRewards({ bonus_amount }), isCash ? { affix: { before: "$" } } : { affix: { after: "points" } })}
              {(rewards.bonus_amount ?? 0) > 0 && (
                <>
                  {featureField("rewards.bonus_spend", rewards.bonus_spend, (bonus_spend) => setRewards({ bonus_spend }))}
                  {featureField("rewards.bonus_days", rewards.bonus_days, (bonus_days) => setRewards({ bonus_days }))}
                </>
              )}
            </SectionBody>
          </Section>
        )}
        <Section>
          <SectionHeader title="Introductory rates" />
          <SectionBody className="space-y-6">
            {intro("intro_purchase", "Introductory rate on purchases", "Adds the introductory rate to the letter and the table, with how long it lasts and the rate afterwards.")}
            {intro("intro_bt", "Introductory rate on balance transfers", "Adds the same for balance transfers.")}
          </SectionBody>
        </Section>
        {view.choices.length > 0 && (
          <Section>
            <SectionHeader title="Wording" description="Where the template offers more than one wording, pick one. Each shows how many of the issuers read word it the same way." />
            <SectionBody className="space-y-6">
              {view.choices.map((choice) => (
                <WordingChoice key={choice.block} choice={choice} chosen={data.wording[choice.block] ?? choice.chosen} onChoose={(key) => change({ ...data, wording: { ...data.wording, [choice.block]: key } })} />
              ))}
            </SectionBody>
          </Section>
        )}
        <Section>
          <SectionHeader
            title="Your own words"
            description="The headline and opening of the letter. Do not put rates or fees here: they are stated in the blocks whose wording is fixed by regulation."
            actions={
              options.ai_available && (
                <Button
                  variant="link"
                  loading={draftCopy.isPending}
                  disabled={!settled}
                  onClick={() =>
                    draftCopy.mutate(undefined, {
                      onSuccess: (draft) => {
                        change({ ...data, copy: { ...draft, ai_drafted: true } });
                        toast.success("Draft added", "Read it and change anything you like. The reviewer reads it too.");
                      },
                    })
                  }
                >
                  {data.copy.headline || data.copy.opening ? "Replace with an AI draft" : "Draft with AI"}
                </Button>
              )
            }
          />
          <SectionBody className="space-y-5">
            {draftCopy.isError && <Callout tone="warning">{draftCopy.error.message}</Callout>}
            <Field label="Headline" optional error={fieldProblem(checks, "headline")}>
              {/* Keyed so an AI draft replaces what is in the box. */}
              <Input value={data.copy.headline} onChange={(event) => setCopy({ headline: event.target.value })} maxLength={160} className="font-serif text-base" />
            </Field>
            <Field label="Opening" optional hint={data.copy.ai_drafted ? "Drafted by AI. It passed the fixed wording checks; a reviewer still reads it before it is approved." : undefined}>
              <Textarea rows={4} value={data.copy.opening} onChange={(event) => setCopy({ opening: event.target.value })} maxLength={900} className="font-serif text-base" />
            </Field>
          </SectionBody>
        </Section>
      </div>
    );
  } else {
    body = (
      <div className="space-y-10">
        <Section>
          <SectionHeader title="Checks" description="Fixed rules, the same on every offer. A failing check must be fixed before the offer can be sent." />
          <SectionBody>
            <CheckList checks={checks} groups={options.check_groups} />
          </SectionBody>
        </Section>
        <Section>
          <SectionHeader title="The offer" actions={<ExportButtons view={view} />} />
          <SectionBody>
            <OfferDocument document={view.document} />
          </SectionBody>
        </Section>
        <Section>
          <SectionHeader title="Send for review" />
          <SectionBody>
            <p className="max-w-3xl text-sm text-ink-2">
              Sending puts the offer in the review queue as a document. The AI review reads the whole draft for misleading language and compares it with your earlier
              communications, then a reviewer decides. It cannot be changed while it is with the reviewers, and every export is marked as a draft until it is approved.
            </p>
            <p className="mt-3 max-w-3xl border-l-2 border-line-strong pl-3 text-13 text-ink-3">{options.note}</p>
            {submit.isError && (
              <Callout tone="danger" className="mt-4">
                {submit.error.message}
              </Callout>
            )}
            <div className="mt-5 flex flex-wrap items-center gap-x-4 gap-y-2">
              <Button
                variant="primary"
                loading={submit.isPending}
                disabled={!settled || !view.summary.ready}
                onClick={() => submit.mutate(undefined, { onSuccess: () => toast.success("Sent for review", "It is now in the review queue.") })}
              >
                Send for review
              </Button>
              {settled && !view.summary.ready && <p className="text-sm font-medium text-danger-700">{checksSentence(view.summary)} Fix what fails first.</p>}
            </div>
          </SectionBody>
        </Section>
      </div>
    );
  }

  return (
    <Page>
      <PageHeader
        title={data.product.name || "Untitled offer"}
        back={{ to: "/offers", label: "Offers" }}
        description={`Draft. ${versions(view)}.`}
        actions={
          <Button variant="link" onClick={() => setDeleting(true)}>
            Delete draft
          </Button>
        }
      />

      <nav aria-label="Steps" className="mb-8 border-b border-ink">
        <ol className="flex flex-wrap gap-x-6 gap-y-1">
          {STEPS.map((label, index) => (
            <li key={label}>
              <button
                type="button"
                aria-current={index === step ? "step" : undefined}
                onClick={() => go(index)}
                className={cn(
                  "-mb-px inline-flex h-9 items-center gap-2 border-b-2 text-sm transition-colors",
                  index === step ? "border-ink font-semibold text-ink" : "border-transparent text-ink-2 hover:text-ink",
                )}
              >
                <span className="tabular text-13 text-ink-3">{index + 1}</span>
                {label}
              </button>
            </li>
          ))}
        </ol>
      </nav>

      <div className={cn("grid gap-x-10 gap-y-8", step < 3 && "lg:grid-cols-[minmax(0,1fr)_19rem]")}>
        <div className="min-w-0">
          <h2 ref={heading} tabIndex={-1} className="sr-only">
            Step {step + 1} of {STEPS.length}: {STEPS[step]}
          </h2>
          {body}
          <div className="mt-10 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
            {step > 0 ? <Button onClick={() => go(step - 1)}>Back: {STEPS[step - 1]}</Button> : <span />}
            {step < STEPS.length - 1 && (
              <Button variant="primary" onClick={() => go(step + 1)}>
                Next: {STEPS[step + 1]}
              </Button>
            )}
          </div>
        </div>

        {step < 3 && (
          <aside aria-label="Checks" className="lg:sticky lg:top-20 lg:self-start">
            <h2 className="border-b border-ink pb-2 font-serif text-lg font-semibold text-ink">Checks</h2>
            <p className="mt-3 text-sm text-ink" role="status">
              {saving === "saving" ? "Checking your changes…" : saving === "error" ? "Your last change was not saved." : checksSentence(view.summary)}
            </p>
            {saving === "error" && (
              <Callout tone="danger" className="mt-3" action={<Button onClick={() => { setSaving("saving"); save(data); }}>Try again</Button>}>
                {saveError}
              </Callout>
            )}
            {failing.length > 0 && (
              <ul className="mt-1 divide-y divide-line">
                {failing.map((check) => (
                  <CheckItem key={check.key} check={check} />
                ))}
              </ul>
            )}
            <p className="mt-3 text-13 text-ink-3">
              {saving === "saved" ? "All changes saved. " : ""}
              <button type="button" className={textLink} onClick={() => go(3)}>
                See every check and the offer
              </button>
            </p>
          </aside>
        )}
      </div>

      <ConfirmDialog
        open={deleting}
        onOpenChange={setDeleting}
        title="Delete this draft?"
        description="The draft and everything entered in it are removed. This cannot be undone."
        confirmLabel="Delete draft"
        destructive
        loading={remove.isPending}
        onConfirm={() => {
          unsaved.current = null;
          turn.current += 1;
          remove.mutate(id, {
            onSuccess: () => {
              queryClient.removeQueries({ queryKey: offerKey(id) });
              toast.success("Draft deleted");
              navigate("/offers");
            },
            onError: (error) => {
              setDeleting(false);
              toast.error("Could not delete the draft", error.message);
            },
          });
        }}
      />
    </Page>
  );
}

// ── An offer that has been sent ──────────────────────────────────────────────

function SentOffer({ view, options }: { view: OfferView; options: OfferOptions }) {
  const { offer } = view;
  const reopen = useReopenOffer(offer.id);
  const review = offer.submission_id && (
    <Link to={`/submissions/${offer.submission_id}`} className={textLink}>
      Open the review
    </Link>
  );
  const reopenButton = offer.can_reopen && (
    <Button loading={reopen.isPending} onClick={() => reopen.mutate(undefined, { onError: (error) => toast.error("Could not reopen the offer", error.message) })}>
      Reopen as a draft
    </Button>
  );

  let status: ReactNode;
  if (offer.approval) {
    status = (
      <Callout tone="success" title={`Approved by ${offer.approval.by}${offer.approval.at ? ` on ${formatDate(offer.approval.at)}` : ""}`} action={review}>
        Exports are no longer marked as drafts.
      </Callout>
    );
  } else if (offer.submission_status === "rejected") {
    status = (
      <Callout tone="danger" title="Rejected by the reviewers" action={reopenButton}>
        Read the reviewer’s notes, then reopen the offer to change it and send it again. {review}
      </Callout>
    );
  } else if (offer.submission_status === "failed") {
    status = (
      <Callout tone="danger" title="The AI review could not be completed" action={reopenButton}>
        Reopen the offer and send it again. {review}
      </Callout>
    );
  } else if (offer.submission_status === "analyzing") {
    status = (
      <Callout tone="info" title="Sent for review">
        The AI review is reading the draft now. This page updates by itself.
      </Callout>
    );
  } else if (offer.submission_status === null) {
    status = (
      <Callout tone="warning" title="The review document no longer exists" action={reopenButton}>
        Reopen the offer to send it again.
      </Callout>
    );
  } else {
    status = (
      <Callout tone="info" title="With the reviewers" action={review}>
        It cannot be changed while it is being reviewed. Every export is marked as a draft until a reviewer approves it.
      </Callout>
    );
  }

  return (
    <Page>
      <PageHeader
        title={offer.name}
        back={{ to: "/offers", label: "Offers" }}
        description={`${versions(view)}. Started by ${offer.created_by_name ?? "a colleague"}.`}
        actions={<ExportButtons view={view} />}
      />
      <div className="space-y-10">
        {status}
        <Section>
          <SectionHeader title="The offer as sent" />
          <SectionBody>
            <OfferDocument document={view.document} />
          </SectionBody>
        </Section>
        <Section>
          <SectionHeader title="Checks when it was sent" description={checksSentence(view.summary)} />
          <SectionBody>
            <CheckList checks={view.checks} groups={options.check_groups} />
          </SectionBody>
        </Section>
        <p className="max-w-3xl border-l-2 border-line-strong pl-3 text-13 text-ink-3">{options.note}</p>
      </div>
    </Page>
  );
}

export default function OfferBuilderPage() {
  const { id = "" } = useParams();
  const offer = useOffer(id);
  const options = useOfferOptions();

  if (offer.isPending || options.isPending) return <PageLoading label="Loading the offer" />;
  if (offer.isError || options.isError) {
    return (
      <Page>
        <PageHeader title="Offer" back={{ to: "/offers", label: "Offers" }} />
        <ErrorState what="this offer" error={offer.error ?? options.error} onRetry={() => (offer.isError ? offer.refetch() : options.refetch())} />
      </Page>
    );
  }
  return offer.data.offer.status === "draft" ? <Builder key={id} initial={offer.data} options={options.data} /> : <SentOffer view={offer.data} options={options.data} />;
}
