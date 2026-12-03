import { useEffect, useState } from "react";
import api from "@/lib/api";

const KEY = "cm_cart";
export const EMPTY_CART = { influencers: [], pages: [], channels: {}, draft: {} };
const EMPTY = EMPTY_CART;
const hasItems = (c) => !!c && ((c.influencers || []).length > 0 || (c.pages || []).length > 0);

export const readCart = () => {
  try { return { ...EMPTY, ...JSON.parse(localStorage.getItem(KEY) || "{}") }; } catch { return { ...EMPTY }; }
};

const writeLocal = (c) => {
  localStorage.setItem(KEY, JSON.stringify(c));
  window.dispatchEvent(new Event("cm-cart"));
};

let pushTimer = null;
const push = (c) => {
  clearTimeout(pushTimer);
  pushTimer = setTimeout(() => { if (localStorage.getItem("cm_token")) api.put("/cart", c).catch(() => {}); }, 400);
};

export const writeCart = (c) => { const next = { ...c, updated_at: new Date().toISOString() }; writeLocal(next); push(next); };

let synced = false;
export async function syncCart() {
  try {
    const { data } = await api.get("/cart");
    const local = readCart();
    if (data.updated_at && (!local.updated_at || data.updated_at >= local.updated_at)) writeLocal({ ...EMPTY, ...data });
    else if (hasItems(local)) push(local);
  } catch {}
  synced = true;
  window.dispatchEvent(new Event("cm-cart-synced"));
}

export function clearLocalCart() {
  clearTimeout(pushTimer);
  synced = false;
  localStorage.removeItem(KEY);
  window.dispatchEvent(new Event("cm-cart"));
}

export function useCartSynced() {
  const [ok, setOk] = useState(synced);
  useEffect(() => {
    const on = () => setOk(true);
    window.addEventListener("cm-cart-synced", on);
    if (synced) setOk(true);
    return () => { window.removeEventListener("cm-cart-synced", on); };
  }, []);
  return ok;
}

export function useCart() {
  const [cart, setCart] = useState(readCart);
  useEffect(() => {
    const sync = () => setCart(readCart());
    window.addEventListener("cm-cart", sync);
    window.addEventListener("storage", sync);
    return () => { window.removeEventListener("cm-cart", sync); window.removeEventListener("storage", sync); };
  }, []);
  return { cart, save: writeCart };
}

const infCache = {};
export function useCartInfluencers(ids) {
  const [, bump] = useState(0);
  const key = ids.join(",");
  useEffect(() => {
    const missing = ids.filter(id => !(id in infCache));
    if (!missing.length) { return; }
    Promise.all(missing.map(id => api.get(`/influencers/${id}`).then(r => { infCache[id] = r.data; }).catch(() => { infCache[id] = null; }))).then(() => bump(x => x + 1));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return ids.map(id => infCache[id]).filter(Boolean);
}

let pagesCache = null;
export function usePagePackages() {
  const [list, setList] = useState(pagesCache || []);
  useEffect(() => {
    if (pagesCache) { return; }
    api.get("/pages-packages").then(r => { pagesCache = r.data; setList(r.data); }).catch(() => {});
  }, []);
  return list;
}

let minCache = null;
export function useMinInfluencers() {
  const [min, setMin] = useState(minCache);
  useEffect(() => {
    if (minCache !== null) { return; }
    api.get("/settings/campaign-rules").then(r => { minCache = r.data.min_influencers; setMin(minCache); }).catch(() => {});
  }, []);
  return min;
}

export const influencerBlocked = (count, min) => min !== null && count > 0 && count < min;

export const picksFor = (cart, inf) => {
  const ids = (inf.channel_prices || []).map(c => c.id);
  const sel = ((cart.channels || {})[inf.id] || []).filter(x => ids.includes(x));
  return sel.length ? sel : ids.slice(0, 1);
};

export const cartLines = (cart, infls) => infls.flatMap(i => {
  const p = picksFor(cart, i);
  return (i.channel_prices || []).filter(c => p.includes(c.id)).map(c => ({ ...c, inf: i }));
});

export const channelPicks = (cart, infls) => Object.fromEntries(infls.map(i => [i.id, picksFor(cart, i)]));

export function toggleChannel(cart, inf, chId) {
  const has = cart.influencers.includes(inf.id);
  const cur = has ? picksFor(cart, inf) : [];
  const next = cur.includes(chId) ? cur.filter(x => x !== chId) : [...cur, chId];
  const channels = { ...(cart.channels || {}), [inf.id]: next };
  if (!next.length) { delete channels[inf.id]; return { ...cart, channels, influencers: cart.influencers.filter(x => x !== inf.id) }; }
  return { ...cart, channels, influencers: has ? cart.influencers : [...cart.influencers, inf.id] };
}

export const influencerCounterText = (count, min) => {
  if (min !== null && count < min) return `${count} of ${min} minimum`;
  return `${count} influencer${count === 1 ? "" : "s"}`;
};

export const influencerNeedText = (count, min) => {
  if (min !== null && count > 0 && count < min) return `${count} of ${min} influencers — add ${min - count} more to run this campaign`;
  return `${count} influencer${count === 1 ? "" : "s"}`;
};
