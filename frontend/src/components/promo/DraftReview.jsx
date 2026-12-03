import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { FileEdit, AlertTriangle } from "lucide-react";
import api, { formatErr } from "@/lib/api";

export const NO_DRAFT_TEXT = "Without draft review, creators post directly. You will not see the content before it goes live and it cannot be changed afterwards.";

export function bandFor(bands, n) {
  if (!bands || n < 1) return null;
  const b = bands.find(x => n >= x.min && (x.max == null || n <= x.max));
  return b ? { credits: b.credits, creators: n } : null;
}

export const drLabel = (q) => `Draft review — ${q.creators} creator${q.creators === 1 ? "" : "s"} — ${q.credits} credits`;

export function DraftPriceMoved({ from, q, onOk }) {
  return (
    <div className="rounded-xl border-2 border-amber-300 bg-amber-50 p-4 text-sm text-amber-900" data-testid="draft-price-moved">
      <b>Draft review price changed.</b> Your campaign now has {q.creators} creators, so draft review moves from <b>{from}</b> to <b>{q.credits} credits</b>.
      <div className="mt-2"><button onClick={onOk} className="btn-primary text-xs" data-testid="draft-price-ok">OK, use {q.credits} credits</button></div>
    </div>
  );
}

export function DraftReviewOption({ q, checked, onChange }) {
  return (
    <label className="flex items-start gap-3 p-4 rounded-xl border border-slate-200 cursor-pointer hover:border-pink-300" data-testid="addon-draft">
      <input type="checkbox" checked={checked} onChange={e => onChange(e.target.checked)} className="mt-1" data-testid="addon-draft-checkbox" />
      <div className="flex-1">
        <div className="flex items-center gap-2 flex-wrap"><FileEdit className="w-4 h-4 text-pink-600" /><b className="font-heading">Draft review</b></div>
        <div className="text-xs text-slate-500">Every creator sends you a draft to approve or send back with changes before they post. One price for the whole campaign.</div>
        <div className="text-sm font-semibold text-slate-800 mt-1" data-testid="addon-draft-line">{drLabel(q)}</div>
      </div>
    </label>
  );
}

export function NoDraftAck({ checked, onChange }) {
  return (
    <div className="rounded-xl border-2 border-rose-300 bg-rose-50 p-4" data-testid="no-draft-warning">
      <div className="flex items-start gap-2 text-sm font-semibold text-rose-900"><AlertTriangle className="w-5 h-5 shrink-0" />{NO_DRAFT_TEXT}</div>
      <label className="flex items-center gap-2 mt-3 text-sm text-rose-900 font-semibold">
        <input type="checkbox" checked={checked} onChange={e => onChange(e.target.checked)} data-testid="no-draft-ack" />
        I understand. Creators will post without my review.
      </label>
    </div>
  );
}

const fmt = (iso) => iso ? new Date(iso).toLocaleString() : "";

export function DraftReviewPanel({ cid, onChange }) {
  const [s, setS] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = () => api.get(`/artist/campaigns/${cid}/draft-review`).then(r => setS(r.data)).catch(() => setS(null));
  useEffect(() => { load(); }, [cid]); // eslint-disable-line
  if (!s) return null;
  const buy = async () => {
    setBusy(true);
    try { await api.post(`/artist/campaigns/${cid}/draft-review`, { expected_credits: s.quote.credits }); toast.success("Draft review added. Creators who have not posted will send you a draft first."); load(); onChange?.(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); load(); }
    finally { setBusy(false); }
  };
  return (
    <div className="card p-5 mb-6 max-w-3xl" data-testid="draft-review-panel">
      <div className="flex items-center gap-2 mb-1"><FileEdit className="w-4 h-4 text-pink-600" /><b className="font-heading">Draft review</b>
        <span className={`text-xs font-bold px-2 py-0.5 rounded-full ${s.active ? "bg-emerald-100 text-emerald-700" : "bg-slate-100 text-slate-600"}`} data-testid="draft-review-state">{s.active ? "On" : "Off"}</span></div>
      {s.active && s.included_free && <div className="text-sm text-slate-600">Included with this campaign at no charge. Creators send you a draft before posting.</div>}
      {s.active && s.purchase && <div className="text-sm text-slate-600" data-testid="draft-review-bought">Bought {fmt(s.purchase.bought_at)} — {s.purchase.creators} creators — {s.purchase.credits} credits.{s.purchase.refunded_at ? " Refunded: every creator dropped out." : ""}</div>}
      {!s.active && (
        <div className="space-y-2">
          <div className="text-sm text-slate-600">Creators post directly. {s.no_draft_ack?.at && <span data-testid="draft-review-ack">You confirmed this on {fmt(s.no_draft_ack.at)}.</span>}</div>
          {s.can_buy && (
            <div className="rounded-xl border border-pink-200 bg-pink-50/50 p-3 text-sm" data-testid="draft-review-buy-box">
              <div className="font-semibold" data-testid="draft-review-buy-line">{drLabel(s.quote)}</div>
              <div className="text-xs text-slate-500 mb-2">Covers the {s.awaiting} creator{s.awaiting === 1 ? "" : "s"} who have not posted yet. Creators who already posted are not affected.</div>
              {s.short > 0
                ? <div className="text-sm text-red-600 font-semibold" data-testid="draft-review-short">You need {s.short} more credits. <Link to="/artist/wallet?buy=1" className="underline" data-testid="draft-review-topup">Top up</Link></div>
                : <button onClick={buy} disabled={busy} className="btn-primary text-xs disabled:opacity-40" data-testid="draft-review-buy-btn">Add draft review for {s.quote.credits} credits</button>}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
