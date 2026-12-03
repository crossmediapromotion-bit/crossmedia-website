# Cross Media — Changelog (continues from PRD.md history)

## 2026-11-06
- **Admin team access (backend/admin_access.py, admin_team_routes.py):**
  - **Roles:** Owner / Manager / Team Member / Finance, plus a per-person section tick list (users.admin_sections). Legacy campaign_executive and content_editor are read as team_member.
  - **Enforcement:** one pure-ASGI AccessMiddleware covers all of /api/admin/*. Sections are decided by path. Owner-only: every DELETE, products/pricing/settings, site/public pages, team, payments. Finance is read-only outside finance.
  - **Approval queue:** owner-only money and rate actions from non-owners return 202 and go to db.owner_approvals (withdrawals, 50% advance, refunds, credit adjustments, rate approval and rate edits, bonus approval). The Owner approves or declines at /admin/approvals (decline needs a reason). Approval replays the original request internally as the Owner. The requester is notified (owner_approval_needed, approval_decided) and sees results at /admin/approvals/mine.
  - **Invites and suspension:** invites last 48h, never for Owner. Suspend/reactivate: suspended accounts are refused at login and every open session ends (sessions_cut_at, admin_sessions). Admin sessions expire after 60 minutes idle.
  - **Action trail:** every admin mutation is written to db.admin_actions with who, when, path, and old→new values from before/after record snapshots. It shows on the record via RecordHistory (release, creator, account, campaign). The Team screen shows last sign-in and actions this month.
  - **Exports and secrets:** CSV exports are logged with name and count. Admin JSON responses are scrubbed of env secret values.
- **Dates:** the month is always in letters ("6 Nov 2026"). Date.prototype.toLocale(Date)String is patched globally for bare calls (lib/dates.js). Backend uses dist_ops.fmt_date in CSV, emails and messages.
- **Release date treatment:** the ReleaseDate component (normal / amber 3–7 days / red <3 / OVERDUE / live) appears on the admin list rows and record, deadline view, admin dashboard "Upcoming releases", sidebar badge colour (red/amber), artist tile and release list. Record fields are 14px labels and 16px values with a copy button.
- **Distribution stores (backend/dist_stores.py):**
  - **Store list:** an Owner setting with name and domain(s), used for new releases. "Not going here" per release.
  - **Bulk tools:** SET ALL STORES TO, and Mark release live (release live, all stores live, went-live today). Mark release live asks for confirmation (409 confirm_early) if it is before the release date. Went-live earlier than the release date also needs confirmation.
  - **Store edits:** per-store rows stay editable, and a "slipped" notice shows when a store leaves Live.
  - **Links:** a paste-all-links box matches links by domain. One "X is live." email and in-app message with all links (live_email_sent_at), and a green live panel on the artist side.
- **Artist sidebar:**
  - **Order:** Dashboard, Influencer Marketing, Distribution, More Services (renamed from Our Services), Credit Wallet, Refer & Earn, My Campaigns, Find Talent, Brand Collabs, Show Bookings, Notification settings, Raise a Query.
  - **Tiles:** the Influencer Marketing tile shows the live creator count from /api/public/creator-count; the fake "5000+" is removed.
- **Talent profile:** My Talent Profile is merged into the top of Find Talent (MyTalentBlock, three states). /artist/talent-profile redirects to /artist/find-talent#my-profile. The dashboard banner links there and is hidden once listed.
- **Testing:** iteration_75 (22/22 backend + UI). Its minor findings were fixed: export count, expired invites, scrubbing on all methods, queue dedupe by body, legacy refund type check, history refresh, genre placeholder, store placeholder, live links only for live stores.

## 2026-11-10
- **Clickable rows:** admin list rows open their record (components/admin/useRowOpen.js). Pointer and hover, Enter from the keyboard, Cmd/Ctrl/middle-click for a new tab; inner links, buttons and inputs are ignored.
  - **Distribution:** opens /admin/distribution?release=<id> (single full record + "All releases").
  - **Other lists:** Campaigns, Campaign drafts, Promo verification and Re-drafts open /admin/campaigns/<id>. Show bookings opens the Manage panel (/admin/show-bookings?open=<id>).
- **Distribution row layout:** a fixed two-column grid with the actions pinned top-right.
- **Early-live check:** it now runs whenever a release becomes or stays Live and the date changes (it uses the stored live_date or today). Confirmation is saved in live_early_confirmed {by, at, message}. release_info.early_live and early_confirmed drive a red banner, a row chip and the ?early_live=true filter.
  - **Production at that time (read-only):** "tu mil gai" went live 10 Nov, release 14 Nov, confirmed by Cross Media Admin. "Sidhu tribute" went live 6 Nov, release 16 Nov, not confirmed. Neither was changed.
- **Pages bundles:**
  - **Form:** Name, Description, Category (from an admin-controlled list in settings.bundle_categories, editable on the Pages bundles tab), Rupee cost with auto credits, "Display position" (renamed from Order; it is the listing sort_order, behaviour unchanged), Published.
  - **Sheet upload:** one Excel upload (POST /admin/pages-packages/{pid}/sheet) keeps every heading, reports rows read and problems, and a new upload replaces the old one.
  - **Before buying:** GET /pages-packages returns name, description, category and credits only.
  - **Cart quantity:** shown as repeated ids (stepper default 1, max 20). Checkout charges per unit and snapshots campaign.bundle_sheets.
  - **After buying:** GET /campaigns/{cid}/bundles and .../sheet.xlsx are buyer-only; cost-like columns are stripped.
- **Fixes from iteration_76 tester:**
  - **Uploads:** AccessMiddleware no longer blanks multipart bodies, so admin uploads work again. This bug was live in production until the next publish.
  - **Cart:** keeps bundle quantities.
  - **File names:** downloads use RFC 5987 filename* for non-Latin names.
- **Forgot password (backend/password_reset.py):**
  - **Requests:** the same message and ~1.2s timing for every email, and emails go out in the background. Limits are 3 per email and 10 per IP per hour, using the right-most X-Forwarded-For hop.
  - **Links:** hashed tokens that work once, last 1 hour and are superseded by a newer request. Google-only accounts get an explanatory email instead.
  - **New password:** rules are 8+ characters and not a common password; one field with show/hide.
  - **After the change:** sessions_cut_at signs out every older session (checked in get_current_user for all roles) and a confirmation email is sent. Admins are logged in admin_audit_log with the IP. TOTP users get the 2FA challenge instead of an automatic sign-in. Pages: /forgot-password and /reset-password.
  - **Testing:** iteration_77 (15/15). The two HIGH findings (IP spoofing, 2FA bypass) were fixed afterwards and not retested.
- **Creator record desk (backend/creator_desk.py, pages/admin/people/CreatorDesk.jsx):**
  - **Navigation:** the nav bar has Back (restores filter, search, the row scrolled into view and highlighted), "N of M", Previous/Next and the arrow keys. The list order is kept in sessionStorage cm_creator_nav.
  - **Header and actions:** photo, name, @handle with a coloured InstagramLink, followers, city and content type, status chip. Two Approve buttons ("at the asked rate" and "at the We-pay rate") call POST approve-at, which sets cost_inr, keeps asked_inr and makes the creator live. Approval is gated by catalogue.approve_missing (photo, Instagram, followers, rate). Negotiate uses POST offer: an append-only db.creator_discussion entry, the open rate request is marked countered, and the creator gets creator_rate_offer. Reject uses the existing reasons; it now clears the profile fields and writes db.creator_rejections, shown at the top when the same handle comes back. Add bonus scrolls to the existing bonus section. Next opens automatically after approve or reject.
  - **Rate and figures:** They asked / We pay / Artist pays (live via quote-credits) / Followers with ₹ per 1K. Working figures with the Not completed breakdown, and the discussion newest first.
  - **Elsewhere:** InstagramLink is also on the admin list, the artist roster card and the campaign delivery rows. approve-at is Owner-queued for non-owners.

## 2026-11-10
- **Followers / average views in K:**
  - **Storage:** the database still holds the full number (25000), and nothing already stored was reinterpreted.
  - **Typing:** admin forms take thousands through components/KInput.jsx (×1000 on save, ÷1000 on load). It shows a live Indian-format line ("25 = 25,000 followers"), warns above 10,000 and rejects letters and symbols. This applies to CreatorForm, the Influencers inline StatCell and the Add influencer form.
  - **Display:** one helper, lib/counts.js fmtK, on the admin list, record, desk, CreatorProfiles, CreatorMoney, campaign screens and the artist roster card. Posts stays a plain count.
  - **Server checks:** the stats PATCH now returns 400 for non-numeric input.
  - **Production audit (read-only):** influencer followers range 25000–25000; the lowest stored follower figure anywhere is 1200 (a creator channel). No text values such as "10k" are stored, so no migration was needed.
- **Remove / Archive creators (backend/creator_removal.py):**
  - **Endpoints:** plan, apply, bin and restore under /api/admin/people/creators/removal.
  - **Rules:** history (promos, campaigns, ledger, payments, advances, bonuses, withdrawals, ₹ paid) forces archive. Permanent removal is Owner-only and needs the typed @handle (or "REMOVE N" when several are removed).
  - **Recycle bin:** db.creator_bin holds removed records for 7 days; the 15-min promo cron sweep purges expired entries. Restore is Owner-only and returns 409 if the handle, email or phone has been reused.
  - **Archive:** sets archived, catalogue_status=archived, nulls handle/email/phone (originals kept in archived.identity) and cuts sessions.
  - **Both actions:** delete matching creator_rejections and write an admin_actions entry with a snapshot.
  - **Old delete retired:** DELETE /admin/influencers/{iid} now returns 410; the trash icon opens the new dialog.
  - **UI:** list checkboxes, bulk bar, a "Recently removed" chip, and Remove/Archive on the record page.
  - **Testing:** iteration_78 — backend 13/13; UI bugs fixed (dialog now uses a portal; restore button hidden for non-owners).


- **Bulk follower update (backend/bulk_followers.py, components/admin/BulkFollowers.jsx):**
  - **Where:** POST /api/admin/people/creators/bulk-followers, opened from the "Update followers" button on the Creators list.
  - **Input:** paste one "handle K-figure" per line; @, commas and instagram.com links are fine. It saves straight away (user's choice) and stores the full number.
  - **Imported creators:** only imported_followers is replaced, so they stay unconfirmed (user's choice).
  - **Results:** each change is written to people_log; the response lists updated, unchanged, not found and unreadable lines. Values above 10,000 get "Did you mean 25K?"; duplicates and text are rejected.
  - **Testing:** curl and a mobile UI check.
- **Bulk update now covers average views too:**
  - **Format:** each line is handle, followers K, then views K (optional); "-" skips a value.
  - **Views:** setting them writes avg_views_updated_at and clears avg_views_pending.
  - **Dates:** imported creators get imported_followers_updated_at.
- **Stale followers alert:** people_routes _chips adds followers_stale (followers_updated_at / imported_followers_updated_at / created_at older than 60 days) and followers_checked_at.
  - **On the Creators list:** a "Followers 60+ days old" chip and an amber "Followers old · date" badge. All 59 imported creators are currently flagged.

