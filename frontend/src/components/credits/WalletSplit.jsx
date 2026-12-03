import { useEffect, useState } from "react";
import api from "@/lib/api";

const n = (x) => (x || 0).toLocaleString("en-IN");

export function WalletSplit({ influencerIds, pageIds, rush, draft = false, onChange, channelPicks = {} }) {
  const [s, setS] = useState(null);
  const key = `${influencerIds.join(",")}|${pageIds.join(",")}|${rush}|${draft}|${JSON.stringify(channelPicks)}`;
  useEffect(() => {
    api.post("/wallet/split-preview", { influencer_ids: influencerIds, page_package_ids: pageIds, rush, draft, channel_picks: channelPicks }).then(r => { setS(r.data); onChange?.(r.data); }).catch(() => {});
  }, [key]); // eslint-disable-line
  if (!s) return null;
  const restrictedRef = 0;
  const flexPurchased = s.purchased - s.restricted;
  return (
    <div className="mt-3 rounded-xl border border-[#EDEDF0] p-3 text-xs space-y-1.5" data-testid="wallet-split">
      <div className="font-bold text-slate-700 uppercase tracking-wide text-[10px]">How this will be paid</div>
      {s.restricted > 0 && (
        <div className="flex justify-between" data-testid="split-restricted"><span className="text-slate-600">{s.restricted_label || "Influencer Marketing"} — {n(s.restricted)} credits</span><span className="font-mono">{n(s.restricted)} purchased{restrictedRef ? "" : ""}</span></div>
      )}
      {s.flexible > 0 && (
        <div className="flex justify-between" data-testid="split-flexible"><span className="text-slate-600">Other items — {n(s.flexible)} credits</span><span className="font-mono">{n(s.referral)} referral + {n(flexPurchased)} purchased</span></div>
      )}
      <div className="flex justify-between pt-1.5 border-t border-slate-100 font-bold" data-testid="split-totals"><span>From referral credits / purchased credits</span><span className="font-mono">{n(s.referral)} / {n(s.purchased)}</span></div>
      <div className="text-slate-400" data-testid="split-balance">Wallet: {n(s.balance.purchased)} credits · {n(s.balance.referral)} referral credits</div>
      {s.restricted > 0 && <div className="text-slate-500" data-testid="split-block-note">{s.block_message}</div>}
      {!s.ok && <div className="text-red-600 font-semibold" data-testid="split-short">You need {n(s.short)} more {s.restricted > 0 ? "purchased " : ""}credits.</div>}
    </div>
  );
}
