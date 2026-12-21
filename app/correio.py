"""Receção de e-mail por IMAP: verificação periódica, gravação na base de dados e anexos.

Lê as mensagens sem as marcar como lidas no servidor (BODY.PEEK) e guarda o UID
da última mensagem importada, para só trazer mensagens novas em cada verificação.
"""
import asyncio
import html
import imaplib
import re
import ssl
from datetime import datetime
from email import message_from_bytes, policy
from email.utils import getaddresses, parsedate_to_datetime
from pathlib import Path

from . import config, database as db

ANEXOS_DIR = config.DB_PATH.parent / "anexos"
MAX_ANEXO = 15 * 1024 * 1024        # anexos maiores não são guardados (fica só o nome)
PRIMEIRA_IMPORTACAO = 25            # na 1.ª ligação importa só as últimas N mensagens

estado = {"ultima_verificacao": None, "erro": None, "a_verificar": False, "novos_ultima": 0}


class ErroImap(Exception):
    pass


# ------------------------------------------------------------------ configuração

def cfg_imap() -> dict:
    d = db.obter_definicoes()
    return {
        "ativo": str(d.get("imap_ativo", "0")) in ("1", "true", "True"),
        "host": (d.get("imap_host") or "").strip(),
        "port": int(d.get("imap_port") or 993),
        "seguranca": (d.get("imap_seguranca") or "ssl").lower(),
        "user": (d.get("imap_user") or "").strip(),
        "password": d.get("imap_password") or "",
        "pasta": (d.get("imap_pasta") or "INBOX").strip() or "INBOX",
        "intervalo": max(30, int(d.get("imap_intervalo") or 60)),
        "verificar_cert": str(d.get("imap_verificar_cert", "1")) not in ("0", "false", "False"),
    }


def ligar(c: dict) -> imaplib.IMAP4:
    if not c["host"] or not c["user"]:
        raise ErroImap("O servidor de receção (IMAP) não está configurado.")
    contexto = ssl.create_default_context()
    if not c["verificar_cert"]:
        contexto.check_hostname = False
        contexto.verify_mode = ssl.CERT_NONE
    try:
        if c["seguranca"] == "ssl":
            m = imaplib.IMAP4_SSL(c["host"], c["port"], ssl_context=contexto, timeout=30)
        else:
            m = imaplib.IMAP4(c["host"], c["port"], timeout=30)
            if c["seguranca"] == "starttls":
                m.starttls(ssl_context=contexto)
        m.login(c["user"], c["password"])
    except imaplib.IMAP4.error as erro:
        raise ErroImap(f"O servidor recusou a autenticação: {_txt(erro)}")
    except (OSError, ssl.SSLError) as erro:
        raise ErroImap(f"Não foi possível ligar a {c['host']}:{c['port']}: {erro}")
    tipo, _ = m.select(_pasta_imap(c["pasta"]), readonly=True)
    if tipo != "OK":
        m.logout()
        raise ErroImap(f"A pasta '{c['pasta']}' não existe nesta caixa de correio.")
    return m


def _pasta_imap(nome: str) -> str:
    return f'"{nome}"' if " " in nome and not nome.startswith('"') else nome


def _txt(v) -> str:
    return v.decode(errors="replace") if isinstance(v, bytes) else str(v)


def testar(c: dict) -> int:
    """Liga, abre a pasta e devolve o número de mensagens (sem importar nada)."""
    m = ligar(c)
    try:
        tipo, dados = m.status(_pasta_imap(c["pasta"]), "(MESSAGES)")
        n = re.search(rb"MESSAGES (\d+)", dados[0] or b"")
        return int(n.group(1)) if n else 0
    finally:
        _sair(m)


def _sair(m):
    try:
        m.logout()
    except Exception:
        pass


# --------------------------------------------------------------------- análise

def _endereco(valor) -> tuple[str, str]:
    pares = getaddresses([str(valor or "")])
    if not pares:
        return "", ""
    nome, email = pares[0]
    return nome or "", email or ""


def _lista(valor) -> str:
    return ", ".join(f"{n} <{e}>" if n else e for n, e in getaddresses([str(valor or "")]) if e)


def _data_local(valor) -> str:
    try:
        d = parsedate_to_datetime(str(valor))
        if d.tzinfo:
            d = d.astimezone().replace(tzinfo=None)
        return d.strftime(db.FORMATO_DATA_HORA)
    except Exception:
        return db.agora()


def html_para_texto(conteudo: str) -> str:
    t = re.sub(r"(?is)<(script|style|head).*?</\1>", " ", conteudo)
    t = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</h\d>|</li>", "\n", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t)
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", t).strip()


def _nome_seguro(nome: str) -> str:
    nome = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", "_", nome).strip(" .") or "anexo"
    return nome[:150]


def analisar(bruto: bytes) -> dict:
    msg = message_from_bytes(bruto, policy=policy.default)
    de_nome, de_email = _endereco(msg["from"])
    corpo_txt, corpo_html = "", ""
    try:
        parte = msg.get_body(preferencelist=("plain",))
        if parte is not None:
            corpo_txt = parte.get_content()
        parte = msg.get_body(preferencelist=("html",))
        if parte is not None:
            corpo_html = parte.get_content()
    except Exception:
        pass
    if not corpo_txt and corpo_html:
        corpo_txt = html_para_texto(corpo_html)

    anexos = []
    for parte in msg.iter_attachments():
        nome = parte.get_filename()
        if not nome:
            continue
        try:
            dados = parte.get_payload(decode=True) or b""
        except Exception:
            dados = b""
        anexos.append({"nome": _nome_seguro(nome), "tipo": parte.get_content_type(), "dados": dados})

    return {
        "message_id": str(msg["message-id"] or "").strip(),
        "de_nome": de_nome, "de_email": de_email,
        "para": _lista(msg["to"]), "cc": _lista(msg["cc"]),
        "assunto": str(msg["subject"] or "(sem assunto)").strip() or "(sem assunto)",
        "data_envio": _data_local(msg["date"]),
        "texto": (corpo_txt or "").strip()[:200_000],
        "html": (corpo_html or "")[:500_000],
        "anexos": anexos,
    }


def guardar(conn, uidvalidity: str, uid: int, dados: dict) -> int | None:
    if dados["message_id"] and conn.execute("SELECT 1 FROM emails WHERE message_id = ?", (dados["message_id"],)).fetchone():
        return None
    cur = conn.execute(
        "INSERT INTO emails (uidvalidity, uid, message_id, de_nome, de_email, para, cc, assunto, data_envio, "
        "recebido_em, texto, html, n_anexos) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (uidvalidity, uid, dados["message_id"], dados["de_nome"], dados["de_email"], dados["para"], dados["cc"],
         dados["assunto"], dados["data_envio"], db.agora(), dados["texto"], dados["html"], len(dados["anexos"])))
    email_id = cur.lastrowid
    for a in dados["anexos"]:
        caminho = None
        if 0 < len(a["dados"]) <= MAX_ANEXO:
            pasta = ANEXOS_DIR / str(email_id)
            pasta.mkdir(parents=True, exist_ok=True)
            destino = pasta / a["nome"]
            i = 1
            while destino.exists():
                destino = pasta / f"{i}_{a['nome']}"
                i += 1
            destino.write_bytes(a["dados"])
            caminho = str(destino.relative_to(ANEXOS_DIR))
        conn.execute("INSERT INTO emails_anexos (email_id, nome, tipo, tamanho, caminho) VALUES (?,?,?,?,?)",
                     (email_id, a["nome"], a["tipo"], len(a["dados"]), caminho))
    return email_id


# ------------------------------------------------------------------ verificação

def verificar(c: dict | None = None, ligacao=None) -> int:
    """Importa as mensagens novas. Devolve quantas foram importadas."""
    c = c or cfg_imap()
    m = ligacao or ligar(c)
    novos = 0
    try:
        tipo, dados = m.status(_pasta_imap(c["pasta"]), "(UIDVALIDITY)")
        uv = re.search(rb"UIDVALIDITY (\d+)", (dados[0] if dados else b"") or b"")
        uidvalidity = uv.group(1).decode() if uv else "0"
        defs = db.obter_definicoes()
        ultimo = int(defs.get("imap_ultimo_uid") or 0) if defs.get("imap_uidvalidity") == uidvalidity else 0

        tipo, dados = m.uid("SEARCH", None, f"UID {ultimo + 1}:*" if ultimo else "ALL")
        uids = sorted(int(u) for u in (dados[0] or b"").split() if int(u) > ultimo)
        if not ultimo:
            uids = uids[-PRIMEIRA_IMPORTACAO:]

        for uid in uids:
            tipo, partes = m.uid("FETCH", str(uid), "(BODY.PEEK[])")
            bruto = next((p[1] for p in partes or [] if isinstance(p, tuple) and len(p) > 1), None)
            if bruto:
                with db.ligacao() as conn:
                    if guardar(conn, uidvalidity, uid, analisar(bruto)):
                        novos += 1
            db.guardar_definicoes({"imap_uidvalidity": uidvalidity, "imap_ultimo_uid": uid})
        if not uids:
            db.guardar_definicoes({"imap_uidvalidity": uidvalidity})
    finally:
        if ligacao is None:
            _sair(m)
    return novos


def verificar_agora() -> dict:
    if estado["a_verificar"]:
        return {"novos": 0, "erro": None, "ocupado": True}
    estado["a_verificar"] = True
    try:
        n = verificar()
        estado.update(erro=None, novos_ultima=n)
        return {"novos": n, "erro": None}
    except Exception as erro:
        estado["erro"] = str(erro)
        return {"novos": 0, "erro": str(erro)}
    finally:
        estado["a_verificar"] = False
        estado["ultima_verificacao"] = db.agora()


async def ciclo_verificacao():
    """Tarefa de fundo: verifica a caixa de correio a cada N segundos (se ativa)."""
    await asyncio.sleep(5)
    while True:
        try:
            c = cfg_imap()
            if c["ativo"]:
                await asyncio.to_thread(verificar_agora)
            espera = c["intervalo"]
        except Exception as erro:  # nunca deixa a tarefa morrer
            estado["erro"] = str(erro)
            espera = 60
        await asyncio.sleep(espera)


def caminho_anexo(relativo: str) -> Path:
    p = (ANEXOS_DIR / relativo).resolve()
    if not str(p).startswith(str(ANEXOS_DIR.resolve())):
        raise ValueError("Caminho inválido")
    return p
