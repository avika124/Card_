from pydantic import BaseModel, Field
from typing import Literal


class LoginRequest(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)


class CreateUserRequest(BaseModel):
    email: str = Field(max_length=320)
    name: str = Field(max_length=200)
    role: str  # submitter | compliance | legal | admin
    department: str = Field(default="", max_length=200)
    password: str = Field(max_length=1024)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(max_length=1024)
    new_password: str = Field(max_length=1024)


class ResetPasswordRequest(BaseModel):
    password: str = Field(max_length=1024)


class SetActiveRequest(BaseModel):
    active: bool


class ReviewDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected", "escalated", "in_review"]
    notes: str = Field(default="", max_length=5000)


class KBIngestUrlRequest(BaseModel):
    url: str = Field(max_length=2000)
    source: str = Field(min_length=1, max_length=200)
    regulation: str = "general"
    doc_type: str = "regulation"


class KBLoadPresetRequest(BaseModel):
    name: str


class RegWatchRequest(BaseModel):
    url: str = Field(max_length=2000)
    name: str = Field(min_length=1, max_length=200)
    regulation: str = "general"


class MemoryTextRequest(BaseModel):
    text: str
    source: str
    doc_type: str = "marketing"
    product: str = "general"
    date: str = ""
    version: str = ""
