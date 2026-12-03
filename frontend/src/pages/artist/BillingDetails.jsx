import { useEffect, useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { BackLink } from "@/components/nav/BackLink";
import { AddressSummary, BillingForm } from "@/components/billing/BillingForm";

export default function BillingDetails() {
  const [rows, setRows] = useState([]);
  const [editing, setEditing] = useState(null);
  const load = () => api.get("/billing/addresses").then(r => setRows(r.data));
  useEffect(() => { load(); }, []);
  const remove = async (id) => { await api.delete(`/billing/addresses/${id}`); toast.success("Removed"); load(); };

  return (
    <div className="p-8 space-y-6 max-w-3xl" data-testid="billing-details-page">
      <BackLink to="/artist/wallet" label="Credit Wallet" className="!mb-0" />
      <div><h1 className="text-3xl font-heading font-extrabold text-slate-900">Billing details</h1>
        <p className="text-sm text-slate-500">Used on your invoices. Changes apply to future invoices only — invoices already issued keep the details they were issued with.</p></div>
      {editing !== null && <div className="card p-6"><BillingForm initial={editing.id ? editing : undefined} onCancel={() => setEditing(null)} onSaved={() => { setEditing(null); load(); toast.success("Saved"); }} /></div>}
      {rows.map(a => (
        <div key={a.id} className="card p-5 flex justify-between gap-4 items-start" data-testid={`billing-address-${a.id}`}>
          <AddressSummary a={a} />
          <div className="flex gap-3 text-sm"><button onClick={() => setEditing(a)} className="text-pink-600 underline" data-testid={`billing-edit-${a.id}`}>Edit</button><button onClick={() => remove(a.id)} className="text-slate-500 underline" data-testid={`billing-remove-${a.id}`}>Remove</button></div>
        </div>
      ))}
      {rows.length === 0 && editing === null && <p className="text-sm text-slate-400">No billing details saved yet. You'll be asked for them at your first purchase.</p>}
      {editing === null && <button onClick={() => setEditing({})} className="btn-outline" data-testid="billing-add">Add billing address</button>}
    </div>
  );
}
