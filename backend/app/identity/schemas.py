
from pydantic import BaseModel, Field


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
