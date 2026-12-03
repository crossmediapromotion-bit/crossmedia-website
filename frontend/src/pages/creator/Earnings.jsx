import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { fmtMoney, fmtDate } from "@/lib/money";
import { WalletCards } from "@/components/creator/WalletCards";
import { WithdrawDialog } from "@/components/creator/WithdrawDialog";
import { PayoutDetailsForm, PayoutSummary } from "@/components/creator/PayoutDetailsForm";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { usePromoSummary, OutstandingAdvance, AdvancesPanel } from "@/components/creator/PromoMoney";

const TH = "px-3 py-2 text-left text-xs uppercase tracking-wider text-slate-500";

function History({ title, rows, testid, empty }) {
  return (
    <div id={testid} className="rounded-2xl border border-[#EDEDF0] bg-white p-5 scroll-mt-4" data-testid={testid}>
      <h2 className="font-heading font-bold text-slate-900 mb-3 text-base md:text-lg">{title}</h2>
      {rows.length === 0 ? <p className="text-sm text-slate-500" data-testid={`${testid}-empty`}>{empty}</p> : (
        <div className="overflow-x-auto"><table className="w-full text-sm">
          <thead><tr className="border-b border-[#EDEDF0]"><th className={TH}>Date</th><th className={TH}>Campaign</th><th className={TH}>Reason</th><th className={TH}>Amount</th><th className={TH}>By</th></tr></thead>
          <tbody>{rows.map(r => (
            <tr key={r.id} className="border-b border-[#EDEDF0] last:border-0" data-testid={`${testid}-row-${r.id}`}>
              <td className="px-3 py-2 whitespace-nowrap text-slate-600">{fmtDate(r.earned_on || r.created_at)}</td><td className="px-3 py-2">{r.campaign_label || "—"}</td>
              <td className="px-3 py-2">{r.source === "adjustment" && <span className="mr-2 text-[10px] font-bold uppercase tracking-wide px-2 py-0.5 rounded-full bg-amber-100 text-amber-800" data-testid={`${testid}-adjustment-${r.id}`}>Adjustment</span>}{r.reason}{r.note && r.note !== r.reason ? <div className="text-xs text-slate-500">{r.note}</div> : null}</td>
              <td className={`px-3 py-2 font-semibold whitespace-nowrap ${r.amount_local < 0 ? "text-red-600" : "text-emerald-700"}`}>{r.amount_local < 0 ? "−" : "+"}{fmtMoney(Math.abs(r.amount_local), r.currency)}</td>
              <td className="px-3 py-2 text-slate-500">{r.source === "auto" ? "Automatic" : r.by_name || "Cross Media"}</td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
    </div>
  );
}

function Requests({ rows, reload }) {
  if (!rows.length) return null;
  const cancel = async (id) => { try { await api.post(`/creator/withdrawals/${id}/cancel`); toast.success("Request cancelled"); reload(); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); } };
  return (
    <div id="withdraw-requests" className="rounded-2xl border border-[#EDEDF0] bg-white p-5 scroll-mt-4" data-testid="withdraw-requests">
      <h2 className="font-heading font-bold text-slate-900 mb-3 text-base md:text-lg">Withdrawal requests</h2>
      <ul className="space-y-2">{rows.map(r => (
        <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-[#EDEDF0] last:border-0 pb-2" data-testid={`withdraw-request-${r.id}`}>
          <div className="text-sm"><b>{fmtMoney(r.amount_local, r.currency)}</b> from {r.wallet === "bonus" ? "Bonus" : "Earnings"} · {fmtDate(r.created_at)}
            {r.status === "rejected" && <div className="text-xs text-red-600">Reason: {r.reject_reason}</div>}
            {r.status === "paid" && <div className="text-xs text-slate-500">Reference: {r.reference}</div>}</div>
          <div className="flex items-center gap-3"><span className="px-2.5 py-1 rounded-full text-xs font-bold bg-slate-100 text-slate-700" data-testid={`withdraw-status-${r.id}`}>{r.status_label}</span>
            {r.status === "requested" && <button type="button" onClick={() => cancel(r.id)} className="text-xs text-slate-500 hover:underline" data-testid={`withdraw-cancel-${r.id}`}>Cancel</button>}</div>
        </li>
      ))}</ul>
    </div>
  );
}

export default function CreatorWallet() {
  const [w, setW] = useState(null);
  const [reqs, setReqs] = useState([]);
  const [ledger, setLedger] = useState([]);
  const [details, setDetails] = useState(null);
  const [wd, setWd] = useState(null);
  const [edit, setEdit] = useState(false);
  const [ps, loadPs] = usePromoSummary();
  const load = useCallback(() => {
    loadPs();
    api.get("/creator/wallet").then(r => setW(r.data));
    api.get("/creator/withdrawals").then(r => setReqs(r.data));
    api.get("/creator/ledger").then(r => setLedger(r.data));
    api.get("/creator/payout-details").then(r => setDetails(r.data));
  }, [loadPs]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    const id = window.location.hash.slice(1);
    if (!id || !w) return;
    const t = setTimeout(() => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" }), 300);
    return () => clearTimeout(t);
  }, [w]);
  const awards = (k) => ledger.filter(r => r.wallet === k && r.amount_local !== 0);
  return (
    <div className="p-6 md:p-8 space-y-6 max-w-5xl" data-testid="creator-wallet-page">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Wallet</h1>
      <OutstandingAdvance s={ps} />
      <WalletCards w={w} requests={reqs} onWithdraw={setWd} gate={ps?.withdraw} />
      <AdvancesPanel s={ps} reload={loadPs} />
      <div className="rounded-2xl border border-[#EDEDF0] bg-white p-5 space-y-3">
        <div className="flex items-center justify-between"><h2 className="font-heading font-bold text-slate-900 text-base md:text-lg">Payout details</h2>
          <button type="button" onClick={() => setEdit(true)} className="text-xs font-bold text-pink-700 hover:underline" data-testid="payout-edit">{details?.exists ? "Edit" : "Add"}</button></div>
        {details?.exists ? <PayoutSummary d={details} /> : <p className="text-sm text-slate-500">You'll add these the first time you withdraw.</p>}
      </div>
      <Requests rows={reqs} reload={load} />
      <History title="Bonus history" rows={awards("bonus")} testid="bonus-history" empty="No bonus changes yet." />
      <History title="Earnings history" rows={awards("earnings")} testid="earnings-history" empty="No earnings yet." />
      {w && <WithdrawDialog wallet={wd} w={w} onClose={() => setWd(null)} onDone={load} />}
      <Dialog open={edit} onOpenChange={setEdit}>
        <DialogContent className="bg-white max-w-lg max-h-[90vh] overflow-y-auto"><DialogHeader><DialogTitle>Payout details</DialogTitle></DialogHeader>
          {edit && <PayoutDetailsForm existing={details} onSaved={d => { setDetails(d); setEdit(false); }} />}</DialogContent>
      </Dialog>
    </div>
  );
}
