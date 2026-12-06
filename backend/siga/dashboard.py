from collections import defaultdict
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from .audit import AuditCheckEvent
from .assets import filter_assets
from .auth import CurrentUser, DB
from .models import Asset, Building, Category, History, ImportBatch, Sector
from .schemas import DatabaseText

router = APIRouter()


@router.get("/dashboard")
def dashboard(db: DB, user: CurrentUser, categoria_id: int | None = None,
              setor_id: int | None = None, predio_id: int | None = None,
              estado_conservacao: Annotated[DatabaseText | None, Query(max_length=160)] = None):
    filters = filter_assets(categoria_id, setor_id, predio_id, estado_conservacao)
    return indicators(db, filters)


def indicators(db, filters):
    total, value, informed = db.execute(select(
        func.count(Asset.id), func.sum(Asset.valor_aquisicao), func.count(Asset.valor_aquisicao),
    ).where(*filters)).one()
    groups = {}
    for key, attribute, reference in [
        ("categorias", Asset.categoria_id, Category), ("setores", Asset.setor_id, Sector),
        ("predios", Asset.predio_id, Building), ("conservacao", Asset.estado_conservacao, None),
    ]:
        label = reference.nome if reference else attribute
        count = func.count(Asset.id)
        stmt = select(attribute, label, count).select_from(Asset)
        if reference:
            stmt = stmt.outerjoin(reference, attribute == reference.id)
        rows = db.execute(stmt.where(*filters).group_by(attribute, label).order_by(count.desc(), label))
        groups[key] = [{"chave": ref, "nome": name or "Não informado", "total": number,
                        "percentual": round(100 * number / total, 2), "ausente": ref is None}
                       for ref, name, number in rows]
    month = func.to_char(func.timezone("America/Fortaleza", Asset.criado_em), "YYYY-MM")
    evolution = db.execute(select(month, func.count(Asset.id)).where(*filters).group_by(month).order_by(month))
    discarded = func.lower(func.btrim(Asset.situacao)) == "descartado"
    return {
        "descartados": db.scalar(select(func.count(Asset.id)).where(*filters, discarded)),
        "atividade": team_activity(db),
        "total": total, "valor_aquisicao": str(value) if value is not None else None,
        "sem_valor": total - informed,
        "categorias": sum(not group["ausente"] for group in groups["categorias"]),
        "setores": sum(not group["ausente"] for group in groups["setores"]),
        "distribuicoes": groups,
        "evolucao": [{"nome": month_name, "total": number} for month_name, number in evolution],
    }


def team_activity(db):
    months = defaultdict(lambda: {"cadastros": 0, "edicoes": 0, "planilhas": 0, "bens_importados": 0, "conferencias": 0})
    event_month = func.to_char(func.timezone("America/Fortaleza", History.ocorrido_em), "YYYY-MM")
    for key, operation, count in db.execute(select(event_month, History.operacao, func.count())
                                            .group_by(event_month, History.operacao)):
        months[key]["cadastros" if operation == "INCLUSAO" else "edicoes"] = count
    batch_month = func.to_char(func.timezone("America/Fortaleza", ImportBatch.confirmado_em), "YYYY-MM")
    for key, count, assets in db.execute(select(batch_month, func.count(), func.sum(ImportBatch.quantidade))
                                         .group_by(batch_month)):
        months[key]["planilhas"] = count
        months[key]["bens_importados"] = assets
    audit_month = func.to_char(func.timezone("America/Fortaleza", AuditCheckEvent.ocorrido_em), "YYYY-MM")
    for key, count in db.execute(select(audit_month, func.count())
                                 .group_by(audit_month)):
        months[key]["conferencias"] = count
    return [{"mes": key, **months[key]} for key in sorted(months)]
