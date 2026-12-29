import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/feedback";
import { Field } from "@/components/ui/field";
import { toast } from "@/components/ui/toast";
import { api } from "@/lib/api/client";
import type { Session } from "@/lib/api/types";
import { useAuth, useUser } from "@/lib/auth";

import { AuthLayout } from "./AuthLayout";
import { PasswordInput } from "./PasswordInput";

const MIN_LENGTH = 12;

export default function ChangePasswordPage() {
  const user = useUser();
  const { setSession, signOut } = useAuth();
  const navigate = useNavigate();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const forced = user.must_change_password;

  useEffect(() => {
    document.title = "Choose a new password · ComplyLine";
  }, []);

  const tooShort = next.length > 0 && next.length < MIN_LENGTH;
  const mismatch = confirm.length > 0 && confirm !== next;

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError("");
    if (next.length < MIN_LENGTH) return setError(`Use at least ${MIN_LENGTH} characters.`);
    if (next !== confirm) return setError("The two new passwords do not match.");
    setBusy(true);
    try {
      setSession(await api.post<Session>("/auth/change-password", { current_password: current, new_password: next }));
      toast.success("Password changed");
      navigate("/", { replace: true });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not change the password.");
    } finally {
      setBusy(false);
    }
  }

  function leave() {
    if (forced) {
      signOut();
      navigate("/login", { replace: true });
    } else {
      navigate(-1);
    }
  }

  return (
    <AuthLayout>
      <h1 className="font-serif text-3xl font-semibold tracking-tight text-ink">Choose a new password</h1>
      <p className="mt-2 text-sm text-ink-2">
        {forced
          ? "Your current password has to be replaced before you can continue."
          : `Signed in as ${user.email}.`}
      </p>
      <form onSubmit={onSubmit} className="mt-8 space-y-5" noValidate>
        {error && <Callout tone="danger">{error}</Callout>}
        <Field
          label="Current password"
          hint={forced ? "The password you just signed in with." : undefined}
        >
          <PasswordInput autoComplete="current-password" autoFocus required value={current} onChange={(event) => setCurrent(event.target.value)} />
        </Field>
        <Field
          label="New password"
          hint={`At least ${MIN_LENGTH} characters. A few unrelated words work well.`}
          error={tooShort ? `${MIN_LENGTH - next.length} more characters needed.` : undefined}
        >
          <PasswordInput autoComplete="new-password" required value={next} onChange={(event) => setNext(event.target.value)} />
        </Field>
        <Field label="New password again" error={mismatch ? "This does not match the new password." : undefined}>
          <PasswordInput autoComplete="new-password" required value={confirm} onChange={(event) => setConfirm(event.target.value)} />
        </Field>
        <div className="flex flex-col gap-2 pt-1">
          <Button type="submit" variant="primary" size="lg" loading={busy} disabled={!current || !next || !confirm}>
            Save new password
          </Button>
          <Button size="lg" variant="ghost" onClick={leave}>
            {forced ? "Sign out" : "Cancel"}
          </Button>
        </div>
      </form>
    </AuthLayout>
  );
}
