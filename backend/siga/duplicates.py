from datetime import datetime, timedelta
from difflib import SequenceMatcher
from hashlib import sha256
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Identity, Index, String, UniqueConstraint
from sqlalchemy import case, func, or_, select, tuple_
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.orm import Mapped, aliased, mapped_column

from .auth import CurrentUser, DB, now, require_origin
from .inbox import notify
from .models import Asset, Base, History, User
from .schemas import AssetInput, DatabaseText, ReferenceID
from .search import ACCENTS, FOLDED, words

router = APIRouter(prefix="/duplicidades")
ACTIVE = ("PENDENTE", "CONFIRMADA")
LEVELS = Literal["ALTA", "MEDIA", "BAIXA"]
STATES = Literal["PENDENTE", "CONFIRMADA", "DISTINTOS", "CORRIGIDA", "SEM_EVIDENCIA"]
CRITERIA = Literal["SERIE_IGUAL", "SERIE_PROXIMA", "DADOS_COINCIDENTES"]
FIELDS = ("nome", "descricao", "fabricante", "modelo", "categoria_id", "numero_serie",
          "data_aquisicao", "valor_aquisicao", "predio_id", "setor_id", "sala_id")
GENERIC = {"", "0", "0000", "na", "nd", "sn", "semserie", "naoinformado",
           "desconhecido", "semnumero", "unknown", "naoseaplica", "generico", "naoconsta", "semdados"}


def serial_column(value):
    return func.regexp_replace(func.translate(func.lower(value), ACCENTS, FOLDED), r"[^a-z0-9]", "", "g")


class Suspect(Base):
    __tablename__ = "suspeita_duplicidade"
    __table_args__ = (
        UniqueConstraint("bem_a_id", "bem_b_id"),
        CheckConstraint("bem_a_id < bem_b_id"),
        CheckConstraint("status IN ('PENDENTE','CONFIRMADA','DISTINTOS','CORRIGIDA','SEM_EVIDENCIA')"),
        CheckConstraint("confianca IN ('ALTA','MEDIA','BAIXA')"),
        CheckConstraint("criterio IN ('SERIE_IGUAL','SERIE_PROXIMA','DADOS_COINCIDENTES')"),
        Index("ix_suspeita_status_data", "status", "identificada_em", "id"),
        Index("ix_suspeita_bem_b", "bem_b_id"),
    )
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    bem_a_id: Mapped[int] = mapped_column(ForeignKey("bem.id"))
    bem_b_id: Mapped[int] = mapped_column(ForeignKey("bem.id"))
    lote_id: Mapped[int | None] = mapped_column(ForeignKey("lote_importacao.id"), index=True)
    status: Mapped[str] = mapped_column(String(16))
    confianca: Mapped[str] = mapped_column(String(5))
    criterio: Mapped[str] = mapped_column(String(22))
    motivos: Mapped[list] = mapped_column(JSONB)
    assinatura: Mapped[str] = mapped_column(String(64))
    identificada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    verificada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolvida_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReviewEvent(Base):
    __tablename__ = "revisao_duplicidade"
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    suspeita_id: Mapped[int] = mapped_column(ForeignKey("suspeita_duplicidade.id"), index=True)
    autor_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    ocorrido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    acao: Mapped[str] = mapped_column(String(16))
    justificativa: Mapped[str]
    evidencia: Mapped[dict] = mapped_column(JSONB)


Index("ix_bem_serie_duplicidade", serial_column(Asset.numero_serie), Asset.id)
Index("ix_bem_fabricante_modelo_duplicidade", func.lower(Asset.fabricante), func.lower(Asset.modelo), Asset.id)
Index("ix_bem_aquisicao_categoria_duplicidade", Asset.data_aquisicao, Asset.valor_aquisicao, Asset.categoria_id)


def normalized(value):
    return " ".join(words(value or ""))


def serial(value):
    cleaned = "".join(words(value or ""))
    return cleaned if len(cleaned) >= 4 and cleaned not in GENERIC and set(cleaned) != {"0"} else ""


def equal(a, b, field):
    x, y = getattr(a, field), getattr(b, field)
    if isinstance(x, str) or isinstance(y, str):
        x, y = normalized(x), normalized(y)
    return x is not None and x != "" and x == y


def compare(a, b):
    first, second = serial(a.numero_serie), serial(b.numero_serie)
    maker = equal(a, b, "fabricante")
    model = equal(a, b, "modelo")
    category = equal(a, b, "categoria_id")
    acquisition = equal(a, b, "data_aquisicao") and equal(a, b, "valor_aquisicao")
    location = equal(a, b, "predio_id") and equal(a, b, "setor_id")
    same_room = location and equal(a, b, "sala_id")
    context = [label for valid, label in ((maker, "Fabricante coincide"), (model, "Modelo coincide"),
               (category, "Categoria coincide"), (acquisition, "Data e valor de aquisição coincidem"),
               (location, "Prédio e setor coincidem"), (same_room, "Sala coincide")) if valid]
    if first and first == second:
        conflicting = any(getattr(a, field) and getattr(b, field) and not equal(a, b, field)
                          for field in ("fabricante", "modelo"))
        return ("MEDIA" if conflicting else "ALTA", "SERIE_IGUAL", ["Número de série idêntico após normalização", *context])
    if first and second and maker and model and min(len(first), len(second)) >= 5:
        similar = SequenceMatcher(None, first, second, autojunk=False).ratio() >= .8
        if similar:
            return ("MEDIA", "SERIE_PROXIMA", ["Número de série semelhante", *context])
    if first and second:
        return None
    a_desc, b_desc = normalized(a.descricao), normalized(b.descricao)
    if (maker and model and category and acquisition and location and len(a_desc) >= 24 and len(b_desc) >= 24
            and SequenceMatcher(None, a_desc, b_desc, autojunk=False).ratio() >= .9
            and SequenceMatcher(None, normalized(a.nome), normalized(b.nome), autojunk=False).ratio() >= .8):
        return ("BAIXA", "DADOS_COINCIDENTES", ["Nome e descrição semelhantes", *context])
    return None


def candidates(db, body, exclude=None):
    serial_value = serial(body.numero_serie)
    rules = []
    if serial_value:
        rules.append(serial_column(Asset.numero_serie) == serial_value)
    if body.fabricante and body.modelo:
        rules.append((func.lower(Asset.fabricante) == body.fabricante.lower())
                     & (func.lower(Asset.modelo) == body.modelo.lower()))
    if body.data_aquisicao and body.valor_aquisicao is not None and body.categoria_id:
        rules.append((Asset.data_aquisicao == body.data_aquisicao) & (Asset.valor_aquisicao == body.valor_aquisicao)
                     & (Asset.categoria_id == body.categoria_id))
    if not rules:
        return []
    stmt = select(Asset).where(or_(*rules))
    if exclude is not None:
        stmt = stmt.where(Asset.id != exclude)
    order = [Asset.id]
    if serial_value:
        order.insert(0, case((serial_column(Asset.numero_serie) == serial_value, 0), else_=1))
    return db.scalars(stmt.order_by(*order).limit(100)).all()


def check(db, body, exclude=None, check_identity=True):
    exact = db.scalar(select(Asset).where(Asset.numero_patrimonio == body.numero_patrimonio)) if check_identity else None
    matches = []
    for asset in candidates(db, body, exclude):
        if asset is exact:
            continue
        if evidence := compare(body, asset):
            level, criterion, reasons = evidence
            matches.append({**brief(asset), "confianca": level, "criterio": criterion, "motivos": reasons})
    matches.sort(key=lambda result: {"ALTA": 0, "MEDIA": 1, "BAIXA": 2}[result["confianca"]])
    return {"conflito": brief(exact) if exact and exact.id != exclude else None, "suspeitas": matches[:6]}


def brief(asset):
    return {"id": asset.id, "numero_patrimonio": asset.numero_patrimonio, "nome": asset.nome,
            "fabricante": asset.fabricante, "modelo": asset.modelo, "numero_serie": asset.numero_serie}


def fingerprint(a, b, criterion):
    def values(asset):
        keys = ("fabricante", "modelo", "categoria_id")
        if criterion == "DADOS_COINCIDENTES":
            keys += ("nome", "descricao", "data_aquisicao", "valor_aquisicao", "predio_id", "setor_id")
        data = [getattr(asset, key) for key in keys]
        return [serial(asset.numero_serie), *(normalized(value) if isinstance(value, str) else value for value in data)]

    return sha256(repr((criterion, values(a), values(b))).encode()).hexdigest()


def reconcile(db, asset, author_id=None, batch_id=None, may_resolve=False):
    others = {other.id: other for other in candidates(db, asset, asset.id)}
    pairs = db.scalars(select(Suspect).where(or_(Suspect.bem_a_id == asset.id, Suspect.bem_b_id == asset.id))).all()
    for pair in pairs:
        other_id = pair.bem_b_id if pair.bem_a_id == asset.id else pair.bem_a_id
        if other_id not in others:
            others[other_id] = db.get(Asset, other_id)
    alerts = 0
    for other in others.values():
        a, b = sorted((asset, other), key=lambda item: item.id)
        evidence = compare(a, b)
        now_at = now()
        if evidence:
            level, criterion, reasons = evidence
            signature = fingerprint(a, b, criterion)
            created = db.scalar(insert(Suspect).values(
                bem_a_id=a.id, bem_b_id=b.id, lote_id=batch_id, status="PENDENTE", confianca=level, criterio=criterion,
                motivos=reasons, assinatura=signature, verificada_em=now_at,
            ).on_conflict_do_nothing(index_elements=[Suspect.bem_a_id, Suspect.bem_b_id]).returning(Suspect.id))
            if created:
                if level != "BAIXA":
                    alerts += 1
                    if author_id and not batch_id:
                        notify(db, author_id, "DUPLICIDADE", f"suspeita:{created}", "Possível duplicidade",
                               f"{a.numero_patrimonio} e {b.numero_patrimonio} · {level} · {reasons[0]}", created)
                continue
        pair = db.scalar(select(Suspect).where(Suspect.bem_a_id == a.id, Suspect.bem_b_id == b.id)
                         .with_for_update().execution_options(populate_existing=True))
        if pair is None:
            continue
        pair.verificada_em = now_at
        if evidence:
            previous_level = pair.confianca
            if pair.assinatura != signature:
                returned = pair.status in {"DISTINTOS", "SEM_EVIDENCIA", "CORRIGIDA"}
                if returned:
                    pair.status = "PENDENTE"
                    pair.resolvida_em = None
                    db.add(ReviewEvent(suspeita_id=pair.id, autor_id=author_id, acao="REAVALIADA",
                                       justificativa="Os dados usados na detecção mudaram.",
                                       evidencia={"versao_a": a.versao, "versao_b": b.versao}))
                if level == "ALTA" and (returned or previous_level != level):
                    alerts += 1
                    if author_id and not batch_id:
                        notify(db, author_id, "DUPLICIDADE", f"suspeita:{pair.id}:{signature[:16]}",
                               "Suspeita de alta confiança", reasons[0], pair.id)
            pair.confianca, pair.criterio, pair.motivos, pair.assinatura = level, criterion, reasons, signature
        elif may_resolve and pair.status in ACTIVE:
            corrected = pair.status == "CONFIRMADA"
            if corrected and not (serial(a.numero_serie) and serial(b.numero_serie)
                                  and serial(a.numero_serie) != serial(b.numero_serie)):
                continue
            pair.status = "CORRIGIDA" if corrected else "SEM_EVIDENCIA"
            pair.resolvida_em = now_at
            db.add(ReviewEvent(suspeita_id=pair.id, autor_id=author_id, acao=pair.status,
                               justificativa="A edição eliminou os sinais usados na detecção.",
                               evidencia={"bem_id": asset.id, "versao": asset.versao,
                                          "versao_a": a.versao, "versao_b": b.versao}))
            if corrected and author_id:
                notify(db, author_id, "DUPLICIDADE", f"correcao:{pair.id}:{asset.id}:{asset.versao}",
                       "Duplicidade corrigida", f"Fichas {a.numero_patrimonio} e {b.numero_patrimonio}.", pair.id)
    return alerts


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dados: AssetInput
    bem_id: ReferenceID | None = None


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decisao: Literal["CONFIRMADA", "DISTINTOS"]
    justificativa: Annotated[DatabaseText, StringConstraints(min_length=5, max_length=2000)]
    assinatura: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")] | None = None


@router.post("/verificar", dependencies=[Depends(require_origin)])
def verify(body: Draft, db: DB, user: CurrentUser):
    return check(db, body.dados, body.bem_id)


def present(pair, a, b):
    return {
        "id": pair.id, "assinatura": pair.assinatura, "status": pair.status, "confianca": pair.confianca, "criterio": pair.criterio,
        "motivos": pair.motivos, "identificada_em": pair.identificada_em,
        "bens": [{**brief(item), **{key: getattr(item, key) for key in FIELDS}} for item in (a, b)],
    }


@router.get("")
def list_pairs(db: DB, user: CurrentUser, pagina: int = Query(1, ge=1, le=100000),
               status: STATES | Literal["ATIVAS", "REVISADAS"] | None = None,
               confianca: LEVELS | None = None, criterio: CRITERIA | None = None,
               q: str = Query("", max_length=160), lote: ReferenceID | None = None):
    a, b = aliased(Asset), aliased(Asset)
    query = select(Suspect, a, b).join(a, a.id == Suspect.bem_a_id).join(b, b.id == Suspect.bem_b_id)
    if status:
        statuses = ACTIVE if status == "ATIVAS" else ("DISTINTOS", "CONFIRMADA", "CORRIGIDA") if status == "REVISADAS" else (status,)
        query = query.where(Suspect.status.in_(statuses))
    if confianca:
        query = query.where(Suspect.confianca == confianca)
    if criterio:
        query = query.where(Suspect.criterio == criterio)
    if lote is not None:
        query = query.where(Suspect.lote_id == lote)
    term = q.replace("\0", "").strip()
    if term:
        query = query.where(or_(*(column.icontains(term, autoescape=True)
                                for column in (a.nome, a.numero_patrimonio, b.nome, b.numero_patrimonio))))
    results = db.execute(query.order_by(Suspect.identificada_em.desc(), Suspect.id.desc()).offset((pagina - 1) * 15).limit(15))
    return {"itens": [present(*row) for row in results], "total": db.scalar(select(func.count()).select_from(query.subquery()))}


@router.get("/indicadores")
def indicators(db: DB, user: CurrentUser):
    totals = dict(db.execute(select(Suspect.status, func.count()).group_by(Suspect.status)).all())
    active = Suspect.status.in_(ACTIVE)
    involved = (select(Suspect.bem_a_id).where(active).union(select(Suspect.bem_b_id).where(active))).subquery()
    criteria = db.execute(select(Suspect.criterio, func.count()).where(active).group_by(Suspect.criterio)).all()
    start = now() - timedelta(days=90)

    def months(field, action=None):
        month = func.to_char(func.timezone("America/Fortaleza", field), "YYYY-MM")
        stmt = select(month, func.count()).where(field >= start)
        if action:
            stmt = stmt.where(ReviewEvent.acao == action)
        return dict(db.execute(stmt.group_by(month)).all())

    return {"pendentes": sum(totals.get(status, 0) for status in ACTIVE),
            "alta": db.scalar(select(func.count()).select_from(Suspect).where(active, Suspect.confianca == "ALTA")),
            "revisadas": sum(totals.get(status, 0) for status in ("DISTINTOS", "CONFIRMADA", "CORRIGIDA")),
            "confirmadas": totals.get("CONFIRMADA", 0), "corrigidas": totals.get("CORRIGIDA", 0),
            "bens": db.scalar(select(func.count()).select_from(involved)), "periodo_dias": 90,
            "criterios": [{"chave": key, "total": count} for key, count in criteria],
            "identificacoes": months(Suspect.identificada_em), "correcoes": months(ReviewEvent.ocorrido_em, "CORRIGIDA")}


@router.get("/{suspect_id}")
def detail(suspect_id: int, db: DB, user: CurrentUser):
    pair = db.get(Suspect, suspect_id)
    if pair is None:
        raise HTTPException(404, "Suspeita não encontrada.")
    rows = db.execute(select(ReviewEvent, User.nome).outerjoin(User, User.id == ReviewEvent.autor_id)
                      .where(ReviewEvent.suspeita_id == pair.id).order_by(ReviewEvent.id.desc()))
    return {**present(pair, db.get(Asset, pair.bem_a_id), db.get(Asset, pair.bem_b_id)),
            "revisoes": [{"id": event.id, "acao": event.acao, "autor": name, "ocorrido_em": event.ocorrido_em,
                          "justificativa": event.justificativa, "evidencia": event.evidencia} for event, name in rows]}


@router.put("/{suspect_id}", dependencies=[Depends(require_origin)])
def review(suspect_id: int, body: Decision, db: DB, user: CurrentUser):
    if user.perfil != "TITULAR":
        raise HTTPException(403, "Revisão exclusiva do titular.")
    pair = db.scalar(select(Suspect).where(Suspect.id == suspect_id).with_for_update())
    if pair is None:
        raise HTTPException(404, "Suspeita não encontrada.")
    if (pair.status not in ACTIVE or pair.status == body.decisao
            or body.assinatura is not None and body.assinatura != pair.assinatura):
        raise HTTPException(409, "Atualize a ficha de revisão antes de decidir.")
    if len(body.justificativa.strip()) < 5:
        raise HTTPException(422, "Informe uma justificativa com pelo menos cinco caracteres.")
    a, b = db.get(Asset, pair.bem_a_id), db.get(Asset, pair.bem_b_id)
    pair.status = body.decisao
    pair.resolvida_em = now() if body.decisao == "DISTINTOS" else None
    event = ReviewEvent(suspeita_id=pair.id, autor_id=user.id, acao=body.decisao,
                        justificativa=body.justificativa.strip(),
                        evidencia={"versao_a": a.versao, "versao_b": b.versao, "motivos": pair.motivos})
    db.add(event)
    db.flush()
    authors = db.scalars(select(History.autor_id).join(User, User.id == History.autor_id).where(
        tuple_(History.bem_id, History.versao).in_(((a.id, a.versao), (b.id, b.versao))),
        History.autor_id != user.id, User.ativo,
    ).distinct())
    for recipient in authors:
        title = "Duplicidade confirmada para tratamento" if body.decisao == "CONFIRMADA" else "Bens revisados como distintos"
        notify(db, recipient, "DUPLICIDADE", f"revisao-duplicidade:{event.id}", title,
               f"Fichas {a.numero_patrimonio} e {b.numero_patrimonio}.", pair.id)
    db.commit()
    return {"status": pair.status}
