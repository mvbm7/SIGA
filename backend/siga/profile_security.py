from base64 import b64encode
from datetime import timedelta
from io import BytesIO

import pyotp
import qrcode
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select

from .account_security import cipher, consume_factor, log_event, prune, recovery_codes
from .auth import COOKIE, CurrentUser, DB, MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from .auth import digest, expire_sessions, issue_session, limit_attempts, now, password_hash, password_matches, require_origin
from .models import AccountEvent, AccountFactor, FactorChallenge, LoginSession, User

router = APIRouter(prefix="/usuarios/me/seguranca")
Origin = Depends(require_origin)
NO_STORE = {"Cache-Control": "no-store"}


class PasswordProof(BaseModel):
    model_config = ConfigDict(extra="forbid")
    senha_atual: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class PasswordChange(PasswordProof):
    nova_senha: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)
    confirmacao: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)


class SecondFactor(BaseModel):
    model_config = ConfigDict(extra="forbid")
    codigo: str = Field(min_length=6, max_length=64)


class SensitiveFactor(PasswordProof, SecondFactor):
    pass


def own_account(db, user):
    return db.get(User, user.id, with_for_update=True, populate_existing=True)


def reauthenticate(db, user, request, password):
    limit_attempts(db, [(f"conta:{user.id}", 8)])
    account = own_account(db, user)
    current = digest(request.cookies.get(COOKIE, ""))
    if not db.scalar(select(LoginSession.identificador).where(
        LoginSession.token_hash == current, LoginSession.usuario_id == user.id, LoginSession.expira_em > now(),
    )):
        raise HTTPException(401, "Entre novamente para continuar.")
    if not password_matches(password, account.senha_hash):
        log_event(db, user.id, "REAUTENTICACAO_REJEITADA", request)
        db.commit()
        raise HTTPException(403, "A senha atual está incorreta.")
    return account


def end_other_sessions(db, user_id, request):
    current = digest(request.cookies.get(COOKIE, ""))
    return db.execute(delete(LoginSession).where(
        LoginSession.usuario_id == user_id, LoginSession.token_hash != current,
    )).rowcount


@router.get("")
def security(db: DB, user: CurrentUser, request: Request, response: Response,
             pagina: int = Query(1, ge=1, le=300)):
    response.headers.update(NO_STORE)
    instant = now()
    expire_sessions(db, instant)
    prune(db, instant)
    db.commit()
    current = digest(request.cookies.get(COOKIE, ""))
    rows = db.scalars(select(LoginSession).where(
        LoginSession.usuario_id == user.id, LoginSession.expira_em > instant
    ).order_by(LoginSession.expira_em.desc())).all()
    events = db.scalars(select(AccountEvent).where(
        AccountEvent.usuario_id == user.id, AccountEvent.ocorrido_em >= instant - timedelta(days=90)
    ).order_by(AccountEvent.ocorrido_em.desc(), AccountEvent.id.desc()).offset((pagina - 1) * 20).limit(21)).all()
    factor = db.get(AccountFactor, user.id)
    return {"fator_disponivel": cipher() is not None, "fator_ativo": bool(factor and factor.ativo),
            "codigos_restantes": len(factor.recuperacao) if factor and factor.ativo else 0,
            "sessoes": [{"id": row.identificador, "dispositivo": row.dispositivo, "inicio": row.iniciada_em,
                         "atividade": row.atividade_em, "expira_em": row.expira_em, "atual": row.token_hash == current}
                        for row in rows],
            "eventos": [{"id": row.id, "acao": row.acao, "dispositivo": row.dispositivo, "data": row.ocorrido_em}
                        for row in events[:20]], "mais_eventos": len(events) > 20}


@router.put("/senha", dependencies=[Origin])
def change_password(body: PasswordChange, db: DB, user: CurrentUser, request: Request, response: Response):
    if body.nova_senha != body.confirmacao or not body.nova_senha.strip():
        raise HTTPException(422, "Confirme uma nova senha válida.")
    account = reauthenticate(db, user, request, body.senha_atual)
    account.senha_hash = password_hash(body.nova_senha)
    end_other_sessions(db, account.id, request)
    db.execute(delete(FactorChallenge).where(FactorChallenge.usuario_id == account.id))
    log_event(db, account.id, "SENHA", request, alert=True)
    return issue_session(db, account, request, response, now())


@router.post("/sessoes/revogar-outras", status_code=204, dependencies=[Origin])
def revoke_others(db: DB, user: CurrentUser, request: Request):
    own_account(db, user)
    if end_other_sessions(db, user.id, request):
        log_event(db, user.id, "SESSAO_REVOGADA", request, alert=True)
    db.commit()


@router.delete("/sessoes/{identifier}", status_code=204, dependencies=[Origin])
def revoke(identifier: str, db: DB, user: CurrentUser, request: Request, response: Response):
    own_account(db, user)
    key = db.scalar(delete(LoginSession).where(
        LoginSession.usuario_id == user.id, LoginSession.identificador == identifier,
    ).returning(LoginSession.token_hash))
    if key is None:
        raise HTTPException(404, "Sessão não encontrada.")
    if key == digest(request.cookies.get(COOKIE, "")):
        response.delete_cookie(COOKIE)
    log_event(db, user.id, "SESSAO_REVOGADA", request, alert=True)
    db.commit()


@router.post("/fator/iniciar", dependencies=[Origin])
def start_factor(body: PasswordProof, db: DB, user: CurrentUser, request: Request, response: Response):
    response.headers.update(NO_STORE)
    encryption = cipher()
    if encryption is None:
        raise HTTPException(503, "Autenticação em dois fatores indisponível.")
    account = reauthenticate(db, user, request, body.senha_atual)
    factor = db.get(AccountFactor, user.id)
    if factor and factor.ativo:
        raise HTTPException(409, "A autenticação em dois fatores já está ativa.")
    if factor is None:
        factor = AccountFactor(usuario_id=user.id)
        db.add(factor)
    secret = pyotp.random_base32()
    factor.segredo = encryption.encrypt(secret.encode())
    factor.ativo = False
    factor.expira_em = now() + timedelta(minutes=10)
    factor.recuperacao = []
    factor.ultimo_passo = None
    uri = pyotp.TOTP(secret).provisioning_uri(name=account.email or str(account.id), issuer_name="SIGA")
    image = BytesIO()
    qrcode.make(uri).save(image, format="PNG")
    db.commit()
    return {"chave": secret, "qr": "data:image/png;base64," + b64encode(image.getvalue()).decode()}


def pending_factor(db, user_id):
    factor = db.get(AccountFactor, user_id)
    if not factor or factor.ativo or factor.expira_em is None or factor.expira_em <= now():
        raise HTTPException(409, "Inicie novamente a configuração do segundo fator.")
    return factor


@router.post("/fator/confirmar", dependencies=[Origin])
def enable_factor(body: SecondFactor, db: DB, user: CurrentUser, request: Request, response: Response):
    response.headers.update(NO_STORE)
    limit_attempts(db, [(f"conta-fator:{user.id}", 8)])
    own_account(db, user)
    factor = pending_factor(db, user.id)
    if not consume_factor(factor, body.codigo.strip(), now(), allow_recovery=False):
        raise HTTPException(403, "Código inválido ou já utilizado.")
    factor.ativo, factor.expira_em = True, None
    codes = recovery_codes(factor)
    end_other_sessions(db, user.id, request)
    log_event(db, user.id, "FATOR_ATIVADO", request, alert=True)
    db.commit()
    return {"codigos": codes}


@router.post("/fator/codigos", dependencies=[Origin])
@router.post("/fator/desativar", dependencies=[Origin])
def change_factor(body: SensitiveFactor, db: DB, user: CurrentUser, request: Request, response: Response):
    response.headers.update(NO_STORE)
    reauthenticate(db, user, request, body.senha_atual)
    factor = db.get(AccountFactor, user.id)
    if not factor or not factor.ativo:
        raise HTTPException(409, "O segundo fator não está ativo.")
    method = consume_factor(factor, body.codigo.strip(), now())
    if not method:
        raise HTTPException(403, "Código inválido ou já utilizado.")
    if method == "RECUPERACAO":
        log_event(db, user.id, "RECUPERACAO_USADA", request, alert=True)
    if request.url.path.endswith("/desativar"):
        db.delete(factor)
        db.execute(delete(FactorChallenge).where(FactorChallenge.usuario_id == user.id))
        codes, action = [], "FATOR_DESATIVADO"
    else:
        codes, action = recovery_codes(factor), "CODIGOS_GERADOS"
    log_event(db, user.id, action, request, alert=True)
    db.commit()
    return {"codigos": codes}
