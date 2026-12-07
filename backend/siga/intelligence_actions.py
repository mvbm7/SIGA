from datetime import timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, text

from . import assets, stock
from .auth import COOKIE, CurrentUser, DB, digest, now, require_origin
from .intelligence_chat import own_conversation
from .intelligence_models import Proposal
from .models import Asset, LoginSession
from .schemas import AssetEdit, AssetInput, ReferenceID, ShortText
from .stock_models import ApprovedReservation, StockEvent, StockItem

router = APIRouter(prefix="/analise/conversas/{conversation_id}/propostas")
Origin = Depends(require_origin)


class StockProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operacao: Literal["ENTRADA", "SAIDA", "RESERVA"]
    grupo_id: ReferenceID
    bem_ids: list[ReferenceID] = Field(min_length=1, max_length=20)
    justificativa: ShortText


class AssetUpdateProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operacao: Literal["EDITAR"]
    bem_id: ReferenceID
    campo: Literal["descricao", "estado_conservacao", "fabricante", "modelo", "numero_serie"]
    valor: ShortText
    justificativa: ShortText


class AssetCreateProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operacao: Literal["CADASTRAR"]
    ficha: AssetInput
    justificativa: ShortText


Input = Annotated[StockProposal | AssetUpdateProposal | AssetCreateProposal, Field(discriminator="operacao")]


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmar: Literal[True]
    bens_selecionados: list[ReferenceID] | None = Field(default=None, min_length=1, max_length=20)


def session_id(db, request, user_id):
    result = db.scalar(select(LoginSession.identificador).where(LoginSession.usuario_id == user_id,
        LoginSession.expira_em > now(), LoginSession.token_hash == digest(request.cookies.get(COOKIE, ""))))
    if not result:
        raise HTTPException(401, "Entre novamente para confirmar a proposta.")
    return result


def load_proposal(db, user, conversation_id, proposal_id):
    own_conversation(db, user.id, conversation_id, lock=True)
    row = db.scalar(select(Proposal).where(Proposal.id == proposal_id, Proposal.conversa_id == conversation_id,
                                         Proposal.usuario_id == user.id).with_for_update())
    if row is None:
        raise HTTPException(404, "Proposta não encontrada.")
    return row


def stock_snapshot(db, body):
    group = stock.active_group(db, body.grupo_id)
    stock.valid_assets(db, body.bem_ids)
    snapshot = {}
    for asset_id in sorted(body.bem_ids):
        asset = db.get(Asset, asset_id)
        item = db.get(StockItem, asset_id)
        reservation = db.get(ApprovedReservation, asset_id)
        if body.operacao == "ENTRADA" and item is not None:
            raise HTTPException(409, "Um dos bens já está vinculado ao estoque.")
        if body.operacao in ("SAIDA", "RESERVA") and (not item or item.grupo_id != group.id or reservation):
            raise HTTPException(409, "Um dos bens está fora do grupo ou tem reserva aprovada.")
        if body.operacao == "RESERVA" and not item.disponivel:
            raise HTTPException(409, "Um dos bens está indisponível.")
        snapshot[str(asset_id)] = {"versao": asset.versao, "patrimonio": asset.numero_patrimonio,
                                   "nome": asset.nome, "vinculo": stock.item_view(item)}
    return {"grupo": stock.group_view(group), "bens": snapshot}


def view(row):
    return {"id": row.id, "operacao": row.operacao, "justificativa": row.justificativa, "anterior": row.anterior,
            "parametros": row.parametros, "estado": row.estado if row.confirmada_em or row.expira_em > now()
            or row.estado != "PENDENTE" else "OBSOLETA", "expira_em": row.expira_em, "confirmada_em": row.confirmada_em}


@router.get("")
def proposals(conversation_id: UUID, db: DB, user: CurrentUser):
    own_conversation(db, user.id, conversation_id)
    rows = db.scalars(select(Proposal).where(Proposal.conversa_id == conversation_id)
                     .order_by(Proposal.criada_em.desc()).limit(30))
    return {"itens": [view(row) for row in rows]}


@router.post("", status_code=201, dependencies=[Origin])
def make_proposal(conversation_id: UUID, body: Input, db: DB, user: CurrentUser, request: Request):
    conversation = own_conversation(db, user.id, conversation_id, lock=True)
    if conversation.arquivada:
        raise HTTPException(409, "Restaure a conversa antes de criar uma proposta.")
    if db.scalar(select(func.count(Proposal.id)).where(Proposal.conversa_id == conversation_id)) >= 100:
        raise HTTPException(429, "Limite de propostas desta conversa alcançado.")
    if isinstance(body, StockProposal):
        before = stock_snapshot(db, body)
    elif isinstance(body, AssetUpdateProposal):
        asset = assets.get_asset(db, body.bem_id)
        before = {"bem_id": asset.id, "versao": asset.versao, "patrimonio": asset.numero_patrimonio,
                  "valor": getattr(asset, body.campo)}
        values = AssetInput.model_validate(asset, from_attributes=True).model_dump(mode="json")
        AssetEdit.model_validate({**values, "versao": asset.versao, body.campo: body.valor})
    else:
        existing = db.scalar(select(Asset.id).where(Asset.numero_patrimonio == body.ficha.numero_patrimonio))
        if existing is not None:
            raise HTTPException(409, "O número patrimonial já está cadastrado.")
        before = {}
    params = body.model_dump(mode="json", exclude={"operacao", "justificativa"})
    row = Proposal(conversa_id=conversation_id, usuario_id=user.id, sessao_id=session_id(db, request, user.id),
                   operacao=body.operacao, parametros=params, anterior=before,
                   justificativa=body.justificativa, estado="PENDENTE", expira_em=now() + timedelta(minutes=15))
    db.add(row)
    db.commit()
    return view(row)


def confirmation_result(db, proposal):
    response = view(proposal)
    if proposal.operacao in {"RESERVA", "ENTRADA", "SAIDA"}:
        event = db.scalar(select(StockEvent).where(StockEvent.autor_id == proposal.usuario_id,
                                                   StockEvent.chave == str(proposal.id)))
        if event is not None:
            response["registro_id"] = event.registro_id
        response["destino"] = "/estoque"
    else:
        identifier = proposal.parametros.get("bem_id")
        if identifier is None:
            identifier = db.scalar(select(Asset.id).where(
                Asset.numero_patrimonio == proposal.parametros["ficha"]["numero_patrimonio"]))
        response["registro_id"] = identifier
        response["destino"] = f"/patrimonios/{identifier}"
    return response


@router.post("/{proposal_id}/confirmar", dependencies=[Origin])
def confirm(conversation_id: UUID, proposal_id: UUID, body: Confirmation, db: DB, user: CurrentUser, request: Request):
    proposal = load_proposal(db, user, conversation_id, proposal_id)
    if session_id(db, request, user.id) != proposal.sessao_id:
        raise HTTPException(403, "Confirme na sessão que criou a proposta.")
    if proposal.estado == "CONFIRMADA":
        return confirmation_result(db, proposal)
    if proposal.estado != "PENDENTE" or proposal.expira_em <= now():
        raise HTTPException(409, "Esta proposta expirou ou foi cancelada.")
    if own_conversation(db, user.id, conversation_id).arquivada:
        raise HTTPException(409, "Restaure a conversa para confirmar.")
    if user.perfil not in {"TITULAR", "ESTAGIARIO"}:
        raise HTTPException(403, "Perfil sem autorização para a operação.")
    proposal.estado, proposal.confirmada_em = "CONFIRMADA", now()
    params = proposal.parametros
    if proposal.operacao in {"RESERVA", "ENTRADA", "SAIDA"}:
        original_ids = params["bem_ids"]
        selected = body.bens_selecionados if body.bens_selecionados is not None else original_ids
        if not set(selected).issubset(original_ids) or len(selected) != len(set(selected)):
            raise HTTPException(422, "Selecione apenas bens da proposta.")
        stock_request = StockProposal(operacao=proposal.operacao, grupo_id=params["grupo_id"],
                                      bem_ids=selected, justificativa=proposal.justificativa)
        db.execute(text("SELECT pg_advisory_xact_lock(73120942)"))
        current = stock_snapshot(db, stock_request)
        approved = proposal.anterior
        if current["grupo"] != approved["grupo"] or any(
            data != approved["bens"][key] for key, data in current["bens"].items()
        ):
            raise HTTPException(409, "Os registros mudaram. Crie uma nova proposta.")
        proposal.parametros = {**params, "confirmados": selected}
        stock.register(stock.RecordInput(tipo=proposal.operacao, grupo_id=params["grupo_id"], bem_ids=selected,
                                         chave=proposal.id, justificativa="IA: " + proposal.justificativa), db, user)
    elif body.bens_selecionados is not None:
        raise HTTPException(422, "Esta operação não permite selecionar bens.")
    elif proposal.operacao == "CADASTRAR":
        assets.create(AssetInput.model_validate(params["ficha"]), db, user)
    else:
        asset = assets.get_asset(db, params["bem_id"], lock=True)
        if asset.versao != proposal.anterior["versao"]:
            raise HTTPException(409, "A ficha mudou. Crie uma nova proposta.")
        values = AssetInput.model_validate(asset, from_attributes=True).model_dump(mode="json")
        edit = AssetEdit.model_validate({**values, "versao": asset.versao, params["campo"]: params["valor"]})
        assets.save_asset(db, user, edit, asset)
    db.commit()
    return confirmation_result(db, proposal)


@router.post("/{proposal_id}/cancelar", dependencies=[Origin])
def cancel(conversation_id: UUID, proposal_id: UUID, db: DB, user: CurrentUser):
    proposal = load_proposal(db, user, conversation_id, proposal_id)
    if proposal.estado != "PENDENTE":
        raise HTTPException(409, "A proposta não está pendente.")
    proposal.estado = "CANCELADA"
    db.commit()
    return view(proposal)
