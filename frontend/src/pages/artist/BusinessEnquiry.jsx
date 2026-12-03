import { useEffect, useState } from "react";
import { toast } from "sonner";
import { CheckCircle2 } from "lucide-react";
import api from "@/lib/api";
import PhoneField from "@/components/PhoneField";
import { validateWithDial, phoneParts } from "@/components/phone/PhoneInput";
import { useAuth } from "@/context/AuthContext";
import { LeaveGuard } from "@/components/nav/LeaveGuard";

const L = ({ children, opt }) => <label className="text-xs font-bold text-slate-500 uppercase mb-1 block">{children}{opt ? <span className="normal-case font-normal text-slate-400"> (optional)</span> : <span className="text-pink-600"> *</span>}</label>;

export default function BusinessEnquiry({ proposal = false }) {
  const { user } = useAuth();
  const pp = phoneParts(user?.phone || "");
  const [opts, setOpts] = useState(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const blank = () => ({ company_name: user?.company_name || "", contact_person: user?.name || "", email: user?.email || "", phone: pp.phone, phone_code: pp.phone_code, planning: "", details: "", budget: "", live_date: "" });
  const [f, setF] = useState(blank);
  useEffect(() => { api.get("/business/enquiry-options").then(r => setOpts(r.data)); }, []);
  useEffect(() => { setDone(false); setF(s => ({ ...s, planning: proposal && opts ? opts.proposal_plan : "" })); }, [proposal, opts]);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    if (busy) return;
    const pv = validateWithDial(f.phone, f.phone_code);
    if (!pv.ok) return toast.error(pv.error);
    setBusy(true);
    try {
      await api.post("/business/enquiries", { ...f, phone: `${f.phone_code}${f.phone}`, source: proposal ? "custom_proposal" : "talk_to_us" });
      setDone(true); setF(blank());
    } catch (err) { toast.error(err.response?.data?.detail || "Could not send. Please try again."); }
    finally { setBusy(false); }
  };

  if (!opts) return null;
  const plans = proposal ? [opts.proposal_plan, ...opts.plans] : opts.plans;
  const dirty = !done && !!(f.details || f.budget || f.live_date || (f.planning && f.planning !== (proposal ? opts.proposal_plan : "")));
  return (
    <div className="p-4 md:p-8 max-w-2xl" data-testid={proposal ? "custom-proposal-page" : "talk-to-us-page"}>
      <LeaveGuard when={dirty} />
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">{proposal ? "Custom Proposal" : "Talk to Us"}</h1>
      <p className="text-sm text-slate-500 mt-1 mb-6">{proposal ? "Tell us what you need and our team will build a plan around it." : "Planning something large? Tell us about it and our team will get in touch."}</p>
      {done ? (
        <div className="card p-6 flex items-start gap-3" data-testid="business-enquiry-done">
          <CheckCircle2 className="w-6 h-6 text-emerald-600 shrink-0" />
          <div><div className="font-heading font-bold text-slate-900">Thanks, we have it.</div><div className="text-sm text-slate-500">Our team will contact you on the phone or email you shared.</div>
            <button onClick={() => setDone(false)} className="text-sm text-pink-600 font-semibold mt-2" data-testid="business-enquiry-another">Send another</button></div>
        </div>
      ) : (
        <form onSubmit={submit} className="card p-6 space-y-4" data-testid="business-enquiry-form">
          <div className="grid md:grid-cols-2 gap-4">
            <div><L>Company name</L><input required className="input-field" value={f.company_name} onChange={set("company_name")} data-testid="be-company" /></div>
            <div><L>Contact person</L><input required className="input-field" value={f.contact_person} onChange={set("contact_person")} data-testid="be-contact" /></div>
            <div><L>Phone</L><PhoneField value={f.phone} onChange={v => setF({ ...f, phone: v })} code={f.phone_code} onCodeChange={c => setF(s => ({ ...s, phone_code: c }))} testid="be-phone" /></div>
            <div><L>Email</L><input required type="email" className="input-field" value={f.email} onChange={set("email")} data-testid="be-email" /></div>
          </div>
          <div><L>What are you planning?</L>
            <select required className="input-field" value={f.planning} onChange={set("planning")} data-testid="be-planning"><option value="">Choose one</option>{plans.map(p => <option key={p}>{p}</option>)}</select></div>
          <div><L>Tell us about it</L><textarea required rows={4} maxLength={4000} className="input-field" value={f.details} onChange={set("details")} data-testid="be-details" /></div>
          <div className="grid md:grid-cols-2 gap-4">
            <div><L opt>Approximate budget range</L>
              <select className="input-field" value={f.budget} onChange={set("budget")} data-testid="be-budget"><option value="">Prefer not to say</option>{opts.budgets.map(b => <option key={b}>{b}</option>)}</select></div>
            <div><L opt>When do you need it live?</L><input type="date" className="input-field" value={f.live_date} onChange={set("live_date")} data-testid="be-live-date" /></div>
          </div>
          <button disabled={busy} className="btn-primary disabled:opacity-40" data-testid="be-submit">{busy ? "Sending…" : proposal ? "Request a proposal" : "Send to our team"}</button>
        </form>
      )}
    </div>
  );
}
