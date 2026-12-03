import { useEffect, useState } from "react";
import api from "@/lib/api";

let cache = null;
let inflight = null;
const subs = new Set();

export function loadAccess(force = false) {
  if (cache && !force) return Promise.resolve(cache);
  if (!inflight || force) inflight = api.get("/admin/me/access").then(r => { cache = r.data; subs.forEach(f => f(cache)); return cache; }).finally(() => { inflight = null; });
  return inflight;
}

export function useAccess() {
  const [a, setA] = useState(cache);
  useEffect(() => { subs.add(setA); loadAccess().catch(() => {}); return () => { subs.delete(setA); }; }, []);
  return a;
}

export const useIsOwner = () => !!useAccess()?.owner;

const ROUTES = [
  [/^(creators|artists|businesses|talent|influencers|rate-review|photo-matching|creator-network|creator-verification|users|people|person|creator-profiles|talent-profiles|rate-requests|phone-review)/, "people"],
  [/^(campaigns|campaign-drafts|brand-collabs)/, "campaigns"], [/^promo-verification/, "promo"], [/^redrafts/, "redrafts"],
  [/^(distribution|free-services)/, "distribution"], [/^show-bookings/, "show_bookings"], [/^(expert-talk|legal-consults)/, "expert_talk"],
  [/^(enquiries|call-requests|queries|calculator-leads|home-leads|business-enquiries|talent-enquiries|requests)/, "leads"],
  [/^(finance|withdrawals|referrals|advances|creator-bonuses)/, "finance"],
  [/^(bundles|paid-services|pricing|calculator-settings)/, "products"],
  [/^(site-settings|page-titles|portfolio|homepage|news|whats-on|legal|notification-templates|countries|service-pages|talent-terms)/, "site"],
  [/^approvals\/mine/, "general"], [/^(team|audit-log|approvals)/, "team"],
];
export const sectionOfRoute = (pathname) => {
  const rel = pathname.replace(/^\/admin\/?/, "");
  return (ROUTES.find(([rx]) => rx.test(rel)) || [null, "general"])[1];
};
export const canView = (a, section) => !!a && (section === "general" || a.view.includes(section));
