import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import PublicHeader from "@/components/layout/PublicHeader";
import api, { formatErr } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { PhoneE164Input } from "@/components/phone/PhoneInput";
import { photoUrl } from "@/components/creator/ProfilePhotoField";

const L = ({ children }) => <div className="text-xs font-bold text-slate-600 mb-1">{children}<span className="text-pink-600"> *</span></div>;

function ProfileCard({ p }) {
  const rows = [["Instagram", p.instagram && `@${p.instagram.replace(/^@/, "")}`], ["Followers", p.follower_range], ["Makes", (p.content_types || []).join(", ")],
    ["Languages", (p.content_languages || []).join(", ")], ["Audience", p.audience_region], ["City", p.city], ["Rate per reel", p.rate_amount && `${p.rate_currency} ${p.rate_amount}`]];
  return (
    <div className="rounded-2xl border border-[#EDEDF0] bg-white p-5 flex gap-4" data-testid="claim-profile-card">
      {p.profile_photo ? <img src={photoUrl(p.profile_photo)} alt="" className="w-20 h-20 rounded-full object-cover" /> : <div className="w-20 h-20 rounded-full bg-slate-100" />}
      <div className="text-sm space-y-0.5"><div className="font-heading font-bold text-lg text-slate-900">{p.name}</div>
        {rows.filter(([, v]) => v).map(([k, v]) => <div key={k}><span className="text-slate-500">{k}:</span> {v}</div>)}</div>
    </div>
  );
}

export default function ClaimProfile() {
  const { token } = useParams();
  const nav = useNavigate();
  const { loginWithToken } = useAuth();
  const [p, setP] = useState(null);
  const [err, setErr] = useState("");
  const [f, setF] = useState({ email: "", phone: "", password: "", terms_accepted: false });
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.get(`/claim/${token}`).then(r => { setP(r.data); setF(x => ({ ...x, email: r.data.email || "", phone: r.data.phone || "" })); })
      .catch(e => setErr(formatErr(e.response?.data?.detail) || "This link isn't valid."));
  }, [token]);
  const submit = async (e) => {
    e.preventDefault();
    if (!f.email || !f.phone || f.password.length < 8) return toast.error("Fill in email, phone and a password of at least 8 characters");
    if (!f.terms_accepted) return toast.error("Please accept the terms");
    setBusy(true);
    try { const { data } = await api.post(`/claim/${token}`, f); await loginWithToken(data.access_token, data.user); toast.success("Profile claimed! Check your inbox to verify your email."); nav("/creator"); }
    catch (er) { toast.error(formatErr(er.response?.data?.detail) || "Could not claim"); } finally { setBusy(false); }
  };
  return (
    <div className="bg-white min-h-screen"><PublicHeader />
      <section className="max-w-xl mx-auto px-6 py-14 space-y-6" data-testid="claim-page">
        {err ? <div data-testid="claim-error"><h1 className="text-3xl font-heading font-extrabold text-slate-900">Link not valid</h1><p className="text-slate-600 mt-2">{err}</p><Link to="/login" className="text-pink-600 font-semibold">Log in</Link></div> : !p ? <p className="text-slate-400">Loading…</p> : <>
          <div><h1 className="text-4xl font-heading font-extrabold text-slate-900">This is your profile on Cross Media.</h1>
            <p className="text-slate-600 mt-2">Claim it to keep it updated and get paid directly.</p></div>
          <ProfileCard p={p} />
          <form onSubmit={submit} className="card p-6 space-y-3" noValidate data-testid="claim-form">
            <div><L>Email</L><input type="email" className="input-field" value={f.email} onChange={e => setF({ ...f, email: e.target.value })} data-testid="claim-email" /><p className="text-xs text-slate-500 mt-1">We'll send a link to verify it.</p></div>
            <div><L>Phone</L><PhoneE164Input value={f.phone} onChange={v => setF({ ...f, phone: v })} testid="claim-phone" /><p className="text-xs text-slate-500 mt-1">Check this is your number, or correct it.</p></div>
            <div><L>Password</L><input type="password" className="input-field" placeholder="At least 8 characters" value={f.password} onChange={e => setF({ ...f, password: e.target.value })} data-testid="claim-password" /></div>
            <label className="flex items-start gap-2 text-sm cursor-pointer"><input type="checkbox" className="mt-1" checked={f.terms_accepted} onChange={e => setF({ ...f, terms_accepted: e.target.checked })} data-testid="claim-terms" />I agree to the <a href="/terms" className="text-pink-600 underline" target="_blank" rel="noopener noreferrer">Terms</a>, <a href="/creator-terms" className="text-pink-600 underline" target="_blank" rel="noopener noreferrer">Creator Agreement</a> and <a href="/privacy" className="text-pink-600 underline" target="_blank" rel="noopener noreferrer">Privacy Policy</a>.</label>
            <button disabled={busy} className="btn-primary w-full justify-center disabled:opacity-60" data-testid="claim-submit">{busy ? "Claiming…" : "Claim my profile"}</button>
          </form>
        </>}
      </section>
    </div>
  );
}
