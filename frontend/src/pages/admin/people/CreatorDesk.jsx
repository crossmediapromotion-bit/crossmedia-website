import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { ChevronLeft, ChevronRight, ArrowLeft } from "lucide-react";
import api, { formatErr } from "@/lib/api";
import { fmtDateTime } from "@/lib/dates";
import { InstagramLink } from "@/components/InstagramLink";
import { CreatorAvatar } from "@/components/creator/CreatorAvatar";
import { fmtK } from "@/lib/counts";

export const NAV_KEY = "cm_creator_nav";
const nav0 = () => { try { return JSON.parse(sessionStorage.getItem(NAV_KEY)) || null; } catch { return null; } };
const inr = (v) => (v || v === 0 ? `₹${Math.round(v).toLocaleString("en-IN")}` : "—");
const compact = fmtK;
const err = (e) => toast.error(formatErr(e.response?.data?.detail));

export function useCreatorNav(here) {
  const go = useNavigate();
  const n = nav0();
  const i = n ? n.paths.indexOf(here) : -1;
  const to = (j) => { if (n && n.paths[j]) { sessionStorage.setItem(NAV_KEY, JSON.stringify({ ...n, key: n.keys?.[j] })); go(n.paths[j]); } };
  const back = () => { if (n) { sessionStorage.setItem(NAV_KEY, JSON.stringify({ ...n, restore: true, key: n.keys?.[i] ?? n.key })); go(n.back); } else go("/admin/creators"); };
  return { i, total: n?.paths.length || 0, prev: () => to(i - 1), next: () => to(i + 1), back, hasPrev: i > 0, hasNext: n && i >= 0 && i < n.paths.length - 1 };
}

export function NavBar({ nav }) {
  useEffect(() => {
    const k = (e) => { if (["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName)) return; if (e.key === "ArrowLeft" && nav.hasPrev) nav.prev(); if (e.key === "ArrowRight" && nav.hasNext) nav.next(); };
    window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k);
  }, [nav]);
  return (
    <div className="flex items-center gap-3 flex-wrap sticky top-0 z-20 bg-white/95 backdrop-blur py-2" data-testid="creator-nav">
      <button onClick={nav.back} className="text-sm font-semibold text-pink-600 inline-flex items-center gap-1" data-testid="creator-nav-back"><ArrowLeft className="w-4 h-4" /> Back to Creators</button>
      {nav.i >= 0 && <span className="text-sm text-slate-600 font-semibold" data-testid="creator-nav-count">{nav.i + 1} of {nav.total}</span>}
      <div className="ml-auto flex gap-2">
        <button onClick={nav.prev} disabled={!nav.hasPrev} className="btn-outline text-xs disabled:opacity-30" data-testid="creator-nav-prev"><ChevronLeft className="w-3.5 h-3.5" /> Previous</button>
        <button onClick={nav.next} disabled={!nav.hasNext} className="btn-outline text-xs disabled:opacity-30" data-testid="creator-nav-next">Next <ChevronRight className="w-3.5 h-3.5" /></button>
      </div>
    </div>
  );
}

const CHIP = { live: ["Approved", "bg-emerald-100 text-emerald-800"], paused: ["Approved · paused", "bg-slate-100 text-slate-700"], declined: ["Rejected", "bg-red-100 text-red-700"] };

function RejectBox({ cid, onDone }) {
  const [rs, setRs] = useState([]);
  const [k, setK] = useState("");
  const [note, setNote] = useState("");
  useEffect(() => { api.get("/admin/catalogue/decline-reasons").then(r => setRs(r.data)); }, []);
  const go = () => api.post(`/admin/people/creators/card/${cid}/decline`, { reason_key: k, note, internal_reason: "" }).then(() => { toast.success("Rejected"); onDone(); }).catch(err);
  return (
    <div className="rounded-xl border border-red-200 bg-red-50 p-3 space-y-2" data-testid="desk-reject-box">
      <select className="input-field text-sm" value={k} onChange={e => setK(e.target.value)} data-testid="desk-reject-reason"><option value="">Pick a reason</option>{rs.map(r => <option key={r.key} value={r.key}>{r.label}</option>)}</select>
      {k && <div className="text-xs text-slate-600">Creator sees: {rs.find(r => r.key === k)?.message}</div>}
      <input className="input-field text-sm" placeholder="Optional note to the creator" value={note} onChange={e => setNote(e.target.value)} />
      <button disabled={!k} onClick={go} className="text-xs font-bold px-3 py-1.5 rounded-full bg-red-600 text-white disabled:opacity-40" data-testid="desk-reject-confirm">Reject and open next</button>
    </div>
  );
}

export function CreatorDesk({ d, reload, nav, onBonus }) {
  const c = d.card || {}, row = d.row || {};
  const [desk, setDesk] = useState(null);
  const [pay, setPay] = useState("");
  const [cr, setCr] = useState(null);
  const [box, setBox] = useState(null);
  const [offer, setOffer] = useState({ inr: "", note: "" });
  const [brk, setBrk] = useState(false);
  const load = () => c.id && api.get(`/admin/people/creators/card/${c.id}/desk`).then(r => { setDesk(r.data); setPay(String(Math.round(r.data.agreed_inr || r.data.asked_inr || "") || "")); });
  useEffect(() => { load(); }, [c.id]); // eslint-disable-line
  useEffect(() => { const v = Number(pay); if (!v) { setCr(null); return; } const t = setTimeout(() => api.get("/admin/people/creators/card/quote-credits", { params: { inr: v } }).then(r => setCr(r.data.credits)), 250); return () => clearTimeout(t); }, [pay]);
  if (!c.id) return null;
  if (!desk) return <div className="text-slate-400 text-sm">Loading…</div>;
  const after = () => { reload(); load(); if (nav.hasNext) nav.next(); };
  const approve = (v) => api.post(`/admin/people/creators/card/${c.id}/approve-at`, { inr: v }).then(() => { toast.success(`Approved at ${inr(v)} — live in the roster`); after(); }).catch(err);
  const sendOffer = () => api.post(`/admin/people/creators/card/${c.id}/offer`, { inr: Number(offer.inr), note: offer.note }).then(r => { toast.success(r.data.notified ? "Offer sent — creator notified in the app and by email" : "Offer recorded (managed creator — no login to notify)"); setBox(null); load(); reload(); }).catch(err);
  const followers = c.followers || c.imported_followers;
  const chip = CHIP[c.catalogue_status] || ["In discussion", "bg-amber-100 text-amber-800"];
  const done = ["live", "paused"].includes(c.catalogue_status);
  const missing = desk.missing.filter(m => m !== "a rate");
  const w = desk.working;
  return (
    <div className="space-y-4" data-testid="creator-desk">
      {desk.rejected_before.length > 0 && <div className="rounded-xl border-2 border-red-300 bg-red-50 p-3 text-sm text-red-900" data-testid="desk-rejected-before">
        <b>We rejected this handle before:</b> {desk.rejected_before.map(x => `${fmtDateTime(x.at)} by ${x.by} — ${x.reason}`).join(" · ")}</div>}
      <div className="card p-5 grid md:grid-cols-[minmax(0,1fr)_auto] gap-4">
        <div className="flex items-center gap-4 min-w-0">
          <CreatorAvatar name={c.name} src={c.photo_url || c.profile_image} size={88} />
          <div className="min-w-0">
            <div className="text-2xl font-heading font-extrabold text-slate-900 truncate" data-testid="desk-name">{c.name}</div>
            <div className="flex items-center gap-2 text-slate-600"><InstagramLink handle={c.handle || c.instagram} size={24} showHandle testid="desk-instagram" /></div>
            <div className="text-sm text-slate-500 mt-1">{compact(followers)} followers · {row.city || c.imported_location || "city —"} · {(c.content_types || [c.primary_category || c.imported_primary_category]).filter(Boolean).join(", ") || "content type —"}</div>
            <span className={`inline-block mt-2 text-xs font-bold px-2.5 py-1 rounded-full ${chip[1]}`} data-testid="desk-status">{chip[0]}{desk.waiting_on === "creator" && !done ? " · waiting on creator" : ""}</span>
          </div>
        </div>
        <div className="flex md:flex-col gap-2 flex-wrap md:items-stretch md:sticky md:top-14 self-start">
          <button disabled={done || !!missing.length || !desk.asked_inr} onClick={() => approve(desk.asked_inr)} className="btn-primary text-xs justify-center disabled:opacity-40" data-testid="desk-approve-asked">Approve at {inr(desk.asked_inr)}</button>
          {Number(pay) !== desk.asked_inr && <button disabled={done || !!missing.length || !Number(pay)} onClick={() => approve(Number(pay))} className="text-xs font-bold px-3 py-2 rounded-full bg-emerald-600 text-white disabled:opacity-40" data-testid="desk-approve-pay">Approve at {inr(Number(pay))}</button>}
          <button onClick={() => setBox(box === "offer" ? null : "offer")} disabled={done} className="btn-outline text-xs justify-center disabled:opacity-40" data-testid="desk-negotiate">Negotiate</button>
          <button onClick={() => setBox(box === "reject" ? null : "reject")} disabled={c.catalogue_status === "declined"} className="text-xs font-bold px-3 py-2 rounded-full border border-red-200 text-red-600 disabled:opacity-40" data-testid="desk-reject">Reject</button>
          <button onClick={onBonus} className="btn-outline text-xs justify-center" data-testid="desk-bonus">Add bonus</button>
        </div>
        {missing.length > 0 && !done && <div className="md:col-span-2 text-sm font-semibold text-red-700" data-testid="desk-missing">Approve is off until these exist: {missing.join(", ")}</div>}
        {box === "offer" && <div className="md:col-span-2 rounded-xl border border-sky-200 bg-sky-50 p-3 flex flex-wrap gap-2 items-center" data-testid="desk-offer-box">
          <input type="number" className="input-field text-sm w-36" placeholder="Our figure ₹" value={offer.inr} onChange={e => setOffer({ ...offer, inr: e.target.value })} data-testid="desk-offer-inr" />
          <input className="input-field text-sm flex-1 min-w-[200px]" placeholder="Note to the creator" value={offer.note} onChange={e => setOffer({ ...offer, note: e.target.value })} data-testid="desk-offer-note" />
          <button disabled={!Number(offer.inr)} onClick={sendOffer} className="text-xs font-bold px-3 py-2 rounded-full bg-sky-600 text-white disabled:opacity-40" data-testid="desk-offer-send">Send offer</button></div>}
        {box === "reject" && <div className="md:col-span-2"><RejectBox cid={c.id} onDone={after} /></div>}
      </div>
      <div className="card p-5 grid sm:grid-cols-4 gap-4" data-testid="desk-rate">
        <div><div className="text-xs font-bold uppercase tracking-widest text-slate-500">They asked</div><div className="text-2xl font-extrabold font-mono text-slate-900" data-testid="desk-asked">{inr(desk.asked_inr)}</div></div>
        <div><div className="text-xs font-bold uppercase tracking-widest text-slate-500">We pay</div><input type="number" className="input-field text-xl font-mono font-bold mt-1 w-36" value={pay} onChange={e => setPay(e.target.value)} data-testid="desk-pay" /></div>
        <div><div className="text-xs font-bold uppercase tracking-widest text-slate-500">Artist pays</div><div className="text-2xl font-extrabold font-mono cm-gradient-text" data-testid="desk-credits">{cr ? `${cr} credits` : "—"}</div></div>
        <div><div className="text-xs font-bold uppercase tracking-widest text-slate-500">Followers</div><div className="text-2xl font-extrabold font-mono text-slate-900" data-testid="desk-followers">{compact(followers)}</div>
          {followers && Number(pay) ? <div className="text-xs text-slate-500">₹{Math.round(Number(pay) / (followers / 1000)).toLocaleString("en-IN")} per 1K followers</div> : null}</div>
      </div>
      <div className="card p-5" data-testid="desk-working">
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3 text-sm">
          {[["Promos done", w.done], ["On time", w.on_time], ["Not completed", w.not_completed], ["Total earned", w.earned], ["Withdrawn", w.withdrawn], ["Available", w.available], ["On hold", w.on_hold]].map(([k, v]) => (
            <button key={k} type="button" onClick={() => k === "Not completed" && setBrk(!brk)} className={`text-left ${k === "Not completed" ? "cursor-pointer" : "cursor-default"}`} data-testid={`desk-fig-${k.toLowerCase().replace(/ /g, "-")}`}>
              <div className="text-xs text-slate-500">{k}{k === "Not completed" ? " ▾" : ""}</div><div className="text-lg font-bold font-mono text-slate-900">{v ?? 0}</div></button>))}
        </div>
        {brk && <div className="mt-3 text-sm text-slate-700" data-testid="desk-breakdown">{Object.entries(w.breakdown).map(([k, v]) => `${k}: ${v}`).join(" · ")} — only expired and post removed early count against a creator.</div>}
      </div>
      <div className="card p-5" data-testid="desk-discussion">
        <div className="font-heading font-bold text-slate-900 mb-2">Discussion</div>
        {!desk.discussion.length && <div className="text-sm text-slate-400">No offers or replies yet.</div>}
        {desk.discussion.map((x, i) => <div key={i} className="grid grid-cols-[150px_minmax(0,1fr)_auto] gap-3 text-sm py-1.5 border-b border-slate-100 last:border-0"><span className="text-slate-500">{fmtDateTime(x.at)}</span><span className="text-slate-900 font-medium break-words">{x.text}</span><span className="text-slate-500">{x.who}</span></div>)}
      </div>
    </div>
  );
}
