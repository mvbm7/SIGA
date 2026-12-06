from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, ForeignKey, Identity, CheckConstraint, String, func, or_, select
from sqlalchemy.orm import Mapped, mapped_column

from .auth import CurrentUser, DB, now, require_origin
from .models import Asset, Base, User
from .schemas import ReferenceID, ShortText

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


class Opening(BaseModel):
    titulo: ShortText
    bens: list[ReferenceID] = Field(min_length=1, max_length=5000)


class Check(BaseModel):
    status: Literal["ENCONTRADO", "NAO_ENCONTRADO"]
    divergencia: str | None = Field(None, max_length=2000)
    observacao: str | None = Field(None, max_length=2000)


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
    if lock and session.status != "ABERTA":
        raise HTTPException(409, "A sessão já foi encerrada.")
    return session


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
    items = db.scalars(select(AuditItem).where(AuditItem.sessao_id == session_id).order_by(AuditItem.nome, AuditItem.bem_id))
    fields = ("bem_id", "numero", "nome", "status", "conferente_id", "conferido_em", "divergencia", "observacao")
    return {**summary(session), "itens": [{key: getattr(item, key) for key in fields} for item in items]}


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
    db.commit()
    return summary(session)


@router.put("/{session_id}/itens/{asset_id}", dependencies=[Depends(require_origin)])
def check_item(session_id: int, asset_id: int, body: Check, db: DB, user: CurrentUser):
    titular(user)
    session_for(db, session_id, lock=True)
    item = db.get(AuditItem, (session_id, asset_id))
    if item is None:
        raise HTTPException(404, "Bem não incluído nesta sessão.")
    for key, value in body.model_dump().items():
        setattr(item, key, value)
    item.conferente_id = user.id
    item.conferido_em = now()
    db.add(AuditCheckEvent(sessao_id=session_id, bem_id=asset_id, conferente_id=user.id, ocorrido_em=item.conferido_em))
    db.commit()
    return {"status": item.status}


@router.post("/{session_id}/encerrar", dependencies=[Depends(require_origin)])
def close_session(session_id: int, body: Closing, db: DB, user: CurrentUser):
    titular(user)
    session = session_for(db, session_id, lock=True)
    if session.titular_id != user.id:
        raise HTTPException(403, "Somente o titular que abriu a sessão pode encerrá-la.")
    pending = list(db.scalars(select(AuditItem).where(AuditItem.sessao_id == session_id, AuditItem.status == "PENDENTE")))
    if pending and not body.incompleto:
        raise HTTPException(409, "Registre os resultados ou confirme o encerramento como Incompleto.")
    for item in pending:
        item.status = "INCOMPLETO"
    session.status = "INCOMPLETO" if pending else "CONCLUIDA"
    session.encerrada_em = now()
    db.commit()
    return summary(session)
