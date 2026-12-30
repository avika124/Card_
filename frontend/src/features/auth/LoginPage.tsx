import { useEffect, useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/feedback";
import { Field, Input } from "@/components/ui/field";
import { api } from "@/lib/api/client";
import { useAuth } from "@/lib/auth";
import { browser } from "@/lib/browser";
import { newBrowserKey } from "@/lib/sso-key";

import { AuthLayout } from "./AuthLayout";
import { PasswordInput } from "./PasswordInput";

export default function LoginPage() {
  const { user, loading, signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [leaving, setLeaving] = useState(false);

  useEffect(() => {
    document.title = "Sign in · ComplyLine";
  }, []);

  if (!loading && user) return <Navigate to="/" replace />;

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await signIn(email.trim(), password);
      const from = (location.state as { from?: string } | null)?.from;
      navigate(from && from !== "/login" ? from : "/", { replace: true });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not sign in.");
    } finally {
      setBusy(false);
    }
  }

  /** Company sign-in: the server says where this address signs in, and the browser goes there. */
  async function companySignIn() {
    setError("");
    if (!email.trim()) {
      setError("Enter your work email first, then choose company sign-in.");
      return;
    }
    setLeaving(true);
    try {
      const { url } = await api.post<{ url: string }>("/auth/sso/start", { email: email.trim(), browser_key_hash: await newBrowserKey() });
      browser.goTo(url);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not start company sign-in.");
      setLeaving(false);
    }
  }

  return (
    <AuthLayout>
      <h1 className="text-2xl font-semibold text-ink">Sign in</h1>
      <p className="mt-2 text-sm text-ink-2">Use your password, or your company account if your organisation has set that up.</p>
      <form onSubmit={onSubmit} className="mt-8 space-y-5" noValidate>
        {error && <Callout tone="danger">{error}</Callout>}
        <Field label="Email">
          <Input
            type="email"
            autoComplete="username"
            autoFocus
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="you@company.com"
            className="h-10"
          />
        </Field>
        <Field label="Password">
          <PasswordInput
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className="h-10 pr-10"
          />
        </Field>
        <Button type="submit" variant="primary" size="lg" className="w-full" loading={busy} disabled={!email || !password}>
          Sign in
        </Button>
        <Button type="button" size="lg" className="w-full" loading={leaving} onClick={companySignIn}>
          Sign in with your company account
        </Button>
      </form>
      <p className="mt-8 text-xs text-ink-3">Forgotten your password? Ask an administrator to reset it.</p>
    </AuthLayout>
  );
}
