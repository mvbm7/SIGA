"""Vincula um e-mail confirmado a uma conta legada do SIGA."""
import argparse

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import engine
from .models import User
from .schemas import normalize_email


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("usuario_legado")
    parser.add_argument("email")
    args = parser.parse_args()
    try:
        email = normalize_email(args.email)
    except ValueError as error:
        parser.error(str(error))

    with Session(engine) as db:
        account = db.scalar(select(User).where(User.login == args.usuario_legado).with_for_update())
        if account is None:
            raise SystemExit("Conta legada não encontrada.")
        if account.email == email:
            print("O e-mail já está vinculado a essa conta.")
            return
        if account.email is not None:
            raise SystemExit("A conta já tem outro e-mail vinculado.")
        account.email = email
        try:
            db.commit()
        except IntegrityError as error:
            if getattr(error.orig, "sqlstate", "") == "23505":
                raise SystemExit("Esse e-mail já pertence a outra conta.") from None
            raise
    print("E-mail vinculado. A senha da conta permanece a mesma.")


if __name__ == "__main__":
    main()
