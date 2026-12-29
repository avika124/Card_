import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";

import { Callout, PageLoading } from "@/components/ui/feedback";
import { textLink } from "@/components/ui/section";
import { useAuth } from "@/lib/auth";

import { AuthLayout } from "./AuthLayout";

/**
 * Where the identity provider's sign-in ends up. The server puts a one-time code (or the
 * reason it failed) after the "#" of the address, which browsers never send anywhere.
 */
export default function SsoReturnPage() {
  const { user, completeSso } = useAuth();
  const navigate = useNavigate();
  const [answer] = useState(() => new URLSearchParams(window.location.hash.replace(/^#/, "")));
  const code = answer.get("code");
  const [error, setError] = useState(answer.get("error") ?? (code ? "" : "That sign-in link is not complete. Start again."));
  const started = useRef(false);

  useEffect(() => {
    document.title = "Signing in · ComplyLine";
    // The code works once: take it out of the address and the history before using it.
    window.history.replaceState(null, "", window.location.pathname);
    if (!code || started.current) return;
    started.current = true;
    completeSso(code)
      .then(() => navigate("/", { replace: true }))
      .catch((cause: unknown) => setError(cause instanceof Error ? cause.message : "Could not sign in."));
  }, [code, completeSso, navigate]);

  if (user && !code) return <Navigate to="/" replace />;
  if (!error) return <PageLoading label="Signing you in" />;

  return (
    <AuthLayout>
      <h1 className="font-serif text-3xl font-semibold tracking-tight text-ink">Sign-in did not complete</h1>
      <Callout tone="danger" className="mt-6">
        {error}
      </Callout>
      <p className="mt-6 text-sm">
        <Link to="/login" className={textLink}>
          Back to sign in
        </Link>
      </p>
    </AuthLayout>
  );
}
