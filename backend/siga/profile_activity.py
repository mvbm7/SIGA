from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import String, case, cast, func, literal, or_, select, true, union_all

from .audit import AuditCheckEvent, AuditLifecycleEvent, AuditSession
from .auth import CurrentUser, DB, now
from .conquests_models import Contribution, ConquestEvent
from .duplicates import ReviewEvent
from .models import Building, Category, History, ImportBatch, Sector
from .schemas import DatabaseText, ReferenceID
from .spreadsheets import ProcessSpreadsheet
from .stock_models import StockEvent

router = APIRouter(prefix="/usuarios/me")
ZONE = ZoneInfo("America/Fortaleza")
Period = Literal["hoje", "semana", "mes", "30", "90", "ano", "personalizado"]
Source = Literal["patrimonio", "estoque", "auditoria", "conquistas", "planilhas", "duplicidades"]
Status = Literal["VALIDADA", "PENDENTE", "REJEITADA", "INVALIDADA"]
ACTION_TITLES = {
    "INCLUSAO": "Cadastro de bem", "EDICAO": "Edição de bem", "IMPORTACAO": "Importação de bens",
    "ENVIO": "Envio de planilha", "ABERTURA": "Abertura de auditoria", "CONCLUSAO": "Conclusão de auditoria",
    "CONFERENCIA": "Conferência", "REABERTURA": "Reabertura de auditoria", "APROVACAO": "Aprovação de inspeção",
    "ENTRADA": "Registro de entrada", "SAIDA": "Registro de saída", "RESERVA": "Solicitação de reserva",
    "CONFIRMAR": "Confirmação de operação", "APROVAR": "Aprovação de reserva", "CANCELAR": "Cancelamento",
    "REJEITAR": "Rejeição de reserva", "TRATAR": "Tratamento de pendência", "COMPENSAR": "Compensação",
    "DEPOSITO": "Alteração de depósito", "GRUPO": "Alteração de grupo", "DISPONIBILIDADE": "Alteração de disponibilidade",
    "CONFIRMADA": "Duplicidade confirmada", "CORRIGIDA": "Duplicidade corrigida",
}



def window(period, start, end):
    today = now().astimezone(ZONE).date()
    starts = {"hoje": today, "semana": today - timedelta(days=today.weekday()),
              "mes": today.replace(day=1), "30": today - timedelta(days=29),
              "90": today - timedelta(days=89), "ano": today.replace(month=1, day=1)}
    first, last = (start, end) if period == "personalizado" else (starts[period], today)
    if not first or not last or first > last or first.year < 1900 or last.year > 9998 or (last - first).days > 366:
        raise HTTPException(422, "Informe um período válido de até 367 dias.")
    return datetime.combine(first, time.min, ZONE), datetime.combine(last + timedelta(days=1), time.min, ZONE)


def source_row(table, timestamp, action, reference, source, owner, user, asset=None, status=None):
    id_value = table.id
    return select(timestamp.label("data"), action.label("acao"), reference.label("referencia"),
                  literal(source).label("origem"), id_value.label("id"),
                  (asset if asset is not None else literal(None, type_=History.bem_id.type)).label("bem"),
                  (status if status is not None else literal(None, type_=String)).label("situacao")
                  ).where(owner == user.id)


def personal_events(user):
    rows = [
        source_row(History, History.ocorrido_em, History.operacao, History.bem_id, "patrimonio",
                   History.autor_id, user, History.bem_id),
        source_row(ImportBatch, ImportBatch.confirmado_em, literal("IMPORTACAO"), ImportBatch.id,
                   "planilhas", ImportBatch.autor_id, user),
        source_row(ProcessSpreadsheet, ProcessSpreadsheet.enviada_em, literal("ENVIO"), ProcessSpreadsheet.id,
                   "planilhas", ProcessSpreadsheet.autor_id, user),
        source_row(StockEvent, StockEvent.ocorrido_em, StockEvent.acao, StockEvent.recurso_id,
                   "estoque", StockEvent.autor_id, user, status=StockEvent.depois["estado"].as_string()),
        source_row(ReviewEvent, ReviewEvent.ocorrido_em, ReviewEvent.acao, ReviewEvent.suspeita_id,
                   "duplicidades", ReviewEvent.autor_id, user),
        source_row(ConquestEvent, ConquestEvent.ocorrido_em, ConquestEvent.acao, ConquestEvent.id,
                   "conquistas", ConquestEvent.autor_id, user),
    ]
    if user.perfil == "TITULAR":
        rows.extend([
            source_row(AuditSession, AuditSession.aberta_em, literal("ABERTURA"), AuditSession.id, "auditoria",
                       AuditSession.titular_id, user, status=AuditSession.status),
            source_row(AuditSession, AuditSession.encerrada_em, literal("CONCLUSAO"), AuditSession.id, "auditoria",
                       AuditSession.titular_id, user, status=AuditSession.status).where(AuditSession.status == "CONCLUIDA"),
            source_row(AuditCheckEvent, AuditCheckEvent.ocorrido_em, literal("CONFERENCIA"),
                       AuditCheckEvent.sessao_id, "auditoria", AuditCheckEvent.conferente_id, user, AuditCheckEvent.bem_id),
            source_row(AuditLifecycleEvent, AuditLifecycleEvent.ocorrido_em, AuditLifecycleEvent.acao,
                       AuditLifecycleEvent.sessao_id, "auditoria", AuditLifecycleEvent.autor_id, user),
        ])
    return union_all(*rows).subquery()


@router.get("/atividades")
def activities(db: DB, user: CurrentUser, origem: Source | None = None, q: DatabaseText = Query("", max_length=100),
               acao: DatabaseText | None = Query(None, max_length=30), pagina: int = Query(1, ge=1, le=20000),
               ordem: Literal["recentes", "antigas"] = "recentes", limite: int = Query(20, ge=1, le=50),
               inicio: date | None = None, fim: date | None = None,
               categoria_id: ReferenceID | None = None, predio_id: ReferenceID | None = None,
               setor_id: ReferenceID | None = None):
    if limite not in (10, 20, 50):
        raise HTTPException(422, "Escolha 10, 20 ou 50 registros por página.")
    events = personal_events(user)
    title = case(ACTION_TITLES, value=events.c.acao,
                 else_=func.replace(func.lower(events.c.acao), "_", " "))
    statement = select(events, title.label("titulo"))
    if inicio and fim:
        start, end = window("personalizado", inicio, fim)
        statement = statement.where(events.c.data >= start, events.c.data < end)
    if origem == "patrimonio":
        dimensions = [(key, value) for key, value in (
            ("categoria_id", categoria_id), ("predio_id", predio_id), ("setor_id", setor_id),
        ) if value is not None]
        if dimensions:
            revisions = select(History.id).where(History.autor_id == user.id, *(
                History.depois[key].as_integer() == value for key, value in dimensions
            ))
            statement = statement.where(events.c.id.in_(revisions))
    if origem:
        statement = statement.where(events.c.origem == origem)
    if acao:
        statement = statement.where(events.c.acao == acao)
    if q.strip():
        statement = statement.where(or_(title.icontains(q.strip(), autoescape=True),
                                        events.c.acao.icontains(q.strip(), autoescape=True),
                                        cast(events.c.referencia, String).contains(q.strip(), autoescape=True)))
    order = events.c.data.desc() if ordem == "recentes" else events.c.data.asc()
    rows = db.execute(statement.order_by(order, events.c.origem, events.c.id.desc())
                      .offset((pagina - 1) * limite).limit(limite + 1)).mappings().all()
    return {"itens": [dict(row) for row in rows[:limite]], "mais": len(rows) > limite}


@router.get("/desempenho")
def performance(
    db: DB, user: CurrentUser, periodo: Period = "mes", inicio: date | None = None, fim: date | None = None,
    categoria_id: ReferenceID | None = None, predio_id: ReferenceID | None = None, setor_id: ReferenceID | None = None,
    tipo: Literal["INCLUSAO", "EDICAO"] | None = None, situacao: Status | None = None,
):
    start, end = window(periodo, inicio, fim)
    earliest = start - (end - start)
    month = end - start > timedelta(days=100)
    bucket = "YYYY-MM" if month else "YYYY-MM-DD"
    stmt = select(History).where(History.autor_id == user.id)
    for column, value in (("categoria_id", categoria_id), ("predio_id", predio_id), ("setor_id", setor_id)):
        if value is not None:
            stmt = stmt.where(History.depois[column].as_integer() == value)
    if tipo:
        stmt = stmt.where(History.operacao == tipo)
    history = stmt.subquery()
    date_filter = (history.c.ocorrido_em >= start, history.c.ocorrido_em < end)
    history_count = dict(db.execute(select(history.c.operacao, func.count(func.distinct(history.c.bem_id)))
                                    .where(*date_filter).group_by(history.c.operacao)).all())
    prior_count = db.scalar(select(func.count()).select_from(history).where(
        history.c.ocorrido_em >= earliest, history.c.ocorrido_em < start))
    date_label = func.to_char(func.timezone(str(ZONE), history.c.ocorrido_em), bucket)
    evolution = db.execute(select(date_label, func.count()).where(*date_filter)
                           .group_by(date_label).order_by(date_label)).all()
    dimensions = {}
    for key, table in (("categorias", Category), ("setores", Sector), ("predios", Building)):
        name = func.coalesce(table.nome, "Não informado")
        column = {Category: "categoria_id", Sector: "setor_id", Building: "predio_id"}[table]
        rows = db.execute(select(name, func.count()).select_from(history)
                          .outerjoin(table, history.c.depois[column].as_integer() == table.id)
                          .where(*date_filter).group_by(name).order_by(func.count().desc(), name))
        dimensions[key] = [{"nome": label, "total": count} for label, count in rows]
    categories, sectors = db.execute(select(
        func.count(func.distinct(history.c.depois["categoria_id"].as_integer())),
        func.count(func.distinct(history.c.depois["setor_id"].as_integer())),
    ).where(*date_filter)).one()
    contributions = select(Contribution.tipo, Contribution.status, func.count()).join(
        history, history.c.id == Contribution.historico_id
    ).where(Contribution.usuario_id == user.id, *date_filter)
    if situacao:
        contributions = contributions.where(Contribution.status == situacao)
    contribution_rows = db.execute(contributions.group_by(Contribution.tipo, Contribution.status)).all()

    events = personal_events(user)
    related = db.execute(select(events.c.origem, events.c.acao, func.count())
                         .where(events.c.origem.in_(("estoque", "duplicidades", "auditoria")),
                                events.c.data >= start, events.c.data < end)
                         .group_by(events.c.origem, events.c.acao)).all()
    totals = {"estoque": {}, "duplicidades": {}}
    if user.perfil == "TITULAR":
        totals["auditoria"] = {}
    for origin, action, count in related:
        totals[origin][action] = count
    movement_ids = func.jsonb_array_elements_text(StockEvent.depois["dados"]["bem_ids"]).table_valued("value").lateral()
    involved = db.scalar(select(func.count(func.distinct(movement_ids.c.value)))
                         .select_from(StockEvent).join(movement_ids, true()).where(
        StockEvent.autor_id == user.id, StockEvent.ocorrido_em >= start, StockEvent.ocorrido_em < end,
        StockEvent.acao.in_(("ENTRADA", "SAIDA", "RESERVA", "CONFIRMAR")),
    ))
    stock_bucket = func.to_char(func.timezone(str(ZONE), StockEvent.ocorrido_em), bucket)
    stock_evolution = db.execute(select(stock_bucket, func.count()).where(
        StockEvent.autor_id == user.id, StockEvent.ocorrido_em >= start, StockEvent.ocorrido_em < end,
        StockEvent.registro_id.is_not(None),
    ).group_by(stock_bucket).order_by(stock_bucket)).all()
    return {"inicio": start.date(), "fim": (end - timedelta(days=1)).date(),
            "patrimonio": {"cadastrados": history_count.get("INCLUSAO", 0), "atualizados": history_count.get("EDICAO", 0),
                           "categorias": categories, "setores": sectors},
            "origens": totals, "bens_estoque": involved,
            "operacoes": sum(count for _, count in evolution), "anterior": prior_count,
            "evolucao": [{"nome": label, "total": count} for label, count in evolution],
            "evolucao_estoque": [{"nome": label, "total": count} for label, count in stock_evolution],
            "distribuicoes": dimensions,
            "contribuicoes": [{"tipo": kind, "situacao": status, "total": count}
                              for kind, status, count in contribution_rows]}
