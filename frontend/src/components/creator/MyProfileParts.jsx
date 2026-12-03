import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2 } from "lucide-react";
import api, { formatErr } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { PhoneE164Input, isValidE164, phoneErrorFor } from "@/components/phone/PhoneInput";

const AV = [["available", "Available"], ["busy", "Busy"], ["not_taking_work", "Not taking work"]];
const err = (e) => toast.error(formatErr(e.response?.data?.detail));

export function Completeness({ c }) {
  return (
    <div className="rounded-2xl border border-[#EDEDF0] bg-white p-5" data-testid="profile-completeness">
      <div className="flex justify-between text-sm font-bold text-slate-900"><span>Your profile is {c.pct}% complete</span></div>
      <div className="h-2 bg-slate-100 rounded-full mt-2"><div className="h-2 cm-gradient rounded-full" style={{ width: `${c.pct}%` }} /></div>
      {c.missing.length > 0 && <div className="text-xs text-slate-600 mt-2" data-testid="profile-missing">Missing: {c.missing.join(", ")}. Incomplete profiles get fewer bookings.</div>}
    </div>
  );
}

export function DetailsForm({ p, onSaved }) {
  const [f, setF] = useState({ name: p.name || "", bio: p.bio || "", city: p.city || "", state: p.state || "", languages: (p.languages || []).join(", "),
    content_types: p.content_types || [], contact_email: p.contact_email || p.email || "", phone: p.phone || "" });
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const toggle = (c) => setF({ ...f, content_types: f.content_types.includes(c) ? f.content_types.filter(x => x !== c) : [...f.content_types, c] });
  const { refresh } = useAuth();
  const save = async () => {
    if (f.phone && !isValidE164(f.phone)) return toast.error(phoneErrorFor(f.phone));
    try { await api.put("/creator/my-profile", { ...f, languages: f.languages.split(",").map(x => x.trim()).filter(Boolean) }); toast.success("Saved — live now"); onSaved(); refresh(); }
    catch (e) { err(e); }
  };
  const In = (k, l) => <label className="text-xs font-bold text-slate-500 uppercase">{l}<input className="input-field mt-1 normal-case font-normal" value={f[k]} onChange={set(k)} data-testid={`mp-${k}`} /></label>;
  return (
    <div className="rounded-2xl border border-[#EDEDF0] bg-white p-5 space-y-3" data-testid="mp-details">
      <div className="grid md:grid-cols-2 gap-3">{In("name", "Display name")}{In("languages", "Languages (comma separated)")}{In("city", "City")}{In("state", "State")}{In("contact_email", "Contact email")}
        <div className="text-xs font-bold text-slate-500 uppercase">Phone
          <PhoneE164Input value={f.phone} onChange={v => setF(s => ({ ...s, phone: v }))} testid="mp-phone" className="mt-1 normal-case font-normal" />
          {!f.phone && <div className="text-xs text-amber-700 mt-1 normal-case font-medium" data-testid="mp-phone-missing">Please add your phone number</div>}
        </div></div>
      <label className="text-xs font-bold text-slate-500 uppercase block">Bio / about<textarea rows={3} maxLength={1000} className="input-field mt-1 normal-case font-normal" value={f.bio} onChange={set("bio")} data-testid="mp-bio" /></label>
      <div><div className="text-xs font-bold text-slate-500 uppercase mb-1">Content type</div>
        <div className="flex flex-wrap gap-2">{p.content_type_options.map(c => <button type="button" key={c} onClick={() => toggle(c)} className={`chip ${f.content_types.includes(c) ? "active" : ""}`} data-testid={`mp-ct-${c}`}>{c}</button>)}</div></div>
      <button onClick={save} className="btn-primary" data-testid="mp-save">Save details</button>
    </div>
  );
}

export function ChannelsForm({ p, onSaved }) {
  const [rows, setRows] = useState(p.channels.map(c => ({ ...c, followers: c.followers_pending ?? c.followers ?? "" })));
  const upd = (i, k, v) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
  const save = async () => {
    try { await api.put("/creator/my-profile/channels", rows.map(r => ({ id: r.id, platform: r.platform, handle: r.handle, url: r.url || "", followers: r.followers === "" ? null : +r.followers }))); toast.success("Channels saved"); onSaved(); }
    catch (e) { err(e); }
  };
  return (
    <div className="rounded-2xl border border-[#EDEDF0] bg-white p-5 space-y-3" data-testid="mp-channels">
      <div className="font-heading font-bold text-slate-900">Channels</div>
      <div className="text-xs text-slate-500">Small follower increases go live straight away. Big jumps and first entries are checked by our team first. Artists can only book a channel once our team has enabled it.</div>
      {rows.map((r, i) => (
        <div key={r.id || i} className="grid md:grid-cols-[130px_1fr_1fr_120px_auto] gap-2 items-center" data-testid={`mp-channel-${i}`}>
          <select className="input-field" value={r.platform} disabled={!!r.id} onChange={e => upd(i, "platform", e.target.value)} data-testid={`mp-ch-platform-${i}`}>{p.platforms.map(x => <option key={x}>{x}</option>)}</select>
          <input className="input-field" placeholder="@handle" value={r.handle} onChange={e => upd(i, "handle", e.target.value)} data-testid={`mp-ch-handle-${i}`} />
          <input className="input-field" placeholder="Link" value={r.url || ""} onChange={e => upd(i, "url", e.target.value)} data-testid={`mp-ch-url-${i}`} />
          <input className="input-field" type="number" placeholder="Followers" value={r.followers} onChange={e => upd(i, "followers", e.target.value)} data-testid={`mp-ch-followers-${i}`} />
          {!r.id ? <button onClick={() => setRows(rows.filter((_, j) => j !== i))} aria-label="Remove"><Trash2 className="w-4 h-4 text-slate-400" /></button> : <span />}
          <div className="md:col-span-5 text-[11px] text-slate-500" data-testid={`mp-ch-note-${i}`}>
            {r.followers_pending ? `New follower count ${Number(r.followers_pending).toLocaleString("en-IN")} is waiting for our team; artists still see ${r.followers_updated_at ? "the previous figure" : "no figure"}. ` : ""}
            {r.id ? (r.bookable ? "Bookable by artists." : "Shown on your profile — not bookable until our team enables it.") : ""}
          </div>
        </div>
      ))}
      <div className="flex gap-2">
        <button onClick={() => setRows([...rows, { platform: "YouTube", handle: "", url: "", followers: "" }])} className="btn-outline text-sm" data-testid="mp-ch-add"><Plus className="w-3 h-3" /> Add channel</button>
        <button onClick={save} className="btn-primary text-sm" data-testid="mp-ch-save">Save channels</button>
      </div>
    </div>
  );
}

export function AvgViewsForm({ p, onSaved }) {
  const a = p.avg_views || {};
  const [v, setV] = useState(a.avg_views_pending ?? a.avg_views ?? "");
  if (!a.listed) return null;
  const save = async () => {
    try { const { data } = await api.put("/creator/my-profile/avg-views", { avg_views: +v }); toast.success(data.status === "live" ? "Average views updated" : "Sent to our team for review"); onSaved(); }
    catch (e) { err(e); }
  };
  return (
    <div className="rounded-2xl border border-[#EDEDF0] bg-white p-5 space-y-3" data-testid="mp-avg-views">
      <div className="font-heading font-bold text-slate-900">Average views</div>
      <div className="text-xs text-slate-500">The average number of views your reels actually get. Decreases and increases up to 25% go live straight away; bigger jumps and first entries are checked by our team first. Artists see a rounded range, not the exact number.</div>
      <div className="flex gap-2 items-center">
        <input className="input-field w-48" type="number" min="1" placeholder="Average views per reel" value={v} onChange={e => setV(e.target.value)} data-testid="mp-avg-views-input" />
        <button onClick={save} disabled={!(+v > 0)} className="btn-primary text-sm disabled:opacity-40" data-testid="mp-avg-views-save">Save</button>
      </div>
      {a.avg_views_pending ? <div className="text-[11px] text-slate-500" data-testid="mp-avg-views-pending">{Number(a.avg_views_pending).toLocaleString("en-IN")} is waiting for our team; artists still see {a.avg_views ? "the previous figure" : "\"Being updated\""}.</div> : null}
    </div>
  );
}

export function AvailabilityForm({ p, onSaved }) {
  const [s, setS] = useState(p.availability.status);
  const [until, setUntil] = useState(p.availability.until || "");
  const save = async () => {
    try { await api.put("/creator/my-profile/availability", { status: s, until: s === "available" ? null : until || null }); toast.success("Availability updated"); onSaved(); }
    catch (e) { err(e); }
  };
  return (
    <div className="rounded-2xl border border-[#EDEDF0] bg-white p-5 space-y-3" data-testid="mp-availability">
      <div className="font-heading font-bold text-slate-900">Availability</div>
      <div className="flex gap-2 flex-wrap">{AV.map(([k, l]) => <button key={k} onClick={() => setS(k)} className={`chip ${s === k ? "active" : ""}`} data-testid={`mp-av-${k}`}>{l}</button>)}</div>
      {s !== "available" && <label className="text-xs text-slate-600 block">Until when? (optional)<input type="date" className="input-field mt-1 max-w-xs" value={until} onChange={e => setUntil(e.target.value)} data-testid="mp-av-until" /></label>}
      <div className="text-xs text-slate-500">Promos already assigned to you carry on as normal. {s === "not_taking_work" ? "You will be hidden from artists until you switch back." : s === "busy" ? "Artists can still book you and will see a Busy label." : ""}</div>
      <button onClick={save} className="btn-primary text-sm" data-testid="mp-av-save">Save availability</button>
    </div>
  );
}

export function ConfirmBanner() {
  const [p, setP] = useState(null);
  useEffect(() => { api.get("/creator/my-profile").then(r => setP(r.data)).catch(() => {}); }, []);
  if (!p?.confirm_due) return null;
  const f = p.channels.reduce((a, c) => a + (c.followers || 0), 0);
  const yes = async () => { try { await api.post("/creator/my-profile/confirm"); toast.success("Thanks — confirmed"); setP({ ...p, confirm_due: false }); } catch (e) { err(e); } };
  return (
    <div className="rounded-2xl border border-pink-200 bg-[#FDEBF1] p-4 mb-6 flex items-center justify-between gap-3 flex-wrap" data-testid="confirm-banner">
      <span className="text-sm text-slate-800">Is your profile still accurate? Followers: {f.toLocaleString("en-IN")} · Rate: {p.rate_inr ? `₹${Math.round(p.rate_inr).toLocaleString("en-IN")}` : "not set"}</span>
      <span className="flex gap-2"><button onClick={yes} className="btn-primary text-xs" data-testid="confirm-yes">Yes, still correct</button>
        <a href="/creator/profile" className="btn-outline text-xs" data-testid="confirm-update">Update it</a></span>
    </div>
  );
}
