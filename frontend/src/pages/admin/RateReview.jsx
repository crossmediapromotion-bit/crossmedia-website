import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { CreditsInline } from "@/components/credits/CreditsInline";
import { PhotoUploadButton } from "@/components/creator/PhotoUploadButton";
import { CONTENT } from "@/components/signup/SignupFields";

const n = (v) => Number(v || 0).toLocaleString("en-IN");

function Row({ i, onConfirm, onSkip, inputRef, onPhoto }) {
  const [v, setV] = useState(i.cost_inr ?? "");
  const [fl, setFl] = useState(i.followers ?? "");
  const [er, setEr] = useState(i.avg_views ?? "");
  const [po, setPo] = useState(i.posts ?? "");
  const [ge, setGe] = useState(i.gender ?? "");
  const [lo, setLo] = useState(i.location ?? "");
  const [ca, setCa] = useState(i.primary_category ?? "");
  const prof = { gender: ge, location: lo, primary_category: ca };
  const handle = (i.username || i.instagram || i.handle || "").replace(/^@+/, "");
  return (
    <div className={`grid grid-cols-[48px_1fr] md:grid-cols-[48px_1.4fr_1fr_auto] gap-3 items-center px-4 py-3 border-t border-[#EDEDF0] ${i.rate_unconfirmed ? "" : "bg-emerald-50/40"}`} data-testid={`review-row-${i.id}`}>
      <PhotoUploadButton name={i.name} src={i.photo_url || i.profile_image} size={48} uploadPath={`/admin/influencers/${i.id}/photo`} onUploaded={onPhoto} testid={`review-photo-${i.id}`} />
      <div className="min-w-0">
        <div className="font-bold text-slate-900 truncate">{i.name}</div>
        <div className="text-xs text-slate-500 truncate">@{handle}{i.followers_unconfirmed && i.imported_followers ? ` · import said ${n(i.imported_followers)} (filler)` : ""}</div>
        {i.imported_gender && <div className="text-xs text-slate-400" data-testid={`review-import-profile-${i.id}`}>Import said: {i.imported_gender} · {i.imported_location} · {i.imported_primary_category}</div>}
        <div className="text-xs text-slate-400" data-testid={`review-original-${i.id}`}>Imported rate: ₹{n(i.original_credit_price)}{i.rate_confirmed_at ? ` · rate updated ${new Date(i.rate_confirmed_at).toLocaleDateString()}` : ""}{i.followers_updated_at ? ` · followers updated ${new Date(i.followers_updated_at).toLocaleDateString()}` : ""}</div>
      </div>
      <form className="col-span-2 md:col-span-1 flex flex-wrap items-center gap-2" onSubmit={e => { e.preventDefault(); onConfirm(i, v, fl, er, po, prof); }}>
        <input ref={inputRef} type="number" min="1" placeholder="Followers" className="input-field !w-28" value={fl} onChange={e => setFl(e.target.value)} data-testid={`review-followers-${i.id}`} />
        <input type="number" step="1" placeholder="Avg views" className="input-field !w-28" value={er} onChange={e => setEr(e.target.value)} data-testid={`review-avg-views-${i.id}`} />
        <input type="number" placeholder="Posts" className="input-field !w-20" value={po} onChange={e => setPo(e.target.value)} data-testid={`review-posts-${i.id}`} />
        <select className="input-field !w-28" value={ge} onChange={e => setGe(e.target.value)} data-testid={`review-gender-${i.id}`}>
          <option value="">Gender</option><option>Male</option><option>Female</option>
        </select>
        <input placeholder="Location" className="input-field !w-40" value={lo} onChange={e => setLo(e.target.value)} data-testid={`review-location-${i.id}`} />
        <select className="input-field !w-40" value={ca} onChange={e => setCa(e.target.value)} data-testid={`review-category-${i.id}`}><option value="">Content type</option>{CONTENT.map(c => <option key={c}>{c}</option>)}</select>
        ₹<input type="number" min="1" className="input-field !w-24" value={v} onChange={e => setV(e.target.value)} data-testid={`review-input-${i.id}`} />
        <CreditsInline inr={v} testid={`review-credits-${i.id}`} />
        <button type="submit" className="hidden" tabIndex={-1} aria-hidden />
      </form>
      <div className="col-span-2 md:col-span-1 flex items-center gap-2 justify-end">
        {(i.rate_unconfirmed || i.followers_unconfirmed)
          ? <><button type="button" onClick={() => onConfirm(i, v, fl, er, po, prof)} className="btn-primary text-sm" tabIndex={-1} data-testid={`review-confirm-${i.id}`}>Confirm</button>
            <button type="button" onClick={() => onSkip(i)} className="btn-outline text-sm" tabIndex={-1} data-testid={`review-skip-${i.id}`}>Skip</button></>
          : <span className="text-xs font-bold text-emerald-700 text-right" data-testid={`review-done-${i.id}`}>Confirmed{i.rate_confirmed_by_name ? ` by ${i.rate_confirmed_by_name}` : ""}{i.rate_confirmed_at ? <span className="block font-normal text-slate-500">{new Date(i.rate_confirmed_at).toLocaleString()}</span> : null}{i.self_confirmed_at ? <span className="block font-normal text-slate-500" data-testid={`review-self-${i.id}`}>Self-confirmed {new Date(i.self_confirmed_at).toLocaleDateString()}</span> : null}</span>}
      </div>
    </div>
  );
}

export default function RateReview() {
  const [d, setD] = useState(null);
  const [only, setOnly] = useState(true);
  const refs = useRef({});
  const load = () => api.get("/admin/rate-review").then(r => setD(r.data));
  useEffect(() => { load(); }, []);
  if (!d) return <div className="p-8 text-slate-400">Loading…</div>;
  const pending = (x) => x.rate_unconfirmed || x.followers_unconfirmed;
  const rows = d.items.filter(i => !only || pending(i));
  const focusNext = (i) => {
    const idx = rows.findIndex(x => x.id === i.id);
    const next = rows.slice(idx + 1).find(pending);
    if (next) setTimeout(() => refs.current[next.id]?.focus(), 50);
  };
  const confirm = async (i, v, fl, er, po, prof) => {
    if (!(+v > 0) || !(+fl > 0)) return toast.error("Enter both the real follower count and the rupee rate");
    try { await api.post(`/admin/rate-review/${i.id}/confirm`, { cost_inr: Number(v), followers: Number(fl), avg_views: er === "" ? null : Number(er), posts: po === "" ? null : Number(po), ...prof }); toast.success(`${i.name} confirmed`); focusNext(i); load(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="p-6 md:p-8 max-w-7xl" data-testid="rate-review-page">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Rates to confirm</h1>
      <p className="text-sm text-slate-500 mt-1">Check each creator's imported rate against what we actually pay them. Enter the real follower count and the rate, press Enter to confirm, Tab to move on. Gender, location and category stay "Being updated" for artists until you fill them in. Biggest creators first.</p>
      <div className="flex flex-wrap items-center justify-between gap-3 mt-5 mb-3">
        <div className="text-lg font-bold text-slate-900" data-testid="review-counter">{d.confirmed} of {d.total} confirmed</div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={only} onChange={e => setOnly(e.target.checked)} data-testid="review-only-unconfirmed" />Only unconfirmed</label>
      </div>
      <div className="h-1.5 rounded-full bg-slate-100 overflow-hidden mb-4"><div className="h-full bg-emerald-500 transition-[width]" style={{ width: `${d.total ? d.confirmed / d.total * 100 : 0}%` }} /></div>
      <div className="rounded-2xl border border-[#EDEDF0] bg-white overflow-hidden">
        {rows.length === 0 && <div className="p-6 text-slate-500" data-testid="review-empty">All rates are confirmed.</div>}
        {rows.map(i => <Row key={`${i.id}-${i.cost_inr}-${i.followers}-${i.rate_unconfirmed}`} i={i} onConfirm={confirm} onSkip={focusNext} inputRef={el => { refs.current[i.id] = el; }} onPhoto={load} />)}
      </div>
    </div>
  );
}
