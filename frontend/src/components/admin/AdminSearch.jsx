import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Search } from "lucide-react";
import api from "@/lib/api";

const KIND = { creator: "Creator", artist: "Artist", business: "Business", talent: "Talent", unclassified: "Unclassified" };

export function AdminSearch() {
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const [res, setRes] = useState([]);
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  useEffect(() => {
    if (q.trim().length < 2) { setRes([]); return undefined; }
    const t = setTimeout(() => api.get("/admin/people/search", { params: { q } }).then(r => { setRes(r.data); setOpen(true); }).catch(() => setRes([])), 250);
    return () => clearTimeout(t);
  }, [q]);
  useEffect(() => {
    const h = (e) => { if (box.current && !box.current.contains(e.target)) { setOpen(false); } };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);
  const go = (p) => { setOpen(false); setQ(""); nav(p); };
  return (
    <div className="sticky top-14 md:top-0 z-20 bg-white/90 backdrop-blur border-b border-slate-100 px-4 md:px-8 py-2.5" ref={box}>
      <div className="relative max-w-xl">
        <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
        <input className="input-field !pl-9" placeholder="Find a person — name, phone, email or Instagram" value={q} onChange={e => setQ(e.target.value)} onFocus={() => res.length && setOpen(true)}
          onKeyDown={e => { if (e.key === "Enter" && res[0]) { go(res[0].path); } }} data-testid="admin-search-input" />
        {open && q.trim().length >= 2 && (
          <div className="absolute left-0 right-0 mt-1 bg-white border border-slate-200 rounded-xl shadow-lg max-h-96 overflow-y-auto" data-testid="admin-search-results">
            {!res.length && <div className="px-4 py-3 text-sm text-slate-500">No one found.</div>}
            {res.map((r, i) => (
              <button key={r.path + i} onClick={() => go(r.path)} className="w-full text-left px-4 py-2.5 hover:bg-slate-50 flex items-center gap-3" data-testid={`admin-search-result-${i}`}>
                <span className="text-[10px] font-bold uppercase tracking-wider bg-slate-100 text-slate-600 rounded-full px-2 py-0.5 w-24 text-center shrink-0">{KIND[r.kind] || r.kind}</span>
                <span className="min-w-0"><span className="block text-sm font-semibold text-slate-900 truncate">{r.name}</span><span className="block text-xs text-slate-500 truncate">{r.sub}</span></span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
