import { useEffect, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/controls";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Callout, ErrorState, PageLoading } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/field";
import { Facts } from "@/components/ui/layout";
import { Section, SectionBody, SectionHeader } from "@/components/ui/section";
import { toast } from "@/components/ui/toast";
import { api } from "@/lib/api/client";
import type { Role, SsoConnection } from "@/lib/api/types";
import { ROLE_LABEL, plural } from "@/lib/format";

import { useRemoveSso, useSaveSso, useSecurity, useTestSso } from "./api";

const PERIODS = [
  { days: 30, label: "The last 30 days" },
  { days: 90, label: "The last 90 days" },
  { days: 365, label: "The last 12 months" },
];

const domainsOf = (text: string) =>
  text
    .split(/[\s,;]+/)
    .map((domain) => domain.trim().replace(/^@/, "").toLowerCase())
    .filter(Boolean);

function statusSentence(sso: SsoConnection): string {
  if (!sso.configured) return "Everyone signs in with a password.";
  const domains = (sso.domains ?? []).join(", ");
  if (!sso.enabled) return "Company sign-in is set up but switched off. Everyone signs in with a password.";
  if (sso.required) return `People at ${domains} must sign in with their company account. Only administrators can still use a password.`;
  return `People at ${domains} can sign in with their company account or with a password.`;
}

export default function SecurityPage() {
  const security = useSecurity();

  if (security.isPending) return <PageLoading />;
  if (security.isError) return <ErrorState what="the security settings" error={security.error} onRetry={() => security.refetch()} />;

  const { settings, audit_chain: chain, sso } = security.data;
  const separation = settings.organisation_separation;

  return (
    <div className="max-w-3xl space-y-10">
      <div>
        <h2 className="text-lg font-semibold text-ink">{statusSentence(sso)}</h2>
        <p className="mt-2 text-sm text-ink-2">
          This page is for your organisation&apos;s administrators. It shows what protects your data and lets you connect
          your identity provider.
        </p>
      </div>

      <SsoSection key={`${sso.configured}-${sso.issuer ?? ""}`} sso={sso} />

      <Section>
        <SectionHeader title="What protects your data" description="Read from the running system just now." />
        <SectionBody className="space-y-4">
          {!separation.enforced && (
            <Callout tone="warning" title="Organisations are kept apart by the application only">
              {separation.detail}
            </Callout>
          )}
          {!chain.intact && (
            <Callout tone="danger" title="The audit log has been altered">
              {chain.problem?.detail}
            </Callout>
          )}
          <Facts
            items={[
              { label: "Passwords", value: `At least ${settings.passwords.minimum_length} characters, stored as an ${settings.passwords.stored_as}.` },
              {
                label: "Lockout",
                value: `${settings.sign_in.lockout_after_failed_attempts} wrong passwords lock an account for ${settings.sign_in.lockout_window_minutes} minutes.`,
              },
              {
                label: "Sessions",
                value: `End after ${settings.sign_in.session_length_hours} hours, and at once when a password is reset or a person is deactivated.`,
              },
              { label: "Other organisations", value: separation.enforced ? separation.detail : "Every request is limited to your organisation by the application." },
              {
                label: "Decisions",
                value: settings.review?.second_person_required
                  ? "A reviewer cannot decide a document they submitted themselves. Nothing can be decided before its analysis has finished."
                  : "A reviewer may decide a document they submitted themselves; the audit log marks it. Nothing can be decided before its analysis has finished.",
              },
              {
                label: "Audit log",
                value: chain.intact
                  ? `${plural(chain.sealed_entries, "sealed entry", "sealed entries")}, none changed or missing. Entries cannot be edited or removed.`
                  : "Not intact. See the warning above.",
              },
            ]}
          />
        </SectionBody>
      </Section>

      <EvidenceSection />
    </div>
  );
}

function SsoSection({ sso }: { sso: SsoConnection }) {
  const save = useSaveSso();
  const remove = useRemoveSso();
  const test = useTestSso();
  const [issuer, setIssuer] = useState(sso.issuer ?? "");
  const [clientId, setClientId] = useState(sso.client_id ?? "");
  const [secret, setSecret] = useState("");
  const [domains, setDomains] = useState((sso.domains ?? []).join(", "));
  const [role, setRole] = useState<Role>(sso.default_role ?? "submitter");
  const [enabled, setEnabled] = useState(sso.enabled ?? true);
  const [required, setRequired] = useState(sso.required ?? false);
  const [confirming, setConfirming] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(false), 2000);
    return () => window.clearTimeout(timer);
  }, [copied]);

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    save.mutate(
      { issuer: issuer.trim(), client_id: clientId.trim(), client_secret: secret, domains: domainsOf(domains), default_role: role, enabled, required: enabled && required },
      {
        onSuccess: () => {
          setSecret("");
          toast.success("Company sign-in saved", "Try it from a private browser window before you require it.");
        },
      },
    );
  }

  const needsSecret = !sso.has_secret || sso.secret_readable === false;

  return (
    <Section>
      <SectionHeader
        title="Company sign-in (single sign-on)"
        description="Connect Okta, Microsoft Entra ID, Google Workspace or any other OpenID Connect provider. Your people then sign in there, and this service never sees their password."
      />
      <SectionBody>
        <form onSubmit={onSubmit} className="space-y-5" noValidate>
          {sso.configured && sso.secret_readable === false && (
            <Callout tone="warning" title="Enter the client secret again">
              The saved secret can no longer be read, because the server&apos;s encryption key changed. Company sign-in will not
              work until you save it again.
            </Callout>
          )}
          <div>
            <p className="text-sm font-medium text-ink">1. Register this return address at your provider</p>
            <div className="mt-2 flex flex-wrap items-center gap-3">
              <code className="min-w-0 rounded bg-neutral-100 px-2 py-1.5 text-xs break-all text-ink">{sso.redirect_uri}</code>
              <Button
                type="button"
                size="sm"
                onClick={() => {
                  void navigator.clipboard?.writeText(sso.redirect_uri).then(() => setCopied(true));
                }}
              >
                {copied ? "Copied" : "Copy"}
              </Button>
            </div>
            <p className="mt-2 text-xs text-ink-3">Create a “web application” there, and allow the scopes openid, email and profile.</p>
          </div>

          <p className="text-sm font-medium text-ink">2. Enter what the provider gave you</p>
          <Field label="Issuer address" hint="For example https://yourbank.okta.com or https://login.microsoftonline.com/your-tenant-id/v2.0">
            <Input value={issuer} onChange={(event) => setIssuer(event.target.value)} placeholder="https://" inputMode="url" required />
          </Field>
          <Field label="Client ID">
            <Input value={clientId} onChange={(event) => setClientId(event.target.value)} autoComplete="off" required />
          </Field>
          <Field label="Client secret" hint={needsSecret ? "Stored encrypted. It is never shown again." : "Saved. Leave empty to keep it, or enter a new one to replace it."}>
            <Input type="password" value={secret} onChange={(event) => setSecret(event.target.value)} autoComplete="new-password" required={needsSecret} />
          </Field>

          <p className="text-sm font-medium text-ink">3. Say who signs in this way</p>
          <Field label="Email domains" hint="Only addresses at these domains can sign in through the provider. Separate several with commas.">
            <Input value={domains} onChange={(event) => setDomains(event.target.value)} placeholder="yourbank.com" required />
          </Field>
          <Field label="New people start as" hint="Someone signing in for the first time gets an account with this role. An administrator can change it afterwards.">
            <Select value={role} onChange={(event) => setRole(event.target.value as Role)}>
              {sso.roles.map((name) => (
                <option key={name} value={name}>
                  {ROLE_LABEL[name]}
                </option>
              ))}
            </Select>
          </Field>
          <Switch checked={enabled} onCheckedChange={setEnabled} label="Company sign-in is on" />
          <Switch
            checked={enabled && required}
            onCheckedChange={setRequired}
            disabled={!enabled}
            label="Require it"
            description="Passwords are then refused for everyone except administrators, who keep theirs so a problem at the provider cannot lock you out. Sign in through the provider yourself once before you turn this on."
          />

          <div aria-live="polite" className="space-y-3">
            {save.isError && <Callout tone="danger">{save.error.message}</Callout>}
            {test.isError && <Callout tone="danger">{test.error.message}</Callout>}
            {test.data && (
              <Callout tone={test.data.ok ? "success" : "warning"} title={test.data.ok ? "The provider answers" : "The provider could not be checked"}>
                {test.data.detail}
              </Callout>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button type="submit" variant="primary" loading={save.isPending} disabled={!issuer.trim() || !clientId.trim() || !domains.trim() || (needsSecret && !secret)}>
              Save
            </Button>
            <Button type="button" loading={test.isPending} disabled={!issuer.trim()} onClick={() => test.mutate(issuer.trim())}>
              Test the address
            </Button>
            {sso.configured && (
              <Button type="button" variant="danger-ghost" className="ml-auto" onClick={() => setConfirming(true)}>
                Remove
              </Button>
            )}
          </div>
        </form>
      </SectionBody>
      <ConfirmDialog
        open={confirming}
        onOpenChange={setConfirming}
        title="Remove company sign-in?"
        description="People who only ever signed in through the provider will have no way in until an administrator sets a password for them. Accounts and their work are kept."
        confirmLabel="Remove"
        destructive
        loading={remove.isPending}
        onConfirm={() =>
          remove.mutate(undefined, {
            onSuccess: () => {
              setConfirming(false);
              toast.success("Company sign-in removed");
            },
            onError: (cause) => toast.error("Could not remove company sign-in", cause.message),
          })
        }
      />
    </Section>
  );
}

function EvidenceSection() {
  const [days, setDays] = useState(90);
  const [busy, setBusy] = useState(false);

  async function download() {
    setBusy(true);
    try {
      await api.download(`/admin/evidence-pack?days=${days}`, `complyline-evidence-${new Date().toISOString().slice(0, 10)}.zip`);
    } catch (cause) {
      toast.error("Could not prepare the evidence pack", cause instanceof Error ? cause.message : undefined);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section>
      <SectionHeader
        title="Evidence for an audit"
        description="One ZIP file to hand to an auditor or a security reviewer. Downloading it is itself recorded in the audit log."
      />
      <SectionBody className="space-y-4">
        <ul className="list-disc space-y-1.5 pl-5 text-sm text-ink-2">
          <li>The audit log for the period, with its seals and a short script that re-checks them on any computer.</li>
          <li>Everyone with an account: role, whether active, how they sign in and when they last did.</li>
          <li>The security settings in force. No passwords or keys are included.</li>
        </ul>
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Period" className="w-56">
            <Select value={days} onChange={(event) => setDays(Number(event.target.value))}>
              {PERIODS.map((period) => (
                <option key={period.days} value={period.days}>
                  {period.label}
                </option>
              ))}
            </Select>
          </Field>
          <Button onClick={download} loading={busy}>
            Download evidence pack
          </Button>
        </div>
      </SectionBody>
    </Section>
  );
}
