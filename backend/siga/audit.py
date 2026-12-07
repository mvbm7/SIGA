from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, ForeignKey, Identity, CheckConstraint, String, UniqueConstraint, func, or_, select, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .auth import CurrentUser, DB, now, require_origin
from .models import Asset, Base
from .inbox import notify
from .schemas import DatabaseText, ReferenceID, ShortText

router = APIRouter(prefix="/auditorias")


class AuditSession(Base):
    __tablename__ = "sessao_auditoria"
    __table_args__ = (
        CheckConstraint("status IN ('ABERTA','CONCLUIDA','INCOMPLETO')"),
        CheckConstraint("(status = 'ABERTA') = (encerrada_em IS NULL)"),
    )
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    titulo: Mapped[str] = mapped_column(String(160))
    titular_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    status: Mapped[str] = mapped_column(String(12), default="ABERTA")
    aberta_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    encerrada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditItem(Base):
    __tablename__ = "item_auditoria"
    __table_args__ = (
        CheckConstraint("status IN ('PENDENTE','ENCONTRADO','NAO_ENCONTRADO','INCOMPLETO')"),
        CheckConstraint("(status IN ('ENCONTRADO','NAO_ENCONTRADO')) = (conferente_id IS NOT NULL)"),
        CheckConstraint("(conferente_id IS NULL) = (conferido_em IS NULL)"),
    )
    sessao_id: Mapped[int] = mapped_column(ForeignKey("sessao_auditoria.id"), primary_key=True)
    bem_id: Mapped[int] = mapped_column(ForeignKey("bem.id"), primary_key=True)
    numero: Mapped[str] = mapped_column(String(80))
    nome: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(16), default="PENDENTE")
    conferente_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    conferido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    divergencia: Mapped[str | None]
    observacao: Mapped[str | None]


class AuditCheckEvent(Base):
    __tablename__ = "evento_conferencia"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    sessao_id: Mapped[int] = mapped_column(ForeignKey("sessao_auditoria.id"))
    bem_id: Mapped[int] = mapped_column(ForeignKey("bem.id"))
    conferente_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    ocorrido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class AuditLifecycleEvent(Base):
    __tablename__ = "evento_sessao_auditoria"
    __table_args__ = (
        UniqueConstraint("sessao_id", "encerramento_em", "acao"),
        CheckConstraint("acao IN ('REABERTURA', 'APROVACAO')"),
        CheckConstraint("(acao = 'APROVACAO') = (resultado IS NOT NULL)"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    sessao_id: Mapped[int] = mapped_column(ForeignKey("sessao_auditoria.id"))
    autor_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    encerramento_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ocorrido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    acao: Mapped[str] = mapped_column(String(10))
    resultado: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))


class ClosedResult(BaseModel):
    encerrada_em: datetime


ITEM_FIELDS = ("bem_id", "numero", "nome", "status", "conferente_id", "conferido_em", "divergencia", "observacao")


def session_items(db, session_id):
    rows = db.scalars(select(AuditItem).where(AuditItem.sessao_id == session_id).order_by(AuditItem.nome, AuditItem.bem_id))
    return [{key: getattr(item, key) for key in ITEM_FIELDS} for item in rows]


class Opening(BaseModel):
    titulo: ShortText
    bens: list[ReferenceID] = Field(min_length=1, max_length=5000)


class Check(BaseModel):
    status: Literal["ENCONTRADO", "NAO_ENCONTRADO"]
    divergencia: DatabaseText | None = Field(None, max_length=2000)
    observacao: DatabaseText | None = Field(None, max_length=2000)


class Closing(BaseModel):
    incompleto: bool = False


def titular(user):
    if user.perfil != "TITULAR":
        raise HTTPException(403, "Operação exclusiva do titular.")


def session_for(db, session_id, lock=False):
    query = select(AuditSession).where(AuditSession.id == session_id)
    session = db.scalar(query.with_for_update() if lock else query)
    if session is None:
        raise HTTPException(404, "Sessão de auditoria não encontrada.")
    return session


def require_open(session):
    if session.status != "ABERTA":
        raise HTTPException(409, "A sessão já foi encerrada.")


def require_closed_result(session, body):
    if session.encerrada_em is None or session.encerrada_em != body.encerrada_em:
        raise HTTPException(409, "O resultado foi alterado. Recarregue a sessão.")


def approval_for(db, session):
    return db.scalar(select(AuditLifecycleEvent).where(
        AuditLifecycleEvent.sessao_id == session.id,
        AuditLifecycleEvent.encerramento_em == session.encerrada_em,
        AuditLifecycleEvent.acao == "APROVACAO",
    ))


def summary(row):
    return {key: getattr(row, key) for key in ("id", "titulo", "titular_id", "status", "aberta_em", "encerrada_em")}


@router.get("")
def list_sessions(db: DB, user: CurrentUser, pagina: int = Query(1, ge=1, le=1000000)):
    titular(user)
    visible = or_(AuditSession.status == "ABERTA", AuditSession.titular_id == user.id)
    query = select(AuditSession).where(visible).order_by(AuditSession.id.desc()).offset((pagina - 1) * 20).limit(20)
    return {"itens": [summary(row) for row in db.scalars(query)],
            "total": db.scalar(select(func.count()).select_from(AuditSession).where(visible))}


@router.get("/{session_id}")
def get_session(session_id: int, db: DB, user: CurrentUser):
    titular(user)
    session = session_for(db, session_id)
    if session.status != "ABERTA" and session.titular_id != user.id:
        raise HTTPException(403, "Consulta a esta sessão encerrada indisponível para esta conta.")
    approval = approval_for(db, session) if session.encerrada_em is not None else None
    return {**summary(session), "itens": session_items(db, session_id),
            "inspecao": {"autor_id": approval.autor_id, "aprovada_em": approval.ocorrido_em} if approval else None}


@router.post("", status_code=201, dependencies=[Depends(require_origin)])
def open_session(body: Opening, db: DB, user: CurrentUser):
    titular(user)
    items = list(db.scalars(select(Asset).where(Asset.id.in_(set(body.bens)))))
    if len(items) != len(set(body.bens)):
        raise HTTPException(422, "Um ou mais bens selecionados não existem.")
    session = AuditSession(titulo=body.titulo, titular_id=user.id)
    db.add(session)
    db.flush()
    db.add_all(AuditItem(sessao_id=session.id, bem_id=asset.id, numero=asset.numero_patrimonio,
                        nome=asset.nome) for asset in items)
    notify(db, user.id, "AUDITORIA", f"abertura:{session.id}", "Auditoria iniciada", session.titulo, session.id)
    db.commit()
    return summary(session)


@router.put("/{session_id}/itens/{asset_id}", dependencies=[Depends(require_origin)])
def check_item(session_id: int, asset_id: int, body: Check, db: DB, user: CurrentUser):
    titular(user)
    session = session_for(db, session_id, lock=True)
    require_open(session)
    item = db.get(AuditItem, (session_id, asset_id))
    if item is None:
        raise HTTPException(404, "Bem não incluído nesta sessão.")
    for key, value in body.model_dump().items():
        setattr(item, key, value)
    item.conferente_id = user.id
    item.conferido_em = now()
    db.add(AuditCheckEvent(sessao_id=session_id, bem_id=asset_id, conferente_id=user.id, ocorrido_em=item.conferido_em))
    if body.divergencia and body.divergencia.strip():
        notify(db, session.titular_id, "AUDITORIA", f"divergencia:{session_id}:{asset_id}",
               "Divergência registrada em auditoria", session.titulo, session_id)
    db.commit()
    return {"status": item.status}


@router.post("/{session_id}/encerrar", dependencies=[Depends(require_origin)])
def close_session(session_id: int, body: Closing, db: DB, user: CurrentUser):
    titular(user)
    session = session_for(db, session_id, lock=True)
    if session.titular_id != user.id:
        raise HTTPException(403, "Somente o titular que abriu a sessão pode encerrá-la.")
    require_open(session)
    pending = list(db.scalars(select(AuditItem).where(AuditItem.sessao_id == session_id, AuditItem.status == "PENDENTE")))
    if pending and not body.incompleto:
        raise HTTPException(409, "Registre os resultados ou confirme o encerramento como Incompleto.")
    for item in pending:
        item.status = "INCOMPLETO"
    session.status = "INCOMPLETO" if pending else "CONCLUIDA"
    session.encerrada_em = now()
    title = "Auditoria incompleta" if pending else "Auditoria concluída"
    notify(db, user.id, "AUDITORIA", f"encerramento:{session.id}:{session.encerrada_em.isoformat()}",
           title, session.titulo, session.id)
    db.commit()
    return summary(session)


@router.post("/{session_id}/reabrir", dependencies=[Depends(require_origin)])
def reopen_session(session_id: int, body: ClosedResult, db: DB, user: CurrentUser):
    titular(user)
    session = session_for(db, session_id, lock=True)
    if session.titular_id != user.id:
        raise HTTPException(403, "Somente o titular que abriu a sessão pode reabri-la.")
    if session.status != "INCOMPLETO":
        raise HTTPException(409, "Somente sessões incompletas podem ser reabertas.")
    require_closed_result(session, body)
    db.add(AuditLifecycleEvent(sessao_id=session.id, autor_id=user.id, acao="REABERTURA",
                               encerramento_em=session.encerrada_em, ocorrido_em=now()))
    db.execute(update(AuditItem).where(AuditItem.sessao_id == session_id, AuditItem.status == "INCOMPLETO")
               .values(status="PENDENTE"))
    session.status = "ABERTA"
    session.encerrada_em = None
    db.commit()
    return summary(session)


@router.post("/{session_id}/inspecao/aprovar", dependencies=[Depends(require_origin)])
def approve_inspection(session_id: int, body: ClosedResult, db: DB, user: CurrentUser):
    titular(user)
    session = session_for(db, session_id, lock=True)
    if session.titular_id != user.id:
        raise HTTPException(403, "Consulta a esta sessão encerrada indisponível para esta conta.")
    require_closed_result(session, body)
    approval = approval_for(db, session)
    if approval is None:
        approval = AuditLifecycleEvent(
            sessao_id=session.id, autor_id=user.id, acao="APROVACAO", encerramento_em=session.encerrada_em,
            ocorrido_em=now(), resultado=jsonable_encoder({
                "status": session.status, "itens": session_items(db, session_id),
            }),
        )
        db.add(approval)
        db.commit()
    return {"autor_id": approval.autor_id, "aprovada_em": approval.ocorrido_em}
