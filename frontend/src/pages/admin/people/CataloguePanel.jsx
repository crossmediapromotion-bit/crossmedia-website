import { useEffect, useState } from "react";
import api from "@/lib/api";
import { Section, act } from "./RecordParts";

const STATUS = { live: "Live in catalogue — artists can book", pending: "Pending approval — not in catalogue", declined: "Declined — not in catalogue", paused: "Paused by us — not in catalogue" };

function DeclineForm({ card, reload, onDone }) {
  const [reasons, setReasons] = useState([]);
  const [key, setKey] = useState("");
  const [note, setNote] = useState("");
  const [internal, setInternal] = useState("");
  useEffect(() => { api.get("/admin/catalogue/decline-reasons").then(r => setReasons(r.data)); }, []);
  const msg = reasons.find(r => r.key === key)?.message;
  return (
    <div className="mt-3 space-y-2 rounded-xl border border-slate-200 p-3" data-testid="catalogue-decline-form">
      <select className="input-field text-sm" value={key} onChange={e => setKey(e.target.value)} data-testid="catalogue-decline-reason">
        <option value="">Reason…</option>{reasons.map(r => <option key={r.key} value={r.key}>{r.label}</option>)}
      </select>
      {msg && <div className="text-xs bg-slate-50 rounded p-2" data-testid="catalogue-decline-preview"><b>The creator reads:</b> <span className="whitespace-pre-line">{msg}{note.trim() ? `\n\n${note.trim()}` : ""}</span></div>}
      <input className="input-field text-sm" placeholder="Optional note to the creator" value={note} onChange={e => setNote(e.target.value)} data-testid="catalogue-decline-note" />
      <input className="input-field text-sm" placeholder="Internal reason (private, for our records)" value={internal} onChange={e => setInternal(e.target.value)} data-testid="catalogue-decline-internal" />
      <button disabled={!key} className="text-xs font-bold px-3 py-1.5 rounded-full bg-rose-600 text-white disabled:opacity-40" data-testid="catalogue-decline-send"
        onClick={() => act(() => api.post(`/admin/people/creators/card/${card.id}/decline`, { reason_key: key, note, internal_reason: internal }), "Declined — creator told", () => { onDone(); reload(); })}>Decline and tell the creator</button>
    </div>
  );
}

function PendingCardChanges({ card, reload }) {
  const p = Object.entries(card.pending_changes || {}).filter(([, v]) => v);
  if (!p.length) return null;
  const show = (f, v) => f === "photo" ? <img src={v} alt="" className="inline w-10 h-10 rounded object-cover" /> : f === "channels" ? `${(v || []).length} channel(s)` : Array.isArray(v) ? v.join(", ") : String(v ?? "—");
  return (
    <div className="mt-3 space-y-1" data-testid="catalogue-pending-changes">
      <div className="text-xs font-bold text-slate-500 uppercase">Waiting for approval — artists still see the approved version</div>
      {p.map(([f, v]) => (
        <div key={f} className="flex items-center gap-2 text-sm flex-wrap">{f}: {show(f, v.old ?? (f === "photo" ? card.photo_url || card.profile_image : card[f]))} → <b>{show(f, v.new)}</b>
          <button className="text-xs font-bold text-emerald-700" onClick={() => act(() => api.post(`/admin/people/creators/card/${card.id}/changes/${f}?approve_it=true`), "Approved", reload)} data-testid={`card-change-approve-${f}`}>Approve</button>
          <button className="text-xs font-bold text-red-600" onClick={() => act(() => api.post(`/admin/people/creators/card/${card.id}/changes/${f}?approve_it=false`), "Rejected", reload)} data-testid={`card-change-reject-${f}`}>Reject</button>
        </div>
      ))}
    </div>
  );
}

export function CataloguePanel({ d, reload }) {
  const c = d.card;
  const [declining, setDeclining] = useState(false);
  const [pauseWhy, setPauseWhy] = useState("");
  const gaps = d.approval_check || [];
  const st = c?.catalogue_status || "pending";
  return (
    <Section title="Influencer Marketing catalogue" testid="record-catalogue">
      <div className="text-sm font-semibold" data-testid="catalogue-status">{STATUS[st] || st}</div>
      {c?.pause && st === "paused" && <div className="text-xs text-slate-500">Paused {c.pause.at?.slice(0, 10)} by {c.pause.by}: {c.pause.reason}</div>}
      {c?.decline && st === "declined" && <div className="text-xs text-slate-500" data-testid="catalogue-decline-record">Declined {c.decline.at?.slice(0, 10)} by {c.decline.by}. Internal: {c.decline.internal_reason}. Sent: “{c.decline.message_sent}”</div>}
      {st !== "live" && st !== "paused" && (
        <div className="mt-2 flex flex-wrap gap-2 items-center">
          <button disabled={!c || gaps.length > 0} className="text-xs font-bold px-3 py-1.5 rounded-full cm-gradient text-white disabled:opacity-40" data-testid="catalogue-approve"
            onClick={() => act(() => api.post(`/admin/people/creators/card/${c.id}/approve`), "Approved — live in the catalogue", reload)}>Approve</button>
          {c && st !== "declined" && <button className="text-xs font-bold text-rose-600" onClick={() => setDeclining(!declining)} data-testid="catalogue-decline-open">Decline…</button>}
        </div>
      )}
      {st !== "live" && st !== "paused" && gaps.length > 0 && <div className="text-xs text-red-600 font-semibold mt-1" data-testid="catalogue-missing">Cannot approve: {gaps.join(", ")}</div>}
      {declining && c && <DeclineForm card={c} reload={reload} onDone={() => setDeclining(false)} />}
      {st === "live" && (
        <div className="mt-2 flex gap-2 flex-wrap items-center">
          <input className="input-field !py-1 text-sm !w-64" placeholder="Reason for pausing" value={pauseWhy} onChange={e => setPauseWhy(e.target.value)} data-testid="catalogue-pause-reason" />
          <button disabled={!pauseWhy.trim()} className="text-xs font-bold px-3 py-1.5 rounded-full border border-slate-300 disabled:opacity-40" data-testid="catalogue-pause"
            onClick={() => act(() => api.post(`/admin/people/creators/card/${c.id}/pause`, { reason: pauseWhy }), "Paused — removed from the catalogue. Running campaigns carry on.", reload)}>Pause in catalogue</button>
        </div>
      )}
      {st === "paused" && <button className="mt-2 text-xs font-bold px-3 py-1.5 rounded-full cm-gradient text-white" data-testid="catalogue-resume"
        onClick={() => act(() => api.post(`/admin/people/creators/card/${c.id}/resume`), "Back in the catalogue", reload)}>Put back in catalogue</button>}
      {c && <PendingCardChanges card={c} reload={reload} />}
    </Section>
  );
}
