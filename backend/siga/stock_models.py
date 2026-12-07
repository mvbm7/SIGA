from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Identity, Index, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base


class Warehouse(Base):
    __tablename__ = "estoque_deposito"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    nome: Mapped[str] = mapped_column(String(160))
    nome_chave: Mapped[str]
    localizacao: Mapped[str | None] = mapped_column(String(160))
    ativo: Mapped[bool]


Index("uq_estoque_deposito_nome", Warehouse.nome_chave, unique=True)


class StockGroup(Base):
    __tablename__ = "estoque_grupo"
    __table_args__ = (
        CheckConstraint("minimo >= 0", name="ck_estoque_grupo_minimo"),
        Index("uq_estoque_grupo_nome", "deposito_id", "nome_chave", unique=True),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    deposito_id: Mapped[int] = mapped_column(ForeignKey("estoque_deposito.id"))
    nome: Mapped[str] = mapped_column(String(160))
    nome_chave: Mapped[str]
    minimo: Mapped[int]
    ativo: Mapped[bool]


class StockItem(Base):
    __tablename__ = "estoque_bem"

    bem_id: Mapped[int] = mapped_column(ForeignKey("bem.id"), primary_key=True)
    grupo_id: Mapped[int] = mapped_column(ForeignKey("estoque_grupo.id"), index=True)
    disponivel: Mapped[bool]


class StockRecord(Base):
    __tablename__ = "estoque_registro"
    __table_args__ = (
        CheckConstraint("tipo IN ('ENTRADA', 'SAIDA', 'RESERVA', 'CONFERENCIA')", name="ck_estoque_registro_tipo"),
        CheckConstraint("estado IN ('PENDENTE', 'CONFIRMADO', 'APROVADO', 'REJEITADO', 'CANCELADO', 'TRATADO')",
                        name="ck_estoque_registro_estado"),
        Index("ix_estoque_registro_tipo_estado", "tipo", "estado"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    tipo: Mapped[str] = mapped_column(String(12))
    estado: Mapped[str] = mapped_column(String(12))
    autor_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    dados: Mapped[dict] = mapped_column(JSONB)


class ApprovedReservation(Base):
    __tablename__ = "estoque_reserva_aprovada"

    bem_id: Mapped[int] = mapped_column(ForeignKey("estoque_bem.bem_id"), primary_key=True)
    registro_id: Mapped[int] = mapped_column(ForeignKey("estoque_registro.id"), index=True)


class StockEvent(Base):
    __tablename__ = "estoque_evento"
    __table_args__ = (
        UniqueConstraint("autor_id", "chave", name="uq_estoque_evento_idempotencia"),
        UniqueConstraint("compensa_id", name="uq_estoque_evento_compensacao"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    autor_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    chave: Mapped[str] = mapped_column(String(36))
    acao: Mapped[str] = mapped_column(String(30))
    assinatura: Mapped[str] = mapped_column(String(64))
    registro_id: Mapped[int | None] = mapped_column(ForeignKey("estoque_registro.id"), index=True)
    compensa_id: Mapped[int | None] = mapped_column(ForeignKey("estoque_evento.id"))
    recurso_id: Mapped[int | None]
    antes: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    depois: Mapped[dict] = mapped_column(JSONB)
    justificativa: Mapped[str | None]
    ocorrido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
