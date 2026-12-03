import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Switch } from "@/components/ui/switch";

function Channels({ c }) {
  if (!c) return null;
  const wa = c.whatsapp;
  const Cell = ({ name, ok, text, id }) => (
    <div className="rounded-2xl border border-[#EDEDF0] bg-white p-4" data-testid={id}>
      <div className="text-xs font-bold uppercase tracking-wider text-slate-500">{name}</div>
      <div className={`mt-1 font-bold ${ok ? "text-emerald-600" : "text-slate-500"}`}>{text}</div>
    </div>
  );
  return (
    <div className="grid sm:grid-cols-3 gap-3">
      <Cell id="channel-email" name="Email" ok={c.email.connected} text={c.email.connected ? "Connected" : "Not configured"} />
      <Cell id="channel-inapp" name="In-dashboard" ok text="Always on" />
      <Cell id="channel-whatsapp" name="WhatsApp" ok={wa.live} text={wa.live ? "Live" : `Not connected · ${wa.templates_mapped}/${wa.templates_whatsapp_on} templates mapped · ${wa.consents} consents`} />
    </div>
  );
}

function Field({ label, value, onChange, area, testid, hint }) {
  const C = area ? "textarea" : "input";
  return (
    <label className="block text-sm"><span className="font-bold text-slate-700">{label}</span>
      <C className="input-field mt-1 w-full" rows={area ? 3 : undefined} value={value || ""} onChange={e => onChange(e.target.value)} data-testid={testid} />
      {hint && <span className="text-xs text-slate-400">{hint}</span>}
    </label>
  );
}

function Editor({ t, onClose, onSaved }) {
  const [f, setF] = useState(t);
  const [pv, setPv] = useState(null);
  const set = k => v => setF(x => ({ ...x, [k]: v }));
  const body = () => ({ title: f.title, subject: f.subject, body: f.body, whatsapp_body: f.whatsapp_body, cta_label: f.cta_label, cta_url: f.cta_url,
    email: f.email, whatsapp: f.whatsapp, whatsapp_template_id: f.whatsapp_template_id, whatsapp_language: f.whatsapp_language });
  const preview = async () => { try { setPv((await api.post(`/admin/notifications/templates/${t.key}/preview`, body())).data); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); } };
  const save = async () => { try { await api.put(`/admin/notifications/templates/${t.key}`, body()); toast.success("Template saved"); onSaved(); } catch (e) { toast.error(formatErr(e.response?.data?.detail) || "Could not save"); } };
  const reset = async () => { await api.post(`/admin/notifications/templates/${t.key}/reset`); toast.success("Reset to default"); onSaved(); };
  return (
    <Dialog open onOpenChange={o => { if (!o) onClose(); }}>
      <DialogContent className="bg-white max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="template-editor">
        <DialogHeader><DialogTitle>{t.name}</DialogTitle></DialogHeader>
        <div className="flex flex-wrap gap-1.5" data-testid="template-variables">{t.variables.map(v => <code key={v} className="text-xs bg-pink-50 text-pink-700 rounded px-1.5 py-0.5">{`{{${v}}}`}</code>)}</div>
        <div className="space-y-3">
          <Field label="Title (dashboard + email subject)" value={f.title} onChange={set("title")} testid="tpl-title" />
          <Field label="Email subject override" value={f.subject} onChange={set("subject")} testid="tpl-subject" hint="Leave empty to use the title" />
          <Field label="Message" area value={f.body} onChange={set("body")} testid="tpl-body" />
          <div className="grid sm:grid-cols-2 gap-3">
            <Field label="Button label" value={f.cta_label} onChange={set("cta_label")} testid="tpl-cta-label" />
            <Field label="Button link" value={f.cta_url} onChange={set("cta_url")} testid="tpl-cta-url" />
          </div>
          <Field label="WhatsApp text override" area value={f.whatsapp_body} onChange={set("whatsapp_body")} testid="tpl-wa-body" hint="Leave empty to use the message" />
          <div className="grid sm:grid-cols-2 gap-3">
            <Field label="Approved Meta template name" value={f.whatsapp_template_id} onChange={set("whatsapp_template_id")} testid="tpl-wa-id" />
            <Field label="Meta template language" value={f.whatsapp_language} onChange={set("whatsapp_language")} testid="tpl-wa-lang" />
          </div>
          <div className="flex gap-6 text-sm">
            <label className="flex items-center gap-2"><Switch checked={!!f.email} disabled={t.essential} onCheckedChange={set("email")} data-testid="tpl-email-switch" />Email{t.essential && " (essential)"}</label>
            <label className="flex items-center gap-2"><Switch checked={!!f.whatsapp} onCheckedChange={set("whatsapp")} data-testid="tpl-wa-switch" />WhatsApp</label>
          </div>
          {pv && (
            <div className="rounded-xl border border-[#EDEDF0] p-3 space-y-2 text-sm" data-testid="template-preview">
              <div><b>Subject:</b> {pv.subject}</div>
              <div><b>Dashboard:</b> {pv.in_app_title} — {pv.in_app_body}</div>
              <div><b>WhatsApp:</b> {pv.whatsapp_text}</div>
              <div className="text-xs text-slate-500"><b>For Meta:</b> {pv.meta.body} · params: {pv.meta.params.join(", ") || "none"}</div>
              {pv.meta.issues.map(i => <div key={i} className="text-xs text-amber-700">{i}</div>)}
              <iframe title="Email preview" srcDoc={pv.email_html} className="w-full h-72 border border-[#EDEDF0] rounded-lg" />
            </div>
          )}
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={save} className="btn-primary" data-testid="tpl-save">Save</button>
            <button type="button" onClick={preview} className="btn-outline" data-testid="tpl-preview">Preview</button>
            <button type="button" onClick={reset} className="text-sm text-slate-500 underline" data-testid="tpl-reset">Reset to default</button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

const download = async (path, name) => {
  const r = await api.get(path, { responseType: "blob" });
  const a = document.createElement("a"); a.href = URL.createObjectURL(r.data); a.download = name; a.click();
};

export default function NotificationTemplates() {
  const [rows, setRows] = useState([]);
  const [ch, setCh] = useState(null);
  const [edit, setEdit] = useState(null);
  const load = () => { api.get("/admin/notifications/templates").then(r => setRows(r.data)); api.get("/admin/notifications/channels").then(r => setCh(r.data)); };
  useEffect(() => { load(); }, []);
  const groups = [...new Set(rows.map(r => r.group))];
  return (
    <div className="p-6 md:p-8 space-y-6 max-w-5xl" data-testid="admin-notification-templates">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><h1 className="text-3xl font-heading font-extrabold text-slate-900">Notification templates</h1>
          <p className="text-sm text-slate-500">Every message the platform sends. Edit wording here — no deploy needed.</p></div>
        <div className="flex gap-2">
          <button type="button" className="btn-outline" onClick={() => download("/admin/notifications/templates.csv", "notification-templates.csv")} data-testid="export-templates">Export for Meta</button>
          <button type="button" className="btn-outline" onClick={() => download("/admin/notifications/whatsapp-consents.csv", "whatsapp-consents.csv")} data-testid="export-consents">WhatsApp consents</button>
        </div>
      </div>
      <Channels c={ch} />
      {groups.map(g => (
        <div key={g} className="rounded-2xl border border-[#EDEDF0] bg-white">
          <div className="px-5 py-3 text-xs font-bold uppercase tracking-wider text-slate-500 border-b border-[#EDEDF0]">{g}</div>
          {rows.filter(r => r.group === g).map(r => (
            <button key={r.key} type="button" onClick={() => setEdit(r)} className="w-full text-left px-5 py-3 border-b border-[#EDEDF0] last:border-b-0 hover:bg-slate-50 flex justify-between gap-4" data-testid={`template-row-${r.key}`}>
              <div className="min-w-0"><div className="font-bold text-slate-900">{r.name}</div><div className="text-sm text-slate-500 truncate">{r.body}</div></div>
              <div className="shrink-0 text-xs text-slate-400 text-right">{[r.email && "Email", "Dashboard", r.whatsapp && "WhatsApp"].filter(Boolean).join(" · ")}<br />v{r.version}{r.category === "marketing" ? " · marketing" : ""}</div>
            </button>
          ))}
        </div>
      ))}
      {edit && <Editor t={edit} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); load(); }} />}
    </div>
  );
}
