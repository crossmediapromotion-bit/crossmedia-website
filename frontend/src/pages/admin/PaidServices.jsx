import { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { CreditsInline } from "@/components/credits/CreditsInline";

export default function AdminPaidServices() {
  const [tab, setTab] = useState("packages");
  return (
    <div className="p-8">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-2">Paid Services Suite</h1>
      <p className="text-slate-500 mb-6">Packages, orders and the 360° Artist Management queue.</p>
      <div className="flex gap-1 mb-6" data-testid="paid-admin-tabs">
        {[["packages", "Packages"], ["orders", "Orders"], ["mgmt", "360° Applications"], ["mgmt_config", "360° Copy & Price"]].map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} className={`text-xs px-4 py-2 rounded-full font-bold ${tab === k ? "cm-gradient text-white" : "bg-slate-100 text-slate-600"}`} data-testid={`paid-admin-tab-${k}`}>{l}</button>
        ))}
      </div>
      {tab === "packages" && <PackagesTab />}
      {tab === "orders" && <OrdersTab />}
      {tab === "mgmt" && <MgmtTab />}
      {tab === "mgmt_config" && <MgmtConfigTab />}
    </div>
  );
}

function PackagesTab() {
  const [rows, setRows] = useState([]);
  const [edits, setEdits] = useState({});
  const load = () => api.get("/admin/service-packages").then(r => setRows(r.data));
  useEffect(() => { load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const setLocal = (id, patch) => setEdits(e => ({ ...e, [id]: { ...(e[id] || {}), ...patch } }));
  const save = async (id) => {
    const patch = edits[id]; if (!patch) return;
    try {
      await api.put(`/admin/service-packages/${id}`, patch);
      toast.success("Saved");
      setEdits(e => { const c = { ...e }; delete c[id]; return c; });
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Save failed"); }
  };
  const getVal = (p, k, dv = "") => edits[p.id]?.[k] ?? p[k] ?? dv;
  const grouped = rows.reduce((a, p) => { (a[p.service_slug] = a[p.service_slug] || []).push(p); return a; }, {});
  return (
    <div className="space-y-6">
      {Object.entries(grouped).map(([svc, list]) => (
        <div key={svc}>
          <div className="text-xs font-bold text-slate-500 uppercase tracking-widest mb-2">{svc}</div>
          <div className="space-y-2">
            {list.map(p => (
              <div key={p.id} className="card p-4" data-testid={`pkg-row-${p.slug}`}>
                <div className="flex flex-wrap items-center gap-3 mb-3">
                  <div className="flex-1">
                    <input className="input-field text-sm" value={getVal(p, "name")} onChange={e => setLocal(p.id, { name: e.target.value })} data-testid={`pkg-${p.slug}-name`} />
                    <div className="text-[10px] text-slate-400 mt-1">/{p.slug}</div>
                  </div>
                  <label className="text-xs inline-flex items-center gap-2">Cost ₹ <input type="number" className="input-field w-24" value={getVal(p, "cost_inr") ?? ""} onChange={e => setLocal(p.id, { cost_inr: e.target.value === "" ? null : +e.target.value })} data-testid={`pkg-${p.slug}-cost`} /><CreditsInline inr={getVal(p, "cost_inr")} testid={`pkg-${p.slug}-credits`} /></label>
                  <label className="text-xs inline-flex items-center gap-2">Days <input type="number" className="input-field w-16" value={getVal(p, "delivery_days")} onChange={e => setLocal(p.id, { delivery_days: +e.target.value })} data-testid={`pkg-${p.slug}-days`} /></label>
                  <label className="text-xs inline-flex items-center gap-2">Revisions <input type="number" className="input-field w-16" value={getVal(p, "revisions")} onChange={e => setLocal(p.id, { revisions: +e.target.value })} data-testid={`pkg-${p.slug}-rev`} /></label>
                  <label className="text-xs inline-flex items-center gap-2">Cap/mo <input type="number" className="input-field w-16" value={getVal(p, "monthly_order_cap", 0)} onChange={e => setLocal(p.id, { monthly_order_cap: +e.target.value })} data-testid={`pkg-${p.slug}-cap`} /></label>
                  <label className="text-xs inline-flex items-center gap-2 font-bold">
                    <input type="checkbox" checked={getVal(p, "instant_checkout_enabled", true)} onChange={e => setLocal(p.id, { instant_checkout_enabled: e.target.checked })} data-testid={`pkg-${p.slug}-toggle`} />
                    Instant checkout on
                  </label>
                </div>
                <textarea rows={2} className="input-field text-sm" placeholder="What's included (one bullet per line)" value={Array.isArray(getVal(p, "scope", [])) ? getVal(p, "scope", []).join("\n") : ""} onChange={e => setLocal(p.id, { scope: e.target.value.split("\n").map(s => s.trim()).filter(Boolean) })} data-testid={`pkg-${p.slug}-scope`} />
                {edits[p.id] && <button onClick={() => save(p.id)} className="btn-primary text-xs mt-3" data-testid={`pkg-${p.slug}-save`}>Save</button>}
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

const ORDER_STATUS = ["paid_pending_brief", "brief_submitted", "in_progress", "delivered", "cancelled"];
function OrdersTab() {
  const [rows, setRows] = useState([]);
  const [status, setStatus] = useState("");
  useEffect(() => { api.get("/admin/service-orders" + (status ? `?status_filter=${status}` : "")).then(r => setRows(r.data)); }, [status]);
  const update = async (o, next) => {
    try { await api.put(`/admin/service-orders/${o.id}`, { status: next }); toast.success("Updated"); setRows(rs => rs.map(x => x.id === o.id ? { ...x, status: next } : x)); }
    catch (err) { toast.error("Failed"); }
  };
  return (
    <div>
      <div className="flex gap-1 mb-4 flex-wrap" data-testid="orders-status-filter">
        <button onClick={() => setStatus("")} className={`chip ${!status ? 'active' : ''}`}>All</button>
        {ORDER_STATUS.map(s => <button key={s} onClick={() => setStatus(s)} className={`chip ${status === s ? 'active' : ''}`} data-testid={`orders-filter-${s}`}>{s}</button>)}
      </div>
      <div className="space-y-2">
        {rows.map(o => (
          <div key={o.id} className="card p-4 flex flex-wrap items-center gap-3" data-testid={`admin-order-${o.id}`}>
            <div className="flex-1 min-w-[220px]">
              <div className="font-heading font-bold text-slate-900">{o.package_snapshot?.name}</div>
              <div className="text-xs text-slate-500">{o.customer?.name} · {o.customer?.email} · {new Date(o.created_at).toLocaleString()}</div>
              {o.brief && <details className="text-xs text-slate-600 mt-2"><summary className="cursor-pointer">Brief</summary><pre className="whitespace-pre-wrap bg-slate-50 p-2 rounded mt-1">{JSON.stringify(o.brief, null, 2)}</pre></details>}
            </div>
            <div className="text-xs cm-gradient-text font-bold">{o.credits_charged?.toLocaleString()} cr</div>
            <select value={o.status} onChange={e => update(o, e.target.value)} className="input-field text-xs w-auto" data-testid={`admin-order-${o.id}-status`}>
              {ORDER_STATUS.map(s => <option key={s} value={s}>{s}</option>)}
            </select>
          </div>
        ))}
        {rows.length === 0 && <div className="card p-8 text-center text-slate-400">No orders</div>}
      </div>
    </div>
  );
}

const MGMT_STATUS = ["applied", "under_review", "call_scheduled", "onboarded", "not_a_fit"];
function MgmtTab() {
  const [rows, setRows] = useState([]);
  useEffect(() => { api.get("/admin/mgmt-360/applications").then(r => setRows(r.data)); }, []);
  const update = async (id, patch) => {
    try { const { data } = await api.put(`/admin/mgmt-360/applications/${id}`, patch); toast.success("Updated"); setRows(rs => rs.map(x => x.id === id ? { ...x, ...data } : x)); }
    catch (err) { toast.error("Failed"); }
  };
  return (
    <div className="space-y-3">
      {rows.map(a => (
        <div key={a.id} className="card p-4" data-testid={`mgmt-app-${a.id}`}>
          <div className="flex flex-wrap justify-between gap-2 mb-2">
            <div>
              <div className="font-heading font-bold text-slate-900">{a.artist_name}</div>
              <div className="text-xs text-slate-500">{a.applicant?.email} · {a.contact_phone} · {new Date(a.created_at).toLocaleString()}</div>
            </div>
            <select value={a.status} onChange={e => update(a.id, { status: e.target.value })} className="input-field text-xs w-auto" data-testid={`mgmt-app-${a.id}-status`}>
              {MGMT_STATUS.map(s => <option key={s} value={s}>{s}</option>)}
            </select>
          </div>
          <div className="grid md:grid-cols-2 gap-4 text-sm text-slate-700">
            <div><div className="text-[10px] font-bold text-slate-500 uppercase">Situation</div>{a.current_situation}</div>
            <div><div className="text-[10px] font-bold text-slate-500 uppercase">Goals</div>{a.goals}</div>
            {a.monthly_listeners && <div><div className="text-[10px] font-bold text-slate-500 uppercase">Listeners</div>{a.monthly_listeners}</div>}
            {a.notable_releases && <div><div className="text-[10px] font-bold text-slate-500 uppercase">Releases</div>{a.notable_releases}</div>}
            {a.social_links && <div className="md:col-span-2"><div className="text-[10px] font-bold text-slate-500 uppercase">Socials</div>{a.social_links}</div>}
          </div>
          {a.status === "call_scheduled" && (
            <div className="mt-3 flex gap-2 items-center">
              <input type="datetime-local" defaultValue={a.call_scheduled_at ? a.call_scheduled_at.slice(0, 16) : ""} className="input-field text-xs w-auto" onBlur={e => update(a.id, { status: "call_scheduled", call_scheduled_at: e.target.value })} data-testid={`mgmt-app-${a.id}-when`} />
              <span className="text-[11px] text-slate-500">Call date/time</span>
            </div>
          )}
          <input placeholder="Admin note (shown to artist)" defaultValue={a.admin_note || ""} onBlur={e => update(a.id, { status: a.status, admin_note: e.target.value })} className="input-field text-xs mt-3" data-testid={`mgmt-app-${a.id}-note`} />
        </div>
      ))}
      {rows.length === 0 && <div className="card p-8 text-center text-slate-400">No applications yet</div>}
    </div>
  );
}

function MgmtConfigTab() {
  const [cfg, setCfg] = useState(null);
  useEffect(() => { api.get("/admin/mgmt-360/config").then(r => setCfg(r.data)); }, []);
  if (!cfg) return <div className="text-slate-400">Loading…</div>;
  const save = async () => {
    try { await api.put("/admin/mgmt-360/config", cfg); toast.success("Saved"); } catch (err) { toast.error("Failed"); }
  };
  const set = (k, v) => setCfg({ ...cfg, [k]: v });
  return (
    <div className="card p-6 space-y-3 max-w-2xl">
      <div>
        <div className="text-xs font-bold text-slate-500 uppercase mb-1">Headline</div>
        <input className="input-field" value={cfg.headline || ""} onChange={e => set("headline", e.target.value)} data-testid="mgmt-cfg-headline" />
      </div>
      <div>
        <div className="text-xs font-bold text-slate-500 uppercase mb-1">Sub line</div>
        <input className="input-field" value={cfg.sub_line || ""} onChange={e => set("sub_line", e.target.value)} data-testid="mgmt-cfg-subline" />
      </div>
      <div className="grid md:grid-cols-2 gap-3">
        <div>
          <div className="text-xs font-bold text-slate-500 uppercase mb-1">Starting price (₹/month)</div>
          <input type="number" className="input-field" value={cfg.starting_price_inr || 0} onChange={e => set("starting_price_inr", +e.target.value)} data-testid="mgmt-cfg-price" />
        </div>
        <div>
          <div className="text-xs font-bold text-slate-500 uppercase mb-1">Hero note (as shown)</div>
          <input className="input-field" value={cfg.hero_note || ""} onChange={e => set("hero_note", e.target.value)} data-testid="mgmt-cfg-heronote" />
        </div>
      </div>
      <div>
        <div className="text-xs font-bold text-slate-500 uppercase mb-1">Base tier label</div>
        <input className="input-field" value={cfg.base_tier_label || ""} onChange={e => set("base_tier_label", e.target.value)} data-testid="mgmt-cfg-tierlabel" />
      </div>
      <div>
        <div className="text-xs font-bold text-slate-500 uppercase mb-1">Included (one per line)</div>
        <textarea rows={6} className="input-field" value={(cfg.included || []).join("\n")} onChange={e => set("included", e.target.value.split("\n").map(s => s.trim()).filter(Boolean))} data-testid="mgmt-cfg-included" />
      </div>
      <div>
        <div className="text-xs font-bold text-slate-500 uppercase mb-1">Footer note</div>
        <textarea rows={2} className="input-field" value={cfg.footer_note || ""} onChange={e => set("footer_note", e.target.value)} data-testid="mgmt-cfg-footer" />
      </div>
      <div>
        <div className="text-xs font-bold text-slate-500 uppercase mb-1">Button label</div>
        <input className="input-field" value={cfg.button_label || ""} onChange={e => set("button_label", e.target.value)} data-testid="mgmt-cfg-btn" />
      </div>
      <button onClick={save} className="btn-primary" data-testid="mgmt-cfg-save">Save</button>
    </div>
  );
}
