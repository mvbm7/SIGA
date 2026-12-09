from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    ARRAY, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    Identity, Index, LargeBinary, Numeric, String, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Reference:
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    nome: Mapped[str] = mapped_column(String(160), unique=True)


class Category(Reference, Base):
    __tablename__ = "categoria"


class Building(Reference, Base):
    __tablename__ = "predio"


class Sector(Reference, Base):
    __tablename__ = "setor"

    nome: Mapped[str] = mapped_column(String(160))
    predio_id: Mapped[int | None] = mapped_column(ForeignKey("predio.id"), index=True)


Index("uq_setor_predio_nome", Sector.predio_id, func.lower(func.btrim(Sector.nome)), unique=True)


class Room(Base):
    __tablename__ = "sala"
    __table_args__ = (UniqueConstraint("predio_id", "id"), UniqueConstraint("predio_id", "nome"))

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    predio_id: Mapped[int] = mapped_column(ForeignKey("predio.id"))
    nome: Mapped[str] = mapped_column(String(160))


class InitialSetup(Base):
    __tablename__ = "implantacao_inicial"
    __table_args__ = (CheckConstraint("id = 1", name="ck_implantacao_inicial_unica"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    concluida_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "usuario"
    __table_args__ = (CheckConstraint("perfil IN ('TITULAR', 'ESTAGIARIO')"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    login: Mapped[str | None] = mapped_column(String(80), unique=True)
    email: Mapped[str | None] = mapped_column(String(254), unique=True)
    nome: Mapped[str] = mapped_column(String(160))
    perfil: Mapped[str] = mapped_column(String(12))
    senha_hash: Mapped[str]
    ativo: Mapped[bool] = mapped_column(default=True)
    nome_exibicao: Mapped[str | None] = mapped_column(String(160))
    avatar_chave: Mapped[str | None] = mapped_column(String(48), unique=True)
    avatar_imagem: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    preferencias: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"), deferred=True)
    preferencias_versao: Mapped[int] = mapped_column(server_default=text("0"))
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", name="fk_usuario_criado_por"))
    criado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WriteGrant(Base):
    __tablename__ = "escrita_setor"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True)
    setor_id: Mapped[int] = mapped_column(ForeignKey("setor.id"), primary_key=True)


class LoginAttempt(Base):
    __tablename__ = "tentativa_login"

    chave: Mapped[str] = mapped_column(String(64), primary_key=True)
    iniciada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    total: Mapped[int]


class LoginSession(Base):
    __tablename__ = "sessao"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    identificador: Mapped[str] = mapped_column(String(36), unique=True, server_default=text("gen_random_uuid()::text"))
    iniciada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    atividade_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dispositivo: Mapped[str | None] = mapped_column(String(90))


class AccountEvent(Base):
    __tablename__ = "conta_evento"
    __table_args__ = (Index("ix_conta_evento_usuario_data", "usuario_id", "ocorrido_em"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    acao: Mapped[str] = mapped_column(String(32))
    dispositivo: Mapped[str | None] = mapped_column(String(90))
    ocorrido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class AccountFactor(Base):
    __tablename__ = "conta_fator"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True)
    segredo: Mapped[bytes] = mapped_column(LargeBinary)
    ativo: Mapped[bool]
    expira_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ultimo_passo: Mapped[int | None]
    recuperacao: Mapped[list[str]] = mapped_column(JSONB)


class FactorChallenge(Base):
    __tablename__ = "conta_desafio"

    chave: Mapped[str] = mapped_column(String(64), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    tentativas: Mapped[int]



class Asset(Base):
    __tablename__ = "bem"
    __table_args__ = (
        ForeignKeyConstraint(("predio_id", "sala_id"), ("sala.predio_id", "sala.id")),
        CheckConstraint("sala_id IS NULL OR predio_id IS NOT NULL"),
        CheckConstraint("valor_aquisicao >= 0"),
        CheckConstraint("versao > 0"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    numero_patrimonio: Mapped[str] = mapped_column(String(80), unique=True)
    nome: Mapped[str] = mapped_column(String(160))
    descricao: Mapped[str | None]
    categoria_id: Mapped[int | None] = mapped_column(ForeignKey("categoria.id"), index=True)
    fabricante: Mapped[str | None]
    modelo: Mapped[str | None]
    numero_serie: Mapped[str | None]
    data_aquisicao: Mapped[date | None]
    valor_aquisicao: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    estado_conservacao: Mapped[str | None] = mapped_column(index=True)
    predio_id: Mapped[int | None] = mapped_column(ForeignKey("predio.id"), index=True)
    setor_id: Mapped[int | None] = mapped_column(ForeignKey("setor.id"), index=True)
    sala_id: Mapped[int | None]
    responsavel: Mapped[str | None]
    situacao: Mapped[str | None]
    versao: Mapped[int] = mapped_column(default=1)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ImportBatch(Base):
    __tablename__ = "lote_importacao"
    __table_args__ = (CheckConstraint("quantidade > 0"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    autor_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    confirmado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    quantidade: Mapped[int]


class History(Base):
    __tablename__ = "historico_bem"
    __table_args__ = (
        UniqueConstraint("bem_id", "versao"),
        Index("ix_historico_bem_ocorrido_em", "ocorrido_em", "id"),
        CheckConstraint("(versao = 1 AND operacao = 'INCLUSAO' AND antes IS NULL) OR "
                        "(versao > 1 AND operacao = 'EDICAO' AND antes IS NOT NULL)"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    bem_id: Mapped[int] = mapped_column(ForeignKey("bem.id"))
    autor_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    versao: Mapped[int]
    operacao: Mapped[str] = mapped_column(String(8))
    lote_id: Mapped[int | None] = mapped_column(ForeignKey("lote_importacao.id"), index=True)
    campos: Mapped[list[str]] = mapped_column(ARRAY(String))
    antes: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    depois: Mapped[dict] = mapped_column(JSONB)
    ocorrido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Notification(Base):
    __tablename__ = "notificacao"
    __table_args__ = (
        UniqueConstraint("destinatario_id", "chave"),
        Index("ix_notificacao_destinatario_id", "destinatario_id", "id"),
        Index("ix_notificacao_nao_lida", "destinatario_id", postgresql_where=text("lida_em IS NULL")),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    destinatario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    tipo: Mapped[str] = mapped_column(String(20))
    chave: Mapped[str] = mapped_column(String(100))
    titulo: Mapped[str] = mapped_column(String(160))
    mensagem: Mapped[str]
    referencia_id: Mapped[int]
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    lida_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
