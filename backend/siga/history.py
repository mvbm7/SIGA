from datetime import datetime, time, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Response
from openpyxl import Workbook
from sqlalchemy import func, select

from .auth import CurrentUser, DB, now
from .models import History, User
from .excel import XLSX_TYPE, styled_sheet

router = APIRouter(prefix="/historico")
LOCAL = ZoneInfo("America/Fortaleza")
OPERATIONS = {"INCLUSAO": "Cadastro patrimonial", "EDICAO": "Edição patrimonial"}


def windows(instant):
    today = instant.astimezone(LOCAL).date()
    month = today.replace(day=1)
    previous = (month - timedelta(days=1)).replace(day=1)
    return tuple(datetime.combine(day, time.min, LOCAL) for day in (
        today - timedelta(days=1), today + timedelta(days=1), previous, month,
    ))


def entries(start, end, asset_id=None):
    statement = select(History, User.nome).join(User, History.autor_id == User.id).where(
        History.ocorrido_em >= start, History.ocorrido_em < end,
    )
    return statement.where(History.bem_id == asset_id) if asset_id is not None else statement


def describe(event, name):
    return {"id": event.id, "bem_id": event.bem_id, "autor": name,
            "numero_patrimonio": event.depois["numero_patrimonio"], "acao": OPERATIONS[event.operacao],
            "campos": event.campos, "ocorrido_em": event.ocorrido_em.astimezone(LOCAL)}


@router.get("")
def recent(db: DB, user: CurrentUser, bem_id: int | None = None, lote_id: int | None = None,
           pagina: int = Query(1, ge=1, le=1000000)):
    instant = now()
    start, end, _, _ = windows(instant)
    query = entries(start, end, bem_id)
    if lote_id is not None:
        query = query.where(History.lote_id == lote_id)
    rows = db.execute(query.order_by(History.ocorrido_em.desc(), History.id.desc())
                      .offset((pagina - 1) * 20).limit(20))
    return {"itens": [describe(event, name) for event, name in rows],
            "total": db.scalar(select(func.count()).select_from(query.subquery())),
            "exportacao_disponivel": instant.astimezone(LOCAL).day <= 3}


@router.get("/mensal")
def monthly(db: DB, user: CurrentUser):
    instant = now()
    if instant.astimezone(LOCAL).day > 3:
        raise HTTPException(403, "Exportação disponível do 1º ao 3º dia do mês.")
    _, _, start, end = windows(instant)
    workbook = Workbook(write_only=True)
    workbook.properties.title = f"SIGA · Histórico cadastral {start:%m/%Y}"
    workbook.properties.creator = "SIGA"
    header = ["Patrimônio", "Usuário", "Ação", "Data", "Hora", "Campos alterados"]

    def rows():
        for event, name in db.execute(entries(start, end).order_by(History.ocorrido_em, History.id)
                                      .execution_options(yield_per=500)):
            entry = describe(event, name)
            when = entry["ocorrido_em"]
            yield (entry["numero_patrimonio"], name, entry["acao"], when.date(), when.time(),
                   ", ".join(event.campos))

    styled_sheet(workbook, "Histórico cadastral", f"SIGA · Histórico cadastral · {start:%m/%Y}",
                 header, [24, 32, 29, 16, 16, 64], rows())
    stream = BytesIO()
    workbook.save(stream)
    return Response(stream.getvalue(),
                    media_type=XLSX_TYPE,
                    headers={"Content-Disposition": f'attachment; filename="historico-{start:%Y-%m}.xlsx"',
                             "Cache-Control": "no-store"})
