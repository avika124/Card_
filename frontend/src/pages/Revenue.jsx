import { useCallback, useEffect, useState } from "react";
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

const TIER_LABEL = { no_fee: "No fee", mid_fee: "Mid fee", premium: "Premium", super_premium: "Super premium" };
const CARD_STATUS = {
  ok: { label: "Read", color: "#27ae60" },
  partial: { label: "Partly read", color: "#e67e22" },
  failed: { label: "Not read", color: "#c0392b" },
};
const when = (iso) => (iso ? new Date(iso).toLocaleString() : "never");

function MarketPanel() {
  const [market, setMarket] = useState(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(false);

  const load = useCallback(async () => {
    try {
      setMarket(await api.get("/revenue/market"));
      setError("");
    } catch (e) {
      setError(e.message);
    }
  }, []);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (!market?.refreshing) return undefined;
    const t = setTimeout(load, 4000);
    return () => clearTimeout(t);
  }, [market, load]);

  async function refresh() {
    try {
      await api.post("/revenue/market/refresh", {});
      setMarket((m) => ({ ...(m || {}), refreshing: true }));
    } catch (e) {
      setError(e.message);
    }
  }

  const src = market?.source;
  const cards = market?.cards || [];
  const live = src?.mode === "live";

  return (
    <div className="card" style={{ marginBottom: 16 }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
        <div>
          <strong>Market benchmarks: </strong>
          <span style={{ color: live ? "#27ae60" : "#7f8c8d", fontWeight: 700 }}>
            {!market ? "loading…" : live ? "live competitor pricing" : "built-in table (no live data yet)"}
          </span>
          <div className="muted" style={{ fontSize: 12 }}>
            {live
              ? `${src.cards_read} of ${src.cards_configured} competitor pages read · as of ${when(src.as_of)}`
              : "Refresh to read competitors' public product pages."}
          </div>
        </div>
        <div className="row" style={{ gap: 8 }}>
          {cards.length > 0 && <button onClick={() => setOpen((o) => !o)}>{open ? "Hide sources" : "Show sources"}</button>}
          <button onClick={refresh} disabled={!market || market.refreshing}>
            {market?.refreshing ? "Reading competitor pages…" : "Refresh market data"}
          </button>
        </div>
      </div>
      {error && <div className="alert alert-error" style={{ marginTop: 10, fontSize: 12 }}>{error}</div>}

      {open && cards.length > 0 && (
        <div style={{ marginTop: 12, overflowX: "auto" }}>
          <table style={{ width: "100%", fontSize: 13, borderCollapse: "collapse" }}>
            <thead>
              <tr style={{ textAlign: "left" }}>
                <th>Card</th><th>Tier</th><th>Purchase APR</th><th>Annual fee</th><th>Flat cash back</th><th>Status</th><th>Fetched</th>
              </tr>
            </thead>
            <tbody>
              {cards.map((c) => {
                const st = CARD_STATUS[c.status] || CARD_STATUS.failed;
                return (
                  <tr key={c.card_key} style={{ borderTop: "1px solid #eee" }}>
                    <td><a href={c.source_url} target="_blank" rel="noreferrer">{c.card_name}</a></td>
                    <td>{TIER_LABEL[c.tier] || c.tier}</td>
                    <td title={c.evidence?.purchase_apr || ""}>
                      {c.purchase_apr_low != null ? `${c.purchase_apr_low}%–${c.purchase_apr_high}%` : "—"}
                    </td>
                    <td title={c.evidence?.annual_fee || ""}>{c.annual_fee != null ? `$${c.annual_fee}` : "—"}</td>
                    <td title={c.evidence?.base_rewards_rate || ""}>{c.base_rewards_rate != null ? `${c.base_rewards_rate}%` : "—"}</td>
                    <td style={{ color: st.color }} title={c.error || ""}>{st.label}{c.error ? " ⓘ" : ""}</td>
                    <td className="muted">{when(c.fetched_at)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <div className="muted" style={{ fontSize: 12, marginTop: 8 }}>
            Hover a value to see the page text it was read from. {src?.note}
          </div>
        </div>
      )}
    </div>
  );
}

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
        Every finding carries its citation. Market benchmarks are read from competitors&apos; public pages.
      </p>

      <MarketPanel />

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
            {" · "}market benchmarks:{" "}
            {result.benchmark_source?.mode === "live"
              ? `live competitor pricing as of ${when(result.benchmark_source.as_of)}`
              : "built-in table"}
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
