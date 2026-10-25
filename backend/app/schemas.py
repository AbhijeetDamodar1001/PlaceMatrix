from pydantic import BaseModel, ConfigDict, Field
from typing import Literal


class GoogleCredential(BaseModel):
    credential: str = Field(min_length=20)


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    picture: str | None = None
    role: str
    model_config = ConfigDict(from_attributes=True)


class AuthOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class DriveCreate(BaseModel):
    company: str = Field(min_length=1, max_length=160)
    job_title: str = Field(min_length=1, max_length=200)
    description: str = ""
    package_lpa: float | None = Field(default=None, ge=0)
    min_cgpa: float = Field(default=0, ge=0, le=10)
    eligible_departments: list[str] = Field(default_factory=list)
    deadline: str | None = None
    status: Literal["DRAFT", "OPEN", "FROZEN", "CLOSED"] = "DRAFT"


class DriveOut(BaseModel):
    id: int
    company: str
    job_title: str
    description: str
    package_lpa: float | None
    min_cgpa: float
    eligible_departments: list[str]
    deadline: str | None
    status: str
    created_by_id: int


class ApplicationOut(BaseModel):
    id: int
    student_id: int
    drive_id: int
    status: str
    applied_at: str
    company: str
    job_title: str


class StudentProfileUpdate(BaseModel):
    # All fields are optional because PATCH changes only the supplied fields.
    roll: str | None = Field(default=None, max_length=80)
    degree: str | None = Field(default=None, max_length=120)
    branch: str | None = Field(default=None, max_length=120)
    grad_year: int | None = Field(default=None, ge=2000, le=2100)
    cgpa: float | None = Field(default=None, ge=0, le=10)
    sem_cgpa: list[float] | None = Field(default=None, max_length=20)
    class10: float | None = Field(default=None, ge=0, le=100)
    class12: float | None = Field(default=None, ge=0, le=100)
    backlogs: int | None = Field(default=None, ge=0, le=100)
    phone: str | None = Field(default=None, max_length=40)
    skills: list[str] | None = Field(default=None, max_length=100)

    model_config = ConfigDict(extra="forbid")


class ProfileReview(BaseModel):
    action: Literal["APPROVE", "REJECT", "REVISION"]
    note: str = Field(default="", max_length=2000)


class DocumentReview(BaseModel):
    action: Literal["APPROVE", "REJECT", "REVISION"]
    note: str = Field(default="", max_length=2000)


class TicketCreate(BaseModel):
    type: Literal["CORRECTION", "UNFREEZE"] = "CORRECTION"
    field: str = Field(default="", max_length=80)
    current_value: str = Field(default="", max_length=4000)
    requested_value: str = Field(default="", max_length=4000)
    justification: str = Field(min_length=20, max_length=4000)


class TicketResolve(BaseModel):
    action: Literal["RESOLVE", "APPROVE", "REJECT"] = "RESOLVE"
    resolution: str = Field(default="", max_length=4000)


class InvitationCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    roll: str = Field(default="", max_length=80)


class SpocAssignment(BaseModel):
    company: str = Field(min_length=1, max_length=160)
    email: str = Field(min_length=3, max_length=320)


class OfferAction(BaseModel):
    action: Literal["OFFER", "WITHDRAW", "REJECT"] = "OFFER"
    status: Literal["REJECTED", "WITHDRAWN"] = "REJECTED"


class DriveStatusUpdate(BaseModel):
    status: Literal["DRAFT", "OPEN", "FROZEN", "CLOSED"]
