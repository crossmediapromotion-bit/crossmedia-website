import { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { X, MessageCircle, CheckCircle2, ArrowRight } from "lucide-react";
import PhoneField from "@/components/PhoneField";
import { validateWithDial, phoneError, phoneParts } from "@/components/phone/PhoneInput";
import { execRecaptcha } from "@/lib/recaptcha";
import { getUTM, getReferrer, getPageUrl } from "@/lib/tracking";
import { useAuth } from "@/context/AuthContext";

const I_AM_A = ["Artist", "Label", "Manager", "Brand or Business", "Other"];
const SERVICES = ["Music Marketing", "UGC Playlisting", "YouTube Ads", "Meta Ads", "Influencer Marketing", "Movie Marketing", "Creative Studio", "Rights & Royalties", "Live Show Bookings", "Not sure yet"];
const BUDGETS = ["Under Rs. 10,000", "Rs. 10,000–25,000", "Rs. 25,000–50,000", "Rs. 50,000–1,00,000", "Above Rs. 1,00,000", "Not decided yet"];
const STAGES = [
  { v: "unreleased", l: "Unreleased" },
  { v: "releasing_soon", l: "Releasing soon" },
  { v: "already_released", l: "Already released" },
  { v: "not_decided", l: "Not decided" },
];

export default function QuickEnquiryModal({ open, onClose, entryPoint, prefill = {}, pageKey = "home", onSubmitted }) {
  const { user } = useAuth();
  const [step, setStep] = useState(1);
  const [enquiryId, setEnquiryId] = useState(null);
  const [siteSettings, setSiteSettings] = useState(null);
  const [busy, setBusy] = useState(false);
  const [confirmation, setConfirmation] = useState(null);
  const [form, setForm] = useState({
    name: "",
    phone_code: "+91",
    phone: "",
    i_am_a: "Artist",
    services_wanted: [],
    email: "",
    budget_range: "",
    song_name: "",
    song_link: "",
    release_stage: "",
    message: "",
    website: "", // honeypot
  });

  useEffect(() => {
    if (!open) return;
    api.get("/public/site-settings").then(r => setSiteSettings(r.data)).catch(() => {});
    // prefill for logged-in user or from caller
    const pf = {};
    if (user?.name) pf.name = user.name;
    if (user?.phone) Object.assign(pf, phoneParts(user.phone));
    if (user?.email) pf.email = user.email;
    setForm(prev => ({ ...prev, ...pf, ...prefill }));
    // logged-in users skip step 1
    if (user?.name && (user?.phone || pf.phone)) setStep(2);
    else setStep(1);
    setConfirmation(null);
    setEnquiryId(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  if (!open) return null;

  const toggleService = (s) => {
    setForm(f => f.services_wanted.includes(s)
      ? { ...f, services_wanted: f.services_wanted.filter(x => x !== s) }
      : { ...f, services_wanted: [...f.services_wanted, s] });
  };

  const submitStep1 = async () => {
    if (!form.name.trim()) return toast.error("Name is required");
    const pv = form.phone.trim() ? validateWithDial(form.phone, form.phone_code) : { ok: false, error: phoneError("IN") };
    if (!pv.ok) return toast.error(pv.error);
    if (!form.services_wanted.length) return toast.error("Pick at least one service");
    setBusy(true);
    try {
      const token = await execRecaptcha("enquiry_step1");
      const r = await api.post("/public/enquiries/step1", {
        name: form.name, phone_code: form.phone_code, phone: form.phone,
        i_am_a: form.i_am_a, services_wanted: form.services_wanted,
        entry_point: entryPoint || "Homepage",
        page_url: getPageUrl(), referrer: getReferrer(), utm: getUTM(),
        website: form.website, recaptcha_token: token,
      });
      setEnquiryId(r.data.id);
      setStep(2);
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed. Please retry.");
    } finally { setBusy(false); }
  };

  const submitStep2 = async () => {
    setBusy(true);
    try {
      if (enquiryId) {
        await api.post("/public/enquiries/step2", {
          enquiry_id: enquiryId,
          budget_range: form.budget_range, email: form.email,
          song_name: form.song_name, song_link: form.song_link,
          release_stage: form.release_stage, message: form.message,
        });
      } else {
        // logged-in single-shot path
        const r = await api.post("/public/enquiries", {
          name: form.name, phone_code: form.phone_code, phone: form.phone,
          i_am_a: form.i_am_a, services_wanted: form.services_wanted,
          budget_range: form.budget_range, email: form.email,
          song_name: form.song_name, song_link: form.song_link,
          release_stage: form.release_stage, message: form.message,
          entry_point: entryPoint || "Homepage",
          page_url: getPageUrl(), referrer: getReferrer(), utm: getUTM(),
        });
        setEnquiryId(r.data.id);
      }
      const rt = siteSettings?.enquiry?.response_time_text || "Our team will reach out shortly.";
      setConfirmation(rt);
      onSubmitted?.();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed. Please retry.");
    } finally { setBusy(false); }
  };

  const waHref = siteSettings?.whatsapp?.number
    ? `https://wa.me/${siteSettings.whatsapp.number}?text=${encodeURIComponent((siteSettings.prefills?.[pageKey] || siteSettings.prefills?.default || "Hi Cross Media, I just submitted an enquiry."))}`
    : null;

  return (
    <div className="fixed inset-0 z-[9999] bg-black/70 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto" onClick={onClose} data-testid="quick-enquiry-modal">
      <div className="bg-white rounded-3xl w-full max-w-lg p-6 relative my-auto shadow-2xl" onClick={e => e.stopPropagation()}>
        <button onClick={onClose} className="absolute top-4 right-4 text-slate-400 hover:text-slate-900" data-testid="quick-enquiry-close"><X className="w-5 h-5" /></button>

        {confirmation ? (
          <div className="text-center py-6" data-testid="quick-enquiry-confirmation">
            <div className="w-14 h-14 mx-auto rounded-full cm-gradient flex items-center justify-center mb-4"><CheckCircle2 className="w-7 h-7 text-white" /></div>
            <h2 className="text-2xl font-heading font-extrabold text-slate-900 mb-2">Thanks — we got it.</h2>
            <p className="text-slate-600 mb-6">{confirmation}</p>
            {waHref && (
              <a href={waHref} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 px-5 py-3 rounded-full bg-[#25D366] text-white font-semibold hover:bg-[#1eb057] transition" data-testid="quick-enquiry-whatsapp">
                <MessageCircle className="w-5 h-5" /> Message us on WhatsApp
              </a>
            )}
          </div>
        ) : (
          <>
            <div className="mb-4">
              <div className="text-xs font-bold cm-gradient-text uppercase tracking-widest mb-1">Quick Enquiry · Step {step} of 2</div>
              <h2 className="text-2xl font-heading font-extrabold text-slate-900">
                {step === 1 ? "Tell us about you" : "A few more details"}
              </h2>
              <p className="text-sm text-slate-500 mt-1">{step === 1 ? "Takes 30 seconds. We'll get back to you fast." : "Optional but helpful — the more we know, the sharper the plan."}</p>
            </div>

            {step === 1 && (
              <div className="space-y-3">
                <input aria-hidden tabIndex={-1} autoComplete="off" className="hidden" value={form.website} onChange={e => setForm({ ...form, website: e.target.value })} />
                <input className="input-field" placeholder="Your name" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} data-testid="qe-name" />
                <PhoneField value={form.phone} onChange={v => setForm({ ...form, phone: v })} code={form.phone_code} onCodeChange={c => setForm({ ...form, phone_code: c })} testid="qe-phone" />
                <div>
                  <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">I am a</div>
                  <select className="input-field" value={form.i_am_a} onChange={e => setForm({ ...form, i_am_a: e.target.value })} data-testid="qe-iama">
                    {I_AM_A.map(x => <option key={x}>{x}</option>)}
                  </select>
                </div>
                <div>
                  <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">What do you need <span className="text-slate-400 font-normal normal-case">(pick any)</span></div>
                  <div className="flex flex-wrap gap-2" data-testid="qe-services">
                    {SERVICES.map(s => (
                      <button key={s} type="button" onClick={() => toggleService(s)} className={`text-xs px-3 py-1.5 rounded-full font-semibold border transition ${form.services_wanted.includes(s) ? "cm-gradient text-white border-transparent" : "bg-white text-slate-600 border-slate-200 hover:border-pink-300"}`} data-testid={`qe-svc-${s.replace(/\s+/g, "-").toLowerCase()}`}>{s}</button>
                    ))}
                  </div>
                </div>
                <button onClick={submitStep1} disabled={busy} className="btn-primary w-full justify-center disabled:opacity-50" data-testid="qe-step1-submit">
                  {busy ? "Submitting…" : "Continue"} <ArrowRight className="w-4 h-4" />
                </button>
                <div className="text-[10px] text-slate-400 text-center">Protected by reCAPTCHA. We reply within business hours.</div>
              </div>
            )}

            {step === 2 && (
              <div className="space-y-3">
                <div>
                  <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Budget range</div>
                  <div className="grid grid-cols-2 gap-2" data-testid="qe-budgets">
                    {BUDGETS.map(b => (
                      <button key={b} type="button" onClick={() => setForm({ ...form, budget_range: b })} className={`text-xs px-3 py-2 rounded-lg font-semibold border transition ${form.budget_range === b ? "cm-gradient text-white border-transparent" : "bg-white text-slate-600 border-slate-200 hover:border-pink-300"}`} data-testid={`qe-budget-${b.replace(/[^a-z0-9]/gi, "").toLowerCase()}`}>{b}</button>
                    ))}
                  </div>
                </div>
                <input type="email" className="input-field" placeholder="Email (optional)" value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} data-testid="qe-email" />
                <input className="input-field" placeholder="Song or project name (optional)" value={form.song_name} onChange={e => setForm({ ...form, song_name: e.target.value })} data-testid="qe-song" />
                <input className="input-field" placeholder="Song link — Instagram, YouTube, Spotify or file (optional)" value={form.song_link} onChange={e => setForm({ ...form, song_link: e.target.value })} data-testid="qe-songlink" />
                <div>
                  <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Release date</div>
                  <div className="flex flex-wrap gap-2">
                    {STAGES.map(s => (
                      <button key={s.v} type="button" onClick={() => setForm({ ...form, release_stage: s.v })} className={`text-xs px-3 py-1.5 rounded-full font-semibold border transition ${form.release_stage === s.v ? "cm-gradient text-white border-transparent" : "bg-white text-slate-600 border-slate-200 hover:border-pink-300"}`}>{s.l}</button>
                    ))}
                  </div>
                </div>
                <textarea rows={3} className="input-field" placeholder="Anything else (optional)" value={form.message} onChange={e => setForm({ ...form, message: e.target.value })} data-testid="qe-msg" />
                <button onClick={submitStep2} disabled={busy} className="btn-primary w-full justify-center disabled:opacity-50" data-testid="qe-step2-submit">
                  {busy ? "Submitting…" : "Send Enquiry"}
                </button>
                <button type="button" onClick={() => setConfirmation(siteSettings?.enquiry?.response_time_text || "Our team will reach out shortly.")} className="w-full text-xs text-slate-500 hover:text-slate-900" data-testid="qe-skip">
                  Skip and finish
                </button>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
