# PlaceMatrix — Campus Placement Management

This project contains the React/Vite interface and FastAPI backend for PlaceMatrix.

## Roles and authority

- **STUDENT** — own profile, academic details, documents, applications and correction/unfreeze tickets.
- **VERIFIER** — student profile verification queue and document review; can read user/audit/analytics endpoints.
- **SPOC** — placement drives, shortlist imports and offer status only for companies assigned by CCPC.
- **CCPC (administrator)** — full administration: verification oversight, invitations, SPOC/company assignment, tickets, drives, analytics and audit history.

Roles are assigned on the server. Do not add role switching to the frontend. Set CCPC and verifier email allowlists in `backend/.env`. A SPOC must sign in once, then CCPC can assign the company from the API; the assignment persists on subsequent sign-ins.

## Setup (Windows PowerShell)

### 1. Backend

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` and set your real Google OAuth Client ID, a random JWT secret, and role email allowlists. Keep `.env` private and do not upload it publicly.

Generate a JWT secret in another terminal with:

```powershell
py -c "import secrets; print(secrets.token_hex(32))"
```

Paste the output into `JWT_SECRET` in `backend/.env`.

Start the API:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` and `http://127.0.0.1:8000/health`.

### 2. Frontend

Open a second PowerShell terminal at the project root:

```powershell
Copy-Item .env.example .env
npm install
npm run dev
```

Edit root `.env` and set `VITE_GOOGLE_CLIENT_ID` to the same Google OAuth web client ID. In Google Cloud Console, add `http://localhost:5173` and `http://127.0.0.1:5173` to Authorized JavaScript origins. Restart Vite after changing `.env`.

## Important integration note

The existing UI was originally built around a localStorage mock repository. The backend routes and `src/api/client.js` are available, but not every existing screen has been migrated from mock storage to backend APIs yet. Do not treat UI changes as server-persisted until that screen calls `api` from `src/api/client.js` and is verified end-to-end. Use Swagger for direct API verification in the meantime.

## Data and security notes

- Existing SQLite databases are not included in this source package. The API creates tables on startup; back up your own `placematrix.db` before running migrations or changing models.
- Uploaded documents are stored under `backend/uploads` by default. Restrict filesystem access and configure persistent/private storage before production.
- Keep `.env`, database files, uploads and access tokens private.
- This is a local development build, not a production security review. Before deployment, configure HTTPS, production secret management, backups, retention policy, malware scanning for uploads and institutional approval.
