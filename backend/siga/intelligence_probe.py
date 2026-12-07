import argparse
import asyncio

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import engine
from .intelligence_provider import provider_highlights, settings
from .models import User


async def main():
    cli = argparse.ArgumentParser(description="Homologa o Gemini com um indicador fictício.")
    cli.add_argument("--operador", required=True, help="E-mail da conta local para atribuir o consumo.")
    arguments = cli.parse_args()
    config = settings()
    if config.provider != "gemini" or not config.ready:
        raise SystemExit("Configure o Gemini gratuito e confirme que o faturamento está desativado.")
    with Session(engine) as db:
        actor = db.scalar(select(User.id).where(User.email == arguments.operador.strip().lower(), User.ativo))
    if actor is None:
        raise SystemExit("Informe uma conta ativa da instalação para atribuir o teste.")
    try:
        selected, _, _ = await provider_highlights(actor, None, [], synthetic=True)
        if selected != [0]:
            raise ValueError()
    except Exception:
        raise SystemExit("A validação fictícia falhou. Confira credencial, modelo e quota.") from None
    print(f"{config.model}: teste fictício concluído.")


if __name__ == "__main__":
    asyncio.run(main())
