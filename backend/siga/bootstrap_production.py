"""Cria, uma única vez, o titular inicial de uma instalação de produção."""
from getpass import getpass
import sys

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import password_hash
from .config import database_url, demo, engine
from .models import InitialSetup, User
from .users import UserInput


def main():
    if demo or database_url.database != "siga_producao":
        sys.exit("A inicialização só pode ser executada no banco dedicado siga_producao.")
    with Session(engine) as db, db.begin():
        db.execute(select(func.pg_advisory_xact_lock(1743918801)))
        if db.get(InitialSetup, 1) is not None:
            print("A criação da conta inicial já foi concluída.")
            return
        if db.scalar(select(User.id).limit(1)) is not None:
            sys.exit("Já existem usuários. A inicialização não alterou o banco.")
        if not sys.stdin.isatty():
            sys.exit("Execute em um terminal interativo para informar a senha com entrada oculta.")
        nome = input("Nome completo do titular: ")
        email = input("E-mail do titular: ")
        senha = getpass("Senha do titular (mínimo de 8 caracteres): ")
        if senha != getpass("Confirme a senha: "):
            sys.exit("As senhas não conferem.")
        try:
            data = UserInput(nome=nome, email=email, senha=senha, perfil="TITULAR")
        except ValidationError:
            sys.exit("Informe nome, e-mail válido e senha dentro dos limites do sistema.")
        if any(ord(character) < 32 for character in data.nome) or not data.senha.strip():
            sys.exit("Informe um nome e uma senha válidos.")
        db.add(User(nome=data.nome, email=data.email, perfil=data.perfil, senha_hash=password_hash(data.senha)))
        db.add(InitialSetup(id=1))
    print("Titular inicial criado.")


if __name__ == "__main__":
    main()
