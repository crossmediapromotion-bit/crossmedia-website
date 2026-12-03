import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "@/lib/api";
import { Section, Empty, act, SimpleList, fmtD } from "./RecordParts";
import { DeclinePicker, DECLINE_REASONS } from "@/components/creator/Assignments";

const reasonLabel = (k) => (DECLINE_REASONS.find(x => x[0] === k) || [k, k])[1];

export function AssignCard({ card, reload }) {
  const [team, setTeam] = useState([]);
  useEffect(() => { api.get("/admin/people/team").then(r => setTeam(r.data)).catch(() => {}); }, []);
  return (
    <div className="flex items-center gap-2 text-sm mt-2" data-testid="record-card-assign">
      <span className="text-slate-500">Assigned team member</span>
      <select className="input-field !py-1 !text-xs !w-56" value={card.assigned_to_id || ""} onChange={e => act(() => api.post(`/admin/people/creators/card/${card.id}/assign`, { admin_id: e.target.value }), "Assigned", reload)} data-testid="record-card-assign-select">
        <option value="">Nobody — reminders go to all admins</option>{team.map(t => <option key={t.id} value={t.id}>{t.name || t.email}</option>)}
      </select>
    </div>
  );
}

function LiveForm({ d, reload }) {
  const [url, setUrl] = useState("");
  const [at, setAt] = useState("");
  const send = () => act(() => api.post(`/admin/promos/${d.id}/live`, { url, posted_at: new Date(at).toISOString() }), "Live link submitted", reload);
  return (
    <span className="inline-flex gap-1 flex-wrap items-center">
      <input className="input-field !py-1 !text-xs !w-56" placeholder="https://instagram.com/reel/…" value={url} onChange={e => setUrl(e.target.value)} data-testid={`live-url-${d.id}`} />
      <input type="datetime-local" className="input-field !py-1 !text-xs !w-48" value={at} onChange={e => setAt(e.target.value)} data-testid={`live-at-${d.id}`} />
      <button disabled={!url || !at} onClick={send} className="text-xs font-bold px-3 py-1.5 rounded-full cm-gradient text-white disabled:opacity-40" data-testid={`live-submit-${d.id}`}>Submit live link</button>
    </span>
  );
}

function DirectForm({ camp, cardId, channelId, label, reload }) {
  const [url, setUrl] = useState("");
  const [at, setAt] = useState("");
  const send = () => act(() => api.post(`/admin/campaigns/${camp.id}/post-direct`, { influencer_id: cardId, channel_id: channelId ?? null, url, posted_at: new Date(at).toISOString() }), "Live link submitted", reload);
  const k = `${camp.id}-${channelId || ""}`;
  return (
    <span className="inline-flex gap-1 flex-wrap items-center">
      {label && <span className="text-xs text-slate-500">{label}</span>}
      <input className="input-field !py-1 !text-xs !w-56" placeholder="https://… live post link" value={url} onChange={e => setUrl(e.target.value)} data-testid={`direct-url-${k}`} />
      <input type="datetime-local" className="input-field !py-1 !text-xs !w-48" value={at} onChange={e => setAt(e.target.value)} data-testid={`direct-at-${k}`} />
      <button disabled={!url || !at} onClick={send} className="text-xs font-bold px-3 py-1.5 rounded-full cm-gradient text-white disabled:opacity-40" data-testid={`direct-submit-${k}`}>Submit live link</button>
    </span>
  );
}

export function Delivery({ d, reload }) {
  if (d.has_login || !d.card) return null;
  const accepted = new Set(d.assignments.filter(a => a.status !== "declined").map(a => a.campaign_id));
  const declined = Object.fromEntries(d.assignments.filter(a => a.status === "declined").map(a => [a.campaign_id, a.decline_reason]));
  const posted = new Set(d.drafts.map(x => x.campaign_id));
  return (
    <Section title="Delivery on the creator's behalf" testid="record-delivery">
      <p className="text-xs text-slate-500 mb-2">This creator has no login. The team accepts the brief, uploads drafts (in Campaign Drafts) and enters the live link. Every step is stamped with your name in the history.</p>
      <SimpleList rows={d.campaigns} empty="Not booked on any campaign yet." testid="delivery-campaigns" cols={[["Campaign", x => x.brief?.song_name || x.id.slice(0, 8)], ["Brief", x => declined[x.id] ? `Declined — ${reasonLabel(declined[x.id])} (private)` : accepted.has(x.id) ? "Accepted" :
        <span className="inline-flex gap-2 flex-wrap items-center"><button className="font-bold text-pink-600" onClick={() => act(() => api.post("/admin/promos/accept-for-creator", { campaign_id: x.id, influencer_id: d.card.id }), "Brief accepted — the 3-day window has started", reload)} data-testid={`delivery-accept-${x.id}`}>Accept brief</button>
        <DeclinePicker testid={`delivery-decline-${x.id}`} onSend={(reason) => act(() => api.post("/admin/promos/decline-for-creator", { campaign_id: x.id, influencer_id: d.card.id, reason }), "Declined — credits returned to the artist", reload)} /></span>],
        ["Draft", x => x.draft_review === false
          ? (posted.has(x.id) ? "Posted directly — no draft" : accepted.has(x.id) ? <span><span className="text-xs font-bold text-emerald-700 mr-2">Post directly — no draft needed</span>{d.assignments.filter(a => a.campaign_id === x.id).map((a, i, all) => <DirectForm key={i} camp={x} cardId={d.card.id} channelId={a.channel_id} label={all.length > 1 ? a.platform : ""} reload={reload} />)}</span> : "Post directly — no draft needed")
          : <Link className="text-pink-600 font-semibold" to="/admin/campaign-drafts">Draft required — upload in Campaign Drafts</Link>]]} />
      <div className="mt-3"><SimpleList rows={d.drafts} empty="" testid="delivery-drafts" cols={[["Draft", x => `${x.campaign_name || ""} · ${x.status}`], ["Uploaded by", x => x.uploaded_by_name || "Creator"],
        ["Live link", x => x.live?.url ? <a className="text-pink-600" href={x.live.url} target="_blank" rel="noreferrer">{x.live.status}</a> : x.status === "approved" ? <LiveForm d={x} reload={reload} /> : "—"]]} /></div>
    </Section>
  );
}

function PayForm({ cardId, row, onDone }) {
  const [f, setF] = useState(row ? { ...row, reason: "" } : { paid_on: new Date().toISOString().slice(0, 10), amount: "", currency: "INR", method: "", reference: "", note: "", reason: "" });
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const save = () => act(() => (row ? api.put(`/admin/people/creators/payments/${row.id}`, { ...f, amount: Number(f.amount) }) : api.post(`/admin/people/creators/card/${cardId}/payments`, { ...f, amount: Number(f.amount) })), row ? "Correction saved" : "Payment recorded", onDone);
  return (
    <div className="flex flex-wrap gap-2 items-center mt-2" data-testid={row ? `pay-fix-form-${row.id}` : "pay-form"}>
      <input type="date" className="input-field !py-1 !text-xs !w-36" value={f.paid_on} onChange={set("paid_on")} data-testid="pay-date" />
      <input className="input-field !py-1 !text-xs !w-24" placeholder="Amount" value={f.amount} onChange={set("amount")} data-testid="pay-amount" />
      <select className="input-field !py-1 !text-xs !w-20" value={f.currency} onChange={set("currency")} data-testid="pay-currency">{["INR", "AED", "GBP", "USD", "CAD", "AUD", "NZD"].map(c => <option key={c}>{c}</option>)}</select>
      <input className="input-field !py-1 !text-xs !w-32" placeholder="Method (UPI, bank…)" value={f.method} onChange={set("method")} data-testid="pay-method" />
      <input className="input-field !py-1 !text-xs !w-36" placeholder="Reference / UTR" value={f.reference} onChange={set("reference")} data-testid="pay-ref" />
      <input className="input-field !py-1 !text-xs !w-40" placeholder="Note" value={f.note} onChange={set("note")} data-testid="pay-note" />
      {row && <input className="input-field !py-1 !text-xs !w-44" placeholder="Why it is corrected" value={f.reason} onChange={set("reason")} data-testid="pay-reason" />}
      <button onClick={save} className="text-xs font-bold px-3 py-1.5 rounded-full cm-gradient text-white" data-testid="pay-save">{row ? "Save correction" : "Record payment"}</button>
    </div>
  );
}

export function Payments({ card }) {
  const [p, setP] = useState(null);
  const [fix, setFix] = useState(null);
  const load = () => api.get(`/admin/people/creators/card/${card.id}/payments`).then(r => setP(r.data)).catch(() => setP(false));
  useEffect(() => { load(); }, [card.id]); // eslint-disable-line
  if (p === false) return null;
  if (!p) return <Section title="Payments made (log)" testid="record-payments"><Empty>Loading…</Empty></Section>;
  const tot = Object.entries(p.fy_totals);
  return (
    <Section title="Payments made (log)" testid="record-payments">
      <div className="text-sm mb-2" data-testid="pay-fy-total">Paid this financial year (from {fmtD(p.fy_start)}): <b>{tot.length ? tot.map(([c, v]) => `${c} ${v.toLocaleString("en-IN")}`).join(" · ") : "nothing yet"}</b></div>
      <p className="text-xs text-slate-400 mb-2">A record of payments made outside the platform. Owner and Finance only. Never shown to artists.</p>
      <SimpleList rows={p.rows} empty="No payments recorded." testid="pay-list" cols={[["Date", x => fmtD(x.paid_on)], ["Amount", x => `${x.currency} ${x.amount.toLocaleString("en-IN")}`], ["Method", x => x.method], ["Ref / UTR", x => x.reference],
        ["Note", x => x.note], ["Recorded by", x => `${x.recorded_by_name}${x.corrections?.length ? ` · corrected ${x.corrections.length}×` : ""}`], ["", x => <button className="text-pink-600 font-bold" onClick={() => setFix(x)} data-testid={`pay-fix-${x.id}`}>Correct</button>]]} />
      {fix ? <PayForm key={fix.id} cardId={card.id} row={fix} onDone={() => { setFix(null); load(); }} /> : <PayForm cardId={card.id} onDone={load} />}
    </Section>
  );
}
