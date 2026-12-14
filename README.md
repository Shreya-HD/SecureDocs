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

   Edit `backend\.env` with the local PostgreSQL password, generated JWT and evidence-encryption keys, an OTP secret, and a development super-administrator password. Do not commit `.env` or use development secrets in production.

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

Run backend tests from `backend` and the production frontend build from `frontend`:

```powershell
Set-Location .\backend
.\.venv\Scripts\python.exe -m pytest
Set-Location ..\frontend
npm run build
```

Tests use the database configured in `backend\.env`; point it only at a disposable local development database.

## Seeded departments and roles

The development seed creates these departments:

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

Alembic seeds 18 permission-based roles: Super Administrator, System Administrator, Department Head, Investigation Officer, Senior Investigation Officer, Evidence Collection Officer, Evidence Custodian, Forensic Examiner, Digital Forensic Analyst, Cybercrime Analyst, Incident Response Officer, Prosecutor / Legal Officer, Legal Advisor, Judge / Judicial Reviewer, External Auditor, Data Protection Officer, Evidence Review Officer, and Read-Only Viewer. Role permissions are enforced by FastAPI; UI visibility is not an authorization boundary.

## Current features

- JWT authentication, account activation, registration approval, and email verification.
- Department and case-scoped RBAC, assignments, and expiring, exact-scope access requests with approval and revocation.
- Encrypted evidence storage, SHA-256 integrity verification, immutable version history, and audit events for integrity outcomes.
- Evidence retention dates and legal holds, with backend enforcement against new versions while either control is active.
- Chain-of-custody history, department/case/status/action/date filters, CSV exports, and printable reports.
- Permission-scoped audit-log search and filtering with CSV export and printable reports.
- Department, membership, approval-authority, and user/role administration.

Evidence hashes are calculated over plaintext consistently at upload and checked after decryption. Retention and legal-hold controls apply to evidence changes through the application API; they do not replace database backups or operational retention policy.
