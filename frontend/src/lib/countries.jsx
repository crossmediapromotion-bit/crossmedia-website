import { useMemo, useState } from "react";
import countryToCurrency from "country-to-currency";
import { ChevronDown, Search } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { COUNTRIES, Flag, useEnabledCountries } from "@/components/phone/PhoneInput";

export { COUNTRIES };
export const countryName = (iso) => COUNTRIES.find(c => c.iso === iso)?.name || iso || "";
export const currencyFor = (iso) => countryToCurrency[iso] || "USD";
export const CURRENCIES = [...new Set(Object.values(countryToCurrency))].sort();

export function CountrySelect({ value, onChange, testid = "country-select", placeholder = "Select country", trigger, all = false }) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const enabled = useEnabledCountries();
  const list = useMemo(() => {
    const s = q.trim().toLowerCase();
    const base = all || !enabled ? COUNTRIES : COUNTRIES.filter(c => enabled.includes(c.iso) || c.iso === value);
    return s ? base.filter(c => c.name.toLowerCase().includes(s) || c.iso.toLowerCase() === s) : base;
  }, [q, enabled, all, value]);
  const pick = (iso) => { onChange(iso); setOpen(false); setQ(""); };
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        {trigger || (
          <button type="button" className="w-full h-11 px-3 rounded-xl border border-[#EDEDF0] bg-white flex items-center gap-2 text-sm text-left hover:border-pink-300" data-testid={testid}>
            {value ? <><Flag iso={value} /><span className="flex-1 truncate">{countryName(value)}</span></> : <span className="flex-1 text-slate-400">{placeholder}</span>}
            <ChevronDown className="w-4 h-4 text-slate-400" />
          </button>
        )}
      </PopoverTrigger>
      <PopoverContent align="start" className="w-80 p-0 bg-white border-[#EDEDF0]">
        <div className="flex items-center gap-2 px-3 border-b border-[#EDEDF0]">
          <Search className="w-4 h-4 text-slate-400" />
          <input autoFocus value={q} onChange={e => setQ(e.target.value)} onKeyDown={e => { if (e.key === "Enter" && list[0]) { e.preventDefault(); pick(list[0].iso); } }}
            placeholder="Search country" className="w-full py-2.5 text-sm outline-none bg-transparent" data-testid={`${testid}-search`} />
        </div>
        <ul role="listbox" className="max-h-72 overflow-y-auto py-1">
          {list.map(c => (
            <li key={c.iso} role="option" aria-selected={c.iso === value} onMouseDown={e => { e.preventDefault(); pick(c.iso); }}
              className={`flex items-center gap-3 px-3 py-2 text-sm cursor-pointer hover:bg-pink-50 ${c.iso === value ? "font-semibold" : ""}`} data-testid={`${testid}-opt-${c.iso}`}>
              <Flag iso={c.iso} /><span className="flex-1 truncate">{c.name}</span><span className="text-slate-500 tabular-nums">+{c.dial}</span>
            </li>
          ))}
        </ul>
      </PopoverContent>
    </Popover>
  );
}

export function OtherCountryChip({ onAdd, testid = "other-country", className = "" }) {
  return (
    <CountrySelect value="" onChange={iso => onAdd(countryName(iso))} testid={testid}
      trigger={<button type="button" className={`px-3 py-1.5 rounded-full text-xs font-semibold border border-dashed border-slate-300 text-slate-600 hover:border-pink-400 ${className}`} data-testid={testid}>+ Other country</button>} />
  );
}
