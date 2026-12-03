import { useEffect, useState } from "react";
import { Info, Lock, ArrowUpRight, ArrowDownRight, X } from "lucide-react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { toast } from "sonner";
import api from "@/lib/api";
import { fmtMoney, fmtDate } from "@/lib/money";

export const C = { purple: "#A21CAF", magenta: "#E0245E", orange: "#F26B3A", ink: "#111827", muted: "#6B7280", line: "#EDEDF0" };
export const CARD = "rounded-2xl border border-[#EDEDF0] bg-white";
const NUM = "tabular-nums";
const PERIODS = [["day", "Day"], ["week", "Week"], ["month", "Month"], ["year", "Year"]];

export function PeriodSwitch({ value, onChange }) {
  return (
    <div className="inline-flex rounded-full border border-[#EDEDF0] bg-white p-1" role="tablist" data-testid="cd-period">
      {PERIODS.map(([k, l]) => (
        <button key={k} onClick={() => onChange(k)} className={`px-3.5 py-1 rounded-full text-xs font-bold transition-colors ${value === k ? "bg-[#111827] text-white" : "text-[#6B7280] hover:text-[#111827]"}`} data-testid={`cd-period-${k}`}>{l}</button>
      ))}
    </div>
  );
}

function Trend({ now, before, on }) {
  if (before === undefined || before === null || now === null) return <div className="h-4" />;
  const diff = now - before;
  if (diff === 0) return <div className={`text-xs ${on ? "text-white/85" : "text-[#6B7280]"} ${NUM}`}>Same as previous period</div>;
  const up = diff > 0;
  const Icon = up ? ArrowUpRight : ArrowDownRight;
  return <div className={`text-xs font-semibold flex items-center gap-0.5 ${NUM} ${on ? "text-white" : up ? "text-emerald-600" : "text-red-600"}`}><Icon className="w-3.5 h-3.5" />{up ? "+" : ""}{diff} vs previous</div>;
}

const GRAD = `linear-gradient(120deg, ${C.purple}, ${C.magenta} 55%, ${C.orange})`;
const CAN_HOVER = typeof window !== "undefined" && !!window.matchMedia?.("(hover: hover) and (pointer: fine)").matches;

// Selected is the real state (works on touch); hover/focus only borrow the colour on desktop / keyboard.
export function DashCard({ k, ctx, onOpen, testid, className = "", children }) {
  const on = ctx.active === k;
  return (
    <button type="button" onClick={() => { ctx.select(k); onOpen(); }} aria-pressed={ctx.sel === k}
      onMouseEnter={CAN_HOVER ? () => ctx.hover(k) : undefined} onMouseLeave={CAN_HOVER ? () => ctx.hover(null) : undefined}
      onFocus={() => ctx.hover(k)} onBlur={() => ctx.hover(null)}
      className={`relative overflow-hidden rounded-2xl border p-4 text-left flex flex-col items-stretch outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-[#A21CAF] transition-[color,border-color] duration-150 ${on ? "border-transparent text-white" : "border-[#EDEDF0] bg-white text-[#111827]"} ${className}`}
      data-active={on ? "true" : "false"} data-testid={testid}>
      <span aria-hidden className={`absolute inset-0 transition-opacity duration-150 ${on ? "opacity-100" : "opacity-0"}`} style={{ background: GRAD }} />
      <span className="relative flex flex-col">{children(on)}</span>
    </button>
  );
}

const lbl = (on) => `flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider transition-colors duration-150 ${on ? "text-white/90" : "text-[#6B7280]"}`;
const val = (on, brand, size = "text-3xl") => `${size} font-heading font-extrabold mt-1 ${NUM} transition-colors duration-150 ${on ? "text-white" : brand ? "bg-clip-text text-transparent" : "text-[#111827]"}`;
const valStyle = (on, brand) => (!on && brand ? { backgroundImage: GRAD } : undefined);
const sub = (on) => `text-xs mt-1 transition-colors duration-150 ${on ? "text-white/85" : "text-[#6B7280]"}`;

function Tile({ k, ctx, label, value, before, info, onOpen, testid }) {
  return (
    <DashCard k={k} ctx={ctx} onOpen={onOpen} testid={testid}>
      {(on) => <>
        <div className={lbl(on)}>{label}{info && <Info className="w-3.5 h-3.5" data-testid={`${testid}-info`} />}</div>
        <div className={val(on, ctx.brand)} style={valStyle(on, ctx.brand)} data-testid={`${testid}-value`}>{value}</div>
        <Trend now={typeof value === "number" ? value : null} before={before} on={on} />
      </>}
    </DashCard>
  );
}

function Panel({ title, onClose, testid, children }) {
  return (
    <div className={`${CARD} p-4 col-span-2 lg:col-span-4`} data-testid={testid}>
      <div className="flex justify-between items-center mb-2"><div className="text-sm font-bold text-[#111827]">{title}</div><button onClick={onClose} aria-label="Close" data-testid={`${testid}-close`}><X className="w-4 h-4 text-[#6B7280]" /></button></div>
      {children}
    </div>
  );
}

function NotCompleted({ nc, onClose }) {
  const rows = [["Declined by you", nc.declined, "You said no. Not a problem."], ["Expired — no response", nc.expired, "You did not reply in time."],
    ["Cancelled by the artist", nc.cancelled, "Nothing to do with you."], ["Post removed early", nc.removed, "Affects payment."]];
  return (
    <Panel title="Not completed — the breakdown" onClose={onClose} testid="cd-not-completed-split">
      {rows.map(([l, v, why]) => (
        <div key={l} className="flex justify-between gap-3 py-1.5 border-t border-[#EDEDF0] text-sm"><span><b className="text-[#111827]">{l}</b> <span className="text-[#6B7280]">— {why}</span></span>
          <span className={`font-bold ${NUM}`}>{v === null ? <span className="text-xs font-semibold text-[#6B7280]">Not tracked yet</span> : v}</span></div>
      ))}
    </Panel>
  );
}

export function StatTiles({ d, ctx, onList }) {
  const [open, setOpen] = useState(null);
  const s = d.stats, p = d.previous;
  const nc = (x) => (x.not_completed.cancelled || 0) + (x.not_completed.removed || 0) + (x.not_completed.declined || 0) + (x.not_completed.expired || 0);
  const toggle = (k) => () => setOpen(o => (o === k ? null : k));
  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3" data-testid="cd-stats">
      <Tile k="completed" ctx={ctx} label="Promos completed" value={s.completed} before={p.completed} onOpen={() => onList("completed")} testid="cd-stat-completed" />
      <Tile k="requests" ctx={ctx} label="Requests received" value={s.requests} before={p.requests} onOpen={() => onList("")} testid="cd-stat-requests" />
      <Tile k="ontime" ctx={ctx} label="On time" value={s.on_time} before={p.on_time} info={d.on_time_rule} onOpen={toggle("ontime")} testid="cd-stat-ontime" />
      <Tile k="notcompleted" ctx={ctx} label="Not completed" value={nc(s)} before={nc(p)} onOpen={toggle("nc")} testid="cd-stat-notcompleted" />
      {open === "ontime" && <Panel title="How “on time” is counted" onClose={() => setOpen(null)} testid="cd-ontime-explain"><div className="text-sm text-[#111827]">{d.on_time_rule}</div></Panel>}
      {open === "nc" && <NotCompleted nc={s.not_completed} onClose={() => setOpen(null)} />}
    </div>
  );
}

function MoneyCard({ k, ctx, label, value, note, onOpen, testid, big }) {
  return (
    <DashCard k={k} ctx={ctx} onOpen={onOpen} testid={testid} className="p-5">
      {(on) => <>
        <div className={lbl(on)}>{label}</div>
        <div className={val(on, ctx.brand, big ? "text-4xl" : "text-2xl")} style={valStyle(on, ctx.brand)} data-testid={`${testid}-value`}>{value}</div>
        {note && <div className={sub(on)}>{note}</div>}
      </>}
    </DashCard>
  );
}

export function MoneyBlock({ m, gate, ctx, onEarnings, onWithdrawals, onWithdraw }) {
  const [open, setOpen] = useState(null);
  const f = (v) => fmtMoney(v, m.currency);
  const toggle = (k) => () => setOpen(o => (o === k ? null : k));
  return (
    <div className="space-y-3" data-testid="cd-money">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <MoneyCard k="earned" ctx={ctx} big label="Total earned" value={f(m.total)} note="Everything earned to date, bonuses included" onOpen={toggle("earned")} testid="cd-total-earned" />
        <MoneyCard k="withdrawn" ctx={ctx} label="Withdrawn" value={f(m.withdrawn)} note={m.processing > 0 ? `incl. ${f(m.processing)} processing` : "See withdrawal history"} onOpen={onWithdrawals} testid="cd-withdrawn" />
        <MoneyCard k="available" ctx={ctx} label="Available" value={f(m.available)} note="Open the withdrawal screen" onOpen={onWithdraw} testid="cd-available" />
        <MoneyCard k="onhold" ctx={ctx} label="On hold" value={f(m.on_hold)} note="Why it is held and when it is released" onOpen={toggle("hold")} testid="cd-onhold" />
      </div>
      {open === "earned" && (
        <Panel title="Earnings breakdown" onClose={() => setOpen(null)} testid="cd-earned-breakdown">
          <div className={`text-sm space-y-1 ${NUM}`}>
            <div className="flex justify-between"><span>Withdrawn</span><b>{f(m.withdrawn)}</b></div>
            <div className="flex justify-between"><span>Available to withdraw</span><b>{f(m.available)}</b></div>
            <div className="flex justify-between"><span>On hold</span><b>{f(m.on_hold)}</b></div>
            <div className="flex justify-between border-t border-[#EDEDF0] pt-1"><span>Total earned</span><b>{f(m.total)}</b></div>
          </div>
          <button onClick={onEarnings} className="text-xs font-bold text-[#E0245E] mt-2" data-testid="cd-earned-history">See every earning and bonus →</button>
        </Panel>
      )}
      {open === "hold" && (
        <Panel title="On hold — reasons and release dates" onClose={() => setOpen(null)} testid="cd-hold-items">
          {!m.hold_items.length && <div className="text-sm text-[#6B7280]">Nothing on hold right now.</div>}
          {m.hold_items.map(h => <div key={h.n} className={`text-sm text-[#111827] ${NUM}`}>{f(h.amount)} · {h.releases_at ? `releases ${fmtDate(h.releases_at)}` : "held"} · {h.reason} <span className="text-[#6B7280]">(promo #{h.n} {h.song})</span></div>)}
        </Panel>
      )}
      <div className={`text-xs text-[#6B7280] ${NUM}`} data-testid="cd-reconcile">Total earned {f(m.total)} = Withdrawn {f(m.withdrawn)} + Available {f(m.available)} + On hold {f(m.on_hold)}</div>
      {gate && !gate.unlocked && <div className={`text-sm text-[#111827] ${NUM}`} data-testid="cd-gate">Withdrawals unlock after {gate.needed} verified promos — <b>{gate.count} of {gate.needed}</b> done.</div>}
    </div>
  );
}

export function PromoChart({ chart }) {
  if (!chart) return null;
  const data = chart.map(x => ({ ...x, label: new Date(`${x.month}-01T00:00:00`).toLocaleDateString("en-GB", { month: "short" }) }));
  return (
    <div className={`${CARD} p-5`} data-testid="cd-chart">
      <div className="text-sm font-bold text-[#111827] mb-3">Promos completed per month</div>
      <div className="h-48"><ResponsiveContainer width="100%" height="100%"><BarChart data={data} margin={{ left: -24, right: 4 }}>
        <defs><linearGradient id="cdbar" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={C.magenta} /><stop offset="100%" stopColor={C.purple} /></linearGradient></defs>
        <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: C.muted, fontSize: 12 }} /><YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: C.muted, fontSize: 12 }} />
        <Tooltip cursor={{ fill: "#F9F5FB" }} /><Bar dataKey="count" name="Promos" fill="url(#cdbar)" radius={[6, 6, 0, 0]} maxBarSize={40} />
      </BarChart></ResponsiveContainer></div>
    </div>
  );
}

export function SponsorCard({ on }) {
  const [done, setDone] = useState(on);
  useEffect(() => { if (on) setDone(true); }, [on]);
  const go = async () => { try { await api.post("/creator/feature-interest/sponsored"); setDone(true); toast.success("We'll let you know when it opens"); } catch (_) { toast.error("Could not save. Try again."); } };
  return (
    <div className={`${CARD} p-5 flex flex-col sm:flex-row sm:items-center gap-3 bg-[#FAFAFB]`} data-testid="cd-sponsor">
      <div className="w-10 h-10 rounded-full bg-white border border-[#EDEDF0] flex items-center justify-center shrink-0"><Lock className="w-4 h-4 text-[#6B7280]" /></div>
      <div className="flex-1"><div className="flex items-center gap-2 flex-wrap"><span className="font-bold text-[#111827]">Sponsored — get seen by more artists</span>
        <span className="text-[10px] font-bold uppercase tracking-wider bg-[#EDEDF0] text-[#6B7280] rounded-full px-2 py-0.5">Coming soon</span></div>
        <div className="text-sm text-[#6B7280]">Boost your profile's visibility in the artist catalogue.</div></div>
      <button onClick={go} disabled={done} className="px-4 py-2 rounded-full border border-[#111827] text-sm font-bold text-[#111827] disabled:opacity-50" data-testid="cd-sponsor-notify">{done ? "You'll be notified" : "Notify me when this opens"}</button>
    </div>
  );
}
