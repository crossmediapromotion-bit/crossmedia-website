import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import api, { formatErr } from "@/lib/api";
import { fmtMoney } from "@/lib/money";
import { PayoutDetailsForm, PayoutSummary } from "@/components/creator/PayoutDetailsForm";

export function WithdrawDialog({ wallet, w, onClose, onDone }) {
  const [details, setDetails] = useState(null);
  const [step, setStep] = useState("loading");
  const [amount, setAmount] = useState("");
  const [busy, setBusy] = useState(false);
  const [needTerms, setNeedTerms] = useState(false);
  const [agree, setAgree] = useState(false);
  useEffect(() => { if (wallet) { api.get("/creator/withdrawals/terms-needed").then(r => setNeedTerms(r.data.needed)); } }, [wallet]);
  const bal = wallet ? w[wallet].balance : 0;
  useEffect(() => {
    if (!wallet) { return; }
    setAmount(String(Math.floor(bal * 100) / 100));
    api.get("/creator/payout-details").then(r => { setDetails(r.data); setStep(r.data.complete ? "amount" : "details"); });
  }, [wallet, bal]);
  const n = Number(amount);
  const amountErr = !n ? "Enter an amount" : n > bal + 1e-6 ? "Can't be more than your balance" : n < w.min_withdraw - 1e-6 ? `Minimum is ${fmtMoney(w.min_withdraw, w.currency)}` : "";
  const locked = details?.locked_until && new Date(details.locked_until) > new Date();
  const submit = async () => {
    setBusy(true);
    try { await api.post("/creator/withdrawals", { wallet, amount: n, accept_terms: agree }); setStep("done"); onDone(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail) || "Could not submit"); } finally { setBusy(false); }
  };
  return (
    <Dialog open={!!wallet} onOpenChange={o => { if (!o) onClose(); }}>
      <DialogContent className="bg-white max-w-lg max-h-[90vh] overflow-y-auto" data-testid="withdraw-dialog">
        <DialogHeader><DialogTitle>Withdraw from {wallet === "bonus" ? "Bonus" : "Earnings"}</DialogTitle></DialogHeader>
        {step === "details" && <><p className="text-sm text-slate-600">Add your payout details first. We'll save them for next time.</p>
          <PayoutDetailsForm existing={details} onSaved={d => { setDetails(d); setStep("amount"); }} /></>}
        {step === "amount" && (
          <div className="space-y-3">
            <div className="text-sm text-slate-600">Available: <b>{fmtMoney(bal, w.currency)}</b></div>
            <input type="number" step="0.01" className="input-field" value={amount} onChange={e => setAmount(e.target.value)} data-testid="withdraw-amount" />
            {amountErr && <p className="text-xs text-red-600" data-testid="withdraw-amount-error">{amountErr}</p>}
            <button type="button" disabled={!!amountErr} onClick={() => setStep("confirm")} className="btn-primary w-full justify-center disabled:opacity-50" data-testid="withdraw-next">Review</button>
          </div>
        )}
        {step === "confirm" && (
          <div className="space-y-3">
            <div className="text-sm">You're withdrawing <b data-testid="withdraw-confirm-amount">{fmtMoney(n, w.currency)}</b> to:</div>
            <PayoutSummary d={details} />
            <button type="button" onClick={() => setStep("details")} className="text-xs font-bold text-pink-700 hover:underline" data-testid="withdraw-edit-details">Edit payout details</button>
            {locked && <p className="text-xs text-amber-700" data-testid="withdraw-locked">Your payout details changed recently, so withdrawals are paused until {new Date(details.locked_until).toLocaleString()}.</p>}
            {needTerms && <label className="flex items-start gap-2 text-sm cursor-pointer" data-testid="withdraw-terms"><input type="checkbox" className="mt-1" checked={agree} onChange={e => setAgree(e.target.checked)} data-testid="withdraw-terms-checkbox" /><span>I confirm these payout details are mine and I accept the <a href="/creator-terms" target="_blank" rel="noopener noreferrer" className="text-pink-600 underline">Creator Agreement</a> <span className="text-pink-600">*</span></span></label>}
            <button type="button" disabled={busy || locked || (needTerms && !agree)} onClick={submit} className="btn-primary w-full justify-center disabled:opacity-50" data-testid="withdraw-submit">{busy ? "Submitting…" : "Submit request"}</button>
          </div>
        )}
        {step === "done" && <div data-testid="withdraw-done">
          <p className="text-sm text-slate-700">Request received. Our team reviews payouts and money usually reaches your account within 24 to 48 hours.</p>
          <p className="mt-1 text-xs leading-snug text-[#9CA3AF]" data-testid="withdraw-delay-note">Occasional delays are possible if a bank or payment system is down.<br />We'll keep you posted.</p>
        </div>}
        {step === "loading" && <p className="text-sm text-slate-400">Loading…</p>}
      </DialogContent>
    </Dialog>
  );
}
