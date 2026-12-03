import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { fmtDate, fmtDateTime } from "@/lib/dates";

const err = (e) => toast.error(formatErr(e.response?.data?.detail));

function Sections({ a, d, onDone }) {
  const [sel, setSel] = useState(a.access.edit);
  const dirty = sel.join() !== a.access.edit.join();
  const save = () => api.put(`/admin/team/${a.id}/access`, { sections: sel }).then(() => { toast.success("Access updated"); onDone(); }).catch(err);
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 mt-2" data-testid={`team-sections-${a.email}`}>
      {d.sections.map(([k, l]) => (
        <label key={k} className="text-sm flex items-center gap-1.5 text-slate-700">
          <input type="checkbox" checked={sel.includes(k)} onChange={e => setSel(e.target.checked ? [...sel, k] : sel.filter(x => x !== k))} data-testid={`team-sec-${a.email}-${k}`} />{l}
        </label>
      ))}
      {dirty && <button onClick={save} className="btn-primary text-xs" data-testid={`team-sec-save-${a.email}`}>Save access</button>}
    </div>
  );
}

function Member({ a, d, onDone }) {
  const owner = a.admin_role === "owner";
  const act = (path, msg) => api.post(`/admin/team/${a.id}/${path}`).then(() => { toast.success(msg); onDone(); }).catch(err);
  const role = (v) => api.put(`/admin/team/${a.id}/access`, { admin_role: v }).then(() => { toast.success("Role changed — sections reset to that role"); onDone(); }).catch(err);
  return (
    <div className={`card p-4 ${a.suspended_at ? "opacity-70" : ""}`} data-testid={`team-admin-${a.email}`}>
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex-1 min-w-[220px]"><div className="font-heading font-bold text-slate-900">{a.name}</div><div className="text-sm text-slate-500">{a.email}</div></div>
        {owner ? <span className="text-sm font-bold px-3 py-1 rounded-full cm-gradient text-white">Owner</span>
          : <select value={a.admin_role} onChange={e => role(e.target.value)} className="input-field text-sm w-auto" data-testid={`team-role-${a.email}`}>
            {["manager", "team_member", "finance"].map(r => <option key={r} value={r}>{d.roles[r]}</option>)}</select>}
        <div className="text-sm text-slate-600 w-44" data-testid={`team-last-login-${a.email}`}>Last signed in<br /><b className="text-slate-900">{a.last_login_at ? fmtDateTime(a.last_login_at) : "never"}</b></div>
        <div className="text-sm text-slate-600 w-32" data-testid={`team-actions-${a.email}`}>This month<br /><b className="text-slate-900">{a.actions_this_month} action{a.actions_this_month === 1 ? "" : "s"}</b></div>
        {!owner && (a.suspended_at
          ? <button onClick={() => act("reactivate", "Reactivated")} className="btn-outline text-xs" data-testid={`team-reactivate-${a.email}`}>Reactivate</button>
          : <button onClick={() => window.confirm(`Suspend ${a.name}? They are signed out at once and cannot sign in. Everything they did stays on the record.`) && act("suspend", "Suspended and signed out")} className="text-xs font-bold text-red-600 border border-red-200 rounded-full px-3 py-1.5 hover:bg-red-50" data-testid={`team-suspend-${a.email}`}>Suspend</button>)}
      </div>
      {a.suspended_at && <div className="text-sm text-red-700 font-semibold mt-2" data-testid={`team-suspended-${a.email}`}>Suspended {fmtDate(a.suspended_at)}{a.suspended_by ? ` by ${a.suspended_by}` : ""}</div>}
      {!owner && <Sections key={a.access.edit.join()} a={a} d={d} onDone={onDone} />}
    </div>
  );
}

function Invite({ onDone }) {
  const [f, setF] = useState({ email: "", name: "", admin_role: "team_member" });
  const [busy, setBusy] = useState(false);
  const go = async (e) => {
    e.preventDefault(); setBusy(true);
    try { const { data } = await api.post("/admin/team/invite", { ...f, origin_url: window.location.origin }); toast.success(data.email_sent ? "Invite sent — the link works for 48 hours" : "Invite created, but the email could not be sent"); setF({ email: "", name: "", admin_role: "team_member" }); onDone(); }
    catch (e2) { err(e2); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={go} className="card p-5 grid sm:grid-cols-4 gap-3 items-end" data-testid="team-invite-form">
      <label className="text-sm"><span className="block text-sm text-slate-500 mb-1">Name</span><input className="input-field" value={f.name} onChange={e => setF({ ...f, name: e.target.value })} data-testid="team-invite-name" /></label>
      <label className="text-sm"><span className="block text-sm text-slate-500 mb-1">Email</span><input className="input-field" value={f.email} onChange={e => setF({ ...f, email: e.target.value })} data-testid="team-invite-email" /></label>
      <label className="text-sm"><span className="block text-sm text-slate-500 mb-1">Role</span>
        <select className="input-field" value={f.admin_role} onChange={e => setF({ ...f, admin_role: e.target.value })} data-testid="team-invite-role"><option value="manager">Manager</option><option value="team_member">Team Member</option><option value="finance">Finance</option></select></label>
      <button disabled={busy || !f.email || !f.name} className="btn-primary justify-center disabled:opacity-50" data-testid="team-invite-submit">Send invite</button>
      <p className="sm:col-span-4 text-sm text-slate-500">One account per person — never a shared login. The link expires in 48 hours and they set their own password.</p>
    </form>
  );
}

export default function AdminTeam() {
  const [d, setD] = useState(null);
  const load = () => api.get("/admin/team").then(r => setD(r.data)).catch(err);
  useEffect(() => { load(); }, []);
  return (
    <div className="p-8 space-y-6 max-w-6xl" data-testid="admin-team-page">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Admin Team</h1>
      <Invite onDone={load} />
      {d && <div className="space-y-3">
        {d.admins.map(a => <Member key={a.id} a={a} d={d} onDone={load} />)}
        {d.invites.map(i => <div key={i.id} className="card p-4 text-sm flex flex-wrap gap-3" data-testid={`team-invite-${i.email}`}><b>{i.name || i.email}</b><span className="text-slate-500">{i.email}</span><span>{d.roles[i.admin_role] || i.admin_role}</span><span className={i.expired ? "text-red-700" : "text-amber-700"}>{i.expired ? `Invite expired ${fmtDateTime(i.expires_at)} — send a new one` : `Invite pending · expires ${fmtDateTime(i.expires_at)}`}</span></div>)}
      </div>}
      {d && <div className="card p-5" data-testid="team-exports">
        <div className="font-heading font-bold text-slate-900 mb-2">Bulk exports</div>
        {!d.exports.length && <div className="text-sm text-slate-400">No exports yet.</div>}
        {d.exports.map(x => <div key={x.id} className="text-sm py-1.5 border-b border-slate-100 last:border-0">{x.by_name} exported <b>{x.records} record{x.records === 1 ? "" : "s"}</b> · {x.what || x.path} · {fmtDateTime(x.at)}</div>)}
      </div>}
    </div>
  );
}
