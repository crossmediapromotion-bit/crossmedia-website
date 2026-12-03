import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { BackLink } from "@/components/nav/BackLink";
import { ProfilePhotoField } from "@/components/creator/ProfilePhotoField";
import { Multi, CONTENT, CONTENT_LANGS } from "@/components/signup/SignupFields";
import { PhoneE164Input } from "@/components/phone/PhoneInput";
import { CountrySelect, currencyFor } from "@/lib/countries";
import { igHandle } from "@/components/signup/SignupFields";
import { KInput } from "@/components/KInput";

const EMPTY = { photo_url: "", name: "", instagram: "", youtube: "", facebook: "", snapchat: "", phone: "", email: "", country: "IN", city: "", content_languages: [], content_types: [],
  followers: "", avg_views: "", posts: "", rate_amount: "", bio: "", availability: "available", internal_notes: "" };
const AVAIL = [["available", "Available"], ["busy", "Busy"], ["not_taking_work", "Not taking work"]];
const Lbl = ({ children, req }) => <div className="text-xs font-bold text-slate-600 mb-1">{children}{req && <span className="text-pink-600"> *</span>}</div>;
const num = (v) => (v === "" || v === null || v === undefined ? null : Number(String(v).replace(/,/g, "")));

const fromCard = (c) => ({ ...EMPTY, ...Object.fromEntries(Object.keys(EMPTY).map(k => [k, c[k] ?? EMPTY[k]])), instagram: c.handle || c.instagram || "",
  phone: c.contact_phone || "", email: c.contact_email || "", country: c.country || "IN",
  rate_amount: c.rate_local ?? (c.cost_inr ? Math.round(c.cost_inr) : ""),
  followers: c.followers ?? c.imported_followers ?? "", posts: c.posts ?? c.imported_posts ?? "", city: c.city || c.location || c.imported_location || "",
  content_types: c.content_types?.length ? c.content_types : [c.primary_category || c.imported_primary_category].filter(x => CONTENT.includes(x)) });

function RateBox({ f, set }) {
  const [q, setQ] = useState(null);
  const cur = currencyFor(f.country);
  useEffect(() => {
    const a = num(f.rate_amount);
    if (!a) { setQ(null); return undefined; }
    const t = setTimeout(() => api.get("/admin/people/quote", { params: { amount: a, country: f.country } }).then(r => setQ(r.data)).catch(() => setQ(null)), 300);
    return () => clearTimeout(t);
  }, [f.rate_amount, f.country]);
  return (
    <div data-testid="cf-rate">
      <Lbl req>Rate per reel, in the creator's own currency</Lbl>
      <div className="flex gap-2 items-center flex-wrap">
        <span className="input-field !w-20 text-center font-bold bg-slate-50" data-testid="cf-rate-currency">{cur}</span>
        <input className="input-field !w-40" inputMode="decimal" value={f.rate_amount} onChange={e => set("rate_amount", e.target.value)} data-testid="cf-rate-amount" />
        {q && <span className="text-sm text-slate-600" data-testid="cf-rate-credits">= ₹{Math.round(q.inr).toLocaleString("en-IN")} · artists see <b>{q.credits} credits</b></span>}
      </div>
    </div>
  );
}

export default function CreatorForm() {
  const { id } = useParams();
  const nav = useNavigate();
  const [f, setF] = useState(id ? null : EMPTY);
  const [busy, setBusy] = useState(false);
  const set = (k, v) => setF(p => ({ ...p, [k]: v }));
  useEffect(() => { if (id) { api.get("/admin/people/creators/record", { params: { card: id } }).then(r => setF(fromCard(r.data.card))).catch(e => toast.error(formatErr(e.response?.data?.detail))); } }, [id]);
  if (!f) return <div className="p-8 text-slate-400">Loading…</div>;
  const inp = (k, ph = "", extra = {}) => <input className="input-field" placeholder={ph} value={f[k] ?? ""} onChange={e => set(k, e.target.value)} data-testid={`cf-${k}`} {...extra} />;
  const save = async () => {
    if (Number.isNaN(f.followers) || Number.isNaN(f.avg_views)) { toast.error("Followers and average views must be numbers — no letters, spaces or symbols."); return; }
    setBusy(true);
    const body = { ...f, instagram: igHandle(f.instagram), followers: f.followers === "" ? null : f.followers, avg_views: f.avg_views === "" ? null : f.avg_views, posts: num(f.posts), rate_amount: num(f.rate_amount) };
    try {
      if (id) { await api.put(`/admin/people/creators/card/${id}`, body); toast.success("Saved"); nav(`/admin/creators/record?card=${id}`); }
      else { const r = await api.post("/admin/people/creators", body); toast.success("Creator added as Managed"); nav(`/admin/creators/record?card=${r.data.id}`); }
    } catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
    finally { setBusy(false); }
  };
  return (
    <div className="p-4 md:p-8 max-w-3xl" data-testid="creator-form">
      <BackLink to={id ? `/admin/creators/record?card=${id}` : "/admin/creators"} label={id ? "Creator record" : "Creators"} />
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-1">{id ? "Edit creator" : "Add creator"}</h1>
      <p className="text-sm text-slate-500 mb-6">{id ? "Every field can be changed at any time." : "Added creators are Managed: no login, the team coordinates with them. Artists see them like any other creator."}</p>
      <div className="card p-5 space-y-4">
        <ProfilePhotoField value={f.photo_url} onChange={v => set("photo_url", v)} uploadPath="/admin/influencer-photo" name={f.name} handle={f.instagram} testid="cf-photo" />
        <div className="grid sm:grid-cols-2 gap-3">
          <div><Lbl req>Name</Lbl>{inp("name")}</div>
          <div><Lbl req>Instagram handle</Lbl>{inp("instagram", "@handle or profile link")}</div>
          <div><Lbl>YouTube channel</Lbl>{inp("youtube", "https://")}</div>
          <div><Lbl>Facebook page</Lbl>{inp("facebook", "https://")}</div>
          <div><Lbl>Snapchat handle</Lbl>{inp("snapchat", "@handle")}</div>
          <div><Lbl>Email</Lbl>{inp("email", "name@example.com", { type: "email" })}</div>
          <div><Lbl>Phone with country code</Lbl><PhoneE164Input value={f.phone} onChange={v => set("phone", v)} testid="cf-phone" /></div>
          <div><Lbl req>Country</Lbl><CountrySelect value={f.country} onChange={v => set("country", v)} testid="cf-country" /></div>
          <div><Lbl>City</Lbl>{inp("city")}</div>
          <div><Lbl>Availability</Lbl><select className="input-field" value={f.availability} onChange={e => set("availability", e.target.value)} data-testid="cf-availability">{AVAIL.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></div>
        </div>
        <div><Lbl req>Content type</Lbl><Multi options={CONTENT} value={f.content_types} onChange={v => set("content_types", v)} testid="cf-content" /></div>
        <div><Lbl>Languages</Lbl><Multi options={CONTENT_LANGS} value={f.content_languages} onChange={v => set("content_languages", v)} testid="cf-langs" /></div>
        <div className="grid sm:grid-cols-3 gap-3">
          <div><Lbl req>Followers (in thousands, K)</Lbl><KInput value={f.followers === "" ? null : f.followers} onChange={v => set("followers", v)} noun="followers" testid="cf-followers" /></div>
          <div><Lbl>Average views (in thousands, K)</Lbl><KInput value={f.avg_views === "" ? null : f.avg_views} onChange={v => set("avg_views", v)} noun="views" testid="cf-avg_views" /></div>
          <div><Lbl>Posts</Lbl>{inp("posts", "", { inputMode: "numeric" })}</div>
        </div>
        <RateBox f={f} set={set} />
        <div><Lbl>Bio</Lbl><textarea className="input-field min-h-[80px]" value={f.bio} onChange={e => set("bio", e.target.value)} data-testid="cf-bio" /></div>
        <div><Lbl>Internal notes (team only)</Lbl><textarea className="input-field min-h-[60px]" value={f.internal_notes} onChange={e => set("internal_notes", e.target.value)} data-testid="cf-notes" /></div>
        <button onClick={save} disabled={busy} className="px-6 py-2.5 rounded-full cm-gradient text-white font-bold disabled:opacity-50" data-testid="cf-save">{busy ? "Saving…" : id ? "Save changes" : "Add creator"}</button>
      </div>
    </div>
  );
}
