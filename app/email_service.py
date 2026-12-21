"""Envio de e-mail por SMTP (Gmail, Outlook/Office 365 ou servidor interno)."""
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

REGEX_EMAIL = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$")


class ErroEmail(Exception):
    pass


def separar_destinatarios(texto_ou_lista) -> list[str]:
    if isinstance(texto_ou_lista, str):
        itens = re.split(r"[,;\s]+", texto_ou_lista)
    else:
        itens = []
        for t in texto_ou_lista or []:
            itens += re.split(r"[,;\s]+", t)
    vistos, resultado = set(), []
    for item in (i.strip() for i in itens):
        if item and item.lower() not in vistos:
            if not REGEX_EMAIL.match(item):
                raise ErroEmail(f"Endereço de e-mail inválido: {item}")
            vistos.add(item.lower())
            resultado.append(item)
    return resultado


def enviar(cfg: dict, destinatarios: list[str], assunto: str, html_corpo: str,
           texto_corpo: str, anexos: list[tuple[str, bytes, str]] | None = None) -> None:
    host = (cfg.get("smtp_host") or "").strip()
    if not host:
        raise ErroEmail("O servidor SMTP não está configurado (Definições ou ficheiro .env).")
    if not destinatarios:
        raise ErroEmail("Indique pelo menos um destinatário.")

    try:
        porta = int(cfg.get("smtp_port") or 587)
    except ValueError:
        raise ErroEmail("Porta SMTP inválida.")
    seguranca = (cfg.get("smtp_seguranca") or "starttls").lower()
    utilizador = (cfg.get("smtp_user") or "").strip()
    password = cfg.get("smtp_password") or ""
    remetente = (cfg.get("smtp_remetente") or utilizador).strip()
    if not remetente:
        raise ErroEmail("Defina o endereço do remetente (SMTP_REMETENTE).")

    msg = EmailMessage()
    msg["Subject"] = assunto
    msg["From"] = formataddr((cfg.get("smtp_remetente_nome") or "Portaria", remetente))
    msg["To"] = ", ".join(destinatarios)
    msg["Message-ID"] = make_msgid(domain=remetente.split("@")[-1] if "@" in remetente else None)
    msg.set_content(texto_corpo)
    msg.add_alternative(html_corpo, subtype="html")
    for nome_ficheiro, dados, mime in anexos or []:
        principal, secundario = mime.split("/", 1)
        msg.add_attachment(dados, maintype=principal, subtype=secundario, filename=nome_ficheiro)

    contexto = ssl.create_default_context()
    if str(cfg.get("smtp_verificar_cert", "1")) in ("0", "false", "False"):
        # Útil para servidores SMTP internos com certificado autoassinado.
        contexto.check_hostname = False
        contexto.verify_mode = ssl.CERT_NONE

    try:
        if seguranca == "ssl":
            servidor = smtplib.SMTP_SSL(host, porta, context=contexto, timeout=30)
        else:
            servidor = smtplib.SMTP(host, porta, timeout=30)
        with servidor:
            servidor.ehlo()
            if seguranca == "starttls":
                servidor.starttls(context=contexto)
                servidor.ehlo()
            if utilizador:
                servidor.login(utilizador, password)
            servidor.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise ErroEmail("Autenticação SMTP recusada. Verifique o utilizador e a palavra-passe "
                        "(no Gmail é necessária uma 'palavra-passe de aplicação').")
    except smtplib.SMTPRecipientsRefused:
        raise ErroEmail("O servidor recusou um ou mais destinatários.")
    except (smtplib.SMTPException, OSError) as erro:
        raise ErroEmail(f"Falha no envio: {erro}")
