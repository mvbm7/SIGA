from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .auth import CurrentUser, DB, MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, password_hash, require_origin
from .models import User
from .schemas import EmailAddress, ShortText

router = APIRouter(prefix="/usuarios")


class UserInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: ShortText
    email: EmailAddress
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
    if db.scalar(select(User.id).where(User.email == body.email).limit(1)) is not None:
        raise HTTPException(409, "Esse e-mail já está cadastrado.")
    user = User(
        nome=body.nome, email=body.email, perfil=body.perfil, senha_hash=password_hash(body.senha),
        criado_por_id=author.id,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "sqlstate", "") == "23505":
            raise HTTPException(409, "Esse e-mail já está cadastrado.") from None
        raise
    return {"id": user.id, "nome": user.nome, "email": user.email, "perfil": user.perfil}
