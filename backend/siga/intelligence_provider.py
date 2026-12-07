import asyncio
import json
import os
import re
from dataclasses import dataclass
from datetime import timedelta
from time import monotonic

from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .auth import now
from .config import engine
from .intelligence import MAX_FACTS, Selection, model_highlights, model_settings
from .intelligence_models import Usage

FREE_MODELS = frozenset({"gemini-3.8-flash"})
KINDS = frozenset({
    "total", "setores", "categorias", "predios", "conservacao", "valor_aquisicao", "sem_valor",
    "campo_ausente", "descartados", "cadastros", "edicoes", "planilhas", "bens_importados", "conferencias",
})
UNITS = frozenset({"bens", "BRL", "planilhas", "registros"})
SYNTHETIC = [{"id": 0, "tipo": "total", "valor": 5, "unidade": "bens"}]


def integer_setting(name, default, minimum, maximum):
    try:
        return max(minimum, min(maximum, int(os.getenv(name, default))))
    except ValueError:
        return default


@dataclass(frozen=True)
class Config:
    provider: str
    model: str | None
    timeout: int
    steps: int
    retries: int

    @property
    def ready(self):
        if not self.model:
            return False
        if self.provider == "gemini":
            return (self.model in FREE_MODELS and bool(os.getenv("GEMINI_API_KEY", "").strip())
                    and os.getenv("SIGEP_AI_FREE_TIER_ONLY", "true").lower() == "true"
                    and os.getenv("SIGEP_AI_BILLING_DISABLED", "").lower() == "true")
        return self.provider == "ollama"


def settings():
    provider = os.getenv("SIGEP_AI_PROVIDER", "ollama").strip().lower()
    if os.getenv("SIGEP_AI_ENABLED", "true").lower() != "true":
        provider = "local"
    existing = model_settings() if provider == "ollama" else None
    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip() if provider == "gemini" else existing[1] if existing else None
    return Config(provider if provider in {"gemini", "ollama"} else "local", model,
                  integer_setting("SIGEP_AI_REQUEST_TIMEOUT_SECONDS", 60, 5, 90),
                  integer_setting("SIGEP_AI_MAX_TOOL_STEPS", 4, 1, 8),
                  integer_setting("SIGEP_AI_MAX_RETRIES", 1, 0, 2))


def numeric_context(facts):
    result = []
    for index, fact in enumerate(facts[:MAX_FACTS]):
        value = fact.valor
        if fact.tipo not in KINDS or fact.unidade not in UNITS:
            continue
        if value is not None and not (type(value) is int or isinstance(value, str) and re.fullmatch(r"[0-9]{1,22}(?:\.[0-9]{1,4})?", value)):
            continue
        result.append({"id": index, "tipo": fact.tipo, "valor": value, "unidade": fact.unidade})
    return result


class FactRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[StrictInt] = Field(min_length=1, max_length=3)


def run_tool(name, arguments, context):
    if name != "selecionar_indicadores":
        return {"erro": "Ferramenta indisponível"}
    try:
        ids = FactRequest.model_validate(arguments).ids
    except ValueError:
        return {"erro": "Parâmetros inválidos"}
    allowed = {fact["id"]: fact for fact in context}
    if len(ids) != len(set(ids)) or any(key not in allowed for key in ids):
        return {"erro": "Indicadores inválidos"}
    return {"indicadores": [allowed[key] for key in ids]}


def reserve_usage(user_id, conversation, config):
    # Each external attempt consumes a slot, including retries.
    instant = now()
    with Session(engine) as db:
        db.execute(text("SELECT pg_advisory_xact_lock(73120957)"))
        rules = [Usage.provedor == config.provider]
        slots = 2 if config.provider == "gemini" and config.steps > 1 else 1
        minute = instant - timedelta(minutes=1)
        day = instant - timedelta(days=1)
        for user_filter, key, limit in (
            (Usage.criado_em >= minute, "RPM", 4),
            (Usage.criado_em >= day, "RPD", 30),
            ((Usage.criado_em >= minute) & (Usage.usuario_id == user_id), "USER_RPM", 2),
        ):
            count = db.scalar(select(func.coalesce(func.sum(Usage.requisicoes_reservadas), 0)).where(*rules, user_filter))
            if count + slots > integer_setting("SIGEP_AI_" + key, limit, 1, 100000):
                raise ValueError("Limite local do provedor alcançado.")
        running = db.scalar(select(func.count(Usage.id)).where(
            *rules, Usage.estado == "ABERTA", Usage.criado_em >= instant - timedelta(seconds=100),
        ))
        if running >= integer_setting("SIGEP_AI_CONCURRENCY", 2, 1, 10):
            raise ValueError("O provedor está atendendo outras consultas.")
        log = Usage(usuario_id=user_id, conversa_id=conversation, provedor=config.provider, modelo=config.model, estado="ABERTA", requisicoes_reservadas=slots)
        db.add(log)
        db.flush()
        identifier = log.id
        db.commit()
        return identifier


def finish_usage(identifier, state, started, metadata):
    with Session(engine) as db:
        row = db.get(Usage, identifier)
        row.estado = state
        row.duracao_ms = int((monotonic() - started) * 1000)
        row.entrada = metadata[0]
        row.saida = metadata[1]
        db.commit()


async def gemini_selection(config, context, record):
    with_client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], vertexai=False, http_options=types.HttpOptions(
        timeout=config.timeout * 1000, retry_options=types.HttpRetryOptions(attempts=1),
    ))
    tool = types.Tool(function_declarations=[types.FunctionDeclaration(
        name="selecionar_indicadores", description="Consultar até três indicadores já autorizados pelo ID.",
        parameters_json_schema=FactRequest.model_json_schema(),
    )])
    guard = types.AutomaticFunctionCallingConfig(disable=True)
    prompt = types.Content(role="user", parts=[types.Part.from_text(text=json.dumps(context, ensure_ascii=True))])
    instruction = "Selecione até três IDs úteis destes indicadores. Use apenas IDs do contexto. Não escreva análise textual."
    async with with_client.aio as client:
        if config.steps > 1:
            response = await client.models.generate_content(model=config.model, contents=[prompt],
                config=types.GenerateContentConfig(system_instruction=instruction, tools=[tool],
                            automatic_function_calling=guard, max_output_tokens=200))
            record(response.usage_metadata)
            calls = list(response.function_calls or [])[:config.steps - 1]
            allowed = [run_tool(call.name, call.args or {}, context) for call in calls]
        else:
            allowed = []
        fragments = []
        size = 0
        final = types.Content(role="user", parts=[types.Part.from_text(text=json.dumps({
            "indicadores": context, "consultas_validadas": allowed,
        }))])
        stream = await client.models.generate_content_stream(model=config.model, contents=[final],
            config=types.GenerateContentConfig(system_instruction=instruction, response_mime_type="application/json",
                        response_json_schema=Selection.model_json_schema(), max_output_tokens=250))
        async for chunk in stream:
            if chunk.usage_metadata is not None:
                record(chunk.usage_metadata, final=True)
            if chunk.text:
                size += len(chunk.text)
                if size > 4096:
                    raise ValueError("Resposta acima do limite.")
                fragments.append(chunk.text)
    ids = Selection.model_validate_json("".join(fragments)).destaques
    if len(set(ids)) != len(ids) or any(key not in {item["id"] for item in context} for key in ids):
        raise ValueError("Seleção inválida.")
    return ids


async def provider_highlights(user_id, conversation, facts, *, synthetic=False):
    config = settings()
    if not config.ready:
        return [], None, None
    if config.provider == "gemini" and not synthetic:
        return [], None, None
    context = SYNTHETIC if synthetic else numeric_context(facts)
    if not context:
        return [], None, None
    attempts = 1 if config.provider == "ollama" else config.retries + 1
    async with asyncio.timeout(config.timeout):
        for attempt in range(attempts):
            identifier = reserve_usage(user_id, conversation, config)
            started = monotonic()
            state = "FALHOU"
            totals = [None, None]
            final_counts = [0, 0]

            def record(metadata, final=False):
                if metadata is None:
                    return
                previous = final_counts if final else (0, 0)
                for index, value in enumerate((metadata.prompt_token_count, metadata.candidates_token_count)):
                    if value is not None:
                        totals[index] = (totals[index] or 0) + max(0, value - previous[index])
                        if final:
                            final_counts[index] = value

            try:
                if config.provider == "ollama":
                    if synthetic:
                        return [], None, None
                    selections = await asyncio.to_thread(model_highlights, model_settings(), facts[:MAX_FACTS])
                else:
                    ids = await gemini_selection(config, context, record)
                    selections = ids if synthetic else [facts[key].rendered() for key in ids]
                state = "CONCLUIDA"
                return selections, config.model, config.provider
            except asyncio.CancelledError:
                state = "CANCELADA"
                raise
            except errors.APIError as exc:
                # A 429 is surfaced as a fallback. It is never retried with another credential or model.
                if exc.code not in (500, 502, 503, 504) or attempt + 1 >= attempts:
                    raise ValueError("Provedor indisponível.") from None
            finally:
                finish_usage(identifier, state, started, totals)
            await asyncio.sleep(min(2 ** attempt, 2))
    return [], None, None
