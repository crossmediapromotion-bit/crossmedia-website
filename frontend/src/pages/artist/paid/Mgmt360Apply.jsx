import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "@/lib/api";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";
import { CheckCircle2, Clock, Users } from "lucide-react";
import { BackLink } from "@/components/nav/BackLink";
import { LeaveGuard } from "@/components/nav/LeaveGuard";
import { PhoneE164Input, isValidE164, phoneErrorFor } from "@/components/phone/PhoneInput";

const STATUS_STEPS = ["applied", "under_review", "call_scheduled", "onboarded"];
const STATUS_LABEL = { applied: "Applied", under_review: "Under review", call_scheduled: "Call scheduled", onboarded: "Onboarded", not_a_fit: "Not a fit" };

export default function Mgmt360Apply() {
  const { user } = useAuth();
  const [cfg, setCfg] = useState(null);
  const [existing, setExisting] = useState(null);
  const [f, setF] = useState({ artist_name: "", contact_phone: "", current_situation: "", goals: "", monthly_listeners: "", notable_releases: "", social_links: "" });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    (async () => {
      try { const c = await api.get("/mgmt-360/config"); setCfg(c.data); } catch {}
      try {
        const { data } = await api.get("/artist/mgmt-360/status");
        const open = data.find(a => a.status !== "not_a_fit");
        setExisting(open || null);
      } catch {}
    })();
  }, []);

  useEffect(() => {
    if (user) setF(v => ({ ...v, artist_name: user.artist_label_name || user.name || "", contact_phone: user.phone || "" }));
  }, [user]);

  const submit = async (e) => {
    e.preventDefault();
    if (!f.artist_name.trim() || !f.contact_phone.trim() || !f.current_situation.trim() || !f.goals.trim()) {
      return toast.error("Please fill the required fields");
    }
    if (!isValidE164(f.contact_phone)) return toast.error(phoneErrorFor(f.contact_phone));
    setBusy(true);
    try {
      await api.post("/artist/mgmt-360/apply", f);
      toast.success("Application received — we'll be in touch");
      const { data } = await api.get("/artist/mgmt-360/status");
      setExisting((data || [])[0]);
    } catch (err) { toast.error(err.response?.data?.detail || "Could not submit"); }
    finally { setBusy(false); }
  };

  const dirty = !existing && !!(f.current_situation || f.goals || f.monthly_listeners || f.notable_releases || f.social_links);
  return (
    <div className="p-8 max-w-3xl">
      <LeaveGuard when={dirty} />
      <BackLink to="/artist/services" label="More Services" />

      <div className="rounded-2xl p-[2px] cm-gradient mb-6">
        <div className="rounded-[14px] bg-white p-6">
          <div className="cm-gradient text-white text-[10px] font-bold uppercase tracking-widest px-3 py-1 rounded-full inline-block mb-3">360° Artist Management</div>
          <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-1">{cfg?.headline || "Or let us handle all of it"}</h1>
          <p className="text-slate-600 mb-3">{cfg?.sub_line || "Your full team. Releases, content, promotion and opportunities, managed for you."}</p>
          <div className="cm-gradient-text text-xl font-heading font-extrabold mb-4">{cfg?.hero_note || ""}</div>
          {cfg?.included && (
            <>
              <div className="text-[10px] font-bold text-slate-500 uppercase tracking-widest mb-2">{cfg?.base_tier_label || "What's included at the base plan"}</div>
              <ul className="grid md:grid-cols-2 gap-1.5 text-sm text-slate-700 mb-4" data-testid="mgmt-included">
                {cfg.included.map((s, i) => <li key={i} className="flex gap-2"><CheckCircle2 className="w-4 h-4 text-emerald-500 mt-0.5" /><span>{s}</span></li>)}
              </ul>
            </>
          )}
          {cfg?.footer_note && <p className="text-xs text-slate-500 italic">{cfg.footer_note}</p>}
        </div>
      </div>

      {existing ? (
        <div className="card p-6" data-testid="mgmt-existing">
          <div className="text-[10px] font-bold text-slate-500 uppercase tracking-widest mb-2">Your application</div>
          <div className="font-heading font-bold text-slate-900 mb-3">{existing.artist_name}</div>
          <div className="flex items-center flex-wrap gap-2 mb-3">
            {STATUS_STEPS.map((s, i) => {
              const idx = STATUS_STEPS.indexOf(existing.status);
              const done = idx >= i;
              const current = existing.status === s;
              return (
                <div key={s} className="flex items-center gap-2">
                  <div className={`w-6 h-6 rounded-full flex items-center justify-center text-[10px] font-bold ${current ? "cm-gradient text-white" : done ? "bg-emerald-100 text-emerald-700" : "bg-slate-100 text-slate-400"}`}>{done ? "✓" : i + 1}</div>
                  <span className={`text-xs ${current ? "font-bold text-slate-900" : "text-slate-500"}`}>{STATUS_LABEL[s]}</span>
                  {i < STATUS_STEPS.length - 1 && <span className="text-slate-200">›</span>}
                </div>
              );
            })}
          </div>
          {existing.status === "call_scheduled" && existing.call_scheduled_at && (
            <div className="rounded-xl bg-blue-50 text-blue-900 text-sm p-3 inline-flex items-center gap-2 mb-2"><Clock className="w-4 h-4" /> Call scheduled: {new Date(existing.call_scheduled_at).toLocaleString()}</div>
          )}
          {existing.status === "not_a_fit" && <div className="rounded-xl bg-slate-100 text-slate-700 text-sm p-3">Thanks — we're not able to take you on right now. Keep in touch as your catalogue grows.</div>}
          {existing.admin_note && <div className="text-xs text-slate-500 italic">Note: {existing.admin_note}</div>}
          <div className="mt-4"><Link to="/artist/services" className="text-pink-600 text-sm font-semibold">← Back to More Services</Link></div>
        </div>
      ) : (
        <form onSubmit={submit} className="card p-6 space-y-3" data-testid="mgmt-apply-form">
          <div className="text-sm font-bold text-slate-800">Tell us about you</div>
          <input required placeholder="Artist name *" className="input-field" value={f.artist_name} onChange={e => setF({ ...f, artist_name: e.target.value })} data-testid="mgmt-artist-name" />
          <PhoneE164Input key={user?.id || "anon"} required value={f.contact_phone} onChange={v => setF(p => ({ ...p, contact_phone: v }))} testid="mgmt-phone" placeholder="Contact phone *" />
          <textarea required rows={3} placeholder="Where are you right now? *  (releases, listeners, team)" className="input-field" value={f.current_situation} onChange={e => setF({ ...f, current_situation: e.target.value })} data-testid="mgmt-situation" />
          <textarea required rows={3} placeholder="What do you want to achieve in the next 12 months? *" className="input-field" value={f.goals} onChange={e => setF({ ...f, goals: e.target.value })} data-testid="mgmt-goals" />
          <input placeholder="Monthly listeners (Spotify)" className="input-field" value={f.monthly_listeners} onChange={e => setF({ ...f, monthly_listeners: e.target.value })} />
          <input placeholder="Notable releases so far" className="input-field" value={f.notable_releases} onChange={e => setF({ ...f, notable_releases: e.target.value })} />
          <textarea rows={2} placeholder="Social links (Instagram, YouTube, Spotify)" className="input-field" value={f.social_links} onChange={e => setF({ ...f, social_links: e.target.value })} />
          <button disabled={busy} className="btn-primary w-full justify-center" data-testid="mgmt-submit"><Users className="w-4 h-4" /> {busy ? "Submitting…" : cfg?.button_label || "Apply for Management"}</button>
          <p className="text-[11px] text-slate-500 text-center">No credits are deducted. Our team will call you to qualify and close.</p>
        </form>
      )}
    </div>
  );
}
