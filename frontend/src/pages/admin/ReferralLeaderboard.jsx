import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Download } from "lucide-react";
import api from "@/lib/api";

const thisMonth = () => new Date().toISOString().slice(0, 7);

export function ReferralLeaderboard() {
  const [month, setMonth] = useState(thisMonth());
  const [rows, setRows] = useState(null);
  const load = useCallback(() => { api.get("/admin/referrals/leaderboard", { params: { month } }).then(r => setRows(r.data)).catch(() => toast.error("Could not load leaderboard")); }, [month]);
  useEffect(() => { load(); }, [load]);
  const exportCsv = async () => {
    try {
      const { data } = await api.get("/admin/referrals/leaderboard.csv", { params: { month }, responseType: "blob" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(data);
      a.download = `referral-leaderboard-${month}.csv`;
      a.click();
      URL.revokeObjectURL(a.href);
    } catch { toast.error("Export failed"); }
  };
  return (
    <div className="card p-5 space-y-4" data-testid="ref-leaderboard">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><h2 className="font-heading font-bold text-slate-900">Top referrers</h2><p className="text-xs text-slate-500">Admin only — never shown to users.</p></div>
        <div className="flex items-end gap-2">
          <label><div className="text-xs font-bold text-slate-600 mb-1">Month</div><input type="month" className="input-field" value={month} onChange={e => e.target.value && setMonth(e.target.value)} data-testid="ref-leaderboard-month" /></label>
          <button type="button" onClick={exportCsv} className="btn-primary inline-flex items-center gap-2" data-testid="ref-leaderboard-export"><Download className="w-4 h-4" />Export CSV</button>
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="ref-leaderboard-table">
          <thead><tr className="text-left text-xs uppercase tracking-wider text-slate-500 border-b border-[#EDEDF0]"><th className="px-3 py-2">#</th><th className="px-3 py-2">Name</th><th className="px-3 py-2">Account type</th><th className="px-3 py-2">Signed up</th><th className="px-3 py-2">Bought</th><th className="px-3 py-2">Credits earned</th></tr></thead>
          <tbody>{rows?.map((r, i) => (
            <tr key={r.referrer_id} className="border-b border-[#EDEDF0] last:border-0" data-testid={`ref-leader-row-${r.referrer_id}`}>
              <td className="px-3 py-2 text-slate-400">{i + 1}</td><td className="px-3 py-2"><div className="font-semibold text-slate-900">{r.name}</div><div className="text-xs text-slate-500">{r.email}</div></td>
              <td className="px-3 py-2 text-slate-600">{r.account_type}</td><td className="px-3 py-2">{r.signed_up}</td><td className="px-3 py-2">{r.bought}</td><td className="px-3 py-2 font-semibold">{r.credits_earned}</td>
            </tr>
          ))}</tbody>
        </table>
        {rows && !rows.length && <p className="text-center text-sm text-slate-500 py-6" data-testid="ref-leaderboard-empty">No referral activity in this month.</p>}
      </div>
    </div>
  );
}
