# Local authentication and CSRF

See [administrator operations](ADMIN_GUIDE.md) for private bootstrap and recovery. Each sensitive web change requires a fresh password check and session-bound CSRF proof. Role and status changes revoke affected sessions.

Authentication establishes which account is making a request. Authorization checks what that account may do with a particular resource. Local browser routes now enforce both at workspace level. The preview dashboards still provide no access to private cases. Enforce role, ownership, assignment and demo scope in future services.

## Enable locally

The credential-free preview defaults to AUTH_ENABLED=false. Enable only on an authorized development machine. Configure the pooled development database privately and supply two independently generated private signing keys, JWT_SECRET and CSRF_SECRET. Never put secrets in a command line, source file, screenshot or Swagger example. Use at least 32 random bytes per key. Length, character diversity, repetition and equality checks reject obvious mistakes but cannot measure how randomness was obtained.

The expected non-secret settings are below. Only AUTH_ENABLED needs changing when the existing environment already explicitly selects development and uses the defaults.

~~~dotenv
APP_ENV=development
AUTH_ENABLED=true
APP_ORIGIN=http://127.0.0.1:8000
JWT_ISSUER=claimassist-local
JWT_AUDIENCE=claimassist-browser
JWT_ACCESS_MINUTES=15
~~~

From the repository root, enable for one server process without changing the private file. The PowerShell variable is restored on exit.

~~~powershell
$previous = $env:AUTH_ENABLED
try {
    $env:AUTH_ENABLED = 'true'
    .\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
} finally {
    $env:AUTH_ENABLED = $previous
}
~~~

Stop with Ctrl+C. Use the exact origin above. The server rejects localhost aliases, forwarding headers and requests from other peers. Never run this mode behind a proxy, tunnel or public binding. Cookies are host-scoped across ports. Avoid other untrusted services on the loopback host.

## A sign-in from start to finish

1. GET /auth/csrf issues a random anonymous proof with a ten-minute expiry. A separate HMAC signature protects the cookie. Only the verification value is returned in no-store JSON. A subsequent anonymous request replaces the earlier proof.
2. Browser requests can carry cookies automatically, even when another site initiated them. This creates cross-site request forgery (CSRF) risk. For writes, [the CSRF checks](../backend/app/core/csrf.py) require the exact Origin or, only if absent, a Referer starting with the trusted origin and slash. The X-CSRF-Token must match the signed nonce. Missing or mismatched evidence gets 403. SameSite=Lax and JSON restrictions add protections.
3. [The router](../backend/app/routers/auth.py) validates a JSON object with email and password only, up to 4096 bytes. The service uses the server's local development scope. Login and registration have independent sliding windows of five valid submissions per normalized scoped email and 20 per peer IP per 15 minutes. These include successes. On 429 wait the Retry-After seconds. Counters are bounded and process-local. Use shared enforcement before scaling.
4. [Login](../backend/app/services/session_service.py) reads the scoped account in a short transaction. Argon2id verification happens outside the transaction. Unknown users receive comparable dummy verification. Unknown, disabled and incorrect credentials all give 401. Identical latency is not guaranteed.
5. The service begins another transaction, locks and refreshes the user, checks that the account is still active and the verified hash unchanged, and stores any password rehash together with the new session. One transaction owns both changes. A failure rolls back both. The router sets cookies only after the transaction succeeds. Database outages yield 503.
6. Successful login removes the anonymous cookie. Each login gets a new session UUID and a new CSRF value. The companion cookie holds the value. PostgreSQL stores only its SHA-256 digest. GET /auth/csrf checks the current session and companion before returning this new proof. Send it for logout. Comparisons use constant-time checks.
7. GET /auth/me uses `Depends(current_user)`. FastAPI runs that dependency before the handler. It verifies the JWT and joins the matching user and session in the trusted scope, checking expiration, ownership, activity and revocation. It returns only the email and current database role. The role can change during a token's lifetime.
8. POST /auth/logout locks the session and account, validates the bound CSRF proof and commits revoked_at and the session_revoked audit event with reason logout. Only then are cookies cleared. A repeat with no access cookie is a harmless 204 with no database mutation. Other sessions remain valid. A copied token for the revoked session fails immediately. Expired or invalid credentials can be cleared by fetching a fresh anonymous proof.

## JWT and cookie details

A [JWT](../backend/app/core/tokens.py) contains an encoded header, payload and signature. The header describes the format. The payload is readable, so keep private data out of it. A valid signature authenticates the contents. The server uses `algorithms=["HS256"]` and the private signing key. It requires canonical UUID4 sub and jti values for the user and session, issuer, audience, integer UTC iat/nbf/exp times and access purpose. The token and database session expire together after 15 minutes. No refresh token exists. Sign in again after expiry.

PostgreSQL makes revocation effective before JWT expiry. It stores neither raw JWT nor raw CSRF material. Each protected request therefore needs the database. An outage cannot authenticate a user.

The [cookie helper](../backend/app/core/cookies.py) uses claimassist-dev-access, claimassist-dev-companion and claimassist-dev-anonymous. All are host-only with HttpOnly, Path=/ and SameSite=Lax. HttpOnly prevents ordinary JavaScript from reading cookies. The HTTP exception to Secure applies only on the configured local origin. The future HTTPS policy uses Secure and __Host- prefixes. Production authentication remains disabled. Never use web storage for JWTs. Avoid logging request bodies, headers, cookies or tokens.

## Swagger walkthrough

Manual registration creates permanent development data. Login and logout also write sessions and audit history. Only perform these steps when authorized, with synthetic data.

1. Visit http://127.0.0.1:8000/docs in one fresh private browser session. Use Try it out and Execute for GET /auth/csrf. Copy only the returned csrf_token field value into the X-CSRF-Token input of the next POST. Keep the value private.
2. Optionally POST /auth/register with a fresh synthetic .test email and a unique disposable 15–128 character password. HTTP 200 is generic. Skip this step for an existing applicant.
3. Fetch another anonymous proof and POST /auth/login with the same credentials and the latest proof. Expect HTTP 200 with a signed-in message. Swagger cannot read the HttpOnly JWT. The browser stores and sends it. Do not set Cookie manually or use Swagger Authorize.
4. GET /auth/me returns the synthetic email and role. GET /auth/csrf now returns the session proof. Use this new value for POST /auth/logout, with no request body. Expect 204, followed by 401 on GET /auth/me.
5. If the client omits both Origin and Referer or blocks cookies, use the PowerShell workflow. Swagger has no exemption. Avoid saving generated curl commands or response screenshots. Clear the private session afterward.

## PowerShell 7 walkthrough

Run this in a second terminal while the server is running. The cookie jar stays in memory. Avoid transcripts, verbose tracing and shared terminals. Only opt into registration if creating a new account is authorized. The password is prompted privately but must briefly exist as text to construct the JSON.

~~~powershell
$base = 'http://127.0.0.1:8000'
$jar = [Microsoft.PowerShell.Commands.WebRequestSession]::new()
$headers = @{ Origin = $base }
$registerNew = $false
$email = Read-Host 'Synthetic .test email'
$secret = Read-Host 'Disposable password' -AsSecureString
try {
    $credential = [pscredential]::new($email, $secret)
    $body = @{ email = $email; password = $credential.GetNetworkCredential().Password } | ConvertTo-Json -Compress
    $payload = [Text.Encoding]::UTF8.GetBytes($body)
    $proof = Invoke-RestMethod "$base/auth/csrf" -WebSession $jar -Headers $headers
    $headers['X-CSRF-Token'] = $proof.csrf_token
    if ($registerNew) {
        Invoke-RestMethod "$base/auth/register" -Method Post -ContentType 'application/json' -Body $payload -WebSession $jar -Headers $headers
    }
    Invoke-RestMethod "$base/auth/login" -Method Post -ContentType 'application/json' -Body $payload -WebSession $jar -Headers $headers
    $headers.Remove('X-CSRF-Token')
    Invoke-RestMethod "$base/auth/me" -WebSession $jar -Headers $headers
    $proof = Invoke-RestMethod "$base/auth/csrf" -WebSession $jar -Headers $headers
    $headers['X-CSRF-Token'] = $proof.csrf_token
    Invoke-RestMethod "$base/auth/logout" -Method Post -WebSession $jar -Headers $headers
    (Invoke-WebRequest "$base/auth/me" -WebSession $jar -SkipHttpErrorCheck).StatusCode
} finally {
    Remove-Variable jar,headers,proof,credential,body,payload,secret,email -ErrorAction SilentlyContinue
}
~~~

## Next browser integration

[Jinja forms](AUTH_FRONTEND_GUIDE.md) use same-origin native POST. Render only the verification value in an escaped hidden field and call `submitted(request, form_value)` after bounded form parsing. HTMX can send the header instead. Never send both. Rotate the proof after login, disable personalized HTMX history snapshots, show safe correction and expiration states, and enforce authorization in each business service. The /auth credential routes still accept JSON only.

References include [PyJWT verification](https://pyjwt.readthedocs.io/en/stable/api.html), [FastAPI security](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/), OWASP guidance on [authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html), [sessions](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) and [CSRF](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html), and [MDN cookie attributes](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie).
