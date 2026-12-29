"""Sessões (cookie httpOnly), perfis e bloqueio após tentativas falhadas."""
import secrets
import time
from datetime import datetime, timedelta
from typing import Optional

from fastapi import Cookie, Depends, HTTPException, Request, Response

from . import config, database as db

COOKIE = "portaria_sessao"
_FALHAS: dict[str, list[float]] = {}
MAX_FALHAS, JANELA_S = 5, 300


def _chave_falhas(numero: str, ip: str) -> str:
    return f"{numero.lower()}|{ip}"


def verificar_bloqueio(numero: str, ip: str) -> None:
    agora = time.time()
    tentativas = [t for t in _FALHAS.get(_chave_falhas(numero, ip), []) if agora - t < JANELA_S]
    _FALHAS[_chave_falhas(numero, ip)] = tentativas
    if len(tentativas) >= MAX_FALHAS:
        espera = int(JANELA_S - (agora - tentativas[0])) // 60 + 1
        raise HTTPException(status_code=429, detail=f"Demasiadas tentativas falhadas. Tente de novo dentro de {espera} min.")


def registar_falha(numero: str, ip: str) -> None:
    _FALHAS.setdefault(_chave_falhas(numero, ip), []).append(time.time())


def limpar_falhas(numero: str, ip: str) -> None:
    _FALHAS.pop(_chave_falhas(numero, ip), None)


def criar_sessao(conn, utilizador_id: int, ip: str, resposta: Response) -> None:
    token = secrets.token_urlsafe(32)
    expira = datetime.now() + timedelta(hours=config.SESSAO_HORAS)
    conn.execute(
        "INSERT INTO sessoes (token, utilizador_id, criado_em, expira_em, ip) VALUES (?,?,?,?,?)",
        (token, utilizador_id, db.agora(), expira.strftime(db.FORMATO_DATA_HORA), ip),
    )
    resposta.set_cookie(COOKIE, token, httponly=True, samesite="lax", secure=config.COOKIE_SEGURO,
                        max_age=config.SESSAO_HORAS * 3600, path="/")


def terminar_sessao(token: Optional[str], resposta: Response) -> None:
    if token:
        with db.ligacao() as conn:
            conn.execute("DELETE FROM sessoes WHERE token = ?", (token,))
    resposta.delete_cookie(COOKIE, path="/")


def utilizador_atual(request: Request, portaria_sessao: Optional[str] = Cookie(default=None)) -> dict:
    if not portaria_sessao:
        raise HTTPException(status_code=401, detail="Sessão terminada. Inicie sessão novamente.")
    with db.ligacao() as conn:
        linha = conn.execute(
            "SELECT u.id, u.numero, u.numero_vigilante, u.nome, u.perfil, u.mudar_password, u.ativo, s.expira_em "
            "FROM sessoes s JOIN utilizadores u ON u.id = s.utilizador_id WHERE s.token = ?",
            (portaria_sessao,),
        ).fetchone()
        if not linha or linha["expira_em"] < db.agora() or not linha["ativo"]:
            conn.execute("DELETE FROM sessoes WHERE token = ?", (portaria_sessao,))
            raise HTTPException(status_code=401, detail="Sessão terminada. Inicie sessão novamente.")
        # Prolonga a sessão enquanto estiver a ser usada.
        nova = (datetime.now() + timedelta(hours=config.SESSAO_HORAS)).strftime(db.FORMATO_DATA_HORA)
        conn.execute("UPDATE sessoes SET expira_em = ? WHERE token = ?", (nova, portaria_sessao))
        u = dict(linha)
        turno = conn.execute(
            "SELECT * FROM turnos WHERE utilizador_id = ? AND fim IS NULL ORDER BY inicio DESC LIMIT 1",
            (u["id"],),
        ).fetchone()
        u["turno"] = dict(turno) if turno and u["perfil"] != "admin" else None  # a administração não faz turnos
        u["token"] = portaria_sessao
    request.state.utilizador = u
    return u


def utilizador_ativo(u: dict = Depends(utilizador_atual)) -> dict:
    """Utilizador com a palavra-passe já definida (obrigatório mudar a inicial)."""
    if u["mudar_password"]:
        raise HTTPException(status_code=403, detail="Tem de alterar a palavra-passe antes de continuar.")
    return u


def exigir_admin(u: dict = Depends(utilizador_ativo)) -> dict:
    if u["perfil"] != "admin":
        raise HTTPException(status_code=403, detail="Esta operação está reservada à administração.")
    return u


def exigir_turno(u: dict = Depends(utilizador_ativo)) -> dict:
    """Vigilantes só podem registar com o turno iniciado; a administração pode sempre."""
    if u["perfil"] != "admin" and not u["turno"]:
        raise HTTPException(status_code=409, detail="Inicie o seu turno antes de fazer registos.")
    return u
