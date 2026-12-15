import hashlib, hmac, secrets, re
from datetime import datetime, timedelta, timezone
import jwt
from jwt.exceptions import PyJWTError
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from . import config
from .db import get_db
from .models import User

bearer = HTTPBearer(auto_error=False)
PHONE_RE = re.compile(r"^\+?\d{10,14}$")


def normalize_phone(p: str) -> str:
    p = re.sub(r"[\s\-()]", "", p)
    if not PHONE_RE.match(p):
        raise HTTPException(422, "Invalid phone number")
    if len(p) == 10:
        p = "+91" + p
    return p if p.startswith("+") else "+" + p


def new_otp() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def hash_otp(phone: str, code: str) -> str:
    return hmac.new(config.JWT_SECRET.encode(), f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()


def make_token(user_id: int) -> str:
    exp = datetime.now(timezone.utc) + timedelta(days=config.JWT_EXPIRE_DAYS)
    return jwt.encode({"sub": str(user_id), "exp": exp}, config.JWT_SECRET, algorithm="HS256")


def current_user(
    cred: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> User:
    if not cred:
        raise HTTPException(401, "Missing token")
    try:
        uid = int(jwt.decode(cred.credentials, config.JWT_SECRET, algorithms=["HS256"])["sub"])
    except (PyJWTError, KeyError, TypeError, ValueError):
        raise HTTPException(401, "Invalid or expired token")
    user = db.get(User, uid)
    if not user:
        raise HTTPException(401, "Unknown user")
    return user
