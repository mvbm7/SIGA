from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from .auth import CurrentUser, DB, MAX_PASSWORD_LENGTH, password_matches, require_origin
from .conquests import register as register_contribution, lock_contribution_candidate
from .duplicates import FIELDS as DUPLICATE_FIELDS, reconcile
from .models import Asset, Building, Category, History, Room, Sector, WriteGrant
from .schemas import AssetEdit, AssetInput, AssetMutation, AssetRead, DatabaseText, ReferenceID, ShortText

router = APIRouter()
REFERENCES = {"categoria_id": Category, "predio_id": Building, "setor_id": Sector, "sala_id": Room}


def filter_assets(categoria_id=None, setor_id=None, predio_id=None, estado_conservacao=None):
    fields = {"categoria_id": categoria_id, "setor_id": setor_id, "predio_id": predio_id,
              "estado_conservacao": estado_conservacao}
    return [getattr(Asset, key) == value for key, value in fields.items() if value is not None]


@router.get("/referencias")
def references(db: DB, user: CurrentUser):
    result = {
        name: [{"id": row.id, "nome": row.nome, **({"predio_id": row.predio_id} if model in (Room, Sector) else {})}
               for row in db.scalars(select(model).order_by(model.nome))]
        for name, model in REFERENCES.items()
    }
    result["setores_escrita"] = [item["id"] for item in result["setor_id"]]
    result["estados"] = list(db.scalars(select(Asset.estado_conservacao).distinct()
                                      .where(Asset.estado_conservacao.is_not(None)).order_by(Asset.estado_conservacao)))
    return result


class ReferenceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nome: ShortText


class LocatedReferenceInput(ReferenceInput):
    predio_id: ReferenceID


def create_reference(db, user, body, model, entity):
    if user.perfil != "TITULAR":
        raise HTTPException(403, f"O cadastro de {entity} é exclusivo do titular.")
    if isinstance(body, LocatedReferenceInput) and db.get(Building, body.predio_id) is None:
        raise HTTPException(422, "Selecione um prédio cadastrado.")
    reference = model(**body.model_dump())
    db.add(reference)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "sqlstate", "") == "23505":
            message = "Já existe um setor com esse nome neste prédio." if model is Sector else "Já existe um registro com esse nome."
            raise HTTPException(409, message) from None
        if isinstance(body, LocatedReferenceInput) and getattr(exc.orig, "sqlstate", "") == "23503":
            raise HTTPException(422, "Selecione um prédio cadastrado.") from None
        raise
    return {"id": reference.id, **body.model_dump()}


@router.post("/setores", status_code=201, dependencies=[Depends(require_origin)])
def create_sector(body: LocatedReferenceInput, db: DB, user: CurrentUser):
    return create_reference(db, user, body, Sector, "setores")


class SectorRemoval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    senha: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


@router.delete("/setores/{sector_id}", status_code=204, dependencies=[Depends(require_origin)])
def remove_sector(sector_id: int, body: SectorRemoval, db: DB, user: CurrentUser):
    if user.perfil != "TITULAR":
        raise HTTPException(403, "A exclusão de setores é exclusiva do titular.")
    if not password_matches(body.senha, user.senha_hash):
        raise HTTPException(403, "A senha informada está incorreta.")
    sector = db.scalar(select(Sector).where(Sector.id == sector_id).with_for_update())
    if sector is None:
        raise HTTPException(404, "Setor não encontrado.")
    if db.scalar(select(Asset.id).where(Asset.setor_id == sector_id).limit(1)) is not None:
        raise HTTPException(409, "O setor possui bens cadastrados e não pode ser excluído.")
    if db.scalar(select(WriteGrant.setor_id).where(WriteGrant.setor_id == sector_id).limit(1)) is not None:
        raise HTTPException(409, "O setor possui vínculos de acesso e não pode ser excluído.")
    if db.scalar(select(History.id).where(or_(History.antes["setor_id"].as_integer() == sector_id,
                                              History.depois["setor_id"].as_integer() == sector_id)).limit(1)) is not None:
        raise HTTPException(409, "O setor aparece no histórico patrimonial e não pode ser excluído.")
    db.delete(sector)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if getattr(error.orig, "sqlstate", "") == "23503":
            raise HTTPException(409, "O setor possui vínculos e não pode ser excluído.") from None
        raise


@router.post("/categorias", status_code=201, dependencies=[Depends(require_origin)])
def create_category(body: ReferenceInput, db: DB, user: CurrentUser):
    return create_reference(db, user, body, Category, "categorias")


@router.post("/predios", status_code=201, dependencies=[Depends(require_origin)])
def create_building(body: ReferenceInput, db: DB, user: CurrentUser):
    return create_reference(db, user, body, Building, "prédios")


@router.post("/salas", status_code=201, dependencies=[Depends(require_origin)])
def create_room(body: LocatedReferenceInput, db: DB, user: CurrentUser):
    return create_reference(db, user, body, Room, "salas")


def search_filters(q, categoria_id, setor_id, predio_id, estado_conservacao):
    filters = filter_assets(categoria_id, setor_id, predio_id, estado_conservacao)
    if q.strip():
        filters.append(or_(Asset.nome.icontains(q.strip(), autoescape=True),
                           Asset.numero_patrimonio.icontains(q.strip(), autoescape=True),
                           Asset.numero_serie.icontains(q.strip(), autoescape=True)))
    return filters


@router.get("/setores/resumo")
def sector_summary(db: DB, user: CurrentUser, q: Annotated[DatabaseText, Query(max_length=160)] = "",
                   categoria_id: int | None = None, setor_id: int | None = None, predio_id: int | None = None,
                   estado_conservacao: Annotated[DatabaseText | None, Query(max_length=160)] = None):
    filters = search_filters(q, categoria_id, setor_id, predio_id, estado_conservacao)
    statement = (select(Asset.setor_id, Sector.nome, Sector.predio_id, func.count(Asset.id)).select_from(Asset)
                 .outerjoin(Sector, Asset.setor_id == Sector.id).where(*filters)
                 .group_by(Asset.setor_id, Sector.nome, Sector.predio_id)
                 .order_by(Sector.nome.asc().nulls_last(), Asset.setor_id))
    rows = db.execute(statement).all()
    if not q.strip() and categoria_id is None and estado_conservacao is None:
        counts = {key: total for key, _, _, total in rows}
        sectors = select(Sector).order_by(Sector.nome, Sector.id)
        if setor_id is not None:
            sectors = sectors.where(Sector.id == setor_id)
        if predio_id is not None:
            sectors = sectors.where(or_(Sector.predio_id == predio_id, Sector.id.in_(
                select(Asset.setor_id).where(Asset.predio_id == predio_id))))
        cards = [{"id": sector.id, "nome": sector.nome, "predio_id": sector.predio_id, "total": counts.get(sector.id, 0)}
                 for sector in db.scalars(sectors)]
        if None in counts:
            cards.append({"id": None, "nome": "Sem setor informado", "predio_id": None, "total": counts[None]})
        return cards
    return [{"id": key, "nome": name or "Sem setor informado", "predio_id": building, "total": total}
            for key, name, building, total in rows]


@router.get("/bens")
def list_assets(db: DB, user: CurrentUser, q: Annotated[DatabaseText, Query(max_length=160)] = "",
                categoria_id: int | None = None, setor_id: int | None = None, predio_id: int | None = None,
                estado_conservacao: Annotated[DatabaseText | None, Query(max_length=160)] = None,
                pagina: Annotated[int, Query(ge=1, le=1000000)] = 1,
                limite: Annotated[int, Query(ge=1, le=100)] = 20,
                ordem: Literal["nome", "numero_patrimonio", "criado_em", "valor_aquisicao"] = "nome",
                direcao: Literal["asc", "desc"] = "asc", agrupar_setor: bool = False,
                agrupar_categoria: bool = False, sem_setor: bool = False):
    filters = search_filters(q, categoria_id, setor_id, predio_id, estado_conservacao)
    if sem_setor:
        filters.append(Asset.setor_id.is_(None))
    column = getattr(Asset, ordem)
    ordered = column.asc() if direcao == "asc" else column.desc()
    statement = select(Asset).where(*filters)
    if agrupar_setor:
        statement = statement.outerjoin(Sector, Asset.setor_id == Sector.id).order_by(
            Sector.nome.asc().nulls_last(), Sector.id.asc().nulls_last(),
        )
    if agrupar_categoria:
        statement = statement.outerjoin(Category, Asset.categoria_id == Category.id).order_by(
            Category.nome.asc().nulls_last(), Category.id.asc().nulls_last(),
        )
    records = db.scalars(statement.order_by(ordered.nulls_last(), Asset.id)
                         .offset((pagina - 1) * limite).limit(limite))
    return {"itens": [AssetRead.model_validate(row) for row in records],
            "total": db.scalar(select(func.count()).select_from(Asset).where(*filters))}


def get_asset(db, asset_id, *, lock=False):
    query = select(Asset).where(Asset.id == asset_id)
    asset = db.scalar(query.with_for_update() if lock else query)
    if asset is None:
        raise HTTPException(404, "Patrimônio não encontrado.")
    return asset


@router.get("/bens/{asset_id}", response_model=AssetRead)
def detail(asset_id: int, db: DB, user: CurrentUser):
    return get_asset(db, asset_id)


def validate_sector_building(db, sector_id, building_id):
    sector = db.get(Sector, sector_id) if sector_id is not None else None
    if sector and sector.predio_id is not None and sector.predio_id != building_id:
        raise HTTPException(422, "O setor precisa pertencer ao prédio selecionado.")


def save_asset(db, user, body, asset=None, *, commit=True, batch_id=None, event_time=None):
    payload = body.model_dump(exclude={"versao"})
    for name, model in REFERENCES.items():
        if payload[name] is not None and db.get(model, payload[name]) is None:
            raise HTTPException(422, "Selecione uma referência cadastrada.")
    if payload["sala_id"] is not None and db.get(Room, payload["sala_id"]).predio_id != payload["predio_id"]:
        raise HTTPException(422, "A sala precisa pertencer ao prédio selecionado.")
    validate_sector_building(db, payload["setor_id"], payload["predio_id"])
    if user.perfil not in {"TITULAR", "ESTAGIARIO"}:
        raise HTTPException(403, "Perfil sem permissão de escrita.")
    before = None
    if asset is None:
        asset = Asset(**payload)
        if event_time is not None:
            asset.criado_em = asset.atualizado_em = event_time
        db.add(asset)
    else:
        if body.versao != asset.versao:
            raise HTTPException(409, "A ficha foi alterada. Recarregue antes de editar.")
        before = AssetInput.model_validate(asset, from_attributes=True).model_dump(mode="json")
    after = body.model_dump(mode="json", exclude={"versao"})
    changed = [key for key in after if before is None and after[key] is not None
               or before is not None and before[key] != after[key]]
    if before is not None and not changed:
        return asset
    if before is not None:
        for key, value in payload.items():
            setattr(asset, key, value)
        asset.versao += 1
        if event_time is not None:
            asset.atualizado_em = event_time
    try:
        db.flush()
        history = History(bem_id=asset.id, autor_id=user.id, versao=asset.versao, lote_id=batch_id,
                       **({"ocorrido_em": event_time} if event_time is not None else {}),
                       operacao="EDICAO" if before is not None else "INCLUSAO",
                       campos=changed, antes=before, depois=after)
        db.add(history)
        if commit:
            if before is None or set(changed).intersection(DUPLICATE_FIELDS):
                lock_contribution_candidate(db, asset.numero_serie)
                reconcile(db, asset, user.id, may_resolve=before is not None)
            db.flush()
            asset.xp_concedido = register_contribution(db, user, history)
            db.commit()
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "sqlstate", "") == "23505":
            existing = db.scalar(select(Asset.id).where(Asset.numero_patrimonio == payload["numero_patrimonio"]))
            raise HTTPException(409, {"mensagem": "Número patrimonial já cadastrado.",
                                      "registro_id": existing}) from None
        raise HTTPException(422, "A ficha não atende às restrições de integridade.") from None
    return asset


@router.post("/bens", response_model=AssetMutation, status_code=201, dependencies=[Depends(require_origin)])
def create(body: AssetInput, db: DB, user: CurrentUser):
    return save_asset(db, user, body)


@router.put("/bens/{asset_id}", response_model=AssetMutation, dependencies=[Depends(require_origin)])
def update(asset_id: int, body: AssetEdit, db: DB, user: CurrentUser):
    return save_asset(db, user, body, get_asset(db, asset_id, lock=True))
