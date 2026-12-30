# ComplyLine security overview

For a bank's security or vendor-risk reviewer. It describes what the application does
today, where each control lives in the code, how it is tested, and what is not in place.
Every statement about behaviour is backed by an automated test named beside it.

An administrator can download the matching evidence for their own organisation at
**Settings → Sign-in and security → Download evidence pack**.

## 1. What the system is

| Part | What it is | Where it runs |
|---|---|---|
| Web app | React single-page app, static files | Vercel |
| API | Python (FastAPI) | Render, Docker |
| Worker | Same code, runs analyses and the daily reads | Render, Docker |
| Database | PostgreSQL 16 | Render |
| AI | Anthropic API (document analysis, optional offer wording) | Anthropic |

Data the system holds: marketing and disclosure documents submitted for review, the
findings on them, reviewers' decisions, regulation text from public sources, public
competitor pricing, and user accounts (name, work email, role). It is not designed to hold
cardholder data or customer personal data, and nothing in it asks for any.

Document text is sent to the Anthropic API for analysis. That is the one place customer
content leaves the deployment.

## 2. Sign-in

**Passwords.** At least 12 characters; not the email address, the product name or a common
password. Stored as Argon2id hashes. Five wrong passwords lock the address for 15 minutes.
A password set by an administrator must be replaced at first use.
`backend/app/platform/security.py`, `backend/tests/test_security.py`.

**Single sign-on (OpenID Connect).** An organisation's administrator connects its identity
provider (Okta, Microsoft Entra ID, Google Workspace, or any OpenID Connect provider). The
flow is authorization code with PKCE. `backend/app/identity/sso.py`, `backend/tests/test_sso.py`.

- The ID token's signature is checked against the provider's published keys. Only
  RS/PS/ES algorithms are accepted; `none` and shared-secret (`HS…`) tokens are refused.
- Issuer, audience, expiry and nonce are all verified. A token issued to another
  application is refused.
- State, nonce and PKCE verifier are kept on the server. Each sign-in can be completed
  once, within 10 minutes; the web app's hand-over code works once, within 60 seconds.
- The email must be at a domain the organisation listed, and must not be marked unverified.
  For Google, the account must be managed by the organisation's own Workspace (`hd` claim).
- A domain can be connected by one organisation only, and not if people at that domain
  already belong to another organisation here. An address that belongs to another
  organisation is refused at sign-in.
- New people get the role the administrator chose (never administrator).
- The provider's client secret is encrypted at rest (Fernet, key derived from the server's
  `SECRET_KEY`) and is never returned by the API.
- The provider's addresses are fetched through the same guard as every other outbound
  request: HTTPS only, public addresses only, redirects checked.
- **Require company sign-in**: password sign-in is then refused for everyone except
  administrators, who keep a password so a fault at the provider cannot lock the
  organisation out.

**Sessions.** A signed token (HS256) valid for 12 hours, sent in the `Authorization`
header. It is ended at once by a password change, an administrator's reset, or
deactivation. `backend/app/identity/deps.py`.

## 3. Keeping organisations apart

Two independent layers. `backend/tests/test_tenancy.py`.

1. **Application.** Every query filters on the signed-in user's organisation.
2. **Database (PostgreSQL row-level security).** Each request, and each background job, is
   bound to its organisation, and every transaction tells the database which one. Policies
   on 13 tables then hide every other organisation's rows, including from a query that
   forgot its filter. Rows cannot be written into, or moved to, another organisation.
   `backend/app/platform/tenancy.py`, `backend/migrations/versions/0004_bank_readiness.py`.

A test signs in as a second organisation and tries every route of the API, with every
identifier belonging to the first, and checks that nothing is shown, changed or removed.

Limits of this control, stated plainly:

- It protects against mistakes in the application. It is not a defence against someone who
  holds the database password.
- Work that belongs to no organisation (sign-in before the user is known, the daily
  schedules, migrations) runs unrestricted.
- It needs PostgreSQL and a database user that is not a superuser. **Settings → Sign-in and
  security** reports whether it is in force. On a SQLite file it is not, and only the
  application layer applies.
- All organisations share one database and one schema.

## 4. Audit log

Every sign-in, submission, decision, change to people, change to the library and change to
sign-in settings is recorded with who, when and from which address.
`backend/app/platform/audit.py`, `backend/tests/test_audit_evidence.py`.

- **Append-only.** A database trigger refuses any change to, or removal of, an entry. On
  PostgreSQL, row-level security also grants no one the right to do either.
- **Sealed.** Each entry carries a SHA-256 hash of its content and of the entry before it,
  one chain per organisation. A changed, removed or inserted entry breaks the chain and is
  reported with its number, on the Audit log page and in the evidence pack.
- **Checkable without this system.** The evidence pack includes the sealed entries and a
  short script that re-checks them on any computer.

Limit: someone with full control of the database could rewrite the whole chain from some
point onward. The defence is to keep the hash of the last entry (printed in every evidence
pack) somewhere outside the system; a later export that disagrees with it shows the
rewrite. Exports are not yet sent to outside storage automatically.

## 5. Other protections

- **Transport.** HTTPS only in production, with HSTS on both the site and the API.
- **Browser.** The site sends a Content-Security-Policy that allows scripts only from the
  site itself and network calls only to the site and its API, plus `X-Frame-Options: DENY`,
  `nosniff`, `Referrer-Policy: no-referrer` and a `Permissions-Policy`. `frontend/vercel.json`.
- **API access from browsers.** Only the production site's exact origin is allowed.
- **Outbound requests** (regulator pages, issuer pages, identity providers) are HTTPS-only,
  refused for private and internal addresses, with redirects checked and sizes capped.
  `backend/app/platform/http.py`.
- **Uploads** are limited by type and size and parsed as text; nothing uploaded is executed.
- **Roles.** Submitter, compliance reviewer, legal reviewer, administrator. Each route
  states the roles it allows.
- **Secrets** are read from the host's environment; none is in the repository.
- **AI output** is advisory. Reviewers decide. The offer builder's legal checks and the
  pricing rules are fixed code with citations, not model output.

## 6. Internal security review

A second reviewer, working from the code alone and with no part in writing it, went through the
backend for ways one organisation could reach another's data, for missing role checks, and for
requests that could stop the service. It found no way to read another organisation's documents,
findings, people or audit entries. It did find the problems below. This is not a penetration
test: nobody attacked the running service, and section 7 still lists that as missing.

| Found | Now |
|---|---|
| Any organisation's administrator could add or pause cards on the competitor list, which every organisation's market figures are built from | Only the service operator (`ADMIN_EMAIL`) can, once there is more than one organisation. `market/api.py` |
| One request to the pricing check with a document built for the purpose held up the whole service for minutes | Reading terms out of a document is limited to three seconds and no longer blocks other requests; the text is capped at the document limit. `pricing/optimizer.py` |
| Word and PDF files were read on the server's main loop; a small Word file that unpacks to tens of megabytes held it for a minute | Files are read on a worker thread; a Word file that would unpack past a limit is refused unopened; the reader's memory is capped. `documents/extraction.py` |
| The request-size limit believed the length a request declared | The bytes that arrive are counted and the request is cut off at the limit. `platform/limits.py` |
| A page served a byte at a time could hold a background run indefinitely | A fetch has a total time limit; each organisation has a time allowance in the shared daily check and at most 40 watched pages. `platform/http.py`, `regulations/monitor.py` |
| A company sign-in could be finished in a different browser from the one that started it, so a link sent by an attacker could sign a victim in to the attacker's account | The browser that starts a sign-in keeps a random value and sends only its hash; the session is handed over only for the value itself. `identity/sso.py`, `frontend/src/lib/sso-key.ts` |
| An account already tied to one identity at the provider was silently re-tied to another that carried the same email address | Refused. An administrator unlinks the account first (Settings, People). An administrator account is tied by email only when the provider states the address is verified. Changing the provider clears the old ties. |
| Anyone could write 80 characters of their own text into an organisation's sealed audit log through the sign-in return address, and use up the organisation's sign-in starts | Only a recognised error code is recorded; starts are also limited per caller address. |
| A reviewer could decide a document before its analysis had finished, leaving it approved with no findings | Refused until the analysis has finished. |
| A reviewer can decide a document they submitted themselves | Recorded as such in the audit log. `SECOND_PERSON_REVIEW=true` forbids it; it is off by default so that a single reviewer can still work. |
| A submitter could see the titles of colleagues' latest documents in the dashboard counts, and run the pricing check on a colleague's document | Both are limited to their own documents. |
| Signing out left the session token usable until it expired | Signing out ends the session on every device. |
| People's text went into notification emails as HTML | It is escaped. |
| An evidence pack with more than 100,000 entries left the oldest out without saying so | The README of such a pack says it is incomplete. |

Still open from that review:

| Open | Note |
|---|---|
| The caller's address can be forged if the hosting edge passes along a caller-supplied `X-Forwarded-For` | Not confirmed either way for the current host. The address is now always validated, and `CLIENT_IP_HEADER` can name a header the edge overwrites. Until that is set, the per-address sign-in limits and the addresses in the audit log should be treated as unverified. |
| A known email address can be kept locked out by five wrong passwords every 15 minutes | By design of the lockout. An administrator's password reset clears it. |
| PDFs are read without a time limit | They are read off the main loop and capped at 1,000 pages and the upload size, but a crafted PDF could still occupy a worker thread. |
| One Slack channel for the whole deployment | `SLACK_WEBHOOK_URL` is a single setting, so with several organisations all of their notifications would go to one channel. Leave it unset in a shared deployment. |
| Row-level security treats a transaction with no organisation bound as the system | Needed by background jobs; the application binds every request. Start-up reports, but does not refuse, a database user that bypasses the policies. |
| Text from a regulation source added by web address is given to the AI as reference | A hostile page added by a reviewer could steer later analyses in that organisation. Only reviewers can add sources. |
| The container runs as root and dependencies are not pinned to exact versions | Not changed. |

## 7. What is not in place

A reviewer should assume each of these is absent until told otherwise.

| Gap | Note |
|---|---|
| Independent penetration test | None has been done. Section 6 is a code review by a second reviewer, not a test of the running service. |
| SOC 2 or ISO 27001 report | None. The hosting providers have their own. |
| SAML | OpenID Connect only. |
| Automatic user provisioning (SCIM) | None. Accounts are created at first sign-in and deactivated by an administrator; removing someone at the identity provider stops new sign-ins but does not end a session already open (up to 12 hours). |
| Multi-factor authentication for password accounts | None in the application. With single sign-on required, the provider's MFA applies to everyone but administrators. |
| Proof of domain ownership for single sign-on | Not verified by DNS. The safeguards are those in section 2. |
| Session token storage | Kept in the browser's local storage, so a script-injection flaw could read it. The Content-Security-Policy is the mitigation. |
| Per-organisation encryption keys | None. Encryption at rest is the database host's. |
| Backups and restore tests | The database host's backups; no restore has been rehearsed. |
| Data retention and deletion | No automatic retention period; no self-service export or deletion of an organisation. |
| Sending the audit log to outside storage or a SIEM | Not built. The evidence pack is a manual export. |
| Incident response and business continuity plans | Not written. |
| Rate limiting beyond sign-in | None at the application, apart from request size, time limits on document reading and outbound fetches, and the limit on sign-in starts. |
| Measured accuracy of the AI's findings | Settings → Accuracy check runs 17 documents with 22 known problems through the analysis and reports what was found, missed and raised wrongly. The documents and their answers were written with the product, not by counsel, and are short textbook cases; a good result there is necessary, not sufficient. |
| Dependency and image scanning in CI | Not set up. |

## 8. Checking this yourself

```
# every backend test, on SQLite and on PostgreSQL with row-level security in force
python -m pytest -q backend
TEST_DATABASE_URL=postgresql://… python -m pytest -q backend

# the three areas above
python -m pytest -q backend/tests/test_sso.py backend/tests/test_tenancy.py backend/tests/test_audit_evidence.py

# every finding of the internal review, as a test
python -m pytest -q backend/tests/test_hardening.py
```
