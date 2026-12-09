from hashlib import sha256
from io import BytesIO
from typing import Annotated, Literal
from unicodedata import normalize
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from openpyxl import Workbook
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, AfterValidator
from sqlalchemy import func, select, text
from starlette.concurrency import run_in_threadpool

from .auth import CurrentUser, DB, require_origin
from .excel import XLSX_TYPE, styled_sheet
from .inbox import notify
from .models import Asset, User
from .schemas import ReferenceID, ShortText, reject_nul
from .spreadsheet_upload import receive_spreadsheet
from .stock_spreadsheets import history_export, stock_preview
from .stock_models import ApprovedReservation, StockEvent, StockGroup, StockItem, StockRecord, Warehouse

router = APIRouter(prefix="/estoque", tags=["Estoque Patrimonial"])
Origin = Depends(require_origin)
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
                 AfterValidator(reject_nul)]
AssetList = Annotated[list[ReferenceID], Field(max_length=500)]


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chave: UUID
    justificativa: Note | None = None


class WarehouseInput(Command):
    nome: ShortText
    localizacao: ShortText | None = None
    ativo: bool = True


class GroupInput(Command):
    nome: ShortText
    deposito_id: ReferenceID
    minimo: int = Field(0, ge=0, le=2147483647)
    ativo: bool = True


class RecordInput(Command):
    tipo: Literal["ENTRADA", "SAIDA", "RESERVA", "CONFERENCIA"]
    grupo_id: ReferenceID
    bem_ids: AssetList


class StateInput(Command):
    acao: Literal["CONFIRMAR", "APROVAR", "REJEITAR", "CANCELAR", "TRATAR"]


class AvailabilityInput(Command):
    disponivel: bool


def conflict(message):
    raise HTTPException(409, message)


def find(db, model, identifier):
    item = db.get(model, identifier)
    if item is None:
        raise HTTPException(404, "Registro de estoque não encontrado.")
    return item


def require_note(command):
    if not command.justificativa:
        raise HTTPException(422, "Informe uma justificativa.")


def snapshot(row, *fields):
    return {name: getattr(row, name) for name in fields}


def warehouse_view(row):
    return snapshot(row, "id", "nome", "localizacao", "ativo")


def group_view(row):
    return snapshot(row, "id", "nome", "deposito_id", "minimo", "ativo")


def record_view(row):
    return snapshot(row, "id", "tipo", "estado", "autor_id", "dados")


def item_view(row):
    return snapshot(row, "bem_id", "grupo_id", "disponivel") if row else None


def event_view(row):
    return snapshot(row, "id", "acao", "autor_id", "registro_id", "compensa_id", "recurso_id",
                    "antes", "depois", "justificativa", "ocorrido_em")


def begin(db, user, operation, resource, body):
    # All mutations acquire the same lock before checking membership, reservations and idempotency.
    db.execute(text("SELECT pg_advisory_xact_lock(73120942)"))
    signature = sha256(f"{operation}/{resource}/{body.model_dump_json()}".encode()).hexdigest()
    event = db.scalar(select(StockEvent).where(StockEvent.autor_id == user.id, StockEvent.chave == str(body.chave)))
    if event and event.assinatura != signature:
        conflict("A chave já foi usada em outra operação.")
    return signature, event


def announce(db, event, title, message):
    recipients = select(User.id).where(User.ativo)
    if title in {"Correção de estoque", "Reserva atualizada"}:
        recipients = recipients.where(func.coalesce(User.preferencias["avisos_estoque"].as_boolean(), True))
    recipients = db.scalars(recipients).all()
    for recipient in recipients:
        notify(db, recipient, "ESTOQUE", f"estoque:{event.id}:{title}", title, message, event.id)


def finish(db, user, body, signature, action, resource, before, after, *, record=None, reversal=None, notice=None):
    event = StockEvent(autor_id=user.id, chave=str(body.chave), assinatura=signature, acao=action,
                       recurso_id=resource, antes=before, depois=after, justificativa=body.justificativa,
                       registro_id=record, compensa_id=reversal)
    db.add(event)
    db.flush()
    if notice:
        announce(db, event, *notice)
    result = event_view(event)
    db.commit()
    return result


def ensure_name(db, model, name, identifier, *filters):
    key = normalize('NFKC', name).casefold()
    conditions = [model.nome_chave == key, *filters]
    if identifier is not None:
        conditions.append(model.id != identifier)
    if db.scalar(select(model.id).where(*conditions).limit(1)) is not None:
        conflict("Já existe um registro com esse nome.")
    return key


@router.post("/depositos", dependencies=[Origin])
def create_warehouse(body: WarehouseInput, db: DB, user: CurrentUser):
    return save_warehouse(body, db, user, None)


@router.put("/depositos/{identifier}", dependencies=[Origin])
def update_warehouse(identifier: ReferenceID, body: WarehouseInput, db: DB, user: CurrentUser):
    return save_warehouse(body, db, user, identifier)


def save_warehouse(body, db, user, identifier):
    action = "DEPOSITO"
    signature, event = begin(db, user, action, identifier, body)
    if event:
        return event_view(event)
    row = find(db, Warehouse, identifier) if identifier else Warehouse()
    before = warehouse_view(row) if identifier else None
    row.nome_chave = ensure_name(db, Warehouse, body.nome, identifier)
    if not body.ativo and db.scalar(select(StockGroup.id).where(
        StockGroup.deposito_id == identifier, StockGroup.ativo
    ).limit(1)) is not None:
        conflict("Inative os grupos ativos deste depósito primeiro.")
    row.nome, row.localizacao, row.ativo = body.nome, body.localizacao, body.ativo
    db.add(row)
    db.flush()
    return finish(db, user, body, signature, action, row.id, before, warehouse_view(row))


@router.post("/grupos", dependencies=[Origin])
def create_group(body: GroupInput, db: DB, user: CurrentUser):
    return save_group(body, db, user, None)


@router.put("/grupos/{identifier}", dependencies=[Origin])
def update_group(identifier: ReferenceID, body: GroupInput, db: DB, user: CurrentUser):
    return save_group(body, db, user, identifier)


def save_group(body, db, user, identifier):
    action = "GRUPO"
    signature, event = begin(db, user, action, identifier, body)
    if event:
        return event_view(event)
    deposit = find(db, Warehouse, body.deposito_id)
    row = find(db, StockGroup, identifier) if identifier else StockGroup()
    before = group_view(row) if identifier else None
    if identifier and row.deposito_id != deposit.id:
        conflict("O depósito de um grupo existente é fixo.")
    if body.ativo and not deposit.ativo:
        conflict("O depósito está inativo.")
    if identifier and not body.ativo and db.scalar(select(StockItem.bem_id).where(
        StockItem.grupo_id == identifier
    ).limit(1)) is not None:
        conflict("O grupo ainda tem bens vinculados.")
    row.nome_chave = ensure_name(db, StockGroup, body.nome, identifier, StockGroup.deposito_id == deposit.id)
    row.deposito_id, row.nome, row.minimo, row.ativo = deposit.id, body.nome, body.minimo, body.ativo
    db.add(row)
    db.flush()
    return finish(db, user, body, signature, action, row.id, before, group_view(row))


def active_group(db, identifier):
    row = find(db, StockGroup, identifier)
    if not row.ativo or not find(db, Warehouse, row.deposito_id).ativo:
        conflict("O grupo ou depósito está inativo.")
    return row


def valid_assets(db, identifiers):
    if len(set(identifiers)) != len(identifiers):
        raise HTTPException(422, "Remova bens repetidos.")
    if identifiers and len(db.scalars(select(Asset.id).where(Asset.id.in_(identifiers))).all()) != len(identifiers):
        raise HTTPException(404, "Um ou mais bens não foram encontrados.")


def group_assets(db, group_id):
    return db.scalars(select(StockItem.bem_id).where(StockItem.grupo_id == group_id)).all()


@router.post("/registros", dependencies=[Origin])
def register(body: RecordInput, db: DB, user: CurrentUser):
    signature, event = begin(db, user, body.tipo, body.grupo_id, body)
    if event:
        return event_view(event)
    active_group(db, body.grupo_id)
    valid_assets(db, body.bem_ids)
    data = {"grupo_id": body.grupo_id, "bem_ids": sorted(body.bem_ids)}
    state, notice = "PENDENTE", None
    if body.tipo == "CONFERENCIA":
        expected, counted = set(group_assets(db, body.grupo_id)), set(body.bem_ids)
        data.update(ausentes=sorted(expected - counted), excedentes=sorted(counted - expected))
        if expected == counted:
            state = "CONFIRMADO"
        else:
            notice = ("Divergência na conferência", "Uma conferência de estoque tem divergências para tratamento.")
    elif not body.bem_ids:
        raise HTTPException(422, "Selecione ao menos um bem.")
    elif body.tipo == "RESERVA":
        for identifier in body.bem_ids:
            item = db.get(StockItem, identifier)
            if not item or item.grupo_id != body.grupo_id or not item.disponivel or db.get(ApprovedReservation, identifier):
                conflict("Um ou mais bens não estão disponíveis para reserva neste grupo.")
        notice = ("Reserva solicitada", "Uma solicitação de reserva está disponível para análise.")
    row = StockRecord(tipo=body.tipo, estado=state, autor_id=user.id, dados=data)
    db.add(row)
    db.flush()
    return finish(db, user, body, signature, body.tipo, row.id, None, record_view(row), record=row.id, notice=notice)


def change_items(db, group_id, identifiers, operation):
    before, after = {}, {}
    for identifier in identifiers:
        row = db.get(StockItem, identifier)
        before[str(identifier)] = item_view(row)
        if operation == "ENTRADA":
            if row:
                conflict("Um dos bens já está vinculado ao estoque.")
            row = StockItem(bem_id=identifier, grupo_id=group_id, disponivel=True)
            db.add(row)
            after[str(identifier)] = item_view(row)
        else:
            if not row or row.grupo_id != group_id:
                conflict("Um dos bens não está vinculado a este grupo.")
            if db.get(ApprovedReservation, identifier):
                conflict("Um dos bens tem reserva aprovada.")
            if operation == "SAIDA":
                db.delete(row)
                after[str(identifier)] = None
            else:
                if not row.disponivel:
                    conflict("Um dos bens está indisponível.")
                after[str(identifier)] = item_view(row)
    return before, after


def low_notice(db, group_id):
    row = find(db, StockGroup, group_id)
    available = db.scalar(select(func.count()).select_from(StockItem).outerjoin(ApprovedReservation).where(
        StockItem.grupo_id == group_id, StockItem.disponivel, ApprovedReservation.bem_id.is_(None)
    ))
    if available < row.minimo:
        return ("Estoque abaixo do mínimo", "Um grupo tem quantidade disponível abaixo do limite configurado.")
    return None


@router.put("/registros/{identifier}/estado", dependencies=[Origin])
def transition(identifier: ReferenceID, body: StateInput, db: DB, user: CurrentUser):
    signature, event = begin(db, user, body.acao, identifier, body)
    if event:
        return event_view(event)
    row = find(db, StockRecord, identifier)
    before, previous_items, next_items = record_view(row), {}, {}
    group_id, identifiers = row.dados["grupo_id"], row.dados["bem_ids"]
    notice = None
    if body.acao == "CONFIRMAR" and row.estado == "PENDENTE" and row.tipo in {"ENTRADA", "SAIDA"}:
        active_group(db, group_id)
        previous_items, next_items = change_items(db, group_id, identifiers, row.tipo)
        row.estado = "CONFIRMADO"
    elif body.acao == "APROVAR" and row.tipo == "RESERVA" and row.estado == "PENDENTE":
        active_group(db, group_id)
        change_items(db, group_id, identifiers, "RESERVA")
        db.add_all(ApprovedReservation(bem_id=bem, registro_id=row.id) for bem in identifiers)
        row.estado = "APROVADO"
    elif body.acao == "REJEITAR" and row.tipo == "RESERVA" and row.estado == "PENDENTE":
        require_note(body)
        row.estado = "REJEITADO"
    elif body.acao == "CANCELAR" and (
        (row.estado == "PENDENTE" and row.tipo in {"RESERVA", "ENTRADA", "SAIDA"})
        or (row.estado == "APROVADO" and row.tipo == "RESERVA")
    ):
        require_note(body)
        if row.estado == "APROVADO":
            for reservation in db.scalars(select(ApprovedReservation).where(ApprovedReservation.registro_id == row.id)):
                db.delete(reservation)
        row.estado = "CANCELADO"
    elif body.acao == "TRATAR" and row.tipo == "CONFERENCIA" and row.estado == "PENDENTE":
        require_note(body)
        row.estado = "TRATADO"
    else:
        conflict("Esta ação não é permitida no estado atual.")
    db.flush()
    if row.tipo == "RESERVA":
        notice = ("Reserva atualizada", "Uma reserva mudou de estado.")
    elif body.acao == "CONFIRMAR":
        notice = low_notice(db, group_id)
    return finish(db, user, body, signature, body.acao, row.id, {**before, "bens": previous_items},
                  {**record_view(row), "bens": next_items}, record=row.id, notice=notice)


@router.put("/bens/{identifier}/disponibilidade", dependencies=[Origin])
def availability(identifier: ReferenceID, body: AvailabilityInput, db: DB, user: CurrentUser):
    action = "DISPONIBILIDADE"
    signature, event = begin(db, user, action, identifier, body)
    if event:
        return event_view(event)
    row = find(db, StockItem, identifier)
    if db.get(ApprovedReservation, identifier):
        conflict("Cancele a reserva aprovada antes de mudar a disponibilidade.")
    before = item_view(row)
    if row.disponivel == body.disponivel:
        conflict("O bem já está com essa disponibilidade.")
    row.disponivel = body.disponivel
    db.flush()
    return finish(db, user, body, signature, action, identifier, before, item_view(row),
                  notice=low_notice(db, row.grupo_id) if not row.disponivel else None)


@router.post("/historico/{identifier}/compensar", dependencies=[Origin])
def compensate(identifier: ReferenceID, body: Command, db: DB, user: CurrentUser):
    action = "COMPENSAR"
    signature, event = begin(db, user, action, identifier, body)
    if event:
        return event_view(event)
    require_note(body)
    original = find(db, StockEvent, identifier)
    if original.acao == "CONFIRMAR" and original.depois.get("tipo") in {"ENTRADA", "SAIDA"}:
        before, after = original.antes["bens"], original.depois["bens"]
    elif original.acao == "DISPONIBILIDADE":
        key = str(original.recurso_id)
        before, after = {key: original.antes}, {key: original.depois}
    else:
        conflict("Este evento não pode ser compensado.")
    if db.scalar(select(StockEvent.id).where(StockEvent.compensa_id == identifier)) is not None:
        conflict("Este evento já foi compensado.")
    for key, prior in before.items():
        asset_id = int(key)
        row = db.get(StockItem, asset_id)
        newer_event = db.scalar(select(StockEvent.id).where(
            StockEvent.id > original.id,
            (StockEvent.depois["bens"].has_key(key))
            | ((StockEvent.acao == "DISPONIBILIDADE") & (StockEvent.recurso_id == asset_id)),
        ).limit(1))
        if newer_event or item_view(row) != after[key] or db.get(ApprovedReservation, asset_id):
            conflict("O estado do bem mudou após a operação original.")
        if prior is None:
            db.delete(row)
        elif row is None:
            active_group(db, prior["grupo_id"])
            db.add(StockItem(**prior))
        else:
            row.disponivel = prior["disponivel"]
    return finish(db, user, body, signature, action, identifier, {"bens": after},
                  {"bens": before}, reversal=original.id, notice=("Correção de estoque", "Uma operação foi compensada."))


def stock_rows(db):
    return db.execute(select(StockItem, Asset.numero_patrimonio, Asset.nome, StockGroup.nome, Warehouse.nome,
                             ApprovedReservation.registro_id)
        .select_from(StockItem).join(Asset, Asset.id == StockItem.bem_id)
        .join(StockGroup, StockGroup.id == StockItem.grupo_id).join(Warehouse, Warehouse.id == StockGroup.deposito_id)
        .outerjoin(ApprovedReservation, ApprovedReservation.bem_id == StockItem.bem_id).order_by(Warehouse.nome, StockGroup.nome, Asset.numero_patrimonio))


@router.get("")
def overview(db: DB, user: CurrentUser):
    db.execute(text("SELECT pg_advisory_xact_lock_shared(73120942)"))
    deposits = db.scalars(select(Warehouse).order_by(Warehouse.nome)).all()
    groups = db.scalars(select(StockGroup).order_by(StockGroup.nome)).all()
    stock = [dict(item_view(item), numero=number, nome=name, grupo=group_name, deposito=deposit, reserva_id=reservation)
             for item, number, name, group_name, deposit, reservation in stock_rows(db)]
    totals = {row.id: 0 for row in groups}
    for item in stock:
        if item["disponivel"] and not item["reserva_id"]:
            totals[item["grupo_id"]] += 1
    records = db.scalars(select(StockRecord).where(StockRecord.estado.in_(["PENDENTE", "APROVADO"]))
                         .order_by(StockRecord.id.desc())).all()
    return {"depositos": [warehouse_view(row) for row in deposits],
            "grupos": [dict(group_view(row), disponiveis=totals[row.id]) for row in groups],
            "bens": stock, "registros": [record_view(row) for row in records]}


@router.get("/historico")
def history(db: DB, user: CurrentUser, antes_de: ReferenceID | None = None, limite: int = Query(50, ge=1, le=200)):
    statement = select(StockEvent, User.nome).join(User, User.id == StockEvent.autor_id)
    if antes_de is not None:
        statement = statement.where(StockEvent.id < antes_de)
    rows = db.execute(statement.order_by(StockEvent.id.desc()).limit(limite + 1)).all()
    return {"eventos": [dict(event_view(row), autor=author) for row, author in rows[:limite]],
            "proximo": rows[limite - 1][0].id if len(rows) > limite else None}


@router.get("/relatorio.xlsx")
def report(db: DB, user: CurrentUser):
    workbook = Workbook(write_only=True)
    rows = ((number, name, deposit, group_name, "Reservado" if reservation else
             "Disponível" if item.disponivel else "Indisponível")
            for item, number, name, group_name, deposit, reservation in stock_rows(db))
    styled_sheet(workbook, "Estoque", "SIGA · Estoque Patrimonial",
                 ("Patrimônio", "Bem", "Depósito", "Grupo", "Disponibilidade"), (20, 38, 28, 28, 23), rows)
    stream = BytesIO()
    workbook.save(stream)
    return Response(stream.getvalue(), media_type=XLSX_TYPE,
                    headers={"Content-Disposition": 'attachment; filename="estoque-patrimonial.xlsx"'})



@router.post("/importacao/previa", dependencies=[Origin])
async def preview_entries(request: Request, db: DB, user: CurrentUser, grupo_id: ReferenceID,
                          formato: Literal["xlsx", "csv"]):
    await run_in_threadpool(active_group, db, grupo_id)
    async with receive_spreadsheet(request) as (file, _):
        return await run_in_threadpool(stock_preview, db, file, formato)


@router.get("/historico.xlsx")
def export_history(db: DB, user: CurrentUser):
    return history_export(db)
