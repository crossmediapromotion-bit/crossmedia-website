import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Download, FileText } from "lucide-react";
import api from "@/lib/api";
import { docFile, downloadFile, money } from "@/lib/download";

const STATUS = { issued: ["Paid", "bg-emerald-50 text-emerald-700"], partially_refunded: ["Partially refunded", "bg-amber-50 text-amber-700"], refunded: ["Refunded", "bg-slate-100 text-slate-600"], export_pending: ["Invoice being prepared", "bg-sky-50 text-sky-700"] };

function Row({ d, sub, onDl }) {
  const [label, cls] = sub ? ["Credit note", "bg-pink-50 text-pink-700"] : (STATUS[d.status] || [d.status, ""]);
  return (
    <tr className={`border-b border-slate-50 ${sub ? "bg-slate-50/60" : ""}`} data-testid={`${sub ? "cn" : "inv"}-row-${d.id}`}>
      <td className="py-3 text-xs text-slate-500 whitespace-nowrap">{d.date}</td>
      <td className={`font-mono font-bold whitespace-nowrap ${sub ? "pl-4" : ""}`}><FileText className="w-4 h-4 inline mr-1 text-pink-600" />{d.number || "—"}</td>
      <td>{sub ? `Credit: ${d.reason}` : d.description} <span className={`ml-1 text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${cls}`}>{label}</span></td>
      <td className="font-mono">{sub ? "−" : ""}{money(d.taxable)}</td>
      <td className="font-mono">{sub ? "−" : ""}{money(d.tax)}</td>
      <td className="font-mono font-bold">{sub ? "−" : ""}{money(d.total)}</td>
      <td>{d.number && <button onClick={() => onDl(d, sub)} className="btn-outline text-xs" data-testid={`${sub ? "cn" : "inv"}-download-${d.id}`}><Download className="w-3 h-3" />PDF</button>}</td>
    </tr>
  );
}

export function InvoiceHistory() {
  const [fy, setFy] = useState("");
  const [d, setD] = useState({ invoices: [], years: [], legacy: [] });
  useEffect(() => { api.get(`/billing/invoices${fy ? `?fy=${fy}` : ""}`).then(r => setD(r.data)); }, [fy]);
  const dl = (doc, cn) => downloadFile(`/billing/${cn ? "credit-notes" : "invoices"}/${doc.id}/pdf`, docFile(doc.number)).catch(() => toast.error("Download failed"));
  const zip = () => downloadFile(`/billing/invoices-zip?fy=${fy}`, `CrossMediaNetworks-invoices-${fy}.zip`).catch(() => toast.error("Nothing to download for this year"));

  return (
    <div className="card p-6 overflow-x-auto" data-testid="invoice-history">
      <div className="flex flex-wrap gap-2 items-center mb-4">
        <select className="input-field w-auto" value={fy} onChange={e => setFy(e.target.value)} data-testid="invoice-year-filter">
          <option value="">All years</option>{d.years.map(y => <option key={y} value={y}>FY {y}</option>)}
        </select>
        {fy && <button onClick={zip} className="btn-outline text-sm" data-testid="invoice-zip"><Download className="w-4 h-4" />Download FY {fy} as ZIP</button>}
      </div>
      <table className="w-full text-sm">
        <thead><tr className="text-left text-slate-500 border-b border-slate-100"><th className="py-2">Date</th><th>Invoice no.</th><th>Description</th><th>Amount</th><th>Tax</th><th>Total</th><th></th></tr></thead>
        <tbody>{d.invoices.map(i => [<Row key={i.id} d={i} onDl={dl} />, ...i.credit_notes.map(c => <Row key={c.id} d={c} sub onDl={dl} />)])}</tbody>
      </table>
      {d.invoices.length === 0 && <div className="text-center py-8 text-slate-400 text-sm">No invoices yet.</div>}
      {d.legacy?.length > 0 && <p className="text-xs text-slate-400 mt-4" data-testid="invoice-legacy-note">{d.legacy.length} earlier test purchase(s) were made before tax invoicing started and have no tax invoice.</p>}
    </div>
  );
}
