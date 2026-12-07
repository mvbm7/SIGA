from datetime import timedelta
from hashlib import sha256
from os import getenv
from secrets import token_urlsafe

import pyotp
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from sqlalchemy import delete

from .models import AccountEvent

SECURITY_TITLES = {
    "LOGIN": "Novo acesso à sua conta",
    "SENHA": "Senha alterada",
    "SESSAO_REVOGADA": "Sessão revogada",
    "FATOR_ATIVADO": "Autenticação em dois fatores ativada",
    "FATOR_DESATIVADO": "Autenticação em dois fatores desativada",
    "CODIGOS_GERADOS": "Códigos de recuperação renovados",
    "RECUPERACAO_USADA": "Código de recuperação utilizado",
}


def device(request):
    agent = request.headers.get("User-Agent", "")[:512].lower()
    browser = next((label for marker, label in (
        ("edg", "Edge"), ("opr", "Opera"), ("firefox", "Firefox"), ("chrome", "Chrome"), ("safari", "Safari"),
    ) if marker in agent), "Navegador desconhecido")
    platform = next((label for marker, label in (
        ("android", "Android"), ("iphone", "iOS"), ("ipad", "iPadOS"), ("windows", "Windows"),
        ("mac os", "macOS"), ("linux", "Linux"),
    ) if marker in agent), "Sistema desconhecido")
    return f"{browser} · {platform}"


def log_event(db, user_id, action, request=None, *, alert=False):
    row = AccountEvent(usuario_id=user_id, acao=action, dispositivo=device(request) if request else None)
    db.add(row)
    if alert:
        from .inbox import notify
        db.flush()
        title = SECURITY_TITLES[action]
        notify(db, user_id, "SEGURANCA", f"seguranca:{row.id}", title, title + ". Consulte Segurança em Meu perfil.", row.id)


def prune(db, instant):
    cutoff = instant - timedelta(days=90)
    db.execute(delete(AccountEvent).where(AccountEvent.ocorrido_em < cutoff))
    from .models import Notification
    db.execute(delete(Notification).where(Notification.tipo == "SEGURANCA", Notification.criada_em < cutoff))


def cipher():
    key = getenv("SIGA_TOTP_KEY")
    try:
        return Fernet(key.encode()) if key else None
    except (ValueError, TypeError):
        return None


def protected_secret(factor):
    encryption = cipher()
    if encryption is None:
        raise HTTPException(503, "Autenticação em dois fatores indisponível.")
    try:
        return encryption.decrypt(factor.segredo).decode()
    except InvalidToken:
        raise HTTPException(503, "Autenticação em dois fatores indisponível.") from None


def recovery_codes(factor):
    codes = [token_urlsafe(15) for _ in range(8)]
    factor.recuperacao = [sha256(code.encode()).hexdigest() for code in codes]
    return codes


def consume_factor(factor, code, instant, *, allow_recovery=True):
    totp = pyotp.TOTP(protected_secret(factor))
    step = totp.timecode(instant)
    for offset in (0, -1, 1):
        candidate = step + offset
        if (factor.ultimo_passo is None or candidate > factor.ultimo_passo) and totp.verify(
            code, for_time=instant + timedelta(seconds=offset * totp.interval),
        ):
            factor.ultimo_passo = candidate
            return "TOTP"
    key = sha256(code.encode()).hexdigest()
    if allow_recovery and key in factor.recuperacao:
        factor.recuperacao = [value for value in factor.recuperacao if value != key]
        return "RECUPERACAO"
    return None
