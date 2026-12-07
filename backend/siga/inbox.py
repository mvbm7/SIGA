from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, update, func, literal, union_all
from sqlalchemy.dialects.postgresql import insert

from .auth import CurrentUser, DB, now, require_origin
from .models import Notification

router = APIRouter(prefix="/notificacoes")


class Reading(BaseModel):
    lida: bool


def notify(db, recipient, kind, key, title, message, related_id):
    db.execute(insert(Notification).values(
        destinatario_id=recipient, tipo=kind, chave=key, titulo=title, mensagem=message,
        referencia_id=related_id,
    ).on_conflict_do_nothing(index_elements=[Notification.destinatario_id, Notification.chave]))


def authorized(user):
    rules = [Notification.destinatario_id == user.id]
    if user.perfil != "TITULAR":
        rules.append(Notification.tipo != "AUDITORIA")
    return rules


def target(kind, related_id):
    if kind == "SEGURANCA":
        return "/perfil?aba=seguranca"
    if kind == "ESTOQUE":
        return "/estoque"
    if kind == "CONQUISTA":
        return "/perfil?aba=conquistas"
    if kind == "AUDITORIA":
        return f"/auditoria?sessao={related_id}"
    if kind == "DUPLICIDADE":
        return f"/patrimonios/duplicidades?suspeita={related_id}"
    if kind == "DUPLICIDADE_LOTE":
        return f"/patrimonios/duplicidades?lote={related_id}"
    return f"/historico?lote={related_id}"


@router.get("")
def list_notifications(db: DB, user: CurrentUser, pagina: int = Query(1, ge=1, le=100000),
                       nao_lidas: bool = False):
    rules = authorized(user)
    unread = Notification.lida_em.is_(None)
    if nao_lidas:
        rules.append(unread)
    rows = db.scalars(select(Notification).where(*rules).order_by(Notification.id.desc())
                      .offset((pagina - 1) * 15).limit(15))
    return {"itens": [{"id": row.id, "tipo": row.tipo, "titulo": row.titulo, "mensagem": row.mensagem,
                       "criada_em": row.criada_em, "lida": row.lida_em is not None,
                       "destino": target(row.tipo, row.referencia_id)}
                      for row in rows],
            "total": db.scalar(select(func.count()).select_from(Notification).where(*rules))}


@router.get("/nao-lidas")
def unread_count(db: DB, user: CurrentUser):
    return {"total": db.scalar(select(func.count()).select_from(Notification)
                               .where(*authorized(user), Notification.lida_em.is_(None)))}


@router.put("/lidas", status_code=204, dependencies=[Depends(require_origin)])
def mark_all(db: DB, user: CurrentUser):
    db.execute(update(Notification).where(*authorized(user), Notification.lida_em.is_(None)).values(lida_em=now()))
    db.commit()


@router.put("/{notification_id}", status_code=204, dependencies=[Depends(require_origin)])
def mark(notification_id: int, body: Reading, db: DB, user: CurrentUser):
    row = db.scalar(select(Notification).where(*authorized(user), Notification.id == notification_id).with_for_update())
    if row is None:
        raise HTTPException(404, "Notificação não encontrada.")
    row.lida_em = (row.lida_em or now()) if body.lida else None
    db.commit()


@router.get("/pendencias")
def pending(db: DB, user: CurrentUser, pagina: int = Query(1, ge=1, le=100000)):
    from .audit import AuditSession
    from .duplicates import ACTIVE, Suspect

    duplicates = select(
        Suspect.id.label("id"), literal("DUPLICIDADE").label("tipo"),
        literal("Possível duplicidade").label("titulo"), Suspect.criterio.label("mensagem"),
        Suspect.identificada_em.label("criada_em"),
    ).where(Suspect.status.in_(ACTIVE))
    query = duplicates
    if user.perfil == "TITULAR":
        audits = select(AuditSession.id, literal("AUDITORIA"), AuditSession.titulo,
                        func.concat("Sessão ", func.lower(AuditSession.status)),
                        func.coalesce(AuditSession.encerrada_em, AuditSession.aberta_em)).where(
            AuditSession.titular_id == user.id, AuditSession.status.in_(("ABERTA", "INCOMPLETO")),
        )
        query = union_all(duplicates, audits)
    entries = query.subquery()
    rows = db.execute(select(entries).order_by(entries.c.criada_em.desc(), entries.c.tipo, entries.c.id.desc())
                      .offset((pagina - 1) * 15).limit(15)).mappings()
    labels = {"SERIE_IGUAL": "Número de série idêntico", "SERIE_PROXIMA": "Número de série semelhante",
              "DADOS_COINCIDENTES": "Dados cadastrais coincidentes", "Sessão incompleto": "Sessão encerrada com itens incompletos",
              "Sessão aberta": "Aguardando conclusão"}
    return {"itens": [{**row, "mensagem": labels.get(row["mensagem"], row["mensagem"]),
                       "destino": target(row["tipo"], row["id"])} for row in rows],
            "total": db.scalar(select(func.count()).select_from(entries))}
