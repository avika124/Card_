import { useState } from "react";
import { api } from "../api/client";

const STATUS_COLOR = {
  EXCEEDS_CAP: "#c0392b",
  NEAR_CAP: "#e67e22",
  UNVERIFIED: "#e67e22",
  BELOW_MARKET: "#2980b9",
  GAP: "#2980b9",
  AT_CAP: "#7f8c8d",
  AT_MARKET: "#7f8c8d",
  ABOVE_MARKET: "#7f8c8d",
};

export default function Revenue() {
  const [text, setText] = useState("");
  const [accounts, setAccounts] = useState(100000);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function analyze() {
    setError("");
    setBusy(true);
    setResult(null);
    try {
      const data = await api.post("/revenue/analyze", { text, accounts: Number(accounts) });
      setResult(data);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const usd = (v) => (typeof v === "number" ? "$" + v.toLocaleString() : v);

  return (
    <div>
      <h2>💵 Revenue &amp; Pricing Analysis</h2>
      <p className="muted">
        Deterministic — regex extraction and fixed regulatory constants, no AI in the math.
        Every finding carries its citation.
      </p>

      <div className="field">
        <label>Offer / disclosure text (Schumer box, terms, fee schedule)</label>
        <textarea
          rows={10}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Paste the card offer or Schumer box text here…"
        />
      </div>
      <div className="row" style={{ alignItems: "flex-end", gap: 12 }}>
        <div className="field" style={{ maxWidth: 220 }}>
          <label>Portfolio size (accounts)</label>
          <input
            type="number"
            value={accounts}
            min={1}
            onChange={(e) => setAccounts(e.target.value)}
          />
        </div>
        <button className="btn-primary" disabled={busy || !text.trim()} onClick={analyze}>
          {busy ? "Analyzing…" : "Analyze"}
        </button>
      </div>

      {error && <div className="alert alert-error" style={{ marginTop: 16 }}>{error}</div>}

      {result && (
        <div style={{ marginTop: 20 }}>
          <div className="stat-grid">
            <div className="card"><div className="muted">Tier</div><strong>{result.tier}</strong></div>
            <div className="card"><div className="muted">Findings</div><strong>{result.summary.findings}</strong></div>
            <div className="card"><div className="muted">Violations</div><strong style={{ color: "#c0392b" }}>{result.summary.violations}</strong></div>
            <div className="card"><div className="muted">Quantified upside</div><strong>{usd(result.summary.quantified_upside_usd)}/yr</strong></div>
          </div>

          <p className="muted" style={{ fontSize: 12, marginTop: 8 }}>
            Initial credit line used for the 25% cap test:{" "}
            {result.initial_credit_line ? usd(result.initial_credit_line) : "NOT FOUND — cap unverifiable"}
            {" · "}assumes {Number(result.accounts_assumed).toLocaleString()} accounts
          </p>

          {result.findings.map((f, i) => (
            <div className="card" key={i} style={{ borderLeft: `4px solid ${STATUS_COLOR[f.status] || "#7f8c8d"}`, marginTop: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                <strong>{f.item}</strong>
                <span style={{ color: STATUS_COLOR[f.status] || "#7f8c8d", fontWeight: 700, fontSize: 12 }}>
                  {f.status}{f.annual_impact_usd ? ` · ~${usd(f.annual_impact_usd)}/yr` : ""}
                </span>
              </div>
              <div className="muted" style={{ fontSize: 13, marginTop: 4 }}>current: {f.current_value}</div>
              <div className="muted" style={{ fontSize: 13 }}>benchmark: {f.benchmark}</div>
              <div className="muted" style={{ fontSize: 13 }}>ceiling: {f.regulatory_max}</div>
              <div style={{ fontSize: 13, marginTop: 4 }}>{f.revenue_opportunity}</div>
              <div style={{ fontSize: 13, marginTop: 4 }}><strong>Action:</strong> {f.recommendation}</div>
              {f.impact_note && <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>{f.impact_note}</div>}
              {f.risk && <div className="alert alert-error" style={{ fontSize: 12, marginTop: 6 }}>⚠️ {f.risk}</div>}
            </div>
          ))}

          <div className="alert alert-info" style={{ fontSize: 12, marginTop: 14 }}>{result.disclaimer}</div>
        </div>
      )}
    </div>
  );
}
