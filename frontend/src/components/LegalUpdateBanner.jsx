import { useEffect, useState } from "react";
import api from "@/lib/api";

export function LegalUpdateBanner() {
  const [s, setS] = useState(null);
  useEffect(() => { api.get("/legal-status/me").then(r => setS(r.data)).catch(() => {}); }, []);
  if (!s?.updated?.length) return null;
  const ack = async () => { await api.post("/legal/accept", { slugs: s.updated.map(d => d.slug), context: "update_banner" }); setS(null); };
  return (
    <div className="mb-4 rounded-2xl border border-[#EDEDF0] bg-white px-4 py-3 text-sm flex flex-wrap items-center gap-3" data-testid="legal-update-banner">
      <span><b>We've updated our Terms.</b> {s.updated.map((d, i) => <span key={d.slug}>{i ? ", " : ""}<a href={`/${d.slug}`} target="_blank" rel="noopener noreferrer" className="text-pink-700 underline">{d.title}</a></span>)}</span>
      <button type="button" onClick={ack} className="ml-auto px-4 py-1.5 rounded-full border border-[#EDEDF0] font-semibold" data-testid="legal-update-ack">Got it</button>
    </div>
  );
}
