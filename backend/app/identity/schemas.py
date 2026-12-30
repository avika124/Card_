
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


class SSOStartRequest(BaseModel):
    email: str = Field(max_length=320)
    # SHA-256 (hex) of a random value the browser keeps to itself until the sign-in comes back.
    browser_key_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class SSOExchangeRequest(BaseModel):
    code: str = Field(max_length=200)
    browser_key: str = Field(min_length=16, max_length=200)


class SSOConnectionRequest(BaseModel):
    issuer: str = Field(max_length=500)
    client_id: str = Field(max_length=300)
    client_secret: str = Field(default="", max_length=2000)     # empty keeps the stored secret
    domains: list[str] = Field(max_length=20)
    default_role: str = "submitter"
    enabled: bool = True
    required: bool = False


class SSOTestRequest(BaseModel):
    issuer: str = Field(max_length=500)
