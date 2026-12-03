import { useEffect, useState } from "react";
import { Scale } from "lucide-react";
import api from "@/lib/api";

export const CONSULT_STATUS = {
  requested: { label: "Requested", cls: "bg-amber-100 text-amber-800" },
  confirmed: { label: "Confirmed", cls: "bg-emerald-100 text-emerald-700" },
  completed: { label: "Completed", cls: "bg-slate-100 text-slate-700" },
  cancelled_refunded: { label: "Cancelled & Refunded", cls: "bg-slate-200 text-slate-600" },
};

const fmt = (d) => (d ? new Date(`${d}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "");

export function MyLegalConsults({ reloadKey = 0, title = "My lawyer consultations" }) {
  const [items, setItems] = useState([]);
  useEffect(() => { api.get("/legal-consult/bookings").then(r => setItems(r.data)).catch(() => {}); }, [reloadKey]);
  if (!items.length) return null;
  return (
    <div className="mb-8" data-testid="my-lawyer-consults">
      <div className="font-heading font-bold text-slate-900 mb-3 flex items-center gap-2"><Scale className="w-4 h-4 text-pink-600" />{title}</div>
      <div className="space-y-2">
        {items.map(b => {
          const s = CONSULT_STATUS[b.status] || CONSULT_STATUS.requested;
          return (
            <div key={b.id} className="card p-4 flex items-center justify-between gap-3 flex-wrap" data-testid={`my-consult-${b.id}`}>
              <div className="min-w-0">
                <div className="font-heading font-bold text-slate-900">{b.topic}</div>
                <div className="text-xs text-slate-500">
                  {b.status === "confirmed" || b.status === "completed"
                    ? <span data-testid={`my-consult-slot-${b.id}`}>Confirmed for <b className="text-slate-800">{fmt(b.confirmed_date)}, {b.confirmed_time}</b></span>
                    : <>You asked for {fmt(b.preferred_date)} ({b.preferred_time}){b.alternate_date ? ` or ${fmt(b.alternate_date)}` : ""}</>}
                  {" · "}{b.credits_charged} credits{b.status === "cancelled_refunded" ? " returned" : ""}
                </div>
                {b.status === "cancelled_refunded" && b.cancel_reason && <div className="text-xs text-slate-600 mt-1" data-testid={`my-consult-reason-${b.id}`}>Why: {b.cancel_reason}</div>}
              </div>
              <span className={`text-xs font-bold px-2.5 py-1 rounded-full ${s.cls}`} data-testid={`my-consult-status-${b.id}`}>{s.label}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
