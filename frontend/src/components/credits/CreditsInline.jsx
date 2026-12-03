import { useEffect, useState } from "react";
import api from "@/lib/api";

export function CreditsInline({ inr, testid, kind }) {
  const [c, setC] = useState(null);
  useEffect(() => {
    const v = parseFloat(inr);
    if (!v || v <= 0) { setC(null); return undefined; }
    const t = setTimeout(() => { api.post("/admin/credit-calc", { inr: v, kind }).then(r => setC(r.data.credits)).catch(() => setC(null)); }, 250);
    return () => clearTimeout(t);
  }, [inr, kind]);
  return <span className="text-xs font-bold text-slate-600 whitespace-nowrap" data-testid={testid}>{c ? `= ${c.toLocaleString("en-IN")} credits` : "= — credits"}</span>;
}
