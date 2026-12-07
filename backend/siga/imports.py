import csv
import json
import re
from datetime import datetime
from io import BytesIO, StringIO
from zipfile import BadZipFile, ZipFile
from xml.etree.ElementTree import ParseError

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import ValidationError
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from .assets import save_asset, validate_sector_building
from .auth import CurrentUser, DB, require_origin
from .duplicates import check, compare, reconcile, serial
from .inbox import notify
from .models import Asset, Building, Category, ImportBatch, Sector
from .schemas import AssetInput

router = APIRouter(prefix="/importacoes", dependencies=[Depends(require_origin)])
MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 500
HEADERS = set(AssetInput.model_fields) - {"categoria_id", "predio_id", "setor_id", "sala_id"}
REQUIRED_FIELDS = {"numero_patrimonio", "nome"}


async def file_bytes(request):
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "A planilha deve ter até 2 MB.")
        data.extend(chunk)
    return bytes(data)


def worksheet_rows(data, extension):
    if extension == "csv":
        decoded = data.decode("utf-8-sig")
        first_line = decoded.splitlines()[0] if decoded else ""
        separator = ";" if ";" in first_line else ","
        yield from csv.reader(StringIO(decoded, newline=""), delimiter=separator, strict=True)
        return
    with ZipFile(BytesIO(data)) as archive:
        if sum(info.file_size for info in archive.infolist()) > 20 * 1024 * 1024:
            raise HTTPException(413, "A planilha descompactada excede o limite permitido.")
    workbook = load_workbook(BytesIO(data), read_only=True, keep_links=False)
    try:
        sheet = workbook.worksheets[0]
        sheet.reset_dimensions()
        for row in sheet.iter_rows(max_col=32):
            if any(cell.data_type == "f" for cell in row):
                raise HTTPException(422, "Substitua fórmulas por valores antes de importar.")
            yield [cell.value for cell in row]
    finally:
        workbook.close()


def column_labels(values):
    return [str(value).strip() if value is not None else "" for value in values]


def mapped_fields(labels, mapping):
    if mapping is None:
        return [label.lower() if label.lower() in HEADERS else "" for label in labels]
    try:
        fields = json.loads(mapping)
    except ValueError:
        fields = None
    if (not isinstance(fields, list) or len(fields) != len(labels)
            or any(not isinstance(field, str) or field and (field not in HEADERS or not label)
                   for field, label in zip(fields, labels))):
        raise HTTPException(422, "Mapeamento inválido para as colunas do arquivo.")
    return fields


def parse(data, extension, defaults, mapping=None, columns_only=False):
    assets, errors = [], []
    seen = set()
    if extension not in {"xlsx", "csv"}:
        raise HTTPException(422, "Use um arquivo XLSX ou CSV.")
    try:
        rows = worksheet_rows(data, extension)
        try:
            labels = column_labels(next(rows, []))
            while labels and not labels[-1]:
                labels.pop()
            if not labels or len(labels) > 32 or any(len(label) > 160 for label in labels):
                raise HTTPException(422, "Use até 32 colunas com cabeçalhos de até 160 caracteres.")
            if columns_only:
                return {"colunas": labels, "mapeamento": mapped_fields(labels, None)}
            header = mapped_fields(labels, mapping)
            named = [key for key in header if key]
            if not REQUIRED_FIELDS <= set(named) or len(named) != len(set(named)):
                raise HTTPException(422, "Mapeie número patrimonial e nome. Cada campo pode ser usado uma vez.")
            for line, values in enumerate(rows, 2):
                if line > MAX_ROWS + 1:
                    raise HTTPException(422, f"A planilha deve ter até {MAX_ROWS} linhas de dados.")
                if not any(value is not None and value != "" for value in values):
                    continue
                payload = dict(defaults)
                for key, value in zip(header, values):
                    if isinstance(value, str):
                        value = value.strip()
                    if key in HEADERS and value is not None and value != "":
                        if isinstance(value, datetime):
                            value = value.date()
                        if key == "valor_aquisicao" and isinstance(value, str):
                            value = value.strip().replace(",", ".")
                        payload[key] = value
                try:
                    if any(isinstance(value, str) and re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", value)
                           for value in payload.values()):
                        errors.append({"linha": line, "mensagem": "Remova os caracteres de controle."})
                        continue
                    asset = AssetInput.model_validate(payload)
                except ValidationError as exc:
                    fields = ", ".join(str(item["loc"][0]) for item in exc.errors())
                    errors.append({"linha": line, "mensagem": f"Campos inválidos: {fields}. Use texto no número patrimonial."})
                    continue
                if asset.numero_patrimonio in seen:
                    errors.append({"linha": line, "mensagem": "Número patrimonial repetido no arquivo."})
                    continue
                seen.add(asset.numero_patrimonio)
                assets.append((line, asset))
        finally:
            rows.close()
    except (UnicodeError, ValueError, TypeError, KeyError, IndexError, csv.Error, BadZipFile, InvalidFileException, ParseError):
        raise HTTPException(422, "Arquivo inválido. Use XLSX ou CSV em UTF-8.") from None
    if not assets and not errors:
        raise HTTPException(422, "O arquivo não contém bens para importar.")
    return assets, errors


@router.post("/bens")
async def import_assets(request: Request, db: DB, user: CurrentUser, categoria_id: int, predio_id: int,
                        setor_id: int, formato: str = Query(max_length=4), confirmar: bool = False,
                        colunas: bool = False, mapeamento: str | None = Query(None, max_length=2048)):
    data = await file_bytes(request)
    return await run_in_threadpool(process_upload, db, user, data, formato, categoria_id, predio_id, setor_id, confirmar, colunas, mapeamento)


def process_upload(db, user, data, formato, categoria_id, predio_id, setor_id, confirmar, colunas, mapeamento):
    if user.perfil not in {"TITULAR", "ESTAGIARIO"}:
        raise HTTPException(403, "Perfil sem acesso ao cadastro.")
    for model, key in ((Category, categoria_id), (Building, predio_id), (Sector, setor_id)):
        if not 0 < key <= 2147483647 or db.get(model, key) is None:
            raise HTTPException(422, "Selecione categoria, prédio e setor cadastrados antes do upload.")
    validate_sector_building(db, setor_id, predio_id)
    defaults = {"categoria_id": categoria_id, "predio_id": predio_id, "setor_id": setor_id}
    if colunas:
        return parse(data, formato, defaults, columns_only=True)
    assets, errors = parse(data, formato, defaults, mapping=mapeamento)
    existing = dict(db.execute(select(Asset.numero_patrimonio, Asset.id).where(
        Asset.numero_patrimonio.in_([asset.numero_patrimonio for _, asset in assets]),
    )).all())
    preview = []
    for line, asset in assets:
        if asset.numero_patrimonio in existing:
            errors.append({"linha": line, "mensagem": "Número patrimonial já cadastrado.",
                           "id": existing[asset.numero_patrimonio]})
        else:
            preview.append({"linha": line, "numero": asset.numero_patrimonio, "nome": asset.nome,
                            "campos_vazios": sum(value is None for value in asset.model_dump().values())})
    warnings = []
    if not confirmar:
        known = {}
        for line, item in assets:
            if item.numero_patrimonio in existing:
                continue
            result = check(db, item, check_identity=False)
            for match in result["suspeitas"]:
                warnings.append({"linha": line, "numero": match["numero_patrimonio"],
                                 "id": match["id"], "motivo": match["motivos"][0]})
            key = serial(item.numero_serie)
            if key and key in known and compare(item, known[key][1]):
                warnings.append({"linha": line, "numero": known[key][1].numero_patrimonio,
                                 "motivo": f"Série repetida na linha {known[key][0]} do arquivo."})
            if key:
                known.setdefault(key, (line, item))
    if confirmar:
        if errors:
            raise HTTPException(409, "Corrija os erros da planilha e gere uma nova prévia.")
        batch = ImportBatch(autor_id=user.id, quantidade=len(assets))
        db.add(batch)
        db.flush()
        alerts = 0
        for item, (_, asset) in zip(preview, assets, strict=True):
            saved = save_asset(db, user, asset, commit=False, batch_id=batch.id)
            item["id"] = saved.id
            alerts += reconcile(db, saved, user.id, batch_id=batch.id)
        notify(db, user.id, "IMPORTACAO", f"importacao:{batch.id}", "Importação concluída",
               f"Bens importados: {batch.quantidade}.", batch.id)
        if alerts:
            notify(db, user.id, "DUPLICIDADE_LOTE", f"duplicidade-lote:{batch.id}",
                   "Suspeitas na importação", f"{alerts} suspeitas relevantes identificadas no lote.", batch.id)
        db.commit()
    return {"itens": preview, "avisos_duplicidade": warnings, "erros": sorted(errors, key=lambda error: error["linha"]),
            "importados": len(assets) if confirmar else 0}
