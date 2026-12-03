import { useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { X, Upload, Wallet, Scale } from "lucide-react";
import api from "@/lib/api";
import PhoneField from "@/components/PhoneField";
import { validateWithDial, phoneParts } from "@/components/phone/PhoneInput";
import { useAuth } from "@/context/AuthContext";
import { LeaveGuard } from "@/components/nav/LeaveGuard";

const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const addDays = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return iso(d); };
const newKey = () => (window.crypto?.randomUUID ? window.crypto.randomUUID() : `${Date.now()}-${Math.random()}`);

const Label = ({ children, opt }) => <label className="text-xs font-bold text-slate-500 uppercase mb-1 block">{children}{opt ? <span className="normal-case font-normal text-slate-400"> (optional)</span> : <span className="text-pink-600"> *</span>}</label>;

export function LegalConsultForm({ offer, wallet, onClose, onBooked }) {
  const { user } = useAuth();
  const pp = phoneParts(user?.phone || user?.whatsapp || "");
  const [f, setF] = useState({ topic: "", description: "", preferred_date: "", preferred_time: "", alternate_date: "", language: "", phone: pp.phone, phone_code: pp.phone_code });
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newKey());
  const busyRef = useRef(false);
  const min = useMemo(() => addDays(1), []);
  const max = useMemo(() => addDays(offer.window_days || 14), [offer.window_days]);
  const have = (wallet?.purchased_credits || 0) + (offer.referral_ok ? wallet?.bonus_credits || 0 : 0);
  const short = offer.credits - have;
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  const pick = (e) => {
    const x = e.target.files?.[0];
    e.target.value = "";
    if (!x) return;
    if (!/\.(pdf|docx)$/i.test(x.name)) return toast.error("Attach a PDF or DOCX file.");
    if (x.size > 10 * 1024 * 1024) return toast.error("The document is larger than 10 MB.");
    setFile(x);
  };

  const submit = async () => {
    if (busyRef.current) return;
    if (!f.topic || !f.description.trim() || !f.preferred_date || !f.preferred_time || !f.language) return toast.error("Please fill in every required field.");
    const pv = validateWithDial(f.phone, f.phone_code);
    if (!pv.ok) return toast.error(pv.error);
    busyRef.current = true; setBusy(true);
    const fd = new FormData();
    ["topic", "description", "preferred_date", "preferred_time", "alternate_date", "language"].forEach(k => fd.append(k, f[k]));
    fd.append("phone", `${f.phone_code}${f.phone}`);
    fd.append("idem_key", key.current);
    if (file) fd.append("file", file);
    try {
      const { data } = await api.post("/legal-consult/bookings", fd, { headers: { "Content-Type": "multipart/form-data" } });
      if (data.warning) toast.warning(data.warning); else toast.success(`Requested. ${data.credits_charged} credits used.`);
      onBooked?.(data);
    } catch (err) {
      toast.error(err.response?.data?.detail || "Booking failed. Please try again.");
      busyRef.current = false; setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/60 z-[60] flex items-start md:items-center justify-center p-4 overflow-y-auto" onClick={onClose}>
      <div className="bg-white rounded-2xl w-full max-w-lg p-6 my-6" onClick={e => e.stopPropagation()} data-testid="lawyer-form">
        <LeaveGuard when={!!(f.topic || f.description || f.preferred_date || f.preferred_time || f.alternate_date || f.language || file)} />
        <div className="flex justify-between items-start mb-2">
          <div>
            <div className="text-2xl font-heading font-extrabold text-slate-900">Connect to a Lawyer</div>
            <div className="cm-gradient-text font-heading font-extrabold" data-testid="lawyer-form-credits">{offer.credits.toLocaleString("en-IN")} credits</div>
          </div>
          <button onClick={onClose} aria-label="Close" data-testid="lawyer-form-close"><X className="w-5 h-5 text-slate-400" /></button>
        </div>
        <div className="flex items-start gap-2 text-sm text-slate-700 bg-[#FDEBF1] rounded-xl p-3 mb-4" data-testid="lawyer-form-disclaimer"><Scale className="w-4 h-4 text-pink-600 shrink-0" /><span>{offer.disclaimer}</span></div>
        <div className="space-y-3">
          <div><Label>What do you need help with?</Label>
            <select className="input-field" value={f.topic} onChange={set("topic")} data-testid="lawyer-topic"><option value="">Choose one</option>{offer.topics.map(t => <option key={t}>{t}</option>)}</select></div>
          <div><Label>Tell us briefly about it</Label>
            <textarea rows={3} maxLength={3000} className="input-field" value={f.description} onChange={set("description")} data-testid="lawyer-description" /></div>
          <div className="grid grid-cols-2 gap-3">
            <div><Label>Preferred date</Label><input type="date" min={min} max={max} className="input-field" value={f.preferred_date} onChange={set("preferred_date")} data-testid="lawyer-date" /></div>
            <div><Label>Preferred time</Label>
              <select className="input-field" value={f.preferred_time} onChange={set("preferred_time")} data-testid="lawyer-time"><option value="">Choose</option>{offer.times.map(t => <option key={t}>{t}</option>)}</select></div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div><Label opt>Alternate date</Label><input type="date" min={min} max={max} className="input-field" value={f.alternate_date} onChange={set("alternate_date")} data-testid="lawyer-alt-date" /></div>
            <div><Label>Preferred language</Label>
              <select className="input-field" value={f.language} onChange={set("language")} data-testid="lawyer-language"><option value="">Choose</option>{offer.languages.map(t => <option key={t}>{t}</option>)}</select></div>
          </div>
          <div className="text-[11px] text-slate-400 -mt-1">Dates within the next {offer.window_days} days. Our team confirms the actual slot.</div>
          <div><Label>Phone</Label><PhoneField value={f.phone} onChange={v => setF({ ...f, phone: v })} code={f.phone_code} onCodeChange={c => setF(s => ({ ...s, phone_code: c }))} testid="lawyer-phone" /></div>
          <div><Label opt>Attach a document</Label>
            <label className="text-xs cursor-pointer inline-flex items-center gap-1 bg-slate-100 rounded-full px-3 py-1.5 hover:bg-slate-200">
              <Upload className="w-3 h-3" /> {file ? "Replace file" : "Choose PDF or DOCX"}
              <input type="file" accept=".pdf,.docx" className="hidden" onChange={pick} data-testid="lawyer-file" />
            </label>
            {file && <div className="flex items-center gap-2 text-xs text-slate-600 mt-1" data-testid="lawyer-file-name"><span className="truncate">{file.name}</span><button onClick={() => setFile(null)} aria-label="Remove file"><X className="w-3 h-3" /></button></div>}
            <div className="text-[11px] text-slate-400 mt-1">Max 10 MB. Kept private, seen only by the team member handling your booking, and deleted 90 days after the consultation.</div>
          </div>
          {short > 0 ? (
            <div className="flex items-center justify-between gap-2 p-3 rounded-xl bg-red-50 border border-red-200 text-sm text-red-700" data-testid="lawyer-short">
              <span>You need {short.toLocaleString("en-IN")} more credits</span>
              <a href="/artist/wallet?buy=1" className="btn-primary text-xs"><Wallet className="w-3 h-3" /> Buy Credits</a>
            </div>
          ) : (
            <button onClick={submit} disabled={busy} className="btn-primary w-full disabled:opacity-40" data-testid="lawyer-submit">{busy ? "Requesting…" : `Request consultation — ${offer.credits.toLocaleString("en-IN")} credits`}</button>
          )}
        </div>
      </div>
    </div>
  );
}
