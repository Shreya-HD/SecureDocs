# Project memory

## Product intent & audience

- Project: SDEMS — Secure Digital Evidence Management System (existing imported repository).
- Users are internal agency/department staff (officers, custodians, admins); workflow involves evidence intake, custody handoffs, and admin approvals.
- Core domain: secure evidence upload/storage, encryption at rest, SHA-256 integrity, chain of custody, RBAC + department scoping, temporary access grants, registration approval workflow, audit logging, authorized downloads.

## Brand personality & voice

- No explicit brand identity present; UI is utilitarian/administrative (dashboard-style internal tool). Tone should be precise, formal, trust-oriented (law-enforcement/evidence handling context).

## Visual design & UX direction

- Frontend: React 19 + Vite + Tailwind CSS 4; single-page app using manual page-state navigation (react-router-dom installed but unused).
- Main views: Dashboard (currently hardcoded mock data), Case Management, Evidence Management, Chain of Custody, Audit Logs, User Management, Registration Approvals, Login, Registration.
- Frontend↔backend contract verified working: axios with token from localStorage, interceptor attaches Bearer token; baseURL hardcoded to `http://127.0.0.1:8000` (should become env-driven `VITE_API_URL`).
- UX gaps: no UI for temporary access requests, custody transfer UI thin, no 401-expiry handling, dashboard not data-driven.

## Decisions, constraints & rationale

- Tech stack (user-mandated, non-negotiable): React, FastAPI, PostgreSQL, SQLAlchemy, Alembic, JWT auth, RBAC. No Supabase/Firebase/MongoDB; no rewrites or file deletions; no schema/migration changes.
- Analysis-only phase: no files may be modified yet; detailed assessment + roadmap delivered (Phases 1–3 in prior response).
- Backend structure: 9 routers (cases, evidence, versions, custody, access-requests, departments, registration, registration-requests, users, audit), services for encryption (AES-256-GCM, `SDEMS1` magic header), storage (local disk only; s3/gcs/azure in schema but unimplemented), RBAC, access requests, email/verification.
- Auth: HS256 JWT, 30-min expiry, `sub=email`, pwdlib hashing, secret from env; per-request DB user lookup (revocation works, 3–5 queries/request overhead).
- Data model: `User` (email PK), `Case`, `CaseAssignment`, `Evidence` (SHA-256, legacy nullable `file_path`), `EvidenceStorageReference`, `AuditLog`, `EvidenceVersion`, `EvidenceCustody` (1:1), `EvidenceCustodyTransfer` (PENDING/ACCEPTED/REJECTED/CANCELLED), RBAC tables in `rbac_models.py`. 10 Alembic migrations.
- Known issues catalogued: whole-file in-memory encrypt/decrypt (DoS risk), `list_evidence` N+1, `/database-test` unauthenticated leak, no rate limiting/lockout/failed-login audit, no refresh tokens/`jti`/revocation, dead code `require_scoped_permission`, hardcoded CORS/axios URL, email-as-PK fragility.
- Stray 0-byte files exist (backend migration duplicate, `frontend/src/EvidenceManagement.jsx`) — flagged for later deletion pending approval.
- Uploads: extension allowlist, 50 MB cap, 0600 perms, rollback cleanup; storage path-traversal defended via `resolve()` + `commonpath`.

## Open questions & assumptions

- Which Phase 1 item the user wants to start with (awaiting direction).
- Whether deletion of the two 0-byte stray files will be approved.
- Whether refresh tokens vs. sliding sessions is preferred for session renewal.
- SMTP/email-service configuration details for registration flow unverified; resend rate limits need testing.
- Target deployment environment unknown (affects CORS/base-URL/storage-provider decisions); assumption is local dev for now.