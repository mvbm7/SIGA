"""Prepara apenas as fontes autorizadas e valida os recursos do portal."""

import json
import posixpath
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml

WORK = Path(".docs-work")
SOURCES = WORK / "fontes"
SITE = Path("site")
DIAGRAM = re.compile(r"^```mermaid[ \t]*\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL)
LOCAL_LINK = re.compile(r"(\]\()((?:[\w./-]+/)?[\w-]+\.md)(#[\w%.-]+)?(\))")


def pages(section):
    for entry in section:
        for value in entry.values():
            if isinstance(value, str):
                yield value
            else:
                yield from pages(value)


def nav():
    config = yaml.safe_load(Path("mkdocs.yml").read_text(encoding="utf-8"))
    return list(pages(config["nav"]))


def preparar():
    if SOURCES.exists():
        shutil.rmtree(SOURCES)
    (SOURCES / "diagramas").mkdir(parents=True)
    diagrams = []

    for entry in nav():
        if entry.startswith("assets/"):
            continue
        original = Path(entry) if entry == "CHANGELOG.md" else Path("docs", entry)
        content = original.read_text(encoding="utf-8")
        if not content.startswith("# "):
            raise ValueError(f"Título ausente em {original}")
        if len(re.findall(r"^```mermaid[ \t]*$", content, re.MULTILINE)) != len(DIAGRAM.findall(content)):
            raise ValueError(f"Bloco Mermaid sem fechamento em {original}")

        def render(match):
            identifier = f"figura-{len(diagrams) + 1:02}"
            diagrams.append({"id": identifier, "source": match[1], "reference": str(original)})
            image = f"{identifier}.png" if entry.startswith("diagramas/") else f"diagramas/{identifier}.png"
            return f"![Diagrama {len(diagrams)}]({image})"

        (SOURCES / entry).write_text(DIAGRAM.sub(render, content), encoding="utf-8")
    (SOURCES / "diagramas.json").write_text(json.dumps(diagrams), encoding="utf-8")


class Recursos(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        for attr, value in attrs:
            if value and (attr in {"src", "poster"} or (attr == "href" and tag in {"link", "image", "use"})):
                self.links.append(value)


def validar():
    if not (SITE / "search/search_index.json").is_file():
        raise ValueError("Índice de pesquisa ausente.")
    for path in SITE.rglob("*.html"):
        parser = Recursos()
        parser.feed(path.read_text(encoding="utf-8"))
        for resource in parser.links:
            target = urlsplit(resource)
            if target.scheme == "data":
                continue
            if target.scheme or target.netloc:
                raise ValueError(f"{path}: recurso externo {resource}")
            local = SITE / unquote(target.path.lstrip("/")) if target.path.startswith("/") else path.parent / unquote(target.path)
            if target.path and not (local.is_file() or (local / "index.html").is_file()):
                raise ValueError(f"{path}: recurso ausente {resource}")
    for path in SITE.rglob("*.css"):
        content = path.read_text(encoding="utf-8")
        if re.search(r"(?:url\(\s*|@import\s+)[\"']?(?:https?:)?//", content):
            raise ValueError(f"{path}: recurso externo em CSS")
    print("Recursos HTML, CSS e índice de pesquisa verificados.")


def exportar():
    output = Path("release/documentacao")
    output.mkdir(parents=True, exist_ok=True)
    chapters = []
    for entry in nav():
        if entry.startswith("assets/"):
            continue
        content = (SOURCES / entry).read_text(encoding="utf-8").rstrip()
        anchor = entry.removesuffix(".md").replace("/", "-")
        content = re.sub(r"^(#{2,5} )", r"#\1", content, flags=re.MULTILINE)
        content = re.sub(r"^# ([^\n]+)", rf"## \1 {{#{anchor}}}", content, count=1)

        def chapter_link(match):
            target = posixpath.normpath((Path(entry).parent / match[2]).as_posix())
            target = target.removesuffix(".md").replace("/", "-")
            return f"](#{target})"

        content = re.sub(r"\[([^\]]+)\]\(assets/[^)]+\)", r"\1 (disponível no portal)", content)
        content = LOCAL_LINK.sub(chapter_link, content)
        if entry.startswith("diagramas/"):
            content = content.replace("](figura-", "](diagramas/figura-")
        chapters.append(content)
    consolidated = WORK / "consolidado.md"
    consolidated.write_text("\n\n".join(chapters) + "\n", encoding="utf-8")
    command = [
        "pandoc", str(consolidated), "--from=markdown+pipe_tables+fenced_code_attributes",
        "--toc", "--resource-path", str(SOURCES), "-M", "title=SIGA — Documentação institucional",
        "-M", "lang=pt-BR",
    ]
    for extension, options in (
        ("docx", []),
        ("pdf", ["--pdf-engine=xelatex", "-V", "mainfont=DejaVu Sans", "-V", "geometry:margin=24mm"]),
    ):
        subprocess.run(command + options + ["-o", str(output / f"SIGA.{extension}")], check=True)


{"preparar": preparar, "validar": validar, "exportar": exportar}[sys.argv[1]]()
