import { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";

const DAYS = [["1", "Mon"], ["2", "Tue"], ["3", "Wed"], ["4", "Thu"], ["5", "Fri"], ["6", "Sat"], ["7", "Sun"]];

export default function SiteSettings() {
  const [s, setS] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { api.get("/admin/site-settings").then(r => setS(r.data)); }, []);

  if (!s) return <div className="p-8 text-slate-400">Loading…</div>;

  const save = async (patch) => {
    setBusy(true);
    try { const r = await api.put("/admin/site-settings", patch); setS(r.data); toast.success("Saved"); }
    catch { toast.error("Save failed"); }
    finally { setBusy(false); }
  };

  const set = (path, v) => setS(prev => {
    const c = { ...prev };
    const parts = path.split(".");
    let cur = c;
    for (let i = 0; i < parts.length - 1; i++) { cur[parts[i]] = { ...cur[parts[i]] }; cur = cur[parts[i]]; }
    cur[parts[parts.length - 1]] = v;
    return c;
  });

  const toggleDay = (d) => {
    const cur = new Set((s.hours?.days || []).map(String));
    if (cur.has(d)) cur.delete(d); else cur.add(d);
    set("hours.days", [...cur].map(Number).sort());
  };

  return (
    <div className="p-6 md:p-8 max-w-3xl">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-1">Site Settings</h1>
      <p className="text-sm text-slate-500 mb-6">WhatsApp numbers, business hours, response times and message prefills.</p>

      <div className="card p-6 mb-4">
        <div className="font-heading font-bold text-slate-900 mb-3">WhatsApp numbers</div>
        <div className="grid md:grid-cols-2 gap-3 mb-3">
          <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Primary</div><input className="input-field" value={s.whatsapp?.primary || ""} onChange={e => set("whatsapp.primary", e.target.value)} data-testid="wa-primary" /></div>
          <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Secondary</div><input className="input-field" value={s.whatsapp?.secondary || ""} onChange={e => set("whatsapp.secondary", e.target.value)} data-testid="wa-secondary" /></div>
        </div>
        <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Routing</div>
        <div className="flex gap-2">
          {[["primary", "Primary only"], ["roundrobin", "Alternate (round robin)"]].map(([v, l]) => (
            <button key={v} onClick={() => set("whatsapp.mode", v)} className={`text-xs px-3 py-1.5 rounded-full font-semibold ${s.whatsapp?.mode === v ? "cm-gradient text-white" : "bg-slate-100 text-slate-600"}`} data-testid={`wa-mode-${v}`}>{l}</button>
          ))}
        </div>
        <button onClick={() => save({ whatsapp: s.whatsapp })} disabled={busy} className="btn-primary mt-3" data-testid="save-wa">Save WhatsApp</button>
      </div>

      <div className="card p-6 mb-4">
        <div className="font-heading font-bold text-slate-900 mb-3">Business hours</div>
        <div className="flex gap-2 mb-3 flex-wrap">{DAYS.map(([d, l]) => <button key={d} onClick={() => toggleDay(d)} className={`text-xs w-14 py-1.5 rounded-full font-semibold ${(s.hours?.days || []).map(String).includes(d) ? "cm-gradient text-white" : "bg-slate-100 text-slate-600"}`} data-testid={`day-${d}`}>{l}</button>)}</div>
        <div className="grid grid-cols-2 gap-3">
          <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Open</div><input type="time" className="input-field" value={s.hours?.open || ""} onChange={e => set("hours.open", e.target.value)} data-testid="hours-open" /></div>
          <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Close</div><input type="time" className="input-field" value={s.hours?.close || ""} onChange={e => set("hours.close", e.target.value)} data-testid="hours-close" /></div>
        </div>
        <button onClick={() => save({ hours: s.hours })} disabled={busy} className="btn-primary mt-3" data-testid="save-hours">Save hours</button>
      </div>

      <div className="card p-6 mb-4">
        <div className="font-heading font-bold text-slate-900 mb-3">Response time text</div>
        <input className="input-field mb-2" value={s.enquiry?.response_time_text || ""} onChange={e => set("enquiry.response_time_text", e.target.value)} data-testid="enq-response-time" />
        <div className="text-xs text-slate-500 mb-3">Shown on the enquiry confirmation and in the WhatsApp tooltip.</div>
        <button onClick={() => save({ enquiry: s.enquiry })} disabled={busy} className="btn-primary" data-testid="save-response">Save</button>
      </div>

      <div className="card p-6">
        <div className="font-heading font-bold text-slate-900 mb-3">WhatsApp pre-filled messages</div>
        <div className="text-xs text-slate-500 mb-3">Use <code className="bg-slate-100 rounded px-1">{"{service}"}</code> as a placeholder on the services key.</div>
        {["home", "services", "pricing", "show_bookings", "free_services", "calculator", "default"].map(k => (
          <div key={k} className="mb-2">
            <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">{k}</div>
            <input className="input-field" value={(s.prefills || {})[k] || ""} onChange={e => set(`prefills.${k}`, e.target.value)} data-testid={`prefill-${k}`} />
          </div>
        ))}
        <button onClick={() => save({ prefills: s.prefills })} disabled={busy} className="btn-primary mt-3" data-testid="save-prefills">Save prefills</button>
      </div>
    </div>
  );
}
