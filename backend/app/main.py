from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json, csv, io, secrets, os
from pathlib import Path
from fastapi import Depends, FastAPI, HTTPException, status, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .config import settings
from .database import Base, engine, get_db
from .models import Application, AuditEvent, Drive, User, StudentProfile, StudentDocument, CorrectionTicket, OnboardingInvite, SpocRoster
from .schemas import (
    ApplicationOut, AuthOut, DriveCreate, DriveOut, GoogleCredential, UserOut,
    StudentProfileUpdate, ProfileReview, DocumentReview, TicketCreate,
    TicketResolve, InvitationCreate, SpocAssignment, OfferAction
)
from .security import create_access_token, get_current_user, require_roles, verify_google_credential, role_for_email

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(title="PlaceMatrix API", version="1.0.0", description="Campus placement portal API with IIT Ropar Google authentication.", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"], allow_headers=["Authorization", "Content-Type"])


def _spoc_has_company(db: Session, user: User, company: str) -> bool:
    if user.role == "CCPC":
        return True
    return db.scalar(select(SpocRoster.id).where(
        SpocRoster.spoc_user_id == user.id,
        func.lower(SpocRoster.company) == company.strip().lower()
    )) is not None


def _ensure_drive_access(db: Session, user: User, drive: Drive) -> None:
    if user.role == "CCPC":
        return
    if user.role != "SPOC" or not _spoc_has_company(db, user, drive.company):
        raise HTTPException(status_code=403, detail="This company is not assigned to your SPOC account.")

@app.get("/health", tags=["System"])
def health():
    return {"status": "ok", "service": "placematrix-api"}

@app.post("/api/auth/google", response_model=AuthOut, tags=["Authentication"])
def google_login(body: GoogleCredential, db: Session = Depends(get_db)):
    identity = verify_google_credential(body.credential)
    user = db.scalar(select(User).where(User.email == identity["email"]))
    configured_role = role_for_email(identity["email"])
    if user is None:
        user = User(email=identity["email"], name=identity["name"], picture=identity["picture"], role=configured_role)
        db.add(user)
    else:
        user.name = identity["name"]
        user.picture = identity["picture"]
        # CCPC/VERIFIER roles come from server-side allowlists. SPOC role can also
        # be granted by CCPC through a roster assignment and must survive later logins.
        if configured_role in {"CCPC", "VERIFIER"}:
            user.role = configured_role
        elif db.scalar(select(SpocRoster.id).where(SpocRoster.spoc_user_id == user.id)) is not None:
            user.role = "SPOC"
        else:
            user.role = "STUDENT"
    db.commit(); db.refresh(user)
    return {"access_token": create_access_token(user), "user": user}

@app.get("/api/auth/me", response_model=UserOut, tags=["Authentication"])
def who_am_i(user: User = Depends(get_current_user)):
    return user

@app.get("/api/drives", response_model=list[DriveOut], tags=["Drives"])
def list_drives(status_filter: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = select(Drive)
    if user.role == "STUDENT":
        query = query.where(Drive.status == "OPEN")
    elif status_filter:
        if status_filter not in {"DRAFT", "OPEN", "FROZEN", "CLOSED"}:
            raise HTTPException(status_code=400, detail="Invalid drive status filter.")
        query = query.where(Drive.status == status_filter)
    if user.role == "SPOC":
        assigned = db.scalars(select(SpocRoster.company).where(SpocRoster.spoc_user_id == user.id)).all()
        if not assigned:
            return []
        query = query.where(func.lower(Drive.company).in_([c.lower() for c in assigned]))
    drives = db.scalars(query.order_by(Drive.created_at.desc())).all()
    return [{**{c.name: getattr(d, c.name) for c in d.__table__.columns}, "eligible_departments": [x for x in d.eligible_departments.split(",") if x]} for d in drives]

@app.post("/api/drives", response_model=DriveOut, status_code=status.HTTP_201_CREATED, tags=["Drives"])
def create_drive(body: DriveCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("CCPC", "SPOC"))):
    if user.role == "SPOC" and not _spoc_has_company(db, user, body.company):
        raise HTTPException(403, "Ask CCPC to assign this company to your SPOC account first.")
    drive = Drive(company=body.company.strip(), job_title=body.job_title.strip(), description=body.description,
        package_lpa=body.package_lpa, min_cgpa=body.min_cgpa, eligible_departments=",".join(body.eligible_departments),
        deadline=body.deadline, status=body.status, created_by_id=user.id)
    db.add(drive); db.flush()
    db.add(AuditEvent(actor_id=user.id, action="DRIVE_CREATED", entity_type="drive", entity_id=str(drive.id), details=json.dumps({"company": drive.company, "job_title": drive.job_title})))
    db.commit(); db.refresh(drive)
    return {**{c.name: getattr(drive, c.name) for c in drive.__table__.columns}, "eligible_departments": [x for x in drive.eligible_departments.split(",") if x]}

@app.patch("/api/drives/{drive_id}", response_model=DriveOut, tags=["Drives"])
def update_drive(drive_id: int, body: DriveCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("CCPC", "SPOC"))):
    drive = db.get(Drive, drive_id)
    if not drive: raise HTTPException(status_code=404, detail="Placement drive not found.")
    _ensure_drive_access(db, user, drive)
    if user.role == "SPOC" and not _spoc_has_company(db, user, body.company):
        raise HTTPException(403, "You cannot reassign this drive to an unassigned company.")
    for field in ("company", "job_title", "description", "package_lpa", "min_cgpa", "deadline", "status"):
        setattr(drive, field, getattr(body, field))
    drive.eligible_departments = ",".join(body.eligible_departments)
    db.add(AuditEvent(actor_id=user.id, action="DRIVE_UPDATED", entity_type="drive", entity_id=str(drive.id), details="Drive fields updated"))
    db.commit(); db.refresh(drive)
    return {**{c.name: getattr(drive, c.name) for c in drive.__table__.columns}, "eligible_departments": [x for x in drive.eligible_departments.split(",") if x]}

@app.post("/api/applications/{drive_id}", response_model=ApplicationOut, status_code=status.HTTP_201_CREATED, tags=["Applications"])
def apply_to_drive(drive_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles("STUDENT"))):
    drive = db.get(Drive, drive_id)
    if not drive or drive.status != "OPEN": raise HTTPException(status_code=404, detail="This placement drive is not open.")
    if datetime.now(timezone.utc).date().isoformat() > (drive.deadline or "9999-12-31")[:10]:
        raise HTTPException(status_code=400, detail="The application deadline has passed.")
    existing_offer = db.scalar(select(Application).where(
        Application.student_id == user.id, Application.status == "OFFERED"
    ))
    if existing_offer:
        raise HTTPException(status_code=409, detail="One-offer policy: you already have an offer and cannot apply to another drive.")
    existing = db.scalar(select(Application).where(Application.student_id == user.id, Application.drive_id == drive.id))
    if existing: raise HTTPException(status_code=409, detail="You have already applied to this drive.")
    application = Application(student_id=user.id, drive_id=drive.id)
    db.add(application); db.flush()
    db.add(AuditEvent(actor_id=user.id, action="APPLICATION_SUBMITTED", entity_type="application", entity_id=str(application.id), details=json.dumps({"drive_id": drive.id})))
    try: db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(status_code=409, detail="You have already applied to this drive.")
    db.refresh(application)
    return {"id": application.id, "student_id": application.student_id, "drive_id": application.drive_id, "status": application.status, "applied_at": application.applied_at.isoformat(), "company": drive.company, "job_title": drive.job_title}

@app.get("/api/applications/me", response_model=list[ApplicationOut], tags=["Applications"])
def my_applications(db: Session = Depends(get_db), user: User = Depends(require_roles("STUDENT"))):
    rows = db.scalars(select(Application).where(Application.student_id == user.id).order_by(Application.applied_at.desc())).all()
    return [{"id": a.id, "student_id": a.student_id, "drive_id": a.drive_id, "status": a.status, "applied_at": a.applied_at.isoformat(), "company": a.drive.company, "job_title": a.drive.job_title} for a in rows]

@app.get("/api/admin/users", response_model=list[UserOut], tags=["Administration"])
def list_users(db: Session = Depends(get_db), user: User = Depends(require_roles("CCPC", "VERIFIER"))):
    return db.scalars(select(User).order_by(User.name)).all()

@app.get("/api/admin/audit", tags=["Administration"])
def audit_log(db: Session = Depends(get_db), user: User = Depends(require_roles("CCPC", "VERIFIER"))):
    events = db.scalars(select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(200)).all()
    return [{"id": e.id, "actor_id": e.actor_id, "action": e.action, "entity_type": e.entity_type, "entity_id": e.entity_id, "details": e.details, "created_at": e.created_at.isoformat()} for e in events]


# --- Student profile, documents, verification, roster, tickets and analytics APIs ---
UPLOAD_DIR = Path(os.getenv("PLACEMATRIX_UPLOAD_DIR", "./uploads")).resolve()
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

def _audit(db: Session, actor: User, action: str, entity_type: str, entity_id: str, details: dict | str = ""):
    db.add(AuditEvent(actor_id=actor.id, action=action, entity_type=entity_type, entity_id=str(entity_id),
                      details=details if isinstance(details, str) else json.dumps(details, ensure_ascii=False)))

def _profile(db: Session, user: User, create: bool = True) -> StudentProfile | None:
    p = db.scalar(select(StudentProfile).where(StudentProfile.user_id == user.id))
    if p is None and create:
        p = StudentProfile(user_id=user.id)
        db.add(p); db.commit(); db.refresh(p)
    return p

def _profile_json(p: StudentProfile, user: User):
    return {"id": p.id, "user_id": user.id, "email": user.email, "name": user.name, "roll": p.roll,
            "degree": p.degree, "branch": p.branch, "grad_year": p.grad_year, "cgpa": p.cgpa,
            "sem_cgpa": json.loads(p.sem_cgpa or "[]"), "class10": p.class10, "class12": p.class12,
            "backlogs": p.backlogs, "phone": p.phone, "skills": json.loads(p.skills or "[]"),
            "verification": p.verification, "locked": p.locked, "revision_reason": p.revision_reason,
            "submitted_at": p.submitted_at.isoformat() if p.submitted_at else None,
            "verified_at": p.verified_at.isoformat() if p.verified_at else None}

@app.get("/api/student/profile", tags=["Student Profile"])
def get_student_profile(db: Session = Depends(get_db), user: User = Depends(require_roles("STUDENT"))):
    return _profile_json(_profile(db, user), user)

@app.patch("/api/student/profile", tags=["Student Profile"])
def update_student_profile(body: StudentProfileUpdate, db: Session = Depends(get_db), user: User = Depends(require_roles("STUDENT"))):
    p = _profile(db, user)
    if p.locked or p.verification == "PENDING": raise HTTPException(409, "Profile is locked during/after verification. Request a correction or unfreeze.")
    data = body.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(400, "Provide at least one profile field to update.")
    for key, value in data.items():
        if key == "sem_cgpa":
            p.sem_cgpa = json.dumps(value)
        elif key == "skills":
            p.skills = json.dumps(value)
        else:
            setattr(p, key, value)
    _audit(db, user, "STUDENT_PROFILE_UPDATED", "student_profile", p.id, sorted(data.keys()))
    db.commit(); db.refresh(p)
    return _profile_json(p, user)

@app.post("/api/student/profile/submit", tags=["Student Profile"])
def submit_student_profile(db: Session = Depends(get_db), user: User = Depends(require_roles("STUDENT"))):
    p = _profile(db, user)
    missing = [k for k in ("degree", "branch", "cgpa", "class10", "class12") if getattr(p, k) in (None, "")]
    if missing: raise HTTPException(400, {"message":"Complete required academic fields first", "missing":missing})
    p.verification = "PENDING"; p.submitted_at = datetime.now(timezone.utc)
    _audit(db, user, "PROFILE_SUBMITTED_FOR_VERIFICATION", "student_profile", p.id)
    db.commit(); return {"ok": True, "verification": p.verification}

@app.get("/api/student/documents", tags=["Document Vault"])
def list_my_documents(db: Session = Depends(get_db), user: User = Depends(require_roles("STUDENT"))):
    rows = db.scalars(select(StudentDocument).where(StudentDocument.student_user_id == user.id).order_by(StudentDocument.created_at.desc())).all()
    return [{"id":d.id,"type":d.doc_type,"filename":d.filename,"content_type":d.content_type,"status":d.status,"review_note":d.review_note,"created_at":d.created_at.isoformat(),"view_url":f"/api/documents/{d.id}/content"} for d in rows]

@app.post("/api/student/documents", status_code=201, tags=["Document Vault"])
def upload_document(doc_type: str = Form(...), file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_roles("STUDENT"))):
    if doc_type not in {"GRADE_CARD", "CLASS10", "CLASS12", "RESUME", "OTHER"}: raise HTTPException(400, "Unsupported document type")
    filename = Path(file.filename or "upload.bin").name
    ext = Path(filename).suffix.lower()
    if ext not in {".pdf", ".png", ".jpg", ".jpeg", ".doc", ".docx"}: raise HTTPException(415, "Allowed formats: PDF, PNG, JPG, DOC, DOCX")
    data = file.file.read(10 * 1024 * 1024 + 1)
    if not data or len(data) > 10 * 1024 * 1024: raise HTTPException(413, "File must be between 1 byte and 10 MB")
    existing = db.scalar(select(StudentDocument).where(StudentDocument.student_user_id == user.id, StudentDocument.doc_type == doc_type))
    safe_name = f"user{user.id}_{doc_type}_{secrets.token_hex(8)}{ext}"
    path = UPLOAD_DIR / safe_name; path.write_bytes(data)
    if existing:
        try: Path(existing.storage_path).unlink(missing_ok=True)
        except OSError: pass
        existing.filename = filename; existing.content_type = file.content_type or "application/octet-stream"; existing.storage_path = str(path); existing.status = "PENDING"; existing.review_note = ""; existing.reviewer_id = None
        d = existing
    else:
        d = StudentDocument(student_user_id=user.id, doc_type=doc_type, filename=filename, content_type=file.content_type or "application/octet-stream", storage_path=str(path))
        db.add(d)
    _audit(db, user, "DOCUMENT_UPLOADED", "document", doc_type, {"filename":filename})
    db.commit(); db.refresh(d)
    return {"id":d.id,"type":d.doc_type,"filename":d.filename,"status":d.status,"view_url":f"/api/documents/{d.id}/content"}

@app.get("/api/documents/{document_id}/content", tags=["Document Vault"])
def view_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from fastapi.responses import FileResponse
    d = db.get(StudentDocument, document_id)
    if not d: raise HTTPException(404, "Document not found")
    if user.role == "STUDENT" and d.student_user_id != user.id: raise HTTPException(403, "Not your document")
    path = Path(d.storage_path).resolve()
    if not path.is_relative_to(UPLOAD_DIR) or not path.is_file(): raise HTTPException(404, "Stored file not found")
    return FileResponse(path, media_type=d.content_type, filename=d.filename, content_disposition_type="inline")

@app.get("/api/admin/verification-queue", tags=["Verification"])
def verification_queue(db: Session = Depends(get_db), user: User = Depends(require_roles("CCPC", "VERIFIER"))):
    rows = db.scalars(select(StudentProfile).where(StudentProfile.verification.in_(["PENDING", "REVISION", "REJECTED"])).order_by(StudentProfile.submitted_at)).all()
    out=[]
    for p in rows:
        u=db.get(User,p.user_id); out.append(_profile_json(p,u))
    return out

@app.post("/api/admin/students/{student_user_id}/verification", tags=["Verification"])
def review_profile(student_user_id: int, body: ProfileReview, db: Session = Depends(get_db), user: User = Depends(require_roles("CCPC", "VERIFIER"))):
    p=db.scalar(select(StudentProfile).where(StudentProfile.user_id==student_user_id))
    if not p: raise HTTPException(404,"Student profile not found")
    action = body.action
    note = body.note
    if action not in {"APPROVE","REJECT","REVISION"}: raise HTTPException(400,"action must be APPROVE, REJECT or REVISION")
    p.verification={"APPROVE":"VERIFIED","REJECT":"REJECTED","REVISION":"REVISION"}[action]
    p.locked=action=="APPROVE"; p.revision_reason=note; p.verified_by_id=user.id if action=="APPROVE" else None; p.verified_at=datetime.now(timezone.utc) if action=="APPROVE" else None
    _audit(db,user,"PROFILE_"+action,"student_profile",p.id,{"note":note}); db.commit()
    return {"ok":True,"verification":p.verification,"locked":p.locked}

@app.get("/api/admin/documents", tags=["Verification"])
def admin_documents(status_filter: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_roles("CCPC", "VERIFIER"))):
    q=select(StudentDocument)
    if status_filter: q=q.where(StudentDocument.status==status_filter.upper())
    rows=db.scalars(q.order_by(StudentDocument.created_at.desc())).all()
    return [{"id":d.id,"student_user_id":d.student_user_id,"type":d.doc_type,"filename":d.filename,"status":d.status,"review_note":d.review_note,"created_at":d.created_at.isoformat()} for d in rows]

@app.post("/api/admin/documents/{document_id}/review", tags=["Verification"])
def review_document(document_id:int, body:DocumentReview, db:Session=Depends(get_db), user:User=Depends(require_roles("CCPC","VERIFIER"))):
    d=db.get(StudentDocument,document_id)
    if not d: raise HTTPException(404,"Document not found")
    action = body.action
    d.status={"APPROVE":"VERIFIED","REJECT":"REJECTED","REVISION":"REVISION"}[action]
    d.review_note = body.note
    d.reviewer_id=user.id
    _audit(db,user,"DOCUMENT_"+action,"document",d.id,{"note":d.review_note}); db.commit()
    return {"ok":True,"status":d.status}

@app.post("/api/student/tickets", status_code=201, tags=["Correction Tickets"])
def create_ticket(body:TicketCreate, db:Session=Depends(get_db), user:User=Depends(require_roles("STUDENT"))):
    p=_profile(db,user)
    if body.type == "CORRECTION" and not p.locked:
        raise HTTPException(409, "Correction tickets are only available for locked profiles.")
    if body.type == "UNFREEZE" and not p.locked:
        raise HTTPException(409, "This profile is not locked.")
    if db.scalar(select(CorrectionTicket).where(CorrectionTicket.student_user_id==user.id,CorrectionTicket.status=="OPEN")):
        raise HTTPException(409, "You already have an open ticket.")
    t=CorrectionTicket(student_user_id=user.id,ticket_type=body.type,field=body.field,current_value=body.current_value,requested_value=body.requested_value,justification=body.justification.strip())
    db.add(t); _audit(db,user,"TICKET_CREATED","ticket", "pending", {"type":t.ticket_type}); db.commit(); db.refresh(t)
    return {"id":t.id,"status":t.status,"type":t.ticket_type}

@app.get("/api/student/tickets", tags=["Correction Tickets"])
def my_tickets(db:Session=Depends(get_db), user:User=Depends(require_roles("STUDENT"))):
    rows=db.scalars(select(CorrectionTicket).where(CorrectionTicket.student_user_id==user.id).order_by(CorrectionTicket.created_at.desc())).all()
    return [{"id":t.id,"type":t.ticket_type,"field":t.field,"current_value":t.current_value,"requested_value":t.requested_value,"justification":t.justification,"status":t.status,"resolution":t.resolution,"created_at":t.created_at.isoformat()} for t in rows]

@app.get("/api/admin/tickets", tags=["Correction Tickets"])
def admin_tickets(db:Session=Depends(get_db), user:User=Depends(require_roles("CCPC"))):
    rows=db.scalars(select(CorrectionTicket).order_by(CorrectionTicket.created_at.desc())).all()
    return [{"id":t.id,"student_user_id":t.student_user_id,"type":t.ticket_type,"field":t.field,"requested_value":t.requested_value,"justification":t.justification,"status":t.status,"created_at":t.created_at.isoformat()} for t in rows]

@app.post("/api/admin/tickets/{ticket_id}/resolve", tags=["Correction Tickets"])
def resolve_ticket(ticket_id:int, body:TicketResolve, db:Session=Depends(get_db), user:User=Depends(require_roles("CCPC"))):
    t=db.get(CorrectionTicket,ticket_id)
    if not t: raise HTTPException(404,"Ticket not found")
    action = body.action
    t.status = "RESOLVED" if action in {"RESOLVE", "APPROVE"} else "REJECTED"
    t.resolution = body.resolution
    t.resolved_by_id = user.id
    t.resolved_at = datetime.now(timezone.utc)
    p=db.scalar(select(StudentProfile).where(StudentProfile.user_id==t.student_user_id))
    if p and t.status=="RESOLVED": p.locked=False; p.verification="REVISION"
    _audit(db,user,"TICKET_"+t.status,"ticket",t.id,{"resolution":t.resolution}); db.commit(); return {"ok":True,"status":t.status}

@app.post("/api/admin/invitations", status_code=201, tags=["Onboarding"])
def create_invitation(body:InvitationCreate, db:Session=Depends(get_db), user:User=Depends(require_roles("CCPC"))):
    email = body.email.strip().lower()
    if not email.endswith("@iitrpr.ac.in"):
        raise HTTPException(400, "Only @iitrpr.ac.in addresses are allowed.")
    invite=OnboardingInvite(email=email,roll=body.roll.strip(),invited_by_id=user.id,token=secrets.token_urlsafe(32))
    db.add(invite); _audit(db,user,"ONBOARDING_INVITE_CREATED","invitation",email); db.commit(); db.refresh(invite)
    return {"id":invite.id,"email":invite.email,"roll":invite.roll,"token":invite.token,"status":invite.status}

@app.get("/api/admin/invitations", tags=["Onboarding"])
def list_invitations(db:Session=Depends(get_db), user:User=Depends(require_roles("CCPC"))):
    rows=db.scalars(select(OnboardingInvite).order_by(OnboardingInvite.created_at.desc())).all()
    return [{"id":i.id,"email":i.email,"roll":i.roll,"status":i.status,"created_at":i.created_at.isoformat()} for i in rows]

@app.post("/api/admin/spoc-roster", status_code=201, tags=["SPOC Roster"])
def assign_spoc(body:SpocAssignment, db:Session=Depends(get_db), user:User=Depends(require_roles("CCPC"))):
    company = body.company.strip()
    email = body.email.strip().lower()
    spoc=db.scalar(select(User).where(User.email==email))
    if not spoc: raise HTTPException(404,"SPOC must sign in once before assignment")
    spoc.role="SPOC"; row=SpocRoster(company=company,spoc_user_id=spoc.id,created_by_id=user.id); db.add(row); _audit(db,user,"SPOC_ASSIGNED","spoc_roster",company,{"email":email}); db.commit(); db.refresh(row)
    return {"id":row.id,"company":row.company,"email":spoc.email}

@app.get("/api/admin/spoc-roster", tags=["SPOC Roster"])
def list_spoc_roster(db:Session=Depends(get_db), user:User=Depends(require_roles("CCPC"))):
    rows=db.scalars(select(SpocRoster).order_by(SpocRoster.company)).all()
    return [{"id":r.id,"company":r.company,"spoc_user_id":r.spoc_user_id,"email":db.get(User,r.spoc_user_id).email} for r in rows]

@app.post("/api/admin/bulk-shortlist", tags=["Bulk Shortlist"])
def bulk_shortlist(file:UploadFile=File(...), drive_id:int=Form(...), db:Session=Depends(get_db), user:User=Depends(require_roles("CCPC","SPOC"))):
    drive=db.get(Drive,drive_id)
    if not drive: raise HTTPException(404,"Drive not found")
    _ensure_drive_access(db, user, drive)
    raw=file.file.read(5*1024*1024+1)
    if len(raw)>5*1024*1024: raise HTTPException(413,"File too large")
    try: rows=list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    except Exception: raise HTTPException(400,"Could not parse CSV; use UTF-8 CSV with headers email/status")
    if not rows or not ({"email","status"}&set((rows[0] or {}).keys())): raise HTTPException(400,"CSV must include email and/or status headers")
    updated=[]; missing=[]
    for row in rows:
        email=str(row.get("email","")).strip().lower(); outcome=str(row.get("status", "SHORTLISTED")).strip().upper()
        if not email: continue
        student=db.scalar(select(User).where(User.email==email))
        if not student: missing.append(email); continue
        app_row=db.scalar(select(Application).where(Application.student_id==student.id,Application.drive_id==drive_id))
        if not app_row: app_row=Application(student_id=student.id,drive_id=drive_id,status=outcome); db.add(app_row)
        else: app_row.status=outcome
        updated.append(email)
    _audit(db,user,"BULK_SHORTLIST_IMPORTED","drive",drive_id,{"updated":len(updated),"missing":len(missing)})
    db.commit(); return {"updated":updated,"unknown_emails":missing,"count":len(updated)}

@app.post("/api/admin/applications/{application_id}/offer", tags=["Placement Policy"])
def mark_offer(application_id:int, body:OfferAction, db:Session=Depends(get_db), user:User=Depends(require_roles("CCPC","SPOC"))):
    a=db.get(Application,application_id)
    if not a: raise HTTPException(404,"Application not found")
    _ensure_drive_access(db, user, a.drive)
    if body.action == "OFFER":
        existing=db.scalar(select(Application).where(Application.student_id==a.student_id,Application.status=="OFFERED",Application.id!=a.id))
        if existing:
            raise HTTPException(409, "One-offer policy: this student already has an offer.")
        a.status = "OFFERED"
    else:
        a.status = "WITHDRAWN" if body.action == "WITHDRAW" else body.status
    _audit(db,user,"APPLICATION_STATUS_UPDATED","application",a.id,{"status":a.status}); db.commit(); return {"ok":True,"status":a.status}

@app.get("/api/admin/analytics", tags=["Analytics"])
def analytics(db:Session=Depends(get_db), user:User=Depends(require_roles("CCPC","VERIFIER"))):
    return {"users":db.scalar(select(func.count(User.id))) or 0,"students":db.scalar(select(func.count(User.id)).where(User.role=="STUDENT")) or 0,
            "drives":db.scalar(select(func.count(Drive.id))) or 0,"open_drives":db.scalar(select(func.count(Drive.id)).where(Drive.status=="OPEN")) or 0,
            "applications":db.scalar(select(func.count(Application.id))) or 0,"offers":db.scalar(select(func.count(Application.id)).where(Application.status=="OFFERED")) or 0,
            "pending_profiles":db.scalar(select(func.count(StudentProfile.id)).where(StudentProfile.verification=="PENDING")) or 0,
            "pending_documents":db.scalar(select(func.count(StudentDocument.id)).where(StudentDocument.status=="PENDING")) or 0,
            "open_tickets":db.scalar(select(func.count(CorrectionTicket.id)).where(CorrectionTicket.status=="OPEN")) or 0}
