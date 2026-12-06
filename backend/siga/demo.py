"""Contas e dados fictícios para banco dedicado de demonstração."""
import argparse
from datetime import timedelta
from decimal import Decimal
from getpass import getpass
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from .assets import save_asset
from .auth import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, now, password_hash
from .audit import AuditCheckEvent, AuditItem, AuditSession
from .config import database_url, demo, engine
from .models import Asset, Building, Category, ImportBatch, Room, Sector, User, WriteGrant
from .schemas import AssetEdit, AssetInput

ACCOUNTS = [("titular.demo", "Titular de demonstração", "TITULAR"),
            ("estagiario.demo", "Estagiário de demonstração", "ESTAGIARIO")]


def add_demo(db, passwords):
    sector = db.scalar(select(Sector).where(Sector.nome == "Laboratórios (demo)"))
    if sector is None:
        sector = Sector(nome="Laboratórios (demo)")
        db.add(sector)
        db.flush()
    users = []
    for (login, name, role), password in zip(ACCOUNTS, passwords, strict=True):
        user = db.scalar(select(User).where(User.login == login))
        if user is None:
            user = User(login=login, nome=name, perfil=role, senha_hash=password_hash(password))
            db.add(user)
            db.flush()
        if user.email is None:
            user.email = login + "@siga.example"
        if db.get(WriteGrant, (user.id, sector.id)) is None:
            db.add(WriteGrant(usuario_id=user.id, setor_id=sector.id))
        users.append(user)
    db.commit()
    return users, sector


def reference(db, model, name, **criteria):
    value = db.scalar(select(model).filter_by(nome=name, **criteria))
    if value is None:
        value = model(nome=name, **criteria)
        db.add(value)
        db.flush()
    return value


def seed(db, author, sector):
    if db.scalar(select(Asset.id).where(Asset.numero_patrimonio == "DEMO-0001")) is not None:
        return
    categories = [reference(db, Category, f"{name} (demo)") for name in
                  ("Equipamentos", "Informática", "Mobiliário", "Audiovisual")]
    sectors = [sector, reference(db, Sector, "Biblioteca (demo)"), reference(db, Sector, "Secretaria (demo)")]
    buildings = [reference(db, Building, "Bloco de Ciências (demo)"),
                 reference(db, Building, "Bloco Administrativo (demo)")]
    rooms = [reference(db, Room, "Sala de demonstração", predio_id=building.id) for building in buildings]
    examples = ["Microscópio óptico", "Monitor de laboratório", "Mesa de estudo", "Projetor",
                "Estufa de secagem", "Computador técnico", "Armário de aço", "Câmera"]
    timelines = [now() - timedelta(days=days) for days in (104, 73, 42, 17, 1, 0)]
    created = []
    for month, instant in enumerate(timelines):
        batch = ImportBatch(autor_id=author.id, confirmado_em=instant, quantidade=3)
        db.add(batch)
        db.flush()
        for index in range(6 + month):
            serial = len(created) + 1
            building_index = serial % len(buildings)
            item = AssetInput(
                numero_patrimonio=f"DEMO-{serial:04d}", nome=f"{examples[index % len(examples)]} · exemplo {serial}",
                categoria_id=categories[(serial + month) % len(categories)].id,
                setor_id=sectors[serial % len(sectors)].id, predio_id=buildings[building_index].id,
                sala_id=rooms[building_index].id,
                estado_conservacao=("Bom", "Regular", "Ruim", None)[serial % 4],
                situacao="Descartado" if serial % 8 == 0 else "Ativo",
                valor_aquisicao=None if serial % 7 == 0 else Decimal(310 + 137 * serial),
            )
            asset = save_asset(db, author, item, commit=False, batch_id=batch.id if index < 3 else None,
                               event_time=instant)
            if index % 3 == 0:
                save_asset(db, author, AssetEdit(**(item.model_dump() | {"descricao": "Ficha revisada em demonstração."}),
                                                versao=asset.versao), asset, commit=False, event_time=instant)
            created.append(asset)
        session = AuditSession(titulo=f"Conferência de demonstração · {instant:%m/%Y}", titular_id=author.id,
                               status="CONCLUIDA", aberta_em=instant, encerrada_em=instant)
        db.add(session)
        db.flush()
        for asset in created[-(month + 2):]:
            db.add(AuditItem(sessao_id=session.id, bem_id=asset.id, numero=asset.numero_patrimonio,
                             nome=asset.nome, status="ENCONTRADO", conferente_id=author.id, conferido_em=instant))
            db.add(AuditCheckEvent(sessao_id=session.id, bem_id=asset.id, conferente_id=author.id, ocorrido_em=instant))
    db.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dados", action="store_true", help="incluir patrimônios fictícios")
    args = parser.parse_args()
    if not demo or not database_url.database.endswith(("_demo", "_test")):
        parser.error("Use SIGA_DEMO=true e banco dedicado com sufixo _demo ou _test.")
    if not sys.stdin.isatty():
        parser.error("Execute em terminal interativo para inserir as senhas de forma oculta.")
    with Session(engine) as db:
        passwords = []
        for login, _, _ in ACCOUNTS:
            existing = db.scalar(select(User.id).where(User.login == login))
            password = getpass(f"Senha para {login}@siga.example (mínimo de {MIN_PASSWORD_LENGTH} caracteres): ") if existing is None else ""
            if existing is None and not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
                parser.error(f"A senha deve ter entre {MIN_PASSWORD_LENGTH} e {MAX_PASSWORD_LENGTH} caracteres.")
            passwords.append(password)
        users, sector = add_demo(db, passwords)
        if args.dados:
            seed(db, users[0], sector)
    print("Contas disponíveis: titular.demo e estagiario.demo. As senhas existentes foram preservadas.")


if __name__ == "__main__":
    main()
