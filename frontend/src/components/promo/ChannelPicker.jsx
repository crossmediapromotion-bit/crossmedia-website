import { Check } from "lucide-react";
import { picksFor, toggleChannel } from "@/lib/cart";

export function ChannelPicker({ inf, cart, save }) {
  const chs = inf.channel_prices || [];
  if (chs.length < 2) return null;
  const inCart = cart.influencers.includes(inf.id);
  const picked = inCart ? picksFor(cart, inf) : [];
  return (
    <div className="mb-3" data-testid={`inf-channels-${inf.id}`}>
      <div className="text-xs text-slate-400 mb-1">Book on</div>
      <div className="flex flex-wrap gap-2">
        {chs.map(c => {
          const on = picked.includes(c.id);
          return (
            <button key={c.id} type="button" onClick={() => save(toggleChannel(cart, inf, c.id))} aria-pressed={on}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold transition-colors ${on ? "border-pink-400 bg-pink-50 text-pink-700" : "border-[#EDEDF0] bg-white text-slate-700 hover:border-pink-200"}`}
              data-testid={`inf-channel-${inf.id}-${c.id}`}>
              {on && <Check className="w-3 h-3" />}{c.platform}<span className="font-mono">{c.credits?.toLocaleString("en-IN")} credits</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
