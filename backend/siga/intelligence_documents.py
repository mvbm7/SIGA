import csv
import json
import re
import resource
import sys
from io import BytesIO, StringIO
from pathlib import PurePosixPath
from zipfile import BadZipFile, ZipFile

from defusedxml import ElementTree
from openpyxl import load_workbook
from PIL import Image
from pypdf import PdfReader

MAX_ROWS = 2000
MAX_COLUMNS = 60
FRAGMENT_CHARS = 2300
MAX_FRAGMENTS = 180
MAX_UNPACKED = 24 * 1024 * 1024
FORMATS = {".pdf", ".docx", ".xlsx", ".csv", ".txt", ".md", ".json", ".png", ".jpg", ".jpeg", ".webp"}


def cleaned(text):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text).strip()


def fragment(sources):
    for count, (location, value) in enumerate(sources):
        if count >= MAX_FRAGMENTS:
            break
        yield [location[:150], cleaned(value)[:FRAGMENT_CHARS]]


def text_sources(value, label):
    value = cleaned(value)
    for offset in range(0, len(value), FRAGMENT_CHARS - 260):
        yield f"{label} · trecho {offset // (FRAGMENT_CHARS - 260) + 1}", value[offset:offset + FRAGMENT_CHARS]


def zip_container(data):
    package = ZipFile(BytesIO(data))
    parts = package.infolist()
    if len(parts) > 250 or sum(item.file_size for item in parts) > MAX_UNPACKED:
        package.close()
        raise ValueError("Arquivo compactado excede o limite de processamento.")
    for item in parts:
        path = PurePosixPath(item.filename)
        if path.is_absolute() or ".." in path.parts or item.flag_bits & 1 or path.name.lower() == "vbaproject.bin":
            package.close()
            raise ValueError("Componentes do arquivo não são aceitos.")
    return package


def tabular_cells(rows):
    for number, row in enumerate(rows, 1):
        if number > MAX_ROWS + 1 or len(row) > MAX_COLUMNS:
            raise ValueError("A planilha excede o limite de linhas ou colunas.")
        values = [(str(cell) if cell is not None else "")[:500] for cell in row]
        if any(values):
            yield number, values


def sheet_summary(name, rows):
    rows = list(tabular_cells(rows))
    if not rows:
        return {"nome": name, "colunas": [], "linhas": 0, "dados": []}
    return {"nome": name, "colunas": rows[0][1], "linhas": len(rows) - 1, "dados": rows[1:]}


def table_sources(sheets):
    for sheet in sheets:
        header = sheet["colunas"]
        # Keep row numbers and column labels in the citations.
        for index in range(0, len(sheet["dados"]), 6):
            batch = sheet["dados"][index:index + 6]
            text = "\n".join("Linha " + str(number) + " · " + " | ".join(
                f"{header[column] if column < len(header) and header[column] else column + 1}: {value}"
                for column, value in enumerate(values) if value
            ) for number, values in batch)
            yield from text_sources(text, f"{sheet['nome']} · linhas {batch[0][0]}–{batch[-1][0]}")


def extract(extension, payload):
    if extension not in FORMATS:
        raise ValueError("Formato de anexo não aceito.")
    meta = {}
    if extension in {".png", ".jpg", ".jpeg", ".webp"}:
        expected = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}[extension]
        with Image.open(BytesIO(payload), formats=[expected]) as image:
            width, height = image.size
            if width * height > 16_000_000:
                raise ValueError("Dimensões da imagem acima do limite.")
            image.verify()
        return {"fragmentos": [], "resumo": {"nota": "Imagem validada. A extração OCR local está indisponível."}}
    if extension == ".pdf":
        if not payload.startswith(b"%PDF"):
            raise ValueError("Conteúdo incompatível com PDF.")
        pdf = PdfReader(BytesIO(payload))
        if pdf.is_encrypted or len(pdf.pages) > 50:
            raise ValueError("PDF protegido ou acima de 50 páginas.")
        sources = ((locator, piece) for index, page in enumerate(pdf.pages, 1)
                   for locator, piece in text_sources(page.extract_text() or "", f"Página {index}"))
        meta = {"paginas": len(pdf.pages)}
    elif extension in {".xlsx", ".docx"}:
        with zip_container(payload) as package:
            if "[Content_Types].xml" not in package.namelist():
                raise ValueError("Arquivo Office inválido.")
            content = ElementTree.fromstring(package.read("[Content_Types].xml"))
            types = {item.get("ContentType", "") for item in content}
            if any("macroEnabled" in item for item in types):
                raise ValueError("Arquivos com macros não são aceitos.")
            if extension == ".docx":
                root = ElementTree.fromstring(package.read("word/document.xml"))
                namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
                text = "\n".join("".join(element.text or "" for element in block.iter(namespace + "t"))
                                 for block in root.iter(namespace + "p"))
                sources = text_sources(text, "Documento")
            else:
                workbook = load_workbook(BytesIO(payload), read_only=True, data_only=True, keep_links=False)
                try:
                    if len(workbook.worksheets) > 10:
                        raise ValueError("A planilha excede dez abas.")
                    sheets = []
                    for sheet in workbook.worksheets:
                        if (sheet.max_column or 0) > MAX_COLUMNS or (sheet.max_row or 0) > MAX_ROWS + 1:
                            raise ValueError("A planilha excede o limite de linhas ou colunas.")
                        sheets.append(sheet_summary(sheet.title, sheet.iter_rows(values_only=True)))
                finally:
                    workbook.close()
                sources = table_sources(sheets)
                meta = {"planilhas": sheets}
    else:
        value = payload.decode("utf-8-sig")
        if "\0" in value:
            raise ValueError("O arquivo contém caracteres binários.")
        if extension == ".csv":
            reader = csv.reader(StringIO(value), delimiter=";" if ";" in (value.splitlines() or [""])[0] else ",")
            sheets = [sheet_summary("CSV", reader)]
            sources = table_sources(sheets)
            meta = {"planilhas": sheets}
        elif extension == ".json":
            value = json.dumps(json.loads(value), ensure_ascii=False, indent=2)
            sources = text_sources(value, "JSON")
        else:
            sources = text_sources(value, "Texto")
    pieces = list(fragment(sources))
    if not pieces:
        meta["nota"] = "O arquivo não tem texto extraível. O reconhecimento de imagens está indisponível."
    return {"fragmentos": pieces, "resumo": meta}


if __name__ == "__main__":
    # Fixed local extractor. Its input cannot choose commands, paths, or network destinations.
    resource.setrlimit(resource.RLIMIT_CPU, (6, 7))
    resource.setrlimit(resource.RLIMIT_AS, (768 * 1024 ** 2, 768 * 1024 ** 2))
    try:
        result = extract(sys.argv[1], sys.stdin.buffer.read())
        encoded = json.dumps(result, ensure_ascii=False)
        if len(encoded.encode()) > 16 * 1024 ** 2:
            raise ValueError("Resultado da extração excede o limite.")
        print(encoded)
    except (ValueError, OSError, KeyError, BadZipFile, csv.Error, UnicodeError, RecursionError):
        print(json.dumps({"erro": "Arquivo inválido ou acima dos limites de processamento."}))
        sys.exit(2)
