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

## 6. What is not in place

A reviewer should assume each of these is absent until told otherwise.

| Gap | Note |
|---|---|
| Independent penetration test | None has been done. |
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
| Rate limiting beyond sign-in | None at the application. |
| Dependency and image scanning in CI | Not set up. |

## 7. Checking this yourself

```
# every backend test, on SQLite and on PostgreSQL with row-level security in force
python -m pytest -q backend
TEST_DATABASE_URL=postgresql://… python -m pytest -q backend

# the three areas above
python -m pytest -q backend/tests/test_sso.py backend/tests/test_tenancy.py backend/tests/test_audit_evidence.py
```
