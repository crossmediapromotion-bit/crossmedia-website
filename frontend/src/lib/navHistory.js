const KEY = "cm_nav_hist";
const read = () => { try { return JSON.parse(sessionStorage.getItem(KEY) || "{}"); } catch { return {}; } };
const idx = () => (typeof window.history.state?.idx === "number" ? window.history.state.idx : null);

export function recordNav(loc) {
  const i = idx();
  if (i === null) return;
  const h = read();
  h[i] = loc.pathname + loc.search;
  try { sessionStorage.setItem(KEY, JSON.stringify(h)); } catch {}
}

export function previousPath() {
  const i = idx();
  if (i === null || i < 1) return null;
  return read()[i - 1] || null;
}

const EXACT = {
  "/artist": "Dashboard", "/artist/services": "More Services", "/artist/influencer-marketing": "Influencer Marketing",
  "/artist/wallet": "Credit Wallet", "/artist/refer": "Refer & Earn", "/artist/campaigns": "My Campaigns",
  "/artist/find-talent": "Find Talent", "/artist/talent-profile": "My Talent Profile", "/artist/show-bookings": "Show Bookings",
  "/artist/cart": "Campaign Cart", "/artist/notifications": "Notifications", "/artist/billing": "Billing details",
  "/artist/custom-proposal": "Custom Proposal", "/artist/invoices": "Invoices", "/artist/talk-to-us": "Talk to Us",
  "/artist/notification-settings": "Notification settings",
  "/artist/services/free-distribution": "Distribution", "/artist/services/expert-talk": "Expert Talk",
  "/artist/services/media-pitching": "TV & Radio Pitching",
  "/artist/services/legal-resources": "Legal Resources", "/artist/services/mgmt-360/apply": "360° Artist Management",
  "/creator": "Dashboard", "/creator/opportunities": "Opportunities", "/creator/drafts": "My Drafts", "/creator/earnings": "Wallet",
  "/creator/bonus-rules": "Bonus rules", "/creator/profile": "My Profile", "/creator/bonus-activity": "Bonus activity",
  "/admin": "Dashboard", "/admin/campaigns": "Campaigns", "/admin/advances": "Advances & Rates", "/admin/users": "Users",
  "/admin/campaign-drafts": "Campaign Drafts", "/admin/finance": "Finance",
};
const PATTERNS = [
  [/^\/artist\/services\/[^/]+\/packages$/, "Packages"],
  [/^\/artist\/campaigns\/[^/]+$/, "Campaign"],
  [/^\/admin\/campaigns\/[^/]+$/, "Campaign"],
];

export function labelFor(path) {
  const p = (path || "").split("?")[0].replace(/\/$/, "") || "/";
  if (EXACT[p]) return EXACT[p];
  const hit = PATTERNS.find(([re]) => re.test(p));
  return hit ? hit[1] : null;
}
