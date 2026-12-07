from collections import Counter
from io import BytesIO
from typing import Literal

from fastapi import HTTPException, Response
from openpyxl import Workbook
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select

from . import assets, audit, conquests, duplicates, history
from .excel import XLSX_TYPE, styled_sheet
from .intelligence import MAX_FACTS, facts_for, normalize
from .models import Asset
from .schemas import ReferenceID, ShortText
from .search import ACCENTS, FOLDED
from .stock_models import ApprovedReservation, StockGroup, StockItem

Tool = Literal["indicadores", "patrimonios", "ficha", "referencias", "estoque", "duplicidades", "auditoria", "conquistas", "historico"]


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ferramenta: Tool
    termo: ShortText | None = None
    fabricante: ShortText | None = None
    conservacao: Literal["bom", "regular", "ruim"] | None = None
    bem_id: ReferenceID | None = None
    categoria_id: ReferenceID | None = None
    setor_id: ReferenceID | None = None
    predio_id: ReferenceID | None = None


TOOLS = {
    "indicadores": ("Indicadores patrimoniais", "/relatorios"),
    "patrimonios": ("Busca de patrimônios", "/patrimonios"),
    "ficha": ("Ficha patrimonial", "/patrimonios"),
    "referencias": ("Referências cadastradas", "/patrimonios"),
    "estoque": ("Estoque patrimonial", "/estoque"),
    "duplicidades": ("Qualidade cadastral", "/patrimonios/duplicidades"),
    "auditoria": ("Auditorias visíveis", "/auditoria"),
    "conquistas": ("Meu desempenho", "/perfil?aba=conquistas"),
    "historico": ("Histórico cadastral", "/historico"),
}


def read_tool(db, user, args, question):
    kind = args.ferramenta
    if kind == "indicadores":
        scope, facts = facts_for(db, question, explicit={
            key: value for key, value in (("categoria_id", args.categoria_id), ("setor_id", args.setor_id),
                                         ("predio_id", args.predio_id)) if value is not None
        }, manufacturer=args.fabricante, condition=args.conservacao)
        return [fact.rendered() for fact in facts[:MAX_FACTS]], scope, facts[:MAX_FACTS]
    if kind == "patrimonios":
        data = assets.list_assets(db, user, q=args.termo or "", categoria_id=args.categoria_id, setor_id=args.setor_id,
                                 predio_id=args.predio_id, pagina=1, limite=20)
        return ([{"rotulo": item.nome, "valor": item.numero_patrimonio, "unidade": "texto",
                  "destino": f"/patrimonios/{item.id}"} for item in data["itens"]],
                [f"{data['total']} correspondências · até 20 exibidas"], [])
    if kind == "ficha":
        if args.bem_id is None:
            raise ValueError("Informe o identificador da ficha para consultar.")
        item = assets.get_asset(db, args.bem_id)
        return [{"rotulo": label, "valor": value, "unidade": "texto", "destino": f"/patrimonios/{item.id}"}
                for label, value in (("Patrimônio", item.numero_patrimonio), ("Nome", item.nome),
                                     ("Conservação", item.estado_conservacao), ("Situação", item.situacao))], [], []
    if kind == "referencias":
        references = assets.references(db, user)
        return render_count({label: len(references[key]) for key, label in (
            ("categoria_id", "Categorias"), ("predio_id", "Prédios"), ("setor_id", "Setores"), ("sala_id", "Salas"),
        )}), [], []
    if kind == "estoque":
        filters = [func.translate(func.lower(Asset.nome), ACCENTS, FOLDED).contains(
            normalize(args.termo), autoescape=True)] if args.termo else []
        filters.extend(assets.filter_assets(args.categoria_id, args.setor_id, args.predio_id))
        if args.fabricante:
            filters.append(Asset.fabricante.icontains(args.fabricante, autoescape=True))
        if args.conservacao:
            filters.append(func.lower(func.btrim(Asset.estado_conservacao)) == args.conservacao)
        stock = StockItem.__table__.join(Asset, Asset.id == StockItem.bem_id).outerjoin(ApprovedReservation)
        linked, available, reserved = db.execute(select(
            func.count(StockItem.bem_id), func.count(StockItem.bem_id).filter(StockItem.disponivel, ApprovedReservation.bem_id.is_(None)),
            func.count(ApprovedReservation.bem_id),
        ).select_from(stock).where(*filters)).one()
        results = render_count({"Vinculados": linked, "Disponíveis": available, "Reservados": reserved}, "bens")
        if not filters:
            count = (select(func.count(StockItem.bem_id)).outerjoin(ApprovedReservation)
                     .where(StockItem.grupo_id == StockGroup.id, StockItem.disponivel, ApprovedReservation.bem_id.is_(None))
                     .correlate(StockGroup).scalar_subquery())
            groups = db.execute(select(StockGroup.nome, count, StockGroup.minimo)
                                .where(StockGroup.ativo, count < StockGroup.minimo)
                                .order_by(StockGroup.nome).limit(20))
            results.extend({"rotulo": f"{name} · estoque mínimo {minimum}", "valor": actual, "unidade": "bens"}
                           for name, actual, minimum in groups)
        scope = [part for part in (args.termo, f"Fabricante: {args.fabricante}" if args.fabricante else None,
                                   f"Conservação: {args.conservacao}" if args.conservacao else None) if part]
        return results, scope, []
    if kind == "duplicidades":
        result = duplicates.indicators(db, user)
        return render_count({key: result[key] for key in ("pendentes", "confirmadas", "corrigidas")}), [], []
    if kind == "auditoria":
        result = audit.list_sessions(db, user, pagina=1)
        return [{"rotulo": item["titulo"], "valor": item["status"], "unidade": "texto",
                 "destino": f"/auditoria?sessao={item['id']}"} for item in result["itens"]], ["Primeira página autorizada"], []
    if kind == "conquistas":
        result = conquests.summary(db, user)
        return render_count({"XP válidos": result["xp"], "Nível": result["nivel"],
                             "XP para próximo nível": result["faltam"]}, "unidades"), [], []
    # The authorized historical window and role checks remain in the existing service.
    result = history.recent(db=db, user=user, bem_id=args.bem_id, pagina=1)
    return [{"rotulo": item["acao"], "valor": item["numero_patrimonio"], "unidade": "texto",
             "destino": f"/patrimonios/{item['bem_id']}"} for item in result["itens"]], ["Janela do histórico disponível"], []


def render_count(values, unit="registros"):
    return [{"rotulo": label, "valor": value, "unidade": unit} for label, value in values.items()]


def compare_sheet(db, sheets):
    rows = []
    for sheet in sheets:
        columns = {normalize(value).replace(" ", "_"): index for index, value in enumerate(sheet["colunas"])}
        key = next((columns[name] for name in ("numero_patrimonio", "patrimonio", "numero_patrimonial") if name in columns), None)
        if key is None:
            continue
        candidates = [(number, (row[key] if len(row) > key else "").strip(), row)
                      for number, row in sheet["dados"]]
        counts = Counter(code for _, code, _ in candidates if code)
        lookup = {asset.numero_patrimonio: asset for asset in db.scalars(
            select(Asset).where(Asset.numero_patrimonio.in_([code for code in counts if len(code) <= 80])))}
        for number, code, row in candidates:
            asset = lookup.get(code)
            evidence = []
            if not code or len(code) > 80:
                classification = "Registro inválido"
            elif counts[code] > 1:
                classification = "Correspondência ambígua no arquivo"
            elif not asset:
                classification = "Registro não localizado"
            else:
                for field in ("nome", "descricao", "fabricante", "modelo", "numero_serie", "estado_conservacao",
                              "responsavel", "data_aquisicao", "valor_aquisicao", "categoria_id", "predio_id", "setor_id", "sala_id"):
                    position = columns.get(field)
                    if position is None or position >= len(row):
                        continue
                    actual = getattr(asset, field)
                    incoming = row[position].strip()
                    if incoming and incoming != (str(actual) if actual is not None else ""):
                        evidence.append(f"{field}: arquivo «{incoming}», SIGA «{actual or ''}»")
                classification = "Correspondência com divergências" if evidence else "Correspondência exata nos campos informados"
            rows.append({"aba": sheet["nome"], "linha": number, "patrimonio": code, "classificacao": classification,
                         "evidencia": " · ".join(evidence), "bem_id": asset.id if asset else None})
            if len(rows) > 2000:
                raise ValueError("Selecione uma planilha com até 2.000 registros comparáveis.")
    if not rows:
        raise ValueError("A planilha precisa ter uma coluna de número patrimonial e linhas de dados.")
    return rows


def comparison_file(results):
    workbook = Workbook(write_only=True)
    fields = ("aba", "linha", "patrimonio", "classificacao", "evidencia")
    styled_sheet(workbook, "Comparação", "SIGA · Comparação patrimonial",
                 ("Aba", "Linha", "Patrimônio", "Classificação", "Evidências"), (24, 12, 24, 44, 72),
                 ([row[field] for field in fields] for row in results))
    stream = BytesIO()
    workbook.save(stream)
    return Response(stream.getvalue(), media_type=XLSX_TYPE, headers={
        "Content-Disposition": "attachment; filename=siga-comparacao.xlsx", "Cache-Control": "no-store",
    })
