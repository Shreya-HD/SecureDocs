# SecureDocs

SecureDocs is a React and FastAPI application for scoped management of investigation cases, digital evidence, custody history, access approvals, and audit records. PostgreSQL stores application records; evidence files are encrypted at rest in the configured local evidence store.

## Local development (Windows PowerShell)

### Prerequisites

- Python 3.12 or newer
- Node.js and npm
- PostgreSQL 18 (or the PostgreSQL version already used by your local database)

### Backend

1. Start PostgreSQL and create an empty development database (the example configuration uses `securedocs_dev`).
2. Configure local-only credentials and generated secrets:

   ```powershell
   Set-Location .\backend
   Copy-Item .env.example .env
   ```

   Edit `backend\.env` with the local PostgreSQL password, generated JWT and evidence-encryption keys, an OTP secret, development super-administrator password, and a strong `DEV_DEMO_ACCOUNT_PASSWORD` (12-128 characters with uppercase, lowercase, a number, and a special character). Do not commit `.env` or use development credentials in production.

3. Create the environment, install dependencies, apply migrations, seed development departments and the initial administrator, and run the API:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   .\.venv\Scripts\alembic.exe upgrade head
   python .\seed_p0_dev.py
   python -m uvicorn main:app --reload
   ```

   If PowerShell blocks activation, run the commands using `.\.venv\Scripts\python.exe` and `.\.venv\Scripts\alembic.exe` directly. The API listens on `http://127.0.0.1:8000`; OpenAPI documentation is at `/docs`.

### Frontend

Open another PowerShell terminal from the repository root:

```powershell
Set-Location .\frontend
Copy-Item .env.example .env
npm install
npm run dev
```

Vite runs at `http://localhost:5173`. `VITE_API_URL` in `frontend\.env` can point to another local API URL.

### Tests and production build

Run the backend test suite, frontend lint, and production build:

```powershell
Set-Location .\backend
.\.venv\Scripts\python.exe -m pytest
Set-Location ..\frontend
npm run lint
npm run build
```

Tests use the database configured in `backend\.env`; point it only at a disposable local development database.

## Seeded departments and roles

The development seed creates these 14 departments:

| Code | Department |
| --- | --- |
| ADM | Administration |
| INV | Investigation |
| ECD | Evidence Collection |
| ECSD | Evidence Custody & Storage |
| DFD | Digital Forensics |
| CID | Cybercrime Investigation |
| IRD | Incident Response |
| LAD | Legal Affairs |
| JRD | Judicial Review |
| ACD | Audit & Compliance |
| DPD | Data Protection & Privacy |
| ERVD | Evidence Review & Verification |
| FIV | Financial Integrity & Vigilance |
| HRD | Human Resources Investigations |

Alembic seeds 18 permission-based roles: Super Administrator, System Administrator, Department Head, Investigation Officer, Senior Investigation Officer, Evidence Collection Officer, Evidence Custodian, Forensic Examiner, Digital Forensic Analyst, Cybercrime Analyst, Incident Response Officer, Prosecutor / Legal Officer, Legal Advisor, Judge / Judicial Reviewer, External Auditor, Data Protection Officer, Evidence Review Officer, and Read-Only Viewer. Role permissions are enforced by FastAPI; UI visibility is not an authorization boundary.

## Fictional demo cases

After applying migrations and starting the local database, run the idempotent development seed from `backend/`:

```powershell
.\.venv\Scripts\python.exe .\seed_p0_dev.py
```

In addition to the Super Administrator and department approvers, the seed creates six deterministic cases across Cybercrime Investigation, Digital Forensics, Financial Integrity & Vigilance, Legal Affairs, Audit & Compliance, and Human Resources Investigations:

| Case ID | Scenario | Status |
| --- | --- | --- |
| `DEMO-CID-2026-001` | Phishing infrastructure review | Under Investigation |
| `DEMO-DFD-2026-001` | Workstation artifact examination | Active |
| `DEMO-FIV-2026-001` | Invoice anomaly / vigilance review | Open |
| `DEMO-LAD-2026-001` | Contract disclosure review | Closed |
| `DEMO-ACD-2026-001` | Expense control audit | Active |
| `DEMO-HRD-2026-001` | Workplace access review | Under Investigation |

Each case has two fictional TXT, CSV, or JSON evidence exhibits stored encrypted under `backend/evidence_storage/demo/`, SHA-256 hashes, retention metadata, custody assignments and audit history. The vigilance and HR examples include legal-hold evidence. Three pending cross-department evidence access requests are included for the review workflow. New active demo accounts use `@securedocs.dev`; old `.invalid` placeholder rows are left inactive to preserve history.

Case, evidence, custody, access-request, and audit identifiers are deterministic. Re-running the seed reuses existing records and files without duplicating them or resetting user-managed statuses, grants, or credentials. Newly created demo accounts use the shared `DEV_DEMO_ACCOUNT_PASSWORD` from local `backend/.env`; existing active account passwords are preserved. The seed is restricted to `APP_ENV=development`. Seeded sign-in still requires email OTP, so use the local console provider or configure a working email provider. If an existing sample file fails authenticated decryption or does not match its seeded hash, the seed stops with an explicit error rather than overwriting it.

### Development seed accounts

The seed creates one account for each active role, distributed across all 14 departments. Their password is the local value of `DEV_DEMO_ACCOUNT_PASSWORD` (never commit or share the filled `.env`). Role account employee IDs follow `DEV-{department code}-{ROLE_SLUG_IN_UPPERCASE}`.

| Email | Password | Role | Employee ID | Department |
| --- | --- | --- | --- | --- |
| `demo.role.super_administrator@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Super Administrator | `DEV-ADM-SUPER_ADMINISTRATOR` | Administration (ADM) |
| `demo.role.system_administrator@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | System Administrator | `DEV-ADM-SYSTEM_ADMINISTRATOR` | Administration (ADM) |
| `demo.role.department_head@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Department Head | `DEV-INV-DEPARTMENT_HEAD` | Investigation (INV) |
| `demo.role.investigation_officer@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Investigation Officer | `DEV-FIV-INVESTIGATION_OFFICER` | Financial Integrity & Vigilance (FIV) |
| `demo.role.senior_investigation_officer@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Senior Investigation Officer | `DEV-CID-SENIOR_INVESTIGATION_OFFICER` | Cybercrime Investigation (CID) |
| `demo.role.evidence_collection_officer@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Evidence Collection Officer | `DEV-ECD-EVIDENCE_COLLECTION_OFFICER` | Evidence Collection (ECD) |
| `demo.role.evidence_custodian@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Evidence Custodian | `DEV-ECSD-EVIDENCE_CUSTODIAN` | Evidence Custody & Storage (ECSD) |
| `demo.role.forensic_examiner@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Forensic Examiner | `DEV-DFD-FORENSIC_EXAMINER` | Digital Forensics (DFD) |
| `demo.role.digital_forensic_analyst@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Digital Forensic Analyst | `DEV-DFD-DIGITAL_FORENSIC_ANALYST` | Digital Forensics (DFD) |
| `demo.role.cybercrime_analyst@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Cybercrime Analyst | `DEV-CID-CYBERCRIME_ANALYST` | Cybercrime Investigation (CID) |
| `demo.role.incident_response_officer@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Incident Response Officer | `DEV-IRD-INCIDENT_RESPONSE_OFFICER` | Incident Response (IRD) |
| `demo.role.prosecutor_legal_officer@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Prosecutor / Legal Officer | `DEV-LAD-PROSECUTOR_LEGAL_OFFICER` | Legal Affairs (LAD) |
| `demo.role.legal_advisor@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Legal Advisor | `DEV-LAD-LEGAL_ADVISOR` | Legal Affairs (LAD) |
| `demo.role.judge_judicial_reviewer@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Judge / Judicial Reviewer | `DEV-JRD-JUDGE_JUDICIAL_REVIEWER` | Judicial Review (JRD) |
| `demo.role.external_auditor@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | External Auditor | `DEV-ACD-EXTERNAL_AUDITOR` | Audit & Compliance (ACD) |
| `demo.role.data_protection_officer@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Data Protection Officer | `DEV-DPD-DATA_PROTECTION_OFFICER` | Data Protection & Privacy (DPD) |
| `demo.role.evidence_review_officer@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Evidence Review Officer | `DEV-ERVD-EVIDENCE_REVIEW_OFFICER` | Evidence Review & Verification (ERVD) |
| `demo.role.read_only_viewer@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Read-Only Viewer | `DEV-HRD-READ_ONLY_VIEWER` | Human Resources Investigations (HRD) |

Each department also receives its own active Department Head account. All use the same local `DEV_DEMO_ACCOUNT_PASSWORD`; these dedicated accounts are assigned only to the department shown.

| Email | Employee ID | Department |
| --- | --- | --- |
| `demo.adm.head@securedocs.dev` | `DEV-ADM-DEPARTMENT-HEAD` | Administration (ADM) |
| `demo.inv.head@securedocs.dev` | `DEV-INV-DEPARTMENT-HEAD` | Investigation (INV) |
| `demo.ecd.head@securedocs.dev` | `DEV-ECD-DEPARTMENT-HEAD` | Evidence Collection (ECD) |
| `demo.ecsd.head@securedocs.dev` | `DEV-ECSD-DEPARTMENT-HEAD` | Evidence Custody & Storage (ECSD) |
| `demo.dfd.head@securedocs.dev` | `DEV-DFD-DEPARTMENT-HEAD` | Digital Forensics (DFD) |
| `demo.cid.head@securedocs.dev` | `DEV-CID-DEPARTMENT-HEAD` | Cybercrime Investigation (CID) |
| `demo.ird.head@securedocs.dev` | `DEV-IRD-DEPARTMENT-HEAD` | Incident Response (IRD) |
| `demo.lad.head@securedocs.dev` | `DEV-LAD-DEPARTMENT-HEAD` | Legal Affairs (LAD) |
| `demo.jrd.head@securedocs.dev` | `DEV-JRD-DEPARTMENT-HEAD` | Judicial Review (JRD) |
| `demo.acd.head@securedocs.dev` | `DEV-ACD-DEPARTMENT-HEAD` | Audit & Compliance (ACD) |
| `demo.dpd.head@securedocs.dev` | `DEV-DPD-DEPARTMENT-HEAD` | Data Protection & Privacy (DPD) |
| `demo.ervd.head@securedocs.dev` | `DEV-ERVD-DEPARTMENT-HEAD` | Evidence Review & Verification (ERVD) |
| `demo.fiv.head@securedocs.dev` | `DEV-FIV-DEPARTMENT-HEAD` | Financial Integrity & Vigilance (FIV) |
| `demo.hrd.head@securedocs.dev` | `DEV-HRD-DEPARTMENT-HEAD` | Human Resources Investigations (HRD) |

Case owners, custodians, and the additional legal-department access requester are also active users. They use the same local `DEV_DEMO_ACCOUNT_PASSWORD`.

| Email | Password | Role | Employee ID | Department |
| --- | --- | --- | --- | --- |
| `demo.cid.investigator@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Cybercrime Analyst | `DEMO-CID-ANALYST` | Cybercrime Investigation (CID) |
| `demo.custodian.cid@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Evidence Custodian | `DEMO-CID-CUSTODIAN` | Cybercrime Investigation (CID) |
| `demo.dfd.investigator@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Digital Forensic Analyst | `DEMO-DFD-ANALYST` | Digital Forensics (DFD) |
| `demo.custodian.dfd@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Evidence Custodian | `DEMO-DFD-CUSTODIAN` | Digital Forensics (DFD) |
| `demo.fiv.investigator@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Investigation Officer | `DEMO-FIV-INVESTIGATOR` | Financial Integrity & Vigilance (FIV) |
| `demo.custodian.fiv@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Evidence Custodian | `DEMO-FIV-CUSTODIAN` | Financial Integrity & Vigilance (FIV) |
| `demo.lad.investigator@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Investigation Officer | `DEMO-LAD-INVESTIGATOR` | Legal Affairs (LAD) |
| `demo.lad.legal-reviewer@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Legal Advisor | `DEMO-LAD-REVIEWER` | Legal Affairs (LAD) |
| `demo.custodian.lad@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Evidence Custodian | `DEMO-LAD-CUSTODIAN` | Legal Affairs (LAD) |
| `demo.acd.investigator@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Investigation Officer | `DEMO-ACD-INVESTIGATOR` | Audit & Compliance (ACD) |
| `demo.custodian.acd@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Evidence Custodian | `DEMO-ACD-CUSTODIAN` | Audit & Compliance (ACD) |
| `demo.hrd.investigator@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Investigation Officer | `DEMO-HRD-INVESTIGATOR` | Human Resources Investigations (HRD) |
| `demo.custodian.hrd@securedocs.dev` | `DEV_DEMO_ACCOUNT_PASSWORD` | Evidence Custodian | `DEMO-HRD-CUSTODIAN` | Human Resources Investigations (HRD) |

The primary `superadmin@securedocs.dev` account retains its existing `DEV_SUPER_ADMIN_PASSWORD` and gets employee ID `DEV-ADM-SUPERADMIN` if it has none. The existing `custodian.p0@test.com` smoke account and password are not modified by the demo seed. These established local accounts are separate from the shared demo-account password:

| Email | Password | Role | Employee ID | Department |
| --- | --- | --- | --- | --- |
| `superadmin@securedocs.dev` | `DEV_SUPER_ADMIN_PASSWORD` (existing local value) | Super Administrator; existing Evidence Custodian assignment preserved | `DEV-ADM-SUPERADMIN` (set if missing) | Investigation (INV), Administration (ADM) |
| `custodian.p0@test.com` | Existing local password (preserved) | Evidence Custodian | Existing value (unchanged) | Investigation (INV), Evidence Custody & Storage (ECSD) |

`users` has no separate persisted email-verification column. Seeded users are provisioned as active development accounts; the existing login OTP flow remains mandatory and verifies access to the configured email delivery channel before issuing a session.

## Current features

- JWT authentication with email OTP required before issuing a login session, account activation, registration approval, and registration email verification.
- Required employee ID and optional proof reference on registration requests, visible to approvers and retained on approved user accounts.
- Settings with an authenticated user's profile, assigned roles/departments, and effective permissions; non-secret system status is limited to users with `settings.view`.
- Authenticated password changes with current-password verification and strength requirements, plus generic-response forgotten-password resets using email OTP.
- Department and case-scoped RBAC, assignments, and expiring, exact-scope access requests with approval and revocation. Super Administrators can override departmental membership/authority checks for access-request decisions; the override role is recorded in Audit Logs.
- Per-department user lifecycle administration: Department Heads see and manage officers assigned exclusively to their own department, including verified registration approvals, role assignments, and activation/deactivation. Privileged roles and cross-department targets are rejected by the API. Only the Super Administrator can appoint Department Heads; System Administrators retain global user visibility and cannot appoint or manage Department Heads.
- Audited case status transitions using the existing title-case statuses: Open → Active / Under Investigation / Closed; Active ↔ Under Investigation; Active / Under Investigation → Closed; Closed → Active / Archived; Archived is terminal. Case updates require `cases.update`; closing or archiving also requires `cases.close`. Closed and archived cases reject new evidence and versions at the API.
- Encrypted evidence storage, SHA-256 integrity verification, immutable version history, and audit events for integrity outcomes.
- HMAC-SHA256 evidence/document signatures with version-specific signing, optional approval notes and purpose, RBAC-scoped listing and verification, and audit events for signature creation, verification, and denied or failed signing attempts.
- Permission- and scope-checked in-browser evidence previews for PDF, PNG/JPEG/WEBP/GIF, TXT, CSV, JSON, and LOG files. Preview bytes are decrypted and integrity-verified; successful previews are recorded in the audit log.
- A dynamically scoped in-app notifications feed for registration approvals, assigned access reviews, retention deadlines, and recent access decisions or grant revocations.
- Authentication throttling uses sliding windows: login 5/email and 30/IP per 15 minutes; login OTP sends/resends 5/email and 20/IP per hour (also subject to the 60-second OTP resend cooldown); login OTP verification 5/email and 30/IP per 15 minutes; registration submission 3/email and 20/IP per hour; email verification 5/email and 30/IP per 15 minutes; registration OTP resend 5/email and 20/IP per hour; password-reset requests 3/email and 20/IP per hour; reset-code attempts 5/email and 30/IP per 15 minutes. Lockouts return HTTP 429 with `Retry-After` and are recorded in Audit Logs.
- Server-validated token versions support `POST /auth/logout`, `POST /auth/revoke-sessions`, password-change session rotation, and immediate revocation of previous sessions after password reset. Explicit logout records the current session event; sign-out-all-devices requires signing in again.
- Evidence retention dates and legal holds, with backend enforcement against new versions while either control is active.
- Retention-expired evidence archiving and disposal for users with `evidence.manage_retention` and matching evidence/case scope. Both actions require no active legal hold and an expired retention date. Archiving retains stored content; disposal removes the original and version files while preserving evidence, version, and audit metadata.
- Chain-of-custody history, department/case/status/action/date filters, CSV exports, and printable reports.
- Permission-scoped audit-log search and filtering with CSV export and printable reports.
- Department, membership, approval-authority, and user/role administration.

Evidence hashes are calculated over plaintext consistently at upload and checked after decryption. Retention, legal-hold, case lifecycle, and disposal controls are enforced by the application API as well as reflected in the UI; they do not replace database backups or operational retention policy. The OTP mail flow requires a configured email provider and an `EMAIL_OTP_SECRET` of at least 32 bytes.

### Digital signatures

Configure `DOCUMENT_SIGNATURE_HMAC_KEY` in `backend/.env` with at least 32 random bytes (generate a local value with `python -c "import secrets; print(secrets.token_hex(32))"`). The key is server-only and is never returned by the API. Keep it in secure local secret storage and preserve it: rotating or losing the key makes existing signatures unverifiable. Apply the additive `20261215_document_signatures` migration with `alembic upgrade head`; it creates the signature ledger and grants the new `evidence.sign` permission to authorized reviewer, custodian, officer, and administrator roles without changing existing permissions.

Authorized users can sign evidence or a specific evidence version through `POST /evidence/{evidence_id}/signatures` (optional `version_id`, `purpose`, and `approval_note`), list signatures through `GET /evidence/{evidence_id}/signatures` (optional `version_id` filter), and verify one through `POST /evidence/{evidence_id}/signatures/{signature_id}/verify`. Signing first authenticates/decrypts the stored content and checks its SHA-256 hash. Verification checks the HMAC over the immutable signer, purpose, timestamp, target, and signed hash, and separately compares both the current stored hash and decrypted file hash. Changed files, changed stored hashes, or changed signature metadata are reported as invalid. The database ledger records the signer and verification status; Audit Logs record `DOCUMENT_SIGNED`, `DOCUMENT_SIGNATURE_VERIFIED`, and `DOCUMENT_SIGNATURE_FAILED` events. HMAC signing is a server-managed shared-key integrity mechanism, not a public-key certificate or external legal-signature service.

### Email OTP delivery

Registration requests must verify the email OTP before they can be approved. Login and forgotten-password reset codes use the same mail service. For local development, `EMAIL_PROVIDER=console` prints messages with an explicit development-only label; console delivery is rejected outside `APP_ENV=development`. To send real email, set `EMAIL_PROVIDER=smtp` and configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM_EMAIL`, and, when required by the provider, both `SMTP_USERNAME` and `SMTP_PASSWORD`. Use `SMTP_USE_TLS=true` for STARTTLS (the default) or `SMTP_USE_SSL=true` for implicit TLS; do not enable both. SMTP tests mock the client and make no real network calls. `EMAIL_PROVIDER=resend` remains available with `RESEND_API_KEY` and `EMAIL_FROM`.

The settings system-status response reports the selected provider, whether its configuration is ready, and the SMTP transport mode; it does not return SMTP hosts, usernames, or credentials. Copy the placeholders in `backend/.env.example` into a local `.env` and replace them with values issued for your mail account. Never commit SMTP credentials.

The P5-B Alembic migration `20261214_auth_security` adds `users.token_version` (existing accounts start at version 0) and the indexed `auth_rate_limit_events` table, which stores keyed hashes rather than raw email/IP rate-limit identifiers. The additive `20261214_employee_login_otp` migration adds nullable `employee_id` columns to existing user and registration records, adds optional `registration_requests.proof_reference`, and expands the OTP-purpose constraint to include login challenges. Apply migrations with `alembic upgrade head`; existing rows remain compatible, and existing version-0 JWTs remain valid until a password change/reset or explicit session revocation. `POST /auth/login` and the existing `/login` alias now return only a short-lived OTP challenge; `POST /auth/login/verify-otp` issues the session token after verification, and `POST /auth/login/resend-otp` supports cooldown-limited resends. Authenticated entry points remain `POST /auth/logout` and `POST /auth/revoke-sessions`; existing `/registration/verify-email` and `/registration/resend-code` routes remain supported, with `/auth/verify-email` and `/auth/resend-otp` aliases.

The additive `20261216_department_autonomy` migration grants Department Heads the user lifecycle permissions required by the scoped UI. Route-level checks constrain those permissions to their assigned departments and prevent privileged-role changes. Apply it together with the existing migrations using `alembic upgrade head`.
