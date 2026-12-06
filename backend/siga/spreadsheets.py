from datetime import datetime
from io import BytesIO
from typing import Annotated
from urllib.parse import quote
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Identity, LargeBinary, String, func, or_, select
from sqlalchemy.orm import Mapped, mapped_column
from starlette.concurrency import run_in_threadpool

from .auth import CurrentUser, DB, require_origin
from .imports import MAX_BYTES, file_bytes
from .models import Base, User
from .excel import XLSX_TYPE
from .schemas import DatabaseText, ShortText

router = APIRouter(prefix="/planilhas")


class ProcessSpreadsheet(Base):
    __tablename__ = "planilha_processo"
    __table_args__ = (
        CheckConstraint("tamanho > 0 AND tamanho <= 2097152"),
        CheckConstraint("octet_length(conteudo) = tamanho"),
    )
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    processo: Mapped[str] = mapped_column(String(160))
    arquivo: Mapped[str] = mapped_column(String(160))
    autor_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    enviada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    tamanho: Mapped[int]
    conteudo: Mapped[bytes] = mapped_column(LargeBinary)


def validate_xlsx(data):
    try:
        with ZipFile(BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > 1000 or sum(item.file_size for item in entries) > 20 * 1024 * 1024:
                raise HTTPException(413, "O conteúdo descompactado da planilha excede o limite.")
            if any(entry.filename.lower().endswith("vbaproject.bin") for entry in entries):
                raise HTTPException(422, "Envie uma planilha XLSX sem macros.")
        workbook = load_workbook(BytesIO(data), read_only=True, keep_links=False)
        try:
            if not workbook.worksheets:
                raise HTTPException(422, "A planilha precisa conter uma aba de células.")
        finally:
            workbook.close()
    except (BadZipFile, InvalidFileException, OSError, ValueError, KeyError, IndexError, TypeError, ParseError):
        raise HTTPException(422, "Envie uma planilha Excel XLSX válida.") from None


@router.get("")
def list_files(db: DB, user: CurrentUser, q: Annotated[DatabaseText, Query(max_length=160)] = "",
               pagina: int = Query(1, ge=1, le=1000000)):
    model = ProcessSpreadsheet
    statement = select(model.id, model.processo, model.arquivo, User.nome.label("autor"),
                       model.enviada_em, model.tamanho).join(User, User.id == model.autor_id)
    if q.strip():
        statement = statement.where(or_(model.processo.icontains(q.strip(), autoescape=True),
                                        model.arquivo.icontains(q.strip(), autoescape=True)))
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    rows = db.execute(statement.order_by(model.enviada_em.desc(), model.id.desc())
                      .offset((pagina - 1) * 20).limit(20)).mappings()
    return {"itens": [dict(row) for row in rows], "total": total}


@router.post("", status_code=201, dependencies=[Depends(require_origin)])
async def upload(request: Request, db: DB, user: CurrentUser, processo: ShortText, arquivo: ShortText):
    if any(ord(character) < 32 for character in processo + arquivo):
        raise HTTPException(422, "Informe um processo e um nome de arquivo válidos.")
    if "/" in arquivo or chr(92) in arquivo or not arquivo.lower().endswith(".xlsx"):
        raise HTTPException(422, "Selecione um arquivo Excel no formato XLSX.")
    data = await file_bytes(request)
    return await run_in_threadpool(store, db, user.id, processo, arquivo, data)


def store(db, author_id, processo, arquivo, data):
    if not 0 < len(data) <= MAX_BYTES:
        raise HTTPException(422, "Selecione uma planilha XLSX de até 2 MB.")
    validate_xlsx(data)
    document = ProcessSpreadsheet(processo=processo, arquivo=arquivo, autor_id=author_id,
                                  conteudo=data, tamanho=len(data))
    db.add(document)
    db.commit()
    return {"id": document.id, "processo": document.processo, "arquivo": document.arquivo}


@router.get("/{document_id}/arquivo")
def download(document_id: int, db: DB, user: CurrentUser):
    document = db.get(ProcessSpreadsheet, document_id)
    if document is None:
        raise HTTPException(404, "Planilha não encontrada.")
    return Response(document.conteudo, media_type=XLSX_TYPE, headers={
        "Content-Disposition": f"attachment; filename=planilha.xlsx; filename*=UTF-8''{quote(document.arquivo, safe='')}",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    })
