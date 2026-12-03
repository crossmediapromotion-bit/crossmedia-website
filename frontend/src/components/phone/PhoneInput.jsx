import { useEffect, useMemo, useRef, useState } from "react";
import "flag-icons/css/flag-icons.min.css";
import { getCountries, getCountryCallingCode, parsePhoneNumberFromString } from "libphonenumber-js";
import ct from "countries-and-timezones";
import { ChevronDown, Search } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import api from "@/lib/api";

export const PHONE_ERROR = "Enter a valid phone number for the country you selected.";
const DEMONYM = { IN: "Indian", AE: "UAE", GB: "UK", US: "US", CA: "Canadian", AU: "Australian", NZ: "New Zealand" };
export const CODE_IN_BOX = "Pick the country code from the dropdown. Type only the number here.";
const names = typeof Intl.DisplayNames === "function" ? new Intl.DisplayNames(["en"], { type: "region" }) : null;
export const COUNTRIES = getCountries()
  .map(iso => ({ iso, name: (names && names.of(iso)) || iso, dial: getCountryCallingCode(iso) }))
  .sort((a, b) => a.name.localeCompare(b.name));
const BY_ISO = Object.fromEntries(COUNTRIES.map(c => [c.iso, c]));
export const phoneError = (iso) => `That does not look like a valid ${DEMONYM[iso] || `${BY_ISO[iso]?.name || ""}`} mobile number`.replace("  ", " ");
export const phoneErrorFor = (v) => {
  const s = cleanNumber(v);
  const p = parsePhoneNumberFromString(s);
  const dial = p?.countryCallingCode || [3, 2, 1].map(n => s.slice(1, 1 + n)).find(d => mainIso(d));
  const iso = dial ? servedIso(p?.country, dial) : null;
  return iso ? phoneError(iso) : PHONE_ERROR;
};
const ALIASES = { uk: "GB", england: "GB", britain: "GB", usa: "US", america: "US", uae: "AE", emirates: "AE", korea: "KR" };

export function detectCountry() {
  try {
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    const c = tz && ct.getCountryForTimezone(tz);
    if (c && BY_ISO[c.id]) return c.id;
  } catch (_) { /* ignore */ }
  return "IN";
}
export const DETECTED_COUNTRY = "IN";
const MAIN = { "1": "US", "44": "GB", "61": "AU", "7": "RU", "47": "NO", "590": "GP", "262": "RE", "599": "CW", "212": "MA" };
export const mainIso = (dial) => { const d = String(dial || "").replace(/^\+/, ""); return MAIN[d] || COUNTRIES.find(c => c.dial === d)?.iso; };
const servedIso = (iso, dial) => (iso && (enabledCache ? enabledCache.includes(iso) : !["GG", "JE", "IM"].includes(iso)) ? iso : mainIso(dial));

let enabledCache = null;
let enabledPromise = null;
export function useEnabledCountries() {
  const [list, setList] = useState(enabledCache);
  useEffect(() => {
    if (enabledCache) { return; }
    enabledPromise = enabledPromise || api.get("/settings/countries").then(r => { enabledCache = r.data.enabled; return enabledCache; });
    enabledPromise.then(setList).catch(() => {});
  }, []);
  return list;
}
export const defaultCountry = (enabled) => (!enabled || enabled.includes("IN") ? "IN" : enabled[0]);

export function cleanNumber(s) { return (s || "").replace(/[\s\-().]/g, ""); }

export function validatePhone(num, country) {
  const p = parsePhoneNumberFromString(cleanNumber(num), country || "IN");
  if (!p || !p.isValid()) return { ok: false, error: phoneError(country || "IN") };
  return { ok: true, e164: p.number, country: p.country || country };
}

export function validateWithDial(num, dial) {
  const s = cleanNumber(num);
  if (s.includes("+")) return { ok: false, error: CODE_IN_BOX };
  return validatePhone(s, mainIso(dial) || "IN");
}

export function splitPhone(value) {
  const s = cleanNumber(value);
  if (!s) return { country: null, national: "" };
  if (s.startsWith("+")) {
    const p = parsePhoneNumberFromString(s);
    if (p) return { country: servedIso(p.country, p.countryCallingCode), national: p.nationalNumber };
    return { country: null, national: s.replace(/^\+/, "") };
  }
  return { country: /^[6-9]\d{9}$/.test(s) ? "IN" : null, national: s };
}

// For prefilling a stored number into a dial-code + number form.
export function phoneParts(value) {
  const { country, national } = splitPhone(value);
  const dial = COUNTRIES.find(c => c.iso === country)?.dial;
  return { phone_code: dial ? `+${String(dial).replace(/^\+/, "")}` : "+91", phone: national };
}

const emojiToIso = (q) => {
  const cps = [...q].map(ch => ch.codePointAt(0)).filter(cp => cp >= 0x1f1e6 && cp <= 0x1f1ff);
  return cps.length === 2 ? String.fromCharCode(...cps.map(cp => cp - 0x1f1e6 + 65)) : null;
};

function matches(c, raw) {
  const q = raw.trim().toLowerCase();
  if (!q) return true;
  const fromEmoji = emojiToIso(raw.trim());
  if (fromEmoji) return c.iso === fromEmoji;
  const digits = q.replace(/^\+/, "");
  if (/^\d+$/.test(digits)) return c.dial.startsWith(digits);
  return c.name.toLowerCase().includes(q) || c.iso.toLowerCase() === q || ALIASES[q] === c.iso;
}

const rank = (c, raw) => {
  const q = raw.trim().toLowerCase();
  if (!q) return 0;
  if (c.iso.toLowerCase() === q || ALIASES[q] === c.iso) return 0;
  if (c.name.toLowerCase().startsWith(q)) return 1;
  return 2;
};

export const Flag = ({ iso, className = "" }) => (
  <span className={`fi fi-${(iso || "xx").toLowerCase()} shrink-0 rounded-[2px] ${className}`} style={{ width: 20, height: 15, backgroundSize: "cover", boxShadow: "0 0 0 1px rgba(15,23,42,0.12)" }} aria-hidden="true" />
);

function CountryPicker({ country, onSelect, testid, compact }) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const listRef = useRef(null);
  const enabled = useEnabledCountries();
  const list = useMemo(() => COUNTRIES.filter(c => (enabled ? enabled.includes(c.iso) : c.iso === country) && matches(c, q)).sort((a, b) => rank(a, q) - rank(b, q)), [q, enabled, country]);
  const cur = BY_ISO[country] || BY_ISO.IN;

  useEffect(() => { setActive(0); }, [q]);
  useEffect(() => {
    if (!open) { setQ(""); return; }
    const i = list.findIndex(c => c.iso === cur.iso);
    setActive(i >= 0 ? i : 0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);
  useEffect(() => {
    listRef.current?.querySelector(`[data-idx="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [active, open]);

  const pick = (c) => { onSelect(c.iso); setOpen(false); };
  const onKey = (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setActive(a => Math.min(a + 1, list.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive(a => Math.max(a - 1, 0)); }
    else if (e.key === "Enter") { e.preventDefault(); if (list[active]) pick(list[active]); }
  };

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button type="button" className={`flex items-center gap-1.5 shrink-0 border-r border-[#EDEDF0] bg-white hover:bg-slate-50 transition-colors ${compact ? "px-2" : "px-3"}`} aria-haspopup="listbox" aria-expanded={open} aria-label={`Country code: ${cur.name} +${cur.dial}`} data-testid={`${testid}-country`}>
          <Flag iso={cur.iso} />
          <span className="text-sm font-semibold text-slate-700" data-testid={`${testid}-dial`}>+{cur.dial}</span>
          <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-80 p-0 bg-white border-[#EDEDF0] z-[10050]" onKeyDown={onKey} data-testid={`${testid}-country-menu`}>
        <div className="flex items-center gap-2 px-3 border-b border-[#EDEDF0]">
          <Search className="w-4 h-4 text-slate-400" />
          <input autoFocus value={q} onChange={e => setQ(e.target.value)} placeholder="Search country or code" className="w-full py-2.5 text-sm outline-none bg-transparent" role="combobox" aria-expanded="true" aria-controls={`${testid}-country-list`} aria-activedescendant={list[active] ? `${testid}-opt-${list[active].iso}` : undefined} data-testid={`${testid}-country-search`} />
        </div>
        <ul ref={listRef} id={`${testid}-country-list`} role="listbox" className="max-h-72 overflow-y-auto py-1">
          {list.map((c, i) => (
            <li key={c.iso} id={`${testid}-opt-${c.iso}`} data-idx={i} role="option" aria-selected={c.iso === cur.iso}
              onMouseEnter={() => setActive(i)} onMouseDown={e => { e.preventDefault(); pick(c); }}
              className={`flex items-center gap-3 px-3 py-2 text-sm cursor-pointer ${i === active ? "bg-pink-50" : ""} ${c.iso === cur.iso ? "font-semibold" : ""}`} data-testid={`${testid}-opt-${c.iso}`}>
              <Flag iso={c.iso} /><span className="flex-1 truncate text-slate-800">{c.name}</span><span className="text-slate-500 tabular-nums">+{c.dial}</span>
            </li>
          ))}
          {list.length === 0 && <li className="px-3 py-6 text-center text-sm text-slate-400">No country found</li>}
        </ul>
      </PopoverContent>
    </Popover>
  );
}

export function PhoneInput({ country, onCountryChange, value, onChange, error, testid = "phone", placeholder = "Phone number", compact = false, className = "", required = false, onBlur }) {
  const enabled = useEnabledCountries();
  const [codeTyped, setCodeTyped] = useState(false);
  useEffect(() => {
    if (enabled && !enabled.includes(country)) {
      const m = value ? mainIso(getCountryCallingCode(country)) : null;
      onCountryChange(m && enabled.includes(m) ? m : value ? country : defaultCountry(enabled));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled]);
  const handle = (raw) => {
    if (raw.includes("+")) { setCodeTyped(true); return; }
    setCodeTyped(false);
    onChange(raw.replace(/[^\d\s\-()]/g, ""));
  };
  error = codeTyped ? CODE_IN_BOX : error;
  return (
    <div className={className}>
      <div className={`flex items-stretch rounded-xl border bg-white overflow-hidden focus-within:border-pink-300 ${error ? "border-red-400" : "border-[#EDEDF0]"} ${compact ? "h-10" : "h-11"}`}>
        <CountryPicker country={country} onSelect={onCountryChange} testid={testid} compact={compact} />
        <input type="tel" inputMode="tel" autoComplete="tel-national" required={required} value={value || ""} onChange={e => handle(e.target.value)} onBlur={onBlur}
          placeholder={placeholder} className="flex-1 min-w-0 px-3 text-sm outline-none bg-transparent" aria-invalid={!!error} data-testid={testid} />
      </div>
      {error && <div className="text-xs text-red-600 mt-1" data-testid={`${testid}-error`}>{error}</div>}
    </div>
  );
}

export function PhoneE164Input({ value, onChange, onCountry, testid = "phone", placeholder, compact, className, required, showError = true }) {
  const init = useMemo(() => splitPhone(value), []); // eslint-disable-line react-hooks/exhaustive-deps
  const [country, setCountry] = useState(init.country || "IN");
  useEffect(() => {
    if (onCountry) { onCountry(country); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [country]);
  const [national, setNational] = useState(init.national);
  const [touched, setTouched] = useState(false);
  const emit = (iso, num) => {
    const s = cleanNumber(num);
    if (!s) return onChange("");
    const v = validatePhone(s, iso);
    onChange(v.ok ? v.e164 : `+${getCountryCallingCode(iso)}${s}`);
  };
  const bad = touched && national && !validatePhone(national, country).ok;
  return (
    <PhoneInput country={country} value={national} testid={testid} placeholder={placeholder} compact={compact} className={className} required={required}
      onCountryChange={iso => { setCountry(iso); emit(iso, national); }}
      onChange={num => { setNational(num); emit(country, num); }}
      onBlur={() => setTouched(true)}
      error={showError && bad ? phoneError(country) : null} />
  );
}

export const isValidE164 = (v) => !!v && !!parsePhoneNumberFromString(v)?.isValid();

export function PhoneDisplay({ value, link = true, className = "" }) {
  if (!value) return <span className={className}>—</span>;
  const p = parsePhoneNumberFromString(cleanNumber(value).startsWith("+") ? cleanNumber(value) : value, "IN");
  if (!p || !cleanNumber(value).startsWith("+")) return <span className={className} title="No country code">{value}</span>;
  const iso = p.country || COUNTRIES.find(c => c.dial === p.countryCallingCode)?.iso;
  const text = p.formatInternational();
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap ${className}`} title={BY_ISO[iso]?.name}>
      <Flag iso={iso} />
      {link ? <a href={`tel:${p.number}`} className="hover:text-pink-600">{text}</a> : text}
    </span>
  );
}
