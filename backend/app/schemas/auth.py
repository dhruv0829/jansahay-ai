from typing import Literal, Optional
from pydantic import BaseModel, Field


class Token(BaseModel):
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    user: "UserOut"


class TokenPayload(BaseModel):
    sub: Optional[str] = None
    exp: Optional[int] = None
    role: Optional[str] = None


class UserLogin(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class UserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=12, max_length=128)
    full_name: str = Field(min_length=1, max_length=255)
    phone_number: Optional[str] = Field(default=None, max_length=20)


class OTPSendRequest(BaseModel):
    phone_number: str = Field(min_length=10, max_length=20)
    purpose: Literal["register", "login", "reset_password", "verify_phone"] = "login"


class OTPVerifyRequest(BaseModel):
    phone_number: str = Field(min_length=10, max_length=20)
    otp_code: str = Field(min_length=4, max_length=10)
    purpose: Literal["register", "login", "reset_password", "verify_phone"] = "verify_phone"


class MobileRegisterRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=255)
    phone_number: str = Field(min_length=10, max_length=20)
    otp_code: str = Field(min_length=4, max_length=10)
    email: Optional[str] = Field(default=None, max_length=255)
    password: Optional[str] = Field(default=None, min_length=12, max_length=128)


class OTPLoginRequest(BaseModel):
    phone_number: str = Field(min_length=10, max_length=20)
    otp_code: str = Field(min_length=4, max_length=10)


class PasswordResetRequest(BaseModel):
    phone_number: str = Field(min_length=10, max_length=20)


class PasswordResetConfirmRequest(BaseModel):
    phone_number: str = Field(min_length=10, max_length=20)
    otp_code: str = Field(min_length=4, max_length=10)
    new_password: str = Field(min_length=12, max_length=128)


class RefreshTokenRequest(BaseModel):
    refresh_token: Optional[str] = None


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    phone_number: Optional[str] = None
    is_phone_verified: bool = False
    role: str = "citizen"
    is_active: bool
    is_admin: bool
    has_profile: bool = False

    class Config:
        from_attributes = True


Token.model_rebuild()
