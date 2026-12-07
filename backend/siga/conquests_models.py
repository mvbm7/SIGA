from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Identity, Index, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base


class Participation(Base):
    __tablename__ = "conquistas_participacao"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True)
    ativa: Mapped[bool]
    ranking: Mapped[bool]
    avisos: Mapped[bool]
    desde: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Contribution(Base):
    __tablename__ = "contribuicao_xp"
    __table_args__ = (
        UniqueConstraint("bem_id", "tipo"),
        CheckConstraint("status IN ('PENDENTE','VALIDADA','REJEITADA','INVALIDADA')"),
        Index("ix_contribuicao_usuario_data", "usuario_id", "ocorrido_em"),
        Index("ix_contribuicao_tipo_data", "tipo", "ocorrido_em"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    historico_id: Mapped[int] = mapped_column(ForeignKey("historico_bem.id"), unique=True)
    bem_id: Mapped[int] = mapped_column(ForeignKey("bem.id"))
    tipo: Mapped[str] = mapped_column(String(24))
    pontos: Mapped[int]
    regra: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(12))
    ocorrido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    validado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    motivo: Mapped[str | None]


class Challenge(Base):
    __tablename__ = "desafio_conquistas"
    __table_args__ = (
        CheckConstraint("estado IN ('RASCUNHO','PUBLICADO','CANCELADO','ENCERRADO')"),
        CheckConstraint("inicio < fim AND objetivo > 0 AND minimo > 0 AND recompensa >= 0"),
        Index("ix_desafio_tipo_periodo", "tipo", "inicio", "fim"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    autor_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    setor_id: Mapped[int | None] = mapped_column(ForeignKey("setor.id"))
    titulo: Mapped[str] = mapped_column(String(160))
    descricao: Mapped[str]
    tipo: Mapped[str] = mapped_column(String(24))
    coletivo: Mapped[bool]
    objetivo: Mapped[int]
    minimo: Mapped[int]
    recompensa: Mapped[int]
    participantes: Mapped[list] = mapped_column(JSONB)
    inicio: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fim: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    publicado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    encerrado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    estado: Mapped[str] = mapped_column(String(12))


class Ledger(Base):
    __tablename__ = "lancamento_xp"
    __table_args__ = (
        CheckConstraint("xp <> 0"),
        CheckConstraint("(contribuicao_id IS NOT NULL) <> (desafio_id IS NOT NULL)"),
        Index("ix_lancamento_usuario_data", "usuario_id", "ocorrido_em"),
        Index("ix_lancamento_periodo", "ocorrido_em"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    contribuicao_id: Mapped[int | None] = mapped_column(ForeignKey("contribuicao_xp.id"))
    desafio_id: Mapped[int | None] = mapped_column(ForeignKey("desafio_conquistas.id"))
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    chave: Mapped[str] = mapped_column(String(120), unique=True)
    regra: Mapped[str] = mapped_column(String(80))
    tipo: Mapped[str] = mapped_column(String(24))
    xp: Mapped[int]
    ocorrido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    registrado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    motivo: Mapped[str | None]


class ConquestEvent(Base):
    __tablename__ = "evento_conquistas"
    __table_args__ = (Index("ix_evento_conquistas_usuario_data", "usuario_id", "ocorrido_em"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    autor_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    acao: Mapped[str] = mapped_column(String(30))
    chave: Mapped[str] = mapped_column(String(120), unique=True)
    detalhes: Mapped[dict] = mapped_column(JSONB)
    ocorrido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
