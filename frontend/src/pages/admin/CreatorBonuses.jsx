import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { fmtDate } from "@/lib/money";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CreatorsTab } from "@/pages/admin/creator-wallet/CreatorsTab";
import { SettingsTab } from "@/pages/admin/creator-wallet/SettingsTab";

const LABEL = { credited: "Credited", pending_review: "Pending review", blocked: "Blocked", revoked: "Revoked" };

function WelcomeTab() {
  const [rows, setRows] = useState(null);
  const load = useCallback(() => { api.get("/admin/creator-bonuses").then(r => setRows(r.data)); }, []);
  useEffect(() => { load(); }, [load]);
  const act = async (b, action) => {
    let note = "";
    if (action === "revoke") { note = window.prompt("Reason for revoking (the creator will see it)") || ""; if (!note.trim()) return; }
    try { await api.post(`/admin/creator-bonuses/${b.id}/${action}`, { note }); toast.success("Updated"); load(); } catch (e) { toast.error(formatErr(e.response?.data?.detail) || "Failed"); }
  };
  return (
    <div className="card p-5 overflow-x-auto" data-testid="welcome-tab">
      <table className="w-full text-sm" data-testid="welcome-table">
        <thead><tr className="text-left text-xs uppercase tracking-wider text-slate-500 border-b border-[#EDEDF0]"><th className="px-3 py-2">Creator</th><th className="px-3 py-2">Date</th><th className="px-3 py-2">Amount (₹)</th><th className="px-3 py-2">Status</th><th className="px-3 py-2">Actions</th></tr></thead>
        <tbody>{rows?.map(b => (
          <tr key={b.id} className="border-b border-[#EDEDF0] last:border-0" data-testid={`welcome-row-${b.id}`}>
            <td className="px-3 py-2"><div className="font-semibold">{b.name}</div><div className="text-xs text-slate-500">{b.email} · {b.phone}</div></td>
            <td className="px-3 py-2">{fmtDate(b.created_at)}</td><td className="px-3 py-2">{b.amount_inr}</td>
            <td className="px-3 py-2"><span className="px-2 py-0.5 rounded-full text-xs font-bold bg-slate-100" data-testid={`welcome-status-${b.id}`}>{LABEL[b.status] || b.status}</span>{b.flags?.length > 0 && <div className="text-xs text-amber-700 mt-1">{b.flags.join(", ")}</div>}{b.revoke_note && <div className="text-xs text-slate-500 mt-1">{b.revoke_note}</div>}</td>
            <td className="px-3 py-2 space-x-3 text-xs font-bold whitespace-nowrap">
              {b.status === "pending_review" && <button type="button" onClick={() => act(b, "approve")} className="text-emerald-700 hover:underline" data-testid={`welcome-approve-${b.id}`}>Approve</button>}
              {["credited", "pending_review"].includes(b.status) && <button type="button" onClick={() => act(b, "revoke")} className="text-red-600 hover:underline" data-testid={`welcome-revoke-${b.id}`}>Revoke</button>}
            </td>
          </tr>
        ))}</tbody>
      </table>
      {rows && !rows.length && <p className="text-center text-sm text-slate-500 py-6">No welcome bonuses yet.</p>}
    </div>
  );
}

export default function AdminCreatorBonuses() {
  const [s, setS] = useState(null);
  useEffect(() => { api.get("/admin/creator-bonus/settings").then(r => setS(r.data)); }, []);
  return (
    <div className="space-y-6" data-testid="admin-creator-bonuses">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Creator Bonuses</h1>
      {s && (
        <Tabs defaultValue="creators">
          <TabsList><TabsTrigger value="creators" data-testid="tab-creators">Creators</TabsTrigger><TabsTrigger value="welcome" data-testid="tab-welcome">Welcome bonuses</TabsTrigger><TabsTrigger value="settings" data-testid="tab-settings">Rules &amp; settings</TabsTrigger></TabsList>
          <TabsContent value="creators"><CreatorsTab rules={s.rule_list} /></TabsContent>
          <TabsContent value="welcome"><WelcomeTab /></TabsContent>
          <TabsContent value="settings"><SettingsTab initial={s} onSaved={setS} /></TabsContent>
        </Tabs>
      )}
    </div>
  );
}
