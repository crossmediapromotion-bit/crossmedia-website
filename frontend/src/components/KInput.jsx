import { useEffect, useState } from "react";
import { fmtIndian, parseK, toKText } from "@/lib/counts";

// Typed in thousands, reported to the parent as the full number (NaN while invalid).
export function KInput({ value, onChange, noun, testid, className = "input-field" }) {
  const [text, setText] = useState(toKText(value));
  useEffect(() => {
    if (!Number.isNaN(value) && parseK(text).raw !== value) setText(toKText(value));
  }, [value]); // eslint-disable-line
  const { raw, error } = parseK(text);
  const big = !error && raw !== null && Number(text) > 10000;
  const set = (t) => { setText(t); onChange(parseK(t).raw); };
  return (
    <div>
      <div className="relative">
        <input className={`${className} pr-8`} inputMode="decimal" value={text} onChange={e => set(e.target.value)} data-testid={testid} />
        <span className="absolute right-3 top-1/2 -translate-y-1/2 text-sm font-bold text-slate-400 pointer-events-none">K</span>
      </div>
      {error && <div className="text-xs text-red-600 mt-1" data-testid={`${testid}-error`}>{error}</div>}
      {!error && raw !== null && <div className="text-xs text-slate-600 mt-1" data-testid={`${testid}-full`}>{text} = <b>{fmtIndian(raw)}</b> {noun}</div>}
      {big && <div className="text-xs font-semibold text-amber-700 mt-1" data-testid={`${testid}-warn`}>Did you mean {Math.round(Number(text) / 1000)}K? Enter {Math.round(Number(text) / 1000)} for {fmtIndian(Math.round(Number(text) / 1000) * 1000)} {noun}.</div>}
    </div>
  );
}
