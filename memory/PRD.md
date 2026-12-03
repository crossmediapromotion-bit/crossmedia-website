<!-- 2026-10-21 latest: see bottom section "2026-10-21 — Creator rules, promo lifecycle, cancel/replace, My Profile" -->

# Cross Media Platform — PRD

## Original Problem Statement
Complete music & entertainment ecosystem connecting Artists/Labels, Creators/Influencers, B2B/Enterprise clients, and Admins. Four RBAC dashboards, graded credit-economy engine, influencer marketplace, pages marketplace, campaign briefs & drafts, delivery tracking.

## Personas & Dashboards
- **Artist / Label** — creates campaigns, funds via credits, reviews drafts.
- **Creator / Influencer** — receives briefs, uploads drafts, earns payouts.
- **B2B / Enterprise** — books custom proposals & retainer services.
- **Admin** — full-platform ops, influencer database, verification, credits, pricing.

## Core Modules
- Credit Economy + Graded Credit Engine (Stripe test mode + PDF invoicing).
- Campaign Drafts, Campaign Briefs, Influencer Marketplace, Creator Verification, Show Bookings (Phase 1 + 2).
- **Free Services Hub**: Distribution / Expert Talk / Media Pitching / Free Artist Audit / Legal Resources.
- **Brand Collabs** (Live) + **News & Events** feed + admin queue.
- Signup Protection (reCAPTCHA v3 + honeypot + rate limit).

## 2026-10-14 — Signup chooser copy + icons
- /signup headline "Music doesn't travel on its own." / gradient "That's the part we do.", sub-line "Which one describes you?". Tab title "Create your account — Cross Media", og/description set via setPageMeta (client-side).
- Card icons in a #FDEBF1 48px tile: Mic (Artist), Building2 (Business), custom phone+play SVG (Creator). Cards are equal height, lift with a #E0245E border on hover, and the tile deepens on focus.


## 2026-10-14 — Referral leaderboard, creator exclusion, Creator Wallet (Earnings + Bonus) & Withdrawals
- Admin-only referral leaderboard (month picker, CSV) in /admin/referrals. Referrals are for artist/business only: creators get no code and no sidebar item; /artist/refer → /creator/refer shows "Not available for creator accounts".
- Creator wallet (`creator_wallet_core.py`, `creator_wallet_routes.py`): two separate balances, Earnings (min withdrawal, default ₹500) and Bonus (threshold, default ₹5,000). Welcome bonus ₹1,000 on email verification. 9 bonus rules plus deductions, all admin-set in INR. Fixed admin rate table; INR, local amount and rate are locked per ledger row (`creator_wallet_ledger`, immutable). Never below zero. Earnings are added by hand (auto-credit switch off, hooked into draft approval).
- Withdrawals (`payout_routes.py`, `payout_requests`, `payout_details`): payout details per country (IN: UPI/bank + IFSC lookup + PAN + PAN image; others: IBAN/sort/routing/transit/BSB + SWIFT + photo ID). Re-entry checks, EXIF stripped, private docs behind 5-minute signed links. Money is held in Processing, one open request per wallet, Requested→Under review→Approved→Paid/Rejected, cancel, 24h lock after details change, duplicate UPI/account flag, emails and notifications, admin queue with counter, filters and approved CSV.
- No real payout rail: "Mark as paid" is manual. Demo creator balances reset to 0.
- Hard-coded preview URL fallbacks replaced with SITE_URL. robots.txt and sitemap.xml added.
- GO-LIVE BLOCKED: crossmedianetworks.com DNS still points at the Hostinger parked page (2.57.91.91). The user will add the Emergent DNS records, then ask for deploy.
- Backlog: deploy after DNS; real payout rail (Razorpay X/Cashfree); automated bonus detection (on-time/HD); WhatsApp alerts; B2B proposal checkout.


## 2026-10-14 — Signup split + Referral Program
### Signup (3 separate pages)
- `/signup` = chooser only (3 cards + "Already have an account? Log in"). `/get-started` and `/signup/enterprise` redirect. Header Get Started → `/signup`.
- `/signup/artist` | `/signup/business` | `/signup/creator`: own heading, own "About…" block, own submit label, no chooser; small "Signing up as something else? Start over" link.
- Country dropdown removed; country derived from phone picker (+1 → required "United States or Canada?" radio). Backend derives country from phone (signup_routes.build_profile).
- Google button carries page type (artist/business/creator); completion page hides chooser when intent known.
### Referral Program (`backend/referral_routes.py`, `/artist/refer`, `/admin/referrals`)
- 8-char code per account (no O/0/I/1/L), generated at signup + startup backfill. Links: SITE_URL env (backend emails), window.origin (browser).
- ?ref → cookie `cm_ref` 30 days → prefilled "Referral code (optional)"; locked at signup (incl. Google completion).
- New user credits on email verification; referrer credits on first credit purchase (hook in `_grant_credits_if_paid`). Amounts snapshotted per referral; settings `db.settings{id:"referral"}`: enabled, new_user_credits(5), referrer_credits(50), monthly_cap(20).
- Anti-abuse: own code, duplicate phone/email (gmail-normalised), one reward per person, same IP/device (X-Device-Id) → pending_review, over cap → pending_review. Admin approve/reject, mark refunded/chargeback (auto-reversal + log), manual credit/reversal with note.
- Emails: referrer on signup + on earn (amount+balance), new user on welcome credits.
- NOTE: no Stripe refund webhook exists; reversal triggers when admin marks the payment refunded/charged back.
- www→bare domain 301 + HTTPS: configure at domain/DNS level on deployment.


## Feb 2026 — Lead Capture + WhatsApp + Calculator + Legal Templates upload (this session)

### Public Lead Capture (Enquiries)
- Homepage: 2 CTA cards below hero — "Have a Song?" / "Need Promotion?" (dark band with magenta→orange gradient).
- Quick Enquiry Modal (2-step): step 1 = name + phone (country-code) + who-you-are + services; step 2 = budget-range + email + song/link/stage/message. Step 1 alone creates a **Partial** lead, so drop-offs are still captured. Logged-in users skip step 1.
- Honeypot + rate-limit + reCAPTCHA v3 on all public POSTs. On success, confirmation with response-time text + WhatsApp CTA. Visitor confirmation email if email provided.
- Additional entry points: Services detail cards ("Get a Custom Plan"), Pricing page CTA, sticky mobile bottom bar after hero scroll, Contact form, Calculator page.
- Source tracking captures entry_point, page_url, referrer, and UTM params in structured fields.
- Duplicate detection: same phone within 30 days → linked_prior_id set (both records survive per user preference).
- Contact page now writes to unified enquiries collection with entry_point="Contact Page" via the same protected `/api/public/enquiries` endpoint.

### Admin: Enquiries (`/admin/enquiries`)
- One inbox with list, counters (today/week/conversion rate/WA today/WA 7d), search by name or phone digits, filters by status/service/budget/entry.
- Statuses: Partial / New / Contacted / Qualified / Proposal Sent / Won / Lost (with reason).
- Assign to admin user, append internal notes (audit trail), CSV export, click-to-call and click-to-WhatsApp on every row, duplicate flag.
- "Log a WhatsApp enquiry" button records manual leads with entry_point="WhatsApp Manual" and source="whatsapp".
- New enquiries send email + in-app notif to all admins. Partial leads batched (daily digest).

### Public WhatsApp Button + Tracking
- Floating FAB at bottom-right on every public page, pulses first time, tooltip on desktop, sits above sticky mobile CTA. Green dot inside business hours.
- Primary/secondary numbers editable + routing mode: `primary` or `roundrobin`. Round robin persists last-used index in `db.settings`.
- Prefills page-aware (home/services/pricing/show_bookings/free_services/calculator) with `{service}` placeholder support — all editable.
- Business hours: days + open/close time + tz offset — editable. `in_hours` flag returned on `/api/public/site-settings`.
- Every click logged to `db.whatsapp_clicks` with page, UTM, referrer, IP, UA, number.
- Admin sees today/week/total and by-page counts.

### Music Marketing Calculator (`/calculator`)
- Public page: budget slider (Rs. 10K–5L) + 4 quick chips + custom input; goal, release-stage, language.
- Output: horizontal allocation bar + per-service card with % share, ₹ amount and deliverable **range** (never a fixed number), estimated reach range, duration range, and highlighted "Included free" row (Rs. 0).
- Below-min-budget path shows honest nudge instead of a fake plan.
- CTAs: Get this plan from our team (opens QuickEnquiry with prefill, entry_point="Calculator"), Download PDF (asks name+phone first — entry_point="Calculator PDF"), and for logged-in artists "Build in Campaign Cart".
- Admin panel `/admin/calculator-settings`: min-viable budget + message + fallback service, reach multiplier range, disclaimer text, allocation JSON (per goal × stage), change_log.
- Every calculation persisted in `db.calculator_saves` (buckets/goals stats endpoint).

### Legal Templates (18 DOCX)
- 18 template files uploaded from user artifacts, mapped by order 0..17 to titles and descriptions per user spec.
- Categories in order: Collaboration (6) / Release & Rights (5) / Production & Shoots (4) / Promotion (3).
- Artist page rewritten: search + category filter, per-card DOCX/Free tag + file size + Download + Preview (inline browser open), Download-all-as-zip.
- Files stay plain .docx — never converted, watermarked or modified.
- Disclaimer shown near top and above "Download all" (also printed inside every file).
- Download count + preview count tracked. `last_reviewed` field ready for admin.
- Admin `/admin/legal-categories` CRUD endpoints for future category management.

## Public API additions
- `GET /api/public/site-settings` · `POST /api/public/whatsapp-clicks` · `GET /api/public/calculator/config` · `POST /api/public/calculator/calc` · `POST /api/public/calculator/pdf` · `POST /api/public/enquiries/step1` · `POST /api/public/enquiries/step2` · `POST /api/public/enquiries`
- `GET /api/free-services/legal-templates/{tid}/preview` · `GET /api/free-services/legal-templates.zip` · `POST /api/free-services/legal-templates/{tid}/track-download` · `GET /api/free-services/legal-categories`

## Admin API additions
- `GET/PUT /api/admin/site-settings` · `GET /api/admin/whatsapp-stats`
- `GET /api/admin/enquiries` (+filters) · `PATCH /api/admin/enquiries/{eid}` · `GET /api/admin/enquiries/export.csv` · `POST /api/admin/enquiries/whatsapp-log`
- `GET/PUT /api/admin/calculator/config` · `GET /api/admin/calculator/stats`
- `GET /api/admin/legal-categories` + POST / PUT / DELETE

## Data Models
- `enquiries`: `{id, name, phone, phone_digits, i_am_a, services_wanted, budget_range, email, song_name, song_link, release_stage, message, entry_point, page_url, referrer, utm, status, assignee, lost_reason, linked_prior_id, notes[], recaptcha_score, created_at, updated_at}`
- `whatsapp_clicks`: `{id, page, page_key, service_name, number, utm, referrer, ip, user_agent, created_at}`
- `calculator_saves`: `{id, budget, goal, release_stage, language, plan, logged_in, converted_to_enquiry_id, utm, created_at}`
- `settings.site_settings`: `{whatsapp:{primary,secondary,mode,rr_index}, hours:{days[],open,close,tz_offset_min}, prefills, enquiry:{response_time_text,…}}`
- `settings.calculator_config`: `{min_viable_budget, min_viable_message, min_viable_service, disclaimer, duration_days, reach_per_rupee, allocation, free_included, change_log[]}`
- `legal_categories`: `{id, name, order, hidden}`
- `legal_templates`: existing + `{download_count, preview_count, last_reviewed}`

## Feb 2026 (session 2) — Services restructure + Detail pages + Request a Call

### PART A — Nav & Services page restructure
- Public nav trimmed to: **Our Services · Pricing · About Us · Contact Us**. Removed "Free Services" and "Calculator" from the header/mobile drawer.
- `/free-services` now redirects to `/services#free-with-every-account`.
- `Services.jsx` refactored to fetch from `/api/service-pages` and always render the "Free with Every Account" group first (5 free cards) above paid categories. Filter (All/Free/Paid) preserved.
- Each service card shows a single primary "Learn More" button that opens a detail page.

### PART B — Service detail pages
- New route `/services/:slug` (`ServiceDetail.jsx`) renders 8 sections: header (name/one-liner/FREE-pill or credit-price), What this is, How it works (numbered), What you get (bullets), Who this is for, Good to know (amber), FAQ (accordion), Request-a-Call CTA block.
- All content is DB-driven from `db.service_pages` — no hardcoded copy. Seeded 5 free services with the exact copy provided by user + auto-backfilled paid services from `db.services` with default sections.
- Admin panel `/admin/service-pages` — collapsible per-page editor with plain fields + JSON textareas for steps/benefits/faq/cta. Everything editable, including CTA type/label/enabled flag.

### PART C — Request a Call
- New reusable `RequestCallModal.jsx` (name + phone + preferred-time slot + email + message) with reCAPTCHA + honeypot + rate limit.
- Endpoint: `POST /api/public/request-call` — dedupe blocks same slug+phone within 24h with 409.
- Requests feed into the unified enquiries queue with `entry_point="Request a Call"`, `service_slug` and `service_name` structured fields, plus `preferred_time`.
- Response-time text (admin-editable via Site Settings) shown on confirmation with WhatsApp CTA.

### New API endpoints
- `GET /api/services/{slug}` · `GET /api/service-pages` · `GET/PUT /api/admin/service-pages` · `POST /api/public/request-call`

### iter_7 minor fixes carried in
- Escaped user regex on `/api/admin/enquiries?q=` search to prevent 500s on regex metachars.

## Feb 2026 (session 3) — Services consolidation + Distribution & Expert Talk rebuilds

### Consolidation
- Artist sidebar: "Free Services" item removed. Old `/artist/free-services*` routes redirect to `/artist/services` equivalents. `_shared.jsx` back link + dashboard `FREE_SERVICE_CARDS` point at new routes.
- `/artist/services` rewritten: "Free with Every Account" group first (5 cards, FREE ribbon, Free Distribution hero), paid categories below, All/Free/Paid filter. Cards → `/artist/services/:slug`.
- New `/artist/services/:slug` route (`pages/artist/ServiceDetail.jsx`): free slugs render dedicated artist pages; paid slugs render DB-driven detail with Order Now + Request a Call.
- Admin nav gains "Distribution" and "Expert Talk" panels.

### Free Distribution rebuild (artist + admin)
- Artist: hero live release preview (artwork/title/artist live-update; Spotify view / JioSaavn view tabs, neutral styling), "150+ platforms" chip strip + full-list modal (admin-editable), 3-column Transparent Royalties, 6-section form (Release Details / Audio / Artwork / Credits / Profiles / Terms) with per-section validation, progress bar, localStorage draft autosave, audio upload (WAV/MP3 ≤100 MB, inline player), artwork upload (3000×3000 square validation + rules checklist + rights checkbox), repeatable credits, "Releasing independently" label shortcut, ℗/© auto-prefill.
- Post-submit: status stepper Submitted → Under Review → Approved → Delivered → Live, Needs Fixing w/ admin reason + targeted re-upload + Resubmit, platform live tracker + live links.
- Royalty Reports tab: per-release reports (period/streams/earnings), payout badges, CSV/PDF download, admin-editable empty message.
- Admin `/admin/distribution`: filters, full metadata view, audio player + artwork, per-platform status + live URLs, status-change artist notifications (in-app + email), royalty report upload, metadata CSV export, Platforms & Content tab.

### Expert Talk rebuild (artist + admin)
- Artist: grouped topic dropdown (5 groups, 24 topics, admin-editable), 2 optional extra topics, collapsible project context, day chips (Mon–Sat; Sunday greyed "Closed"), time-slot chips + Anytime (IST note), Call/WhatsApp/Google Meet, guided placeholder, response-time banner. Confirmation echoes selections + WhatsApp button. One open request at a time; open card shows status, scheduled time, admin summary + "Cancel and submit a new request".
- Admin `/admin/expert-talk`: topic counts, filters (topic/status/day/date/search), click-to-call/WhatsApp, statuses New/Scheduled/Completed/Could Not Reach/Closed, scheduled date-time (notifies artist), written summary, assignee, CSV export, Topics & Hours config tab.

### New endpoints
- Artist: `GET /artist/distribution/config`, `GET/POST/PATCH /artist/distribution/requests[/...]`, `/audio`, `/artwork`, `/resubmit`, `/reports/{idx}`; `GET /artist/expert-talk/config`, `GET/POST /artist/expert-talk/requests`, `/cancel`.
- Admin: `GET/PUT /admin/distribution/config`, `GET/PATCH /admin/distribution/requests`, `/royalty-report`, `/export.csv`; `GET/PUT /admin/expert-talk/config`, `GET/PATCH /admin/expert-talk/requests`, `/stats`, `/requests.csv`.
- Config in `db.settings` (`distribution_config`, `expert_talk_config`).

## Feb 2026 (session 4) — Paid service cards reverted to Get Started + per-service CTA mode

- New `cta_mode` field on every `db.service_pages` doc: `learn_more` (detail page) or `get_started` (login/signup). Backfilled at startup in `_seed_service_pages`: free → learn_more, paid → get_started.
- Public `/services`: free cards unchanged (Learn More → `/services/:slug`). Paid cards are no longer links — primary **Get Started** (logged-out → `/get-started`; logged-in artist → `/artist/services/:slug`; other roles → their dashboard) + secondary **Request a Call** opening `RequestCallModal` with slug + service name.
- Public `/services/:slug` for a paid page with `cta_mode=get_started` now redirects to `/services` (paid detail pages no longer publicly reachable; docs kept in DB so admin can re-enable).
- Admin `/admin/service-pages`: per-service "Card button (CTA mode)" toggle (Learn More ↔ Get Started), saved via `PUT /api/admin/service-pages/{slug}` (`cta_mode` added to allowed fields). Shown in each row subtitle.
- Pricing page: added "Request a Call" button next to "Get a Custom Plan" — opens RequestCallModal with slug `pricing`, service name "Credit Packages" (feeds the same enquiries queue).
- Verified: cta_mode defaults correct on all 20 service pages; admin toggle persists and reflects publicly; logged-out Get Started → /get-started; paid slug redirect → /services; free detail pages unchanged; Request a Call modal opens from paid cards and Pricing with service name.
- Note: frontend dev-server hot reload stopped picking up edits after a supervisor restart — needed one extra `supervisorctl restart frontend` to compile new changes. If UI changes don't appear, restart frontend and grep the served bundle (`curl localhost:3000/static/js/bundle.js | grep <testid>`).

## Oct 2026 (session 5) — Homepage hero rewrite (one-stop platform)

- New `components/HeroEcosystem.jsx` replaces the old three-reel hero in `Home.jsx`. White bg; treatment contained to the right ecosystem area only.
- **Badge row**: Pill 1 (dark #15151B) with animated orange equaliser bars + chip rotating every 4s across 4 live stats from `GET /api/public/hero-live` (campaigns running / reels this week / songs this month / campaigns delivered — all real DB counts, nothing hardcoded). Pill 2 (light) with pulsing green dot showing unique visitors (weekly default), driven by `POST /api/public/track-visit` pings from `RouteTracker` in App.js (anonymous localStorage visitor id, 20s throttle, admin routes excluded). Admin can switch mode (weekly/monthly/live) + set a hide threshold for live mode in Homepage Studio.
- **Headline** 3 lines, gradient (#A21CAF→#E0245E→#F26B3A) on line 3, all admin-editable. Sub-headline + Start Free / Explore Services buttons + 3 admin-editable stats (1080+ Artists · 5000+ Creators · 4500+ Campaigns).
- **Ecosystem orbit** (desktop ≥xl): 660x600 stage, center artist card (244x250, rounded 26) with user's attached photo (uploaded to object storage via `POST /api/admin/homepage-content/hero-photo`, served public at `/api/public/hero-photo`, admin-replaceable; dark gradient + silhouette fallback), 6 service cards at fixed anchors, SVG dotted connectors that turn gradient on card hover, soft organic blob (irregular border-radius, 3 layered radial gradients, faint inline-SVG waveforms/eq-bars/notes ≤30% opacity, 12s drift morph). Each icon a custom inline SVG in a #FDEBF1 tile. Card float animations staggered; `prefers-reduced-motion` kills all motion.
- **Responsive**: below xl, center card first then 6 cards in 2/3-col grid; mobile drops connectors/blob/floats. Badges wrap. No horizontal overflow at 390px. Both badge pills locked to 29px height so they sit level.
- **Admin**: Homepage Studio gained visitor-pill config, hero photo upload (with preview), 6-card editor (title/detail/icon/link), headline line 3, and the 3 hero stats. Old reach baseline fields removed.

### Oct 2026 (session 5c) — Hero pills switched to admin-typed figures (no live counting)
- `GET /api/public/hero-live` no longer counts anything from the DB — every figure is an admin-typed field: `hero_pill1_states` (4 states, each label + number + unit + show/hide toggle; defaults NOW RUNNING 58 campaigns · THIS WEEK 756 creator reels posted · THIS MONTH 183 songs released · DELIVERED 4,528 campaigns), `hero_rotate_seconds` (default 4), `hero_pill2_number` (default 1426), `hero_pill2_text`, `hero_pill2_visible`.
- Empty/zero/hidden states drop out of rotation; if none qualify, DELIVERED 4,528 is the built-in fallback so the dark pill is never empty. Empty pill 2 number hides the whole pill.
- Frontend `LivePill`: 300ms cross-fade + smooth width animation (JS width tween) between states; numbers rendered with comma separators (`toLocaleString`), never a plus sign. `VisitorPill`: static, never rotates, green dot with 3.5px ring pulsing on a 2s loop. `prefers-reduced-motion` stops the equaliser bars, the dot pulse and the rotation (pill 1 freezes on state 1) — CSS media query for bars/dot, `matchMedia` gate for rotation.
- Admin Homepage Studio: thresholds/windows card replaced with a "Hero Pills" editor — 4 state rows (label, number, unit, show toggle) + rotation interval + pill 2 number/wording/show toggle.
- The old `track-visit` pings still run (data retained) but pill 2 no longer reads them.
- Verified: default states render 58/756/183/4,528 + "1,426 artists visited this week"; hiding a state and editing a number round-trip through admin; empty pill 2 number hides it; both pills level at 29px; rotation cross-fades to state 2 after 4s.
- **Minimum display thresholds** per hero metric (admin-editable in Homepage Studio): NOW RUNNING ≥50, THIS WEEK reels ≥1000, THIS MONTH songs (admin default 0), visitors ≥1500. DELIVERED campaigns has NO minimum and is always in the rotation (cumulative → never empty, never small). A metric is also skipped while its real figure is zero — the pills never show 0, blank, dash or skeleton; pill 1 renders only after live data arrives.
- **Rolling windows, all admin-editable**: reels (default 7d), songs (default 30d), visitors (default 7d) + rotation interval (default 4s). `hero-live` returns `rotate_seconds`; LivePill honours it. NOW RUNNING counts campaigns whose status is NOT completed/cancelled/closed/delivered; DELIVERED = baseline + completed campaigns; songs = distribution requests marked live/delivered in window; reels = campaign deliveries with live_link in window.
- **Card 6** renamed "Editorial & UGC Playlisting", no detail line; Spotify name removed.
- **Centre card**: royalty line removed; only "You stay / at the centre" 18px from bottom on a 60%-black base. New artistic fallback scene (deep plum gradient, warm spotlight beam, magenta rim glow, rim-lit singer-with-mic silhouette, bokeh dots, faint equaliser strip) — pure CSS/SVG.
- Verified: threshold filtering both directions, DELIVERED always present, visitor pill hides <1500 and shows when threshold lowered, admin window/rotation round-trip, no zeros in pills.
- **"800B+ Total Reach" removed everywhere**: backend no longer computes `stat_reach`; SuccessStories stats row is now 2-up.
- No hero video anywhere; blob artwork is pure CSS/inline SVG.

### Feb 2026 (session 4f) — Talent Directory auto-popup, consent versioning & contact preferences

- **Popup trigger**: `GET /artist/talent-popup/status` — shows when artist + (`talent_listing_consent` from email signup OR `auth_provider="google"`) + no pending/live/rejected profile + `talent_popup_dismissals < 3`. `POST /artist/talent-popup/dismiss` increments. Rendered in `ArtistLayout` so it appears right after Google completion or email signup, and re-appears on later sign-ins up to 3 skips. Artist-only (never creator/enterprise).
- **Popup** (`components/TalentDirectoryPopup.jsx`): scrollable modal, "Get discovered by other artists", prefilled name/photo/email/phone/city, 4 sections (roles w/ singer gender, details, work credits, availability), full terms text in a scrollable box (fetched from `/talent-terms/current`), 2 unticked checkboxes, unselected 3-option contact preference. "List Me" creates profiles → `pending_review`; post-submit step offers voice-sample (MP3/WAV ≤10MB, existing audio endpoint) and photo upload (new `POST /artist/talent-profile/{tid}/photo` → object storage, served via `GET /talent-photo/{tid}`; FindTalent prefixes `/api` paths with backend URL).
- **Consent versioning**: `talent_terms_versions` (v1 seeded, admin can publish new versions at `/admin/talent-terms` — publishing deactivates the old). Acceptance recorded in `talent_consents` log + `users.talent_directory_consent` snapshot: version, exact time, IP (X-Forwarded-For aware), contact preference.
- **Contact preferences** (`share_directly` / `ask_each_time` / `never_share`) honored in the enquiry flow: admin sets enquiry → `connected`; share_directly notifies the artist with phone+email; ask_each_time creates a `talent_contact_requests` doc + notifies the talent, who approves/declines from My Talent Profile; never_share = today's team-mediated behavior. `GET /talent-enquiries` only attaches `talent_contact` when allowed. `_talent_public` strips phone/whatsapp/email/contact_preference from directory responses.
- **My Talent Profile**: consent card (accepted version + date + "Read current version" modal) + live preference editor + pending contact-sharing requests with Approve/Decline. Pause/Delete per profile unchanged.
- New neutral category **vocalist** added (singers who prefer not to state gender) — added to TALENT_CATEGORIES, FindTalent tabs, admin Talent labels, min-ready checklist.
- Fixed bug found in testing: pymongo `insert_one` mutates the dict with `_id`; the consent snapshot excluded `id` but not `_id`, breaking JSON serialization of login responses. Now excludes both; existing doc repaired.

### Feb 2026 (session 4e) — Paid Services Suite (Reels & Design, Creative Studio expansion, 360° Management)

Full scope shipped end-to-end, verified via curl on every path (checkout → brief → my-orders → admin queue → package pause → 360° apply → admin config edit).

**Groups reordered** to the user's exact 11-group list (Free · Music Marketing · Paid Ads · Spotify Playlisting · Reels & Design Studio · Creative Studio · AI Production Studio · YouTube Growth · Movie Marketing · Rights & Royalties · 360° Artist Management).

**Reels & Design Studio (new group, position 5)** — all "packages" cta_mode, instant credit checkout:
- Reels Editing (Single / 5-pack "MOST POPULAR" / 10-pack)
- Poster & Artwork (moved out of Creative Studio; existing `creative_posters` slug + orders preserved; new label "Poster & Artwork"; Single Poster + Poster & Artwork Pack)
- Thumbnail Design (Single / Pack of 5 "MOST POPULAR")
- YouTube Cover Art & Channel Branding (Banner + profile + end-screens pack)

**Creative Studio (position 6, expanded)** — mixed CTA per user's spec:
- Album Visualisers (existing, unchanged) — packages
- Music Video Editing (new) — packages
- YouTube Channel Setup (new) — packages
- YouTube Channel Management (new, monthly retainer) — request_call
- Logo Design (new) — packages
- Brand Identity Pack (new) — packages
- Artist Press Kit (new) — packages

**360° Artist Management (position 11, band render, no card grid)** — full-width gradient band with `Mgmt360Band.jsx` on public + artist Services pages. Copy, price, base-tier bullets, footer note and button label all admin-editable from `/admin/paid-services → 360° Copy & Price`. Hero note "Starting from Rs. 30,000 / month" (INR, not credits). Application form at `/artist/services/mgmt-360/apply` → admin queue. Status flow **Applied → Under Review → Call Scheduled → Onboarded / Not a Fit** with admin note visible to applicant. No credits deducted at any step.

**New backend collections & endpoints**
- `service_packages` (14 seeded) — `slug`, `service_slug`, `name`, `badge`, `credits`, `delivery_days`, `revisions`, `scope[]`, `instant_checkout_enabled`, `monthly_order_cap`, `sort_order`.
- `service_orders` — `service_slug`, `package_id`, `package_snapshot`, `credits_charged`, `status` (paid_pending_brief → brief_submitted → in_progress → delivered / cancelled), `brief`, timestamps.
- `mgmt_applications` — with statuses above + `call_scheduled_at` + `admin_note`.
- `settings.mgmt_360_config` — copy & price.
- Public: `GET /paid-services/{slug}/packages`, `GET /mgmt-360/config`.
- Artist (auth): `POST /artist/paid-services/checkout` (deducts bonus-first then purchased credits, 402 if insufficient, blocks paused packages and monthly-cap overruns), `POST /artist/paid-services/orders/{id}/brief`, `GET /artist/paid-services/orders`, `GET /artist/paid-services/orders/{id}`, `POST /artist/mgmt-360/apply` (one open application at a time), `GET /artist/mgmt-360/status`.
- Admin: `GET /admin/service-packages`, `PUT /admin/service-packages/{id}` (edit any field + capacity guard toggle + monthly cap), `GET /admin/service-orders?service_slug&status_filter`, `PUT /admin/service-orders/{id}`, `GET /admin/mgmt-360/applications`, `PUT /admin/mgmt-360/applications/{id}`, `PUT /admin/mgmt-360/config`.

**Capacity guard**: `instant_checkout_enabled=false` on a package causes the artist card to show "Currently at capacity — Request a Call" (RequestCallModal with the correct service name) instead of "Order Now". `monthly_order_cap>0` enforces a 30-day cap on non-cancelled orders per package at checkout time.

**Frontend routes added**
- `/artist/services/:slug/packages` → `PackageSelect.jsx` (package list, credit-balance chip, confirm dialog, "Not enough credits" fallback → Buy Credits, Request a Call footer)
- `/artist/services/:slug/order/:orderId` → `OrderBrief.jsx` (post-payment brief with footage links, references, mood, deadline)
- `/artist/my-orders` → `MyPaidOrders.jsx` (status pills, jump-to-brief for pending)
- `/artist/services/mgmt-360/apply` → `Mgmt360Apply.jsx` (application form + status tracker)
- `/admin/paid-services` → `PaidServices.jsx` with 4 tabs: Packages editor, Orders queue with status change, 360° Applications queue with call-time picker + admin note, 360° Copy & Price editor.

**Artist sidebar**: added "My Orders". **Admin sidebar**: added "Paid Services".

Migration marker `paid_services_v3` guards the seed so re-runs are idempotent. `admin_update_package` renamed to `admin_update_service_package` to avoid clash with an earlier add-on pricing endpoint. Order-list `status` query param renamed to `status_filter` to avoid shadowing the stdlib `status` import.

### Feb 2026 (session 4d) — Free-service copy trimmed & Google Sign-In added

**Part A — Shortened free-service detail pages**
- Backend seed `FREE_SERVICE_PAGES` rewritten with the user-approved short copy (one-line `what_this_is`, ≤4-word step titles, 5–8 word bullets, tighter FAQ ≤4). `who_this_is_for` removed from all 5. Migration `_seed_free_service_copy_v2` (marker `free_service_copy_v2`) overwrites the fields on every deploy and `$unset`s `who_this_is_for` on existing docs.
- TV & Radio Pitching detail page: no generic How/What sections (empty arrays) — the standard block is followed by the shorter two-option cards. `MediaPitchingOptions.jsx` bullets tightened to the user's copy ("Pitched to TV, radio, press and blogs" / "Each station decides in-house" / "No cost to you" and "Airplay is their decision. We cannot promise it.").
- All copy remains editable from `/admin/service-pages` (unchanged).

**Part B — Google Sign-In (Emergent-managed Google Auth)**
- Followed `integration_playbook_expert_v2` playbook (saved to `/app/auth_testing.md`). Backend calls Emergent's `/auth/v1/env/oauth/session-data` with the session_id (never from frontend).
- Backend user record gains: `auth_provider` ("email" | "google" | "both"), `google_sub`, `google_linked_at`, `profile_photo` (populated from Google picture on first login if not already set), `pending_completion`, `pending_intent_role`, `completed_at`. Existing 19 users backfilled as `email` via `_seed_auth_provider_backfill`.
- Endpoints:
  - `POST /api/auth/google/session` — exchanges session_id, upserts user, **links** to any existing email/password account by email (sets `auth_provider="both"`), issues our JWT (same one password login uses), returns `{access_token, user, needs_completion}`.
  - `POST /api/auth/google/complete` — completes the pending profile with role + phone (+ role-specific fields for Artist/Business), issues fresh JWT, initialises the correct wallet, and (for artists) autocreates talent profiles when the directory-listing consent is on. Idempotent — rejects if already complete.
  - `POST /api/auth/login` now returns `"This account uses Google sign-in. Please continue with Google."` (400) if a password login is attempted on a Google-only account.
- Frontend:
  - `components/GoogleButton.jsx` (Google-branded button + `AuthDivider`). Redirects to `https://auth.emergentagent.com/?redirect=${encodeURIComponent(window.location.origin + "/auth/callback")}` — no hardcoded URL, no fallback. Persists intent role in `localStorage.cm_google_intent_role`.
  - `pages/public/AuthCallback.jsx` — reads `useLocation().hash` synchronously (no useEffect race), guards with `useRef`, exchanges session and navigates. Falls back to `/login` on cancel/failure.
  - `pages/public/CompleteSignup.jsx` — completion form; hides the account-type picker if `pending_intent_role` was set; mirrors the artist signup fields (roles, singer gender, directory-listing consent).
  - `AuthContext.jsx` adds `loginWithToken`. `Guard` component in `App.js` now bounces authenticated users to `/complete-signup` while `pending_completion === true`.
  - Google button added at the top of `/login` and every `/signup/:role` page above the email form with an "OR" divider.
  - Admin `/admin/users` shows the new "Signed up via" column (Email / Google / Email + Google) plus Google profile-photo thumbnails and a "Pending" pill for users mid-completion.
- Password reset intercept: no password-reset endpoint exists in the codebase today, so requirement 3.b is vacuously satisfied. When we add password reset later, we'll add the "This account uses Google sign-in" check there too.
- Verified: 5 free service pages return the new short copy without `who_this_is_for`; `POST /auth/google/session` with an invalid id returns 401 and reaches the Emergent endpoint (`404 Not Found` in httpx log); admin users list backfilled 19/19 → `email`; password login still works and lands on `/artist`; `/auth/callback` with no session_id bounces to `/login`; `/complete-signup` redirects to `/login` when unauthenticated and to `/artist` when authenticated + not pending; login & signup pages render Google button + divider correctly on desktop and mobile (no horizontal overflow at 390px).

### Feb 2026 (session 4c) — Rename Media Pitching, revoke paid detail pages, add direct_link CTA mode

- Renamed **Media Pitching → TV & Radio Pitching** in DB (`media-pitching` slug retained), public/artist Free Services labels, admin free-service labels, calculator plan output, and free-services seed default. New card description: *"We take your song to television channels and radio stations across India."*
- New `cta_mode` values `request_call` and `direct_link` join `learn_more`. Added `cta_target` (URL path) and `cta_label` (button text) fields. Migration `_seed_service_ctas_v2` (marker `service_cta_v2`) rewires: free 5 → learn_more; `influencer_marketing` → direct_link `/artist/influencers` "Browse Creators"; `pages_marketing` → direct_link `/artist/pages` "Browse Pages"; every other paid → request_call.
- Public `/services` and artist `/artist/services` now render each paid card by `cta_mode`. Detail pages (`/services/:slug`, `/artist/services/:slug`) short-circuit unless `cta_mode === "learn_more"` — direct_link services redirect to their target, everything else back to Our Services.
- New shared component `MediaPitchingOptions.jsx` renders the two option cards (Free / Paid) below the standard explanation on both `/services/media-pitching` and the artist free-service page. Paid card opens `RequestCallModal` with slug `media-pitching-paid` and service name **"TV & Radio Pitching — Paid Pitching"**. Free card's "Submit for Free Pitching" reveals the existing submission form (artist) or routes logged-out visitors to `/login?next=/artist/services/media-pitching`.
- `?next=` handling added to `Login.jsx`, `Signup.jsx`, `GetStarted.jsx` — post-login/signup navigates to `next` when present (falls back to role dashboard).
- Admin `/admin/service-pages` CTA control now offers three modes; when Direct Link is selected, two extra inputs appear for Target path and Button label. Row subtitle reflects the mode. `cta_target` and `cta_label` added to `allowed` fields for the PUT endpoint.
- Verified: all 19 services return correct CTA mode from the API; free CTA labels/order on the public + artist Services pages; logged-out Browse Creators → `/login?next=/artist/influencers` → post-login lands on `/artist/influencers`; logged-in Browse Creators direct-navigates; TV & Radio Pitching public and artist pages show both option cards; Request a Call modal carries "TV & Radio Pitching — Paid Pitching"; Submit for Free Pitching reveals the submission form in the artist view and routes logged-out visitors to login; `/services/youtube_ads` (and any paid slug) → `/services`; `/artist/services/yt_growth` → `/artist/services`; `/artist/services/influencer_marketing` → `/artist/influencers`; mobile has no horizontal overflow.

### Service group & card ordering (session 4b)
- Group order lives in `db.settings/{id:"service_group_order"}` (`groups: [names...]`); card order uses existing `service_pages.order` (groupIndex*100 + position). One-time seed (`_seed_service_order`, marker `service_order_meta.seeded_v1`) set the user's exact order: Free → Music Marketing & Growth → Paid Ads → Spotify Playlisting → AI Production Studio → Creative Studio → YouTube Growth & Monetisation (category renamed from "YouTube Growth") → Movie Marketing → Rights & Royalties. Unlisted future cards default to order 1000 (end of their group).
- New endpoints: `GET /api/service-groups` (public) · `PUT /api/admin/service-groups` (validated list of names).
- Public `/services` + artist `/artist/services` render groups in seeded order (unknown categories appended alphabetically); cards sorted by `order`. All/Free/Paid filter unchanged — Paid keeps order with free group hidden.
- Admin `/admin/service-pages` gained a "Group & card order" drag-and-drop panel (HTML5 DnD, no deps): groups draggable (free group pinned first), cards draggable within their group, single "Save order" writes group list + all card orders.


### Jun 2026 (session 5) — Homepage hero: Aurora Bloom, Halo, Signal Waves, per-card float drift
- `HeroEcosystem.jsx` + `App.css`: replaced blob/waveform background with **Aurora Bloom** (5 soft blurred clouds in brand orange/magenta/purple, each on its own 17–26s drift loop), added a pulsing **glow halo** behind the centre artist card, and replaced straight dashed connectors with **Signal Waves** — quadratic-curve SVG paths (`wavePath()` computes start at each card's inner edge, end under the centre card, alternating ±36px perpendicular control offset) with gradient stroke + animated dash travel (`heroWaveFlow`, hover brightens the wave).
- **Service-card float (spec §6)**: each of the 6 cards got a unique keyframe (`heroDrift1..6`): durations 6/6.7/7.3/7.9/8.5/9s, amplitudes x 3–5px / y 7–10px, negative delays (0.4–5.4s) so phases never align, ease-in-out, box-shadow deepens slightly at the top of travel. Movement only — no rotate/scale/fade. Drift moved to an inner wrapper so hover lifts the card (`translateY(-6px)`, 300ms transition) while `animation-play-state:paused` freezes drift; each card's wave group shares its drift class (waves stay glued to their card) and pauses via React `hot` state.
- Artist photo, 6 service cards, titles/icons and badge pills untouched — only artwork behind/between changed. `prefers-reduced-motion` stops drift, clouds, halo, wave flow. Drift/waves exist only in the `xl` desktop stage; tablet/mobile stacked layout keeps cards static.
- Verified (screenshot tool, desktop 1920): 6 wave paths, halo, 5 clouds render; computed drift durations/delays unique per card; hover sets `path.hot` + pauses the matching wave group; no horizontal overflow. Mobile/tablet stacked layout unchanged structurally (verified by markup; preview harness forced 1920px viewport).

### Jun 2026 (session 5b) — Homepage lead cards: Promotion + AI Music Video
- **Deleted** `HomeLeadCTAs.jsx` (dark `bg-slate-950` section with "Have a Song?" / "Need Promotion?"). Replaced on `pages/public/Home.jsx` with new light `HomeLeadSection.jsx`.
- **New section** (`.hlc-*` in App.css): white background with 3 blurred aurora clouds (purple top-left, orange top-right, magenta bottom-centre, 10–13% opacity, 70px blur); centred kicker/headline/sub-line, two editable cards side-by-side on desktop (centred when only one is enabled), 54px pink icon tile, 27px title, three reassurance pills, gradient CTA pill. Hover lifts the card 4px with a 1.6px magenta→orange gradient border.
- **Two modals** (`PromotionEnquiryModal.jsx`, `AIVideoEnquiryModal.jsx`) share `enquiry/ModalShell.jsx` + `enquiry/fields.jsx`:
  - Three-step forms with gradient progress bar; Back/Next pinned at footer; focus trap; Esc with "Discard this enquiry?" confirm when dirty; focus returned to the opener on close; mobile full-screen sheet.
  - Live validation (plain-language errors under each field).
  - **Draft auto-save** in localStorage (`cm_hlc_promotion_v1`, `cm_hlc_aivideo_v1`) — typed answers only, uploads are not restored.
  - Signed-in artist profile pre-fills name / email / instagram.
  - **Phone**: `libphonenumber-js` ISO-aware validation, default country IN, any country allowed.
  - **Rights consent + face/likeness consent + contact consent** are hardcoded (legal text, per spec).
  - Promotion Step 2 renders admin-defined channel groups + options as expandable checkbox cards; at least one option required overall.
  - AI Video Step 1 enforces release-date-future (unless "not decided yet"), ownership + label name when applicable, link **or** mp3/wav upload; Step 2 adds the rights-and-faces block (choice cards, 3–10 reference photos with per-file progress / remove, "90-day retention" note shown under uploads, who-else free-text for mixed casts); forbids past dates on `deliver_by`.
  - Submit sends to `POST /api/public/home-enquiries` with honeypot (`website`), `started_at` (<3s rejected server-side), URL-in-title rejection, 3-per-hour-per-IP cap.
- **Backend** (`home_leads_api` sub-router at `/api`):
  - `GET /public/home-lead-config`, `PUT /admin/home-lead-config` — section copy, two card contents + enable toggle, promotion budgets, ai-video budgets, promotion channels (groups + options), ai-video types. All stored in `db.site_config/{id:"home_lead_cards"}`.
  - `POST /public/home-enquiries/upload` — multipart, kind=image|audio; image whitelist jpg/png/webp/heic/heif + 10MB cap; audio mp3/wav + 30MB cap; **EXIF stripped** via Pillow re-encode; file saved privately to Emergent Object Storage at `home_enquiries/pending/<file_id>/<name>`.
  - `POST /public/home-enquiries` — writes `db.home_enquiries` with `kind`, `answers`, `files`, `contact`, `needs_rights_check` (auto-set when ai_video + ownership "Not sure" OR faces includes "other people"/"not sure"), `unread:true`. Fire-and-forget admin + visitor emails via Resend (subjects: `New Promotion/AI Video enquiry — Artist — Budget`, prefixed `⚠ NEEDS RIGHTS CHECK` when applicable; visitor subject: `We've got your <song> enquiry — Cross Media Production`). Admin in-app notification + unread badge inserted.
  - `GET /admin/home-enquiries` (filters: kind/status/rights_check/q), `GET /admin/home-enquiries/unread-count`, `PATCH /admin/home-enquiries/{id}` (status, lost_reason, assignee, admin_note, mark_read), `GET /admin/home-enquiries/{id}/file?key=...` (admin-only, streams from object storage), `DELETE /admin/home-enquiries/{id}/files` (clears the record's files list; artifacts stop being accessible since paths are no longer whitelisted).
- **New admin page** `/admin/home-leads` with two tabs:
  - Enquiries: list with filters, kind badge, status pill, unread dot, `RIGHTS` chip when flagged; side drawer with full answers, status buttons (New/Contacted/Quoted/Won/Lost), rights-check banner, uploaded-file viewer (admin-authenticated blob fetch opens in new tab), "Delete uploaded files" action, internal notes with audit trail.
  - Section & cards: inline editor for section copy, each card's enabled/icon/title/body/pills/button, both budget lists, promotion channel groups + options (add/rename/reorder/remove), ai-video "What do you want made?" options.
- **Admin sidebar** now shows a pink unread badge on "Home Lead Cards" from `/admin/home-enquiries/unread-count` (polled every 45s).
- Legal text locked (per user instruction): rights confirmation, face/likeness consents (self + others), contact consent — all hardcoded in the modals.
- Verified: public submit returns `{ok:true,id:…}`; honeypot rejects (`Invalid submission`); URL in title rejects (`Please enter a title, not a link`); 4th submit in same hour returns 429; `needs_rights_check=true` set on ai_video with "Not sure" ownership; admin list returns 10 items / unread 10 / rights 1; config endpoint returns 6 channels + 5 types + 6+6 budgets. Desktop + mobile hero render clean, no horizontal overflow after aurora container clips to section bounds.

### 2026-10-13 (session 6j) — AI video hover preview
- Desktop (hover: hover): hovering an AI video card mounts a muted YouTube embed (controls=0, loop, start=15s, enablejsapi) behind the poster; it fades in ONLY after the player reports state 1 (playing) via postMessage, so errors/"unavailable" never show. Unmounts on leave.
- Touch devices (hover: none): IntersectionObserver mounts the same muted preview when ≥60% of the card is visible, removes it when scrolled away.
- Headless test browser can't play YouTube (stays on poster) — real-browser playback not verified here. Third AI video skipped by user (no content yet).


### 2026-10-13 (session 6i) — Projects section → "Recent realistic AI music videos"
- Featured block removed (public API `featured` always null; Featured toggle removed from admin editor). Dastaar + AI production sample deleted (seed marker `portfolio_ai_v4` deletes all non-case-study docs once, then inserts 2 items).
- Items: Without You — Manindar Gill (`/portfolio/without-you-poster.jpg`, youtube BZi9kL4e4eM); So Far — Bhagwan Singh (`/portfolio/so-far-poster.jpg`, youtube N9zW7MPFpmc). Cards (`.ai-*` in cs.css): square poster, hover lift/dim/play glyph, title/artist, "Watch on YouTube ↗", whole card opens YouTube in new tab. 2 per row; 3 per row on desktop when ≥3 items; 1 on mobile.
- Admin: same Portfolio → Projects list (Title, Client/artist, Thumbnail upload, Video URL, Published, drag order).
- Also: Jaspreet Kaur removed from About team (photos deleted); team grid centred flex. Portfolio hero counters removed, one-line sub-line.


### 2026-10-13 (session 6h) — Three live case studies
- Prabh Gill "Mera A Ve Tu" (`/portfolio/mera-a-ve-tu`, order 0) and Ranjit Bawa (`/portfolio/ranjit-bawa-campaign`, order 1) PUBLISHED. Kulbir Jhinjer: existing "Alla Kalla Taara" project converted into case study "Kalla Kalla Taara" (`/portfolio/kalla-kalla-taara`, order 2, published); Dastaar is now the Featured project. Seeds: `portfolio_seed.py` (prabh_case_study, kalla_updates), markers `portfolio_cs_v2`, `portfolio_cs_v3`.
- Spelling corrected to "Kalla Kalla Taara". Old slugs stored in `old_slugs`; public detail returns `{redirect}` (frontend replaces the URL) and `/api/share/portfolio/{old}` 301s. Any future published slug change records the old slug automatically.
- New per-case-study fields: benefits_heading / brief_heading / call_heading, card_meta (card artist line), video_style (button|link), note_style (box|plain). New "playlist" icon. Fixed headings: "Where it landed", "How the month actually went".
- Kalla artwork = official release poster `/public/portfolio/kalla-kalla-taara-poster.jpg` (user-attached, set 2026-10-13).
- Tested: iteration_13 (Prabh + Ranjit) backend 6/6, frontend 100%; Kalla verified via screenshots + curl.


### 2026-10-13 (session 6g) — Ranjit Bawa creative loaded
- Artwork replaced with the official "Proud Jawani" poster (uploaded thumbnail, object storage; local copy `/public/portfolio/proud-jawani-poster.jpg`). Creative: poster (uploaded) + YouTube video link (6kBkiENmCag). No reels supplied yet → reel fan stays hidden.
- Creative row supports YouTube links (thumbnail + click-to-load embed). Embeds switched from youtube-nocookie to youtube.com/embed. In the headless test browser the embed shows "Video unavailable" on play (likely codec/automation limitation) — needs a real-browser check.
- Case study still DRAFT.


### 2026-10-13 (session 6f) — Portfolio: Case studies + Our projects
- /portfolio split into "Case studies" (THE FULL STORY) and "Our projects" (THE WORK) sections with gradient kicker headers + hairline; each hides when empty. Case study cards (180px art, CASE STUDY pill, hook, gradient figures, "Read the breakdown"). Featured only among projects.
- Case study page (`components/portfolio/CaseStudy.jsx`, `cs.css`): hero + key line + chips + video button, 4 result tiles with platform logos (`/public/brand/youtube.svg` cropped from gstatic official wordmark, `spotify.png` from Spotify newsroom, `instagram.png`/`facebook.png` = official site icons), note strip, growth curve + weeks, moment card, brief/call, hit cards, creative row at true ratios, CTA, back/next case study.
- Backend: `is_case_study`, `cs{...}` on portfolio docs (`clean_cs`), creative upload/link/delete endpoints, admin draft preview `GET /api/admin/portfolio/preview/{slug}` (frontend `?preview=1`), share OG text for case studies, next = same type only.
- Seeded Ranjit Bawa case study (`portfolio_seed.py`, marker `portfolio_cs_ranjit_seeded`) as DRAFT; artwork `/portfolio/ranjit-bawa-poster.jpg` (user-attached image).
- Admin: Case study toggle + `CaseStudyFields.jsx`; two independently draggable lists; Preview link for drafts.
- Tested: iteration_12 — backend 8/8, frontend 100%.


### 2026-10-13 (session 6e) — What's On moved to a band under the nav
- Strip removed from hero (h1 back to mb-6). `WhatsOnBand` (default export of `WhatsOnStrip.jsx`) renders right after the sticky `<header>` in `PublicHeader.jsx` → full-width 44px band (38px mobile), non-sticky, faint brand wash + #F2F2F6/#F0F0F4 borders, aligned to header container (label at logo edge, window ends at Get Started edge), 13px text (12px mobile), dots 34px, mask 4%/92%, blur 56/48px (32/28 mobile).
- Settings gained `pages` ("all" | "home"); headline max 110 (amber counter >90). Public response cached per page load.
- Tested: iteration_11 — backend 6/6, frontend 100%.


### 2026-10-13 (session 6d) — "What's On" news strip in hero
- `backend/whats_on_routes.py`: `GET /api/public/whats-on` (published + IST date window, respects master toggle), admin CRUD `/api/admin/whats-on`, `/reorder`, `PUT /api/admin/whats-on-settings` (enabled, label, speed 20–200). Collections `whats_on_items`, `settings{id:whats_on}`; seeded 3 headlines (marker `whats_on_seeded`).
- `WhatsOnStrip.jsx` + `whatsOn.css`: width measured from the "A whole team." span (≥1024px; full column width below), equaliser bars + gradient label, rAF marquee (seamless, admin speed, eased 300ms hover pause), bold first 2–3 words, dots, fade mask + edge backdrop-blur overlays, hairline; reduced-motion = 6s cross-fade; mobile hides label text, 11.5px. Strip hidden entirely when empty (h1 regains mb-6).
- Admin `/admin/whats-on`: settings, editor (90 max, amber counter >70, link, source, dates, published), drag reorder, Live/Draft/Scheduled/Expired pills (expired greyed).
- Tested: iteration_10 — backend 14/14, frontend 100%.


### 2026-10-13 (session 6c) — Services headline v2 + final CTA removed
- Artist Services headline now "Every service your music needs. / Right here. No running around." (gradient line 2), new sub-line (max-width 660px).
- Homepage "Turn Your Music Into a Movement." final CTA section deleted; page ends How It Works → footer. (Homepage Studio still has unused cta_headline/cta_subline fields.)


### 2026-10-13 (session 6b) — Services headline, "Get Started" labels, light theme everywhere
- Homepage "Artist Services" section: headline "Pick one. Pick all. / Same team either way." (gradient line 2) + new sub-line.
- All CTA variants ("Start Free", "Get Started Free", "Create Free Account") → "Get Started" (hero, final CTA, free-services hero).
- How It Works rebuilt light (`.hiw-*` in App.css): clouds, pink pill, gradient headline line, gradient button, 4 white step cards with sub-lines + gradient-border hover; stacks <900px, 1 col <560px.
- Dark sections removed: footer, mobile drawer, About Team, FreeServicesPublic hero, ServiceDetail CTA, Mgmt360 band, Calculator reach box, MOST POPULAR / PAID / price pills, WhatsApp tooltip. Shared `.lt-*` light utility classes.
- Left as-is: Pricing popular card "Buy Credits" btn-dark button (button styling not to be changed); dashboard media thumbnails / Spotify mockup.
- Tested: iteration_9 frontend 100%.


### 2026-10-13 (session 6) — Our Portfolio page (replaces homepage "Real Campaigns. Real Results.")
- Homepage: SuccessStories section + component deleted (no video players left); admin "Success Stories" page/nav and Homepage Studio "Featured Projects" panel removed. Shared `PublicFooter.jsx` with 5 links (Home uses it).
- Nav: "Our Portfolio" between Pricing and About Us (desktop NavLink active = #E0245E + 2.5px gradient underline; mobile drawer; footer).
- Backend `backend/portfolio_routes.py` (router included at end of server.py): public `GET /api/portfolio` ({featured, items}), `GET /api/portfolio/{slug}` (+next), media `/api/portfolio-media/{id}/thumb|gallery/{gid}`, OG share HTML `/api/share/portfolio/{slug}`; admin CRUD `/api/admin/portfolio`, `/reorder`, thumbnail + gallery (max 8) uploads to object storage. Single-featured exclusivity, published-slug change requires `confirm_slug_change` (409 SLUG_CHANGE_CONFIRM), YouTube thumbnail fallback, blank figures dropped.
- One-time migration (marker `settings.portfolio_v2_migrated`): 6 demo projects deleted; 3 projects created from success stories — alla-kalla-taara (Kulbir Jhinjer, featured), dastaar (Vehli Janta Films), ai-production-sample ("In-house sample"); all figures blank, year blank (to be filled by admin).
- Frontend: `/portfolio` (hero, live stats from /public/hero-live, featured card, 3/2/1 grid, 9 + Load more, empty "Portfolio coming soon", CTA → PromotionEnquiryModal), `/portfolio/:slug` (click-to-load video YT/Vimeo/mp4, optional sections, results grid, credits, lightbox gallery, next/back), admin `/admin/portfolio` with drag-reorder + full editor.
- Tested: iteration_8 — backend 20/20, frontend all flows pass.
- Note: SPA meta tags are set client-side; WhatsApp/Instagram crawlers don't run JS, so rich previews are guaranteed via `/api/share/portfolio/{slug}` links.

## 2026-10-13 — Homepage service tile grid removed
- Removed the 8-tile service grid (cards, icons, `services` data, unused icon imports) from `Home.jsx`. The pill, headline and paragraph are kept and now flow straight into "How It Works" with a tighter gap. The Our Services page is unchanged.

## 2026-10-13 — Artist dashboard rework, influencer minimum, queries, Show Bookings, Audit v2
- Sidebar (STUDIO): Dashboard, Our Services, Credit Wallet, My Campaigns, Find Talent, Brand Collabs (locked, Coming soon), Show Bookings (NEW), + quiet "Raise a Query" footer action. Mobile hamburger drawer in shared DashboardLayout.
- Credit Wallet merges Buy Credits (?buy=1). Our Services has section tabs (Influencer Marketing / Pages Network embedded) + cart button. My Campaigns merges campaigns, drafts, paid orders (tabs All/Drafts/In progress/Completed). News & Events page removed (detail kept for Industry Updates cards). Notifications bell in header. Name/role from session (Label vs Artist; email-prefix fallback). Old routes redirect.
- Min influencers per campaign (db.settings campaign_rules, default 5, admin card on /admin/pricing): UI counter + disabled buttons; server 400 in POST /api/campaigns before deduction. 0-influencer (page bundles only) carts allowed.
- Raise a Query: POST /api/support-queries (multipart, honeypot, 3s min, 5/hour/account, 3 files ≤10MB) → db.support_queries, admin email to ADMIN_DIGEST_EMAIL; admin /admin/queries with internal New/Contacted/Closed status (backend/support_query_routes.py).
- Show Bookings service page (Paid Ads, cta_mode show_bookings): public → enquiry modal when logged out, artist → /artist/show-bookings.
- Free Artist Audit v2 (backend/audit_routes.py): settings doc audit_v2 {enabled, tester_emails} (currently OFF, no testers). Full intake + screenshot uploads; admin /admin/audit builder (5 sections scored 1–10, findings, recommendations, draft/preview/PDF/publish); artist /artist/audit-report/:rid + reportlab PDF with logo + "Audit Report"; publish sends notification + Resend email.
- Tests: iteration_14, 15, 16 all passed.

## 2026-10-14 — International phones, signup v2, UGC rename
- Phones: shared picker `components/phone/PhoneInput.jsx` (flag-icons SVG, all libphonenumber countries, search name/ISO/alias/dial/emoji, keyboard nav, timezone→language→IN detection). Validation in the browser (libphonenumber-js) and on the server (`backend/phone_util.py`, phonenumbers). Stored as E.164 plus `phone_country`. Admin lists show `PhoneDisplay` (flag + international number).
- Migration `backend/scripts/migrate_phones.py` APPLIED: 12 got +91, 34 converted to E.164, 23 already fine; original values kept in `<field>_original`. 10 left for manual review: users 278ab35a (09056474520 / wa 3427894373), 77f2d836 (07009792126), bcface6f (07814604232), 2b9c6e2b (07814604232 ×2), 0c3772f5 ("+917" ×2), enquiry 785ae71a ("+91 5555555555"), mgmt afc5752a ("+919999").
- Signup v2 (`backend/signup_routes.py`): one page, promote/creator paths, conditional fields, full world country list (`lib/countries.jsx`, currency via country-to-currency). Email verification link (24h, hashed token, resend 1/min 5/hr, change email). `ensure_account_ready` blocks checkout/wallet buy/campaigns/talent listing for unverified or incomplete accounts (legacy users unaffected). Google: same complete step, email locked, skip → `profile_incomplete` banner. Business signups → artist dashboard; Custom Proposal tab in Our Services (/api/proposals/mine). Admin Users: path/country filters + details.
- Spotify services renamed to UGC Playlisting / Pitch Directly to Editorial / UGC Ads / UGC Playlistings (slugs unchanged). "+ Other country" chip on target-market chips.
- Note: there is no creator payout setup endpoint yet, so the "verify before payout" gate applies once payouts are built.
- Tests: iteration_17 passed 100%.


## Backlog
- 2026-10-14: Signup now offers three options: Artist / Label-Business / Creator (`SignupFields.jsx`, `signup_path` artist|business|creator; business → artist role with `business_kind`). Optional WhatsApp field with "Same as my phone number". City is optional. Serviceable countries are an admin setting (`db.settings` serviceable_countries, default IN, AE, GB, US, CA, AU, NZ; `/admin/countries`). Every country dropdown and phone picker reads from it, and signup rejects countries that are switched off. Phone country detection uses the browser time zone only, falling back to IN. iteration_18 passed 100%.
- PARKED (do NOT build until the user sends a separate brief): creator payouts. Payments to creators stay offline, handled by the team. Decisions still open: payment gateway, TDS and certificates, GST, invoicing, minimum payout, failed transfers, disputes.
- 2026-10-14: Admin → Phone Review (`backend/phone_review_routes.py`, `pages/admin/PhoneReview.jsx`) lists unclear numbers (name, email, record type, stored value) with a picker to fix them or "Mark as correct". Reviewed fields go into the record's `_phone_reviewed` list and drop off the list. 9 left as of 2026-10-14.
- P1: Turn on Audit v2 for all artists when ready (Admin → Artist Audit → Switch).
- P2: B2B proposal checkout; real creator payouts (Razorpay X / Cashfree); WhatsApp alerts via Twilio.
- P3: Phone format hint on signup; Show Bookings Phase 3 (Meta Lead Ads webhook — deferred).




### P2
- Real Creator Payouts via Razorpay X or Cashfree
- WhatsApp Alerts via Twilio for draft/approval/payout events
- Daily digest job for Partial enquiries + weekly WA-click summary email

### P3
- Refactor `server.py` (~5900 lines) into `routes/*` modules
- Show Bookings Phase 3 — Meta Lead Ads webhook (deferred per user)

## 2026-10-15 — Legal pages, consents, rate helper, brand rename
- Creator rate field: "Your rate per reel (indicative)" + grey helper text on signup and creator Profile (PUT /api/creator/profile/rate).
- Legal: /terms /privacy /creator-terms /nda (legal_seed.py → db.legal_docs, versioned, material_version), admin /admin/legal (edit, version bump, material flag, acceptance log + CSV), db.legal_acceptances recorded on signup/claim/Google completion/checkout/first withdrawal/banner ack. /privacy-policy → /privacy. Footer legal links. Consents: Contact (privacy), Buy Credits (terms+refund, backend enforced), first withdrawal (Creator Agreement, backend enforced), NDA box before unreleased song upload in Campaign Cart. LegalUpdateBanner in dashboards.
- Rename: every "Cross Media Production" → "Cross Media Networks" in code, legal docs (DB), portfolio titles/meta, emails, invoice PDF footer, WhatsApp invite template, owner artist account name. Short "Cross Media" kept.
- Open: /public/logo.webp wordmark says "PRODUCTION" (unused on the site; needs new file from user). EMAIL_FROM_NAME is "Cross Media". Legal placeholders still open: grievance officer, official email/phone, registered legal entity name. Download PDF uses browser print-to-PDF. Other enquiry modals (Promotion/AI video) already have their own consent text; privacy-link checkbox not yet added there.
- Tested: iteration_25 (14/14 backend, all UI flows pass).


## 2026-10-15 — Enquiry privacy consent + legal company details
- Required "I agree to the Privacy Policy" checkbox (link /privacy, new tab) on Promotion enquiry, AI Music Video enquiry, Request a Call modal (Show Bookings + other services), Contact Us. Backend rejects without privacy_accepted; stores privacy_consent {document, version, accepted_at} on the enquiry (home_enquiries / enquiries). QuickEnquiryModal unchanged (not required there).
- Legal contact details read from site_settings.legal (phones, email, address, entity_name, entity_address, grievance_name, grievance_email); bodies use tokens {{contact_block}}, {{company_address}}, {{grievance_name}}, {{grievance_email}} rendered by GET /api/legal/{slug} (?raw=1 for admin). Empty fields render "[TO BE CONFIRMED: …]". Admin edits them in Admin → Legal Pages → Company details. Contact sections added to Creator Agreement (12) and NDA (10). Docs bumped one non-material version.
- Still open: registered legal entity name + address, Grievance Officer name + email (user to send). Privacy intro says "Cross Media Networks is the data fiduciary" — may need the registered entity name once supplied.
- Tested: iteration_26 (17/17 backend; Services/Contact UI live; Promotion/AI modal checkbox verified by code review).


## 2026-10-15 — Final legal entity details
- site_settings.legal: entity_name "Cross Media Production", trading_name "Cross Media Networks", entity_address "#F-470/471, Major's Tower, Ground Floor, Sector 74, Industrial Area Phase 8B, Mohali, Punjab 140307, India", phones, email, gstin "" (invoice only, never on website / public API), grievance_name/email "" (hidden from public API).
- Legal tokens: {{opening}} (first line of Creator/NDA), {{party}} (Terms §1, Privacy intro), {{contact_block}}, {{grievance_section}} (Privacy §8 = "Questions and complaints" until both officer fields are filled, then names the officer). Docs bumped one non-material version.
- Address now from settings in: legal contact clauses, Contact Us page, PublicFooter (Home/Portfolio/Legal pages), email _wrap footer (cached via email_util.set_company_line at startup + on save), Organization JSON-LD (injected by PublicFooter), invoice PDF footer (GSTIN printed only if set).
- Note: no "invoice won't generate without GSTIN" rule existed in code — not added (would stop current purchase invoices); awaiting user decision.
- Self-verified: legal API output, invoice PDF render, footer/schema/contact screenshots. Frontend watcher needed a restart to pick up Contact.jsx.


## 2026-10-15 — GSTIN stored (invoice only)
- site_settings.legal.gstin = 03BKOPJ0834L2Z2. Only GET/PUT /api/admin/site-settings (admin role) returns it. Not in /api/public/site-settings (company subset excludes it), legal pages, footer, Contact, JSON-LD or email footer.
- Invoice PDF: "FROM" block (Cross Media Production / (trading as Cross Media Networks) / address / GSTIN), seller data passed from company_details(db). Verified by render, and by checking public endpoints and pages for the GSTIN string.


## 2026-10-15 — One official email, admin team invite, GST invoicing + credit notes
- Gmail removed from site/emails/invoices: Contact page, creator appeal copy, invoice PDF, EMAIL_REPLY_TO + ADMIN_DIGEST_EMAIL now info@crossmedianetworks.com; legacy PrivacyPolicy.jsx deleted. Project Gmail-address count 68 → 8 (left: owner login in .env, test_credentials.md, auth_testing.md; Gmail dot-alias referral test data in test_iteration20 + its report). Old test files/reports cleaned.
- Admin sub-roles introduced (users.admin_role, existing admins = owner). admin_team_routes.py: owner-only invite (/admin/team), hashed one-time token 72h, /admin/accept-invite set-password page. Invite sent to info@crossmedianetworks.com (owner). Steps 2–3 (user confirms, then remove Gmail admin entirely) pending — seed() must be changed first or it recreates the Gmail admin.
- GST invoicing (billing_core.py, billing_routes.py): billing addresses (validation: state required India, 6-digit PIN, GSTIN format + state code, GSTIN only business path), quote endpoint, checkout requires address_id, Stripe charge = total incl. GST. Invoice issued on payment: CMN/<FY>/0001 from atomic db.counters (IST invoice date), idempotent per session, frozen seller/buyer snapshot, rate locked. Non-Indian buyers: no GST, status export_pending, no number, flagged in admin. Credit notes CMN/CN/<FY>/0001: owner/finance only, preview → confirm, partial allowed, server-capped via atomic $expr, audit log, email PDF, referral reversal. Wallet Invoice history (FY filter, PDFs, ZIP, nested credit notes, status badges); /artist/billing page; /admin/finance (Invoices / Credit notes / Billing addresses / Settings prefix + GST rate). "+ GST" on BuyCredits, /pricing, calculator budget.
- Old /wallet/invoices endpoints removed; earlier test purchases shown as "before GST invoicing".
- Tested: iteration_27 (27/27 backend, UI flows pass). Counters reset to empty after tests, so the first real invoice will be CMN/2026-27/0001.
- Open: 2FA for admin not built; Stripe refund itself is manual (credit note is the tax document); wallet credits are not auto-removed on refund; manager/other roles have no restrictions beyond Finance/Team yet.


## 2026-10-15 — Admin two-factor + seed fix
- two_factor_routes.py: TOTP (pyotp, 6 digits, ±1 step, replay-protected via totp_last_step), QR + manual secret, 10 single-use recovery codes (sha256-hashed, shown once, Download/Copy, required "I have saved these" tick), regenerate/disable need a TOTP, 5 wrong codes = 15 min lock (db.twofa_attempts). Login returns challenge token (5 min) when totp_enabled; /auth/2fa/verify accepts TOTP or recovery code. Google login refused for 2FA accounts. Owner can reset another admin's 2FA (/admin/team/{id}/reset-2fa), not their own. Not forced. Pages: /admin/security, Team shows 2FA column. clean() strips 2FA secrets.
- seed(): previously recreated ADMIN_EMAIL admin if missing and reset its password to ADMIN_PASSWORD on every start. Now it only creates a first admin when the DB has no admin at all; never resets passwords.
- Order agreed with user: (3) invite pending for info@crossmedianetworks.com (expires 18 Oct 2026) → (4) user confirms Owner access → (5) user turns on 2FA → (6) only then remove Gmail admin. DO NOT remove Gmail admin before user confirms.
- Tested: iteration_28 (15/15 backend) + own UI run (setup, recovery codes, 2FA login with recovery code, mobile).



## 2026-10-15 — Paid re-drafts (30%) + credit value setting
- redraft_routes.py: "Request changes" = guidelines (free) or different_take (round-half-up of original credit cost × percent, min 1, computed once; same stored number charged and paid). Credits held on confirm, creator Accept / Decline (instant refund, admin alert for replacement) / More time (once; Manager/Owner extend once with note). Artist approval pays creator Earnings = creator_credits × locked ₹/credit (ledger "Re-draft — campaign"). Cron /api/cron/redrafts every 15 min sends 24h/6h reminders, expires + refunds, logs creator_reliability. Settings at /admin/redrafts + Credit value (₹10 PLACEHOLDER, provisional warning). Old free-edit + flat 500 rule removed.
- Credit value is NOT yet read everywhere: credit packages store their own price_inr (₹10,000 = 10,000 credits), invoices use package price, Pricing/BuyCredits/Calculator show ₹ publicly, creator campaign fees not modelled. Needs follow-up.
- Tested: iteration_29 (10/10 backend).

## 2026-10-15 — Creator bonus potential + rules on wallet
- max_bonus_inr setting (default 50,000); adjust() clips positive bonus to remaining room and blocks at cap (409). /creator/bonus-rules adds max_bonus, earned_total, cap_reached, month_progress.
- BonusPanel under the Bonus card (cap line, earn/reduce rules from live settings, this-month progress, "See all bonus activity" → /creator/bonus-activity). Signup bonus band has the growth sentence.
- Reachability: ~₹3,000 per 5 perfect campaigns ⇒ ~82 perfect campaigns to reach ₹50,000 (≈109 without team-awarded "original"). User to confirm cap.

## 2026-10-15 — Creator bonus block, final version
- BonusPanel (Wallet + Bonus rules page, identical): highlight band (#FDEBF1, ✦ #E0245E, gradient max-bonus figure from live setting in creator currency), fixed "Your bonus depends on" (4) / "What works against it" (4) lists with no amounts, closing line "We review your complete work and credit your bonus accordingly." (#6B7280), month progress + "See all bonus activity" kept.
- /creator/bonus-rules no longer returns per-rule amounts to creators; admin settings keep the real figures. Bonus history still shows actual credited/deducted amounts.



## 2026-10-15 — Notification layer (WhatsApp-ready) + withdrawal delay line
- backend/notifications.py: single `notify(user|user_id|{"email","name"}|"admins", event, data)`; channels in-app (always), email (respects user email pref + topic opt-outs; essential templates bypass), WhatsApp (adapter registry WHATSAPP_PROVIDERS + env WHATSAPP_PROVIDER + owner switch; currently not connected). Reserved data keys: _ref, _extra_html, _attachment, _skip.
- backend/notification_templates.py: 75 default templates (named {{vars}}); notification_templates collection holds admin edits + version history; notification_log records outcomes.
- All direct send_email / notifications.insert_one call sites (server.py + 11 modules) route through notify. messaging.deliver keeps only the manual wa.me link for staff.
- Admin /admin/notification-templates: edit, preview (incl. Meta positional format + issues), reset, Export for Meta CSV, WhatsApp consents CSV, channel status.
- Users /{artist|creator|enterprise|admin}/notification-settings: Email on/off, WhatsApp disabled "Coming soon" + consent checkbox (records in whatsapp_consents), In-dashboard always on.
- Withdraw dialog done step: quiet 12px #9CA3AF delay note under the 24–48h line (not on wallet cards).
- Tested: iteration_30 (18/18 backend, frontend flows pass).
- To go live on WhatsApp: add provider adapter (~40 lines), set WHATSAPP_PROVIDER + credentials, enter approved Meta template names, owner switches channel on.

## 2026-10-15 — Credit plans & rate lock (final)
- backend/credit_rates.py: single source — settings doc `credit_rates` (purchase ₹92.59, creator value ₹65, gateway 2.36%, AI video 1,296 credits, plans ₹10k/30k/50k/1L + AI ₹1.2L, min custom ₹10k); GST read from billing_settings. Costs ceil(₹/65), purchases floor(₹/92.59). No-volume-discount rationale in module docstring. Owner-only edit, history in credit_rate_history; GET for owner/finance; /admin/credit-calc for all admins (breakdown only owner/finance).
- Prices stored only in rupees (`cost_inr`) on influencers, pages_packages, service_packages, pricing.rush_addon_cost_inr / legal_consult_cost_inr; credits derived on read (_priced). Public responses never include cost_inr or ₹65.
- Plans GST-inclusive (compute_tax inclusive=True); purchases/campaigns/re-drafts/invoices snapshot rates. No bonus credits on new purchases. Old credit_packages removed.
- Re-drafts: creators see rupees only (creator_inr = credits × ₹65 snapshot); old provisional ₹10 credit_value removed.
- Frontend: PlansGrid (Talk to Us band, 4 plans, AI Music Video band #FDEBF1, custom amount) on /pricing + Buy Credits; CreditRatesCard + calculator on /admin/pricing; CreditsInline beside rupee fields (creators, service packages, add-ons); 'Rate not confirmed' badge/filter on admin creators; Pages Network shows 'unavailable' when empty; rush & Legal Consultation hidden while price unset.
- Cleanup (scripts/cleanup_2026_10_15.py, logged in db.cleanup_log, 103+ rows): 13 demo creators + duplicate, 10 demo page bundles, 14 seed service packages, 29 test campaigns + 29 wallet entries, 2 drafts, 1 test order, 4 old credit packs, ₹8 internal rate, starter add-on prices. 59 imported creators converted ×1 (original kept in original_credit_price, rate_unconfirmed=true). SEED_DEMO_CATALOG=False stops re-seeding.
- Tested: iteration_31 (backend + frontend 100%).
- Pending owner decisions: demo accounts (artist/creator/enterprise@demo.com, tdtest/tdgoogle@example.com, creator2) delete?; unused settings rush_pct=20, withdrawal_frequency_days=7, services.credit_price=0 ×14; Legal Consultation / rush offering keep or remove; 4–11 Sep sweep items (see summary); team to add real page bundles + service packages (admin API /api/admin/pages-packages exists, admin UI for creating bundles/packages still needed).



## 2026-10-15 — Rates to confirm + Bundles & Packages editor
- /admin/rate-review: 59 imported creators, editable followers + rupee rate, live credits, Confirm (needs both) / Skip, Enter confirms, Tab to next, counter, unconfirmed filter, original imported rate + rate/followers last-updated dates.
- Filler 25,000 followers moved to imported_followers (followers=null, followers_unconfirmed=true, logged); artists see "Follower count being updated".
- Import filler audit (identical on all 59, not changed): gender Male, location Pan India, category Music, engagement 4.5%, posts 100, verification unverified.
- /admin/bundles: Pages bundles + Service packages editor (name, description, included list, rupee cost → live credits, published, order). Public lists show only published items with a cost.
- Tested: iteration_32 (100%).

## 2026-10-15 — Filler stats hidden + staleness alert
- Import filler engagement 4.5 / posts 100 moved to imported_* (logged); artists see grey "Being updated" for followers, engagement, posts. Rate Review confirm also accepts engagement % and posts; real figures show immediately after confirm.
- Staleness: settings doc creator_staleness.days (default 180, GET/PUT /api/admin/creator-staleness); admin creators list shows separate Followers/Rate last-updated lines, "Needs rechecking" badge + filter; dashboard card "Creators need rechecking". Inline/bulk stat edits now set followers_updated_at.
- Rate Review shows "Confirmed by <name>" + date/time.
- Privacy fixes: artist/creator campaign + wallet APIs no longer return rate snapshots/line items; drafts use public creator projection; artist cards show rate as credits (was ₹ prefix).
- Tested: iteration_33 (100%), follow-up fixes self-checked (curl + screenshot).


## 2026-10-16 — Shared profile details hidden + monthly recheck email
- Shared import gender (Male) / location (Pan India) / category (Music) on the 59 imported creators moved to imported_* fields (script scripts/hide_profile_filler_2026_10_16.py, logged in cleanup_log); profile_unconfirmed flag. Artists see "Location being updated" / "Category being updated". Gender/location filters exclude them until confirmed.
- Rate Review: Gender select + Location + Category inputs, "Import said: …" helper line; filled values go public on confirm, blank stays hidden.
- Excel re-import now matches by handle only and never overwrites profile fields or confirmed rates.
- Monthly recheck email: cron stale-digest now "30 4 1 * *" UTC (1st of month 10:00 IST) to ADMIN_DIGEST_EMAIL (info@crossmedianetworks.com); uses configured recheck days; lists creator, what needs rechecking, followers/rate updated dates, plus count waiting in Rates to confirm; link opens /admin/influencers?recheck=1. Admin run-now limited to once per 5 min. Replaced the old weekly 60-day digest.
- Tested: iteration_34 (backend 24/24, frontend 100%); follow-up fixes checked with a screenshot.
- Known: some imported avatars use relative photo paths and show as empty circles; login page still shows a "Demo: artist@demo.com" hint and that account still exists.



## 2026-10-16 — Pricing page text changes
- Public /pricing only (PlansGrid publicPricing prop): Talk to Us heading "Planning something bigger?"; AI Music Video card shows no rupee amount, "1,296 credits", muted "For more info, contact us", button "Contact Us" → /contact. ₹1,20,000 stays in backend/invoice. Artist Buy Credits page unchanged.


## 2026-10-16 — Demo login removed + creator photo uploads
- Deleted artist@demo.com, creator@demo.com, creator2@demo.com, enterprise@demo.com and all linked records (wallets, ledgers, withdrawals, notifications, talent, uploads marked deleted); logged in cleanup_log (scripts/remove_demo_accounts_2026_10_16.py). Seed no longer creates them. Login hint removed; placeholders you@example.com / Your password.
- Instagram photo fetching (RapidAPI / og:image / unavatar) and dicebear placeholders removed from backend. 59 creator photos cleared (57 generated, 2 Instagram-fetched), old URL kept in removed_photo_url.
- Photos only via uploads: admin row avatar + Rate Review avatar (POST /api/admin/influencers/{iid}/photo), add form (POST /api/admin/influencer-photo), bulk-photos, creator self (POST /api/creator/profile-photo, syncs linked influencer). 5 MB, JPG/PNG/HEIC/WEBP, 800x800 square JPEG, EXIF stripped. External photo URLs are rejected (saved as null).
- Shared CreatorAvatar (initials, white on pink→orange gradient) used on directory cards, cart, campaign drafts (artist+admin), admin list, Rate Review, creator verification, creator profile photo field.
- Tested: iteration 35 (backend 20/20, frontend flows pass); test data cleaned.
- Not changed: musician/talent pages (Find Talent, Artist Home spotlight, admin Talent) still use the external initials image; sidebar user circles show one letter.


## 2026-10-16 — Talent initials, data-gap chips, AI video card
- Pricing (public only): AI Music Video card shows "1,296 credits" + "Add Credits" button (same flow as Buy Credits); no rupee amount, no contact line. Talk to Us band unchanged.
- Talent pages (Find Talent cards/detail/gallery, Artist Home spotlight, admin Talent list) use the shared CreatorAvatar / PhotoCover; only own-storage photos (/api/files/profile-photos/, /api/talent-photo/) render. Admin Talent form + My Talent Profile: upload buttons for main photo and gallery (URL fields removed), rights note for team. Backend _own_talent_photos drops external links on admin create/update, artist update, auto-created profiles.
- Admin creator list: 7 data-gap chips with live counts (No photo yet, Rate not set, Followers not set, Gender not set, Location not set, Content type not set, Not yet confirmed), combine with AND, Clear; shown only to admin_role owner/finance/manager. Row avatar click uploads photo.
- Tested: iteration_36 (backend 11/11, frontend 100%); test data cleaned.


## 2026-10-16 — Bulk photo matching, weekly line, AI video card final
- Pricing (public): AI Music Video card = eyebrow, title, description + single "Contact Us" button (/contact). No price, no credits. Backend price/credits unchanged; artist Buy Credits page unchanged.
- /admin/photo-matching (photo_batch_routes.py): folder/file upload one-by-one; filename → creator proposal (handle/username/name, unique only); nothing applied until Confirm per row; Change creator search; Skip; duplicates section ("Use this one"); unmatched section with filenames; "Already has a photo — replace?" defaults No; Confirm All only after scrolling to end + "Confirm N photos?" dialog, skips rows whose creator already has a photo; summary applied/skipped/unmatched. Old auto-apply /admin/influencers/bulk-photos removed.
- Admin creator list: "This week: X creators confirmed · Y still incomplete" (Mon–Sun, browser time), owner/finance/manager only.
- Tested: iteration_37 (backend + frontend 100%); 2 low UI items fixed afterwards (replace resets on creator change; duplicate rows labelled Unconfirmed); unmatched count now permanent.


## 2026-10-16 — Music Marketing Calculator rebuilt
- New backend calculator_routes.py (settings doc id "calculator_v2"): /api/public/calc/config, /plan, /email; /api/admin/calc/config (GET/PUT), /api/admin/calc/leads — admin endpoints owner/manager only. Old /public/calculator/* and /admin/calculator/* routes retired.
- Split 70/30 default, 60/20/20 with add-ons (pool equal split, minimum check with "covers N add-on(s)" warning). Add-ons off by default: UGC Playlisting, Meta Ads, Media Pitching (→ "Extended Media Pitching" when selected), Show Booking Ads. Reach anchors interpolated, 1 decimal, "estimated" + disclaimer; >₹2,00,000 → Talk to us + Contact Us. Slider ₹25k–₹2L, chips, incl. GST, manual box.
- Reel count = Instagram amount ÷ (override, or artist price of median confirmed published creator rate); dash if none. YouTube views = amount ÷ cost-per-view setting; dash if unset. No rates/divisor/margins in responses.
- Goal pre-ticks a suggested add-on (admin mapping), release stage sets campaign length (admin days), language saved with lead.
- "Email me this plan": Resend email via notify (calculator_plan) + lead in db.calculator_leads + team alert; admin page /admin/calculator-leads.
- Pricing page: calculator band under heading/GST line, above Talk to Us band.
- Defaults to review by team: add-on minimums ₹0, YouTube cost-per-view unset, goal→add-on mapping, stage days (21–28 / 14–21 / 14–21).
- Tested: iteration_38 (backend 19/19, frontend 100%).


## 2026-10-16 — Our Services restructure
- Section order: Free → Movie & Music Marketing (Influencer, Pages) → YouTube Growth, Monetization & Paid Ads (YOUR CHANNEL: Channel Setup, Channel Management, YouTube Growth & Monetisation, Monetized YouTube Channel Purchase [new]; PAID REACH: YouTube Ads, Meta Ads, Show Bookings) → AI Production Studio (+ AI VFX Movies [new]) → UGC Playlisting → Reels & Design Studio → Creative Studio → Movie Marketing → Rights & Royalties → 360.
- service_pages.subgroup renders light sub-labels; service_pages.offers renders on card (IPRS: Registration + Licensing).
- UGC Ads (spotify_ads) deleted from service_pages + services (no references), removed from seeds; "Pitch Directly to Editorial" → "Pitch Directly to Curators" (also in startup rename map).
- Per-service lucide icons (components/services/serviceIcons.jsx, stroke 1.6) on public + artist Services. Public header now solid white z-50 (FREE pill no longer shows through).
- Fix: Request a Call / Quick Enquiry phone prefill now splits dial code correctly (phoneParts).
- Script: scripts/services_restructure_2026_10_16.py (logged). Tested: iteration_39.

## 2026-10-16 — Services: Request a Call everywhere, Call Requests inbox, service records
- "Music & Movie Marketing" (Influencer, Pages, Movie Marketing [moved, new line]); Movie Marketing section removed. YouTube section reordered (Ads, Meta, Show Bookings, Channel Setup, Management, Growth, Purchase), sub-labels removed.
- All former Order Now cards (9) now Request a Call unless service_pages.button_action == "order_now". RequestCallModal: Name, Phone (country code), Email (required), Service (read-only), Message; no login; signed-in prefill; request stores signed_in/user_id/user_email/user_role/call_status; service name taken from service record; rate limit uses real client IP.
- Admin /admin/call-requests (owner/manager): list + detail with status New/Contacted/Closed, assignee, notes, date, account. Team notified via existing new-enquiry alert.
- Bundles & packages editor: new "Services" tab (service_admin_routes.py /api/admin/service-records, PUT owner/manager): name, description, included, rupee cost (internal), live credits, button action, published, order. Order Now blocked unless cost + published. Public /service-pages and /services/{slug} strip cost_inr/updated_by, hide unpublished, expose credits only for Order Now.
- Search box on /services and /artist/services.
- recaptcha.js: 5s timeout so forms don't hang when Google script is blocked (tester fix).
- Tested: iteration_40 (backend 13/13, frontend 100% after recaptcha fix); follow-up minor fixes self-checked.
- Known: reCAPTCHA token on request-call is not verified server-side.


## 2026-10-21 — Pricing layout + calculator handoff
- PlansGrid (shared by /pricing and artist wallet buy page) now renders: CalculatorStrip (lavender) → plans → AI Music Video → custom amount → Talk to Us band ("Planning something bigger?") at bottom. Pricing.jsx no longer has its own strip.
- Calculator "Buy these credits" → /artist/wallet?buy=1&budget=X. BudgetNote: "You planned a ₹X campaign. Buy exactly ₹X as a custom amount, or take the ₹Y plan." Custom amount prefilled with exact budget; nearest plan at/above highlighted; exact match → highlight only; above ₹1,00,000 → custom only.
- Logged out: login?next= + localStorage cm_post_login_next (lib/postLogin.js) consumed by Login, AuthCallback (Google) and CompleteSignup.
- POST /api/artist/calc/handoff saves users.last_calculator_plan + calculator_leads row (source buy_credits); Leads page Source column.
- Tested: iteration_41 (backend 5/5, frontend 100%).


## 2026-10-21 — Show Bookings in credits + site-wide artist credits audit
- Show Bookings: 4 packages stored as cost_inr (Basic 8000→87, Standard 10000→108 popular [days/posts/leads not set → "Coming soon"], Growth 15000→162, Premium 25000→270). credit_rates.price_credits = ceil(₹/purchase rate − 0.01). Custom tiers store daily_inr; POST /api/show-bookings/quote returns credits (rupee total converted once) + leads (per ₹1,000). Artist pricing/campaign responses strip cost_inr/daily_inr. Chips show names only. Admin editor: rupee cost + credits hint.
- Audit fixes: Mgmt 360 hero shows "Starting from 324 credits / month" (public config strips starting_price_inr; admin uses /api/admin/mgmt-360/config). Creator copy: BonusPanel "add your bonus", ledger note "Added automatically on approval" (DB updated), redraft_expired_creator "payment went back", signup "bonus added instantly".
- Artist wallet AI Music Video card: credits only (1,296), no ₹.
- Allowed rupee places confirmed: plan cards, checkout, invoices, creator UI, admin. Left as-is (artist's own money, not service prices): Wallet payment rows (amount paid), Brand Collab compensation, Artist Audit budget question, Distribution royalty copy. Creator Agreement legal text still says "credited".
- Tested: iterations 42 (audit), 43 (retest 11/11), 44 (wallet AI card).


## 2026-10-21 — Connect to a Lawyer, Influencer Marketing sidebar, Business dashboard, referral restricted balance
- Investigation: old "Legal Consultation 1,500" was the starter default `legal_consult_credits=1500` (set 2026-09-29, stored as 1,500 *credits*), removed in the 2026-10-15 cleanup (cleanup_log entry). settings.pricing still had legal_consult_cost_inr=None (hidden) and starter text "60-min consult · written summary included" (removed).
- Lawyer: legal_consult_routes.py, db.legal_consultations. ₹1500 in settings.pricing.legal_consult_cost_inr → 17 credits via price_credits. Include fields legal_consult_duration/call_type/follow_up (blank → "Booking opens soon"). Statuses requested→confirmed→completed / cancelled_refunded; idem_key unique index; docs encrypted (Fernet per doc) in private storage, metadata stripped, Owner + assigned only, overwritten 90 days after completion; cron legal-consult-sweep (overdue 3 working days flag + doc deletion). Admin /admin/legal-consults (owner/manager). Card on Legal Resources bottom, Our Services "Legal Help", dashboard list.
- Sidebar: Influencer Marketing (/artist/influencer-marketing, Megaphone) below Our Services; Find Talent FREE badge; cross-link intros on both pages.
- Business (describes/signup_path business): label "Business", company + GSTIN in account block, own nav (no Refer & Earn), Talk to Us + Custom Proposal (business_routes.py, db.business_enquiries, admin /admin/business-enquiries), Invoices & GST (/artist/invoices), business empty state, talent banner hidden. Point 4 of the business brief was cut off — rest not received.
- Referral credits = bonus_credits, restricted (wallet_spend.py): blocked_services setting (default influencer_marketing), referral-first on valid items, split preview /api/wallet/split-preview + WalletSplit in cart, refunds back to same bucket (campaign refund /api/admin/campaigns/{cid}/refund, service order cancel, show bookings, lawyer), awarded on friend's first purchase, "Pending — your friend has not bought credits yet", expiry setting off (cron referral-expiry), admin Account balances lookup.
- Tested iteration 45 (backend 14/14, all frontend flows); follow-up fixes self-checked.


## 2026-10-21 — Creator rules, promo lifecycle, cancel/replace, My Profile
- promo_routes.py: stages Assigned→Accepted→Draft submitted→Draft approved→Posted→Verified. 24h artist review timer (reminders 12h/2h, auto-approve + both messages + audit), paid-only re-draft after auto-approve, 24h brief-violation claim (Manager upholds → authorised deletion, redo_pending). Live URL checks (loads, platform, duplicate incl. previous_live). Admin /admin/promo-verification (queue, keyboard j/k/o/x/a, bulk, reject reasons, all promos, takedown/hold, claims, settings). Earnings credited only at verification (agreed_fee_inr snapshot).
- Withdrawal gate: 5 verified promos since last withdrawal or 90 days idle (settings); ₹500 minimum kept.
- 50% advance (users.advance_eligible, default off, audited): threshold ₹10,000, final at posted+15d, hold on takedown, Not delivered → outstanding recovered from next earnings + eligibility off. Admin /admin/advances.
- Rate change requests (accept/decline/negotiate one round, 30-day cooldown, audit rate_change). PUT /creator/profile/rate now 403.
- Accepted promos: daily 12 PM IST draft reminder; artist cancel per creator after 4 days (setting) with refund to same bucket, missed_deliveries/cancellations counters (internal), creator sees CANCELLED; Choose another creator → replacement on same campaign, no 5-minimum; atomic race via campaign_assignments.draft_submitted_at.
- creator_profile_routes.py: My Profile (free fields live + logged in creator_profile_log), 7 content types (migration: 0 records changed), channels with 25% follower guard + review queue, bookable channels set by team (cart booking of non-Instagram channels NOT built yet), handle history, availability (Busy label / Not taking work hidden, until-date auto-return, 14-day reminder, admin override logged), 90-day confirm banner + email (Self-confirmed separate from team), completeness bar. Admin /admin/creator-profiles; availability column/filter/count on admin Influencers. Cart warns about unavailable creators.
- Crons (5/5 used): legal-consult-sweep, referral-expiry, promo-sweep (15 min; also runs profile sweep), redraft-sweep, one pre-existing.
- Tests: iterations 45–49. Open: per-channel booking in cart; NEXT_STEP copy hardcodes "24 hours"; no push provider (in-app + email only).
- Not received from user: rest of Business brief point 4; the creator-side "24 hours left / 6 hours left" reminders referenced in the cancel brief were never specified.



## 2026-10-21 — Shared phone field + per-channel booking
- Phone: one shared component (components/phone/PhoneInput.jsx) everywhere; 7 served countries from GET /settings/countries (single list: signup_routes.DEFAULT_COUNTRIES + admin Countries page); SVG flags; default +91 India; '+' in number box rejected; country-named errors front and back (phone_util.phone_error); E.164 stored; +44 resolves to GB.
- Creator My Profile phone uses PhoneE164Input, validated server-side. PUT /api/me/phone + PhonePrompt banner on artist, business (enterprise) and creator dashboards when users.phone_needs_update.
- Phone audit (scripts/phone_audit_2026_10_21.py --apply): 8 malformed fields across 5 accounts cleared, originals in db.phone_cleanup_log, no guessing.
- No separate artist/business profile page or payout-details phone input exists.
- Channel booking (channel_booking.py): per-channel credit prices, cart lines per channel, line_items/deliveries/assignments/drafts carry channel_id; minimum counts distinct creators. Cancel/refund and replace per channel.
- Also fixed: country menu unclickable inside modals; Promotion enquiry channel accordions never opened.
- Tests: iterations 50–52 pass.
- Second item of the user's last message was cut off at "Say it".

## 2026-10-21 — Reminder map + channel mix summary
- Reminder map (promo_routes sweep, all admin settings in promo-rules): draft 72h from accept (24h/6h reminders + daily 12 PM IST; missed → team + artist, cancel from day 4); re-draft 15h from request (6h/2h; missed → team; paid → artist may cancel and get credits back, no auto-refund); live link 24h from draft approval (12h reminder; missed → team + creator); artist review 24h (12h/2h, auto-approve); verification 2 working days → Manager admins (fallback all admins). Every title names the song and the action.
- Channels: in-app + email; WhatsApp when connected. No push provider yet.
- Channel mix (components/promo/ChannelMix.jsx; channel_booking.channel_mix): cart step 3 headline "N influencers · M promos", per-platform rows, total, balance after, shortfall + Add Credits returning to the cart; order confirmation (?placed=1) and campaign screen "X of Y posted".
- Bundles have no page count until admins set num_pages (now accepted by the API, no editor field yet); mix then shows bundles only.
- Tests: iteration 53 pass (9/9 backend + UI); follow-up fixes re-checked.



## 2026-10-21 — Referral restriction, Pages bundle sheets, favicon
- Referral credits blocked on Influencer Marketing + Pages (settings.referral.blocked_services; messages built from the setting). Friend's welcome credits dropped (new_user_credits 0; none ever paid). The 5 came from the 2026-10-14 referral programme build.
- Pages bundles: credits = rupees ÷ ₹92.59 rounded up (credit_rates.price_credits). Excel sheet per bundle (pages_bundle_routes.py, db.pages_bundle_sheets with file history); num_pages + combined_followers from the committed sheet; artists never see the list; bundles without a sheet / unpublished can't be listed or ordered. Owner/Finance edit, Manager view only.
- Favicon: PNGs 16/32/180/192/512 rendered per size from logo-icon.png (842×843), 10% margin; apple-touch on white; manifest lists 192/512. favicon.svg pending vector file.
- Tests: iteration 54 pass (22/22 + apple-touch now opaque by design).


## 2026-10-22 — Razorpay (INR) replaces Stripe
- Removed: test-card line (BuyCredits.jsx), Stripe checkout with USD ÷83 conversion (server.py live path), sk_test fallback, /webhook/stripe, legacy /wallet/buy (granted credits without payment).
- payments_rzp.py: Orders API in paise, currency INR; signature verify; webhook /api/webhook/razorpay (RAZORPAY_WEBHOOK_SECRET); status endpoint also reconciles from gateway (closed tab safe); amount/currency mismatch → no credits + admin alert; tax basis stored per txn (country, international card, fee, GST treatment snapshot). Mode from key prefix; missing keys → payments disabled + Owner alert + red banner.
- Owner ₹10 test: Finance → Payments, tied to one artist account id, default off, 24h reminder via promo cron EXTRA_SWEEPS, audit-logged; same checkout path (only the minimum bypassed). ₹10 buys 0 credits at ₹92.59, so the test grants 1 credit.
- Refunds: Finance "Issue refund" → gateway refund first, then purchased-credit removal + credit note; over-unspent needs Owner override + reason; 180-day window; manual credit notes Owner-only.
- GST by country setting (all 18% inclusive); zero-rated LUT invoice template with CMNX series (unused).
- Waiting on: RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET, RAZORPAY_WEBHOOK_SECRET (live) and the ₹10 real-card round trip.
- ₹10 live test checklist also covers: credits line (checkout-credits-term) shown on checkout above "I agree"; checkout quote error shows as yellow inline box (checkout-quote-error), no toast; no red toast on Credit Wallet load (live).


## 2026-10-22 — Refund policy page, page titles, homepage share tags
- /refund-policy (pages/public/RefundPolicy.jsx) with the customer's exact text; footer links: Terms, Privacy, Refund Policy, Creator Agreement, About Us, Contact.
- 7-day policy refund: refund preview shows eligibility (≤7 days, nothing spent) and gateway fee deduction; GET /admin/finance/refunds/eligible.
- Page titles editable at Admin → Page Titles (site_settings_routes.py, cached, audited; Owner + Manager); applied in the browser via lib/pageTitle.js.
- Static homepage share tags in public/index.html (preview-domain absolute URLs, og-image.png 1200×630). Server-side per-route tags NOT possible: frontend is a static build, backend only receives /api; every route returns the same HTML.
- Policy timelines without a matching setting: 12 working hours (free re-draft review), 5 business days (Show Bookings refund), 2 working days (query response). Pages pro-rata shortfall credit is manual.

## 2026-10-22 — Refund Policy section 2 replaced
- Section 2 now "CREDITS ARE NOT REFUNDABLE AS MONEY" (user text verbatim); rest of policy unchanged.
- Removed 7-day unspent-credit refund: GET /admin/finance/refunds/eligible deleted, policy block removed from refund preview (payments_rzp.py, PaymentsAdmin.jsx). Finance refunds (sections 3–8) and Owner override with reason unchanged.
- Shared CreditsTerm (components/legal/Consents.jsx) shown in normal 16px dark text on Buy Credits (buy-credits-term) and checkout above the consent box (checkout-credits-term). Checkout "refund policy" link now points to /refund-policy.
- Public /pricing: CreditsTerm shown once, after the credit packs AND the custom amount box, before "Planning something bigger?" (PlansGrid publicPricing only, testid pricing-credits-term).
- User rule: do not propose enhancements unless asked. Build, test, report what changed and what broke.
- 2026-10-22: Refund policy section 1 now ends "The price you see is the price charged." (removed "Credits do not expire."); section 14 contact keeps line breaks.
- Footer: shared LegalLinks (components/layout/LegalLinks.jsx) "Legal" heading + Terms & Conditions, Privacy Policy, Refund & Cancellation, Creator Agreement, Contact Us. PublicFooter rendered once globally from App.js (SiteFooter) on all non-dashboard routes; DashboardLayout shows LegalLinks at bottom of main. Scroll-to-top on route change added (RouteTracker).
- Checkout quote failure now shows inline amber box (checkout-quote-error) instead of a toast. No toast on load anywhere when payments disabled; toast only on a failed action.
- 2026-10-22: GST removed from all customer-facing UI (Pricing intro, Buy Credits note, Calculator "incl. GST", checkout CGST/SGST/IGST rows → total only, Refund Policy s1 sentence, "Invoices & GST" → "Invoices", billing helper copy). Only mention: Terms 3.4 (legal_seed.py + DB terms v4, non-material). GSTIN input fields kept (buyer data for B2B invoices). Admin screens unchanged. Invoice code (billing_core.py, invoicing.py, billing_routes.py) untouched; sample PDFs verified: Taxable value, CGST 9%/SGST 9% (Punjab), IGST 18% (other states), GSTIN 03BKOPJ0834L2Z2, Cross Media Production.
- 2026-10-22: Razorpay TEST keys saved via secrets (RAZORPAY_KEY_ID/SECRET). Existing integration reused (no duplicate /create-order routes): /api/payments/checkout = create order, /api/payments/verify = HMAC check. Verify now returns 400 for missing fields. Modal dismiss shows "Payment cancelled. No money was taken." Test-mode payments now use a separate TEST/<FY>/#### invoice series (billing_routes.issue_invoice, test_mode flag) so the real CMN series has no gaps. Webhook without RAZORPAY_WEBHOOK_SECRET returns 503 "Webhook not configured" and no longer sends a "payments down" alert. PaymentSuccess "Checking with Stripe" → "Still confirming your payment". Iteration 56: test card payment end-to-end passed (domestic card 5267 3181 8797 5449, OTP 123456); international cards rejected by the account. Test data cleaned (12 txns, invoice CMN/2026-27/0001, counter reset, wallet back to 0).
- Open: RAZORPAY_WEBHOOK_SECRET not set. Abandoned "initiated" orders are kept (one per Pay click).
- 2026-10-23: Choosing a credit plan / custom amount / AI Music Video smooth-scrolls to the checkout panel (lib/scroll.js revealSection: skips if already fully visible, clears the mobile floating buttons, scroll-mt-6 for heading space). Checkout header reads "You are paying for ₹30,000 · 324 credits" (checkout-selection). Selected cards get a pink ring + "Selected" badge. Show Bookings "Choose" opens the booking modal (now z-[60], above the WhatsApp button) and the card stays highlighted.
- Open: preview Razorpay keys return "Authentication failed" from Razorpay (checkout returns 503); keys need re-saving. The 324-credit purchase is not in the preview database (it was on the live site) and could not be confirmed against the Razorpay dashboard from here.
- 2026-10-23: Manual balance adjustment (Owner only) — backend/balance_adjust_routes.py: GET /api/admin/accounts/{id}/balances, POST /api/admin/accounts/{id}/adjust (preview then confirm with idem_key; typed reason required; add/deduct; artist purchased|referral credits, creator earnings|bonus ₹), GET /api/admin/adjustments/summary. Writes credit_transactions type "adjustment" (amount_inr null, status null, note "Added/Deducted by admin — reason") or creator ledger source "adjustment"; balance_adjustments + admin_audit_log; never invoices/payment_transactions. UI: Users.jsx expanded row (AccountBalances), AdminHome summary line, artist Wallet AdjustmentRow, creator Earnings "Adjustment" tag. Iteration 57 passed.
- Owner test purchase: any amount ≥ ₹1 (toggle + owner account ID only); credits = max(1, floor(amount / 92.59)) — unchanged rule from the old ₹10 test path. Normal custom purchases floor (₹1 → 0) but are blocked below ₹10,000.
- Connect to a Lawyer: bookable at 17 credits (legal_consult_routes.DEFAULT_CREDITS, override settings.pricing.legal_consult_credits); new card text; no "Booking opens soon"; Admin Pricing lawyer cost/includes fields no longer affect it.
- Average views replaces Engagement: backend/avg_views.py bands; influencers.avg_views (+_updated_at, _pending, _pending_at); artists get avg_views_band only; creator PUT /api/creator/my-profile/avg-views (25% rule), admin /api/admin/avg-views-reviews; startup migration cleared engagement fields (preview: 59 records had imported_engagement_rate, 0 had engagement_rate; count stored in settings migration_engagement_cleared). Iteration 58 passed.
- Open: older creator bonus/earnings award endpoints (/admin/creator-wallets/{cid}/bonus|earnings) are still open to any admin.
- 2026-10-23: Talent Directory self-serve listing (talent_listing_routes.py; db.talent_listings → published db.talent per role on approve; admin /admin/talent-profiles owner+manager; banner hidden once listed; sidebar "My Talent Profile"). Enquiries: POST /talent-enquiries notifies admins only — talent owner is not notified directly (admin-mediated via talent_contact_requests). Legacy POST /artist/talent-directory/listing endpoint still exists but is unused by the UI.
- Distribution report requests (dist_report_routes.py; settings distribution_report_rules lock_months=3 repeat_days=30; live_date set by admin or auto on "live"; admin /admin/distribution-reports; private files). Iteration 59 passed.
- Distribution featured-artist profiles (payload.featured_profiles) + automated checks stage (dist_checks.py: artwork/audio/fields/ISRC/date/explicit; pass → under_review with checks.state passed; fail → needs_fixing with plain reasons; admin Review queue on /admin/distribution). Uploads only allowed while needs_fixing or before checks start; stale running checks re-run after 5 min; needs-fixing card lets the artist edit release date/ISRC/explicit. Iteration 60 passed; post-test fixes self-checked only.
- NOT STARTED (requested 2026-10-23): labelled back links on all sub-pages with unsaved-form confirm + browser-back check; cart "Add more creators", one-click remove, "Added" state in directory, running cart summary, live 5-influencer counter, cart persistence across tab close/logout.









## 2026-10-26 — Back links, leave-form guard, cart persistence
- Shared `components/nav/BackLink.jsx` (origin-aware via `lib/navHistory.js`, fallback parent) on drilled-in pages; App.js now uses createBrowserRouter so `components/nav/LeaveGuard.jsx` (useBlocker + beforeunload) can warn "Leave this form? Your answers will not be saved." [Stay][Leave].
- Cart saved per user on the server (`backend/cart_routes.py` GET/PUT /api/cart, updated_at wins); local cart cleared on logout, restored on login. Brief draft saved inside cart.
- Directory: Added state + "Remove from cart", sticky CartSummaryBar; cart page: back link, "Add more creators", labelled Remove, live ChannelMix, distinct-creator counter "4 of 5 influencers — add 1 more…".
- DashboardLayout main uses overflow-x-clip (so sticky works).
- Tested: iteration_61 + iteration_62 (all retests pass).


## 2026-10-27 — Free Artist Audit retired
- Removed everywhere in UI (Our Services free cards, artist Free Services hub, dashboard usage bar (now 4) + "Start with a free audit" link, calculator "Included free", public/artist "Five free" → "Four", service page route, audit report page, admin Artist Audit nav/page, admin free-service label/config row, unused public FreeServicesPublic file).
- DB: service_pages slug free-artist-audit kept but published:false; "Artist Audit" pulled from settings.calculator_config.free_included. No requests/notifications referenced it. Backend POST /api/audit/requests returns 410; artist_audit removed from FREE_SERVICE_TYPES; two audit notification templates removed.

## 2026-10-27 — Calculator range ₹10,000–₹10,00,000
- calculator_routes DEFAULT: min/max, budget_steps bands (5k/25k/50k), quick_amounts, 12 reach anchors (flattened above ₹2L, deliberate), talk_from 200000 + talk_line. One-time migration flag `range_v3` on settings.calculator_v2. All editable in Admin → Calculator settings (validation on save).
- Calculator.jsx: index-based stepped slider, quick buttons from settings, manual box accepts any amount in range, Talk to Us line + button under estimate above ₹2L; disclaimer kept.
- Verified: ₹5,00,000 "Buy these credits" → /artist/wallet?budget=500000 → custom box 500000 → 5,400 credits → checkout summary ₹5,00,000 · 5,400 credits. App has no custom maximum.



## 2026-10-27 — Dashboard tiles, Expert Talk, creator signup review, admin contacts
- Admin Dashboard tiles all clickable to pre-filtered lists (+ Back to Dashboard via ?from=dashboard); new /admin/audit-log (owner). Stats re-pointed to the collections the lists read. Tested iteration_63 (100%).
- Expert Talk: statuses New/Scheduled/Closed (+ close outcome Spoke/Could not reach), one internal "What the artist needs" field; summary/assignee removed; artist sees Requested→Scheduled→Closed; internal fields stripped from artist APIs. Self-tested via curl + screenshot.
- Creator signup: Instagram normalised to bare handle (creator_onboarding.py), rate per reel required in country currency, user.approval=pending + rate_change_requests kind=signup; Accept/Negotiate(creator currency + message)/Decline reuse rate-request flow; catalogue gated on approval; FX from creator_bonus settings; campaign line_items store creator_currency + fx_inr_per_unit. Instagram clean-up: 3 user records fixed. Curl-tested negotiate→accept→visible.
- Admin contacts: components/admin/ContactActions.jsx (CallIcons + ContactLine, GET /api/admin/contacts/{id} admin-only) on Distribution, Campaigns, Campaign Drafts, Promo Verification; call/WhatsApp/mailto added on Legal Consultations, Queries, Call Requests, Business Enquiries.
- PENDING: creator screens consolidation (report given, not started); Distribution rework (Morni diagnosis given, not started); managed creators (not started); testing agent run for Expert Talk / signup / contacts.


## 2026-10-27 — Admin restructure (organise by WHO) — MAPPING SENT, AWAITING USER CHECK
- User request: replace 52-item sidebar with DASHBOARD / PEOPLE / WORK QUEUES / LEADS / PRODUCTS & PRICING / MONEY / SITE / ADMIN; person record hub pages (Creators, Artists, Businesses, Talent); one creator list (Live / Pending approval / Not taking work); Add creator form = signup fields, editable later; Excel import kept; global search by name/phone/email/IG; list every old action and where it lives after.
- Storage finding: two collections. db.users (role=creator: login, phone, email, wallet keys) and db.influencers (the card artists browse, rates, followers). Linked by influencers.creator_user_id; card created on approval. Preview: 59 imported cards, 4 creator accounts, 0 linked.
- Do not build until the user approves the mapping.


- 2026-10-27 user APPROVED mapping with corrections: bonus/FX settings → Pricing Engine; Distribution Reports → tab in Distribution; Business Enquiries → Enquiries "Business" filter + Business record; free-service settings + legal templates → "Services" (rename Paid Services → Services). Duplicate handling FIRST: match order IG handle (lowercase) → phone E.164 → email; signup links to existing card (no second card), goes to approval as an update; "Possible duplicate" chip with Link / Not the same person (remembered per pair); one row per person. States: Managed / Pending approval / Live / Not taking work. Users split + "Unclassified" filter; admins under Admin Team; counts must match. Plus global search, add form = signup fields (all editable, incl. photo, imported rows too), collapsible groups remembered per admin (Dashboard + People open by default), Phone Review / Photo Matching chips also work as batch filters, full person record pages, old-action checklist at delivery. No action dropped without asking.
- Duplicate check on PREVIEW data: 0 matches (4 creator accounts vs 59 cards; cards carry no phone/email; 2 accounts have no Instagram). Users: 15 = 7 artist + 3 business + 4 creator + 1 admin, 0 unclassified. Waiting for user go-ahead to build. The live data check has not been run.
- 2026-10-28 BUILT admin restructure: backend/people_routes.py (/api/admin/people/*: creators list one-row-per-person with states + duplicate pairs + link/not-duplicate, managed card create/edit with history in db.people_log, quote, card availability, creator record, accounts split + type + assign, account record, talent record, resolve, global search; link_signup on register/complete/type=creator). Private card fields hidden from the artist API. Frontend: grouped collapsible sidebar (adminNavGroups:<id>), AdminSearch, pages/admin/people/* (Creators list, CreatorForm, CreatorRecord, Accounts, AccountRecord, TalentRecord+Resolve, Hubs tabs), PersonLink on queues, AdminErrorBoundary, photo placeholder fix. Tested iterations 64 and 65 (backend 23/23, frontend pass). Old routes (/admin/users, /admin/influencers etc.) still work but are out of the sidebar.
- 2026-10-28 Managed creator delivery BUILT and TESTED (iteration_66, 16/16 after fixes). Team accepts the brief (POST /admin/promos/accept-for-creator), uploads drafts with on-behalf stamps on the draft and its versions, submits live links (POST /admin/promos/{did}/live; https only, same checks as the creator flow). Every step goes to people_log. Hidden fields are stripped from artist payloads. Creator-side reminders for no-login creators go to the card's assigned_to_id (or admins) via the team_managed_promo_reminder template. Artist cancel and the creators list now work for managed assignments. Manual payment log: creator_payments, owner/finance only, financial-year total from 1 April, corrections with a reason, audit log, no delete.
- Users filters: NOT built (waiting for the user). Counts: 9 artist+business accounts; country stored on 1 (7 have a phone that the country could be read from), signup path on 1, business kind on 0.
- 1 GB draft upload: NOT built (estimate given). Findings: creator page posts to /admin/upload/video, which is admin-only, so self-serve creators get 403. Single POST read fully into memory, 250 MB cap, no chunking. The ingress limit is not visible. Storage: 5 GB org quota per support (unverified).
- 2026-10-28 Service request tiles + 5-status pipeline (New/Contacted/In progress/Won/Closed, two clocks, owner, Closed reasons, 3-attempt rule, 10 AM owner summary, conversion view): investigation sent, NOT built. Tiles will come from db.service_pages (30 published). Preview data has no service recorded on: call_requests 2, home_enquiries 10 (only kind ai_video/promotion), calculator_leads 1, contact enquiry with free-text "Music Marketing"; support_queries has only a topic. Waiting on 5 decisions.
- 2026-10-28 SECURITY: campaign scoping fixed server-side. A creator only sees campaigns whose line_items include their card (via _creator_card_id/_creator_view in server.py). /campaigns, /campaigns/{cid}, /creator/campaigns-list, accept, campaign-drafts and song-link return 404 when the creator is not on it. Artists other than the owner get 404. The brief's song_file_url is now stored (it was being dropped by the CampaignBrief model) and must belong to the artist (db.campaign_songs). Booked creators get the promo_request_creator notice (in-app + email, no audio, no artist contact), sent in the background; managed creators go to the team. Tested in iteration_67 (25/25).
- 2026-10-28 Creator dashboard redesign: backend/creator_dash.py (/creator/dashboard, /creator/dashboard/promos, promos.csv, feature-interest/sponsored + admin count). Permanent gapless serials in creator_promo_serials (unique indexes + per-creator lock). Frontend: components/creator/dash/*, CreatorHome. Declined/Expired show "Not tracked yet" because no such mechanism exists. Tested in iteration_68 (14/14 + race stress 0 failures).
- 2026-10-28 Draft upload investigation (NOT fixed yet, waiting on a storage decision). Reproduced as a creator: 5 MB and 400 MB both returned 403 "Forbidden", because the creator page posts to the admin-only /admin/upload/video. As admin, 400 MB got through the ingress and the app returned 413 "Max 250 MB" after 17 s. The code reads the whole file into memory (await file.read()). Emergent object storage has no presigned URLs, no multipart and no delete, and a quota of about 5 GB. A true direct-to-storage upload needs an external bucket (S3/R2/GCS) with the user's keys.
- 2026-10-28 Creator draft upload FIXED at 250 MB: new POST /api/creator/upload/draft-media (creator role); the admin upload shares _store_draft_media. Accepts the 13 formats, checks the real file contents (_sniff_ok), reads in 1 MB pieces, and gives exact messages ("This file is 300 MB. The limit is 250 MB.", ".zip" list message, renamed-file message). Rejections are logged to db.upload_rejections (server + browser via POST /api/uploads/rejected); review with GET /api/admin/upload-rejections?days=14. Frontend lib/draftUpload.jsx (pre-check, progress + time left, real errors; a failed upload clears media_url, so nothing is submitted). Cloudflare R2 chosen; secrets R2_ACCOUNT_ID / R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY / R2_BUCKET requested. The R2 direct upload is not built yet. Review the rejection log around 2026-11-11.
- 2026-10-28 Campaign flow revised and draft review turned into a PAID add-on (backend/draft_review.py). Priced PER CAMPAIGN in bands: 1–5 creators = 5 credits, 6–15 = 15, 16+ = 25. Stored in db.settings{id:"draft_review"} with enabled=false by default; edited from Admin → Pricing → "Draft review add-on" card, changes logged in addon_pricing_history. /api/addon-pricing returns draft_review_bands only while it is on. Cart: one line "Draft review — N creators — X credits"; if the band changes, a draft-price-moved notice appears and must be acknowledged; the server returns 409 on a stale price. When it is not bought: a plain warning plus a required checkbox, stored as campaign.no_draft_ack {ticked, at, by, text}. Per-creator notes go in campaign.creator_notes; each creator sees only their own (my_note). Buy later: POST /api/artist/campaigns/{cid}/draft-review prices the band on the creators still awaiting (not posted, not cancelled) and restarts their 3-day draft clock (draft_clock_from). Refunded in full only when every creator is cancelled (refund_if_all_out, hooked into artist_cancel). Campaigns without a draft_review field (legacy) keep draft review at no charge. No-draft timeline: creator accepts, then POST /api/creator/campaigns/{cid}/post-direct (admin: /api/admin/campaigns/{cid}/post-direct for managed creators) creates a campaign_drafts doc with no_draft=true and live pending. No draft deadline, draft reminders or approval window; post_due_reminder and post_missed_* are used instead. Creator /creator/drafts has an "Assigned to you" list (Accept brief, a "Draft required before posting" / "Post directly — no draft needed" badge, the artist's note, a direct-post form). The creator layout has a notification bell with a WebAudio chime for new promo requests. norm_url now keeps the YouTube ?v= id. Tested in iteration_69 (19/19 backend + UI flows).
- Known gaps: creators cannot decline a brief (no such flow), so a creator who never accepts keeps the draft-review refund from triggering; the browser may block the chime until the creator has clicked on the page.
- 2026-10-28 Draft review switched ON (bands 1–5:5, 6–15:15, 16+:25; test_iteration69 "disabled" assertions now expected to fail). Creator Decline built: POST /api/creator/campaigns/{cid}/decline and /api/admin/promos/decline-for-creator (managed), allowed only before accept. Reasons: not_available / not_my_content / rate_too_low / not_this_song, kept private and never sent to the artist. rate_too_low sets influencers.rate_review (chip on the creator record, cleared via /api/admin/people/creators/card/{id}/rate-review/clear). Declining is not a black mark. Decline creates campaign_assignments with status "declined", refunds that creator's credits at once, sets the delivery to "Creator unavailable", notifies the artist (creator_unavailable_artist) and offers the existing replace flow (replace now allows declined slots). Draft review is refunded when every creator is out. Accept and decline race guard: promo_slot_locks unique _id (draft_review.claim_slot). Song link and draft access are blocked after decline. Tested in iteration_70 and the follow-up fixes (37/37 pass except 2 obsolete "disabled" checks).
- 2026-10-28 Replacement cost confirm: POST /api/artist/campaigns/{cid}/assignments/{aid}/replace-quote returns refunded / replacement / difference / draft_review band-up / total_charge / balance_after / short. /replace now requires expected_total (409 if stale, 402 if short, nothing charged before confirm) and upgrades draft_review_purchase when the band rises (tx draft_review_band_up). UI: ReplaceConfirm dialog in the catalogue's replace mode. Rate to review is a chip separate from Rate unconfirmed. Flagged only on the 2nd "rate too low" decline (influencers.rate_decline_count, rate_decline_last_at); rows show last confirmed date, count and latest date, sorted by count. A top line shows 30-day declines and refunded credits (assignment.refund_credits). The flag clears only on a rate edit (any path) or POST /rate-review/checked (sets rate_confirmed_at today); both reset the counter. Tested in iteration_71 (9/9 + UI).
- 2026-11-02 Catalogue = the creator card (db.influencers) is the single record (backend/catalogue.py). catalogue_status: live / pending / declined / paused. LIVE_Q (live + active + not "not taking work" + rate confirmed + cost>0) is applied in every artist-facing query (list, detail, availability, split-preview, campaign create, replace-quote); internal fields are excluded from PUBLIC_INF_PROJ. Approve: POST /api/admin/people/creators/card/{id}/approve, blocked until photo, name, IG, followers, avg views, content type, confirmed rate and availability are present ("Cannot approve: …"). Accepting a signup rate request auto-approves when the profile is complete. Decline: 6 reasons, each with its own creator message, plus an optional note and a private internal_reason (card.decline). Pause/resume with a reason. Live/paused edits to photo, followers, content types and channels go to card.pending_changes (approved on the record); avg views are always queued. Notifications: creator_live, creator_profile_declined. A one-time migration (settings catalogue_migrated) set the 59 imported cards to pending: 59/59 have no confirmed rate, no photo and no confirmed followers. Creators list state is now catalogue-derived, and Managed is a no-login filter. Tested in iteration_72 (13/13 + UI, all five confirmations PASS); minor follow-ups fixed afterwards.
- 2026-11-02 Creator dashboard cards: every card is plain (white, #EDEDF0 border). DashCard uses selected as the real state (Total Earned is selected on load); hover (only on devices with a fine pointer) and keyboard focus borrow the gradient. One coloured card at a time, a 150ms overlay-opacity and text transition, focus ring, Enter opens. Each card opens something: completed/requests scroll the promo list to a preset filter (new "completed" filter = verified or paid); on-time explanation; not-completed breakdown; earnings breakdown; withdrawn → /creator/earnings#withdraw-requests; available → /creator/earnings; on-hold panel. Variant ?look=brand keeps the numbers in gradient text on the plain cards. Tested in iteration_73 (all pass).
- 2026-11-06 Distribution (backend/dist_ops.py):
  - **Downloads:** admin download of the original audio, original artwork and an "all" zip (stored, not recompressed, with metadata CSV), named "Artist - Title.ext". 10-minute HMAC signed link (/api/admin/dist-download), admin-only, every download logged in dist_download_log, RFC 5987 filenames.
  - **Artwork check:** server-side PIL check on upload and as a pre-check at selection (/api/artist/distribution/artwork-check): ≥3000², square, RGB (rejects CMYK and transparency), JPG/PNG. Dimensions are stored and shown.
  - **Credits:** credits use tag-chip fields (Enter or comma; committed on blur and on submit).
  - **Release date:** at least 7 days out (backend and the picker's min), defaulting to the next Friday, with reco and approval text. The artist changes it directly until a platform starts, then it becomes a request (date_change_request) the admin approves or declines.
  - **Went live on:** only when status is Live, cleared on leaving Live.
  - **Title Case:** suggestions with "use this" (fix-text), changing only all-lowercase words.
  - **Admin deadlines:** deadline view with this week / next week / later and at-risk rows in red; the sidebar Distribution badge shows the at-risk count.
  - **Artist side:** dashboard tile "Distribution — free with your account" with status; release cards show "Live in N days" and a red missed-date notice.
  - **Testing:** iteration_74 (16/17; download crash fixed, test updated).













---
History from 2026-11-06 onwards lives in /app/memory/CHANGELOG.md; backlog in /app/memory/ROADMAP.md.

