"""Configuração lida do ficheiro .env (com valores por omissão seguros)."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _env(nome: str, omissao: str = "") -> str:
    return os.getenv(nome, omissao).strip()


def _env_bool(nome: str, omissao: bool) -> bool:
    valor = os.getenv(nome)
    if valor is None or valor.strip() == "":
        return omissao
    return valor.strip().lower() in ("1", "true", "sim", "yes", "on")


# Servidor
HOST = _env("HOST", "0.0.0.0")
PORT = int(_env("PORT", "8080") or "8080")

# Base de dados
DB_PATH = Path(_env("DB_PATH", str(BASE_DIR / "data" / "portaria.db")))
if not DB_PATH.is_absolute():
    DB_PATH = BASE_DIR / DB_PATH
BACKUP_DIR = DB_PATH.parent / "backups"
BACKUP_DIAS = int(_env("BACKUP_DIAS", "30") or "30")

# Identificação
EMPRESA_NOME = _env("EMPRESA_NOME", "A Minha Empresa")

# Conta de administração criada no primeiro arranque (só se ainda não existir nenhum utilizador).
# A palavra-passe tem de ser alterada no primeiro início de sessão.
ADMIN_NUMERO = _env("ADMIN_NUMERO", "admin")
ADMIN_PASSWORD = _env("ADMIN_PASSWORD", "admin")

# Sessões
SESSAO_HORAS = int(_env("SESSAO_HORAS", "14") or "14")
COOKIE_SEGURO = _env_bool("COOKIE_SEGURO", False)  # True apenas se servir por HTTPS

# SMTP (valores por omissão; podem ser substituídos no painel de Administração)
SMTP_DEFAULTS = {
    "smtp_host": _env("SMTP_HOST", ""),
    "smtp_port": _env("SMTP_PORT", "587"),
    "smtp_user": _env("SMTP_USER", ""),
    "smtp_password": _env("SMTP_PASSWORD", ""),
    "smtp_seguranca": _env("SMTP_SEGURANCA", "starttls").lower(),  # starttls | ssl | nenhuma
    "smtp_verificar_cert": "1" if _env_bool("SMTP_VERIFICAR_CERT", True) else "0",
    "smtp_remetente": _env("SMTP_REMETENTE", ""),
    "smtp_remetente_nome": _env("SMTP_REMETENTE_NOME", "Portaria"),
    "email_destinatarios": _env("EMAIL_DESTINATARIOS", ""),
    "empresa_nome": EMPRESA_NOME,
}
