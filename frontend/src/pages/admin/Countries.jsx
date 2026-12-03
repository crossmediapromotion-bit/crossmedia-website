import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Save } from "lucide-react";
import api from "@/lib/api";
import { COUNTRIES, Flag } from "@/components/phone/PhoneInput";

export default function AdminCountries() {
  const [on, setOn] = useState(null);
  const [saved, setSaved] = useState([]);
  const [q, setQ] = useState("");
  useEffect(() => { api.get("/settings/countries").then(r => { setOn(r.data.enabled); setSaved(r.data.enabled); }); }, []);
  const rows = useMemo(() => {
    const s = q.trim().toLowerCase();
    const list = s ? COUNTRIES.filter(c => c.name.toLowerCase().includes(s) || c.iso.toLowerCase() === s || c.dial.startsWith(s.replace("+", ""))) : COUNTRIES;
    return [...list].sort((a, b) => (on?.includes(b.iso) ? 1 : 0) - (on?.includes(a.iso) ? 1 : 0));
  }, [q, on]);
  const dirty = on && JSON.stringify(on) !== JSON.stringify(saved);
  const toggle = (iso) => setOn(list => (list.includes(iso) ? list.filter(x => x !== iso) : [...list, iso]));
  const save = async () => {
    try { const { data } = await api.put("/admin/settings/countries", { enabled: on }); setOn(data.enabled); setSaved(data.enabled); toast.success("Serviceable countries saved"); }
    catch (e) { toast.error(e.response?.data?.detail || "Save failed"); }
  };
  if (!on) return <div className="p-8 text-sm text-slate-400">Loading…</div>;
  return (
    <div className="p-4 md:p-8 max-w-3xl">
      <div className="flex items-start justify-between gap-4 flex-wrap mb-4">
        <div>
          <h1 className="text-3xl font-heading font-extrabold">Serviceable Countries</h1>
          <p className="text-slate-500 text-sm">Every country dropdown and phone picker on the site lists only the countries switched on here.</p>
        </div>
        <button disabled={!dirty} onClick={save} className="btn-primary text-sm disabled:opacity-40" data-testid="countries-save"><Save className="w-4 h-4" /> Save</button>
      </div>
      <div className="text-sm font-semibold text-pink-600 mb-3" data-testid="countries-enabled-count">{on.length} switched on</div>
      <input className="input-field mb-3" placeholder="Search country or code" value={q} onChange={e => setQ(e.target.value)} data-testid="countries-search" />
      <div className="card divide-y divide-slate-100">
        {rows.map(c => (
          <label key={c.iso} className="flex items-center gap-3 px-4 py-2.5 cursor-pointer hover:bg-slate-50" data-testid={`country-row-${c.iso}`}>
            <Flag iso={c.iso} /><span className="flex-1 text-sm">{c.name}</span><span className="text-sm text-slate-500 tabular-nums w-16">+{c.dial}</span>
            <button type="button" role="switch" aria-checked={on.includes(c.iso)} onClick={() => toggle(c.iso)} className={`relative w-10 h-6 rounded-full transition-colors ${on.includes(c.iso) ? "bg-pink-600" : "bg-slate-300"}`} data-testid={`country-toggle-${c.iso}`}>
              <span className={`absolute top-1 w-4 h-4 rounded-full bg-white transition-transform ${on.includes(c.iso) ? "translate-x-5" : "translate-x-1"}`} />
            </button>
          </label>
        ))}
      </div>
    </div>
  );
}
