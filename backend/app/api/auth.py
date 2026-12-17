import secrets
from typing import Optional
from fastapi import APIRouter, Body, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database.session import get_db
from app.models.models import AuditLog, User
from app.schemas.auth import (
    MobileRegisterRequest,
    OTPLoginRequest,
    OTPSendRequest,
    OTPVerifyRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RefreshTokenRequest,
    Token,
    UserCreate,
    UserLogin,
    UserOut,
)
from app.services.auth_service import (
    OTP_EXPIRY_MINUTES,
    OTP_RESEND_COOLDOWN_SECONDS,
    check_rate_limit,
    clear_rate_limit,
    clear_session_cookie,
    create_access_token,
    create_and_store_otp,
    create_refresh_token_record,
    get_current_user,
    get_optional_current_user,
    hash_password,
    normalize_phone_number,
    password_needs_rehash,
    revoke_all_user_refresh_tokens,
    revoke_refresh_token,
    rotate_refresh_token,
    set_refresh_cookie,
    set_session_cookie,
    verify_and_consume_otp,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _build_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone_number=user.phone_number,
        is_phone_verified=bool(user.is_phone_verified),
        role=user.effective_role,
        is_active=user.is_active,
        is_admin=user.is_admin,
        has_profile=user.profile is not None,
    )


def _issue_session_tokens(response: Response, db: Session, user: User) -> Token:
    access_token = create_access_token(subject=str(user.id), role=user.effective_role)
    refresh_token = create_refresh_token_record(db, user.id)
    set_session_cookie(response, access_token)
    set_refresh_cookie(response, refresh_token)
    is_prod = settings.APP_ENV == "production"
    return Token(
        access_token="" if is_prod else access_token,
        refresh_token=None if is_prod else refresh_token,
        user=_build_user_out(user),
    )


@router.post("/register", response_model=Token)
def register(user_in: UserCreate, response: Response, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == user_in.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists.",
        )

    normalized_phone = None
    if user_in.phone_number:
        normalized_phone = normalize_phone_number(user_in.phone_number)
        if db.query(User).filter(User.phone_number == normalized_phone).first():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="An account with this mobile number already exists.",
            )

    new_user = User(
        email=user_in.email,
        hashed_password=hash_password(user_in.password),
        full_name=user_in.full_name,
        phone_number=normalized_phone,
        is_phone_verified=False,
        role="citizen",
        is_active=True,
        is_admin=False,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return _issue_session_tokens(response, db, new_user)


@router.post("/login", response_model=Token)
def login(credentials: UserLogin, request: Request, response: Response, db: Session = Depends(get_db)):
    rate_key = f"login:{_client_ip(request)}:{credentials.email.lower()}"
    check_rate_limit(rate_key, max_attempts=5, window_seconds=60)

    user = db.query(User).filter(User.email == credentials.email).first()
    if not user or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account is inactive.",
        )

    clear_rate_limit(rate_key)
    if password_needs_rehash(user.hashed_password):
        user.hashed_password = hash_password(credentials.password)
        db.commit()

    return _issue_session_tokens(response, db, user)


@router.post("/otp/send")
def send_otp(req: OTPSendRequest, request: Request, db: Session = Depends(get_db)):
    phone = normalize_phone_number(req.phone_number)
    check_rate_limit(f"otp_send:{_client_ip(request)}", max_attempts=8, window_seconds=60)

    if req.purpose == "register":
        if db.query(User).filter(User.phone_number == phone).first():
            raise HTTPException(status_code=400, detail="An account with this mobile number already exists.")
    elif req.purpose in ("login", "reset_password"):
        user = db.query(User).filter(User.phone_number == phone).first()
        if not user or not user.is_active:
            raise HTTPException(status_code=404, detail="No active account found for this mobile number.")

    _, otp_code = create_and_store_otp(db, phone, req.purpose)
    db.add(AuditLog(
        action="OTP_REQUESTED",
        entity_type="OTPVerification",
        details=f'{{"purpose": "{req.purpose}", "phone_suffix": "{phone[-4:]}"}}',
    ))
    db.commit()

    payload = {
        "status": "sent",
        "phone_number": phone,
        "purpose": req.purpose,
        "expires_in_seconds": OTP_EXPIRY_MINUTES * 60,
        "resend_cooldown_seconds": OTP_RESEND_COOLDOWN_SECONDS,
        "message": f"OTP generated for {phone}. Valid for {OTP_EXPIRY_MINUTES} minutes.",
    }
    if settings.APP_ENV != "production":
        payload["dev_otp_preview"] = otp_code
    return payload


@router.post("/otp/verify")
def verify_otp(
    req: OTPVerifyRequest,
    request: Request,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    phone = normalize_phone_number(req.phone_number)
    check_rate_limit(f"otp_verify:{_client_ip(request)}:{phone}", max_attempts=8, window_seconds=60)

    verify_and_consume_otp(db, phone, req.purpose, req.otp_code)

    if current_user:
        existing_other = db.query(User).filter(User.phone_number == phone, User.id != current_user.id).first()
        if existing_other:
            raise HTTPException(status_code=400, detail="This mobile number is already linked to another account.")
        current_user.phone_number = phone
        current_user.is_phone_verified = True
        db.commit()
    else:
        user = db.query(User).filter(User.phone_number == phone).first()
        if user and not user.is_phone_verified:
            user.is_phone_verified = True
            db.commit()

    return {"status": "verified", "phone_number": phone, "is_phone_verified": True}


@router.post("/register-mobile", response_model=Token)
def register_mobile(req: MobileRegisterRequest, response: Response, db: Session = Depends(get_db)):
    phone = normalize_phone_number(req.phone_number)
    if db.query(User).filter(User.phone_number == phone).first():
        raise HTTPException(status_code=400, detail="An account with this mobile number already exists.")

    verify_and_consume_otp(db, phone, "register", req.otp_code)

    email = req.email.strip() if req.email and req.email.strip() else f"mobile_{phone.lstrip('+')}@jansahay.local"
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="An account with this email address already exists.")

    raw_password = req.password or secrets.token_urlsafe(24)
    new_user = User(
        email=email,
        hashed_password=hash_password(raw_password),
        full_name=req.full_name.strip(),
        phone_number=phone,
        is_phone_verified=True,
        role="citizen",
        is_active=True,
        is_admin=False,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return _issue_session_tokens(response, db, new_user)


@router.post("/login-otp", response_model=Token)
def login_with_otp(req: OTPLoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    phone = normalize_phone_number(req.phone_number)
    rate_key = f"login_otp:{_client_ip(request)}:{phone}"
    check_rate_limit(rate_key, max_attempts=5, window_seconds=60)

    user = db.query(User).filter(User.phone_number == phone).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid mobile number or inactive account.")

    verify_and_consume_otp(db, phone, "login", req.otp_code)
    clear_rate_limit(rate_key)
    if not user.is_phone_verified:
        user.is_phone_verified = True
        db.commit()

    return _issue_session_tokens(response, db, user)


@router.post("/password-reset/request")
def request_password_reset(req: PasswordResetRequest, request: Request, db: Session = Depends(get_db)):
    phone = normalize_phone_number(req.phone_number)
    check_rate_limit(f"pw_reset:{_client_ip(request)}:{phone}", max_attempts=5, window_seconds=60)

    user = db.query(User).filter(User.phone_number == phone, User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=404, detail="No active account found for this mobile number.")

    _, otp_code = create_and_store_otp(db, phone, "reset_password")
    payload = {
        "status": "sent",
        "phone_number": phone,
        "expires_in_seconds": OTP_EXPIRY_MINUTES * 60,
        "message": "Password reset OTP generated.",
    }
    if settings.APP_ENV != "production":
        payload["dev_otp_preview"] = otp_code
    return payload


@router.post("/password-reset/confirm")
def confirm_password_reset(req: PasswordResetConfirmRequest, db: Session = Depends(get_db)):
    phone = normalize_phone_number(req.phone_number)
    user = db.query(User).filter(User.phone_number == phone, User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=404, detail="No active account found for this mobile number.")

    verify_and_consume_otp(db, phone, "reset_password", req.otp_code)
    user.hashed_password = hash_password(req.new_password)
    db.commit()
    revoke_all_user_refresh_tokens(db, user.id)
    return {"status": "password_updated", "message": "Password updated successfully. Please sign in again."}


@router.post("/refresh", response_model=Token)
def refresh_access_token(
    response: Response,
    req: Optional[RefreshTokenRequest] = Body(default=None),
    refresh_cookie: Optional[str] = Cookie(default=None, alias="jansahay_refresh"),
    db: Session = Depends(get_db),
):
    raw_refresh = (req.refresh_token if req else None) or refresh_cookie
    if not raw_refresh:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token is missing.")

    user, new_refresh = rotate_refresh_token(db, raw_refresh)
    access_token = create_access_token(subject=str(user.id), role=user.effective_role)
    set_session_cookie(response, access_token)
    set_refresh_cookie(response, new_refresh)
    is_prod = settings.APP_ENV == "production"
    return Token(
        access_token="" if is_prod else access_token,
        refresh_token=None if is_prod else new_refresh,
        user=_build_user_out(user),
    )


@router.post("/logout")
def logout(
    response: Response,
    req: Optional[RefreshTokenRequest] = Body(default=None),
    refresh_cookie: Optional[str] = Cookie(default=None, alias="jansahay_refresh"),
    db: Session = Depends(get_db),
):
    raw_refresh = (req.refresh_token if req else None) or refresh_cookie
    revoke_refresh_token(db, raw_refresh)
    clear_session_cookie(response)
    return {"status": "signed_out"}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return _build_user_out(current_user)
