import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const sign = (n) => (n > 0 ? `+${n}` : `${n}`);

function Line({ label, value, testid, strong }) {
  return <div className={`flex justify-between py-1.5 ${strong ? "font-bold border-t border-slate-200 mt-1 pt-2" : ""}`} data-testid={testid}><span className="text-slate-600">{label}</span><span className="font-mono">{value}</span></div>;
}

export function ReplaceConfirm({ cid, slot, inf, onClose }) {
  const [q, setQ] = useState(null);
  const [busy, setBusy] = useState(false);
  const nav = useNavigate();
  const url = `/artist/campaigns/${cid}/assignments/${slot}`;
  useEffect(() => {
    api.post(`${url}/replace-quote`, { influencer_id: inf.id }).then(r => setQ(r.data)).catch(e => { toast.error(formatErr(e.response?.data?.detail)); onClose(); });
  }, [inf.id]); // eslint-disable-line
  const confirm = async () => {
    setBusy(true);
    try { await api.post(`${url}/replace`, { influencer_id: inf.id, expected_total: q.total_charge }); toast.success(`${inf.name} added to your campaign`); nav(`/artist/campaigns/${cid}`); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); api.post(`${url}/replace-quote`, { influencer_id: inf.id }).then(r => setQ(r.data)).catch(() => {}); }
    finally { setBusy(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid="replace-confirm">
        <DialogHeader><DialogTitle>Replace with {inf.name}?</DialogTitle></DialogHeader>
        {!q ? <div className="text-sm text-slate-400">Working out the cost…</div> : (
          <div className="text-sm">
            <Line label="Refunded to your wallet" value={`${q.refunded} credits`} testid="rc-refunded" />
            <Line label="Replacement creator" value={`${q.replacement} credits`} testid="rc-replacement" />
            <Line label="Difference" value={`${sign(q.difference)} credits`} testid="rc-difference" />
            {q.draft_review && <Line label={`Draft review: ${q.draft_review.creators} creators moves it from ${q.draft_review.from} to ${q.draft_review.to}`} value={`+${q.draft_review.extra} credits`} testid="rc-draft-review" />}
            <Line label="Charged now" value={`${q.total_charge} credits`} testid="rc-total" strong />
            <Line label="Your wallet after this" value={q.short > 0 ? "—" : `${q.balance_after} credits`} testid="rc-balance-after" />
            {q.short > 0 ? (
              <div className="mt-3 text-red-600 font-semibold" data-testid="rc-short">You need {q.short} more credits. <Link to="/artist/wallet?buy=1" onClick={() => sessionStorage.setItem("cm_return_to", window.location.pathname + window.location.search)} className="underline" data-testid="rc-topup">Top up</Link></div>
            ) : (
              <div className="flex gap-2 mt-4">
                <button onClick={confirm} disabled={busy} className="btn-primary text-sm disabled:opacity-40" data-testid="rc-confirm">{busy ? "Adding…" : `Confirm — charge ${q.total_charge} credits`}</button>
                <button onClick={onClose} className="btn-outline text-sm" data-testid="rc-cancel">Not now</button>
              </div>
            )}
            <div className="text-xs text-slate-400 mt-3">Nothing is charged until you confirm. If you close this, your refund stays in your wallet and the campaign carries on.</div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
