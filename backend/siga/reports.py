from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from typing import Annotated, Literal
from xml.sax.saxutils import escape

from fastapi import APIRouter, Query, Response
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from .assets import filter_assets
from .auth import CurrentUser, DB, now
from .config import demo
from .dashboard import indicators
from .excel import BRL, MONTH, PERCENT, XLSX_TYPE, styled_sheet
from .history import LOCAL
from .models import Building, Category, Sector
from .schemas import DatabaseText

router = APIRouter(prefix="/relatorios")
GROUPS = {"categorias": "Categoria", "setores": "Setor", "predios": "Prédio", "conservacao": "Conservação"}
PDF_TYPE = "application/pdf"


def sections(data, scope):
    return [
        ("Resumo", ["Indicador", "Resultado"], [
            ("Ambiente", "Demonstração · dados fictícios" if demo else "SIGA"),
            ("Gerado em", now().astimezone(LOCAL).strftime("%d/%m/%Y %H:%M")),
            *scope,
            ("Bens no recorte", data["total"]),
            ("Valor de aquisição (BRL)", Decimal(data["valor_aquisicao"]) if data["valor_aquisicao"] else "Não informado"),
            ("Bens sem valor informado", data["sem_valor"]),
            ("Bens em situação Descartado", data["descartados"]),
        ]),
        ("Distribuição", ["Dimensão", "Grupo", "Bens", "% do recorte"], [
            (GROUPS[key], point["nome"], point["total"], point["percentual"])
            for key, points in data["distribuicoes"].items() for point in points
        ]),
        ("Cadastros por mês", ["Mês", "Bens cadastrados"], [
            (point["nome"], point["total"]) for point in data["evolucao"]
        ]),
        ("Atividade da equipe", ["Mês", "Cadastros", "Edições", "Planilhas", "Bens importados", "Conferências"], [
            tuple(row[key] for key in ("mes", "cadastros", "edicoes", "planilhas", "bens_importados", "conferencias"))
            for row in data["atividade"]
        ]),
    ]


def xlsx_report(stream, content):
    workbook = Workbook(write_only=True)
    workbook.properties.title = "SIGA · Relatório patrimonial"
    workbook.properties.creator = "SIGA"
    for title, header, rows in content:
        if title == "Resumo":
            widths = [33, 52]
            typed = [(label, datetime.strptime(value, "%d/%m/%Y %H:%M") if label == "Gerado em" else value)
                     for label, value in rows]
            def formats(row, column):
                return BRL if column == 1 and isinstance(row[1], Decimal) else None
        elif title == "Distribuição":
            widths = [23, 50, 14, 18]
            typed = [(dimension, name, count, Decimal(str(share)) / 100) for dimension, name, count, share in rows]
            def formats(row, column):
                return PERCENT if column == 3 else None
        else:
            widths = [16, *[20] * (len(header) - 1)]
            typed = [(date.fromisoformat(month + "-01"), *values) for month, *values in rows]
            def formats(row, column):
                return MONTH if column == 0 else None
        styled_sheet(workbook, title, f"SIGA · {title}", header, widths, typed, formats)
    workbook.save(stream)

def pdf_report(stream, content):
    doc = SimpleDocTemplate(stream, title="SIGA - Relatório patrimonial")
    styles = getSampleStyleSheet()
    story = [Paragraph("SIGA · Relatório patrimonial", styles["Title"]),
             Paragraph("A atividade mensal é o total da equipe. O descarte representa a situação cadastral atual.",
                       styles["Normal"])]
    for title, header, rows in content:
        story.extend([Spacer(1, 14), Paragraph(escape(title), styles["Heading2"])])
        if not rows:
            story.append(Paragraph("Sem registros para este recorte.", styles["Normal"]))
            continue
        table = LongTable([[Paragraph(escape(str(value)), styles["Normal"]) for value in row]
                           for row in [header, *rows]], colWidths=[doc.width / len(header)] * len(header), repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
            ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.HexColor("#1D4ED8")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(table)
    doc.build(story)


@router.get("/patrimonio/{formato}")
def export(formato: Literal["xlsx", "pdf"], db: DB, user: CurrentUser,
           categoria_id: int | None = None, setor_id: int | None = None, predio_id: int | None = None,
           estado_conservacao: Annotated[DatabaseText | None, Query(max_length=160)] = None):
    filters = filter_assets(categoria_id, setor_id, predio_id, estado_conservacao)
    scope = []
    for title, model, key in (("Categoria", Category, categoria_id), ("Setor", Sector, setor_id),
                              ("Prédio", Building, predio_id)):
        reference = db.get(model, key) if key is not None else None
        scope.append((title, reference.nome if reference else "Todos" if key is None else "Sem correspondência"))
    scope.append(("Conservação", estado_conservacao or "Todos"))
    content = sections(indicators(db, filters), scope)
    stream = BytesIO()
    if formato == "xlsx":
        xlsx_report(stream, content)
    else:
        pdf_report(stream, content)
    return Response(stream.getvalue(), media_type=XLSX_TYPE if formato == "xlsx" else PDF_TYPE,
                    headers={"Content-Disposition": f'attachment; filename="siga-patrimonio.{formato}"',
                             "Cache-Control": "no-store"})
