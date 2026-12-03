import { useEffect, useState } from "react";
import { Download, ExternalLink } from "lucide-react";
import api from "@/lib/api";
import { downloadFile } from "@/components/admin/BundleSheet";

const href = (v) => (/^https?:\/\//i.test(v) ? v : /^www\./i.test(v) || /\.com/i.test(v) ? `https://${v}` : /^@/.test(v) ? `https://instagram.com/${v.slice(1)}` : null);

// The bought bundle's full page list — only reachable for the artist who paid for it.
export function BoughtBundles({ cid }) {
  const [list, setList] = useState([]);
  useEffect(() => { api.get(`/campaigns/${cid}/bundles`).then(r => setList(r.data)).catch(() => {}); }, [cid]);
  if (!list.length) return null;
  return (
    <div className="space-y-4 mb-6" data-testid="bought-bundles">
      {list.map(b => (
        <div key={b.id} className="card p-5" data-testid={`bought-bundle-${b.id}`}>
          <div className="flex items-center justify-between gap-3 flex-wrap mb-3">
            <div><div className="font-heading font-bold text-slate-900">{b.title}{b.qty > 1 ? ` × ${b.qty}` : ""}</div><div className="text-xs text-slate-500">{b.category} · {b.rows.length} pages</div></div>
            <button onClick={() => downloadFile(`/campaigns/${cid}/bundles/${b.id}/sheet.xlsx`, `${b.title}.xlsx`)} className="btn-outline text-xs" data-testid={`bought-bundle-download-${b.id}`}><Download className="w-3.5 h-3.5" /> Download as Excel</button>
          </div>
          <div className="overflow-x-auto max-h-96">
            <table className="w-full text-sm">
              <thead><tr className="text-left text-slate-500">{b.headers.map(h => <th key={h} className="py-1 pr-4 font-semibold">{h}</th>)}</tr></thead>
              <tbody>{b.rows.map((r, i) => (
                <tr key={i} className="border-t border-slate-100">{b.headers.map(h => {
                  const u = href(r[h] || "");
                  return <td key={h} className="py-1.5 pr-4">{u ? <a href={u} target="_blank" rel="noreferrer" className="text-pink-700 hover:underline inline-flex items-center gap-1">{r[h]}<ExternalLink className="w-3 h-3" /></a> : r[h]}</td>;
                })}</tr>
              ))}</tbody>
            </table>
          </div>
        </div>
      ))}
    </div>
  );
}
