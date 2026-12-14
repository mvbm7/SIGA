"""Gera referências a partir do código, sem ler ambiente local ou conectar ao banco."""

import json
import os
import sys
from pathlib import Path

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["SIGA_DEMO"] = "false"

from fastapi.openapi.models import OpenAPI
from fastapi.routing import APIRoute, iter_route_contexts
from sqlalchemy.dialects import postgresql

from siga.main import app
from siga.models import Base


def dependencias(dependant):
    for item in dependant.dependencies:
        yield item.call.__name__
        yield from dependencias(item)


def validar_referencias(item, schema):
    if isinstance(item, dict):
        if "$ref" in item:
            ref = item["$ref"]
            if not ref.startswith("#/"):
                raise ValueError(f"Referência externa no OpenAPI: {ref}")
            target = schema
            for key in ref[2:].split("/"):
                target = target[key.replace("~1", "/").replace("~0", "~")]
        for value in item.values():
            validar_referencias(value, schema)
    elif isinstance(item, list):
        for value in item:
            validar_referencias(value, schema)


def gerar_api(directory):
    schema = app.openapi()
    operations = set()
    catalog = {}
    for route in iter_route_contexts(app.routes):
        if not isinstance(route.original_route, APIRoute) or not route.include_in_schema:
            continue
        for method in route.methods:
            operation = schema["paths"][route.path_format][method.lower()]
            identifier = operation["operationId"]
            if identifier in operations:
                raise ValueError(f"operationId duplicado: {identifier}")
            operations.add(identifier)
            checks = list(dict.fromkeys(dependencias(route.dependant)))
            operation["x-siga-dependencias"] = checks
            session = "user_for_request" in checks
            if session:
                operation["security"] = [{"sessaoSIGA": []}]
            group = operation.get("tags", ["Operação do sistema"])[0]
            requirements = []
            if session:
                requirements.append("Sessão")
            if "require_origin" in checks:
                requirements.append("Origem")
            catalog.setdefault(group, []).append(
                (method, route.path_format, operation["summary"],
                 ", ".join(requirements) or "—", ", ".join(sorted(operation["responses"])))
            )
    schema.setdefault("components", {}).setdefault("securitySchemes", {})["sessaoSIGA"] = {
        "type": "apiKey", "in": "cookie", "name": "siga_session",
    }
    OpenAPI.model_validate(schema)
    validar_referencias(schema, schema)
    (directory / "openapi.json").write_text(
        json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    lines = ["# Catálogo de operações", "", "Métodos, rotas e códigos declarados no OpenAPI. "
             "Verifique a referência da API para as autorizações aplicadas no handler.", ""]
    for group, rows in sorted(catalog.items()):
        lines.extend([f"## {group}", "", "| Método | Rota | Operação | Dependências HTTP | Respostas |",
                      "| --- | --- | --- | --- | --- |"])
        for method, path, summary, requirements, responses in sorted(rows, key=lambda row: (row[1], row[0])):
            lines.append(f"| {method} | `{path}` | {summary} | {requirements} | {responses} |")
        lines.append("")
    (directory / "operacoes.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"OpenAPI verificado: {len(operations)} operações do contrato HTTP.")


def gerar_dicionario(directory):
    dialect = postgresql.dialect()
    lines = ["# Dicionário físico", "", "Referência gerada dos modelos SQLAlchemy."]
    for table in sorted(Base.metadata.tables.values(), key=lambda t: t.name):
        lines.extend([
            "", f"## {table.name}", "",
            "| Coluna | Tipo (PostgreSQL) | Nulo | Chaves |", "| --- | --- | --- | --- |",
        ])
        for column in table.columns:
            keys = ["PK"] if column.primary_key else []
            keys.extend(f"FK → `{key.target_fullname}`" for key in sorted(column.foreign_keys, key=lambda k: k.target_fullname))
            lines.append(
                f"| `{column.name}` | `{column.type.compile(dialect=dialect)}` | "
                f"{'Sim' if column.nullable else 'Não'} | {', '.join(keys) or '—'} |"
            )
        indexes = sorted(index.name for index in table.indexes)
        if indexes:
            lines.extend(["", "Índices declarados no modelo: " + ", ".join(f"`{name}`" for name in indexes) + "."])
    (directory / "dicionario.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Dicionário gerado: {len(Base.metadata.tables)} tabelas.")


output = Path(sys.argv[1])
output.mkdir(parents=True, exist_ok=True)
gerar_api(output)
gerar_dicionario(output)
