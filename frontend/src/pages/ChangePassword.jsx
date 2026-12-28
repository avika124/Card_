import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";

const MIN_LENGTH = 12;

export default function ChangePassword() {
  const { user, setSession, logout } = useAuth();
  const navigate = useNavigate();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const forced = !!user?.must_change_password;

  async function onSubmit(e) {
    e.preventDefault();
    setError("");
    if (next.length < MIN_LENGTH) return setError(`Use at least ${MIN_LENGTH} characters.`);
    if (next !== confirm) return setError("The two new passwords do not match.");
    setBusy(true);
    try {
      const data = await api.post("/auth/change-password", { current_password: current, new_password: next });
      setSession(data.token, data.user);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function cancel() {
    if (forced) {
      logout();
      navigate("/login", { replace: true });
    } else {
      navigate(-1);
    }
  }

  return (
    <div className="login-shell">
      <div className="login-card">
        <div style={{ marginBottom: 20 }}>
          <h1 style={{ marginBottom: 4, fontSize: 22 }}>Choose a new password</h1>
          <p className="muted">
            {forced
              ? "Your current password has to be replaced before you can continue."
              : `Signed in as ${user?.email}.`}
          </p>
        </div>
        {error && <div className="alert alert-error">{error}</div>}
        <form onSubmit={onSubmit}>
          <div className="field">
            <label>Current password</label>
            <input type="password" autoComplete="current-password" value={current}
                   onChange={(e) => setCurrent(e.target.value)} required />
          </div>
          <div className="field">
            <label>New password</label>
            <input type="password" autoComplete="new-password" value={next}
                   onChange={(e) => setNext(e.target.value)} required />
            <div className="muted" style={{ marginTop: 4 }}>
              At least {MIN_LENGTH} characters. A few unrelated words work well.
            </div>
          </div>
          <div className="field">
            <label>New password again</label>
            <input type="password" autoComplete="new-password" value={confirm}
                   onChange={(e) => setConfirm(e.target.value)} required />
          </div>
          <button className="btn-primary" style={{ width: "100%" }} disabled={busy} type="submit">
            {busy ? "Saving…" : "Save new password"}
          </button>
          <button type="button" style={{ width: "100%", marginTop: 8 }} onClick={cancel}>
            {forced ? "Sign out" : "Cancel"}
          </button>
        </form>
      </div>
    </div>
  );
}
