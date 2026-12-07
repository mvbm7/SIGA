from datetime import date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, literal, or_, select, text, union_all
from sqlalchemy.dialects.postgresql import insert

from .auth import CurrentUser, DB, now, require_origin
from .conquests_config import REQUIRED_FIELDS, ZONE, admin_allowed, reward_limit, settings, symbolic_catalog
from .conquests_models import Challenge, ConquestEvent, Contribution, Ledger, Participation
from .inbox import notify
from .models import History, User
from .schemas import DatabaseText, ReferenceID, ShortText

router = APIRouter(prefix="/conquistas")
OriginType = Literal["CADASTRO", "COMPLEMENTACAO"]
Period = Literal["semanal", "mensal", "geral"]


def participation(db, user):
    return db.get(Participation, user.id) if user.perfil == "ESTAGIARIO" and user.ativo else None


def for_update(db, user_id):
    db.execute(select(User.id).where(User.id == user_id).with_for_update(key_share=True))


def event(db, user_id, key, action, details, author_id=None):
    return db.scalar(insert(ConquestEvent).values(usuario_id=user_id, autor_id=author_id, chave=key,
                     acao=action, detalhes=details).on_conflict_do_nothing(
                         index_elements=[ConquestEvent.chave]).returning(ConquestEvent.id))


def launch(db, *, user, key, rule, kind, amount, occurred, contribution=None, challenge=None,
           reviewer=None, reason=None):
    return db.scalar(insert(Ledger).values(
        usuario_id=user, chave=key, regra=rule, tipo=kind, xp=amount, ocorrido_em=occurred,
        contribuicao_id=contribution, desafio_id=challenge, responsavel_id=reviewer, motivo=reason,
    ).on_conflict_do_nothing(index_elements=[Ledger.chave]).returning(Ledger.id))


def period_start(period, instant):
    local = instant.astimezone(ZONE).date()
    if period == "semanal":
        return datetime.combine(local - timedelta(days=local.weekday()), time.min, ZONE)
    if period == "mensal":
        return datetime.combine(local.replace(day=1), time.min, ZONE)
    return None


def balance(db, user_id, start=None):
    stmt = select(func.coalesce(func.sum(Ledger.xp), 0)).where(Ledger.usuario_id == user_id)
    if start:
        stmt = stmt.where(Ledger.ocorrido_em >= start, Ledger.ocorrido_em <= now())
    return max(0, db.scalar(stmt))


def level(xp):
    catalog, _ = symbolic_catalog()
    index = max(index for index, (floor, _) in enumerate(catalog) if xp >= floor)
    floor, title = catalog[index]
    next_floor = catalog[index + 1][0] if index + 1 < len(catalog) else None
    return {"nivel": index + 1, "titulo": title, "xp": xp, "proximo": next_floor,
            "faltam": max(0, next_floor - xp) if next_floor is not None else 0,
            "progresso": (100 * (xp - floor) / (next_floor - floor)) if next_floor is not None else 100}


def totals(db, user_id):
    return dict(db.execute(select(Contribution.tipo, func.count()).where(
        Contribution.usuario_id == user_id, Contribution.status == "VALIDADA",
    ).group_by(Contribution.tipo)).all())


def progression(db, user_id):
    member = db.get(Participation, user_id)
    progress = level(balance(db, user_id))
    counts = totals(db, user_id)
    levels_catalog, badges = symbolic_catalog()
    for index in range(2, progress["nivel"] + 1):
        if event(db, user_id, f"nivel:{user_id}:{index}", "NIVEL", {"nivel": index}) and member and member.avisos:
            notify(db, user_id, "CONQUISTA", f"nivel:{index}", "Novo nível alcançado", levels_catalog[index - 1][1], index)
    for code, (title, kind, target) in badges.items():
        if counts.get(kind, 0) >= target and event(db, user_id, f"medalha:{user_id}:{code}", "MEDALHA", {"codigo": code}):
            if member and member.avisos:
                notify(db, user_id, "CONQUISTA", f"medalha:{code}", "Conquista desbloqueada", title, 0)


def complete(data):
    return all(data.get(key) for key in REQUIRED_FIELDS)


def lock_contribution_candidate(db, serial_number):
    if not settings() or not serial_number:
        return
    from .duplicates import serial

    normalized = serial(serial_number)
    if normalized:
        db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(normalized, 193710))))


def register(db, user, history):
    config = settings()
    if not config or history.lote_id is not None or user.perfil != "ESTAGIARIO" or not user.ativo:
        return 0
    start, version, rules = config
    if history.ocorrido_em < start or not complete(history.depois):
        return 0
    member = participation(db, user)
    if member is None or not member.ativa or history.ocorrido_em < member.desde:
        return 0
    kind = "CADASTRO" if history.antes is None else "COMPLEMENTACAO"
    if kind == "COMPLEMENTACAO":
        if complete(history.antes):
            return 0
        snapshots = db.scalars(select(History.depois).where(
            History.bem_id == history.bem_id, History.versao < history.versao,
        ))
        if any(complete(data) for data in snapshots):
            event(db, user.id, f"restauracao:{user.id}:{history.bem_id}", "SINALIZACAO",
                  {"bem_id": history.bem_id, "historico_id": history.id, "motivo": "Ficha restaurada após já estar completa."})
            return 0

    from .duplicates import ACTIVE, Suspect
    suspicious = db.scalar(select(Suspect.id).where(
        or_(Suspect.bem_a_id == history.bem_id, Suspect.bem_b_id == history.bem_id),
        Suspect.status.in_(ACTIVE), Suspect.confianca.in_(("ALTA", "MEDIA")),
    ).limit(1))
    # Serializa a avaliação de conquistas de uma mesma conta.
    for_update(db, user.id)
    db.refresh(member)
    if not member.ativa or history.ocorrido_em < member.desde:
        return 0
    needs_review = bool(suspicious) or version == "institucional-v1"
    status = "PENDENTE" if needs_review else "VALIDADA"
    item_id = db.scalar(insert(Contribution).values(
        usuario_id=user.id, historico_id=history.id, bem_id=history.bem_id,
        tipo=kind, pontos=rules[kind], regra=version, status=status, ocorrido_em=history.ocorrido_em,
        validado_em=None if needs_review else now(),
        motivo="Possível duplicidade requer validação." if suspicious else
        "Contribuição aguarda conferência institucional." if needs_review else None,
    ).on_conflict_do_nothing().returning(Contribution.id))
    if item_id is None or needs_review:
        return 0
    item = db.get(Contribution, item_id)
    award_contribution(db, item)
    return item.pontos


def award_contribution(db, item, reviewer=None):
    launch(db, user=item.usuario_id, key=f"contribuicao:{item.id}", rule=item.regra, kind=item.tipo,
           amount=item.pontos, occurred=item.ocorrido_em, contribution=item.id, reviewer=reviewer)
    progression(db, item.usuario_id)
    challenge_rewards(db, item)


def service_enabled():
    config = settings()
    if config is None:
        raise HTTPException(404, "Conquistas está desativado.")
    return config


def administrator(user):
    service_enabled()
    if user.perfil != "TITULAR" or not admin_allowed():
        raise HTTPException(403, "Administração de conquistas indisponível para esta conta.")


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    participar: bool
    ranking: bool = False
    avisos: bool = True


@router.get("/estado")
def state(user: CurrentUser):
    return {"ativo": settings() is not None, "administracao": user.perfil == "TITULAR" and admin_allowed()}


@router.put("/preferencias", dependencies=[Depends(require_origin)])
def preferences(body: Preferences, db: DB, user: CurrentUser):
    service_enabled()
    if user.perfil != "ESTAGIARIO":
        raise HTTPException(403, "Participação destinada a estagiários.")
    for_update(db, user.id)
    member = participation(db, user)
    if member is None:
        member = Participation(usuario_id=user.id, desde=now(), ativa=False, ranking=False, avisos=True)
        db.add(member)
    if body.participar and not member.ativa:
        member.desde = now()
    member.ativa = body.participar
    member.ranking = body.participar and body.ranking
    member.avisos = body.avisos
    db.commit()
    return {"participar": member.ativa, "ranking": member.ranking, "avisos": member.avisos}


def standings(db, period):
    start = period_start(period, now())
    stmt = select(Ledger.usuario_id.label("id"), func.sum(Ledger.xp).label("xp"))
    if start:
        stmt = stmt.where(Ledger.ocorrido_em >= start, Ledger.ocorrido_em <= now())
    score = stmt.group_by(Ledger.usuario_id).having(func.sum(Ledger.xp) > 0).subquery()
    return select(User.id, func.coalesce(User.nome_exibicao, User.nome).label("nome"), User.avatar_chave, score.c.xp, func.rank().over(order_by=score.c.xp.desc()).label("posicao")).join(
        Participation, Participation.usuario_id == User.id,
    ).join(score, score.c.id == User.id).where(User.ativo, User.perfil == "ESTAGIARIO", Participation.ativa, Participation.ranking)


@router.get("/ranking")
def ranking(db: DB, user: CurrentUser, periodo: Period = "mensal"):
    service_enabled()
    rows = standings(db, periodo).subquery()
    top = db.execute(select(rows).where(rows.c.posicao <= 3).order_by(rows.c.posicao, rows.c.id).limit(12)).all()
    own = db.scalar(select(rows.c.posicao).where(rows.c.id == user.id))
    lifetime = dict(db.execute(select(Ledger.usuario_id, func.sum(Ledger.xp)).where(
        Ledger.usuario_id.in_([row.id for row in top]),
    ).group_by(Ledger.usuario_id)).all()) if top else {}
    return {"periodo": periodo, "inicio": period_start(periodo, now()), "posicao": own,
            "xp_proprio": balance(db, user.id, period_start(periodo, now())) if own is not None else None,
            "itens": [{"nome": row.nome, "avatar_chave": row.avatar_chave, "iniciais": "".join(word[0].upper() for word in row.nome.split()[:2]), "xp": row.xp,
                       "nivel": level(max(0, lifetime[row.id]))["nivel"], "posicao": row.posicao, "voce": row.id == user.id}
                      for row in top]}


@router.get("/me")
def summary(db: DB, user: CurrentUser):
    service_enabled()
    member = participation(db, user)
    if user.perfil != "ESTAGIARIO":
        raise HTTPException(403, "Desempenho individual destinado a estagiários.")
    stats = totals(db, user.id)
    stamps = db.execute(select(ConquestEvent.detalhes, ConquestEvent.ocorrido_em).where(
        ConquestEvent.usuario_id == user.id, ConquestEvent.acao == "MEDALHA",
    )).all()
    dates = {details["codigo"]: occurred for details, occurred in stamps}
    _, badges = symbolic_catalog()
    medals = [{"codigo": code, "nome": name, "tipo": kind, "meta": target,
               "progresso": min(stats.get(kind, 0), target),
               "desbloqueada_em": dates.get(code) if stats.get(kind, 0) >= target else None}
              for code, (name, kind, target) in badges.items()]
    ranks = {}
    if member and member.ativa and member.ranking:
        for period in ("semanal", "mensal", "geral"):
            rows = standings(db, period).subquery()
            ranks[period] = db.scalar(select(rows.c.posicao).where(rows.c.id == user.id))
    month = func.to_char(func.timezone("America/Fortaleza", Ledger.ocorrido_em), "YYYY-MM")
    xp_months = db.execute(select(month, func.sum(Ledger.xp)).where(
        Ledger.usuario_id == user.id, Ledger.ocorrido_em >= now() - timedelta(days=365),
    ).group_by(month).order_by(month)).all()
    xp_types = db.execute(select(Ledger.tipo, func.sum(Ledger.xp)).where(
        Ledger.usuario_id == user.id,
    ).group_by(Ledger.tipo)).all()
    achieved = db.execute(select(ConquestEvent.detalhes, ConquestEvent.ocorrido_em).where(
        ConquestEvent.usuario_id == user.id, ConquestEvent.acao == "NIVEL",
    ).order_by(ConquestEvent.id.desc())).all()
    return {**level(balance(db, user.id)), "xp_mensal": balance(db, user.id, period_start("mensal", now())),
            "xp_semanal": balance(db, user.id, period_start("semanal", now())),
            "xp_pendente": db.scalar(select(func.coalesce(func.sum(Contribution.pontos), 0)).where(
                Contribution.usuario_id == user.id, Contribution.status == "PENDENTE")),
            "participar": bool(member and member.ativa), "ranking": bool(member and member.ranking),
            "avisos": member.avisos if member else True, "posicoes": ranks, "medalhas": medals, "contribuicoes": stats,
            "evolucao": [{"nome": key, "total": value} for key, value in xp_months],
            "categorias_xp": [{"nome": key, "total": value} for key, value in xp_types],
            "niveis_alcancados": [{"nivel": data["nivel"], "ocorrido_em": date} for data, date in achieved],
            "pendentes": db.scalar(select(func.count()).select_from(Contribution).where(
                Contribution.usuario_id == user.id, Contribution.status == "PENDENTE"))}


@router.get("/niveis")
def levels(user: CurrentUser):
    service_enabled()
    return [{"nivel": index, "titulo": title, "xp": xp} for index, (xp, title) in enumerate(symbolic_catalog()[0], 1)]


@router.get("/historico")
def ledger(db: DB, user: CurrentUser, pagina: int = Query(1, ge=1, le=100000),
           tipo: str | None = Query(None, max_length=24),
           situacao: Literal["PENDENTE", "VALIDADA", "REJEITADA", "INVALIDADA"] | None = None,
           inicio: date | None = None, fim: date | None = None):
    service_enabled()
    entries = select(
        Ledger.id.label("id"), Ledger.xp.label("xp"), Ledger.tipo.label("tipo"),
        Ledger.ocorrido_em.label("ocorrido_em"), Ledger.regra.label("regra"), Ledger.motivo.label("motivo"),
        Ledger.contribuicao_id.label("contribuicao_id"), Ledger.desafio_id.label("desafio_id"),
        func.coalesce(Contribution.status, literal("VALIDADA")).label("status"), literal("LANCAMENTO").label("origem"),
        Contribution.bem_id.label("bem_id"), Contribution.validado_em.label("validado_em"),
    ).outerjoin(Contribution, Contribution.id == Ledger.contribuicao_id).where(Ledger.usuario_id == user.id)
    waiting = select(
        Contribution.id, literal(0), Contribution.tipo, Contribution.ocorrido_em, Contribution.regra,
        Contribution.motivo, Contribution.id, literal(None), Contribution.status, literal("CONTRIBUICAO"),
        Contribution.bem_id, Contribution.validado_em,
    ).where(Contribution.usuario_id == user.id, Contribution.status.in_(("PENDENTE", "REJEITADA")))
    combined = union_all(entries, waiting).subquery()
    stmt = select(combined)
    if tipo:
        stmt = stmt.where(combined.c.tipo == tipo)
    if situacao:
        stmt = stmt.where(combined.c.status == situacao)
    if inicio and fim and inicio > fim:
        raise HTTPException(422, "Informe um período válido.")
    if inicio:
        stmt = stmt.where(combined.c.ocorrido_em >= datetime.combine(inicio, time.min, ZONE))
    if fim:
        stmt = stmt.where(combined.c.ocorrido_em <= datetime.combine(fim, time.max, ZONE))
    rows = db.execute(stmt.order_by(combined.c.ocorrido_em.desc(), combined.c.origem, combined.c.id.desc())
                      .offset((pagina - 1) * 20).limit(20)).mappings()
    return {"itens": [dict(row) for row in rows],
            "total": db.scalar(select(func.count()).select_from(stmt.subquery()))}



class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decisao: Literal["VALIDADA", "REJEITADA", "INVALIDADA"]
    motivo: DatabaseText = Field(min_length=5, max_length=600)


@router.get("/revisoes")
def reviews(db: DB, user: CurrentUser, pagina: int = Query(1, ge=1, le=100000)):
    administrator(user)
    items = db.scalars(select(Contribution).where(Contribution.status == "PENDENTE")
                       .order_by(Contribution.id.desc()).offset((pagina - 1) * 20).limit(20))
    return {"itens": [{"id": row.id, "bem_id": row.bem_id, "tipo": row.tipo, "motivo": row.motivo,
                       "ocorrido_em": row.ocorrido_em} for row in items]}


@router.put("/revisoes/{contribution_id}", dependencies=[Depends(require_origin)])
def review(contribution_id: ReferenceID, body: Review, db: DB, user: CurrentUser):
    administrator(user)
    item = db.get(Contribution, contribution_id)
    if item is None:
        raise HTTPException(404, "Contribuição não encontrada.")
    if item.usuario_id == user.id:
        raise HTTPException(403, "A contribuição exige revisão independente.")
    for_update(db, item.usuario_id)
    db.refresh(item, with_for_update=True)
    allowed = {"PENDENTE": {"VALIDADA", "REJEITADA"}, "VALIDADA": {"INVALIDADA"}}
    if body.decisao not in allowed.get(item.status, set()):
        raise HTTPException(409, "A contribuição já foi revisada.")
    reason = body.motivo.strip()
    if len(reason) < 5:
        raise HTTPException(422, "Informe uma justificativa.")
    item.status = body.decisao
    item.motivo = reason
    if body.decisao == "VALIDADA":
        item.validado_em = now()
        award_contribution(db, item, user.id)
    if body.decisao == "INVALIDADA":
        launch(db, user=item.usuario_id, key=f"estorno:{item.id}", rule=item.regra, kind=item.tipo,
               amount=-item.pontos, occurred=item.ocorrido_em, contribution=item.id, reviewer=user.id, reason=reason)
        notify(db, item.usuario_id, "CONQUISTA", f"estorno:{item.id}", "Pontuação revisada", reason, item.id)
        challenge_rewards(db, item)
    event(db, item.usuario_id, f"revisao:{item.id}:{body.decisao}", body.decisao,
          {"contribuicao": item.id, "motivo": reason}, user.id)
    db.commit()
    return {"status": item.status}


class ChallengeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    titulo: ShortText
    descricao: DatabaseText = Field(min_length=1, max_length=1000)
    tipo: OriginType
    coletivo: bool
    objetivo: int = Field(gt=0, le=100000)
    minimo: int = Field(gt=0, le=100000)
    recompensa: int = Field(ge=0)
    participantes: list[ReferenceID] = Field(default_factory=list, max_length=500)
    setor_id: ReferenceID | None = None
    inicio: datetime
    fim: datetime


class ChallengeAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    acao: Literal["PUBLICAR", "CANCELAR", "ENCERRAR"]
    motivo: DatabaseText | None = Field(default=None, max_length=600)


def validate_challenge(db, body):
    from .models import Sector

    if (body.inicio.utcoffset() is None or body.fim.utcoffset() is None or body.inicio >= body.fim
            or body.minimo > body.objetivo):
        raise HTTPException(422, "Confira o prazo e o mínimo de contribuições.")
    # Limite conservador para demonstração. Recompensas institucionais dependem de aprovação.
    if body.recompensa > reward_limit():
        raise HTTPException(422, "A recompensa ultrapassa o limite configurado.")
    if body.setor_id and db.get(Sector, body.setor_id) is None:
        raise HTTPException(422, "Setor não encontrado.")
    if body.participantes:
        valid = set(db.scalars(select(User.id).where(User.id.in_(body.participantes),
                                                    User.ativo, User.perfil == "ESTAGIARIO")))
        if valid != set(body.participantes):
            raise HTTPException(422, "Selecione estagiários ativos.")


def eligible_members(db, challenge):
    stmt = select(Participation.usuario_id).join(User, User.id == Participation.usuario_id).where(
        Participation.ativa, User.ativo, User.perfil == "ESTAGIARIO",
    )
    if challenge.participantes:
        stmt = stmt.where(Participation.usuario_id.in_(challenge.participantes))
    return stmt


def progress_for(db, challenge):
    if challenge.publicado_em is None:
        return {}
    end = min(challenge.fim, challenge.encerrado_em or challenge.fim)
    stmt = select(Contribution.usuario_id, func.count()).join(History, History.id == Contribution.historico_id).where(
        Contribution.status == "VALIDADA", Contribution.tipo == challenge.tipo,
        Contribution.ocorrido_em >= max(challenge.publicado_em, challenge.inicio),
        Contribution.ocorrido_em <= end,
    )
    if challenge.participantes:
        stmt = stmt.where(Contribution.usuario_id.in_(challenge.participantes))
    if challenge.setor_id:
        stmt = stmt.where(History.depois["setor_id"].as_integer() == challenge.setor_id)
    return dict(db.execute(stmt.group_by(Contribution.usuario_id)).all())


def challenge_status(row, counts, user_id):
    if row.estado in ("RASCUNHO", "CANCELADO"):
        return row.estado
    achieved = sum(counts.values()) >= row.objetivo if row.coletivo else counts.get(user_id, 0) >= row.objetivo
    if achieved:
        return "CONCLUIDO"
    if row.estado == "ENCERRADO":
        return "ENCERRADO"
    instant = now()
    return "AGENDADO" if instant < row.inicio else "EXPIRADO" if instant > row.fim else "ATIVO"


def challenge_view(db, row, user_id, admin=False):
    counts = progress_for(db, row)
    result = {key: getattr(row, key) for key in (
        "id", "titulo", "descricao", "tipo", "objetivo", "minimo", "recompensa", "coletivo", "inicio", "fim", "setor_id",
    )}
    result.update(status=challenge_status(row, counts, user_id), estado=row.estado,
                  progresso=sum(counts.values()) if row.coletivo else counts.get(user_id, 0),
                  minha_contribuicao=counts.get(user_id, 0))
    if admin:
        result.update(participantes=row.participantes, autor_id=row.autor_id)
    return result


def challenge_rewards(db, item):
    rows = db.scalars(select(Challenge).where(
        Challenge.tipo == item.tipo, Challenge.estado.in_(("PUBLICADO", "ENCERRADO")),
        Challenge.inicio <= item.ocorrido_em, Challenge.fim >= item.ocorrido_em,
    ).order_by(Challenge.id).with_for_update()).all()
    for challenge in rows:
        counts = progress_for(db, challenge)
        collective_goal = sum(counts.values()) >= challenge.objetivo
        eligible = {user_id for user_id, count in counts.items() if
                    (collective_goal and count >= challenge.minimo if challenge.coletivo else count >= challenge.objetivo)}
        rewards = db.scalars(select(Ledger).where(Ledger.desafio_id == challenge.id, Ledger.xp > 0)).all()
        for reward in rewards:
            if reward.usuario_id not in eligible:
                revoked = launch(db, user=reward.usuario_id, key=f"estorno-meta:{challenge.id}:{reward.usuario_id}",
                                 rule=reward.regra, kind="RECOMPENSA", amount=-reward.xp,
                                 occurred=reward.ocorrido_em, challenge=challenge.id,
                                 reason="A meta deixou de cumprir os critérios após revisão.")
                if revoked:
                    notify(db, reward.usuario_id, "CONQUISTA", f"estorno-meta:{challenge.id}",
                           "Recompensa revisada", challenge.titulo, challenge.id)
        for recipient in sorted(eligible):
            first = event(db, recipient, f"meta:{challenge.id}:{recipient}", "META", {"desafio": challenge.id})
            granted = None
            if challenge.recompensa:
                granted = launch(db, user=recipient, key=f"meta:{challenge.id}:{recipient}", rule=item.regra,
                                 kind="RECOMPENSA", amount=challenge.recompensa,
                                 occurred=now(), challenge=challenge.id)
            member = db.get(Participation, recipient)
            if first and member and member.avisos:
                notify(db, recipient, "CONQUISTA", f"meta:{challenge.id}",
                       "Recompensa recebida" if granted else "Meta alcançada" if challenge.coletivo else "Desafio concluído",
                       challenge.titulo, challenge.id)
            if granted:
                progression(db, recipient)


@router.get("/desafios")
def challenges(db: DB, user: CurrentUser, pagina: int = Query(1, ge=1, le=100000)):
    service_enabled()
    admin = user.perfil == "TITULAR" and admin_allowed()
    stmt = select(Challenge)
    if not admin:
        stmt = stmt.where(Challenge.estado.in_(("PUBLICADO", "ENCERRADO")),
                          or_(Challenge.participantes == [], Challenge.participantes.contains([user.id])))
    else:
        stmt = stmt.where(Challenge.autor_id == user.id)
    rows = db.scalars(stmt.order_by(Challenge.id.desc()).offset((pagina - 1) * 15).limit(15))
    return {"itens": [challenge_view(db, row, user.id, admin) for row in rows],
            "total": db.scalar(select(func.count()).select_from(stmt.subquery()))}


@router.get("/elegiveis")
def eligible(db: DB, user: CurrentUser, q: DatabaseText = Query("", max_length=80)):
    administrator(user)
    stmt = select(User.id, User.nome).join(Participation, Participation.usuario_id == User.id).where(
        User.ativo, User.perfil == "ESTAGIARIO", Participation.ativa,
    )
    if q.strip():
        stmt = stmt.where(User.nome.icontains(q.strip(), autoescape=True))
    return {"itens": [dict(row) for row in db.execute(stmt.order_by(User.nome, User.id).limit(50)).mappings()]}


@router.post("/desafios", status_code=201, dependencies=[Depends(require_origin)])
def create_challenge(body: ChallengeInput, db: DB, user: CurrentUser):
    administrator(user)
    validate_challenge(db, body)
    row = Challenge(**body.model_dump(), autor_id=user.id, estado="RASCUNHO")
    db.add(row)
    db.flush()
    event(db, user.id, f"desafio:{row.id}:criado", "DESAFIO_CRIADO", body.model_dump(mode="json"), user.id)
    db.commit()
    return challenge_view(db, row, user.id, True)


def owned_challenge(db, user, challenge_id):
    administrator(user)
    row = db.scalar(select(Challenge).where(Challenge.id == challenge_id, Challenge.autor_id == user.id).with_for_update())
    if row is None:
        raise HTTPException(404, "Desafio não encontrado.")
    return row


@router.put("/desafios/{challenge_id}", dependencies=[Depends(require_origin)])
def edit_challenge(challenge_id: ReferenceID, body: ChallengeInput, db: DB, user: CurrentUser):
    row = owned_challenge(db, user, challenge_id)
    if row.estado != "RASCUNHO":
        raise HTTPException(409, "A edição está disponível para rascunhos.")
    validate_challenge(db, body)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    event(db, user.id, f"desafio:{row.id}:edicao:{now().isoformat()}", "DESAFIO_EDITADO",
          body.model_dump(mode="json"), user.id)
    db.commit()
    return challenge_view(db, row, user.id, True)


@router.put("/desafios/{challenge_id}/estado", dependencies=[Depends(require_origin)])
def transition(challenge_id: ReferenceID, body: ChallengeAction, db: DB, user: CurrentUser):
    if body.acao == "PUBLICAR":
        administrator(user)
        db.execute(text("SELECT pg_advisory_xact_lock(73120941)"))
    row = owned_challenge(db, user, challenge_id)
    instant = now()
    if body.acao == "PUBLICAR" and row.estado == "RASCUNHO" and row.fim > instant:
        conflict = db.scalar(select(Challenge.id).where(
            Challenge.tipo == row.tipo, Challenge.estado == "PUBLICADO",
            Challenge.inicio <= row.fim, Challenge.fim >= row.inicio,
        ).limit(1))
        if conflict:
            raise HTTPException(409, "Já existe um desafio publicado desse tipo no período.")
        row.estado = "PUBLICADO"
        row.publicado_em = instant
        for recipient in db.scalars(eligible_members(db, row).where(Participation.avisos)):
            notify(db, recipient, "CONQUISTA", f"desafio:{row.id}", "Desafio publicado", row.titulo, row.id)
    elif body.acao == "CANCELAR" and row.estado in {"RASCUNHO", "PUBLICADO"}:
        if len((body.motivo or "").strip()) < 5:
            raise HTTPException(422, "Informe uma justificativa para o cancelamento.")
        if db.scalar(select(ConquestEvent.id).where(
            ConquestEvent.acao == "META", ConquestEvent.detalhes["desafio"].as_integer() == row.id,
        ).limit(1)):
            raise HTTPException(409, "O desafio já registrou metas alcançadas.")
        row.estado = "CANCELADO"
    elif body.acao == "ENCERRAR" and row.estado == "PUBLICADO":
        row.estado = "ENCERRADO"
        row.encerrado_em = instant
    else:
        raise HTTPException(409, "Ação indisponível para o estado atual.")
    event(db, user.id, f"desafio:{row.id}:{body.acao}", body.acao, {"desafio": row.id, "motivo": body.motivo}, user.id)
    db.commit()
    return challenge_view(db, row, user.id, True)
