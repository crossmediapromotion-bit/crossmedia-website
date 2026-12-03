import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { Switch } from "@/components/ui/switch";
import { CreditsInline } from "@/components/credits/CreditsInline";

function RecordForm({ r, onDone }) {
  const [f, setF] = useState({ ...r, what_you_get: (r.what_you_get || []).join("\n"), cost_inr: r.cost_inr ?? "" });
  const set = (k) => (e) => setF(x => ({ ...x, [k]: e?.target ? e.target.value : e }));
  const save = async () => {
    try {
      await api.put(`/admin/service-records/${r.slug}`, { name: f.name, one_liner: f.one_liner, what_you_get: f.what_you_get.split("\n"), cost_inr: f.cost_inr === "" ? null : Number(f.cost_inr),
        button_action: f.button_action, published: !!f.published, order: Number(f.order) || 0 });
      toast.success("Saved"); onDone();
    } catch (e) { toast.error(formatErr(e.response?.data?.detail) || "Could not save"); }
  };
  return (
    <div className="rounded-2xl border border-pink-200 bg-white p-5 space-y-3" data-testid={`record-form-${r.slug}`}>
      <label className="block text-sm font-bold text-slate-700">Name<input className="input-field mt-1" value={f.name} onChange={set("name")} data-testid="record-name" /></label>
      <label className="block text-sm font-bold text-slate-700">Description<textarea rows={2} className="input-field mt-1" value={f.one_liner} onChange={set("one_liner")} data-testid="record-description" /></label>
      <label className="block text-sm font-bold text-slate-700">What's included <span className="font-normal text-slate-400">— one per line</span><textarea rows={3} className="input-field mt-1" value={f.what_you_get} onChange={set("what_you_get")} data-testid="record-included" /></label>
      <div className="flex flex-wrap items-end gap-4">
        <label className="text-sm font-bold text-slate-700">Rupee cost <span className="font-normal text-slate-400">(internal)</span>
          <div className="flex items-center gap-2 mt-1">₹<input type="number" min="1" className="input-field w-32" value={f.cost_inr} onChange={set("cost_inr")} data-testid="record-cost" /><CreditsInline inr={f.cost_inr} testid="record-credits" /></div></label>
        <label className="text-sm font-bold text-slate-700">Button
          <select className="input-field mt-1" value={f.button_action} onChange={set("button_action")} data-testid="record-button-action"><option value="request_call">Request a Call</option><option value="order_now">Order Now</option></select></label>
        <label className="text-sm font-bold text-slate-700">Order<input type="number" className="input-field mt-1 w-20" value={f.order} onChange={set("order")} data-testid="record-order" /></label>
        <label className="flex items-center gap-2 text-sm font-bold text-slate-700 pb-2"><Switch checked={!!f.published} onCheckedChange={set("published")} data-testid="record-published" />Published</label>
      </div>
      <div className="flex gap-2"><button type="button" onClick={save} className="btn-primary" data-testid="record-save">Save</button><button type="button" onClick={onDone} className="btn-outline" data-testid="record-cancel">Cancel</button></div>
    </div>
  );
}

export function ServiceRecords() {
  const [rows, setRows] = useState([]);
  const [edit, setEdit] = useState(null);
  const load = () => api.get("/admin/service-records").then(r => setRows(r.data));
  useEffect(() => { load(); }, []);
  return (
    <div className="space-y-3" data-testid="service-records">
      <p className="text-sm text-slate-500">Every paid service. Order Now is only allowed once a service has a rupee cost and is published.</p>
      {rows.map(r => edit === r.slug ? <RecordForm key={r.slug} r={r} onDone={() => { setEdit(null); load(); }} /> : (
        <div key={r.slug} className="rounded-2xl border border-[#EDEDF0] bg-white p-4 flex flex-wrap items-center justify-between gap-3" data-testid={`record-row-${r.slug}`}>
          <div className="min-w-0">
            <div className="font-bold text-slate-900">{r.name} {!r.published && <span className="ml-1 text-[10px] font-bold uppercase bg-slate-100 text-slate-500 rounded-full px-2 py-0.5">Unpublished</span>}</div>
            <div className="text-xs text-slate-500">{r.category} · {r.cost_inr ? `₹${Number(r.cost_inr).toLocaleString("en-IN")} = ${r.credits} credits` : "no price"} · {r.button_action === "order_now" ? "Order Now" : "Request a Call"} · order {r.order}</div>
          </div>
          <button type="button" onClick={() => setEdit(r.slug)} className="btn-outline text-sm" data-testid={`record-edit-${r.slug}`}>Edit</button>
        </div>
      ))}
    </div>
  );
}
