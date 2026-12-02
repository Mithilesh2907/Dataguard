import secrets
from datetime import timedelta
from hashlib import sha256
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr, Field, SecretStr
from sqlalchemy import delete, select

from app.api.context import DB, Owner, public, utcnow
from app.models.metadata import LoginSession, User

router = APIRouter(prefix="/auth",tags=["authentication"])
hasher = PasswordHasher()


class Credentials(BaseModel):
    email: EmailStr
    password: SecretStr = Field(min_length=10,max_length=256)


@router.post("/register",status_code=201)
def register(body: Credentials,db: DB):
    user = User(email=str(body.email).casefold(),password_hash=hasher.hash(body.password.get_secret_value()))
    db.add(user)
    db.commit()
    return public(user)


@router.post("/login")
def login(body: Credentials,db: DB):
    user = db.scalar(select(User).where(User.email==str(body.email).casefold()))
    try:
        if not user or not hasher.verify(user.password_hash,body.password.get_secret_value()):
            raise VerifyMismatchError()
    except VerifyMismatchError:
        raise HTTPException(401,"Invalid credentials") from None
    token = secrets.token_urlsafe(32)
    now = utcnow()
    db.execute(delete(LoginSession).where(LoginSession.expires_at<=now))
    db.add(LoginSession(digest=sha256(token.encode()).hexdigest(),user_id=user.id,expires_at=now+timedelta(hours=8)))
    db.commit()
    return dict(access_token=token,token_type="bearer",expires_in=28800)


@router.get("/me")
def me(owner: Owner):
    return public(owner)
