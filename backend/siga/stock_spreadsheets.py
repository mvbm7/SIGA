from csv import Error as CSVError
from tempfile import TemporaryFile
from unicodedata import normalize
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import func, select

from .excel import XLSX_TYPE, styled_sheet
from .imports import MAX_ROWS, worksheet_rows
from .models import Asset, User
from .stock_models import StockEvent, StockItem

FORTALEZA = ZoneInfo("America/Fortaleza")
LABELS = {
    "ENTRADA": "Entrada", "SAIDA": "Saída", "RESERVA": "Reserva", "CONFERENCIA": "Conferência",
    "PENDENTE": "Pendente", "APROVADO": "Aprovado", "CONFIRMADO": "Confirmado",
    "CANCELADO": "Cancelado", "REJEITADO": "Rejeitado", "TRATADO": "Tratado",
    "CONFIRMAR": "Confirmação", "APROVAR": "Aprovação", "CANCELAR": "Cancelamento",
    "REJEITAR": "Rejeição", "TRATAR": "Tratamento", "DEPOSITO": "Depósito", "GRUPO": "Grupo",
    "DISPONIBILIDADE": "Disponibilidade", "COMPENSAR": "Compensação",
}


def stock_preview(db, file, extension):
    columns = {"patrimonio", "numeropatrimonio", "numeropatrimonial", "nopatrimonio", "nopatrimonial",
               "npatrimonio", "npatrimonial", "tombamento"}
    numbered = {}
    errors = []
    rows = worksheet_rows(file, extension)
    try:
        header = next(rows, [])
        start = 2
        if header and header[0] == "SIGA · Estoque Patrimonial":
            header = next(rows, [])
            start = 3
        indexes = [index for index, name in enumerate(header) if isinstance(name, str) and
                   "".join(char for char in normalize("NFKD", name.casefold()) if char.isalnum()) in columns]
        if len(indexes) != 1:
            raise HTTPException(422, "Identifique uma única coluna com o cabeçalho Número patrimonial.")
        column = indexes[0]
        for line, values in enumerate(rows, start):
            if line >= start + MAX_ROWS:
                raise HTTPException(422, f"A planilha deve ter até {MAX_ROWS} linhas de dados.")
            if not any(value not in (None, "") for value in values):
                continue
            value = values[column] if column < len(values) else None
            if not isinstance(value, str) or not value.strip():
                errors.append({"linha": line, "mensagem": "Informe o número patrimonial como texto."})
                continue
            value = value.strip()
            if len(value) > 80 or any(ord(char) < 32 for char in value):
                errors.append({"linha": line, "mensagem": "Número patrimonial inválido."})
            elif value in numbered:
                errors.append({"linha": line, "mensagem": "Número patrimonial repetido na planilha."})
            else:
                numbered[value] = line
    except (CSVError, UnicodeError, ValueError, TypeError, IndexError, KeyError, BadZipFile, ParseError, InvalidFileException):
        raise HTTPException(422, "Arquivo inválido. Use XLSX ou CSV em UTF-8.") from None
    finally:
        rows.close()

    if not numbered and not errors:
        raise HTTPException(422, "Nenhum patrimônio encontrado na planilha.")
    found = {asset.numero_patrimonio: (asset, linked) for asset, linked in db.execute(
        select(Asset, StockItem.bem_id).outerjoin(StockItem, StockItem.bem_id == Asset.id)
        .where(Asset.numero_patrimonio.in_(numbered))
    )}
    items = []
    for number, line in numbered.items():
        record = found.get(number)
        if record is None:
            errors.append({"linha": line, "mensagem": f"Patrimônio {number} não cadastrado no SIGA."})
        elif record[1] is not None:
            errors.append({"linha": line, "mensagem": f"Patrimônio {number} já vinculado ao estoque."})
        else:
            asset = record[0]
            items.append({"id": asset.id, "numero_patrimonio": asset.numero_patrimonio, "nome": asset.nome})
    return {"itens": items, "erros": sorted(errors, key=lambda error: error["linha"])}


def history_export(db):
    watermark = db.scalar(select(func.max(StockEvent.id))) or 0
    statement = (select(StockEvent, User.nome).join(User, User.id == StockEvent.autor_id)
                 .where(StockEvent.id <= watermark).order_by(StockEvent.id.desc()).execution_options(yield_per=100))

    def event_rows():
        with db.execute(statement) as result:
            for event, author in result:
                yield (event.id, event.ocorrido_em.astimezone(FORTALEZA).replace(tzinfo=None),
                       author, LABELS.get(event.acao, event.acao), event.registro_id, event.compensa_id,
                       event.justificativa)

    def details_rows():
        with db.execute(statement) as result:
            for event, _ in result:
                before, after = event.antes or {}, event.depois
                for key, label in (("nome", "Nome"), ("localizacao", "Localização"), ("ativo", "Ativo"),
                                   ("deposito_id", "Depósito (ID)"), ("minimo", "Estoque mínimo"),
                                   ("tipo", "Tipo de operação"), ("estado", "Situação"),
                                   ("grupo_id", "Grupo (ID)"), ("disponivel", "Disponibilidade")):
                    if key in before or key in after:
                        yield event.id, label, display(before.get(key)), display(after.get(key))
                previous_data, next_data = before.get("dados", {}), after.get("dados", {})
                for key, label in (("grupo_id", "Grupo (ID)"), ("bem_ids", "Bens da operação (IDs)"),
                                   ("ausentes", "Bens ausentes (IDs)"), ("excedentes", "Bens excedentes (IDs)")):
                    if key in previous_data or key in next_data:
                        yield event.id, label, display(previous_data.get(key)), display(next_data.get(key))
                previous_items, next_items = before.get("bens", {}), after.get("bens", {})
                for key in dict.fromkeys([*previous_items, *next_items]):
                    yield event.id, f"Bem #{key}", item_label(previous_items.get(key)), item_label(next_items.get(key))

    archive = TemporaryFile(mode="w+b")
    try:
        workbook = Workbook(write_only=True)
        styled_sheet(workbook, "Histórico", "SIGA · Histórico do Estoque Patrimonial",
                     ("Evento", "Data e hora (Fortaleza)", "Autor", "Ação", "Operação", "Compensa evento", "Justificativa"),
                     (14, 24, 30, 22, 14, 17, 60), event_rows())
        styled_sheet(workbook, "Antes e depois", "SIGA · Estados das operações",
                     ("Evento", "Informação", "Antes", "Depois"), (14, 32, 60, 60), details_rows())
        workbook.save(archive)
        size = archive.tell()
        archive.seek(0)
    except BaseException:
        archive.close()
        raise

    def download():
        with archive:
            yield from iter(lambda: archive.read(1024 * 1024), b"")

    return StreamingResponse(download(), media_type=XLSX_TYPE, headers={
        "Content-Disposition": 'attachment; filename="historico-estoque.xlsx"',
        "Content-Length": str(size),
        "Cache-Control": "no-store",
    })


def display(value):
    if isinstance(value, bool):
        return "Sim" if value else "Não"
    if isinstance(value, list):
        return ", ".join(map(str, value)) or "Nenhum"
    return LABELS.get(value, value) if isinstance(value, str) else value


def item_label(item):
    if item is None:
        return "Sem vínculo com o estoque"
    status = "Disponível" if item["disponivel"] else "Indisponível"
    return f"Grupo #{item['grupo_id']} · {status}"
