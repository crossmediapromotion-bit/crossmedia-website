import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { fmtDate } from "@/lib/money";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { photoUrl } from "@/components/creator/ProfilePhotoField";
import { CreatorRecordForm } from "@/pages/admin/creator-network/CreatorRecordForm";
import { ImportCreators, downloadFile } from "@/pages/admin/creator-network/ImportCreators";
import { InviteActions, InviteList, TemplateEditor } from "@/pages/admin/creator-network/Invites";

const STATUSES = [["", "All statuses"], ["added_by_team", "Added by team"], ["invite_sent", "Invite sent"], ["claimed", "Claimed"], ["self_signup", "Self signed-up"]];
const TITLES = { add: "Add creator", edit: "Edit creator", import: "Import creators", invites: "Claim invites", template: "Invite message", single: "Claim invite" };

function Row({ c, checked, onCheck, open }) {
  const canInvite = ["added_by_team", "invite_sent"].includes(c.status);
  return (
    <tr className="border-b border-[#EDEDF0] last:border-0 align-top" data-testid={`net-row-${c.id}`}>
      <td className="px-2 py-2"><input type="checkbox" checked={checked} disabled={!canInvite} onChange={e => onCheck(e.target.checked)} data-testid={`net-check-${c.id}`} /></td>
      <td className="px-2 py-2"><div className="flex items-center gap-2">
        {c.profile_photo ? <img src={photoUrl(c.profile_photo)} alt="" className="w-9 h-9 rounded-full object-cover" /> : <div className="w-9 h-9 rounded-full bg-slate-100 text-[8px] text-slate-400 flex items-center justify-center">No photo</div>}
        <div><div className="font-semibold text-slate-900">{c.name}</div><div className="text-xs text-slate-500">@{(c.instagram || "").replace(/^@/, "")} · {c.phone}</div></div></div></td>
      <td className="px-2 py-2 text-xs">{c.follower_count != null ? Number(c.follower_count).toLocaleString() : c.follower_range}<div className="text-[10px] text-slate-400">entered by hand</div></td>
      <td className="px-2 py-2 text-xs"><span className="px-2 py-0.5 rounded-full font-bold bg-slate-100" data-testid={`net-status-${c.id}`}>{c.status_label}</span>
        {c.email_invite_sent_at && <div className="mt-1 text-slate-500">Email {fmtDate(c.email_invite_sent_at)}</div>}
        {c.whatsapp_invite_sent_at && <div className="text-slate-500">WhatsApp {fmtDate(c.whatsapp_invite_sent_at)}</div>}
        {c.claimed_at && <div className="text-slate-500">Claimed {fmtDate(c.claimed_at)}</div>}
        {!c.directory_visible && <div className="text-amber-700">Hidden — no photo</div>}</td>
      <td className="px-2 py-2 text-xs">{fmtDate(c.details_updated_at)}<div className="text-slate-400">{c.details_updated_by || ""}</div>{c.stale && <div className="text-amber-700 font-bold" data-testid={`net-stale-${c.id}`}>Not updated in 90+ days — check it</div>}</td>
      <td className="px-2 py-2 text-xs font-bold space-x-2 whitespace-nowrap">
        <button type="button" onClick={() => open("edit", c)} className="text-slate-700 hover:underline" data-testid={`net-edit-${c.id}`}>Edit</button>
        {canInvite && <button type="button" onClick={() => open("single", c)} className="text-pink-700 hover:underline" data-testid={`net-invite-${c.id}`}>Send claim invite</button>}
      </td>
    </tr>
  );
}

function SingleInvite({ c, onDone }) {
  const [inv, setInv] = useState(null);
  useEffect(() => { api.get(`/admin/creators/records/${c.id}/invite-message`).then(r => setInv(r.data)).catch(e => toast.error(formatErr(e.response?.data?.detail))); }, [c.id]);
  const email = async () => { try { const { data } = await api.post("/admin/creators/invites", { ids: [c.id] }); toast.success(data[0]?.email_sent ? "Email invite sent" : "No email on file — use WhatsApp"); onDone(); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); } };
  if (!inv) return <p className="text-sm text-slate-400">Loading…</p>;
  return (
    <div className="space-y-3" data-testid="single-invite">
      <pre className="whitespace-pre-wrap text-xs bg-slate-50 border border-[#EDEDF0] rounded-xl p-3" data-testid="single-invite-message">{inv.message}</pre>
      <button type="button" disabled={!inv.email} onClick={email} className="btn-primary disabled:opacity-50" data-testid="single-invite-email">{inv.email ? `Send email to ${inv.email}` : "No email on file"}</button>
      <InviteActions inv={inv} onSent={onDone} />
    </div>
  );
}

export default function CreatorNetwork() {
  const [rows, setRows] = useState(null);
  const [q, setQ] = useState({ status: "", stale: false, q: "" });
  const [sel, setSel] = useState([]);
  const [modal, setModal] = useState(null);
  const [results, setResults] = useState([]);
  const load = useCallback(() => { api.get("/admin/creators/records", { params: q }).then(r => setRows(r.data)).catch(() => toast.error("Could not load creators")); }, [q]);
  useEffect(() => { load(); }, [load]);
  const open = (type, c) => setModal({ type, c });
  const close = () => setModal(null);
  const done = () => { close(); load(); };
  const bulk = async () => {
    try { const { data } = await api.post("/admin/creators/invites", { ids: sel }); setResults(data); setSel([]); setModal({ type: "invites" }); load(); toast.success(`Emails sent to ${data.filter(x => x.email_sent).length} creators`); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  const btn = "px-4 py-2 rounded-full border border-[#EDEDF0] bg-white text-sm font-semibold hover:border-pink-300 transition-colors";
  return (
    <div className="space-y-6" data-testid="admin-creator-network">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Creators</h1>
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => open("add")} className="btn-primary" data-testid="net-add">Add creator</button>
        <button type="button" onClick={() => open("import")} className={btn} data-testid="net-import">Import creators</button>
        <button type="button" onClick={() => downloadFile("/admin/creators/export.csv", "creators.csv")} className={btn} data-testid="net-export">Export CSV</button>
        <button type="button" onClick={() => open("template")} className={btn} data-testid="net-template">Invite message</button>
        <button type="button" disabled={!sel.length} onClick={bulk} className={`${btn} disabled:opacity-40`} data-testid="net-bulk-invite">Send claim invites ({sel.length})</button>
      </div>
      <div className="card p-5 space-y-4">
        <div className="flex flex-wrap gap-3 items-center">
          <input className="input-field max-w-xs" placeholder="Search name, Instagram, phone" value={q.q} onChange={e => setQ({ ...q, q: e.target.value })} data-testid="net-search" />
          <select className="input-field w-auto" value={q.status} onChange={e => setQ({ ...q, status: e.target.value })} data-testid="net-filter-status">{STATUSES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
          <label className="flex items-center gap-2 text-sm font-semibold cursor-pointer"><input type="checkbox" checked={q.stale} onChange={e => setQ({ ...q, stale: e.target.checked })} data-testid="net-filter-stale" />Not updated in 90 days</label>
        </div>
        <div className="overflow-x-auto"><table className="w-full text-sm" data-testid="net-table">
          <thead><tr className="text-left text-xs uppercase tracking-wider text-slate-500 border-b border-[#EDEDF0]"><th className="px-2 py-2" /><th className="px-2 py-2">Creator</th><th className="px-2 py-2">Followers</th><th className="px-2 py-2">Status</th><th className="px-2 py-2">Details updated</th><th className="px-2 py-2">Actions</th></tr></thead>
          <tbody>{rows?.map(c => <Row key={c.id} c={c} checked={sel.includes(c.id)} onCheck={v => setSel(s => (v ? [...s, c.id] : s.filter(x => x !== c.id)))} open={open} />)}</tbody>
        </table>{rows && !rows.length && <p className="text-center text-sm text-slate-500 py-6" data-testid="net-empty">No creators match.</p>}</div>
      </div>
      <Dialog open={!!modal} onOpenChange={o => { if (!o) close(); }}>
        <DialogContent className={`bg-white ${modal?.type === "import" ? "max-w-3xl" : "max-w-xl"} max-h-[90vh] overflow-y-auto`}>
          <DialogHeader><DialogTitle>{TITLES[modal?.type]}{modal?.c ? ` — ${modal.c.name}` : ""}</DialogTitle></DialogHeader>
          {modal?.type === "add" && <CreatorRecordForm onSaved={done} />}
          {modal?.type === "edit" && <CreatorRecordForm record={modal.c} onSaved={done} />}
          {modal?.type === "import" && <ImportCreators onDone={done} />}
          {modal?.type === "invites" && <InviteList results={results} onSent={load} />}
          {modal?.type === "template" && <TemplateEditor onSaved={close} />}
          {modal?.type === "single" && <SingleInvite c={modal.c} onDone={load} />}
        </DialogContent>
      </Dialog>
    </div>
  );
}
