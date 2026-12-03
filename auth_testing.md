# Emergent Auth Testing Playbook (saved by main agent for Google Sign-In work)

Full playbook returned by `integration_playbook_expert_v2` (Emergent-managed Google Auth). Key points captured for the QA agent to reference:

## Flow
1. Frontend: `window.location.href = https://auth.emergentagent.com/?redirect=${encodeURIComponent(window.location.origin + '/auth/callback')}`
   - REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
2. Emergent returns to `{redirect}#session_id=...` — frontend detects the hash synchronously in `useLocation().hash` **inside the router**, not in a useEffect (race condition with StrictMode).
3. Backend exchanges the session_id at `GET https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data` with header `X-Session-ID: <session_id>`. Returns `{id, email, name, picture, session_token}`.
4. Backend upserts user, links to any existing email/password user on the same email, issues our JWT token (same one password login uses).

## Rules
- Use timezone-aware datetimes: `datetime.now(timezone.utc)`.
- CORS must allow credentials for the frontend origin.
- Never hardcode the redirect URL. Never call `session-data` from the frontend.

## Test identities to add to `/app/memory/test_credentials.md`
- crossmediapromotion@gmail.com (admin/owner — real email of the app owner)
- Any Google test account used to sign in during QA
