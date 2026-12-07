from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, literal, select, union_all
from sqlalchemy.exc import IntegrityError

from .account_security import log_event
from .audit import AuditCheckEvent, AuditLifecycleEvent, AuditSession
from .auth import COOKIE, CurrentUser, DB, MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, digest, password_hash
from .auth import issue_session, now, require_origin
from .models import FactorChallenge, History, ImportBatch, LoginSession, User
from .profile_security import reauthenticate
from .schemas import EmailAddress, ShortText
from .spreadsheets import ProcessSpreadsheet

router = APIRouter(prefix="/usuarios")


class UserInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: ShortText
    email: EmailAddress
    perfil: Literal["TITULAR", "ESTAGIARIO"]
    senha: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)


@router.post("", status_code=201, dependencies=[Depends(require_origin)])
def create_user(body: UserInput, db: DB, author: CurrentUser):
    if author.perfil != "TITULAR":
        raise HTTPException(403, "O cadastro de usuários é exclusivo do titular.")
    if any(ord(character) < 32 for character in body.nome):
        raise HTTPException(422, "Informe um nome válido.")
    if not body.senha.strip():
        raise HTTPException(422, "Informe uma senha válida.")
    if db.scalar(select(User.id).where(User.email == body.email).limit(1)) is not None:
        raise HTTPException(409, "Esse e-mail já está cadastrado.")
    user = User(
        nome=body.nome, email=body.email, perfil=body.perfil, senha_hash=password_hash(body.senha),
        criado_por_id=author.id,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "sqlstate", "") == "23505":
            raise HTTPException(409, "Esse e-mail já está cadastrado.") from None
        raise
    return {"id": user.id, "nome": user.nome, "email": user.email, "perfil": user.perfil}


class ProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: ShortText
    email: EmailAddress
    senha_atual: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    nova_senha: str | None = Field(default=None, min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)


def profile_fields(user):
    return {"nome": user.nome, "email": user.email, "perfil": user.perfil}


@router.get("/me")
def profile(user: CurrentUser):
    return profile_fields(user)


@router.put("/me", dependencies=[Depends(require_origin)])
def update_profile(body: ProfileInput, request: Request, response: Response, db: DB, user: CurrentUser):
    account = reauthenticate(db, user, request, body.senha_atual)
    if any(ord(character) < 32 for character in body.nome):
        raise HTTPException(422, "Informe um nome válido.")
    if body.nova_senha is not None and not body.nova_senha.strip():
        raise HTTPException(422, "Informe uma nova senha válida.")
    credentials_changed = account.email != body.email or body.nova_senha is not None
    identity_changed = account.nome != body.nome or account.email != body.email
    account.nome = body.nome
    account.email = body.email
    if body.nova_senha is not None:
        account.senha_hash = password_hash(body.nova_senha)
    try:
        if credentials_changed:
            db.execute(delete(LoginSession).where(
                LoginSession.usuario_id == user.id,
                LoginSession.token_hash != digest(request.cookies.get(COOKIE, "")),
            ))
        if identity_changed:
            log_event(db, user.id, "DADOS_ALTERADOS", request)
        if credentials_changed:
            db.execute(delete(FactorChallenge).where(FactorChallenge.usuario_id == user.id))
        if body.nova_senha is not None:
            log_event(db, user.id, "SENHA", request, alert=True)
            issue_session(db, account, request, response, now())
        else:
            db.commit()
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "sqlstate", "") == "23505":
            raise HTTPException(409, "Esse e-mail já está cadastrado.") from None
        raise
    return profile_fields(account)


@router.get("/me/atividade")
def recent_activity(db: DB, user: CurrentUser):
    events = union_all(
        select(History.ocorrido_em.label("ocorrido_em"), History.operacao.label("acao"),
               History.bem_id.label("referencia_id"), History.id.label("evento_id"))
        .where(History.autor_id == user.id, History.lote_id.is_(None)),
        select(ImportBatch.confirmado_em, literal("IMPORTACAO"), ImportBatch.id, ImportBatch.id)
        .where(ImportBatch.autor_id == user.id),
        select(ProcessSpreadsheet.enviada_em, literal("PLANILHA"), ProcessSpreadsheet.id, ProcessSpreadsheet.id)
        .where(ProcessSpreadsheet.autor_id == user.id),
        select(AuditSession.aberta_em, literal("ABERTURA"), AuditSession.id, AuditSession.id)
        .where(AuditSession.titular_id == user.id, literal(user.perfil == "TITULAR")),
        select(AuditCheckEvent.ocorrido_em, literal("CONFERENCIA"), AuditCheckEvent.sessao_id, AuditCheckEvent.id)
        .where(AuditCheckEvent.conferente_id == user.id, literal(user.perfil == "TITULAR")),
        select(AuditLifecycleEvent.ocorrido_em, AuditLifecycleEvent.acao, AuditLifecycleEvent.sessao_id,
               AuditLifecycleEvent.id).where(AuditLifecycleEvent.autor_id == user.id, literal(user.perfil == "TITULAR")),
    ).subquery()
    rows = db.execute(select(events.c.ocorrido_em, events.c.acao, events.c.referencia_id, events.c.evento_id)
                      .order_by(events.c.ocorrido_em.desc(), events.c.acao, events.c.evento_id.desc()).limit(10))
    return {"itens": [dict(row) for row in rows.mappings()]}
