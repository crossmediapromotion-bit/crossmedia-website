import { useEffect, useState } from "react";
import { toast } from "sonner";
import { X, MessageCircle, CheckCircle2, ArrowRight } from "lucide-react";
import api from "@/lib/api";
import PhoneField from "@/components/PhoneField";
import { validateWithDial, phoneParts } from "@/components/phone/PhoneInput";
import { execRecaptcha } from "@/lib/recaptcha";
import { getUTM, getReferrer, getPageUrl } from "@/lib/tracking";
import { useAuth } from "@/context/AuthContext";
import { PrivacyConsent } from "@/components/legal/Consents";


export default function RequestCallModal({ open, onClose, slug, serviceName, callbackPromise }) {
  const { user } = useAuth();
  const [siteSettings, setSiteSettings] = useState(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [dup, setDup] = useState(false);
  const [privacy, setPrivacy] = useState(false);
  const [form, setForm] = useState({
    name: "", phone: "", phone_code: "+91", email: "", message: "", website: "",
  });

  useEffect(() => {
    if (!open) return;
    api.get("/public/site-settings").then(r => setSiteSettings(r.data)).catch(() => {});
    const pf = {};
    if (user?.name) pf.name = user.name;
    if (user?.phone) Object.assign(pf, phoneParts(user.phone));
    if (user?.email) pf.email = user.email;
    setForm(f => ({ ...f, ...pf }));
    setDone(false); setDup(false);
    // eslint-disable-next-line
  }, [open]);

  if (!open) return null;

  const submit = async () => {
    if (!form.name.trim()) return toast.error("Name is required");
    const pv = validateWithDial(form.phone, form.phone_code);
    if (!pv.ok) return toast.error(pv.error);
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(form.email.trim())) return toast.error("Enter a valid email");
    if (!privacy) return toast.error("Please agree to the Privacy Policy");
    setBusy(true);
    try {
      const token = await execRecaptcha("request_call");
      await api.post("/public/request-call", {
        slug, service_name: serviceName,
        name: form.name, phone_code: form.phone_code, phone: form.phone,
        email: form.email, message: form.message,
        page_url: getPageUrl(), referrer: getReferrer(), utm: getUTM(),
        website: form.website, recaptcha_token: token, privacy_accepted: privacy,
      });
      setDone(true);
    } catch (e) {
      if (e.response?.status === 409) {
        setDup(true); setDone(true);
      } else {
        toast.error(e.response?.data?.detail || "Failed. Please retry.");
      }
    } finally { setBusy(false); }
  };

  const wa = siteSettings?.whatsapp?.number;
  const waHref = wa ? `https://wa.me/${wa}?text=${encodeURIComponent(`Hi Cross Media, I'd like to know more about ${serviceName}.`)}` : null;
  const promise = callbackPromise || siteSettings?.enquiry?.response_time_text || "Our team will call within 24 business hours.";

  return (
    <div className="fixed inset-0 z-[9999] bg-black/70 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto" onClick={onClose} data-testid="request-call-modal">
      <div className="bg-white rounded-3xl w-full max-w-md p-6 relative my-auto shadow-2xl" onClick={e => e.stopPropagation()}>
        <button onClick={onClose} className="absolute top-4 right-4 text-slate-400 hover:text-slate-900" data-testid="rc-close"><X className="w-5 h-5" /></button>
        {done ? (
          <div className="text-center py-4">
            <div className="w-14 h-14 mx-auto rounded-full cm-gradient flex items-center justify-center mb-4"><CheckCircle2 className="w-7 h-7 text-white" /></div>
            <h3 className="text-2xl font-heading font-extrabold text-slate-900 mb-2">{dup ? "Already in the queue" : "Got it — we'll call you"}</h3>
            <p className="text-slate-600 mb-4">{dup ? "You already requested a call for this service in the last 24 hours. Our team will reach out soon." : promise}</p>
            {waHref && <a href={waHref} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 px-5 py-3 rounded-full bg-[#25D366] text-white font-semibold hover:bg-[#1eb057] transition" data-testid="rc-wa"><MessageCircle className="w-5 h-5" /> Message us on WhatsApp</a>}
          </div>
        ) : (
          <>
            <div className="text-xs font-bold cm-gradient-text uppercase tracking-widest mb-1">Request a Call</div>
            <h3 className="text-2xl font-heading font-extrabold text-slate-900 mb-1">{serviceName}</h3>
            <p className="text-sm text-slate-500 mb-4">Leave your details and our team will call you.</p>
            <input aria-hidden tabIndex={-1} className="hidden" value={form.website} onChange={e => setForm({ ...form, website: e.target.value })} />
            <input className="input-field mb-2" placeholder="Your name" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} data-testid="rc-name" />
            <div className="mb-2"><PhoneField value={form.phone} onChange={v => setForm({ ...form, phone: v })} code={form.phone_code} onCodeChange={c => setForm({ ...form, phone_code: c })} testid="rc-phone" /></div>
            <input type="email" className="input-field mb-2" placeholder="Email" value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} data-testid="rc-email" />
            <label className="block mb-2"><span className="text-[10px] font-bold text-slate-500 uppercase">Service</span>
              <input readOnly className="input-field bg-slate-50 text-slate-700 cursor-not-allowed" value={serviceName} data-testid="rc-service" /></label>
            <textarea rows={3} className="input-field mb-3" placeholder="Anything you'd like us to know (optional)" value={form.message} onChange={e => setForm({ ...form, message: e.target.value })} data-testid="rc-msg" />
            <div className="mb-3"><PrivacyConsent checked={privacy} onChange={setPrivacy} testid="rc-privacy" /></div>
            <button onClick={submit} disabled={busy || !privacy} className="btn-primary w-full justify-center disabled:opacity-50" data-testid="rc-submit">
              {busy ? "Submitting…" : "Request a Call"} <ArrowRight className="w-4 h-4" />
            </button>
            <div className="text-[10px] text-slate-400 text-center mt-2">Protected by reCAPTCHA. We reply within business hours.</div>
          </>
        )}
      </div>
    </div>
  );
}
