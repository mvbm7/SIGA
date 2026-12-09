import json
import os
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from threading import BoundedSemaphore
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StrictInt, StringConstraints
from sqlalchemy import func, select
from typing import Annotated

from .assets import filter_assets
from .auth import CurrentUser, DB, now, require_origin
from .dashboard import indicators
from .history import LOCAL
from .models import Asset, Building, Category, Sector

router = APIRouter(prefix="/analise")
DIMENSIONS = {
    "setores": ("Setor", "setor", Sector, "setor_id"),
    "categorias": ("Categoria", "categoria", Category, "categoria_id"),
    "predios": ("Prédio", "predio", Building, "predio_id"),
    "conservacao": ("Conservação", "conservacao", None, "estado_conservacao"),
}
ACTIVITY = {
    "cadastros": "Cadastros", "edicoes": "Edições", "planilhas": "Planilhas confirmadas",
    "bens_importados": "Bens importados", "conferencias": "Conferências",
}
MAX_FACTS = 20
MODEL_SLOT = BoundedSemaphore(1)


class Question(BaseModel):
    pergunta: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class Selection(BaseModel):
    destaques: list[StrictInt] = Field(min_length=1, max_length=3)


@dataclass(frozen=True)
class Fact:
    tipo: str
    rotulo: str
    valor: int | str | None
    unidade: str = "bens"

    def rendered(self):
        return {"rotulo": self.rotulo, "valor": self.valor, "unidade": self.unidade}


def normalize(value):
    ascii_text = "".join(char for char in unicodedata.normalize("NFKD", value.casefold())
                         if not unicodedata.combining(char))
    return " ".join(re.findall(r"[a-z0-9]+", ascii_text))


def date_scope(question, text):
    today = now().astimezone(LOCAL).date()
    month = None
    match = re.search(r"\b(20\d{2})-(0[1-9]|1[0-2])\b", question)
    if match:
        month = date(int(match[1]), int(match[2]), 1)
    elif any(term in text for term in ("mes passado", "mes anterior")):
        month = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    elif any(term in text for term in ("este mes", "neste mes", "mes atual")):
        month = today.replace(day=1)
    if month is None:
        return None
    # Perguntas com mais de um período ficam fora do catálogo inicial.
    if (len(re.findall(r"\b20\d{2}-(?:0[1-9]|1[0-2])\b", question)) > 1
            or any(term in text for term in (" entre ", " desde ", " ate ", " ultimos "))):
        raise ValueError("Informe um único mês no formato AAAA-MM.")
    next_month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
    return month, next_month


def named_filters(db, text, dimensions):
    chosen = {}
    labels = []
    for key, (label, _, model, field) in DIMENSIONS.items():
        if key not in dimensions or model is None:
            continue
        matches = []
        for identifier, name in db.execute(select(model.id, model.nome)):
            name_words = normalize(name)
            if name_words and f" {name_words} " in text:
                matches.append((name_words, identifier, name))
        precise = [match for match in matches if not any(
            match[0] != other[0] and f" {match[0]} " in f" {other[0]} " for other in matches
        )]
        if len(precise) > 1:
            continue
        if precise:
            _, identifier, name = precise[0]
            chosen[field] = identifier
            labels.append(f"{label}: {name}")
        elif re.search(rf"\b{DIMENSIONS[key][1]}\s+(?:de |da |do )?\w+", text) and not any(
            word in text for word in (" por ", " entre ", " todos ", " total de setores ", " total de categorias ")
        ):
            raise ValueError(f"Use o nome cadastrado ou peça a distribuição por {label.lower()}.")
    return chosen, labels


def facts_for(db, question, explicit=None, manufacturer=None, condition=None):
    text = f" {normalize(question)} "
    if any(term in text for term in (" senha ", " cpf ", " sql ", " numero de serie ", " quem ",
                                    " listar usuarios ", " nome do usuario ", " numero patrimonial ")):
        raise ValueError("A análise responde somente a perguntas sobre indicadores agregados.")
    dimensions = [key for key, (_, token, _, _) in DIMENSIONS.items()
                  if re.search(rf"\b{token}(?:es|s)?\b", text)]
    team = any(word in text for word in (" atividade ", " equipe ", " edicoes ", " conferencias ", " planilhas ", " importacoes "))
    missing = any(word in text for word in (" faltantes ", " incompletos ", " sem valor ", " nao informado ", " campos faltando "))
    value = any(word in text for word in (" valor ", " valores ", " aquisicao ", " custo "))
    disposal = any(word in text for word in (" descarte ", " descartado ", " descartados "))
    total = any(word in text for word in (" total ", " quantos ", " quantidade ", " bens ", " patrimonios ", " cadastrados "))
    if not (dimensions or team or missing or value or disposal or total):
        raise ValueError("Pergunte por totais, valores, descartes, campos faltantes ou distribuição patrimonial.")
    if any(term in text for term in (" valor atual ", " depreciacao ", " valor contabil ", " manutencao ", " emprestimo ")):
        raise ValueError("Esse indicador ainda não está no catálogo. O SIGA pode informar o valor de aquisição registrado.")
    period = date_scope(question, text)
    if "20" in text and re.search(r"\b20\d{2}\b", text) and period is None:
        raise ValueError("Informe o mês e o ano no formato AAAA-MM.")
    chosen, labels = named_filters(db, text, dimensions)
    if explicit:
        for label, _, model, field in DIMENSIONS.values():
            if field not in explicit or model is None:
                continue
            reference = db.get(model, explicit[field])
            if reference is None:
                raise ValueError("O recorte solicitado não foi encontrado.")
            if field in chosen and chosen[field] != reference.id:
                raise ValueError("A pergunta e o filtro selecionado apontam para recortes diferentes.")
            if field not in chosen:
                chosen[field] = reference.id
                labels.append(f"{label}: {reference.nome}")
    filters = filter_assets(**chosen)
    if manufacturer:
        filters.append(Asset.fabricante.icontains(manufacturer, autoescape=True))
        labels.append(f"Fabricante: {manufacturer}")
    if condition:
        filters.append(func.lower(func.btrim(Asset.estado_conservacao)) == condition.lower())
        labels.append(f"Conservação: {condition}")
    if period and not team:
        start, end = period
        filters.extend((Asset.criado_em >= datetime.combine(start, time.min, LOCAL),
                        Asset.criado_em < datetime.combine(end, time.min, LOCAL)))
        labels.append(f"Cadastros de {start:%m/%Y}")
    if team and (chosen or manufacturer or condition):
        raise ValueError("A atividade disponível é o total da equipe. Remova o recorte por setor ou categoria.")
    data = indicators(db, filters)
    if team:
        rows = data["atividade"]
        if period:
            rows = [row for row in rows if row["mes"] == f"{period[0]:%Y-%m}"]
        if not rows:
            return labels, []
        if period is None:
            labels.append("Atividade geral no período registrado")
        else:
            labels.append(f"Atividade da equipe em {period[0]:%m/%Y}")
        return labels, [
            Fact(key, label, sum(row[key] for row in rows), "planilhas" if key == "planilhas" else
                 "bens" if key == "bens_importados" else "registros") for key, label in ACTIVITY.items()
        ]
    if not data["total"]:
        return labels, []
    facts = []
    if disposal:
        facts.append(Fact("descartados", "Bens cuja situação atual é Descartado", data["descartados"]))
    if value:
        facts.append(Fact("valor_aquisicao", "Valor de aquisição informado", data["valor_aquisicao"], "BRL"))
        facts.append(Fact("sem_valor", "Bens sem valor de aquisição", data["sem_valor"]))
    if missing:
        if not value:
            facts.append(Fact("sem_valor", "Bens sem valor de aquisição", data["sem_valor"]))
        facts.extend(Fact("campo_ausente", f"Sem informação de {DIMENSIONS[key][0].lower()}",
                          sum(point["total"] for point in rows if point["ausente"]))
                     for key, rows in data["distribuicoes"].items())
    if not (missing or disposal or value) or total:
        facts.append(Fact("total", "Total de patrimônios", data["total"]))
    for key in dimensions:
        label, _, _, field = DIMENSIONS[key]
        if field not in chosen:
            facts.extend(Fact(key, f"{label} · {point['nome']}", point["total"])
                         for point in data["distribuicoes"][key])
    return labels, facts


def model_settings():
    if os.getenv("SIGEP_AI_ENABLED", "true").lower() != "true" or os.getenv(
        "SIGEP_AI_PROVIDER", "ollama"
    ).strip().lower() != "ollama":
        return None
    url = os.getenv("SIGA_OLLAMA_URL", "").rstrip("/")
    model = os.getenv("SIGA_OLLAMA_MODELO", "llama3.2:latest").strip()
    try:
        parsed = urlsplit(url)
        local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        allowed = parsed.scheme == "https" or (parsed.scheme == "http" and local)
        if not allowed or parsed.port == 0:
            return None
    except ValueError:
        return None
    if not model or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        return None
    return url, model


def model_highlights(settings, facts):
    url, model = settings
    token = os.getenv("SIGA_OLLAMA_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    # Tipos fixos, IDs temporários e números agregados. A pergunta e os rótulos nunca saem do SIGA.
    context = [{"id": index, "tipo": fact.tipo, "valor": fact.valor, "unidade": fact.unidade}
               for index, fact in enumerate(facts)]
    body = {
        "model": model, "stream": False, "keep_alive": "1m",
        "options": {"temperature": 0, "num_ctx": 1536, "num_predict": 70},
        "format": Selection.model_json_schema(),
        "messages": [
            {"role": "system", "content": "Selecione até três IDs relevantes dos indicadores agregados. "
             "Responda apenas com um objeto JSON contendo a lista destaques. Use IDs inteiros existentes."},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ],
    }
    with httpx.Client(headers=headers, trust_env=False, follow_redirects=False, timeout=httpx.Timeout(60, connect=3)) as client:
        with client.stream("POST", f"{url}/api/chat", json=body) as response:
            response.raise_for_status()
            content = bytearray()
            for chunk in response.iter_bytes():
                if len(content) + len(chunk) > 65536:
                    raise ValueError("Resposta do modelo excede o limite.")
                content.extend(chunk)
    result = json.loads(content)
    ids = Selection.model_validate_json(result["message"]["content"]).destaques
    if len(set(ids)) != len(ids) or any(key < 0 or key >= len(facts) for key in ids):
        raise ValueError("Seleção de indicadores inválida.")
    return [facts[key].rendered() for key in ids]


@router.get("/estado")
def status(user: CurrentUser):
    settings = model_settings()
    return {"configurado": settings is not None, "modelo": settings[1] if settings else None}


@router.post("", dependencies=[Depends(require_origin)])
def ask(body: Question, db: DB, user: CurrentUser):
    try:
        scope, facts = facts_for(db, body.pergunta)
    except ValueError:
        return {"mensagem": "Não foi possível processar a solicitação.", "dados": [], "destaques": [], "escopo": [], "modelo": None}
    if not facts:
        return {"mensagem": "Não há registros para o recorte consultado.", "dados": [], "destaques": [],
                "escopo": scope, "modelo": None}
    db.rollback()
    settings = model_settings()
    subset = facts[:MAX_FACTS]
    model = None
    highlights = []
    message = "Indicadores calculados pelo SIGA."
    if settings and MODEL_SLOT.acquire(blocking=False):
        try:
            highlights = model_highlights(settings, subset)
            model = settings[1]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            message = "O modelo está indisponível. Os indicadores calculados pelo SIGA continuam disponíveis."
        finally:
            MODEL_SLOT.release()
    elif settings:
        message = "O modelo está atendendo outra consulta. Veja os indicadores já calculados."
    else:
        message = "O Ollama ainda não foi configurado neste ambiente. Veja os indicadores calculados pelo SIGA."
    if len(facts) > MAX_FACTS:
        message += f" A consulta mostra os primeiros {MAX_FACTS} indicadores."
    return {"mensagem": message, "dados": [fact.rendered() for fact in subset],
            "destaques": highlights, "escopo": scope, "modelo": model}
