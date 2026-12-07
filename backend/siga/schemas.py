import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator


def reject_nul(value: str) -> str:
    if "\0" in value:
        raise ValueError("Remova os caracteres inválidos.")
    return value


DatabaseText = Annotated[str, AfterValidator(reject_nul)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160), AfterValidator(reject_nul)]
ReferenceID = Annotated[int, Field(gt=0, le=2147483647)]


def normalize_email(value: str) -> str:
    email = value.strip().lower()
    local, separator, domain = email.partition("@")
    if (not separator or len(local) > 64 or len(email) > 254
            or not re.fullmatch(r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*", local)
            or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", domain)):
        raise ValueError("Informe um e-mail válido.")
    return email


EmailAddress = Annotated[str, AfterValidator(normalize_email)]


class AssetInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    numero_patrimonio: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80), AfterValidator(reject_nul),
    ]
    nome: ShortText
    descricao: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=4000), AfterValidator(reject_nul),
    ] | None = None
    categoria_id: ReferenceID | None = None
    fabricante: ShortText | None = None
    modelo: ShortText | None = None
    numero_serie: ShortText | None = None
    data_aquisicao: date | None = None
    valor_aquisicao: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    estado_conservacao: ShortText | None = None
    predio_id: ReferenceID | None = None
    setor_id: ReferenceID | None = None
    sala_id: ReferenceID | None = None
    responsavel: ShortText | None = None
    situacao: ShortText | None = None


    @field_validator("valor_aquisicao")
    @classmethod
    def canonical_money(cls, value):
        return value.quantize(Decimal("0.01")) if value is not None else None


class AssetEdit(AssetInput):
    versao: int = Field(gt=0)


class AssetRead(AssetInput):
    model_config = ConfigDict(from_attributes=True)
    id: int
    versao: int
    criado_em: datetime
    atualizado_em: datetime


class AssetMutation(AssetRead):
    xp_concedido: int = 0
