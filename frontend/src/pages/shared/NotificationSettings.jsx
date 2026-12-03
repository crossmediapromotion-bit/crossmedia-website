import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { Switch } from "@/components/ui/switch";

function Row({ title, desc, children, testid }) {
  return (
    <div className="flex items-start justify-between gap-4 py-4 border-t border-[#EDEDF0] first:border-t-0" data-testid={testid}>
      <div><div className="font-bold text-slate-900">{title}</div><p className="text-sm text-slate-500">{desc}</p></div>
      <div className="shrink-0 pt-1">{children}</div>
    </div>
  );
}

export default function NotificationSettings() {
  const [p, setP] = useState(null);
  const [consent, setConsent] = useState(false);
  const load = () => api.get("/me/notification-preferences").then(r => setP(r.data));
  useEffect(() => { load(); }, []);
  const save = async (body) => {
    try { await api.put("/me/notification-preferences", body); toast.success("Saved"); load(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail) || "Could not save"); }
  };
  if (!p) return <div className="p-8 text-slate-400">Loading…</div>;
  const waOff = !p.whatsapp_available;
  return (
    <div className="p-6 md:p-8 max-w-2xl space-y-6" data-testid="notification-settings-page">
      <div>
        <h1 className="text-3xl font-heading font-extrabold text-slate-900">Notification settings</h1>
        <p className="text-sm text-slate-500 mt-1">Choose how we reach you. Essential messages — security alerts, email confirmation and tax invoices — are always sent by email.</p>
      </div>
      <div className="rounded-2xl border border-[#EDEDF0] bg-white px-5">
        <Row title="Email" desc="Campaign updates, payments and account news by email." testid="pref-email-row">
          <Switch checked={p.email} onCheckedChange={v => save({ email: v })} data-testid="pref-email-switch" />
        </Row>
        <Row title={<span>WhatsApp {waOff && <span className="ml-2 text-xs font-bold text-pink-600 bg-pink-50 rounded-full px-2 py-0.5" data-testid="pref-whatsapp-soon">Coming soon</span>}</span>}
          desc={p.whatsapp_number ? `Updates on WhatsApp at ${p.whatsapp_number}.` : "Updates on WhatsApp at the number on your account."} testid="pref-whatsapp-row">
          <Switch checked={p.whatsapp} disabled={waOff || (!p.whatsapp && !consent)} onCheckedChange={v => save({ whatsapp: v, whatsapp_consent: v ? consent : undefined })} data-testid="pref-whatsapp-switch" />
        </Row>
        {!p.whatsapp && (
          <label className={`flex items-start gap-2 text-sm pb-4 -mt-1 ${waOff ? "text-slate-400" : "text-slate-600 cursor-pointer"}`} data-testid="pref-whatsapp-consent">
            <input type="checkbox" className="mt-1" disabled={waOff} checked={consent} onChange={e => setConsent(e.target.checked)} data-testid="pref-whatsapp-consent-checkbox" />
            <span>{p.consent_text}</span>
          </label>
        )}
        {p.whatsapp && p.whatsapp_consent?.at && <p className="text-xs text-slate-400 pb-4" data-testid="pref-whatsapp-consent-record">Consent given {new Date(p.whatsapp_consent.at).toLocaleString()}</p>}
        <Row title="In-dashboard" desc="The bell in your dashboard. Always on, so nothing important is missed." testid="pref-inapp-row">
          <Switch checked disabled data-testid="pref-inapp-switch" />
        </Row>
      </div>
    </div>
  );
}
