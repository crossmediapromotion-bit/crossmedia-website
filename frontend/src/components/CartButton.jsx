import { Link } from "react-router-dom";
import { ShoppingCart } from "lucide-react";
import { useCart, useMinInfluencers, influencerBlocked, influencerCounterText } from "@/lib/cart";

export const CartButton = () => {
  const { cart } = useCart();
  const min = useMinInfluencers();
  const n = cart.influencers.length;
  const blocked = influencerBlocked(n, min);
  return (
    <Link to="/artist/cart" className="btn-primary text-sm" data-testid="cart-button">
      <ShoppingCart className="w-4 h-4" />
      <span>Cart</span>
      {(n > 0 || cart.pages.length === 0) && (
        <span className={`text-[11px] font-bold px-2 py-0.5 rounded-full ${blocked ? "bg-white/25" : "bg-white text-pink-600"}`} data-testid="cart-influencer-counter">
          {influencerCounterText(n, min)}
        </span>
      )}
      {cart.pages.length > 0 && <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-white text-pink-600" data-testid="cart-pages-counter">{cart.pages.length} bundle{cart.pages.length === 1 ? "" : "s"}</span>}
    </Link>
  );
};

export const MinInfluencerHint = ({ count, className = "" }) => {
  const min = useMinInfluencers();
  if (!influencerBlocked(count, min)) return null;
  return <div className={`text-xs text-slate-500 ${className}`} data-testid="min-influencer-hint">Add at least {min} different creators to run a campaign. One creator booked on several channels counts as one influencer.</div>;
};
