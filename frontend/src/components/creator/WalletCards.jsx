import { fmtMoney, fmtDate } from "@/lib/money";
import { BonusPanel } from "./BonusPanel";

const FIG = "font-heading font-extrabold bg-gradient-to-r from-pink-600 to-orange-500 bg-clip-text text-transparent";
const BTN = "w-full justify-center inline-flex items-center px-5 py-2.5 rounded-full text-white text-sm font-bold bg-gradient-to-r from-pink-600 to-orange-500 hover:opacity-90 transition-opacity disabled:opacity-40 disabled:cursor-not-allowed";

function Card({ kind, title, sub, data, cur, line, canWithdraw, onWithdraw, openReq }) {
  return (
    <div className="rounded-2xl border border-[#EDEDF0] bg-white p-6 flex flex-col" data-testid={`wallet-card-${kind}`}>
      <div className="text-xs font-bold uppercase tracking-wider text-slate-500">{title}</div>
      <p className="text-xs text-slate-500 mt-0.5">{sub}</p>
      <div className="mt-4 text-xs text-slate-500">Available</div>
      <div className={`text-4xl ${FIG}`} data-testid={`wallet-${kind}-balance`}>{fmtMoney(data.balance, cur)}</div>
      {data.processing > 0 && (
        <div className="mt-2 text-sm text-slate-700" data-testid={`wallet-${kind}-processing`}>
          Processing <b>{fmtMoney(data.processing, cur)}</b>{openReq ? ` — requested ${fmtDate(openReq.created_at)}, usually 24–48 hours` : ""}
        </div>
      )}
      <div className="flex-1" />
      <button type="button" disabled={!canWithdraw} onClick={onWithdraw} className={`${BTN} mt-5`} data-testid={`wallet-${kind}-withdraw`}>Withdraw</button>
      {line && <p className="mt-2 text-xs text-slate-500" data-testid={`wallet-${kind}-line`}>{line}</p>}
    </div>
  );
}

export function WalletCards({ w, requests = [], onWithdraw, gate }) {
  if (!w) return null;
  const cur = w.currency;
  const open = (k) => requests.find(r => r.id === w[k].open_request);
  const e = w.earnings, b = w.bonus;
  const locked = gate && !gate.unlocked;
  const eLine = e.open_request ? "You have an open request on this wallet. You can request again once it's settled."
    : locked ? `Withdrawal unlocks after ${gate.needed} completed promos — you have ${gate.count}`
    : e.balance < w.min_withdraw ? `Minimum withdrawal is ${fmtMoney(w.min_withdraw, cur)}.`
    : gate?.idle_unlock ? "Withdrawal unlocked" : null;
  const bLine = b.open_request ? "You have an open request on this wallet. You can request again once it's settled."
    : b.balance < w.threshold ? `${fmtMoney(w.threshold - b.balance, cur)} to go before you can withdraw` : null;
  return (
    <div className="grid md:grid-cols-2 gap-4 items-start">
      <Card kind="earnings" title="Earnings" sub="Paid for promos our team has verified as live." data={e} cur={cur} line={eLine} openReq={open("earnings")}
        canWithdraw={!locked && !e.open_request && e.balance >= w.min_withdraw && e.balance > 0} onWithdraw={() => onWithdraw("earnings")} />
      <div className="space-y-4">
      <Card kind="bonus" title="Bonus" sub={`Welcome and performance bonuses. Withdrawable once it reaches ${fmtMoney(w.threshold, cur)}.`} data={b} cur={cur} line={bLine} openReq={open("bonus")}
        canWithdraw={!b.open_request && b.balance >= w.threshold && b.balance > 0} onWithdraw={() => onWithdraw("bonus")} />
      <BonusPanel />
      </div>
    </div>
  );
}
