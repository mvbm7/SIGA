import os
from datetime import date
from io import BytesIO
from secrets import token_urlsafe
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import or_, select

from .account_security import log_event
from .auth import CurrentUser, DB, require_origin
from .conquests import totals
from .conquests_config import settings, symbolic_catalog
from .conquests_models import ConquestEvent, Participation
from .models import User
from .schemas import ShortText

router = APIRouter(prefix="/usuarios")
Origin = Depends(require_origin)
Module = Literal["/", "/patrimonios", "/planilhas", "/estoque", "/relatorios", "/historico", "/analise", "/auditoria"]


class PersonalName(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nome_exibicao: ShortText | None


class SavedFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    nome: ShortText
    periodo: Literal["hoje", "semana", "mes", "30", "90", "ano", "personalizado"]
    inicio: date | None = None
    fim: date | None = None
    tipo: Literal["INCLUSAO", "EDICAO"] | None = None
    situacao: Literal["VALIDADA", "PENDENTE", "REJEITADA", "INVALIDADA"] | None = None
    categoria_id: int | None = Field(None, gt=0, le=2147483647)
    predio_id: int | None = Field(None, gt=0, le=2147483647)
    setor_id: int | None = Field(None, gt=0, le=2147483647)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.periodo == "personalizado" and (
            self.inicio is None or self.fim is None or not 1900 <= self.inicio.year <= self.fim.year <= 9998
            or not 0 <= (self.fim - self.inicio).days <= 366
        ):
            raise ValueError("Informe um período válido.")
        return self


ActivityColumn = Literal["data", "modulo", "acao"]
ProfileChart = Literal["evolucao", "evolucao_estoque", "categorias", "setores", "predios", "contribuicoes"]


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tema: Literal["claro", "escuro", "automatico"] = "automatico"
    densidade: Literal["compacta", "confortavel"] = "confortavel"
    reduzir_movimento: bool = False
    menu_recolhido: bool = False
    pagina_inicial: Module = "/"
    favoritos: list[Module] = Field(default_factory=list, max_length=8)
    linhas: Literal[10, 20, 50] = 20
    ordem: Literal["recentes", "antigas"] = "recentes"
    colunas: list[ActivityColumn] = Field(default_factory=lambda: ["data", "modulo", "acao"], min_length=1, max_length=3)
    graficos: list[ProfileChart] = Field(default_factory=list, max_length=6)
    legenda: bool = True
    avisos_estoque: bool = True
    medalhas: list[ShortText] = Field(default_factory=list, max_length=3)
    filtros: list[SavedFilter] = Field(default_factory=list, max_length=12)


class PreferenceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    versao: int = Field(ge=0, le=2147483647)
    valores: Preferences


def locked_user(db, user):
    return db.get(User, user.id, with_for_update=True, populate_existing=True)


@router.get("/me/dados")
def account_details(user: CurrentUser):
    return {"nome": user.nome, "email": user.email, "perfil": user.perfil,
            "nome_exibicao": user.nome_exibicao, "avatar_chave": user.avatar_chave,
            "usuario": user.login, "criada_em": user.criado_em, "ativa": user.ativo,
            "avatar_max_bytes": avatar_limit()}


@router.put("/me/apresentacao", dependencies=[Origin])
def presentation(body: PersonalName, db: DB, user: CurrentUser):
    row = locked_user(db, user)
    if row.nome_exibicao != body.nome_exibicao:
        row.nome_exibicao = body.nome_exibicao
        log_event(db, row.id, "PERFIL_EDITADO")
    db.commit()
    return {"nome_exibicao": row.nome_exibicao}


@router.get("/me/preferencias")
def preferences(user: CurrentUser):
    return {"versao": user.preferencias_versao, "valores": Preferences(**user.preferencias)}


@router.put("/me/preferencias", dependencies=[Origin])
def save_preferences(body: PreferenceUpdate, db: DB, user: CurrentUser):
    row = locked_user(db, user)
    if row.preferencias_versao != body.versao:
        raise HTTPException(409, "As preferências foram alteradas em outro dispositivo. Recarregue a página.")
    values = body.valores
    if user.perfil != "TITULAR" and (values.pagina_inicial == "/auditoria" or "/auditoria" in values.favoritos):
        raise HTTPException(403, "Este módulo não está disponível para sua conta.")
    for entries in (values.colunas, values.graficos, values.favoritos, [item.id for item in values.filtros]):
        if len(entries) != len(set(entries)):
            raise HTTPException(422, "Selecione valores distintos.")
    new_badges = set(values.medalhas) - set(row.preferencias.get("medalhas", []))
    if len(values.medalhas) != len(set(values.medalhas)):
        raise HTTPException(422, "Escolha medalhas distintas.")
    if new_badges:
        if settings() is None or row.perfil != "ESTAGIARIO":
            raise HTTPException(403, "Escolha apenas medalhas conquistadas pela sua conta.")
        counts = totals(db, row.id)
        catalogue = symbolic_catalog()[1]
        earned = set(db.scalars(select(ConquestEvent.detalhes["codigo"].as_string()).where(
            ConquestEvent.usuario_id == row.id, ConquestEvent.acao == "MEDALHA",
        )))
        allowed = {key for key, (_, kind, target) in catalogue.items() if key in earned and counts.get(kind, 0) >= target}
        if not new_badges.issubset(allowed):
            raise HTTPException(422, "Escolha apenas medalhas conquistadas pela sua conta.")
    row.preferencias = values.model_dump(mode="json")
    row.preferencias_versao += 1
    db.commit()
    return preferences(row)


def avatar_limit():
    return int(os.getenv("SIGA_AVATAR_MAX_BYTES", str(5 * 1024 * 1024)))


@router.get("/avatares/{key}")
def avatar(key: str, db: DB, user: CurrentUser):
    if len(key) != 32:
        raise HTTPException(404, "Foto indisponível.")
    permitted = User.id == user.id
    if settings() is not None:
        permitted = or_(permitted, select(Participation.usuario_id).where(
            Participation.usuario_id == User.id, Participation.ativa, Participation.ranking, User.perfil == "ESTAGIARIO",
        ).exists())
    image = db.scalar(select(User.avatar_imagem).where(User.avatar_chave == key, User.ativo, permitted))
    if image is None:
        raise HTTPException(404, "Foto indisponível.")
    return Response(image, media_type="image/webp", headers={
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
    })


@router.put("/me/avatar", dependencies=[Origin])
async def upload_avatar(request: Request, db: DB, user: CurrentUser):
    from starlette.concurrency import run_in_threadpool

    maximum = avatar_limit()
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > maximum:
            raise HTTPException(413, "A imagem excede o limite permitido.")
        payload.extend(chunk)
    image = await run_in_threadpool(reprocess_avatar, payload)
    return await run_in_threadpool(store_avatar, db, user, image)


def reprocess_avatar(payload):
    try:
        with Image.open(BytesIO(payload), formats=["JPEG", "PNG", "WEBP"]) as original:
            width, height = original.size
            if min(width, height) < 32 or max(width, height) > 6000 or width * height > 18_000_000:
                raise HTTPException(422, "Dimensões de imagem inválidas.")
            if getattr(original, "is_animated", False):
                raise HTTPException(422, "Envie uma imagem estática.")
            oriented = ImageOps.exif_transpose(original).convert("RGB")
            final = ImageOps.fit(oriented, (512, 512), Image.Resampling.LANCZOS)
            final.info.clear()
            output = BytesIO()
            final.save(output, format="WEBP", quality=86)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError):
        raise HTTPException(422, "Envie uma imagem JPEG, PNG ou WebP válida.") from None


def store_avatar(db, user, image):
    row = locked_user(db, user)
    row.avatar_chave = token_urlsafe(24) if image else None
    row.avatar_imagem = image
    log_event(db, row.id, "FOTO_ATUALIZADA" if image else "FOTO_REMOVIDA")
    db.commit()
    return {"avatar_chave": row.avatar_chave}


@router.delete("/me/avatar", dependencies=[Origin])
def remove_avatar(db: DB, user: CurrentUser):
    return store_avatar(db, user, None)
