from datetime import datetime
from typing import Annotated
from urllib.parse import quote
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Identity, LargeBinary, String, func, or_, select
from sqlalchemy.orm import Mapped, mapped_column
from starlette.concurrency import run_in_threadpool

from .auth import CurrentUser, DB, require_origin
from .spreadsheet_upload import (
    MAX_SPREADSHEET_BYTES, SPREADSHEET_PART_BYTES, check_xlsx_package, receive_spreadsheet,
)
from .models import Base, User
from .excel import XLSX_TYPE
from .schemas import DatabaseText, ShortText

router = APIRouter(prefix="/planilhas")


class ProcessSpreadsheet(Base):
    __tablename__ = "planilha_processo"
    __table_args__ = (
        CheckConstraint(f"tamanho > 0 AND tamanho <= {MAX_SPREADSHEET_BYTES}", name="ck_planilha_processo_tamanho"),
        CheckConstraint("octet_length(conteudo) = tamanho"),
    )
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    processo: Mapped[str] = mapped_column(String(160))
    arquivo: Mapped[str] = mapped_column(String(160))
    autor_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    enviada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    tamanho: Mapped[int]
    conteudo: Mapped[bytes | None] = mapped_column(LargeBinary)


class SpreadsheetPart(Base):
    __tablename__ = "planilha_processo_parte"
    __table_args__ = (
        CheckConstraint("ordem >= 0", name="ck_planilha_processo_parte_ordem"),
        CheckConstraint(f"octet_length(conteudo) BETWEEN 1 AND {SPREADSHEET_PART_BYTES}",
                        name="ck_planilha_processo_parte_tamanho"),
    )
    planilha_id: Mapped[int] = mapped_column(ForeignKey("planilha_processo.id", ondelete="CASCADE"), primary_key=True)
    ordem: Mapped[int] = mapped_column(primary_key=True)
    conteudo: Mapped[bytes] = mapped_column(LargeBinary)



def validate_xlsx(file):
    try:
        check_xlsx_package(file)
        with ZipFile(file) as archive:
            if any(entry.filename.lower().endswith("vbaproject.bin") for entry in archive.infolist()):
                raise HTTPException(422, "Envie uma planilha XLSX sem macros.")
        workbook = load_workbook(file, read_only=True, keep_links=False)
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
    async with receive_spreadsheet(request) as (file, size):
        return await run_in_threadpool(store, db, user.id, processo, arquivo, file, size)


def store(db, author_id, processo, arquivo, file, size):
    if size == 0:
        raise HTTPException(422, "Selecione uma planilha XLSX com conteúdo.")
    validate_xlsx(file)
    file.seek(0)
    document = ProcessSpreadsheet(processo=processo, arquivo=arquivo, autor_id=author_id, tamanho=size)
    db.add(document)
    db.flush()
    for order, content in enumerate(iter(lambda: file.read(SPREADSHEET_PART_BYTES), b"")):
        db.add(SpreadsheetPart(planilha_id=document.id, ordem=order, conteudo=content))
        db.flush()
    db.commit()
    return {"id": document.id, "processo": document.processo, "arquivo": document.arquivo}


@router.get("/{document_id}/arquivo")
def download(document_id: int, db: DB, user: CurrentUser):
    file = db.execute(select(ProcessSpreadsheet.arquivo, ProcessSpreadsheet.tamanho, ProcessSpreadsheet.conteudo)
                      .where(ProcessSpreadsheet.id == document_id)).one_or_none()
    if file is None:
        raise HTTPException(404, "Planilha não encontrada.")

    def stream():
        if file.conteudo is not None:
            yield file.conteudo
            return
        query = select(SpreadsheetPart.conteudo).where(SpreadsheetPart.planilha_id == document_id)
        with db.execute(query.order_by(SpreadsheetPart.ordem).execution_options(yield_per=4)) as parts:
            yield from parts.scalars()

    return StreamingResponse(stream(), media_type=XLSX_TYPE, headers={
        "Content-Disposition": f"attachment; filename=planilha.xlsx; filename*=UTF-8''{quote(file.arquivo, safe='')}",
        "Content-Length": str(file.tamanho),
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    })
