import { useEffect, useState } from "react";
import { FromDashboardBack } from "@/components/nav/BackLink";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { Switch } from "@/components/ui/switch";
import { CreditsInline } from "@/components/credits/CreditsInline";
import { ServiceRecords } from "@/components/admin/ServiceRecords";
import { BundleSheet } from "@/components/admin/BundleSheet";
import { useAuth } from "@/context/AuthContext";

const EMPTY = { name: "", description: "", scope: "", cost_inr: "", published: false, sort_order: 0, service_slug: "", category: "" };

function useBundleCats() {
  const [c, setC] = useState([]);
  const load = () => api.get("/admin/bundle-categories").then(r => setC(r.data.items)).catch(() => {});
  useEffect(() => { load(); }, []);
  return [c, load];
}

function CategoryEditor({ onSaved }) {
  const [cats, reload] = useBundleCats();
  const [txt, setTxt] = useState(null);
  if (txt === null) return <button type="button" onClick={() => setTxt(cats.join("\n"))} className="text-xs font-semibold text-pink-600" data-testid="bundle-cats-edit">Manage categories ({cats.join(", ")})</button>;
  const save = () => api.put("/admin/bundle-categories", { items: txt.split("\n") }).then(() => { toast.success("Categories saved"); setTxt(null); reload(); onSaved?.(); }).catch(e => toast.error(formatErr(e.response?.data?.detail)));
  return (
    <div className="rounded-2xl border border-[#EDEDF0] bg-white p-4 space-y-2" data-testid="bundle-cats">
      <div className="text-sm font-bold text-slate-700">Bundle categories <span className="font-normal text-slate-400">— one per line</span></div>
      <textarea rows={5} className="input-field text-sm" value={txt} onChange={e => setTxt(e.target.value)} data-testid="bundle-cats-text" />
      <div className="flex gap-2"><button type="button" onClick={save} className="btn-primary text-xs" data-testid="bundle-cats-save">Save categories</button><button type="button" onClick={() => setTxt(null)} className="btn-outline text-xs">Cancel</button></div>
    </div>
  );
}

function Form({ kind, item, slugs, onDone, onSheet }) {
  const nameKey = kind === "pages" ? "title" : "name";
  const [f, setF] = useState(item ? { ...item, name: item[nameKey], scope: (item.scope || []).join("\n") } : { ...EMPTY, service_slug: slugs[0]?.slug || "" });
  const [cats] = useBundleCats();
  const set = (k) => (e) => setF({ ...f, [k]: e?.target ? e.target.value : e });
  const save = async () => {
    const body = { [nameKey]: f.name, description: f.description, cost_inr: f.cost_inr === "" ? null : Number(f.cost_inr), published: !!f.published, sort_order: Number(f.sort_order) || 0 };
    if (kind === "pages") body.category = f.category || "";
    if (kind === "service") { body.service_slug = f.service_slug; body.scope = f.scope.split("\n").map(s => s.trim()).filter(Boolean); }
    if (!body[nameKey]?.trim() || !(body.cost_inr > 0)) return toast.error("Name and rupee cost are required");
    const base = kind === "pages" ? "/admin/pages-packages" : "/admin/service-packages";
    try { item ? await api.put(`${base}/${item.id}`, body) : await api.post(base, body); toast.success("Saved"); onDone(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail) || "Could not save"); }
  };
  return (
    <div className="rounded-2xl border border-pink-200 bg-white p-5 space-y-3" data-testid={`${kind}-form`}>
      {kind === "service" && !item && (
        <label className="block text-sm font-bold text-slate-700">Service
          <select className="input-field mt-1" value={f.service_slug} onChange={set("service_slug")} data-testid="form-service">{slugs.map(s => <option key={s.slug} value={s.slug}>{s.name}</option>)}</select>
        </label>
      )}
      <label className="block text-sm font-bold text-slate-700">Name<input className="input-field mt-1" value={f.name} onChange={set("name")} data-testid="form-name" /></label>
      <label className="block text-sm font-bold text-slate-700">Description <span className="font-normal text-slate-400">— one or two lines the artist sees</span>
        <textarea rows={2} className="input-field mt-1" value={f.description || ""} onChange={set("description")} data-testid="form-description" /></label>
      {kind === "pages" && <label className="block text-sm font-bold text-slate-700">Category
        <select className="input-field mt-1" value={f.category || ""} onChange={set("category")} data-testid="form-category">
          <option value="">Choose a category</option>
          {[...new Set([...cats, ...(f.category ? [f.category] : [])])].map(c => <option key={c} value={c}>{c}</option>)}
        </select></label>}
      {kind === "service" && <label className="block text-sm font-bold text-slate-700">What's included <span className="font-normal text-slate-400">— one item per line</span>
        <textarea rows={3} className="input-field mt-1" value={f.scope} onChange={set("scope")} data-testid="form-scope" /></label>}
      {kind === "pages" && (item ? <BundleSheet bundle={item} canEdit onSaved={onSheet} /> : <div className="text-xs text-slate-500" data-testid="sheet-save-first">Save the bundle first, then upload the Excel sheet of its pages.</div>)}
      <div className="flex flex-wrap items-end gap-4">
        <label className="text-sm font-bold text-slate-700">Rupee cost <span className="font-normal text-slate-400">(what it costs us)</span>
          <div className="flex items-center gap-2 mt-1">₹<input type="number" min="1" className="input-field w-32" value={f.cost_inr ?? ""} onChange={set("cost_inr")} data-testid="form-cost" /><CreditsInline inr={f.cost_inr} testid="form-credits" kind={kind === "pages" ? "bundle" : undefined} /></div>
        </label>
        <label className="text-sm font-bold text-slate-700">Display position <span className="font-normal text-slate-400">(1 shows first)</span><input type="number" className="input-field mt-1 w-20" value={f.sort_order} onChange={set("sort_order")} data-testid="form-order" /></label>
        <label className="flex items-center gap-2 text-sm font-bold text-slate-700 pb-2"><Switch checked={!!f.published} onCheckedChange={set("published")} data-testid="form-published" />Published</label>
      </div>
      <div className="flex gap-2"><button type="button" onClick={save} className="btn-primary" data-testid="form-save">Save</button><button type="button" onClick={() => onDone(true)} className="btn-outline" data-testid="form-cancel">Cancel</button></div>
    </div>
  );
}

function List({ kind, items, slugs, reload }) {
  const { user } = useAuth();
  const canEdit = kind !== "pages" || ["owner", "finance"].includes(user?.admin_role || "owner");
  const [edit, setEdit] = useState(null);
  const nameKey = kind === "pages" ? "title" : "name";
  const del = async (it) => {
    if (!window.confirm(`Delete "${it[nameKey]}"?`)) return;
    await api.delete(`${kind === "pages" ? "/admin/pages-packages" : "/admin/service-packages"}/${it.id}`); toast.success("Deleted"); reload();
  };
  const done = () => { setEdit(null); reload(); };
  return (
    <div className="space-y-3">
      {canEdit && <div className="flex flex-wrap items-center gap-4"><button type="button" onClick={() => setEdit("new")} className="btn-primary" data-testid={`${kind}-add`}>Add {kind === "pages" ? "bundle" : "package"}</button>{kind === "pages" && <CategoryEditor />}</div>}
      {!canEdit && <div className="text-xs text-slate-500" data-testid="pages-view-only">View only — Owner and Finance can change bundles and pricing.</div>}
      {edit === "new" && <Form kind={kind} slugs={slugs} onDone={done} />}
      {items.length === 0 && edit !== "new" && <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800" data-testid={`${kind}-empty`}>{kind === "pages" ? "No page bundles yet — the Pages Network shows as unavailable to artists." : "No service packages yet — these services show as unavailable."}</div>}
      {items.map(it => edit?.id === it.id ? <Form key={it.id} kind={kind} item={items.find(x => x.id === it.id)} slugs={slugs} onDone={done} onSheet={reload} /> : (
        <div key={it.id} className="rounded-2xl border border-[#EDEDF0] bg-white p-4 flex flex-wrap items-center justify-between gap-3" data-testid={`${kind}-row-${it.id}`}>
          <div className="min-w-0">
            <div className="font-bold text-slate-900">{it[nameKey]} {!it.published && <span className="ml-1 text-[10px] font-bold uppercase bg-slate-100 text-slate-500 rounded-full px-2 py-0.5">Unpublished</span>}</div>
            <div className="text-xs text-slate-500">{kind === "service" ? `${(it.service_slug || "").replace(/_/g, " ")} · ` : ""}{it.cost_inr != null ? `₹${Number(it.cost_inr).toLocaleString("en-IN")} = ` : ""}{it.credits ?? "—"} credits{kind === "pages" ? ` · ${it.category || "no category"} · ${it.num_pages || 0} rows in sheet` : ""} · display position {it.sort_order ?? 0}</div>
          </div>
          {canEdit ? <div className="flex gap-2"><button type="button" onClick={() => setEdit(it)} className="btn-outline text-sm" data-testid={`${kind}-edit-${it.id}`}>Edit</button><button type="button" onClick={() => del(it)} className="text-sm text-rose-600" data-testid={`${kind}-delete-${it.id}`}>Delete</button></div>
            : <div className="w-full"><BundleSheet bundle={it} canEdit={false} /></div>}
        </div>
      ))}
    </div>
  );
}

export default function BundleEditor() {
  const [tab, setTab] = useState("pages");
  const [pages, setPages] = useState([]);
  const [svc, setSvc] = useState([]);
  const [slugs, setSlugs] = useState([]);
  const load = () => { api.get("/admin/pages-packages").then(r => setPages(r.data)); api.get("/admin/service-packages").then(r => setSvc(r.data)); };
  useEffect(() => { load(); api.get("/admin/service-slugs").then(r => setSlugs(r.data)); }, []);
  return (
    <div className="p-6 md:p-8 max-w-4xl" data-testid="bundle-editor-page">
      <FromDashboardBack />
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Bundles & packages</h1>
      <p className="text-sm text-slate-500 mt-1">Enter what each item costs us in rupees. Credits are worked out automatically and can't be typed by hand.</p>
      <div className="flex gap-2 my-5">
        {[["pages", "Pages bundles"], ["service", "Service packages"], ["records", "Services"]].map(([k, l]) => <button key={k} type="button" onClick={() => setTab(k)} className={`px-4 py-2 rounded-full text-sm font-bold ${tab === k ? "bg-slate-900 text-white" : "bg-white border border-[#EDEDF0] text-slate-600"}`} data-testid={`tab-${k}`}>{l}</button>)}
      </div>
      {tab === "records" ? <ServiceRecords /> : tab === "pages" ? <List kind="pages" items={pages} slugs={slugs} reload={load} /> : <List kind="service" items={svc} slugs={slugs} reload={load} />}
    </div>
  );
}
