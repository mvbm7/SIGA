from contextlib import asynccontextmanager
from tempfile import TemporaryFile
from zipfile import ZipFile

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

MAX_SPREADSHEET_BYTES = 500 * 1024 * 1024
MAX_EXPANDED_BYTES = 1024 * 1024 * 1024
MAX_WORKBOOK_METADATA_BYTES = 32 * 1024 * 1024
SPREADSHEET_PART_BYTES = 1024 * 1024


@asynccontextmanager
async def receive_spreadsheet(request):
    size = 0
    with TemporaryFile(mode="w+b") as file:
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_SPREADSHEET_BYTES:
                raise HTTPException(413, "A planilha deve ter até 500 MB.")
            if chunk:
                await run_in_threadpool(file.write, chunk)
        await run_in_threadpool(file.seek, 0)
        yield file, size


def check_xlsx_package(file):
    with ZipFile(file) as archive:
        entries = archive.infolist()
        if len(entries) > 1000 or sum(entry.file_size for entry in entries) > MAX_EXPANDED_BYTES:
            raise HTTPException(413, "O conteúdo descompactado da planilha excede o limite.")
        # openpyxl streams worksheets, but reads other workbook XML into memory.
        metadata = sum(entry.file_size for entry in entries
                       if entry.filename.endswith((".xml", ".rels"))
                       and not entry.filename.startswith("xl/worksheets/"))
        if metadata > MAX_WORKBOOK_METADATA_BYTES:
            raise HTTPException(413, "Os metadados da planilha excedem o limite.")
