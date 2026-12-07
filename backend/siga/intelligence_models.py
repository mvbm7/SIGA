from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Identity, Index, LargeBinary, String, UniqueConstraint, func, literal_column
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base


class Conversation(Base):
    __tablename__ = "ia_conversa"
    __table_args__ = (Index("ix_ia_conversa_dono_data", "usuario_id", "atualizada_em"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    titulo: Mapped[str] = mapped_column(String(160))
    fixada: Mapped[bool]
    arquivada: Mapped[bool]
    excluida_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    atualizada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Turn(Base):
    __tablename__ = "ia_mensagem"
    __table_args__ = (
        UniqueConstraint("conversa_id", "chave", name="uq_ia_mensagem_chave"),
        Index("ix_ia_mensagem_conversa_data", "conversa_id", "id"),
        CheckConstraint("estado IN ('PROCESSANDO','CONCLUIDA','CANCELADA','FALHOU')", name="ck_ia_mensagem_estado"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    conversa_id: Mapped[UUID] = mapped_column(ForeignKey("ia_conversa.id", ondelete="CASCADE"))
    chave: Mapped[UUID]
    solicitacao: Mapped[dict] = mapped_column(JSONB)
    modo: Mapped[str] = mapped_column(String(20))
    pergunta: Mapped[str]
    estado: Mapped[str] = mapped_column(String(12))
    resposta: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    avaliacao: Mapped[bool | None]


class Attachment(Base):
    __tablename__ = "ia_anexo"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conversa_id: Mapped[UUID] = mapped_column(ForeignKey("ia_conversa.id", ondelete="CASCADE"), index=True)
    nome: Mapped[str] = mapped_column(String(160))
    formato: Mapped[str] = mapped_column(String(8))
    tamanho: Mapped[int]
    conteudo: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    resumo: Mapped[dict] = mapped_column(JSONB)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Fragment(Base):
    __tablename__ = "ia_fragmento"
    __table_args__ = (UniqueConstraint("anexo_id", "ordem", name="uq_ia_fragmento_ordem"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    anexo_id: Mapped[UUID] = mapped_column(ForeignKey("ia_anexo.id", ondelete="CASCADE"))
    ordem: Mapped[int]
    localizador: Mapped[str] = mapped_column(String(160))
    texto: Mapped[str]


Index("ix_ia_fragmento_textual", func.to_tsvector(literal_column("'portuguese'::regconfig"), Fragment.texto),
      postgresql_using="gin", _table=Fragment.__table__)


class Proposal(Base):
    __tablename__ = "ia_proposta"
    __table_args__ = (
        CheckConstraint("estado IN ('PENDENTE','CONFIRMADA','CANCELADA','OBSOLETA')", name="ck_ia_proposta_estado"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conversa_id: Mapped[UUID] = mapped_column(ForeignKey("ia_conversa.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    sessao_id: Mapped[str] = mapped_column(String(36))
    operacao: Mapped[str] = mapped_column(String(20))
    parametros: Mapped[dict] = mapped_column(JSONB)
    anterior: Mapped[dict] = mapped_column(JSONB)
    justificativa: Mapped[str]
    estado: Mapped[str] = mapped_column(String(12))
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Usage(Base):
    __tablename__ = "ia_consumo"
    __table_args__ = (Index("ix_ia_consumo_hora", "criado_em"), Index("ix_ia_consumo_usuario_hora", "usuario_id", "criado_em"))

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    conversa_id: Mapped[UUID | None] = mapped_column(ForeignKey("ia_conversa.id", ondelete="SET NULL"))
    provedor: Mapped[str] = mapped_column(String(20))
    modelo: Mapped[str] = mapped_column(String(100))
    estado: Mapped[str] = mapped_column(String(16))
    requisicoes_reservadas: Mapped[int]
    entrada: Mapped[int | None]
    saida: Mapped[int | None]
    duracao_ms: Mapped[int | None]
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
