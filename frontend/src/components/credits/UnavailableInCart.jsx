import { useEffect, useState } from "react";
import api from "@/lib/api";

export function UnavailableInCart({ ids, onRemove, onChange }) {
  const [gone, setGone] = useState([]);
  const key = ids.join(",");
  useEffect(() => {
    if (!ids.length) { setGone([]); onChange?.(0); return; }
    api.post("/influencers/availability", ids).then(r => { setGone(r.data.unavailable); onChange?.(r.data.unavailable.length); }).catch(() => {});
  }, [key]); // eslint-disable-line
  if (!gone.length) return null;
  return (
    <div className="space-y-2 mb-4" data-testid="cart-unavailable">
      {gone.map(g => (
        <div key={g.id} className="flex items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900" data-testid={`cart-unavailable-${g.id}`}>
          <span>{g.name} is no longer taking work. Remove them to continue.</span>
          <button onClick={() => onRemove(g.id)} className="btn-outline text-xs" data-testid={`cart-unavailable-remove-${g.id}`}>Remove</button>
        </div>
      ))}
    </div>
  );
}
