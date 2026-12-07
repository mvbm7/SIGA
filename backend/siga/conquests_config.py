import os
from datetime import datetime
from zoneinfo import ZoneInfo

from .config import demo

ZONE = ZoneInfo("America/Fortaleza")
INITIAL_RULES = {"CADASTRO": 10, "COMPLEMENTACAO": 5}
LEVELS = ((0, "Iniciante"), (500, "Explorador patrimonial"), (1500, "Especialista cadastral"),
          (3000, "Guardião patrimonial"), (6000, "Mestre patrimonial"), (10000, "Referência patrimonial"))
BADGES = {
    "PRIMEIRO_PASSO": ("Primeiro passo", "CADASTRO", 1),
    "CENTURIAO": ("Centurião", "CADASTRO", 100),
    "ORGANIZADOR": ("Organizador", "COMPLEMENTACAO", 100),
}
REQUIRED_FIELDS = ("descricao", "categoria_id", "predio_id", "setor_id")


def settings():
    value = os.getenv("SIGA_CONQUISTAS_INICIO", "")
    mode = os.getenv("SIGA_CONQUISTAS_MODO")
    if not value or not (mode == "demonstracao" and demo or mode == "institucional" and not demo):
        return None
    try:
        start = datetime.fromisoformat(value)
        if start.tzinfo is None:
            start = start.replace(tzinfo=ZONE)
    except ValueError:
        return None
    return start, mode + "-v1", INITIAL_RULES


def admin_allowed():
    return settings() is not None


def reward_limit():
    if not demo:
        return 0
    try:
        return max(0, int(os.getenv("SIGA_CONQUISTAS_LIMITE_RECOMPENSA_DEMO", "50")))
    except ValueError:
        return 0


def symbolic_catalog():
    if demo or os.getenv("SIGA_CONQUISTAS_CATALOGO_SIMBOLICO") == "true":
        return LEVELS, BADGES
    return ((0, "Participante"),), {}
