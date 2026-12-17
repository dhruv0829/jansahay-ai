import base64
import datetime
import hashlib
import hmac
import json
import re
import secrets
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Optional

from fastapi import Cookie, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.database.session import get_db
from app.models.models import OTPVerification, RefreshToken, User

security = HTTPBearer(auto_error=False)

PASSWORD_HASH_ITERATIONS = 600_000
VALID_ROLES = ("citizen", "scheme_manager", "admin")
OTP_EXPIRY_MINUTES = 5
OTP_RESEND_COOLDOWN_SECONDS = 60
OTP_MAX_ATTEMPTS = 5
REFRESH_TOKEN_EXPIRE_DAYS = 14

_rate_limit_buckets: dict[str, deque] = defaultdict(deque)
_rate_limit_lock = Lock()


def check_rate_limit(bucket_key: str, max_attempts: int = 5, window_seconds: int = 60) -> None:
    """In-memory sliding-window rate limiter for auth & OTP endpoints."""
    now = time.time()
    cutoff = now - window_seconds
    with _rate_limit_lock:
        dq = _rate_limit_buckets[bucket_key]
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= max_attempts:
            retry_after = max(1, int(dq[0] + window_seconds - now))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many requests. Please try again in {retry_after} seconds.",
                headers={"Retry-After": str(retry_after)},
            )
        dq.append(now)


def clear_rate_limit(bucket_key: str) -> None:
    with _rate_limit_lock:
        _rate_limit_buckets.pop(bucket_key, None)


def normalize_phone_number(raw_phone: str) -> str:
    """Normalize Indian mobile numbers to +91XXXXXXXXXX format."""
    digits = re.sub(r"\D", "", raw_phone or "")
    if len(digits) == 10 and digits[0] in "6789":
        return f"+91{digits}"
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return f"+{digits}"
    if len(digits) == 11 and digits.startswith("0") and digits[1] in "6789":
        return f"+91{digits[1:]}"
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail="Please enter a valid 10-digit Indian mobile number.",
    )


def generate_otp_code() -> str:
    return f"{secrets.randbelow(900000) + 100000}"


def hash_otp(phone_number: str, purpose: str, otp_code: str) -> str:
    salt = secrets.token_hex(8)
    digest = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        f"{salt}:{phone_number}:{purpose}:{otp_code}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{salt}${digest}"


def verify_otp_hash(phone_number: str, purpose: str, otp_code: str, stored_hash: str) -> bool:
    try:
        salt, expected = stored_hash.split("$", 1)
        actual = hmac.new(
            settings.SECRET_KEY.encode("utf-8"),
            f"{salt}:{phone_number}:{purpose}:{otp_code}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_and_store_otp(db: Session, phone_number: str, purpose: str) -> tuple[OTPVerification, str]:
    now = datetime.datetime.utcnow()
    latest = (
        db.query(OTPVerification)
        .filter(
            OTPVerification.phone_number == phone_number,
            OTPVerification.purpose == purpose,
            OTPVerification.consumed_at.is_(None),
        )
        .order_by(OTPVerification.created_at.desc())
        .first()
    )
    if latest and latest.resend_available_at > now:
        wait_sec = max(1, int((latest.resend_available_at - now).total_seconds()))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {wait_sec} seconds before requesting another OTP.",
            headers={"Retry-After": str(wait_sec)},
        )

    otp_code = generate_otp_code()
    record = OTPVerification(
        phone_number=phone_number,
        purpose=purpose,
        otp_hash=hash_otp(phone_number, purpose, otp_code),
        expires_at=now + datetime.timedelta(minutes=OTP_EXPIRY_MINUTES),
        resend_available_at=now + datetime.timedelta(seconds=OTP_RESEND_COOLDOWN_SECONDS),
        attempts=0,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record, otp_code


def verify_and_consume_otp(db: Session, phone_number: str, purpose: str, otp_code: str) -> OTPVerification:
    now = datetime.datetime.utcnow()
    record = (
        db.query(OTPVerification)
        .filter(
            OTPVerification.phone_number == phone_number,
            OTPVerification.purpose == purpose,
            OTPVerification.consumed_at.is_(None),
        )
        .order_by(OTPVerification.created_at.desc())
        .first()
    )
    if not record:
        raise HTTPException(status_code=400, detail="No active OTP found. Please request a new OTP.")
    if record.expires_at <= now:
        raise HTTPException(status_code=400, detail="OTP has expired. Please request a new OTP.")
    if record.attempts >= OTP_MAX_ATTEMPTS:
        raise HTTPException(status_code=429, detail="Maximum OTP attempts exceeded. Please request a new OTP.")

    if not verify_otp_hash(phone_number, purpose, otp_code.strip(), record.otp_hash):
        record.attempts += 1
        db.commit()
        remaining = max(0, OTP_MAX_ATTEMPTS - record.attempts)
        raise HTTPException(
            status_code=400,
            detail=f"Invalid OTP code. {remaining} attempt(s) remaining.",
        )

    record.consumed_at = now
    db.commit()
    return record


def hash_password(password: str) -> str:
    """Create a PBKDF2-SHA256 password hash with a unique random salt."""
    salt = secrets.token_bytes(16)
    key = hashlib.pbkdf2_hmac(
        'sha256',
        password.encode('utf-8'),
        salt,
        PASSWORD_HASH_ITERATIONS
    )
    return f"pbkdf2_sha256${PASSWORD_HASH_ITERATIONS}${salt.hex()}${key.hex()}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        parts = hashed_password.split("$")
        if len(parts) == 4 and parts[0] == "pbkdf2_sha256":
            iterations = int(parts[1])
            salt = bytes.fromhex(parts[2])
            expected_hex = parts[3]
        elif len(parts) == 3 and parts[0].startswith("pbkdf2:sha256:"):
            iterations = int(parts[0].rsplit(":", 1)[1])
            salt = parts[1].encode("utf-8")
            expected_hex = parts[2]
        else:
            return False
        key = hashlib.pbkdf2_hmac(
            'sha256',
            plain_password.encode('utf-8'),
            salt,
            iterations
        )
        return hmac.compare_digest(key.hex(), expected_hex)
    except Exception:
        return False


def password_needs_rehash(hashed_password: str) -> bool:
    return not hashed_password.startswith(f"pbkdf2_sha256${PASSWORD_HASH_ITERATIONS}$")


def _b64_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode('utf-8').rstrip('=')


def _b64_decode(data: str) -> bytes:
    padding = '=' * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + padding).encode('utf-8'))


def create_access_token(subject: str, role: str = "citizen", expires_delta_minutes: Optional[int] = None) -> str:
    if expires_delta_minutes is None:
        expires_delta_minutes = settings.ACCESS_TOKEN_EXPIRE_MINUTES
    exp = int(time.time()) + (expires_delta_minutes * 60)

    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"sub": str(subject), "role": role, "exp": exp, "iat": int(time.time())}

    h_b64 = _b64_encode(json.dumps(header).encode('utf-8'))
    p_b64 = _b64_encode(json.dumps(payload).encode('utf-8'))

    signature = hmac.new(
        settings.SECRET_KEY.encode('utf-8'),
        f"{h_b64}.{p_b64}".encode('utf-8'),
        hashlib.sha256
    ).digest()
    s_b64 = _b64_encode(signature)

    return f"{h_b64}.{p_b64}.{s_b64}"


def _hash_refresh_token(raw_token: str) -> str:
    return hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def create_refresh_token_record(db: Session, user_id: int) -> str:
    raw_token = secrets.token_urlsafe(48)
    rec = RefreshToken(
        user_id=user_id,
        token_hash=_hash_refresh_token(raw_token),
        expires_at=datetime.datetime.utcnow() + datetime.timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(rec)
    db.commit()
    return raw_token


def rotate_refresh_token(db: Session, raw_token: str) -> tuple[User, str]:
    now = datetime.datetime.utcnow()
    token_hash = _hash_refresh_token(raw_token)
    rec = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
    if not rec or rec.revoked_at is not None or rec.expires_at <= now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token.")
    user = db.query(User).filter(User.id == rec.user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive.")

    rec.revoked_at = now
    db.commit()
    new_raw = create_refresh_token_record(db, user.id)
    return user, new_raw


def revoke_refresh_token(db: Session, raw_token: Optional[str]) -> None:
    if not raw_token:
        return
    token_hash = _hash_refresh_token(raw_token)
    rec = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash, RefreshToken.revoked_at.is_(None)).first()
    if rec:
        rec.revoked_at = datetime.datetime.utcnow()
        db.commit()


def revoke_all_user_refresh_tokens(db: Session, user_id: int) -> None:
    now = datetime.datetime.utcnow()
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user_id,
        RefreshToken.revoked_at.is_(None),
    ).update({RefreshToken.revoked_at: now}, synchronize_session=False)
    db.commit()


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key="jansahay_session",
        value=token,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        httponly=True,
        secure=settings.APP_ENV == "production",
        samesite="lax",
        path="/",
    )


def set_refresh_cookie(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        key="jansahay_refresh",
        value=refresh_token,
        max_age=REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        httponly=True,
        secure=settings.APP_ENV == "production",
        samesite="lax",
        path="/api/auth",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key="jansahay_session",
        httponly=True,
        secure=settings.APP_ENV == "production",
        samesite="lax",
        path="/",
    )
    response.delete_cookie(
        key="jansahay_refresh",
        httponly=True,
        secure=settings.APP_ENV == "production",
        samesite="lax",
        path="/api/auth",
    )


def decode_access_token(token: str) -> Optional[dict]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        h_b64, p_b64, s_b64 = parts
        header = json.loads(_b64_decode(h_b64).decode('utf-8'))
        if header.get("alg") != settings.ALGORITHM or header.get("typ") != "JWT":
            return None

        expected_sig = hmac.new(
            settings.SECRET_KEY.encode('utf-8'),
            f"{h_b64}.{p_b64}".encode('utf-8'),
            hashlib.sha256
        ).digest()

        if not hmac.compare_digest(_b64_encode(expected_sig), s_b64):
            return None

        payload = json.loads(_b64_decode(p_b64).decode('utf-8'))
        if not isinstance(payload.get("exp"), (int, float)) or payload["exp"] <= time.time():
            return None
        if not isinstance(payload.get("sub"), str) or not payload["sub"].isdigit():
            return None
        return payload
    except Exception:
        return None


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    access_token: Optional[str] = Cookie(default=None, alias="jansahay_session"),
    db: Session = Depends(get_db)
) -> User:
    token = credentials.credentials if credentials and credentials.credentials else access_token
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token is missing",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")

    user = db.query(User).filter(User.id == int(user_id)).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")

    return user


def get_optional_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    access_token: Optional[str] = Cookie(default=None, alias="jansahay_session"),
    db: Session = Depends(get_db)
) -> Optional[User]:
    token = credentials.credentials if credentials and credentials.credentials else access_token
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload:
        return None
    try:
        user_id = payload.get("sub")
        if user_id:
            user = db.query(User).filter(User.id == int(user_id)).first()
            return user if user and user.is_active else None
    except Exception:
        return None
    return None


def require_roles(*allowed_roles: str):
    def _role_guard(current_user: User = Depends(get_current_user)) -> User:
        if current_user.effective_role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(allowed_roles)}.",
            )
        return current_user
    return _role_guard


def get_admin_user(current_user: User = Depends(get_current_user)) -> User:
    if current_user.effective_role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrative privileges required"
        )
    return current_user


def get_scheme_manager_user(current_user: User = Depends(get_current_user)) -> User:
    if current_user.effective_role not in ("admin", "scheme_manager"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Scheme Manager or Administrator privileges required"
        )
    return current_user
