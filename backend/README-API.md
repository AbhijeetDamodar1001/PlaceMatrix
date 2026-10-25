# PlaceMatrix API reference

Base URL: `http://127.0.0.1:8000`
Interactive OpenAPI/Swagger: `/docs`
Health check: `GET /health`

Authenticate with Google at `POST /api/auth/google` using `{ "credential": "<Google Identity credential>" }`. The response contains `access_token`. In Swagger, click **Authorize** and paste the access token into the Bearer field (if Swagger does not add the prefix automatically, use `Bearer <access_token>`). The frontend API helper adds `Authorization: Bearer ...` automatically from the saved session.

## Roles

- `STUDENT`: own profile, documents, tickets and applications.
- `VERIFIER`: verification queue, profile/document review, audit and analytics.
- `SPOC`: assigned companies only; drives, bulk shortlist and offer updates.
- `CCPC`: full administration and company/SPOC assignments.

Configure `CCPC_EMAILS`, `VERIFIER_EMAILS`, and `SPOC_EMAILS` in `.env`. CCPC can assign a SPOC to a company through `/api/admin/spoc-roster`. The SPOC should sign in once before assignment so their user record exists.

## Feature endpoints

- Student profile: `GET/PATCH /api/student/profile`, `POST /api/student/profile/submit`
- Student documents: `GET/POST /api/student/documents`, `GET /api/documents/{id}/content`
- Verification: `GET /api/admin/verification-queue`, `POST /api/admin/students/{user_id}/verification`
- Document review: `GET /api/admin/documents`, `POST /api/admin/documents/{id}/review`
- Correction/unfreeze tickets: `POST/GET /api/student/tickets`, `GET /api/admin/tickets`, `POST /api/admin/tickets/{id}/resolve`
- Onboarding invitations: `POST/GET /api/admin/invitations`
- SPOC/company assignments: `POST/GET /api/admin/spoc-roster`
- Bulk shortlist CSV: `POST /api/admin/bulk-shortlist` (multipart fields `file` and `drive_id`; CSV should contain `email` and optionally `status`)
- One-offer policy: `POST /api/admin/applications/{application_id}/offer`; once an application is `OFFERED`, that student cannot apply to another drive.
- Analytics: `GET /api/admin/analytics`
- Audit trail: `GET /api/admin/audit`
- Existing drives/applications: see `/docs`

## Profile PATCH JSON example

Only fields included in the request are updated. All fields are optional, but unknown fields are rejected.

```json
{
  "degree": "B.Tech",
  "branch": "Computer Science and Engineering",
  "grad_year": 2026,
  "cgpa": 8.7,
  "class10": 91.2,
  "class12": 88.5,
  "backlogs": 0,
  "phone": "9999999999",
  "sem_cgpa": [8.2, 8.4, 8.6],
  "skills": ["Python", "FastAPI", "SQL"]
}
```

`401` means the request has no valid access token or the session expired; sign in again and re-authorize Swagger. `403` means the authenticated role lacks permission. `409` indicates a workflow/policy conflict. `422` indicates request-body validation failure.

## Current integration status

The API endpoints and frontend API helper exist. Existing UI screens still include a localStorage demo repository; every screen must be migrated and tested individually before describing the whole UI as end-to-end integrated.
