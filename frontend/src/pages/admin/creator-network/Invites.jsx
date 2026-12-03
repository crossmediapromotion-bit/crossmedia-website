import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { fmtDate } from "@/lib/money";

const copy = async (t) => { try { await navigator.clipboard.writeText(t); toast.success("Message copied"); } catch { toast.error("Could not copy"); } };

export function InviteActions({ inv, onSent }) {
  const [sentAt, setSentAt] = useState(inv.whatsapp_invite_sent_at);
  const wa = async () => {
    window.open(inv.whatsapp_url, "_blank", "noopener");
    try { const { data } = await api.post(`/admin/creators/records/${inv.id}/whatsapp-sent`); setSentAt(data.whatsapp_invite_sent_at); onSent?.(); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="flex items-center gap-2 flex-wrap">
      <button type="button" onClick={wa} className="px-3 py-1.5 rounded-full bg-[#25D366] text-white text-xs font-bold" data-testid={`invite-wa-${inv.id}`}>Send on WhatsApp</button>
      <button type="button" onClick={() => copy(inv.message)} className="px-3 py-1.5 rounded-full border border-[#EDEDF0] text-xs font-bold" data-testid={`invite-copy-${inv.id}`}>Copy message</button>
      {sentAt && <span className="text-xs text-emerald-700" data-testid={`invite-wa-sent-${inv.id}`}>WhatsApp sent {fmtDate(sentAt)}</span>}
    </div>
  );
}

export function InviteList({ results, onSent }) {
  return (
    <ul className="space-y-3 max-h-[60vh] overflow-y-auto" data-testid="invite-list">
      {results.map(r => (
        <li key={r.id} className="border-b border-[#EDEDF0] pb-3" data-testid={`invite-item-${r.id}`}>
          <div className="text-sm font-semibold">{r.name} <span className="text-xs text-slate-500 font-normal">{r.phone}</span></div>
          {r.error ? <div className="text-xs text-red-600">{r.error}</div> : <>
            <div className="text-xs text-slate-500 mb-1">{r.email_sent ? `Email sent to ${r.email}` : "No email on file — WhatsApp only"}</div>
            <InviteActions inv={r} onSent={onSent} />
          </>}
        </li>
      ))}
    </ul>
  );
}

export function TemplateEditor({ onSaved }) {
  const [t, setT] = useState(null);
  useEffect(() => { api.get("/admin/creators/invite-template").then(r => setT(r.data)); }, []);
  if (!t) return null;
  const save = async () => { try { await api.put("/admin/creators/invite-template", t); toast.success("Template saved"); onSaved(); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); } };
  return (
    <div className="space-y-3" data-testid="invite-template-editor">
      <label className="block"><div className="text-xs font-bold text-slate-600 mb-1">Email subject</div><input className="input-field" value={t.email_subject} onChange={e => setT({ ...t, email_subject: e.target.value })} data-testid="invite-tpl-subject" /></label>
      <label className="block"><div className="text-xs font-bold text-slate-600 mb-1">Message (WhatsApp and email). Placeholders: {"{name}"}, {"{claim_link}"}</div>
        <textarea className="input-field min-h-[140px]" value={t.whatsapp_template} onChange={e => setT({ ...t, whatsapp_template: e.target.value })} data-testid="invite-tpl-body" /></label>
      <button type="button" onClick={save} className="btn-primary" data-testid="invite-tpl-save">Save template</button>
    </div>
  );
}
