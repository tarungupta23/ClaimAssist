# Signing in through the browser

## Test with the existing development applicant

From D:\ClaimAssist in PowerShell, with the owner's private development configuration and AUTH_ENABLED=true, run

~~~powershell
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
~~~

1. Open a private window at [the exact local origin](http://127.0.0.1:8000/app). Keep the address, scheme and port unchanged. Do not substitute localhost. Signed-out visitors see Sign in and Create account.
2. Visit /app/dashboard. Expect sign-in. Use the existing synthetic .test applicant and enter the password privately. Skip registration. Manual login and logout write development session and audit data. Keep browser details and screenshots private.
3. Confirm the applicant role and email at /app/dashboard. Visit /app/policies, /app/claims and /app/claims/new. Statistics remain unavailable and submission stays disabled. Try the menu at phone width.
4. Type /app/reviewer, /app/review-queue and /app/admin directly after the origin. Each should show Access denied (403). Return home and open the dashboard.
5. Sign out, press Back and request /app/dashboard again. Expect sign-in. Optionally repeat in two independent browser profiles and confirm signing out in one leaves the other active. To check expiration, wait over 15 minutes and reload. A stale access cookie prompts a session-ended notice. A browser that already discarded it gets ordinary sign-in.
6. Close the private window and press Ctrl+C in PowerShell.

## How the pages work

[The HTML router](../backend/app/routers/web_auth.py) renders [one Jinja2 template](../backend/app/templates/pages/auth.html) with a mode, a hidden verification value and optional feedback. Jinja turns those into a complete page. GET displays it. POST sends URL-encoded fields in the body. The browser can submit without JavaScript. The separate /auth endpoints continue to speak JSON. Both call the same Python services, validators and rate limiters directly.

- **Registration** at /app/register checks required fields, synthetic email, the existing 15–128 character password policy and matching confirmation. Corrections clear passwords. The server assigns applicant. Accepted and duplicate requests both redirect with HTTP 303 to GET /app/login/registered with generic feedback. This Post/Redirect/Get pattern lets refresh repeat the GET safely. Registration does not sign anyone in.
- **Login** at /app/login uses generic feedback for unknown, disabled and incorrect accounts. A successful POST issues HttpOnly cookies and redirects to a fixed page chosen by the current database role. There is no user-supplied redirect target. Respect Retry-After on 429. Retry service errors later.
- **Cross-site request forgery (CSRF)** tricks a browser into sending an unwanted request with its cookies. The server checks the exact Origin or approved Referer fallback and matches the hidden csrf_token with signed anonymous cookie protection. Opening another form can invalidate an older one. Use the fresh form after an expiry error. Login rotates protection to a companion value bound to that session. The access JWT stays out of HTML.
- **Authentication** verifies identity using the access cookie, active user and unexpired, unrevoked database session. **Authorization** checks permission each time. FastAPI dependency injection runs Depends(require_applicant) before the applicant handler and passes it the verified identity. [Role checks](../backend/app/core/authorization.py) use the current database role. Hiding a menu item alone cannot protect a URL.

| Role | Login destination | Other permitted workspace pages |
|---|---|---|
| Applicant | /app/dashboard | /app/policies, /app/claims, /app/claims/new |
| Reviewer | /app/reviewer | /app/review-queue |
| Admin | /app/admin | [Accounts and audit history](ADMIN_GUIDE.md) |

Signed-out workspace requests redirect to login. The wrong role gets 403. Protected JSON handlers use 401 for missing identity and 403 for denied permission. No role gets evaluation tools. Future record reads must independently enforce ownership, assignment, scope and policy version.

## Ending a session

The [account component](../backend/app/templates/components/account.html) posts to /app/logout with session-bound proof. The shared logout service revokes only this session and clears its cookies. Sessions expire after 15 minutes without automatic refresh. HTML uses no-store and disables HTMX history snapshots. HTMX receives HX-Redirect for expired access so the browser navigates instead of placing a login page inside a fragment. Native forms use one hidden proof. A future HTMX submission using the CSRF header must omit the form proof.

[The small script](../backend/app/static/js/auth.js) reveals optional show/hide buttons, updates their accessible names, announces submission, prevents double submission and reloads pages restored from back/forward cache. Server checks remain authoritative. Error summaries use a focused alert. Test Tab, Enter, password visibility, reduced motion and narrow screens after changes.

With AUTH_ENABLED=false a separate router serves only data-free workspace previews. Auth routes and the admin page are absent. The [HTML tests](../backend/tests/test_web_auth.py) use simulated persistence. Run the offline suite from the project root with `.\backend\.venv\Scripts\python.exe -m pytest backend/tests -q`. Browser fixtures and mocked tests do not verify a live database.
