import { Link } from "react-router-dom";
import { ShoppingCart } from "lucide-react";
import { useCart, useMinInfluencers, useCartInfluencers, usePagePackages, cartLines, influencerBlocked, influencerNeedText } from "@/lib/cart";

const n = (x) => Number(x || 0).toLocaleString("en-IN");

export function CartSummaryBar() {
  const { cart } = useCart();
  const min = useMinInfluencers();
  const infls = useCartInfluencers(cart.influencers);
  const pkgs = usePagePackages();
  const count = cart.influencers.length;
  if (!count && !cart.pages.length) return null;
  const lines = cartLines(cart, infls.filter(i => cart.influencers.includes(i.id)));
  const pages = cart.pages.map(id => pkgs.find(p => p.id === id)).filter(Boolean);
  const credits = lines.reduce((s, l) => s + (l.credits || 0), 0) + pages.reduce((s, p) => s + (p.credits || 0), 0);
  const blocked = influencerBlocked(count, min);
  return (
    <div className="sticky bottom-4 z-30 mt-6" data-testid="cart-summary-bar">
      <div className="rounded-2xl bg-slate-900 text-white shadow-xl px-4 md:px-5 py-2.5 md:py-3 flex flex-wrap items-center gap-x-3 md:gap-x-5 gap-y-1">
        <ShoppingCart className="w-5 h-5 text-pink-400 shrink-0 hidden md:block" />
        <span className={`text-xs md:text-sm font-bold w-full md:w-auto ${blocked ? "text-amber-300" : ""}`} data-testid="cart-summary-influencers">{influencerNeedText(count, min)}</span>
        <span className="text-xs md:text-sm text-slate-300" data-testid="cart-summary-promos">{lines.length} promo{lines.length === 1 ? "" : "s"}</span>
        {pages.length > 0 && <span className="text-sm text-slate-300" data-testid="cart-summary-pages">{pages.length} page bundle{pages.length === 1 ? "" : "s"}</span>}
        <span className="text-xs md:text-sm font-mono font-bold" data-testid="cart-summary-credits">{n(credits)} credits</span>
        <Link to="/artist/cart" className="btn-primary text-xs ml-auto" data-testid="cart-summary-view">View cart</Link>
      </div>
    </div>
  );
}
