# CrossMedia Networks — Developer Handover

Live site: https://crossmedianetworks.com

CrossMedia is a music-promotion marketplace. **Artists** buy credits and spend them on influencer promos, distribution, page bundles, show bookings and other services. **Creators** (influencers) are booked by artists, submit drafts and get paid into a wallet. **Admins** run everything from `/admin`.

---

## 1. Tech stack

| Layer | Tech |
|---|---|
| Frontend | React 19 (Create React App + CRACO), React Router 7, Tailwind CSS 3, shadcn/ui (`src/components/ui`), lucide-react icons, sonner toasts, axios |
| Backend | Python 3.11, FastAPI 0.110, Motor 3.3 (async MongoDB driver), Pydantic, ReportLab (PDF invoices), openpyxl (Excel import/export) |
| Database | MongoDB (single database; name comes from `DB_NAME`) |
| Hosting | Emergent platform (Kubernetes). Supervisor runs the backend on `0.0.0.0:8001` and the frontend on `:3000`. The ingress sends every `/api/*` request to the backend and everything else to the frontend. |

**Rule:** every backend route starts with `/api`. The frontend only calls the backend through `process.env.REACT_APP_BACKEND_URL`.

## 2. Folder structure

```
/backend
  server.py              App entry: auth, users, core routes, startup/seed, router wiring (large file)
  admin_access.py        Admin roles (Owner / Manager / Team Member / Finance), section permissions, owner-approval queue, audit middleware
  admin_team_routes.py   Team invites, suspension, sessions
  credit_rates.py        CREDIT PRICING ENGINE (see section 7)
  catalogue.py           Creator (influencer) catalogue: approval rules, live/bookable status
  people_routes.py       Admin "People" records: creators, artists, businesses, talent; change history (people_log)
  creator_desk.py        Admin Creator Record page: rate workflow, approve/negotiate/reject
  creator_removal.py     Remove creators (7-day recycle bin) or archive them
  bulk_followers.py      Bulk follower / average-views paste update
  promo_routes.py        Campaign drafts, promo verification, cron sweeps
  creator_wallet_*.py    Creator earnings wallet (on-hold → available), advances, bonuses
  payout_routes.py       Creator withdrawals
  payments_rzp.py        Razorpay credit purchases + webhook
  billing_core.py, invoicing.py   GST invoices / credit notes (PDF)
  wallet_spend.py        Artist credit wallet spending / refunds
  dist_*.py              Music distribution operations
  pages_bundle_routes.py Instagram page bundles (Excel inventory)
  legal_*.py, talent_*.py, referral_routes.py, password_reset.py, two_factor_routes.py, ...
  storage.py             File uploads (Emergent object storage)
  email_util.py, messaging.py, notifications.py, notification_templates.py   Email, WhatsApp, in-app notifications
  tests/                 pytest suites (backend/pytest.ini)
  requirements.txt

/frontend
  src/App.js             All routes
  src/pages/public       Marketing site, login, signup, password reset
  src/pages/artist       Artist dashboard (credits, influencer marketing, distribution, services)
  src/pages/creator      Creator dashboard (profile, drafts, wallet)
  src/pages/admin        Admin panel (AdminLayout.jsx = sidebar)
  src/pages/enterprise, src/pages/shared
  src/components         Shared UI; ui/ = shadcn components
  src/lib                api.js (axios + auth token), counts.js (K/M number format), dates.js (date format), money.js
  src/context            AuthContext
  package.json

/.emergent/crons.yml     Scheduled jobs run by the platform (see section 9)
/memory                  Product notes: PRD.md, CHANGELOG.md, ROADMAP.md
```

## 3. Running locally

You need Python 3.11, Node 18+ with Yarn 1.x, and MongoDB 6+ (local, or an Atlas connection string).

1. Clone the repo.
2. Start the backend:
   ```bash
   cd backend
   python3.11 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt --extra-index-url https://d33sy5i8bnduwe.cloudfront.net/simple/
   # create backend/.env with the variables in section 4
   uvicorn server:app --host 0.0.0.0 --port 8001 --reload
   ```
   The extra index is needed for the `emergentintegrations` package. On first start the app seeds default settings and the Owner admin from `ADMIN_EMAIL` / `ADMIN_PASSWORD`.
3. Start the frontend:
   ```bash
   cd frontend
   yarn install
   # create frontend/.env with REACT_APP_BACKEND_URL=http://localhost:8001
   yarn start            # opens http://localhost:3000
   ```
4. Log in at `http://localhost:3000/login` with the admin email and password from your `.env`.
5. Run the tests with `cd backend && pytest`. Tests need a running backend and a **non-production** database.

Use Yarn, not npm, for frontend packages. After adding a Python package, run `pip freeze > requirements.txt`.

## 4. Environment variables (names only)

### backend/.env

| Name | Purpose |
|---|---|
| `MONGO_URL` | MongoDB connection string |
| `DB_NAME` | Database name |
| `CORS_ORIGINS` | Allowed frontend origins (comma-separated) |
| `JWT_SECRET` | Signs login tokens |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Seeded Owner account |
| `SITE_URL` | Public site URL used in email links |
| `EMERGENT_EMAIL_KEY` | Emergent-managed transactional email |
| `EMAIL_FROM_NAME`, `EMAIL_REPLY_TO` | Email sender details |
| `ADMIN_DIGEST_EMAIL` | Inbox for team digest emails |
| `EMERGENT_LLM_KEY` | Emergent universal key; used for object storage (uploads) |
| `INTEGRATION_PROXY_URL` | Optional override for the Emergent integrations host |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | Credit purchases |
| `RECAPTCHA_SECRET_KEY`, `RECAPTCHA_MIN_SCORE` | Bot protection on public forms |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM` | WhatsApp OTP and messages |
| `WHATSAPP_PROVIDER`, `WHATSAPP_DEV_MODE` | WhatsApp provider choice; dev mode logs messages instead of sending them |
| `WEBHOOK_CRON_SECRET` | Bearer token that platform cron calls must send |
| `STRIPE_API_KEY` | Legacy; current purchases use Razorpay |

### frontend/.env

| Name | Purpose |
|---|---|
| `REACT_APP_BACKEND_URL` | Backend base URL (no trailing `/api`) |
| `REACT_APP_RECAPTCHA_SITE_KEY` | reCAPTCHA v3 site key |
| `WDS_SOCKET_PORT`, `ENABLE_HEALTH_CHECK` | Dev-server / platform settings |

`.env` files are not in the repo. Ask the owner for the values; production values live in the Emergent deployment secrets.

## 5. Database collections

MongoDB has no fixed schema. Documents use a string `id` (UUID), never `_id`, in the API, and dates are ISO strings in UTC.

### Accounts & access

| Collection | What it holds |
|---|---|
| `users` | Every account. `role` is artist / creator / admin / business; `admin_role` is owner / manager / team_member / finance. Also `email`, `password_hash` (bcrypt), `auth_provider`, `google_sub`, `verification_status`, `sessions_cut_at`, `archived` |
| `admin_invites`, `admin_sessions` | Team invites (48h expiry) and admin sessions |
| `owner_approvals` | Owner approval queue |
| `admin_actions` | Immutable admin audit log |
| `admin_audit_log` | Older admin audit log |
| `email_verifications` | Email verification links |
| `password_reset_tokens`, `password_reset_requests` | Password reset |
| `otp_codes` | WhatsApp one-time codes |
| `twofa_attempts` | Two-factor login attempts |
| `signup_attempts` | Sign-up rate limiting |

### Creators

| Collection | What it holds |
|---|---|
| `influencers` | The creator catalogue card: `name`, `handle`, `photo_url`, `followers` / `imported_followers` / `avg_views` (**full numbers**, shown as K/M), `cost_inr` (rate), `catalogue_status` (pending / live / rejected / archived), `creator_user_id` (link to `users`), `rate_unconfirmed`, `pending_changes` |
| `people_log` | Immutable field-change history for People records (`keys`, `field`, `old`, `new`, `by`, `at`) |
| `creator_profile_log` | Creator profile change history |
| `creator_discussion` | Rate discussion between team and creator |
| `rate_change_requests` | Creator-requested rate changes |
| `creator_rejections` | Internal note kept after a creator is rejected |
| `creator_imports` | Creator Excel imports |
| `creator_dup_dismissals` | "Not the same person" decisions on possible duplicates |
| `creator_bin` | Removed creators, kept 7 days |
| `creator_wallets` | Creator balances: `available`, `pending` (on hold), `total_earned` |
| `creator_wallet_ledger` | Every creator earning movement |
| `creator_advances`, `creator_bonuses` | Advances and bonuses |
| `creator_payments` | Manual payments to managed creators |
| `payout_details`, `payout_requests`, `withdrawals` | Creator bank details and withdrawals |
| `creator_reliability`, `creator_promo_serials` | Creator reliability events; promo serial numbers |

### Campaigns

| Collection | What it holds |
|---|---|
| `campaigns`, `campaign_songs` | Campaigns and the songs they promote |
| `campaign_assignments` | Creators booked on each campaign |
| `campaign_drafts` | Promo drafts and review; `live.status` is `verified` once the post is confirmed live |
| `redrafts` | Paid re-drafts |
| `promo_slot_locks` | Promo slot reservations |
| `carts` | Artist carts |

### Artist money

| Collection | What it holds |
|---|---|
| `artist_wallets` | `purchased_credits`, `bonus_credits` |
| `wallet_transactions`, `wallet_ledger`, `credit_transactions`, `payment_transactions` | Credit purchases and spending |
| `wallets` | Older wallet data |
| `invoices`, `credit_notes`, `billing_addresses`, `counters` | GST invoicing and invoice numbering |
| `balance_adjustments` | Manual credit balance changes by admins |
| `credit_rate_history` | Every change to the credit rates |
| `credit_packages` | Older credit packages |

### Services

| Collection | What it holds |
|---|---|
| `services`, `service_packages`, `service_pages`, `service_orders` | Paid services, their packages, marketing pages and orders |
| `addon_pricing_history` | Price changes on add-ons |
| `pages_packages`, `pages_bundle_sheets` | Instagram page bundles and their Excel inventory |
| `show_bookings_campaigns`, `show_booking_leads` | Show bookings |
| `legal_*` | Legal documents, templates, consultations, acceptances |
| `talent*` | Talent profiles, listings, enquiries, consents, terms |
| `referrals`, `referral_log` | Referral programme |

### Content & site

| Collection | What it holds |
|---|---|
| `homepage_content`, `site_config`, `settings` | Homepage text, site sections, key/value settings (by `id`, e.g. `credit_rates`, `billing_settings`, `creator_staleness`) |
| `portfolio`, `success_stories`, `testimonials`, `showcase_artists`, `showcase_labels` | Showcase content |
| `news_updates`, `whats_on_items` | News and "What's on" items |

### Leads & enquiries

| Collection | What it holds |
|---|---|
| `enquiries`, `home_enquiries`, `business_enquiries` | Enquiry forms |
| `call_requests`, `calculator_leads`, `calculator_saves` | Call requests and budget-calculator leads |
| `support_queries`, `queries` | Support questions |
| `free_service_requests`, `mgmt_applications` | Free-service requests and management applications |

### Notifications & logs

| Collection | What it holds |
|---|---|
| `notifications` | In-app notifications |
| `notification_templates`, `notification_template_history` | Email/WhatsApp templates and their edit history |
| `notification_log` | Delivery log |
| `site_visits`, `whatsapp_clicks`, `public_rate_hits` | Analytics and rate limiting |
| `cron_runs` | Scheduled-job runs |
| `cleanup_log` | Records removed by clean-ups |
| `uploads` | Uploaded files (`storage_path`) |

## 6. Third-party integrations

| Integration | Where | Notes |
|---|---|---|
| **Razorpay** | `backend/payments_rzp.py`, artist Buy Credits page | INR credit purchases. Live or test mode comes from the key itself. The webhook is verified with `RAZORPAY_WEBHOOK_SECRET`. Without keys, payments are disabled. |
| **Google reCAPTCHA v3** | `server.py` `verify_recaptcha`, public forms | Scores below `RECAPTCHA_MIN_SCORE` are rejected. It is skipped if no secret is set. |
| **Emergent-managed email** | `backend/email_util.py` | Transactional email (password reset, invites, digests, notifications) via `EMERGENT_EMAIL_KEY`. |
| **Twilio WhatsApp** | `backend/messaging.py` | OTP codes and alerts. Set `WHATSAPP_DEV_MODE` to log messages instead of sending them. |
| **Emergent object storage** | `backend/storage.py` | All uploads: photos, drafts, Excel files, legal documents. |
| **Google sign-in (Emergent-managed)** | `server.py` `google_session` / `google_complete` | Optional Google login next to email and password. |
| **Modash** | — | **Not integrated.** Creator follower and view figures are entered by the team (forms, Excel import, bulk paste box) or by creators, then reviewed. Nothing is fetched from Instagram. |
| **Stripe** | `invoicing.py` (label only) | Legacy; not used for live payments. |

## 7. Credit pricing engine (`backend/credit_rates.py`)

Every credit figure on the site comes from two rates, stored in `settings` id=`credit_rates`. The Owner edits them in Admin → Pricing, and each change is logged in `credit_rate_history`.

- `purchase_price_inr` (default ₹92.59) is what an artist pays per credit, including GST.
- `creator_value_inr` (default ₹65) is what one credit is worth to a creator, or as cost.

How each figure is calculated:
- **Buying credits:** `credits = floor(rupees / purchase_price_inr)`. The plans are ₹10k / ₹30k / ₹50k / ₹1L, plus the AI Music Video plan. A custom amount must be at least `min_custom_inr`.
- **Booking a creator:** the creator's rate `cost_inr` converts to `ceil(cost_inr / creator_value_inr)` credits (`cost_credits`).
- **In-house services:** the rupee price converts to `ceil(inr / purchase_price_inr)` credits (`price_credits`).
- **Margin view** (`breakdown`, shown only to Owner/Finance): artist pays − GST − gateway fee (`gateway_fee_pct`) − creator payout = net margin.
- **Rounding:** costs round up and purchases round down.
- **No volume discount**, on purpose. Large budgets go through "Talk to Us".
- **Privacy:** the creator value per credit, rupee rates and margins are removed on the server from every artist and creator API.

Artist wallets have *purchased* and *bonus/referral* credits, and some services restrict which kind can be spent (`wallet_spend.py`). Creator earnings go to `creator_wallets.pending` (on hold) and are released to `available` by the promo sweep after the hold period.

## 8. Admin panel

- Lives at `/admin`; the sidebar is in `frontend/src/pages/admin/AdminLayout.jsx`.
- **Roles** (`admin_access.py`):
  - **Owner** has everything.
  - **Manager** and **Team Member** can edit the operational sections: People, campaigns, promo, re-drafts, distribution, show bookings, expert talk, leads. Only a Manager can approve creators.
  - **Finance** can edit the Finance section.
  - Products / Site / Team (prices, site settings, team) are Owner-only.
  - Per-person section overrides are set in Admin → Team.
- **Enforcement:** `AccessMiddleware` maps each `/api/admin/*` path to a section and checks the role on the server.
  - **Owner-only actions:** if a non-owner tries one (prices, money, approving a creator's rate), it goes into the Owner approval queue (`owner_approvals`, Admin → Approvals) instead of running.
  - **Audit:** every admin write is recorded in `admin_actions` (Admin → Audit log).
- **Sessions** end after 60 minutes idle. Suspended accounts lose their sessions at once.
- **Creators** (Admin → People → Creators):
  - **Statuses:** In discussion / Approved / Rejected.
  - **Creator record page:** has prev/next and approve-at-rate, negotiate and reject actions.
  - **Bulk tools:** bulk follower / views paste, and Excel import.
  - **Clean-up:** remove (7-day recycle bin, Owner only, no history) or archive (creators with history).
- **Number rule:** followers and views are typed in thousands (K) but stored as full numbers. Show them with `fmtK` from `src/lib/counts.js`.
- **Date rule:** dates are always shown with the month in letters (`16 Nov 2026`) using `src/lib/dates.js`.

## 9. Scheduled jobs (`.emergent/crons.yml`)

The platform calls these endpoints with `Authorization: Bearer $WEBHOOK_CRON_SECRET`:

- `promo-sweep` (every 15 min): draft auto-approval, reminders, overdue flags, earning release, and recycle-bin purge.
- `redraft-sweep` (every 15 min).
- `legal-consult-sweep` (daily).
- `referral-expiry` (daily).
- `stale-digest` (monthly).

The platform allows at most 5 crons, so new periodic work should hook into `promo_routes.EXTRA_SWEEPS`.

## 10. Deployment

**On Emergent (current hosting)**
1. Push changes to the preview workspace and test on the preview URL.
2. Click **Deploy / Re-publish**. Production secrets are managed in the deployment **Secrets** tab, not in `.env` files.
3. Changes to `crons.yml` take effect on the next deploy.

**Self-hosting**
1. Build the frontend with `cd frontend && yarn build`, which produces `frontend/build` (static files). Set `REACT_APP_BACKEND_URL` **before** building.
2. Serve the build from any static host or CDN, with an SPA fallback to `index.html`.
3. Run the backend with `uvicorn server:app --host 0.0.0.0 --port 8001 --workers 2` behind a reverse proxy that sends `/api/*` to it.
4. Use a managed MongoDB and set every backend variable from section 4.
5. Point the Razorpay webhook at `https://<domain>/api/webhook/razorpay`.
6. Recreate the scheduled jobs from section 9 with any cron service. Each one is a POST with the bearer token.
7. Back up MongoDB daily. Payment, invoice and creator-earning records must never be deleted, for accounts and TDS.
