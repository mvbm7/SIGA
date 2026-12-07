import re
from difflib import SequenceMatcher
from typing import Annotated
from unicodedata import normalize
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.exc import OperationalError

from .auth import CurrentUser, DB
from .models import Asset, Building, Category, Room, Sector
from .schemas import DatabaseText

router = APIRouter()
ACCENTS = "áàâãäéèêëíìîïóòôõöúùûüçñýÿ"
FOLDED = "aaaaaeeeeiiiiooooouuuucnyy"
LIMIT = 6
CANDIDATES = 300
PAGES = (
    ("Visão geral", "/", "painel início", False), ("Patrimônios", "/patrimonios", "bens ativos", False),
    ("Revisão de duplicidades", "/patrimonios/duplicidades", "suspeitas bens repetidos", False),
    ("Cadastro de bens", "/patrimonios/novo", "importar patrimônio", False),
    ("Planilhas", "/planilhas", "arquivos excel processos", False),
    ("Histórico cadastral", "/historico", "alterações logs", False),
    ("Relatórios e indicadores", "/relatorios", "gráficos exportação", False),
    ("Análise inteligente", "/analise", "indicadores", False),
    ("Meu perfil", "/perfil", "conta credenciais", False),
    ("Auditoria patrimonial", "/auditoria", "conferência inspeção", True),
    ("Cadastro de usuários", "/usuarios/novo", "contas titular estagiário", True),
)


def words(value):
    folded = "".join(c for c in normalize("NFKD", value.casefold()) if not "\u0300" <= c <= "\u036f")
    return re.findall(r"[^\W_]+", folded)


def relevance(terms, text):
    tokens = set(words(text))
    score = 0
    for term in terms:
        if term in tokens:
            score += 10
        elif any(term in token for token in tokens):
            score += 6
        elif len(term) >= 4 and any(
            len(token) >= 4 and abs(len(token) - len(term)) <= 2
            and SequenceMatcher(None, term, token).ratio() >= .75 for token in tokens
        ):
            score += 3
        else:
            return 0
    return score


def candidates(db, statement, document, order, terms):
    folded = func.translate(func.lower(document), ACCENTS, FOLDED)
    for term in terms:
        condition = folded.contains(term, autoescape=True)
        if len(term) >= 4:
            condition = or_(condition, folded.contains(term[:2], autoescape=True),
                            folded.contains(term[-2:], autoescape=True))
        statement = statement.where(condition)
    return db.execute(statement.order_by(*order).limit(CANDIDATES))


@router.get("/busca")
def search(db: DB, user: CurrentUser, q: Annotated[DatabaseText, Query(max_length=100)]):
    terms = words(q)[:8]
    if not terms or sum(map(len, terms)) < 2:
        return {"itens": []}
    try:
        db.execute(select(func.set_config("statement_timeout", "1200ms", True)))
        return collect(db, user, q, terms)
    except OperationalError as error:
        if getattr(error.orig, "sqlstate", None) == "57014":
            raise HTTPException(503, "A busca demorou demais. Digite termos mais específicos.") from None
        raise


def collect(db, user, q, terms):
    exact = q.strip() == Asset.numero_patrimonio
    asset_fields = (Asset.numero_patrimonio, Asset.nome, Asset.descricao, Asset.fabricante, Asset.modelo,
                    Asset.numero_serie, Asset.responsavel, Building.nome, Sector.nome, Room.nome, Category.nome)
    doc = func.concat_ws(" ", *asset_fields)
    records = (select(Asset.id, Asset.numero_patrimonio, Asset.nome, Building.nome, Sector.nome, Room.nome, doc)
               .outerjoin(Building, Building.id == Asset.predio_id).outerjoin(Sector, Sector.id == Asset.setor_id)
               .outerjoin(Room, Room.id == Asset.sala_id).outerjoin(Category, Category.id == Asset.categoria_id))
    ranked = []
    for asset_id, number, name, building, sector, room, text in candidates(db, records, doc, (exact.desc(), Asset.id), terms):
        score = relevance(terms, text)
        if score:
            context = " · ".join(filter(None, (number, building, sector, room)))
            ranked.append((score + (1000 if number == q.strip() else 0), name, context, f"/patrimonios/{asset_id}"))
    groups = [("Patrimônios", ranked)]

    structure = []
    for model, label, field in ((Building, "Prédio", "predio_id"), (Sector, "Setor", "setor_id"),
                                (Room, "Sala", "predio_id"), (Category, "Categoria", "categoria_id")):
        key = Room.predio_id if model is Room else model.id
        query = select(key, model.nome)
        if model is Room:
            doc = func.concat_ws(" ", model.nome, Building.nome)
            query = query.add_columns(doc).join(Building, Building.id == Room.predio_id)
        else:
            doc = model.nome
            query = query.add_columns(doc)
        for reference, name, text in candidates(db, query, doc, (model.id,), terms):
            if score := relevance(terms, text):
                path = f"/patrimonios/setor/{reference}" if model is Sector else "/patrimonios?" + urlencode({field: reference})
                structure.append((score, name, label, path))
    groups.append(("Estrutura", structure))

    pages = [(score, title, "Página", path) for title, path, aliases, restricted in PAGES
             if (not restricted or user.perfil == "TITULAR") and (score := relevance(terms, f"{title} {aliases}"))]
    groups.append(("Navegação", pages))
    return {"itens": [{"grupo": group, "titulo": name, "contexto": context, "destino": path}
                      for group, rows in groups
                      for _, name, context, path in sorted(rows, key=lambda row: (-row[0], row[1].casefold()))[:LIMIT]]}
