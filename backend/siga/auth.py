from datetime import datetime, timedelta, timezone
from hashlib import sha256, scrypt
from hmac import compare_digest
from secrets import token_bytes, token_urlsafe
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, func, case, update, or_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .config import get_db, origin, demo
from .account_security import consume_factor, device, log_event, prune
from .models import AccountEvent, AccountFactor, FactorChallenge, LoginAttempt, LoginSession, User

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
            changed = db.execute(update(LoginSession).where(
                LoginSession.token_hash == digest(token),
                or_(LoginSession.atividade_em.is_(None), LoginSession.atividade_em < now() - timedelta(minutes=5)),
            ).values(atividade_em=now())).rowcount
            if changed:
                db.commit()
            return user
    raise HTTPException(401, "Entre novamente para continuar.")


CurrentUser = Annotated[User, Depends(user_for_request)]


class Credentials(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    senha: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


def identity(user):
    return {"id": user.id, "nome": user.nome, "perfil": user.perfil, "demonstracao": demo,
            "nome_exibicao": user.nome_exibicao, "avatar_chave": user.avatar_chave}


def limit_attempts(db, buckets):
    instant = now()
    # Reservar a tentativa antes de calcular o hash, inclusive sob concorrência.
    db.execute(delete(LoginAttempt).where(LoginAttempt.iniciada_em < instant - timedelta(days=1)))
    for key, limit in buckets:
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


def expire_sessions(db, instant):
    expired = db.execute(delete(LoginSession).where(LoginSession.expira_em <= instant).returning(
        LoginSession.usuario_id, LoginSession.dispositivo, LoginSession.expira_em,
    ))
    db.add_all(AccountEvent(usuario_id=user_id, acao="SESSAO_EXPIRADA", dispositivo=description, ocorrido_em=expires)
               for user_id, description, expires in expired)


def issue_session(db, user, request, response, instant):
    previous = request.cookies.get(COOKIE)
    expire_sessions(db, instant)
    if previous:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == digest(previous)))
    token = token_urlsafe(32)
    db.add(LoginSession(token_hash=digest(token), usuario_id=user.id, expira_em=instant + LIFETIME,
                        iniciada_em=instant, atividade_em=instant, dispositivo=device(request)))
    recognized = db.scalar(select(AccountEvent.id).where(
        AccountEvent.usuario_id == user.id, AccountEvent.acao == "LOGIN",
        AccountEvent.dispositivo == device(request),
    ).limit(1))
    log_event(db, user.id, "LOGIN", request, alert=recognized is None)
    db.commit()
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict",
                        secure=origin.startswith("https://"), max_age=int(LIFETIME.total_seconds()))
    return identity(user)


@router.post("/login", dependencies=[Depends(require_origin)])
def login(body: Credentials, request: Request, response: Response, db: DB):
    instant = now()
    email = body.email.strip().lower()
    address = request.client.host if request.client else "local"
    limit_attempts(db, [(f"ip:{address}", 30), (f"email:{email}", 8)])
    prune(db, instant)
    user = db.scalar(select(User).where(User.email == email, User.ativo).with_for_update())
    stored = user.senha_hash if user else DUMMY
    if not password_matches(body.senha, stored) or user is None:
        if user:
            log_event(db, user.id, "LOGIN_REJEITADO", request)
        db.commit()
        raise HTTPException(401, "E-mail ou senha inválidos.")
    factor = db.get(AccountFactor, user.id)
    if factor and factor.ativo:
        challenge = token_urlsafe(32)
        db.execute(delete(FactorChallenge).where(FactorChallenge.expira_em <= instant))
        db.add(FactorChallenge(chave=digest(challenge), usuario_id=user.id,
                               expira_em=instant + timedelta(minutes=5), tentativas=0))
        db.commit()
        response.headers["Cache-Control"] = "no-store"
        return {"segundo_fator": True, "desafio": challenge}
    return issue_session(db, user, request, response, instant)


class LoginFactor(BaseModel):
    desafio: str = Field(min_length=32, max_length=64)
    codigo: str = Field(min_length=6, max_length=64)


@router.post("/login/segundo-fator", dependencies=[Depends(require_origin)])
def complete_login(body: LoginFactor, request: Request, response: Response, db: DB):
    instant = now()
    limit_attempts(db, [(f"fator:ip:{request.client.host if request.client else 'local'}", 30)])
    key = digest(body.desafio)
    candidate = db.get(FactorChallenge, key)
    if not candidate:
        raise HTTPException(401, "Desafio expirado ou inválido. Entre novamente.")
    user = db.scalar(select(User).where(User.id == candidate.usuario_id, User.ativo).with_for_update())
    challenge = db.get(FactorChallenge, key, with_for_update=True, populate_existing=True)
    factor = db.get(AccountFactor, user.id) if user else None
    if not challenge or challenge.expira_em <= instant or not factor or not factor.ativo:
        raise HTTPException(401, "Desafio expirado ou inválido. Entre novamente.")
    method = consume_factor(factor, body.codigo.strip(), instant)
    if not method:
        challenge.tentativas += 1
        if challenge.tentativas >= 5:
            db.delete(challenge)
        log_event(db, user.id, "FATOR_REJEITADO", request)
        db.commit()
        raise HTTPException(403, "Código inválido ou já utilizado.")
    if method == "RECUPERACAO":
        log_event(db, user.id, "RECUPERACAO_USADA", request, alert=True)
    db.delete(challenge)
    return issue_session(db, user, request, response, instant)


@router.get("/me")
def me(user: CurrentUser):
    return identity(user)


@router.post("/logout", dependencies=[Depends(require_origin)], status_code=204)
def logout(request: Request, response: Response, db: DB):
    if token := request.cookies.get(COOKIE):
        owner = db.scalar(delete(LoginSession).where(LoginSession.token_hash == digest(token))
                          .returning(LoginSession.usuario_id))
        if owner:
            log_event(db, owner, "LOGOUT", request)
        db.commit()
    response.delete_cookie(COOKIE)
