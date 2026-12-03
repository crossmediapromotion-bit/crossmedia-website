import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { PhoneDisplay } from "@/components/phone/PhoneInput";
import { countryName } from "@/lib/countries";
import { act, fmtD } from "./RecordParts";

const TITLE = { artist: "Artists", business: "Businesses" };

function SetType({ id, reload }) {
  return (
    <select className="input-field !py-1 !text-xs !w-36" defaultValue="" onClick={e => e.stopPropagation()}
      onChange={e => e.target.value && act(() => api.post(`/admin/people/accounts/${id}/type`, { type: e.target.value }), "Type saved", reload)} data-testid={`set-type-${id}`}>
      <option value="">Give a type…</option><option value="artist">Artist</option><option value="business">Business</option><option value="creator">Creator</option>
    </select>
  );
}

export default function Accounts({ kind }) {
  const nav = useNavigate();
  const [sp, setSp] = useSearchParams();
  const view = sp.get("f") || kind;
  const [data, setData] = useState(null);
  const [q, setQ] = useState("");
  const load = () => api.get("/admin/people/accounts", { params: { kind: view } }).then(r => setData(r.data)).catch(e => toast.error(formatErr(e.response?.data?.detail)));
  useEffect(() => { load(); }, [view]); // eslint-disable-line
  const rows = useMemo(() => (data?.rows || []).filter(u => (view !== "phone" || u.phone_needs_update) && (!q || `${u.name} ${u.email} ${u.phone} ${u.company_name || ""}`.toLowerCase().includes(q.toLowerCase()))), [data, q, view]);
  const c = data?.counts || {};
  const chips = [[kind, TITLE[kind]], ["unclassified", "Unclassified"]];
  return (
    <div className="p-4 md:p-8" data-testid={`accounts-${kind}`}>
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">{TITLE[kind]}</h1>
      <p className="text-xs text-slate-500 mt-1 mb-4" data-testid="accounts-total-check">Every account sits in one list: Artists {c.artist || 0} · Businesses {c.business || 0} · Creators {c.creator || 0} · Admins {c.admin || 0} · Unclassified {c.unclassified || 0} = <b>{c.total || 0} accounts</b></p>
      <div className="flex gap-2 flex-wrap mb-3">
        {chips.map(([k, l]) => <button key={k} onClick={() => setSp(k === kind ? {} : { f: k })} className={`chip ${view === k ? "active" : ""}`} data-testid={`accounts-chip-${k}`}>{l} <b className="ml-1">{c[k] || 0}</b></button>)}
        <button onClick={() => nav("/admin/creators?tab=phone")} className="chip" data-testid="accounts-chip-phone">Phone needs fixing (batch)</button>
      </div>
      <input className="input-field mb-3 max-w-sm" placeholder="Filter by name, email, phone" value={q} onChange={e => setQ(e.target.value)} data-testid="accounts-filter-input" />
      <div className="card overflow-x-auto">
        <table className="w-full text-sm min-w-[720px]">
          <thead><tr className="text-left bg-slate-50 text-slate-500 text-xs"><th className="px-4 py-3">Name</th><th>Email</th><th>Phone</th><th>Country</th><th>Joined</th><th></th></tr></thead>
          <tbody>{rows.map(u => (
            <tr key={u.id} onClick={() => nav(`/admin/people/account/${u.id}`)} className="border-t border-slate-100 hover:bg-slate-50 cursor-pointer" data-testid={`account-row-${u.id}`}>
              <td className="px-4 py-3 font-semibold">{u.name}{u.company_name ? <div className="text-xs text-slate-500 font-normal">{u.company_name}</div> : null}</td>
              <td className="text-xs">{u.email}</td><td className="text-xs"><PhoneDisplay value={u.phone} link={false} /></td>
              <td className="text-xs">{countryName(u.country) || "—"}</td><td className="text-xs text-slate-400">{fmtD(u.created_at)}</td>
              <td>{u.kind === "unclassified" && <SetType id={u.id} reload={load} />}</td>
            </tr>))}</tbody>
        </table>
        {data && !rows.length && <div className="p-6 text-sm text-slate-500">No accounts here.</div>}
      </div>
    </div>
  );
}
