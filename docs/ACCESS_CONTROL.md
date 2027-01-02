# Least-privilege access control

## Policy evidence

Only a signed-in local reviewer can open or submit [policy evidence](EVIDENCE.md) at `/app/evidence`. The form requires session CSRF proof. A fresh catalogue limits selection to verified ready policies. The service verifies scope, version and manifest before displaying sources. No stewardship, claim access or mutation permission is implied.

## Implemented intake boundary

[Policy management](POLICY_MANAGEMENT_GUIDE.md) requires a server allowlisted reviewer. [Intake](CLAIM_SUBMISSION_GUIDE.md) rechecks the active session, development scope and current role. Owners see their own claims. Reviewers see minimal free summaries and their own assigned submitted cases. Admin has no file access. Deactivation or demotion clears submitted assignments while revoking sessions. [Business history](BUSINESS_HISTORY_GUIDE.md) adds controlled release without a reviewer picker. Assigned reviewers may see the correction exchange. Applicants see only the requested item and controlled reason. Document access ends on release. Other matrix operations below remain future work.

**Required boundaries.** Public registration creates applicants only. Administrators alone assign roles. Authentication does not grant access to arbitrary records. The matrix below is the recommended implementation of those boundaries. [Local registration](REGISTRATION_GUIDE.md) fixes role to applicant and active to true in the service. The router supplies a stable local development cohort. Clients cannot submit scope, privileges or account identifiers. Registration grants no login or case access. The [local authentication backend](AUTHENTICATION_GUIDE.md) verifies the access cookie, session owner, scope, expiry, revocation and current active database user. GET /auth/me returns only email and current role. The [workspace permissions](AUTH_FRONTEND_GUIDE.md) are enforced by FastAPI dependencies on every protected request. Applicant routes cover dashboard, policies, claims and new claim. Reviewer routes cover reviewer and review queue. [Administrators](ADMIN_GUIDE.md) can list scoped accounts, change active applicants and reviewers between those roles, disable or reactivate non-admin accounts and inspect a limited administrative event history. All administrator accounts are protected from web changes. Role equality is exact. Anonymous browser requests redirect and wrong roles receive 403. The matrix also covers future processing services.

**Role-based access control (RBAC)** answers whether a role may perform an operation. Ownership, reviewer assignment, current status, policy version and trusted demo scope narrow that decision further. Default deny. A reviewer permitted to read claim A cannot replace its id with claim B and inherit access.

| Action | Applicant | Reviewer | Administrator |
|---|---|---|---|
| Own account and logout | Yes | Yes | Yes |
| Create claim, edit draft, submit correction | Own allowed version and state | No | No |
| Read policy | Published permitted version, including the verified Phase 3 seed | Permitted versions and assigned historical evidence | No automatic access |
| Upload, configure, verify or index policy | No | Authorized policy steward in controlled development only | No |
| See claim list and status | Own only | Assigned within scope only | No |
| Inspect unassigned queue | No | Minimal same-scope metadata for assignment | No |
| Read original claim files | Own permitted originals | Assigned only | No |
| Read report and history | Own safe status, requests and simulated history | Full assigned evidence | No |
| Extract, recheck, resolve flags, verify or decline | No | Assigned only through services | No |
| Ask for settlement retry | No | Assigned verified case only | No |
| Change amount or bypass gates | No | No | No |
| Assign roles or disable accounts | No | No | Authorized accounts in scope only |
| Inspect raw audit, offline labels, monitoring or dashboard | No | No | No |

## Assignment and ownership

- Set applicant_id from the authenticated account, never from submitted fields. Join through the claim for documents, findings, reviews and settlements. Restrict queries before sorting, pagination, counts or downloads. Check document id and parent claim together. Use safe response schemas. Show applicants safe findings and policy citations. No reviewer-only notes or details from matching claims in applicant views.
- Allow one active assigned reviewer per claim. Expose only opaque queue reference, submitted time and status to eligible same-scope reviewers. Claim a free item with a conditional update under lock, checking active role, different owner and unchanged state. One winner, other attempts 409. Assigned reviewer can release under lock with a reason. When staff are disabled or lose reviewer status, revoke sessions and safely unassign outstanding work. Invalidate prior verification before reassignment. Preserve all past decisions.
- A reviewer may manage the one fictional policy only with an explicit server-side steward allowlist. No separate user role is needed. Shared, published policy versions are immutable. Recruiter demo reviewers cannot modify global policy configuration. Version-filter both vector and text queries before ranking.
- A reviewer verifies inputs. Only the guarded Python service can record the [unique simulation](BUSINESS_RULES.md). No role can supply a final amount. A role change grants no implicit access to historical submissions. Reject self-review even after a role change.

## Bootstrap and account administration

Use a one-time, operator-only local management command, never a public endpoint. Check target environment and controlled administrative scope. Serialize bootstrap, confirm no admin exists, prompt privately for a synthetic identity and password without echo, apply normal password policy and hashing, create the first admin and audit it atomically. Refuse repeat creation. No default password, seed credential, command-line secret or public promotion flow. Require a private, audited recovery process if all admins are lost.

After bootstrap, require an active admin with recent reauthentication and CSRF protection. Lock affected accounts, reject self-promotion, disallow removal of the last active admin, serialize concurrent last-admin checks and audit the change. Revoke affected grants and address pending assignments in the same operation. Never return password hashes or grant claim access through account endpoints.

## Demo isolation and denial

A future recruiter run gets its own server-created cohort, fresh synthetic users, balances and short-lived grants. Determine scope from a trusted server-side demo context and session membership. Never accept a cohort selector or privileged role from the browser. Use distinct identities per role with separate logins. Isolate history, duplicate matching, storage and list counts. Only the read-only fictional policy is shared. Revoke access before a scoped reset. Do not expose admin provisioning in the demo.

Use 401 for absent or invalid API authentication, 403 for disallowed operations and 404 for concealed or out-of-scope records. Use 409 only after authorization. Web requests may redirect to same-origin login with a validated local return path. Never put credentials in redirects or return a full login page to an HTMX fragment. Recheck [session state](AUTHENTICATION.md) in the common service path. Disabled controls and hidden links are usability features only.

Test applicant A against B, a second reviewer against the assignment, an admin requesting a PDF, forged roles, stale tokens, competing assignment, disabled staff, direct download URLs and identical ids across isolated test contexts. All application roles must receive 404 on absent evaluation, dashboard and report-export routes. The public applicant preview is separate from the private evaluation dashboard.
