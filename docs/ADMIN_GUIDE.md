# Local account administration

## First administrator

Public registration always creates applicants. Giving a visitor a role selector would let them grant themselves management access. Only an authorized local operator should run the [private console](../backend/app/management/create_admin.py). It has no HTTP route.

The following commands are for the owner after review. They change development data. Keep both existing applicants intact. Use an unused synthetic address for the new administrator. Confirm the private development configuration and the distinct development and migration-test branch IDs against Neon before proceeding. Keep AUTH_ENABLED=true for the web interface. Never paste connection strings or keys into commands.

In an interactive local PowerShell terminal run

~~~powershell
Set-Location D:\ClaimAssist\backend
.\.venv\Scripts\python.exe -m app.management.create_admin bootstrap --development
~~~

1. At the hidden email prompt enter admin01@example.test. Nothing echoes.
2. Enter a new unique password privately and confirm it. Use the existing 15–128 character policy. Common passwords are refused. The application stores an Argon2id verifier.
3. Type `BOOTSTRAP DEVELOPMENT` exactly to approve. Anything else cancels.
4. Wait for the sanitized success message. If the result is uncertain, check the account and audit state before retrying. An existing account with that address cannot be promoted by this tool. Any existing administrator in scope, including a disabled one, prevents a second bootstrap.

The command rejects extra arguments, redirected input and noninteractive terminals. It checks the configured target, database and actual Neon branch on the same direct connection used for the transaction. It uses the server's fixed development scope. A transaction-scoped PostgreSQL advisory lock serializes operator actions even before any account exists. The next read under READ COMMITTED sees the preceding winner. Other isolation levels are refused. The account and audit record commit together.

## Sign in and provision a reviewer

Start the application from the project root in PowerShell.

~~~powershell
Set-Location D:\ClaimAssist
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
~~~

1. Open [registration](http://127.0.0.1:8000/app/register) signed out. Register reviewer01@example.test through the normal applicant form. Use a different private password. Confirm that you control this synthetic account before promotion. The generic registration response alone cannot prove it was newly created.
2. Sign in as that new applicant to verify the account, then sign out. Registration itself leaves you signed out.
3. [Sign in](http://127.0.0.1:8000/app/login) as admin01@example.test. Check the [overview](http://127.0.0.1:8000/app/admin). Counts come from users in the current scope. Role counts include disabled users.
4. Open [Accounts](http://127.0.0.1:8000/app/admin/users). Search for reviewer01@example.test and verify the exact address. Leave the two existing applicants unchanged.
5. Choose **Make reviewer**, review the effect, enter the administrator password and confirm. Check [Audit history](http://127.0.0.1:8000/app/admin/audit) for Role changed.
6. In a separate private browser profile sign in as reviewer01@example.test. Expect /app/reviewer and access to /app/review-queue. The reviewer must receive 403 for /app/admin and /app/dashboard. The administrator must receive 403 for /app/reviewer.
7. Sign out of both profiles. Stop the server with Ctrl+C.

## Authorization and changes

The [router](../backend/app/routers/admin.py) requires a valid, active administrator session. [Services](../backend/app/services/admin_service.py) recheck the database identity and constrain queries to the trusted scope. Search ignores capitalization and matches literal parts of an email. Filters and page numbers travel in protected POST bodies so email searches stay out of URLs. Lists show ten rows per page. Activity has an event filter and the overview shows up to five recent events.

GET on /app/admin/users/{id}/{action} shows confirmation only. POST requires the exact trusted origin or approved fallback, session-bound CSRF proof, current target version and the administrator password for that specific action. Actions are reviewer, applicant, disable and enable. No administrator can use these routes to change themselves or another administrator. There is no web admin promotion or deletion. Accounts grant no claim, document or evaluation access.

Password verification runs outside row locks. The write transaction locks the administrator account and session, then the scoped target and its sessions. It checks the current role, password verifier, session, eligibility and update time again. Successful changes revoke outstanding target sessions. Deactivation blocks login. Reactivation requires a new login. Repeated requests already at the requested state produce no second audit entry. A stale conflicting change is refused. Reload Accounts and review the latest state. Reauthentication attempts, including successes, are limited to five per account and twenty per IP in fifteen minutes per process.

Before adding claims, preserve original ownership across role changes. Prevent a reviewer from reviewing their own claim. Resolve or reassign outstanding work atomically before disabling or demoting a reviewer. Check scope, assignment and policy version for every record.

## Private recovery

Only use this for an existing authorized administrator after independently confirming the operator and account. It resets the password, reactivates the administrator if disabled, revokes existing sessions and audits the change. It cannot convert an applicant or reviewer. There is no public recovery route.

~~~powershell
Set-Location D:\ClaimAssist\backend
.\.venv\Scripts\python.exe -m app.management.create_admin recover --development
~~~

Enter the existing administrator email, then enter and confirm a new password privately. Confirm with `RECOVER DEVELOPMENT`. Sign in again and inspect the recovery event. Treat access to the workstation, project and private database settings as privileged. A terminal check cannot establish a person's authority. This design relies on OS access controls and trusted operator handling. It has no separate operator identity store or second approval factor.

## Audit scope and verification

| Operation | Event | Reason |
|---|---|---|
| First administrator | admin_provisioned | bootstrap |
| Existing administrator recovery | admin_recovered | recovery |
| Applicant or reviewer change | role_changed | role_change |
| Disable | account_deactivated | deactivation |
| Reactivate | account_activated | admin_action |

The read-only view displays UTC time, actor, subject, event and reason. Operator events use a null actor displayed as Local operator. The application records the subject and scope. The current schema does not preserve previous and new role values or the individual OS operator. No free-text audit payload is used. Authentication logs and private evaluation reports are excluded. A failed audit insert rolls back the account and session changes.

The [integration test](../backend/tests/test_admin_live.py) requires explicit migration-test selection, verifies branch identity and empty tables, and uses savepoints inside a transaction that rolls back. It independently checks final counts. Run only with authorization for that disposable target.
