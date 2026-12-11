\# SDEMS — PROJECT HANDOFF DOCUMENT



\*\*Project Name:\*\* Secure Digital Evidence Management System (SDEMS)  

\*\*Project Purpose:\*\* Secure management of legal and investigation documents and digital evidence.  

\*\*Current Architecture:\*\* React + FastAPI + PostgreSQL  

\*\*Project Status:\*\* Partially implemented; development in progress.  

\*\*Handoff Purpose:\*\* Enable another AI coding assistant to understand the existing implementation, audit it, and safely complete the remaining requirements.



\---



\# 1. IMPORTANT INSTRUCTIONS FOR THE NEXT AI ASSISTANT



You are continuing an existing software project. You are NOT starting a new project.



Follow these rules:



1\. Inspect the existing source code before making any changes.

2\. Preserve the existing FastAPI + PostgreSQL architecture.

3\. Do not migrate to Supabase, MongoDB, Firebase, or another backend without explicit approval.

4\. Do not delete, reset, recreate, or overwrite the existing database.

5\. Preserve existing users, departments, roles, permissions, cases, evidence, audit records, and migration history.

6\. Do not replace working code with simplified demonstrations or mock implementations.

7\. Do not claim a feature is complete until its implementation and tests have been inspected.

8\. Identify existing bugs before proposing modifications.

9\. Make changes incrementally and explain which files will be changed.

10\. Provide exact Windows PowerShell commands for all setup, testing, and execution steps.

11\. Never request or expose passwords, JWTs, API keys, encryption keys, or `.env` contents.

12\. Do not change database schema without reviewing the existing Alembic migration history.

13\. Create backups before risky modifications.

14\. Do not remove existing backup files without permission.

15\. Maintain compatibility with the existing frontend and backend APIs.



\*\*First task:\*\* Perform a read-only audit of the supplied project. Do not modify any files during the initial audit.



\---



\# 2. PROJECT LOCATION



Original Windows project directory:



`C:\\Users\\nayan\\SecureEvidenceSystem`



Project structure:



```text

SecureEvidenceSystem/

│

├── backend/

│   ├── migrations/

│   │   └── versions/

│   ├── tests/

│   ├── main.py

│   ├── auth.py

│   ├── database.py

│   ├── db\_models.py

│   ├── rbac\_models.py

│   ├── rbac\_service.py

│   ├── dependencies.py

│   ├── evidence\_routes.py

│   ├── evidence\_encryption\_service.py

│   ├── evidence\_storage\_service.py

│   ├── evidence\_version\_routes.py

│   ├── case\_routes.py

│   ├── custody\_routes.py

│   ├── audit\_routes.py

│   ├── department\_routes.py

│   ├── user\_management\_routes.py

│   ├── registration\_routes.py

│   ├── access\_request\_routes.py

│   ├── access\_request\_service.py

│   ├── email\_service.py

│   ├── email\_verification\_service.py

│   ├── requirements.txt

│   └── alembic.ini

│

├── frontend/

│   ├── public/

│   ├── src/

│   ├── package.json

│   ├── package-lock.json

│   ├── vite.config.js

│   └── README.md

│

└── .gitignore

```



The actual ZIP may contain additional files. Inspect the supplied archive rather than assuming this is the complete file inventory.



\---



\# 3. APPROVED TECHNOLOGY ARCHITECTURE



\## Backend



\- Python

\- FastAPI

\- SQLAlchemy

\- PostgreSQL 18

\- Alembic

\- JWT authentication

\- Argon2/password hashing support

\- Cryptography library

\- Pydantic

\- Uvicorn



\## Frontend



\- React 19

\- Vite 8

\- Tailwind CSS 4

\- Axios

\- React Router

\- Lucide React



\## Database



Database name:



`secure\_evidence\_db`



Database engine: PostgreSQL 18.



The project owner explicitly selected the existing FastAPI + PostgreSQL architecture.



Do not switch architectures.



\---



\# 4. RUNNING THE APPLICATION



\## Backend



Open PowerShell:



```powershell

cd C:\\Users\\nayan\\SecureEvidenceSystem\\backend

```



Start the backend:



```powershell

.\\venv\\Scripts\\python.exe -m uvicorn main:app --reload

```



Backend API:



`http://127.0.0.1:8000`



Swagger documentation:



`http://127.0.0.1:8000/docs`



\## Frontend



Open another PowerShell window:



```powershell

cd C:\\Users\\nayan\\SecureEvidenceSystem\\frontend

```



Start frontend:



```powershell

npm run dev

```



Frontend:



`http://localhost:5173/`



Build frontend:



```powershell

npm run build

```



Run lint:



```powershell

npm run lint

```



\---



\# 5. DATABASE AND MIGRATION INFORMATION



Database: `secure\_evidence\_db`



PostgreSQL version: 18.7 (last recorded environment check).



Alembic migration scripts found in the project:



\- `4f5a1af99310\_baseline\_existing\_postgresql\_schema.py`

\- `20261202\_evidence\_storage\_references.py`

\- `20261202\_evidence\_retention.py`

\- `20261206\_rbac\_foundation.py`

\- `801b90512e78\_department\_access\_approval\_workflow.py`

\- `20261207\_registration\_requests.py`

\- `c0717e5aa77b\_add\_email\_verification\_codes.py`

\- `05c3dc780876\_add\_evidence\_version\_history.py`

\- `0571aba2436d\_add\_registration\_email\_verification\_.py`



Last recorded Alembic head:



`0571aba2436d`



This must be independently verified against the supplied migration files and live database before any migration is created or applied.



Important database tables include:



\- users

\- cases

\- case\_assignments

\- evidence

\- evidence\_storage\_references

\- audit\_logs

\- roles

\- permissions

\- role\_permissions

\- user\_roles

\- departments

\- user\_departments

\- temporary\_access\_grants

\- department\_approval\_authorities

\- access\_requests

\- access\_request\_approvals

\- registration\_requests



There may be additional tables. Inspect the SQLAlchemy models and migrations.



\*\*Important:\*\* The ZIP does not contain the live PostgreSQL database. Do not assume the source code alone proves the live database state.



\---



\# 6. ORGANIZATIONAL DEPARTMENTS



The project owner approved these 12 departments:



| Department | Code |

|---|---|

| Administration | ADM |

| Investigation | INV |

| Evidence Collection | ECD |

| Evidence Custody \& Storage | ECSD |

| Digital Forensics | DFD |

| Cybercrime Investigation | CID |

| Incident Response | IRD |

| Legal Affairs | LAD |

| Judicial Review | JRD |

| Audit \& Compliance | ACD |

| Data Protection \& Privacy | DPD |

| Evidence Review \& Verification | ERVD |



Preserve these department names and codes.



Do not invent additional departments or subdivisions.



\---



\# 7. USER ROLES



The system has 18 approved role definitions:



1\. super\_administrator

2\. system\_administrator

3\. department\_head

4\. investigation\_officer

5\. senior\_investigation\_officer

6\. evidence\_collection\_officer

7\. evidence\_custodian

8\. forensic\_examiner

9\. digital\_forensic\_analyst

10\. cybercrime\_analyst

11\. incident\_response\_officer

12\. prosecutor\_legal\_officer

13\. legal\_advisor

14\. judge\_judicial\_reviewer

15\. external\_auditor

16\. data\_protection\_officer

17\. evidence\_review\_officer

18\. read\_only\_viewer



\## Organizational access principles



\- One application with role-specific dashboards, sidebars, and modules.

\- Super Administrator has global governance privileges.

\- Department Heads must be restricted to authorized departmental information.

\- Users must be restricted by role, department, and case scope.

\- Users must not receive unrestricted access merely because they are registered.

\- Privileged actions must be audited.

\- Super Administrator must not silently modify or delete evidence or audit history.



\---



\# 8. AUTHENTICATION AND REGISTRATION



\## Known implementation



The project has:



\- Password hashing.

\- JWT authentication.

\- User activation status.

\- Self-registration workflow.

\- Requested role and department.

\- Email OTP verification.

\- OTP hashing.

\- OTP expiration.

\- OTP attempt limits.

\- OTP resend throttling.

\- Registration approval endpoints.

\- Registration audit events.



Known registration endpoints include:



```text

GET  /registration/options

POST /registration/submit

POST /registration/resend-code

POST /registration/verify-email



GET  /registration-requests/pending

POST /registration-requests/{request\_id}/approve

POST /registration-requests/{request\_id}/reject

```



The registration workflow is not considered fully complete.



\## Intended registration process



1\. Applicant submits registration details.

2\. Applicant requests a role and department.

3\. Applicant verifies their email address.

4\. Account remains inactive while awaiting approval.

5\. Departmental verification must be incorporated.

6\. Final Super Administrator approval activates the account.

7\. Role and department memberships are assigned through authorized approval.

8\. All actions are recorded in audit logs.



Do not assume email OTP proves the person's organizational identity.



\## Remaining authentication requirements



\- Mandatory Authenticator-compatible TOTP MFA for all 18 roles.

\- Secure MFA enrollment.

\- MFA verification during login.

\- Recovery codes and secure recovery procedures.

\- Password reset workflow.

\- Login history.

\- Failed login monitoring.

\- Session management and revocation.



\---



\# 9. EVIDENCE MANAGEMENT AND SECURITY



Evidence management is one of the most important parts of SDEMS.



\## Known implementation



The project contains:



\- Evidence upload routes.

\- Evidence listing.

\- Evidence detail.

\- Evidence download.

\- SHA-256 integrity verification.

\- AES-256-GCM encryption service.

\- Evidence storage service.

\- Evidence version history.

\- Access checks.

\- Audit logging.



Known routes include:



```text

POST /evidence/upload

GET  /evidence/

GET  /evidence/{id}

GET  /evidence/{id}/download

GET  /evidence/{id}/verify

```



Inspect the actual route definitions and API methods before relying on these paths.



\## Security requirements



1\. Encrypt evidence at rest using authenticated encryption.

2\. Preserve SHA-256 integrity verification independently of encryption.

3\. Verify evidence integrity before authorized download.

4\. Never expose storage paths or encryption keys to unauthorized users.

5\. Restrict uploads, viewing, downloading, and verification by permissions and resource scope.

6\. Log evidence-related actions.

7\. Maintain evidence version history.

8\. Preserve original evidence and historical records.

9\. Record every relevant chain-of-custody event.



\## Remaining evidence requirements



\- Full evidence search and filtering.

\- Evidence categorization.

\- Evidence lifecycle management.

\- Retention and archival workflows.

\- Secure deletion policy with authorization and audit requirements.

\- Complete version comparison.

\- Improved evidence metadata.

\- Forensic examination workflows.

\- Digital signatures where required.

\- Additional security tests.



Do not claim that AES-256-GCM, key management, or secure storage is fully production-ready without reviewing the implementation.



\---



\# 10. CASE MANAGEMENT



Known implementation:



\- Case routes.

\- Case listing.

\- Case creation.

\- Case access checks.

\- Case assignment foundation.

\- Department and creator scope checks.



Important access principle:



A user's access to a case depends on authorized role permissions and case scope.



Known scope sources include:



\- Case creator.

\- Explicit case assignment.

\- Active membership in the case's department.

\- Authorized temporary access grant.



Cases without a department assignment should not automatically become visible to all departments.



\## Remaining case requirements



\- Complete case CRUD with appropriate safeguards.

\- Case assignment and reassignment.

\- Case status lifecycle.

\- Case closure and reopening.

\- Case search and filters.

\- Department-based visibility.

\- Case activity history.

\- More comprehensive frontend permission handling.



\---



\# 11. ROLE-BASED ACCESS CONTROL



The project contains:



\- Role definitions.

\- Permission definitions.

\- Role-permission relationships.

\- User-role relationships.

\- Department membership.

\- Permission dependencies.

\- Case-level scope checks.

\- Evidence-level scope checks.



The Super Administrator previously had 34 assigned permissions.



A Digital Forensic Analyst was previously configured with these permissions:



\- dashboard.view

\- cases.view

\- evidence.view

\- evidence.download

\- evidence.verify

\- custody.view

\- custody.create

\- reports.view

\- forensic\_reports.create

\- settings.view



These are historical observations and must be checked against the supplied source and current database.



\## Required RBAC principles



\- Least privilege.

\- Role-based permissions.

\- Department-level restrictions.

\- Case-level restrictions.

\- Resource-level restrictions.

\- Explicit authorization for sensitive actions.

\- No self-approval of access requests.

\- Audited role and permission changes.



\---



\# 12. CROSS-DEPARTMENT ACCESS REQUESTS



Existing code includes:



\- Access request routes.

\- Access request service.

\- Department approval authority model.

\- Access request approval model.

\- Temporary access grant model.



The project owner selected configurable departmental approvers rather than hardcoded approver assignments.



\## Intended workflow



1\. User requests access to a particular case or evidence resource.

2\. The system identifies authorized departmental approvers.

3\. Approver reviews the request.

4\. Self-approval is prohibited.

5\. Approved access is restricted to the requested resource and permissions.

6\. Temporary grants expire automatically or become invalid after their expiry.

7\. Authorized administrators can revoke grants.

8\. All request, approval, expiry, and revocation events are audited.



Initial requestable permissions:



\- cases.view

\- evidence.view

\- evidence.download



\## Remaining work



\- Configure departmental approval authorities.

\- Test the full approval workflow.

\- Test rejection.

\- Test cancellation.

\- Test expiry.

\- Test revocation.

\- Test unauthorized and self-approval attempts.

\- Verify audit records.

\- Verify exact resource scoping.



\---



\# 13. AUDIT LOGS AND CHAIN OF CUSTODY



Known files include:



\- audit\_routes.py

\- custody\_routes.py

\- ChainOfCustody.jsx

\- AuditLogs.jsx



Existing foundation includes audit records and chain-of-custody functionality.



\## Remaining requirements



\- Complete chronological custody records.

\- Record transfers between custodians.

\- Physical evidence handover records.

\- Record the actor, action, date, time, and resource.

\- Record relevant integrity information.

\- Record failed access attempts.

\- Record administrative security events.

\- Restrict audit log access.

\- Protect audit history from unauthorized modification or deletion.

\- Add appropriate verification and reporting features.



Do not assume the current chain-of-custody module implements every required physical and digital transfer process.



\---



\# 14. FRONTEND IMPLEMENTATION



Frontend files found include:



```text

frontend/src/

│

├── api.js

├── App.jsx

├── App.css

├── index.css

├── main.jsx

│

├── components/

│   ├── AuditLogs.jsx

│   ├── CaseManagement.jsx

│   ├── ChainOfCustody.jsx

│   ├── EvidenceManagement.jsx

│   ├── Login.jsx

│   ├── Registration.jsx

│   ├── RegistrationApprovals.jsx

│   ├── Registration\_before\_OTP.jsx

│   ├── Sidebar.jsx

│   └── UserManagement.jsx

│

└── assets/

```



The root-level `frontend/src/EvidenceManagement.jsx` was observed to be empty (0 bytes). The actual component is under `frontend/src/components/EvidenceManagement.jsx`.



Preserve both until their references and purpose are checked.



\## Known frontend gaps



\- User Management previously displayed a placeholder.

\- Case creation controls were not fully permission-aware.

\- Some role-specific module visibility requires further work.

\- Dashboard statistics and reporting are incomplete.

\- Registration workflow has been implemented but needs full integration testing.

\- Responsive and accessibility testing is still required.



\## UI design direction



The application should have a professional forensic, police, and judicial environment.



Preferred theme:



\- Navy.

\- Teal.

\- Gold.

\- Burgundy.

\- Khaki sidebar accents.



Main interface identity:



\*\*Investigation Control Centre\*\*



The interface should remain professional, accessible, responsive, and appropriate for legal evidence management.



\---



\# 15. TESTING STATUS



Previously reported tests and checks include:



\- FastAPI application import succeeded.

\- Frontend production build succeeded.

\- Email OTP generation and verification tests passed.

\- OTP single-use and attempt-limit checks passed.

\- Registration approval was tested.

\- Evidence download was tested for an authorized investigator.

\- Evidence integrity verification returned VERIFIED for a tested evidence record.

\- Unauthorized analyst case creation was denied.

\- Unauthorized analyst evidence upload was denied.

\- Analyst evidence listing respected access scope.

\- Investigator evidence listing returned authorized records.



These are previously reported test results, not proof that all tests currently pass in the supplied ZIP.



The supplied backend test folder includes:



`backend/tests/test\_evidence\_storage.py`



\## Required testing work



\- Run the existing automated tests.

\- Add authentication tests.

\- Add MFA tests.

\- Add registration tests.

\- Add role and permission tests.

\- Add department-scope tests.

\- Add case-scope tests.

\- Add evidence encryption/decryption tests.

\- Add integrity tampering tests.

\- Add access request workflow tests.

\- Add audit and custody tests.

\- Add frontend integration tests.

\- Test negative authorization scenarios.



Use a safe test database. Never run destructive tests against production or the user's real database.



\---



\# 16. REMAINING DEVELOPMENT ROADMAP



The next AI assistant must inspect the supplied code and refine this roadmap based on actual implementation.



\## Phase 1 — Read-only project audit



\- Inventory all backend and frontend source files.

\- Inspect every route and service.

\- Inspect SQLAlchemy models.

\- Inspect all Alembic migrations.

\- Inspect frontend API integration.

\- Identify missing implementations.

\- Identify bugs and duplicate/unused files.

\- Compare implementation against the original requirements.

\- Produce a completion matrix.



\## Phase 2 — Security and RBAC



\- Validate all 18 roles.

\- Validate all permissions.

\- Complete department-scoped access.

\- Complete case-scoped access.

\- Complete evidence-scoped access.

\- Complete temporary access.

\- Configure approval authorities.

\- Complete access request tests.

\- Implement mandatory TOTP MFA.



\## Phase 3 — Registration and user management



\- Complete departmental verification.

\- Complete Super Administrator approval.

\- Complete User Management UI.

\- Implement role and permission administration.

\- Implement safe user activation/deactivation.

\- Implement password reset and login history.



\## Phase 4 — Case and evidence management



\- Complete case lifecycle.

\- Complete case assignments.

\- Complete evidence search and filtering.

\- Complete evidence metadata.

\- Complete retention and archival workflows.

\- Complete evidence version management.

\- Validate encryption and integrity controls.



\## Phase 5 — Chain of custody and auditing



\- Complete digital custody tracking.

\- Complete physical evidence handover.

\- Complete audit event coverage.

\- Protect audit history.

\- Add audit reporting.



\## Phase 6 — Reports and operational features



\- Forensic reports.

\- Case reports.

\- Evidence reports.

\- Global search.

\- Notifications.

\- Dashboard statistics.

\- Administrative reporting.



\## Phase 7 — Quality assurance



\- Backend automated tests.

\- Frontend tests.

\- Security testing.

\- Authorization testing.

\- Integration testing.

\- Error handling.

\- Performance testing.

\- Accessibility and responsive testing.



\## Phase 8 — Deployment and documentation



\- Production configuration.

\- Secure secret management.

\- Database backup and recovery procedures.

\- Logging and monitoring.

\- Deployment guide.

\- User guide.

\- Administrator guide.

\- Technical documentation.

\- Final security review.



\---



\# 17. IMPORTANT PROJECT SAFETY REQUIREMENTS



The project manages sensitive legal and investigation evidence.



The following must be treated as high-priority requirements:



\- Confidentiality.

\- Integrity.

\- Availability.

\- Authentication.

\- Authorization.

\- Non-repudiation where applicable.

\- Chain of custody.

\- Auditability.

\- Secure encryption and key management.

\- Data retention.

\- Disaster recovery.



Never use real confidential evidence when testing.



Never expose secrets in logs, frontend code, screenshots, or documentation.



Never silently change existing user privileges.



Never silently reassign cases or evidence.



Never remove audit history.



\---



\# 18. REQUIRED FIRST RESPONSE FROM THE NEXT AI



After receiving the project ZIP and this document, the next AI must:



1\. Confirm the archive was received.

2\. Inspect the project structure.

3\. Read this handoff document.

4\. Inspect backend source code.

5\. Inspect frontend source code.

6\. Inspect Alembic migrations.

7\. Identify the actual implementation status.

8\. Compare the implementation against the requirements.

9\. Produce a detailed report with these categories:



&#x20;  - Implemented and verified.

&#x20;  - Implemented but not fully tested.

&#x20;  - Partially implemented.

&#x20;  - Not implemented.

&#x20;  - Broken or requiring correction.

&#x20;  - Cannot verify without access to the live database or external configuration.



10\. Recommend the next development task.



\*\*Do not start modifying code until the initial audit report has been presented and the project owner has approved the next task.\*\*



\---



\# 19. FINAL PROJECT OWNER INSTRUCTION



The objective is to complete the existing SDEMS application into a secure, reliable, fully functional, production-quality Digital Evidence Management System.



Preserve the existing architecture and all existing work.



Work systematically, one phase at a time.



Do not sacrifice security or data integrity for development speed.



\*\*Continue from the actual implementation state, not from assumptions.\*\*

