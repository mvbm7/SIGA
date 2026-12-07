from datetime import datetime, timedelta, timezone
from hashlib import sha256, scrypt
from hmac import compare_digest
from secrets import token_bytes, token_urlsafe
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, func, case
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .config import get_db, origin, demo
from .models import LoginAttempt, LoginSession, User

router = APIRouter(prefix="/auth")
DB = Annotated[Session, Depends(get_db)]
COOKIE = "siga_session"
LIFETIME = timedelta(hours=8)
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 256


def now():
    return datetime.now(timezone.utc)


def digest(value: str):
    return sha256(value.encode()).hexdigest()


def password_hash(password: str, salt=None):
    salt = token_bytes(16) if salt is None else salt
    hashed = scrypt(password.encode(), salt=salt, n=32768, r=8, p=1, maxmem=64 * 1024**2)
    return f"{salt.hex()}:{hashed.hex()}"


def password_matches(password: str, stored: str) -> bool:
    calculated = password_hash(password, bytes.fromhex(stored.split(":")[0]))
    return compare_digest(stored, calculated)


DUMMY = password_hash(token_urlsafe())


def require_origin(request: Request):
    if request.headers.get("origin") != origin:
        raise HTTPException(403, "Origem não autorizada.")


def user_for_request(request: Request, db: DB):
    token = request.cookies.get(COOKIE)
    if token:
        user = db.scalar(select(User).join(LoginSession).where(
            LoginSession.token_hash == digest(token), LoginSession.expira_em > now(), User.ativo,
        ))
        if user:
            return user
    raise HTTPException(401, "Entre novamente para continuar.")


CurrentUser = Annotated[User, Depends(user_for_request)]


class Credentials(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    senha: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


def identity(user):
    return {"id": user.id, "nome": user.nome, "perfil": user.perfil, "demonstracao": demo}


@router.post("/login", dependencies=[Depends(require_origin)])
def login(body: Credentials, request: Request, response: Response, db: DB):
    instant = now()
    email = body.email.strip().lower()
    address = request.client.host if request.client else "local"
    # Reservar a tentativa antes de calcular o hash, inclusive sob concorrência.
    db.execute(delete(LoginAttempt).where(LoginAttempt.iniciada_em < instant - timedelta(days=1)))
    for key, limit in [(f"ip:{address}", 30), (f"email:{email}", 8)]:
        expired = LoginAttempt.iniciada_em <= instant - timedelta(minutes=5)
        statement = insert(LoginAttempt).values(chave=digest(key), iniciada_em=instant, total=1)
        count = db.scalar(statement.on_conflict_do_update(
            index_elements=[LoginAttempt.chave],
            set_={"total": case((expired, 1), else_=func.least(LoginAttempt.total + 1, limit + 1)),
                  "iniciada_em": case((expired, instant), else_=LoginAttempt.iniciada_em)},
        ).returning(LoginAttempt.total))
        if count > limit:
            db.commit()
            raise HTTPException(429, "Muitas tentativas. Tente novamente em alguns minutos.")
    db.commit()

    user = db.scalar(select(User).where(User.email == email, User.ativo))
    stored = user.senha_hash if user else DUMMY
    if not password_matches(body.senha, stored) or user is None:
        raise HTTPException(401, "E-mail ou senha inválidos.")

    previous = request.cookies.get(COOKIE)
    db.execute(delete(LoginSession).where(
        (LoginSession.expira_em <= instant) | (LoginSession.token_hash == digest(previous or ""))))
    token = token_urlsafe(32)
    db.add(LoginSession(token_hash=digest(token), usuario_id=user.id, expira_em=instant + LIFETIME))
    db.commit()
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict",
                        secure=origin.startswith("https://"), max_age=int(LIFETIME.total_seconds()))
    return identity(user)


@router.get("/me")
def me(user: CurrentUser):
    return identity(user)


@router.post("/logout", dependencies=[Depends(require_origin)], status_code=204)
def logout(request: Request, response: Response, db: DB):
    if token := request.cookies.get(COOKIE):
        db.execute(delete(LoginSession).where(LoginSession.token_hash == digest(token)))
        db.commit()
    response.delete_cookie(COOKIE)
