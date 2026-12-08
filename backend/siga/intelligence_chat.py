import asyncio
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
import re
import subprocess
import sys
from collections import Counter
from datetime import timedelta
from pathlib import PurePath
from typing import Annotated, Literal
from urllib.parse import quote
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, literal_column, or_, select, update
from sqlalchemy.orm import Session
from openpyxl import Workbook
from .excel import XLSX_TYPE, styled_sheet
from starlette.concurrency import run_in_threadpool

from .auth import CurrentUser, DB, now, require_origin
from .config import engine
from .intelligence import normalize
from .intelligence_documents import FORMATS
from .intelligence_models import Attachment, Conversation, Fragment, Proposal, Turn, Usage
from .intelligence_provider import integer_setting, provider_highlights, settings
from .intelligence_tools import TOOLS, ToolInput, compare_sheet, comparison_file, read_tool
from .schemas import DatabaseText, ShortText

router = APIRouter(prefix="/analise")
Origin = Depends(require_origin)
NO_CACHE = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
REGCONFIG = literal_column("'portuguese'::regconfig")
DEFAULT_TITLE = "Nova conversa"
Mode = Literal["automatico", "consulta", "documentos", "planilhas", "relatorios", "tarefas"]


class NewConversation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    titulo: ShortText = DEFAULT_TITLE


class ConversationEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    titulo: ShortText | None = None
    fixada: bool | None = None
    arquivada: bool | None = None


class ChatInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chave: UUID
    pergunta: Annotated[DatabaseText, StringConstraints(strip_whitespace=True, min_length=3, max_length=6000)]
    modo: Mode = "automatico"
    consulta: ToolInput | None = None
    anexos: list[UUID] = Field(default_factory=list, max_length=5)


class Feedback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    util: bool


def own_conversation(db, user_id, conversation_id, *, lock=False):
    statement = select(Conversation).where(
        Conversation.id == conversation_id, Conversation.usuario_id == user_id, Conversation.excluida_em.is_(None),
    )
    row = db.scalar(statement.with_for_update() if lock else statement)
    if row is None:
        raise HTTPException(404, "Conversa não encontrada.")
    return row


def conversation_view(row):
    return {"id": row.id, "titulo": row.titulo, "fixada": row.fixada, "arquivada": row.arquivada,
            "criada_em": row.criada_em, "atualizada_em": row.atualizada_em}


def message_view(row):
    return {"id": row.id, "chave": str(row.chave), "pergunta": row.pergunta, "modo": row.modo, "estado": row.estado,
            "resposta": row.resposta, "criada_em": row.criada_em.isoformat(), "avaliacao": row.avaliacao}


def attachment_view(row):
    return {"id": row.id, "nome": row.nome, "formato": row.formato, "tamanho": row.tamanho,
            "resumo": row.resumo}


@router.get("/chat/estado")
def chat_status(user: CurrentUser):
    config = settings()
    return {"provedor": config.provider, "modelo": config.model if config.ready else None,
            "configurado": config.ready, "limite_anexo": attachment_limit(),
            "ferramentas": [{"id": key, "rotulo": label} for key, (label, _) in TOOLS.items()
                            if (key != "auditoria" or user.perfil == "TITULAR")
                            and (key != "conquistas" or user.perfil == "ESTAGIARIO")]}


@router.get("/chat/consumo")
def usage(db: DB, user: CurrentUser):
    cutoff = now() - timedelta(days=30)
    rows = db.execute(select(Usage.provedor, Usage.estado, func.count(), func.sum(Usage.requisicoes_reservadas),
                             func.sum(Usage.entrada), func.sum(Usage.saida))
                      .where(Usage.usuario_id == user.id, Usage.criado_em >= cutoff)
                      .group_by(Usage.provedor, Usage.estado))
    return [{"provedor": provider, "estado": state, "tentativas": count, "cota_reservada": reserved,
             "tokens_entrada": input_count, "tokens_saida": output_count}
            for provider, state, count, reserved, input_count, output_count in rows]


@router.get("/conversas")
def conversations(db: DB, user: CurrentUser, q: DatabaseText = Query("", max_length=120),
                  arquivo: bool = False, pagina: int = Query(1, ge=1, le=10000)):
    statement = select(Conversation).where(
        Conversation.usuario_id == user.id, Conversation.arquivada == arquivo, Conversation.excluida_em.is_(None),
    )
    if q.strip():
        statement = statement.where(or_(Conversation.titulo.icontains(q.strip(), autoescape=True),
            select(Turn.id).where(Turn.conversa_id == Conversation.id,
                                  Turn.pergunta.icontains(q.strip(), autoescape=True)).exists()))
    rows = db.scalars(statement.order_by(Conversation.fixada.desc(), Conversation.atualizada_em.desc(),
                                        Conversation.id).offset((pagina - 1) * 30).limit(31)).all()
    return {"itens": [conversation_view(row) for row in rows[:30]], "mais": len(rows) == 31}


@router.post("/conversas", status_code=201, dependencies=[Origin])
def create_conversation(body: NewConversation, db: DB, user: CurrentUser):
    db.execute(select(func.pg_advisory_xact_lock(73120958, user.id)))
    count = db.scalar(select(func.count(Conversation.id)).where(Conversation.usuario_id == user.id))
    if count >= integer_setting("SIGEP_AI_MAX_CONVERSATIONS", 200, 1, 2000):
        raise HTTPException(429, "Limite de conversas da conta alcançado.")
    row = Conversation(usuario_id=user.id, titulo=body.titulo, fixada=False, arquivada=False)
    db.add(row)
    db.commit()
    return conversation_view(row)


@router.get("/conversas/{conversation_id}")
def open_conversation(conversation_id: UUID, db: DB, user: CurrentUser,
                      antes_de: int | None = Query(None, gt=0)):
    conversation = own_conversation(db, user.id, conversation_id)
    query = select(Turn).where(Turn.conversa_id == conversation_id)
    if antes_de is not None:
        query = query.where(Turn.id < antes_de)
    turns = db.scalars(query.order_by(Turn.id.desc()).limit(41)).all()
    attachments = db.scalars(select(Attachment).where(Attachment.conversa_id == conversation_id)
                             .order_by(Attachment.criado_em)).all()
    return {**conversation_view(conversation), "mensagens": [message_view(row) for row in reversed(turns[:40])],
            "anteriores": turns[39].id if len(turns) == 41 else None,
            "anexos": [attachment_view(row) for row in attachments]}


@router.put("/conversas/{conversation_id}", dependencies=[Origin])
def edit_conversation(conversation_id: UUID, body: ConversationEdit, db: DB, user: CurrentUser):
    row = own_conversation(db, user.id, conversation_id, lock=True)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(row, field, value)
    db.commit()
    return conversation_view(row)


@router.delete("/conversas/{conversation_id}", status_code=204, dependencies=[Origin])
def delete_conversation(conversation_id: UUID, db: DB, user: CurrentUser):
    row = db.scalar(select(Conversation).where(
        Conversation.id == conversation_id, Conversation.usuario_id == user.id,
    ).with_for_update())
    if row is None:
        raise HTTPException(404, "Conversa não encontrada.")
    if row.excluida_em is None:
        row.excluida_em = now()
        db.execute(update(Turn).where(
            Turn.conversa_id == conversation_id, Turn.estado == "PROCESSANDO",
        ).values(estado="CANCELADA"))
        db.execute(update(Proposal).where(
            Proposal.conversa_id == conversation_id, Proposal.estado == "PENDENTE",
        ).values(estado="CANCELADA"))
        db.commit()


def attachment_limit():
    return integer_setting("SIGEP_AI_ATTACHMENT_MAX_BYTES", 5 * 1024 ** 2, 1024, 20 * 1024 ** 2)


def parse_attachment(extension, payload):
    try:
        response = subprocess.run(
            [sys.executable, str(PurePath(__file__).with_name("intelligence_documents.py")), extension],
            input=payload, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=12,
            # The fixed worker receives no application credentials and opens no user-supplied path.
            env={"PYTHONUTF8": "1", "OPENBLAS_NUM_THREADS": "1"},
        )
        if response.returncode:
            raise ValueError()
        return json.loads(response.stdout)
    except (subprocess.TimeoutExpired, ValueError):
        raise HTTPException(422, "Não foi possível extrair o conteúdo. Verifique formato e limites do arquivo.") from None


def validate_attachment(db, conversation_id, attachment_id):
    item = db.get(Attachment, attachment_id)
    if item is None or item.conversa_id != conversation_id:
        raise HTTPException(404, "Anexo não encontrado.")
    return item


def save_attachment(db, user_id, conversation_id, name, extension, payload, extracted):
    conversation = own_conversation(db, user_id, conversation_id, lock=True)
    if conversation.arquivada:
        raise HTTPException(409, "Restaure a conversa antes de anexar arquivos.")
    count, size = db.execute(select(func.count(Attachment.id), func.coalesce(func.sum(Attachment.tamanho), 0))
                             .where(Attachment.conversa_id == conversation_id)).one()
    if count >= 8 or size + len(payload) > 8 * attachment_limit():
        raise HTTPException(429, "Limite de anexos desta conversa alcançado.")
    summary = extracted["resumo"]
    if "planilhas" in summary:
        summary["planilhas"] = [{key: sheet[key] for key in ("nome", "colunas", "linhas")} for sheet in summary["planilhas"]]
    item = Attachment(conversa_id=conversation_id, nome=name, formato=extension, tamanho=len(payload),
                      conteudo=bytes(payload), resumo=summary)
    db.add(item)
    db.flush()
    db.add_all(Fragment(anexo_id=item.id, ordem=index, localizador=locator, texto=value)
               for index, (locator, value) in enumerate(extracted["fragmentos"], 1) if value)
    conversation.atualizada_em = now()
    db.commit()
    return attachment_view(item)


@router.put("/conversas/{conversation_id}/anexos", dependencies=[Origin])
async def upload(conversation_id: UUID, request: Request, db: DB, user: CurrentUser,
                 nome: DatabaseText = Query(min_length=3, max_length=160)):
    user_id = user.id
    await run_in_threadpool(own_conversation, db, user_id, conversation_id)
    db.rollback()
    extension = PurePath(nome).suffix.lower()
    if extension not in FORMATS or any(char in nome for char in ("/", "\\", "\n", "\r")):
        raise HTTPException(422, "Nome ou formato de anexo inválido.")
    maximum, payload = attachment_limit(), bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > maximum:
            raise HTTPException(413, "O anexo excede o limite configurado.")
        payload.extend(chunk)
    extracted = await run_in_threadpool(parse_attachment, extension, payload)
    return await run_in_threadpool(save_attachment, db, user_id, conversation_id, nome, extension, payload, extracted)


@router.get("/conversas/{conversation_id}/anexos/{attachment_id}")
def download(conversation_id: UUID, attachment_id: UUID, db: DB, user: CurrentUser):
    own_conversation(db, user.id, conversation_id)
    item = validate_attachment(db, conversation_id, attachment_id)
    return Response(item.conteudo, media_type="application/octet-stream",
                    headers={**NO_CACHE, "Content-Disposition": "attachment; filename*=UTF-8''" + quote(item.nome)})


@router.get("/conversas/{conversation_id}/anexos/{attachment_id}/comparacao.xlsx")
def download_comparison(conversation_id: UUID, attachment_id: UUID, db: DB, user: CurrentUser):
    own_conversation(db, user.id, conversation_id)
    item = validate_attachment(db, conversation_id, attachment_id)
    if item.formato not in {".csv", ".xlsx"}:
        raise HTTPException(422, "Selecione uma planilha XLSX ou CSV.")
    extracted = parse_attachment(item.formato, item.conteudo)
    try:
        return comparison_file(compare_sheet(db, extracted["resumo"].get("planilhas", [])))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


def document_search(db, conversation_id, question, identifiers):
    content = func.to_tsvector(REGCONFIG, Fragment.texto)
    query = func.websearch_to_tsquery(REGCONFIG, question[:400])
    statement = select(Fragment, Attachment.nome).join(Attachment).where(
        Attachment.conversa_id == conversation_id, content.op("@@")(query),
    )
    if identifiers:
        statement = statement.where(Attachment.id.in_(identifiers))
    rows = db.execute(statement.order_by(func.ts_rank_cd(content, query).desc(), Fragment.id).limit(5)).all()
    if not rows:
        keywords = [word for word in normalize(question[:400]).split() if len(word) >= 4
                    and word not in {"qual", "quais", "onde", "como", "sobre", "documento", "anexo", "diga", "mostre"}]
        if keywords:
            alternate = func.websearch_to_tsquery(REGCONFIG, " OR ".join(dict.fromkeys(keywords[:10])))
            broad = select(Fragment, Attachment.nome).join(Attachment).where(
                Attachment.conversa_id == conversation_id, content.op("@@")(alternate),
            )
            if identifiers:
                broad = broad.where(Attachment.id.in_(identifiers))
            rows = db.execute(broad.order_by(func.ts_rank_cd(content, alternate).desc(), Fragment.id).limit(5)).all()
    return [{"arquivo": name, "anexo_id": str(fragment.anexo_id), "localizador": fragment.localizador,
             "trecho": fragment.texto[:420]} for fragment, name in rows]


def inferred_tool(question):
    text = normalize(question)
    prefix = re.match(r"^(?:busque|buscar|procure|encontre) (?:patrimonios |bens )?(.*)$", text)
    if prefix and prefix[1]:
        return ToolInput(ferramenta="patrimonios", termo=prefix[1][:160])
    if any(word in text for word in ("estoque", "disponiveis", "reservados")):
        matched = re.search(r"\b(computadores?|cadeiras?|impressoras?|mesas?|microscopios?|monitores?)\b", text)
        term = re.sub(r"(?<=or)es$|s$", "", matched[0]) if matched else None
        return ToolInput(ferramenta="estoque", termo=term, **refinement(text))
    if "duplicidade" in text or "duplicidades" in text:
        return ToolInput(ferramenta="duplicidades")
    if "auditoria" in text:
        return ToolInput(ferramenta="auditoria")
    if ("meu" in text or "minha" in text) and any(word in text for word in ("nivel", "xp", "conquistas")):
        return ToolInput(ferramenta="conquistas")
    return ToolInput(ferramenta="indicadores", **refinement(text))


def refinement(text):
    filters = {}
    manufacturer = re.search(r"(?:da marca|do fabricante|fabricante|sao da|sao do) ([a-z0-9 -]{2,45})$", text)
    condition = re.search(r"(?:em |estado |conservacao )(bom|regular|ruim)(?: estado)?(?:$| )", text)
    if manufacturer:
        filters["fabricante"] = manufacturer[1].strip()
    if condition:
        filters["conservacao"] = condition[1]
    return filters


def previous_consultation(db, conversation_id):
    for turn in db.scalars(select(Turn).where(Turn.conversa_id == conversation_id, Turn.estado == "CONCLUIDA")
                           .order_by(Turn.id.desc()).limit(12)):
        if turn.resposta and turn.resposta.get("contexto"):
            return turn
    return None


def answer(db, user, conversation_id, body):
    question = body.pergunta
    result = {"texto": "", "dados": [], "escopo": [], "referencias": [], "artefatos": [], "destaques": [],
              "provedor": None, "modelo": None, "contexto": None}
    if body.modo == "tarefas":
        result["texto"] = ("Use o formulário de proposta para selecionar a operação e os registros. "
                           "A confirmação é feita separadamente com uma prévia dos dados.")
        return result, []
    if body.modo == "planilhas":
        if not body.anexos:
            result["texto"] = "Selecione uma planilha anexada para analisar ou comparar."
            return result, []
        for identifier in body.anexos:
            item = validate_attachment(db, conversation_id, identifier)
            sheets = item.resumo.get("planilhas", [])
            for sheet in sheets:
                result["dados"].append({"rotulo": f"{item.nome} · {sheet['nome']}", "valor": sheet["linhas"], "unidade": "linhas"})
            if not sheets:
                continue
            if "compar" in normalize(question):
                extracted = parse_attachment(item.formato, item.conteudo)
                rows = compare_sheet(db, extracted["resumo"].get("planilhas", []))
                counts = Counter(row["classificacao"] for row in rows)
                result["dados"].extend({"rotulo": label, "valor": count, "unidade": "registros"} for label, count in counts.items())
                result["artefatos"].append({"rotulo": "Comparação em Excel", "destino":
                    f"/api/analise/conversas/{conversation_id}/anexos/{identifier}/comparacao.xlsx"})
        result["texto"] = "Análise local das planilhas." if result["dados"] else "Nenhuma planilha tabular selecionada."
        return result, []
    if body.modo == "documentos" or (body.modo == "automatico" and body.anexos):
        result["referencias"] = document_search(db, conversation_id, question, body.anexos)
        result["texto"] = ("Trechos recuperados localmente. As referências indicam onde conferir a informação."
                           if result["referencias"] else "Nenhum trecho encontrado. Tente termos específicos do documento.")
        return result, []
    normalized = normalize(question)
    if body.modo == "automatico" and normalized.startswith(("gere uma planilha", "exporte o resultado", "baixe o resultado")):
        previous = previous_consultation(db, conversation_id)
        if previous and previous.resposta.get("dados"):
            result["texto"] = "Exportação dos resultados da última consulta desta conversa."
            result["artefatos"] = [{"rotulo": "Baixar Excel", "destino":
                f"/api/analise/conversas/{conversation_id}/mensagens/{previous.id}/artefato/xlsx"}]
            return result, []
    if body.modo == "relatorios":
        scope = body.consulta.model_dump(include={"categoria_id", "setor_id", "predio_id"}, exclude_none=True) if body.consulta else {}
        from urllib.parse import urlencode
        suffix = "?" + urlencode(scope) if scope else ""
        result["texto"] = "Relatórios preparados com os indicadores oficiais do SIGA."
        result["artefatos"] = [{"rotulo": f"Baixar {kind.upper()}", "destino": f"/api/relatorios/patrimonio/{kind}{suffix}"}
                               for kind in ("pdf", "xlsx")]
        return result, []
    tool = body.consulta or inferred_tool(question)
    if body.consulta is None and normalized.startswith(("e ", "apenas ", "mostre apenas ")):
        previous = previous_consultation(db, conversation_id)
        filters = refinement(normalized)
        if previous is None or not filters:
            result["texto"] = "Especifique o recorte. Posso refinar a consulta anterior por fabricante ou estado de conservação."
            return result, []
        context = previous.resposta["contexto"]
        tool = ToolInput.model_validate({**context["consulta"], **filters})
        question = context["pergunta"]
    data, scope, facts = read_tool(db, user, tool, question)
    label, target = TOOLS[tool.ferramenta]
    result.update(texto="Consulta realizada com dados do SIGA." if data else "Nenhum registro no recorte.",
                  dados=data[:25], escopo=scope, fontes=[{"rotulo": label, "destino": target}],
                  contexto={"consulta": tool.model_dump(), "pergunta": question[:800]})
    return result, facts


def suggested_title(body):
    context = " ".join(body.pergunta.split())
    context = re.sub(r"^(?:(?:olá|oi|bom dia|boa tarde|boa noite|por favor)\b[\s,.!?:-]*)+",
                     "", context, flags=re.IGNORECASE)
    context = re.sub(
        r"^(?:qual (?:é )?o |quais (?:são )?(?:os |as )?|(?:mostre|liste|exiba|busque|procure) (?:me )?)",
        "", context, flags=re.IGNORECASE,
    ).strip(" .!?;:,-")
    label = {
        "documentos": "Análise de documentos", "planilhas": "Análise de planilhas",
        "relatorios": "Relatórios patrimoniais", "tarefas": "Tarefa assistida",
    }.get(body.modo)
    if label is None and body.modo == "automatico" and body.anexos:
        label = "Análise de documentos"
    if label is None and body.consulta:
        label = TOOLS[body.consulta.ferramenta][0]
        context = body.consulta.termo or context
    if normalize(context) in {"", "ola", "oi", "tudo bem", "como voce esta", "obrigado", "obrigada"}:
        return label
    context = context[0].upper() + context[1:]
    title = context if label is None else f"{label} · {context}"
    if len(title) <= 80:
        return title
    shortened, _, _ = title[:80].rpartition(" ")
    return (shortened if len(shortened) >= 60 else title[:79]) + "…"


def begin_turn(db, user, conversation_id, body):
    db.execute(select(func.pg_advisory_xact_lock(73120958, user.id)))
    conversation = own_conversation(db, user.id, conversation_id, lock=True)
    if conversation.arquivada:
        raise HTTPException(409, "Restaure a conversa antes de enviar mensagens.")
    signature = {"sha256": sha256(json.dumps(body.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()}
    existing = db.scalar(select(Turn).where(Turn.conversa_id == conversation_id, Turn.chave == body.chave))
    if existing:
        if existing.solicitacao != signature:
            raise HTTPException(409, "A chave já foi usada em outra mensagem.")
        return message_view(existing), False, conversation.titulo
    for identifier in body.anexos:
        validate_attachment(db, conversation_id, identifier)
    active = db.scalar(select(Turn).where(Turn.conversa_id == conversation_id, Turn.estado == "PROCESSANDO"))
    instant = now()
    if active and active.criada_em > instant - timedelta(seconds=120):
        raise HTTPException(409, "Já existe uma resposta em processamento nesta conversa.")
    if active:
        active.estado = "FALHOU"
    if db.scalar(select(func.count(Turn.id)).where(Turn.conversa_id == conversation_id)) >= 500:
        raise HTTPException(429, "Limite de mensagens por conversa alcançado.")
    recent = db.scalar(select(func.count(Turn.id)).join(Conversation)
                       .where(Conversation.usuario_id == user.id, Turn.criada_em >= instant - timedelta(minutes=1)))
    if recent >= 12:
        raise HTTPException(429, "Limite local de mensagens por minuto alcançado.")
    row = Turn(conversa_id=conversation_id, chave=body.chave, pergunta=body.pergunta, modo=body.modo,
               solicitacao=signature, estado="PROCESSANDO", resposta=None)
    if conversation.titulo == DEFAULT_TITLE:
        conversation.titulo = suggested_title(body) or DEFAULT_TITLE
    conversation.atualizada_em = instant
    db.add(row)
    db.flush()
    view = message_view(row)
    title = conversation.titulo
    db.commit()
    return view, True, title


def prepare(user_id, conversation_id, body):
    from .models import User

    with Session(engine) as db:
        actor = db.get(User, user_id)
        if not actor or not actor.ativo:
            raise ValueError("A sessão não autoriza esta consulta.")
        try:
            return answer(db, actor, conversation_id, body)
        except (ValueError, HTTPException) as exc:
            text = exc.detail if isinstance(exc, HTTPException) else str(exc)
            return {"texto": text, "dados": [], "escopo": [], "referencias": [], "artefatos": []}, []


def mark_turn(identifier, state, result=None):
    with Session(engine) as db:
        row = db.get(Turn, identifier, with_for_update=True)
        if row.estado == "PROCESSANDO":
            row.estado, row.resposta = state, result
        view = message_view(row)
        db.commit()
        return view


def line(event, **fields):
    return json.dumps({"evento": event, **fields}, ensure_ascii=False) + "\n"


@router.post("/conversas/{conversation_id}/mensagens", dependencies=[Origin])
async def send(conversation_id: UUID, body: ChatInput, db: DB, user: CurrentUser):
    user_id = user.id
    message, created, title = await run_in_threadpool(begin_turn, db, user, conversation_id, body)
    db.close()

    async def stream():
        if not created:
            yield line("mensagem", mensagem=message, titulo=title)
            return
        try:
            yield line("processando", chave=message["chave"], titulo=title)
            result, facts = await run_in_threadpool(prepare, user_id, conversation_id, body)
            if facts:
                yield line("consulta", dados=result["dados"], escopo=result["escopo"])
                try:
                    highlights, model, provider = await provider_highlights(user_id, conversation_id, facts)
                    result.update(destaques=highlights, modelo=model, provedor=provider)
                except (ValueError, TimeoutError, httpx.HTTPError):
                    result["aviso"] = "O provedor está indisponível ou no limite. Os dados foram calculados no SIGA."
            view = await run_in_threadpool(mark_turn, message["id"], "CONCLUIDA", result)
            yield line("mensagem", mensagem=view)
        except (asyncio.CancelledError, GeneratorExit):
            mark_turn(message["id"], "CANCELADA")
            raise
        except Exception:
            view = mark_turn(message["id"], "FALHOU", {"texto": "Não foi possível processar a mensagem. Tente novamente."})
            yield line("mensagem", mensagem=view)

    return StreamingResponse(stream(), media_type="application/x-ndjson", headers={**NO_CACHE, "X-Accel-Buffering": "no"})


@router.post("/conversas/{conversation_id}/mensagens/{key}/cancelar", dependencies=[Origin])
def cancel(conversation_id: UUID, key: UUID, db: DB, user: CurrentUser):
    own_conversation(db, user.id, conversation_id)
    row = db.scalar(select(Turn).where(Turn.conversa_id == conversation_id, Turn.chave == key).with_for_update())
    if row is None:
        raise HTTPException(404, "Mensagem não encontrada.")
    if row.estado == "PROCESSANDO":
        row.estado = "CANCELADA"
    result = message_view(row)
    db.commit()
    return result


@router.put("/conversas/{conversation_id}/mensagens/{identifier}/avaliacao", dependencies=[Origin])
def rate(conversation_id: UUID, identifier: int, body: Feedback, db: DB, user: CurrentUser):
    own_conversation(db, user.id, conversation_id)
    changed = db.execute(update(Turn).where(Turn.conversa_id == conversation_id, Turn.id == identifier,
                                            Turn.estado == "CONCLUIDA").values(avaliacao=body.util)).rowcount
    if not changed:
        raise HTTPException(404, "Resposta não encontrada.")
    db.commit()
    return {"util": body.util}


@router.get("/conversas/{conversation_id}/mensagens/{identifier}/artefato/{formato}")
def result_file(conversation_id: UUID, identifier: int, formato: Literal["xlsx", "csv", "txt", "md"],
                db: DB, user: CurrentUser):
    own_conversation(db, user.id, conversation_id)
    row = db.scalar(select(Turn).where(Turn.conversa_id == conversation_id, Turn.id == identifier,
                                     Turn.estado == "CONCLUIDA"))
    if row is None or not row.resposta or not row.resposta.get("dados"):
        raise HTTPException(404, "Resultado de consulta não encontrado.")
    if row.criada_em < now() - timedelta(hours=integer_setting("SIGEP_AI_RESULT_TTL_HOURS", 24, 1, 168)):
        raise HTTPException(410, "O prazo de exportação desta resposta terminou. Execute uma nova consulta.")
    headers = ("Indicador", "Resultado", "Unidade")
    values = [(item["rotulo"], item["valor"], item["unidade"]) for item in row.resposta["dados"]]
    if formato == "xlsx":
        buffer = BytesIO()
        workbook = Workbook(write_only=True)
        styled_sheet(workbook, "Resultado", "SIGA · Resultado da consulta", headers, (54, 24, 20), values)
        workbook.save(buffer)
        content, media = buffer.getvalue(), XLSX_TYPE
    elif formato == "csv":
        buffer = StringIO()
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(headers)
        for fields in values:
            writer.writerow(["'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@"))
                             else value for value in fields])
        content, media = buffer.getvalue().encode("utf-8-sig"), "text/csv"
    else:
        text = "\n".join(f"{label} · {value if value is not None else 'Não informado'} · {unit}"
                         for label, value, unit in values)
        content, media = text, "text/markdown" if formato == "md" else "text/plain"
    return Response(content, media_type=media, headers={
        **NO_CACHE, "Content-Disposition": f'attachment; filename="siga-consulta.{formato}"',
    })
