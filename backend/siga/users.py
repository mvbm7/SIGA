from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from .auth import CurrentUser, DB, MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, password_hash, require_origin
from .models import User
from .schemas import ShortText

router = APIRouter(prefix="/usuarios")


class UserInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: ShortText
    login: Annotated[str, StringConstraints(
        strip_whitespace=True, min_length=3, max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$",
    )]
    perfil: Literal["TITULAR", "ESTAGIARIO"]
    senha: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)


@router.post("", status_code=201, dependencies=[Depends(require_origin)])
def create_user(body: UserInput, db: DB, author: CurrentUser):
    if author.perfil != "TITULAR":
        raise HTTPException(403, "O cadastro de usuários é exclusivo do titular.")
    if any(ord(character) < 32 for character in body.nome):
        raise HTTPException(422, "Informe um nome válido.")
    if not body.senha.strip():
        raise HTTPException(422, "Informe uma senha válida.")
    username = body.login.lower()
    if db.scalar(select(User.id).where(func.lower(User.login) == username).limit(1)) is not None:
        raise HTTPException(409, "Esse usuário já está cadastrado.")
    user = User(
        nome=body.nome, login=username, perfil=body.perfil, senha_hash=password_hash(body.senha),
        criado_por_id=author.id,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "sqlstate", "") == "23505":
            raise HTTPException(409, "Esse usuário já está cadastrado.") from None
        raise
    return {"id": user.id, "nome": user.nome, "login": user.login, "perfil": user.perfil}
