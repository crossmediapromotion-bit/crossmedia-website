import { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Layers, Minus, Plus } from "lucide-react";
import { useCart } from "@/lib/cart";
import { CartButton } from "@/components/CartButton";

export function QtyStepper({ qty, onChange, testid }) {
  return (
    <div className="inline-flex items-center rounded-full border border-slate-200" data-testid={testid}>
      <button type="button" onClick={() => onChange(qty - 1)} className="w-8 h-8 flex items-center justify-center text-slate-600 hover:text-pink-600" aria-label="One less" data-testid={`${testid}-minus`}><Minus className="w-3.5 h-3.5" /></button>
      <span className="w-8 text-center font-mono font-bold" data-testid={`${testid}-value`}>{qty}</span>
      <button type="button" onClick={() => onChange(qty + 1)} disabled={qty >= 20} className="w-8 h-8 flex items-center justify-center text-slate-600 hover:text-pink-600 disabled:opacity-30" aria-label="One more" data-testid={`${testid}-plus`}><Plus className="w-3.5 h-3.5" /></button>
    </div>
  );
}

export const setBundleQty = (cart, id, n) => [...cart.pages.filter(x => x !== id), ...Array(Math.max(0, Math.min(20, n))).fill(id)];

export default function PagesMarket({ embedded = false }) {
  const [list, setList] = useState([]);
  const { cart, save } = useCart();
  useEffect(() => { api.get("/pages-packages").then(r => setList(r.data)); }, []);
  const qty = (id) => cart.pages.filter(x => x === id).length;
  const setQty = (id, n) => { save({ ...cart, pages: setBundleQty(cart, id, n) }); if (n === 0) toast.success("Removed from cart"); };
  const add = (id) => { setQty(id, 1); toast.success("Added to cart"); };
  return (
    <div className={embedded ? "" : "p-8"}>
      <div className="flex items-start justify-between gap-4 flex-wrap mb-6">
        <div><h1 className={`${embedded ? "text-2xl" : "text-3xl"} font-heading font-extrabold text-slate-900`}>Pages Network</h1><p className="text-slate-500 text-sm">Pages are sold as bundles — pick a meme, edit, lyrical or fan page bundle.</p></div>
        {!embedded && <CartButton />}
      </div>
      {list.length === 0 && <div className="rounded-2xl border border-[#EDEDF0] bg-white p-6 text-slate-600" data-testid="pages-unavailable">Pages Network is currently unavailable. New bundles are being set up — check back soon.</div>}
      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
        {list.map(p => (
          <div key={p.id} className="card p-6" data-testid={`page-package-${p.id}`}>
            <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-pink-500/10 to-orange-500/10 flex items-center justify-center mb-3"><Layers className="w-5 h-5 text-pink-600" /></div>
            <div className="text-xs font-bold uppercase tracking-widest text-slate-500 mb-1">{p.category}</div>
            <div className="font-heading font-bold text-slate-900 mb-2" data-testid={`page-package-title-${p.id}`}>{p.title}</div>
            {p.description && <div className="text-sm text-slate-500 mb-3">{p.description}</div>}
            <div className="flex items-center justify-between py-3 border-y border-slate-100 mb-3">
              <div><div className="text-xs text-slate-500">Credits</div><div className="cm-gradient-text font-mono text-lg font-extrabold" data-testid={`page-package-credits-${p.id}`}>{p.credits.toLocaleString('en-IN')}</div></div>
              {qty(p.id) > 0 && <div className="text-right"><div className="text-xs text-slate-500">In cart</div><div className="font-mono font-bold" data-testid={`page-package-total-${p.id}`}>{(p.credits * qty(p.id)).toLocaleString('en-IN')} credits</div></div>}
            </div>
            {qty(p.id) > 0 ? (
              <div className="flex items-center justify-between"><QtyStepper qty={qty(p.id)} onChange={(n) => setQty(p.id, n)} testid={`page-qty-${p.id}`} /><span className="text-xs text-slate-500">Set to 0 to remove</span></div>
            ) : (
              <button onClick={() => add(p.id)} className="btn-primary w-full justify-center text-xs" data-testid={`add-page-${p.id}`}>Add bundle to campaign</button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
