import { useEffect, useMemo, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Scale, FileDown, Eye, Search, Package } from "lucide-react";
import { FreeHeader } from "./_shared";
import { LegalConsultCard } from "@/components/lawyer/LegalConsultCard";
import { MyLegalConsults } from "@/components/lawyer/MyLegalConsults";

const DISCLAIMER = "These templates are provided for general guidance only and are not legal advice. Laws and stamp duty requirements differ by state and change over time. Please have a qualified lawyer review any agreement before signing.";

const CATEGORY_ORDER = ["Collaboration", "Release & Rights", "Production & Shoots", "Promotion"];

function humanSize(n) {
  if (!n) return "";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export default function LegalResources() {
  const [templates, setTemplates] = useState([]);
  const [search, setSearch] = useState("");
  const [catFilter, setCatFilter] = useState("All");
  const [bookedKey, setBookedKey] = useState(0);

  useEffect(() => { api.get("/free-services/legal-templates").then(t => setTemplates(t.data)); }, []);

  const downloadTpl = async (t) => {
    if (!t.storage_key) return toast.error("File not uploaded yet");
    try {
      const res = await api.get(`/free-services/legal-templates/${t.id}/download`, { responseType: "blob" });
      const a = document.createElement("a"); a.href = URL.createObjectURL(res.data); a.download = t.file_name || `${t.title}.docx`; a.click();
      api.post(`/free-services/legal-templates/${t.id}/track-download`).catch(() => {});
    } catch (err) { toast.error(err.response?.data?.detail || "Not available"); }
  };

  const previewTpl = async (t) => {
    if (!t.storage_key) return toast.error("File not uploaded yet");
    try {
      const res = await api.get(`/free-services/legal-templates/${t.id}/preview`, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      window.open(url, "_blank");
    } catch { toast.error("Preview failed"); }
  };

  const downloadAll = async () => {
    try {
      const res = await api.get("/free-services/legal-templates.zip", { responseType: "blob" });
      const a = document.createElement("a"); a.href = URL.createObjectURL(res.data); a.download = "cross-media-legal-templates.zip"; a.click();
      toast.success("Downloading all templates");
    } catch { toast.error("Download failed"); }
  };

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return templates.filter(t => {
      if (catFilter !== "All" && t.category !== catFilter) return false;
      if (!q) return true;
      return (t.title || "").toLowerCase().includes(q) || (t.description || "").toLowerCase().includes(q);
    });
  }, [templates, search, catFilter]);

  const byCat = useMemo(() => {
    const m = {};
    filtered.forEach(t => { (m[t.category] = m[t.category] || []).push(t); });
    return m;
  }, [filtered]);

  const orderedCats = useMemo(() => {
    const known = CATEGORY_ORDER.filter(c => byCat[c]?.length);
    const extra = Object.keys(byCat).filter(c => !CATEGORY_ORDER.includes(c));
    return [...known, ...extra];
  }, [byCat]);

  return (
    <div className="p-8 max-w-6xl">
      <FreeHeader title="Legal Resources" subtitle="Ready-to-use contracts and NOCs for the agreements artists need most. Free to download, in Word format, so you can fill in your own details." />

      <div className="card p-3 mb-3 text-xs text-slate-600" data-testid="legal-blanks-note">
        Every blank line in these documents is for you to fill in. Read each clause and delete anything that does not apply to your deal.
      </div>

      <div className="card p-4 mb-6 flex items-start gap-3" data-testid="legal-disclaimer-top">
        <div className="w-9 h-9 rounded-full bg-amber-100 flex items-center justify-center shrink-0"><Scale className="w-4 h-4 text-amber-700" /></div>
        <div className="text-xs text-slate-600">{DISCLAIMER}</div>
      </div>

      <div className="flex flex-wrap gap-2 items-center mb-6">
        <div className="relative flex-1 min-w-[220px]"><Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" /><input className="input-field pl-9" placeholder="Search templates by name…" value={search} onChange={e => setSearch(e.target.value)} data-testid="legal-search" /></div>
        <div className="flex gap-1 flex-wrap" data-testid="legal-cat-filter">
          {["All", ...CATEGORY_ORDER].map(c => (
            <button key={c} onClick={() => setCatFilter(c)} className={`text-xs px-3 py-1.5 rounded-full font-semibold ${catFilter === c ? "cm-gradient text-white" : "bg-slate-100 text-slate-600"}`} data-testid={`legal-cat-${c.replace(/\s|&/g, "-")}`}>{c}</button>
          ))}
        </div>
      </div>

      {orderedCats.map(cat => (
        <div key={cat} className="mb-8">
          <div className="flex items-center gap-3 mb-3">
            <h2 className="font-heading font-bold text-lg text-slate-900">{cat}</h2>
            <span className="text-[10px] font-bold uppercase tracking-widest bg-emerald-100 text-emerald-700 rounded-full px-2 py-0.5">Free</span>
            <div className="h-px bg-slate-200 flex-1" />
          </div>
          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-3">
            {byCat[cat].map(t => (
              <div key={t.id} className="card p-4 flex flex-col" data-testid={`legal-tpl-${t.id}`}>
                <div className="flex items-center gap-2 mb-2">
                  <span className="text-[9px] font-bold uppercase tracking-widest bg-slate-900 text-white rounded px-1.5 py-0.5">DOCX</span>
                  <span className="text-[9px] font-bold uppercase tracking-widest bg-emerald-100 text-emerald-700 rounded-full px-2 py-0.5">Free</span>
                  {t.size ? <span className="text-[10px] text-slate-400 ml-auto">{humanSize(t.size)}</span> : null}
                </div>
                <div className="font-heading font-bold text-slate-900 mb-1">{t.title}</div>
                <div className="text-xs text-slate-500 mb-3 flex-1">{t.description || " "}</div>
                <div className="flex gap-2">
                  <button onClick={() => downloadTpl(t)} disabled={!t.storage_key} className="btn-primary text-xs flex-1 disabled:opacity-40" data-testid={`legal-tpl-dl-${t.id}`}>
                    <FileDown className="w-3 h-3" /> {t.storage_key ? "Download" : "Soon"}
                  </button>
                  <button onClick={() => previewTpl(t)} disabled={!t.storage_key} className="btn-outline text-xs disabled:opacity-40" title="Preview in browser" data-testid={`legal-tpl-preview-${t.id}`}>
                    <Eye className="w-3 h-3" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      ))}

      <div className="card p-5 mb-6 flex items-center gap-3 flex-wrap" data-testid="legal-downloadall-block">
        <div className="text-xs text-slate-600 flex-1">{DISCLAIMER}</div>
        <button onClick={downloadAll} className="btn-primary" data-testid="legal-download-all"><Package className="w-4 h-4" /> Download all as .zip</button>
      </div>

      <div className="mt-2 mb-6"><LegalConsultCard testid="legal-consult-card" onBooked={() => setBookedKey(k => k + 1)} /></div>
      <MyLegalConsults reloadKey={bookedKey} />
    </div>
  );
}
