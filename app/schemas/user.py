from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserBase(BaseModel):
    email: EmailStr
    full_name: str | None = None


class UserCreate(UserBase):
    password: str = Field(..., min_length=6, description="Password must be at least 6 characters")


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(
        ..., min_length=6, description="New password must be at least 6 characters"
    )


class UserOut(UserBase):
    id: int
    avatar_url: str | None = None
    is_active: bool = True
    is_verified: bool = False
    failed_login_attempts: int = 0
    must_reset_password: bool = False
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
