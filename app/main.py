"""API e servidor web da aplicação de Portaria & Receção."""
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import BackgroundTasks, Cookie, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import asyncio
import mimetypes

from . import __version__, auth, config, correio, database as db, importacao, impressao
from .auth import exigir_admin, exigir_turno, utilizador_atual, utilizador_ativo
from .consultas import SELECT_REGISTO, descrever_filtros, linha_resumo, procurar
from .email_service import ErroEmail, enviar, separar_destinatarios
from .relatorios import gerar_csv, gerar_html_email, gerar_pdf
from .schemas import (FuncionarioIn, NotaIn, NotasConfig, TIPOS_NOTA, TIPOS_LABEL, BalaoMapaIn, ChaveIn, CorrecaoHora, Definicoes, EdificioIn, ImapIn, ImpressoraIn, PedidoImpressao, SequenciaChaves, Fecho, Filtros, Login, ModeloEnvioIn, MudarPassword,
                      NotasTurno, PedidoEmail, RegistoCriar, RegistoEditar, UtilizadorIn, ViaturaIn)

STATIC_DIR = config.BASE_DIR / "static"


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    db.inicializar()
    tarefa = asyncio.create_task(correio.ciclo_verificacao())
    yield
    tarefa.cancel()


app = FastAPI(title="Portaria & Receção", version=__version__, lifespan=ciclo_de_vida)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.middleware("http")
async def sem_cache_antiga(request, call_next):
    """As páginas e os ficheiros da aplicação são sempre confirmados junto do servidor (resposta 304 se não
    mudaram). Assim, depois de uma atualização o browser nunca fica com versões antigas, nem dentro do mapa."""
    resposta = await call_next(request)
    caminho = request.url.path
    if caminho in ("/", "/mapa", "/imprimir") or caminho.startswith("/static/"):
        resposta.headers["Cache-Control"] = "no-cache"
    return resposta


# ------------------------------------------------------------------ utilitários

def filtros_da_query(
    q: Optional[str] = None,
    tipos: Optional[str] = Query(default=None, description="Lista separada por vírgulas"),
    estado: str = "todos",
    nome: Optional[str] = None,
    sala: Optional[str] = None,
    matricula: Optional[str] = None,
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
    turno_id: Optional[int] = None,
    vigilante_id: Optional[int] = None,
) -> Filtros:
    lista = [t for t in (tipos or "").split(",") if t.strip()]
    try:
        return Filtros(q=q, tipos=lista, estado=estado, nome=nome, sala=sala, matricula=matricula,
                       data_inicio=data_inicio, data_fim=data_fim, turno_id=turno_id, vigilante_id=vigilante_id)
    except Exception as erro:
        raise HTTPException(status_code=422, detail=f"Filtros inválidos: {erro}")


def _ip(request: Request) -> str:
    return request.client.host if request.client else ""


def _converter_dh(valor: Optional[str]) -> Optional[str]:
    if not valor:
        return None
    texto = valor.replace("T", " ").strip()
    for formato in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(texto, formato).strftime(db.FORMATO_DATA_HORA)
        except ValueError:
            continue
    raise HTTPException(status_code=422, detail=f"Data/hora inválida: {valor}")


def _obter(conn, registo_id: int) -> dict:
    linha = conn.execute(f"SELECT {SELECT_REGISTO} FROM registos WHERE id = ?", (registo_id,)).fetchone()
    if not linha:
        raise HTTPException(status_code=404, detail="Registo não encontrado.")
    return dict(linha)


def _publico(u: dict) -> dict:
    return {k: u[k] for k in ("id", "numero", "numero_vigilante", "nome", "perfil", "mudar_password", "turno") if k in u}


def _atualizar_viatura(conn, matricula: Optional[str], modelo: Optional[str], km: Optional[int]) -> None:
    if not matricula:
        return
    conn.execute(
        "INSERT INTO viaturas (matricula, modelo, km_atual) VALUES (?, ?, ?) "
        "ON CONFLICT(matricula) DO UPDATE SET "
        "  modelo = COALESCE(excluded.modelo, viaturas.modelo), "
        "  km_atual = CASE WHEN excluded.km_atual IS NOT NULL "
        "                   AND (viaturas.km_atual IS NULL OR excluded.km_atual >= viaturas.km_atual) "
        "              THEN excluded.km_atual ELSE viaturas.km_atual END",
        (matricula, modelo, km),
    )


def _validar_e_preparar(dados: dict, tipo: str, conn, ignorar_id: Optional[int] = None) -> dict:
    """Regras por tipo + deteção de duplicados em curso."""
    dados["matricula"] = db.normalizar_matricula(dados.get("matricula"))
    dados["matricula_pessoal"] = db.normalizar_matricula(dados.get("matricula_pessoal"))
    edificio_id = dados.pop("edificio_id", None)
    if dados.get("chave"):
        dados["chave"] = dados["chave"].strip().upper()
    if dados.get("etiqueta"):
        dados["etiqueta"] = dados["etiqueta"].strip().upper()
    if dados.get("telemovel"):
        dados["telemovel"] = normalizar_telemovel(dados["telemovel"])

    obrigatorios = {
        "funcionario": [("nome", "Nome completo")],
        "viatura": [("matricula", "Matrícula"), ("nome", "Condutor")],
        "visitante": [("nome", "Nome")],
        "troca": [("nome", "Nome"), ("telemovel", "Telemóvel"), ("matricula_pessoal", "Matrícula da viatura pessoal")],
        "chave": [("chave", "Chave"), ("nome", "Entregue a")],
        "achado": [("nome", "Objeto encontrado")],
    }[tipo]
    em_falta = [rotulo for campo, rotulo in obrigatorios if not dados.get(campo)]
    if em_falta:
        raise HTTPException(status_code=422, detail="Campos obrigatórios em falta: " + ", ".join(em_falta))

    aplicaveis = {
        "funcionario": {"nome", "departamento", "empresa", "observacoes"},
        "viatura": {"nome", "matricula", "modelo", "km_saida", "km_entrada", "destino", "observacoes"},
        "visitante": {"nome", "categoria", "empresa", "documento", "pessoa_visitar", "departamento", "observacoes"},
        "troca": {"nome", "telemovel", "matricula_pessoal", "lugar", "etiqueta", "matricula", "modelo", "km_saida", "km_entrada", "observacoes"},
        "chave": {"nome", "chave", "departamento", "empresa", "observacoes"},
        "achado": {"nome", "categoria", "departamento", "matricula", "encontrado_por", "entregue_a", "observacoes"},
    }[tipo]
    for campo in list(dados.keys()):
        if campo in RegistoCriar.model_fields and campo != "tipo" and campo not in aplicaveis:
            dados[campo] = None

    if dados.get("km_saida") is not None and dados.get("km_entrada") is not None \
            and dados["km_entrada"] < dados["km_saida"]:
        raise HTTPException(status_code=422, detail="Os km de entrada não podem ser inferiores aos km de saída.")

    excluir = "AND id <> ?" if ignorar_id else ""
    extra = [ignorar_id] if ignorar_id else []

    if tipo == "funcionario":
        existe = conn.execute(
            f"SELECT id FROM registos WHERE tipo='funcionario' AND hora_fim IS NULL "
            f"AND norm(nome) = ? {excluir}", [db.normalizar_texto(dados['nome'])] + extra).fetchone()
        if existe:
            raise HTTPException(status_code=409, detail=f"{dados['nome']} já tem uma entrada em curso (registo n.º {existe['id']}).")

    if tipo == "achado":
        if dados.get("categoria") not in (None, "Sala", "Viatura", "Estúdio", "Outro"):
            raise HTTPException(status_code=422, detail="Local inválido: use Sala, Viatura, Estúdio ou Outro.")

    if tipo in ("viatura", "troca") and dados.get("matricula"):
        existe = conn.execute(
            f"SELECT id, nome FROM registos WHERE tipo IN ('viatura','troca') AND hora_fim IS NULL "
            f"AND matricula = ? {excluir}", [dados["matricula"]] + extra).fetchone()
        if existe:
            raise HTTPException(status_code=409, detail=f"A viatura {dados['matricula']} já está fora com "
                                                        f"{existe['nome']} (registo n.º {existe['id']}).")
        viatura = conn.execute("SELECT ativa FROM viaturas WHERE matricula = ?", (dados["matricula"],)).fetchone()
        if viatura and not viatura["ativa"]:
            raise HTTPException(status_code=409, detail=f"A viatura {dados['matricula']} está marcada como inativa na frota.")

    if tipo == "chave":
        edificio = None
        if edificio_id:
            edificio = conn.execute("SELECT * FROM edificios WHERE id = ?", (edificio_id,)).fetchone()
            if not edificio:
                raise HTTPException(status_code=422, detail="O edifício escolhido já não existe.")
        elif conn.execute("SELECT COUNT(*) FROM edificios").fetchone()[0]:
            raise HTTPException(status_code=422, detail="Escolha o edifício da chave.")
        nome_chave = f"{dados['chave']} do {edificio['nome']}" if edificio else dados["chave"]
        chave = conn.execute("SELECT * FROM chaves WHERE IFNULL(edificio_id, 0) = ? AND codigo = ? COLLATE NOCASE",
                             (edificio_id or 0, dados["chave"])).fetchone()
        if chave:
            existe = conn.execute(
                f"SELECT id, nome FROM registos WHERE tipo='chave' AND hora_fim IS NULL AND chave_id = ? {excluir}",
                [chave["id"]] + extra).fetchone()
            if existe:
                raise HTTPException(status_code=409, detail=f"A chave {nome_chave} já está entregue a {existe['nome']} "
                                                            f"(registo n.º {existe['id']}). Registe primeiro a devolução.")
            if not chave["ativa"]:
                raise HTTPException(status_code=409, detail=f"A chave {nome_chave} está desativada no quadro de chaves.")
            if not dados.get("departamento"):
                dados["departamento"] = chave["sala"]
            chave_id = chave["id"]
        else:  # chave nova: entra no quadro automaticamente
            chave_id = conn.execute("INSERT INTO chaves (edificio_id, codigo, sala) VALUES (?,?,?)",
                                    (edificio_id, dados["chave"], dados.get("departamento"))).lastrowid
        dados["chave_id"] = chave_id
        dados["edificio"] = edificio["nome"] if edificio else None

    if tipo == "troca":
        existe = conn.execute(
            f"SELECT id FROM registos WHERE tipo='troca' AND hora_fim IS NULL "
            f"AND matricula_pessoal = ? {excluir}", [dados["matricula_pessoal"]] + extra).fetchone()
        if existe:
            raise HTTPException(status_code=409, detail=f"A viatura pessoal {dados['matricula_pessoal']} já está "
                                                        f"registada no parque (registo n.º {existe['id']}).")
        if dados.get("etiqueta"):
            existe = conn.execute(
                f"SELECT id, nome FROM registos WHERE tipo='troca' AND hora_fim IS NULL "
                f"AND UPPER(etiqueta) = ? {excluir}", [dados["etiqueta"]] + extra).fetchone()
            if existe:
                raise HTTPException(status_code=409, detail=f"A etiqueta {dados['etiqueta']} já está em uso por "
                                                            f"{existe['nome']} (registo n.º {existe['id']}).")
    return dados


# ---------------------------------------------------------------------- páginas

@app.get("/", include_in_schema=False)
def pagina_inicial():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(STATIC_DIR / "favicon.ico", media_type="image/x-icon")


@app.get("/imprimir", include_in_schema=False)
def pagina_impressao():
    return FileResponse(STATIC_DIR / "imprimir.html")


@app.get("/mapa", include_in_schema=False)
def pagina_mapa():
    return FileResponse(STATIC_DIR / "mapa.html")


# ------------------------------------------------------------- sessão / contas

@app.get("/api/info")
def info():
    cfg = db.obter_definicoes()
    return {"empresa": cfg.get("empresa_nome") or config.EMPRESA_NOME, "versao": __version__,
            "hora_servidor": db.agora()}


@app.post("/api/login")
def login(dados: Login, request: Request, response: Response):
    ip = _ip(request)
    auth.verificar_bloqueio(dados.numero, ip)
    with db.ligacao() as conn:
        entrada = dados.numero.strip()  # utilizador ou número de vigilante
        u = conn.execute("SELECT * FROM utilizadores WHERE apagado = 0 AND (numero = ?1 COLLATE NOCASE "
                         "OR numero_vigilante = ?1 COLLATE NOCASE) ORDER BY numero = ?1 COLLATE NOCASE DESC LIMIT 1",
                         (entrada,)).fetchone()
        if not u or not db.verificar_password(dados.password, u["password_hash"]):
            auth.registar_falha(dados.numero, ip)
            raise HTTPException(status_code=401, detail="Número ou palavra-passe incorretos.")
        if not u["ativo"]:
            raise HTTPException(status_code=403, detail="Esta conta está desativada. Contacte a administração.")
        auth.limpar_falhas(dados.numero, ip)
        conn.execute("UPDATE utilizadores SET ultimo_login = ? WHERE id = ?", (db.agora(), u["id"]))
        auth.criar_sessao(conn, u["id"], ip, response)
    return {"ok": True}


@app.delete("/api/utilizadores/{uid}")
def apagar_utilizador(uid: int, admin: dict = Depends(exigir_admin)):
    """Apaga a conta. Se já tiver turnos ou registos, o nome fica no histórico, mas a conta
    desaparece da lista, deixa de poder entrar e o número fica livre para outra pessoa."""
    if uid == admin["id"]:
        raise HTTPException(status_code=409, detail="Não pode apagar a sua própria conta.")
    with db.ligacao() as conn:
        u = conn.execute("SELECT * FROM utilizadores WHERE id = ? AND apagado = 0", (uid,)).fetchone()
        if not u:
            raise HTTPException(status_code=404, detail="Utilizador não encontrado.")
        if u["perfil"] == "admin" and u["ativo"] and _admins_ativos(conn, uid) == 0:
            raise HTTPException(status_code=409, detail="Tem de existir pelo menos uma conta de administração ativa.")
        conn.execute("UPDATE turnos SET fim = ?, fechado_por = ?, notas_fim = COALESCE(notas_fim, "
                     "'Fechado: a conta foi apagada.') WHERE utilizador_id = ? AND fim IS NULL",
                     (db.agora(), admin["id"], uid))
        conn.execute("DELETE FROM sessoes WHERE utilizador_id = ?", (uid,))
        usado = any(conn.execute(q, (uid,)).fetchone() for q in (
            "SELECT 1 FROM turnos WHERE utilizador_id = ? LIMIT 1",
            "SELECT 1 FROM registos WHERE criado_por = ?1 OR fechado_por = ?1 OR hora_corrigida_por = ?1 LIMIT 1",
            "SELECT 1 FROM correcoes_hora WHERE utilizador_id = ? LIMIT 1",
            "SELECT 1 FROM emails WHERE arquivado_por = ? LIMIT 1",
            "SELECT 1 FROM envios_log WHERE utilizador_id = ? LIMIT 1"))
        if usado:
            conn.execute("UPDATE utilizadores SET apagado = 1, ativo = 0, password_hash = '!', "
                         "numero = numero || '#apagado-' || id, numero_vigilante = NULL WHERE id = ?", (uid,))
        else:
            conn.execute("DELETE FROM utilizadores WHERE id = ?", (uid,))
    return {"ok": True, "historico_mantido": usado}


@app.post("/api/logout")
def logout(response: Response, portaria_sessao: Optional[str] = Cookie(default=None)):
    auth.terminar_sessao(portaria_sessao, response)
    return {"ok": True}


@app.get("/api/eu")
def eu(u: dict = Depends(utilizador_atual)):
    return _publico(u)


@app.put("/api/eu/password")
def mudar_password(dados: MudarPassword, u: dict = Depends(utilizador_atual)):
    if dados.atual == dados.nova:
        raise HTTPException(status_code=422, detail="A nova palavra-passe tem de ser diferente da atual.")
    with db.ligacao() as conn:
        guardado = conn.execute("SELECT password_hash FROM utilizadores WHERE id = ?", (u["id"],)).fetchone()[0]
        if not db.verificar_password(dados.atual, guardado):
            raise HTTPException(status_code=401, detail="A palavra-passe atual está incorreta.")
        conn.execute("UPDATE utilizadores SET password_hash = ?, mudar_password = 0 WHERE id = ?",
                     (db.hash_password(dados.nova), u["id"]))
        conn.execute("DELETE FROM sessoes WHERE utilizador_id = ? AND token <> ?", (u["id"], u["token"]))
    return {"ok": True}


# ------------------------------------------------------------------- turnos

def _resumo_turno(conn, turno: dict) -> dict:
    fim = turno["fim"] or db.agora()
    abertos = {t: 0 for t in TIPOS_LABEL}
    for r in conn.execute("SELECT tipo, COUNT(*) c FROM registos WHERE turno_id = ? GROUP BY tipo", (turno["id"],)):
        abertos[r["tipo"]] = r["c"]
    fechados = conn.execute(
        "SELECT COUNT(*) FROM registos WHERE fechado_por = ? AND hora_fim BETWEEN ? AND ?",
        (turno["utilizador_id"], turno["inicio"], fim)).fetchone()[0]
    em_curso = conn.execute("SELECT COUNT(*) FROM registos WHERE hora_fim IS NULL").fetchone()[0]
    return {"abertos": abertos, "total_abertos": sum(abertos.values()), "fechados": fechados,
            "em_curso_agora": em_curso}


@app.get("/api/turnos/passagem")
def passagem_de_turno(u: dict = Depends(utilizador_ativo)):
    """Notas deixadas no fim do turno anterior e turnos ainda abertos por outros vigilantes."""
    with db.ligacao() as conn:
        anterior = conn.execute(
            "SELECT t.*, u.nome AS vigilante FROM turnos t JOIN utilizadores u ON u.id = t.utilizador_id "
            "WHERE t.fim IS NOT NULL ORDER BY t.fim DESC LIMIT 1").fetchone()
        abertos = conn.execute(
            "SELECT t.id, t.inicio, u.nome AS vigilante, COALESCE(NULLIF(u.numero_vigilante, ''), u.numero) AS numero FROM turnos t "
            "JOIN utilizadores u ON u.id = t.utilizador_id WHERE t.fim IS NULL AND t.utilizador_id <> ?",
            (u["id"],)).fetchall()
        em_curso = conn.execute("SELECT COUNT(*) FROM registos WHERE hora_fim IS NULL").fetchone()[0]
    return {"anterior": dict(anterior) if anterior else None, "abertos_outros": [dict(r) for r in abertos],
            "em_curso": em_curso}


@app.post("/api/turnos/iniciar")
def iniciar_turno(dados: NotasTurno = NotasTurno(), u: dict = Depends(utilizador_ativo)):
    if u["perfil"] == "admin":
        raise HTTPException(status_code=403, detail="A administração não faz turnos.")
    if u["turno"]:
        raise HTTPException(status_code=409, detail="Já tem um turno iniciado.")
    with db.ligacao() as conn:
        cur = conn.execute("INSERT INTO turnos (utilizador_id, inicio, notas_inicio) VALUES (?,?,?)",
                           (u["id"], db.agora(), dados.notas))
        return dict(conn.execute("SELECT * FROM turnos WHERE id = ?", (cur.lastrowid,)).fetchone())


@app.get("/api/turnos/atual/resumo")
def resumo_turno_atual(u: dict = Depends(utilizador_ativo)):
    if not u["turno"]:
        raise HTTPException(status_code=404, detail="Não tem nenhum turno iniciado.")
    with db.ligacao() as conn:
        modelos = conn.execute("SELECT id, nome, destinatarios FROM modelos_envio "
                               "WHERE ativo = 1 AND ao_fechar_turno = 1 ORDER BY nome").fetchall()
        return {"turno": u["turno"], "resumo": _resumo_turno(conn, u["turno"]),
                "envios_automaticos": [dict(m) for m in modelos]}


def _fechar_turno(turno_id: int, notas: Optional[str], quem: dict) -> dict:
    with db.ligacao() as conn:
        t = conn.execute("SELECT * FROM turnos WHERE id = ?", (turno_id,)).fetchone()
        if not t:
            raise HTTPException(status_code=404, detail="Turno não encontrado.")
        if t["fim"]:
            raise HTTPException(status_code=409, detail="Este turno já foi terminado.")
        conn.execute("UPDATE turnos SET fim = ?, notas_fim = ?, fechado_por = ? WHERE id = ?",
                     (db.agora(), notas, quem["id"], turno_id))
        turno = dict(conn.execute("SELECT * FROM turnos WHERE id = ?", (turno_id,)).fetchone())
        resumo = _resumo_turno(conn, turno)
        modelos = [dict(m) for m in conn.execute(
            "SELECT * FROM modelos_envio WHERE ativo = 1 AND ao_fechar_turno = 1").fetchall()]
        notas_pendentes = [r[0] for r in conn.execute(
            "SELECT id FROM notas WHERE turno_id = ? AND email_estado = 'pendente' ORDER BY id", (turno_id,))]
    envios = []
    if notas_pendentes and _cfg_notas()["envio"] == "fim_turno":
        r = _enviar_notas(notas_pendentes, f"Portaria · Notas do turno ({len(notas_pendentes)})")
        if r is not None:
            envios.append({"modelo": f"Notas do turno ({len(notas_pendentes)})", **r})
    for m in modelos:
        try:
            r = _enviar_modelo(m, turno, quem)
            envios.append({"modelo": m["nome"], "ok": True, "destinatarios": r["enviados_para"]})
        except (ErroEmail, HTTPException) as erro:
            envios.append({"modelo": m["nome"], "ok": False, "erro": getattr(erro, "detail", str(erro))})
    return {"turno": turno, "resumo": resumo, "envios": envios}


# ------------------------------------------------------------------ notas dos vigilantes

SELECT_NOTA = ("SELECT n.*, u.nome AS autor, COALESCE(NULLIF(u.numero_vigilante, ''), u.numero) AS autor_numero "
               "FROM notas n LEFT JOIN utilizadores u ON u.id = n.criado_por ")


def _cfg_notas() -> dict:
    d = db.obter_definicoes()
    return {"destinatarios": d.get("notas_destinatarios", ""),
            "envio": d.get("notas_envio") or "imediato",
            "urgentes_logo": (d.get("notas_urgentes_logo") or "1") == "1"}


def _html_notas(notas: list[dict]) -> tuple[str, str]:
    import html as h
    e = h.escape
    blocos, texto = [], []
    for n in notas:
        tipo = TIPOS_NOTA.get(n["tipo"], n["tipo"])
        cab = f"{tipo}{' · URGENTE' if n['urgente'] else ''}"
        quando = datetime.fromisoformat(n["criado_em"]).strftime("%d/%m/%Y %H:%M")
        cor = "#b42318" if n["urgente"] else "#1e4a57"
        blocos.append(
            f'<div style="border-left:4px solid {cor};padding:8px 14px;margin:0 0 14px;background:#f6f8f9">'
            f'<div style="font-weight:bold;color:{cor}">{e(cab)}</div>'
            f'<div style="color:#555;font-size:13px">{e(quando)} · {e(n.get("autor") or "")} (n.º {e(n.get("autor_numero") or "")})'
            f'{" · " + e(n["local"]) if n["local"] else ""}</div>'
            f'<div style="margin-top:6px;white-space:pre-wrap">{e(n["texto"])}</div></div>')
        local = " · " + n["local"] if n["local"] else ""
        texto.append(f"{cab}\n{quando} · {n.get('autor')} (n.º {n.get('autor_numero')}){local}\n{n['texto']}\n")
    corpo = ('<div style="font-family:Arial,sans-serif;font-size:14px;color:#222">'
             f'<p>Notas deixadas pelos vigilantes na Portaria:</p>{"".join(blocos)}</div>')
    return corpo, "\n".join(texto)


def _enviar_notas(ids: list[int], assunto: str) -> Optional[dict]:
    """Envia as notas indicadas por e-mail e regista o resultado em cada uma. None se não houver destinatários."""
    cfg = _cfg_notas()
    try:
        para = separar_destinatarios(cfg["destinatarios"])
    except ErroEmail as erro:
        para, erro_dest = [], str(erro)
    else:
        erro_dest = None
    if not para:
        if erro_dest:
            with db.ligacao() as conn:
                conn.executemany("UPDATE notas SET email_estado = 'erro', email_erro = ? WHERE id = ?",
                                 [(erro_dest, i) for i in ids])
            return {"ok": False, "erro": erro_dest}
        return None
    with db.ligacao() as conn:
        marcas = ",".join("?" * len(ids))
        notas = [dict(r) for r in conn.execute(SELECT_NOTA + f"WHERE n.id IN ({marcas}) ORDER BY n.criado_em", ids)]
    if not notas:
        return None
    corpo, texto = _html_notas(notas)
    try:
        enviar(db.obter_definicoes(), para, assunto, corpo, texto)
        estado, erro_txt = "enviada", None
    except ErroEmail as erro:
        estado, erro_txt = "erro", str(erro)
    with db.ligacao() as conn:
        conn.executemany("UPDATE notas SET email_estado = ?, email_em = ?, email_para = ?, email_erro = ? WHERE id = ?",
                         [(estado, db.agora(), ", ".join(para), erro_txt, n["id"]) for n in notas])
    return {"ok": estado == "enviada", "destinatarios": para, **({"erro": erro_txt} if erro_txt else {})}


def _assunto_nota(n: dict) -> str:
    tipo = TIPOS_NOTA.get(n["tipo"], n["tipo"])
    return f"{'[URGENTE] ' if n['urgente'] else ''}Portaria · {tipo}{': ' + n['local'] if n['local'] else ''}"


@app.get("/api/notas")
def listar_notas(limite: int = Query(default=100, ge=1, le=500), q: Optional[str] = None,
                 u: dict = Depends(utilizador_ativo)):
    where, params = "", []
    if q and q.strip():
        where = "WHERE n.texto LIKE ?1 OR n.local LIKE ?1 OR u.nome LIKE ?1 "
        params = [f"%{q.strip()}%"]
    with db.ligacao() as conn:
        itens = [dict(r) for r in conn.execute(SELECT_NOTA + where + f"ORDER BY n.criado_em DESC LIMIT {limite}", params)]
    return {"itens": itens, "envio": _cfg_notas()["envio"], "tem_destinatarios": bool(_cfg_notas()["destinatarios"].strip())}


@app.post("/api/notas")
def criar_nota(dados: NotaIn, tarefas: BackgroundTasks, u: dict = Depends(exigir_turno)):
    cfg = _cfg_notas()
    estado = "pendente" if cfg["destinatarios"].strip() and cfg["envio"] != "desligado" else "nao_enviar"
    with db.ligacao() as conn:
        cur = conn.execute("INSERT INTO notas (tipo, urgente, local, texto, criado_por, turno_id, criado_em, email_estado) "
                           "VALUES (?,?,?,?,?,?,?,?)",
                           (dados.tipo, 1 if dados.urgente else 0, dados.local, dados.texto, u["id"],
                            (u.get("turno") or {}).get("id"), db.agora(), estado))
        nota = dict(conn.execute(SELECT_NOTA + "WHERE n.id = ?", (cur.lastrowid,)).fetchone())
    logo = cfg["envio"] == "imediato" or (cfg["envio"] == "fim_turno" and dados.urgente and cfg["urgentes_logo"]) \
        or (cfg["envio"] == "fim_turno" and not u.get("turno"))
    if estado == "pendente" and logo:
        tarefas.add_task(_enviar_notas, [nota["id"]], _assunto_nota(nota))
        nota["email_estado"] = "a_enviar"
    return nota


@app.delete("/api/notas/{nid}", dependencies=[Depends(exigir_admin)])
def apagar_nota(nid: int):
    with db.ligacao() as conn:
        if not conn.execute("DELETE FROM notas WHERE id = ?", (nid,)).rowcount:
            raise HTTPException(status_code=404, detail="Nota não encontrada.")
    return {"ok": True}


@app.post("/api/notas/{nid}/enviar", dependencies=[Depends(exigir_admin)])
def reenviar_nota(nid: int):
    with db.ligacao() as conn:
        n = conn.execute(SELECT_NOTA + "WHERE n.id = ?", (nid,)).fetchone()
    if not n:
        raise HTTPException(status_code=404, detail="Nota não encontrada.")
    r = _enviar_notas([nid], _assunto_nota(dict(n)))
    if r is None:
        raise HTTPException(status_code=409, detail="Defina primeiro os destinatários das notas (Administração › Notas).")
    if not r["ok"]:
        raise HTTPException(status_code=502, detail=r.get("erro") or "Não foi possível enviar.")
    return r


@app.get("/api/notas/config", dependencies=[Depends(exigir_admin)])
def ler_cfg_notas():
    return _cfg_notas()


@app.put("/api/notas/config", dependencies=[Depends(exigir_admin)])
def guardar_cfg_notas(dados: NotasConfig):
    try:
        para = separar_destinatarios(dados.destinatarios)
    except ErroEmail as erro:
        raise HTTPException(status_code=422, detail=str(erro))
    db.guardar_definicoes({"notas_destinatarios": "; ".join(para), "notas_envio": dados.envio,
                           "notas_urgentes_logo": "1" if dados.urgentes_logo else "0"})
    return _cfg_notas()


@app.post("/api/turnos/terminar")
def terminar_turno(dados: NotasTurno = NotasTurno(), u: dict = Depends(utilizador_ativo)):
    if not u["turno"]:
        raise HTTPException(status_code=409, detail="Não tem nenhum turno iniciado.")
    return _fechar_turno(u["turno"]["id"], dados.notas, u)


@app.post("/api/turnos/{turno_id}/terminar")
def terminar_turno_admin(turno_id: int, dados: NotasTurno = NotasTurno(), u: dict = Depends(exigir_admin)):
    notas = dados.notas or f"Turno terminado pela administração ({u['nome']})."
    return _fechar_turno(turno_id, notas, u)


@app.get("/api/turnos")
def listar_turnos(limite: int = Query(default=60, ge=1, le=500), u: dict = Depends(utilizador_ativo)):
    restricao, params = ("WHERE t.utilizador_id = ?", [u["id"]]) if u["perfil"] != "admin" else ("", [])
    with db.ligacao() as conn:
        linhas = conn.execute(
            "SELECT t.*, u.nome AS vigilante, COALESCE(NULLIF(u.numero_vigilante, ''), u.numero) AS numero, "
            "(SELECT COUNT(*) FROM registos r WHERE r.turno_id = t.id) AS registos "
            f"FROM turnos t JOIN utilizadores u ON u.id = t.utilizador_id {restricao} "
            "ORDER BY t.inicio DESC LIMIT ?", params + [limite]).fetchall()
    return [dict(r) for r in linhas]


# -------------------------------------------------------------- utilizadores

@app.get("/api/utilizadores", dependencies=[Depends(exigir_admin)])
def listar_utilizadores():
    with db.ligacao() as conn:
        linhas = conn.execute(
            "SELECT u.id, u.numero, u.numero_vigilante, u.nome, u.perfil, u.ativo, u.mudar_password, u.ultimo_login, u.criado_em, "
            "(SELECT t.inicio FROM turnos t WHERE t.utilizador_id = u.id AND t.fim IS NULL LIMIT 1) AS turno_aberto "
            "FROM utilizadores u WHERE u.apagado = 0 ORDER BY u.ativo DESC, u.perfil, u.numero").fetchall()
    return [dict(r) for r in linhas]


@app.post("/api/utilizadores", status_code=201, dependencies=[Depends(exigir_admin)])
def criar_utilizador(dados: UtilizadorIn):
    if not dados.password or len(dados.password) < 6:
        raise HTTPException(status_code=422, detail="Defina uma palavra-passe inicial com pelo menos 6 caracteres.")
    with db.ligacao() as conn:
        if conn.execute("SELECT 1 FROM utilizadores WHERE numero = ? COLLATE NOCASE", (dados.numero,)).fetchone():
            raise HTTPException(status_code=409, detail=f"O utilizador «{dados.numero}» já existe.")
        _verificar_identificadores(conn, dados)
        cur = conn.execute(
            "INSERT INTO utilizadores (numero, numero_vigilante, nome, perfil, password_hash, mudar_password, ativo) VALUES (?,?,?,?,?,1,?)",
            (dados.numero, dados.numero_vigilante, dados.nome, dados.perfil, db.hash_password(dados.password), 1 if dados.ativo else 0))
    return {"ok": True, "id": cur.lastrowid}


def _verificar_identificadores(conn, dados: UtilizadorIn, uid: int = 0) -> None:
    """O utilizador e o n.º de vigilante servem ambos para entrar: não podem repetir-se entre contas."""
    for valor, rotulo in ((dados.numero, "utilizador"), (dados.numero_vigilante, "número de vigilante")):
        if valor and conn.execute("SELECT 1 FROM utilizadores WHERE id <> ? AND apagado = 0 AND (numero = ?2 COLLATE NOCASE "
                                  "OR numero_vigilante = ?2 COLLATE NOCASE)", (uid, valor)).fetchone():
            raise HTTPException(status_code=409, detail=f"O {rotulo} «{valor}» já está a ser usado por outra conta.")


def _admins_ativos(conn, excluir: int) -> int:
    return conn.execute("SELECT COUNT(*) FROM utilizadores WHERE perfil='admin' AND ativo=1 AND id <> ?",
                        (excluir,)).fetchone()[0]


@app.put("/api/utilizadores/{uid}")
def editar_utilizador(uid: int, dados: UtilizadorIn, admin: dict = Depends(exigir_admin)):
    with db.ligacao() as conn:
        atual = conn.execute("SELECT * FROM utilizadores WHERE id = ?", (uid,)).fetchone()
        if not atual:
            raise HTTPException(status_code=404, detail="Utilizador não encontrado.")
        if conn.execute("SELECT 1 FROM utilizadores WHERE numero = ? COLLATE NOCASE AND id <> ?",
                        (dados.numero, uid)).fetchone():
            raise HTTPException(status_code=409, detail=f"O utilizador «{dados.numero}» já existe.")
        _verificar_identificadores(conn, dados, uid)
        perde_admin = atual["perfil"] == "admin" and (dados.perfil != "admin" or not dados.ativo)
        if perde_admin and _admins_ativos(conn, uid) == 0:
            raise HTTPException(status_code=409, detail="Tem de existir pelo menos uma conta de administração ativa.")
        conn.execute("UPDATE utilizadores SET numero=?, numero_vigilante=?, nome=?, perfil=?, ativo=? WHERE id=?",
                     (dados.numero, dados.numero_vigilante, dados.nome, dados.perfil, 1 if dados.ativo else 0, uid))
        if dados.perfil == "admin":  # a administração não faz turnos
            conn.execute("UPDATE turnos SET fim = ?, fechado_por = ?, notas_fim = COALESCE(notas_fim, "
                         "'Fechado: a conta passou a ser de administração.') WHERE utilizador_id = ? AND fim IS NULL",
                         (db.agora(), admin["id"], uid))
        if dados.password:
            if len(dados.password) < 6:
                raise HTTPException(status_code=422, detail="A palavra-passe deve ter pelo menos 6 caracteres.")
            conn.execute("UPDATE utilizadores SET password_hash=?, mudar_password=? WHERE id=?",
                         (db.hash_password(dados.password), 0 if uid == admin["id"] else 1, uid))
        if not dados.ativo or dados.password:
            conn.execute("DELETE FROM sessoes WHERE utilizador_id = ? AND token <> ?", (uid, admin["token"]))
    return {"ok": True}


# --------------------------------------------------------------------- painel

@app.get("/api/painel")
def painel(u: dict = Depends(utilizador_ativo)):
    hoje = date.today().isoformat()
    agora = db.agora()
    # Janela da régua: desde o início do turno (ou últimas 8 h) até ao fim previsto (mín. 8 h).
    if u["turno"]:
        inicio_janela = u["turno"]["inicio"]
    else:
        inicio_janela = (datetime.now() - timedelta(hours=8)).strftime(db.FORMATO_DATA_HORA)
    with db.ligacao() as conn:
        ativos = [dict(r) for r in conn.execute(
            f"SELECT {SELECT_REGISTO} FROM registos WHERE hora_fim IS NULL ORDER BY hora_inicio DESC").fetchall()]
        entradas_hoje = conn.execute("SELECT COUNT(*) FROM registos WHERE date(hora_inicio) = ?", (hoje,)).fetchone()[0]
        saidas_hoje = conn.execute("SELECT COUNT(*) FROM registos WHERE date(hora_fim) = ?", (hoje,)).fetchone()[0]
        eventos = [dict(r) for r in conn.execute(
            "SELECT id, tipo, nome, hora_inicio AS hora, 'abre' AS acao FROM registos WHERE hora_inicio >= ? "
            "UNION ALL "
            "SELECT id, tipo, nome, hora_fim AS hora, 'fecha' AS acao FROM registos WHERE hora_fim >= ? "
            "ORDER BY hora", (inicio_janela, inicio_janela)).fetchall()]
    contagem = {t: sum(1 for r in ativos if r["tipo"] == t) for t in TIPOS_LABEL}
    return {
        "contagem": contagem,
        "hoje": {"aberturas": entradas_hoje, "fechos": saidas_hoje},
        "ativos": ativos,
        "regua": {"inicio": inicio_janela, "agora": agora, "eventos": eventos, "do_turno": bool(u["turno"])},
        "hora_servidor": agora,
    }


# ------------------------------------------------------------------ registos

@app.get("/api/registos", dependencies=[Depends(utilizador_ativo)])
def listar(f: Filtros = Depends(filtros_da_query),
           limite: int = Query(default=50, ge=1, le=1000), offset: int = Query(default=0, ge=0)):
    with db.ligacao() as conn:
        total, itens = procurar(conn, f, limite, offset)
    return {"total": total, "itens": itens, "descricao": descrever_filtros(f)}


@app.get("/api/registos/{registo_id}", dependencies=[Depends(utilizador_ativo)])
def obter(registo_id: int):
    with db.ligacao() as conn:
        return _obter(conn, registo_id)


@app.post("/api/registos", status_code=201)
def criar(registo: RegistoCriar, u: dict = Depends(exigir_turno)):
    dados = registo.model_dump()
    tipo = dados.pop("tipo")
    dados["km_entrada"] = None
    with db.ligacao() as conn:
        dados = _validar_e_preparar(dados, tipo, conn)
        dados.update(hora_inicio=db.agora(), criado_por=u["id"],
                     turno_id=u["turno"]["id"] if u["turno"] else None)
        colunas = ["tipo"] + list(dados.keys())
        cursor = conn.execute(
            f"INSERT INTO registos ({','.join(colunas)}) VALUES ({','.join('?' * len(colunas))})",
            [tipo] + list(dados.values()))
        if tipo in ("viatura", "troca"):
            _atualizar_viatura(conn, dados["matricula"], dados.get("modelo"), dados.get("km_saida"))
        return _obter(conn, cursor.lastrowid)


def normalizar_telemovel(valor: str) -> str:
    """Aceita «912 345 678», «+351 912345678», «00351…»; recusa números com menos de 9 algarismos."""
    limpo = "".join(ch for ch in str(valor) if ch.isdigit() or ch == "+").strip()
    if limpo.startswith("00"):
        limpo = "+" + limpo[2:]
    algarismos = limpo.lstrip("+")
    if len(algarismos) < 9 or len(algarismos) > 15 or "+" in algarismos:
        raise HTTPException(status_code=422, detail="Telemóvel inválido: escreva pelo menos 9 algarismos (ex.: 912 345 678).")
    if limpo.startswith("+351") and len(algarismos) == 12:
        n = algarismos[3:]
        return f"+351 {n[:3]} {n[3:6]} {n[6:]}"
    if not limpo.startswith("+") and len(algarismos) == 9:
        return f"{algarismos[:3]} {algarismos[3:6]} {algarismos[6:]}"
    return limpo


@app.post("/api/registos/{registo_id}/hora")
def corrigir_hora(registo_id: int, c: CorrecaoHora, u: dict = Depends(exigir_turno)):
    """Corrige a hora de início de um registo em curso. Fica guardada a hora original e quem corrigiu."""
    from datetime import datetime, timedelta
    nova = c.hora_inicio.replace(second=0, microsecond=0, tzinfo=None)
    agora = datetime.now()
    if nova > agora + timedelta(minutes=1):
        raise HTTPException(status_code=422, detail="A hora não pode ser no futuro.")
    if nova < agora - timedelta(hours=24):
        raise HTTPException(status_code=422, detail="Só é possível corrigir até 24 horas para trás. "
                                                    "Para mais, peça à administração.")
    with db.ligacao() as conn:
        r = _obter(conn, registo_id)
        if r["tipo"] == "viatura":
            raise HTTPException(status_code=403, detail="A hora das viaturas da frota não pode ser alterada.")
        if r["hora_fim"]:
            raise HTTPException(status_code=409, detail="Este registo já está fechado. Peça a correção à administração.")
        nova_txt = nova.strftime(db.FORMATO_DATA_HORA)
        conn.execute("INSERT INTO correcoes_hora (registo_id, hora_anterior, hora_nova, utilizador_id, em) "
                     "VALUES (?, ?, ?, ?, ?)", (registo_id, r["hora_inicio"], nova_txt, u["id"], db.agora()))
        conn.execute(
            "UPDATE registos SET hora_original = COALESCE(hora_original, hora_inicio), hora_inicio = ?, "
            "hora_corrigida_por = ?, hora_corrigida_em = ?, atualizado_em = ? WHERE id = ?",
            (nova_txt, u["id"], db.agora(), db.agora(), registo_id))
        return _obter(conn, registo_id)


@app.post("/api/registos/{registo_id}/fechar")
def fechar(registo_id: int, fecho: Fecho = Fecho(), u: dict = Depends(exigir_turno)):
    """Dá baixa (saída / regresso / retorno) com a hora atual."""
    with db.ligacao() as conn:
        r = _obter(conn, registo_id)
        if r["hora_fim"]:
            raise HTTPException(status_code=409, detail=f"Este registo já foi concluído em {r['hora_fim']}.")
        km = fecho.km_entrada if r["tipo"] in ("viatura", "troca") else None
        entregue_a = fecho.entregue_a if r["tipo"] == "achado" else None
        telemovel = None
        if r["tipo"] == "troca":
            telemovel = normalizar_telemovel(fecho.telemovel) if fecho.telemovel else r.get("telemovel")
            if not telemovel:
                raise HTTPException(status_code=422, detail="Indique o telemóvel para fechar o registo da viatura pessoal.")
        if r["tipo"] == "achado" and not entregue_a:
            raise HTTPException(status_code=422, detail="Indique a quem foi entregue o objeto.")
        if km is not None and r["km_saida"] is not None and km < r["km_saida"]:
            raise HTTPException(status_code=422, detail=f"Os km de entrada ({km}) são inferiores aos de saída ({r['km_saida']}).")
        observacoes = r["observacoes"]
        if fecho.observacoes:
            observacoes = f"{observacoes} | {fecho.observacoes}" if observacoes else fecho.observacoes
        conn.execute(
            "UPDATE registos SET hora_fim = ?, km_entrada = COALESCE(?, km_entrada), observacoes = ?, "
            "entregue_a = COALESCE(?, entregue_a), telemovel = COALESCE(?, telemovel), fechado_por = ?, "
            "atualizado_em = ? WHERE id = ?",
            (db.agora(), km, observacoes, entregue_a, telemovel, u["id"], db.agora(), registo_id))
        if km is not None:
            _atualizar_viatura(conn, r["matricula"], None, km)
        return _obter(conn, registo_id)


@app.put("/api/registos/{registo_id}", dependencies=[Depends(exigir_admin)])
def editar(registo_id: int, alteracoes: RegistoEditar):
    with db.ligacao() as conn:
        atual = _obter(conn, registo_id)
        dados = alteracoes.model_dump(exclude={"hora_inicio", "hora_fim", "reabrir"})
        dados = _validar_e_preparar(dados, atual["tipo"], conn, ignorar_id=registo_id)
        inicio = _converter_dh(alteracoes.hora_inicio) or atual["hora_inicio"]
        fim = None if alteracoes.reabrir else (_converter_dh(alteracoes.hora_fim) or atual["hora_fim"])
        if fim and fim < inicio:
            raise HTTPException(status_code=422, detail="A hora de fim não pode ser anterior à hora de início.")
        dados.update(hora_inicio=inicio, hora_fim=fim, atualizado_em=db.agora())
        if alteracoes.reabrir:
            dados["fechado_por"] = None
        conn.execute(f"UPDATE registos SET {', '.join(f'{c} = ?' for c in dados)} WHERE id = ?",
                     list(dados.values()) + [registo_id])
        return _obter(conn, registo_id)


@app.delete("/api/registos/{registo_id}", dependencies=[Depends(exigir_admin)])
def apagar(registo_id: int):
    with db.ligacao() as conn:
        _obter(conn, registo_id)
        conn.execute("DELETE FROM registos WHERE id = ?", (registo_id,))
        conn.execute("DELETE FROM correcoes_hora WHERE registo_id = ?", (registo_id,))
    return {"ok": True}


@app.get("/api/sugestoes", dependencies=[Depends(utilizador_ativo)])
def sugestoes():
    campos = ["nome", "departamento", "empresa", "pessoa_visitar", "modelo", "matricula_pessoal", "destino"]
    resultado = {}
    with db.ligacao() as conn:
        for campo in campos:
            resultado[campo] = [r[0] for r in conn.execute(
                f"SELECT {campo}, COUNT(*) c FROM registos WHERE {campo} IS NOT NULL AND {campo} <> '' "
                f"GROUP BY {campo} ORDER BY c DESC LIMIT 400").fetchall()]
        for campo in ("departamento", "empresa"):   # também os da lista de funcionários
            extra = [r[0] for r in conn.execute(f"SELECT DISTINCT {campo} FROM funcionarios WHERE ativo = 1 "
                                                f"AND {campo} IS NOT NULL AND {campo} <> '' ORDER BY {campo}").fetchall()]
            resultado[campo] = list(dict.fromkeys(resultado[campo] + extra))
        resultado["funcionarios"] = [r[0] for r in conn.execute(
            "SELECT nome FROM funcionarios WHERE ativo = 1 ORDER BY nome COLLATE NOCASE").fetchall()]
        resultado["matricula"] = [r[0] for r in conn.execute(
            "SELECT matricula FROM viaturas WHERE ativa = 1 ORDER BY matricula").fetchall()]
        resultado["chave"] = [r[0] for r in conn.execute(
            "SELECT DISTINCT codigo FROM chaves WHERE ativa = 1 ORDER BY codigo").fetchall()]
    return resultado


# ---------------------------------------------------------------------- frota

@app.get("/api/viaturas", dependencies=[Depends(utilizador_ativo)])
def listar_viaturas():
    with db.ligacao() as conn:
        linhas = conn.execute(
            "SELECT v.*, (SELECT r.nome FROM registos r WHERE r.matricula = v.matricula "
            " AND r.tipo IN ('viatura','troca') AND r.hora_fim IS NULL LIMIT 1) AS fora_com "
            "FROM viaturas v ORDER BY v.ativa DESC, v.matricula").fetchall()
    return [dict(r) for r in linhas]


@app.get("/api/viaturas/{matricula}", dependencies=[Depends(utilizador_ativo)])
def obter_viatura(matricula: str):
    with db.ligacao() as conn:
        linha = conn.execute("SELECT * FROM viaturas WHERE matricula = ?",
                             (db.normalizar_matricula(matricula),)).fetchone()
    if not linha:
        raise HTTPException(status_code=404, detail="Viatura não registada na frota.")
    return dict(linha)


@app.put("/api/viaturas", dependencies=[Depends(exigir_admin)])
def guardar_viatura(v: ViaturaIn):
    matricula = db.normalizar_matricula(v.matricula)
    with db.ligacao() as conn:
        conn.execute(
            "INSERT INTO viaturas (matricula, modelo, km_atual, ativa, notas) VALUES (?,?,?,?,?) "
            "ON CONFLICT(matricula) DO UPDATE SET modelo=excluded.modelo, km_atual=excluded.km_atual, "
            "ativa=excluded.ativa, notas=excluded.notas",
            (matricula, v.modelo, v.km_atual, 1 if v.ativa else 0, v.notas))
    return {"ok": True, "matricula": matricula}


@app.delete("/api/viaturas/{matricula}", dependencies=[Depends(exigir_admin)])
def apagar_viatura(matricula: str):
    with db.ligacao() as conn:
        conn.execute("DELETE FROM viaturas WHERE matricula = ?", (db.normalizar_matricula(matricula),))
    return {"ok": True}


# --------------------------------------------------------------- funcionários

@app.get("/api/funcionarios", dependencies=[Depends(utilizador_ativo)])
def listar_funcionarios():
    with db.ligacao() as conn:
        linhas = conn.execute(
            "SELECT f.*, (SELECT r.hora_inicio FROM registos r WHERE r.tipo = 'funcionario' AND r.hora_fim IS NULL "
            " AND LOWER(r.nome) = LOWER(f.nome) LIMIT 1) AS no_interior_desde "
            "FROM funcionarios f ORDER BY f.ativo DESC, f.nome COLLATE NOCASE").fetchall()
    return [dict(r) for r in linhas]


@app.put("/api/funcionarios", dependencies=[Depends(exigir_admin)])
def guardar_funcionario(f: FuncionarioIn):
    chave = db.normalizar_texto(f.nome)
    with db.ligacao() as conn:
        if f.numero:
            outro = conn.execute("SELECT id, nome FROM funcionarios WHERE numero = ? AND id <> ?",
                                 (f.numero, f.id or 0)).fetchone()
            if outro:
                raise HTTPException(status_code=409, detail=f"O n.º {f.numero} já pertence a {outro['nome']}.")
        if not f.id:
            igual = conn.execute("SELECT id FROM funcionarios WHERE chave = ? AND IFNULL(numero, '') = IFNULL(?, '')",
                                 (chave, f.numero)).fetchone()
            if igual:
                f.id = igual["id"]
        valores = (f.numero, f.nome, chave, f.departamento, f.empresa, 1 if f.ativo else 0, f.notas)
        if f.id:
            conn.execute("UPDATE funcionarios SET numero=?, nome=?, chave=?, departamento=?, empresa=?, ativo=?, notas=? "
                         "WHERE id = ?", valores + (f.id,))
            novo_id = f.id
        else:
            novo_id = conn.execute("INSERT INTO funcionarios (numero, nome, chave, departamento, empresa, ativo, notas) "
                                   "VALUES (?,?,?,?,?,?,?)", valores).lastrowid
    return {"ok": True, "id": novo_id}


@app.delete("/api/funcionarios/{funcionario_id}", dependencies=[Depends(exigir_admin)])
def apagar_funcionario(funcionario_id: int):
    with db.ligacao() as conn:
        conn.execute("DELETE FROM funcionarios WHERE id = ?", (funcionario_id,))
    return {"ok": True}


# --------------------------------------------------------------------- chaves

# Balões do mapa 3D: todos veem, só a administração altera.

def _valores_balao(b: BalaoMapaIn) -> tuple:
    return (b.titulo, b.texto or "", b.x, b.z, b.altura, b.zona, int(b.dentro))


@app.get("/api/mapa/baloes", dependencies=[Depends(utilizador_ativo)])
def listar_baloes():
    with db.ligacao() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM mapa_baloes ORDER BY id").fetchall()]


@app.post("/api/mapa/baloes", status_code=201, dependencies=[Depends(exigir_admin)])
def criar_balao(b: BalaoMapaIn):
    with db.ligacao() as conn:
        cur = conn.execute("INSERT INTO mapa_baloes (titulo, texto, x, z, altura, zona, dentro) VALUES (?,?,?,?,?,?,?)",
                           _valores_balao(b))
    return {"ok": True, "id": cur.lastrowid}


@app.put("/api/mapa/baloes/{bid}", dependencies=[Depends(exigir_admin)])
def editar_balao(bid: int, b: BalaoMapaIn):
    with db.ligacao() as conn:
        cur = conn.execute("UPDATE mapa_baloes SET titulo=?, texto=?, x=?, z=?, altura=?, zona=?, dentro=? WHERE id=?",
                           (*_valores_balao(b), bid))
        if not cur.rowcount:
            raise HTTPException(status_code=404, detail="Balão não encontrado.")
    return {"ok": True}


@app.delete("/api/mapa/baloes/{bid}", dependencies=[Depends(exigir_admin)])
def apagar_balao(bid: int):
    with db.ligacao() as conn:
        if not conn.execute("DELETE FROM mapa_baloes WHERE id = ?", (bid,)).rowcount:
            raise HTTPException(status_code=404, detail="Balão não encontrado.")
    return {"ok": True}


ORDEM_CHAVES = ("ORDER BY e.id IS NULL, e.ordem, e.nome COLLATE NOCASE, "
                "(c.codigo GLOB '[0-9]*') DESC, CAST(c.codigo AS INTEGER), c.codigo COLLATE NOCASE")


@app.get("/api/edificios", dependencies=[Depends(utilizador_ativo)])
def listar_edificios():
    with db.ligacao() as conn:
        linhas = conn.execute(
            "SELECT e.*, (SELECT COUNT(*) FROM chaves c WHERE c.edificio_id = e.id) AS n_chaves, "
            "(SELECT COUNT(*) FROM chaves c JOIN registos r ON r.chave_id = c.id AND r.tipo = 'chave' "
            " AND r.hora_fim IS NULL WHERE c.edificio_id = e.id) AS n_entregues "
            "FROM edificios e ORDER BY e.ordem, e.nome COLLATE NOCASE").fetchall()
    return [dict(r) for r in linhas]


@app.put("/api/edificios", dependencies=[Depends(exigir_admin)])
def guardar_edificio(e: EdificioIn):
    with db.ligacao() as conn:
        outro = conn.execute("SELECT id FROM edificios WHERE nome = ? COLLATE NOCASE AND id <> ?",
                             (e.nome, e.id or 0)).fetchone()
        if outro:
            raise HTTPException(status_code=409, detail=f"Já existe um edifício chamado {e.nome}.")
        if e.id:
            antigo = conn.execute("SELECT nome FROM edificios WHERE id = ?", (e.id,)).fetchone()
            if not antigo:
                raise HTTPException(status_code=404, detail="Edifício não encontrado.")
            conn.execute("UPDATE edificios SET nome = ?, cor = ?, ordem = ?, descricao = ? WHERE id = ?",
                         (e.nome, e.cor.lower(), e.ordem, e.descricao or None, e.id))
            # chaves ainda entregues passam a mostrar o nome novo
            conn.execute("UPDATE registos SET edificio = ? WHERE tipo = 'chave' AND hora_fim IS NULL AND chave_id IN "
                         "(SELECT id FROM chaves WHERE edificio_id = ?)", (e.nome, e.id))
            return {"ok": True, "id": e.id}
        ordem = e.ordem or conn.execute("SELECT IFNULL(MAX(ordem), 0) + 1 FROM edificios").fetchone()[0]
        cur = conn.execute("INSERT INTO edificios (nome, cor, ordem, descricao) VALUES (?,?,?,?)",
                           (e.nome, e.cor.lower(), ordem, e.descricao or None))
    return {"ok": True, "id": cur.lastrowid}


@app.delete("/api/edificios/{eid}", dependencies=[Depends(exigir_admin)])
def apagar_edificio(eid: int, com_chaves: bool = False):
    with db.ligacao() as conn:
        n = conn.execute("SELECT COUNT(*) FROM chaves WHERE edificio_id = ?", (eid,)).fetchone()[0]
        if n and not com_chaves:
            raise HTTPException(status_code=409, detail=f"Este edifício tem {n} chave(s).")
        if conn.execute("SELECT 1 FROM chaves c JOIN registos r ON r.chave_id = c.id AND r.tipo='chave' AND r.hora_fim IS NULL "
                        "WHERE c.edificio_id = ?", (eid,)).fetchone():
            raise HTTPException(status_code=409, detail="Há chaves deste edifício entregues. Registe as devoluções primeiro.")
        conn.execute("DELETE FROM chaves WHERE edificio_id = ?", (eid,))
        conn.execute("DELETE FROM edificios WHERE id = ?", (eid,))
    return {"ok": True}


@app.get("/api/chaves", dependencies=[Depends(utilizador_ativo)])
def quadro_de_chaves():
    """Todas as chaves do quadro, com o edifício e quem as tem neste momento."""
    with db.ligacao() as conn:
        linhas = conn.execute(
            "SELECT c.*, e.nome AS edificio, e.cor AS cor, e.descricao AS edificio_descricao, r.id AS registo_id, r.nome AS entregue_a, "
            "r.empresa AS entidade, r.hora_inicio AS desde, "
            "(SELECT u.nome FROM utilizadores u WHERE u.id = r.criado_por) AS entregue_por "
            "FROM chaves c LEFT JOIN edificios e ON e.id = c.edificio_id "
            "LEFT JOIN registos r ON r.tipo = 'chave' AND r.hora_fim IS NULL AND r.chave_id = c.id "
            + ORDEM_CHAVES).fetchall()
    return [dict(r) for r in linhas]


@app.get("/api/chaves/procurar", dependencies=[Depends(utilizador_ativo)])
def procurar_chave(codigo: str, edificio_id: Optional[int] = None):
    with db.ligacao() as conn:
        linha = conn.execute("SELECT * FROM chaves WHERE IFNULL(edificio_id, 0) = ? AND codigo = ? COLLATE NOCASE",
                             (edificio_id or 0, codigo.strip().upper())).fetchone()
    if not linha:
        raise HTTPException(status_code=404, detail="Chave não registada no quadro.")
    return dict(linha)


@app.put("/api/chaves", dependencies=[Depends(exigir_admin)])
def guardar_chave(c: ChaveIn):
    codigo = c.codigo.strip().upper()
    with db.ligacao() as conn:
        if c.edificio_id and not conn.execute("SELECT 1 FROM edificios WHERE id = ?", (c.edificio_id,)).fetchone():
            raise HTTPException(status_code=422, detail="O edifício escolhido não existe.")
        outra = conn.execute("SELECT id FROM chaves WHERE IFNULL(edificio_id, 0) = ? AND codigo = ? COLLATE NOCASE AND id <> ?",
                             (c.edificio_id or 0, codigo, c.id or 0)).fetchone()
        if outra:
            raise HTTPException(status_code=409, detail=f"A chave {codigo} já existe neste edifício.")
        if c.id:
            conn.execute("UPDATE chaves SET edificio_id=?, codigo=?, sala=?, descricao=?, ativa=? WHERE id=?",
                         (c.edificio_id, codigo, c.sala, c.descricao, 1 if c.ativa else 0, c.id))
            return {"ok": True, "id": c.id}
        cur = conn.execute("INSERT INTO chaves (edificio_id, codigo, sala, descricao, ativa) VALUES (?,?,?,?,?)",
                           (c.edificio_id, codigo, c.sala, c.descricao, 1 if c.ativa else 0))
    return {"ok": True, "id": cur.lastrowid}


@app.post("/api/chaves/sequencia", dependencies=[Depends(exigir_admin)])
def criar_sequencia(s: SequenciaChaves):
    """Cria de uma vez as chaves numeradas de 'de' a 'ate' num edifício (salta as que já existem)."""
    if s.ate < s.de or s.ate - s.de > 999:
        raise HTTPException(status_code=422, detail="Intervalo inválido (máximo 1000 chaves de cada vez).")
    prefixo = (s.prefixo or "").strip().upper()
    criadas = 0
    with db.ligacao() as conn:
        if s.edificio_id and not conn.execute("SELECT 1 FROM edificios WHERE id = ?", (s.edificio_id,)).fetchone():
            raise HTTPException(status_code=422, detail="O edifício escolhido não existe.")
        for n in range(s.de, s.ate + 1):
            codigo = f"{prefixo}{n}"
            if not conn.execute("SELECT 1 FROM chaves WHERE IFNULL(edificio_id,0) = ? AND codigo = ? COLLATE NOCASE",
                                (s.edificio_id or 0, codigo)).fetchone():
                conn.execute("INSERT INTO chaves (edificio_id, codigo, sala) VALUES (?,?,?)", (s.edificio_id, codigo, s.sala))
                criadas += 1
    return {"ok": True, "criadas": criadas, "existentes": s.ate - s.de + 1 - criadas}


@app.delete("/api/chaves/{chave_id}", dependencies=[Depends(exigir_admin)])
def apagar_chave(chave_id: int):
    with db.ligacao() as conn:
        if conn.execute("SELECT 1 FROM registos WHERE tipo='chave' AND hora_fim IS NULL AND chave_id = ?", (chave_id,)).fetchone():
            raise HTTPException(status_code=409, detail="Esta chave está entregue. Registe a devolução antes de a remover.")
        conn.execute("DELETE FROM chaves WHERE id = ?", (chave_id,))
    return {"ok": True}


# ------------------------------------------------------------ importação CSV

class PedidoImportacao(BaseModel):
    conteudo: str = Field(max_length=3_000_000)
    atualizar: bool = True
    simular: bool = True
    edificio_id: Optional[int] = None   # chaves: edifício para as linhas sem coluna "Edifício"


@app.post("/api/importar/{tipo}", dependencies=[Depends(exigir_admin)])
def importar_csv(tipo: str, pedido: PedidoImportacao):
    if tipo not in ("viaturas", "chaves", "funcionarios"):
        raise HTTPException(status_code=404, detail="Importação desconhecida.")
    try:
        return importacao.importar(tipo, pedido.conteudo, pedido.atualizar, pedido.simular, pedido.edificio_id)
    except ValueError as erro:
        raise HTTPException(status_code=422, detail=str(erro))


# ----------------------------------------------------------------- exportação

def _nome_ficheiro(extensao: str) -> str:
    return f"portaria_{datetime.now().strftime('%Y%m%d_%H%M')}.{extensao}"


def _titulo(f: Filtros) -> str:
    if f.turno_id:
        return f"Relatório do turno n.º {f.turno_id}"
    if f.data_inicio and f.data_fim and f.data_inicio == f.data_fim == date.today().isoformat():
        return "Relatório de portaria de hoje"
    return "Relatório de portaria"


@app.get("/api/exportar/csv", dependencies=[Depends(exigir_admin)])
def exportar_csv(f: Filtros = Depends(filtros_da_query)):
    with db.ligacao() as conn:
        _, itens = procurar(conn, f)
    return Response(content=gerar_csv(itens), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{_nome_ficheiro("csv")}"'})


@app.get("/api/exportar/pdf", dependencies=[Depends(exigir_admin)])
def exportar_pdf(f: Filtros = Depends(filtros_da_query)):
    cfg = db.obter_definicoes()
    with db.ligacao() as conn:
        _, itens = procurar(conn, f)
    pdf = gerar_pdf(itens, _titulo(f), descrever_filtros(f), cfg.get("empresa_nome") or "")
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{_nome_ficheiro("pdf")}"'})


@app.get("/api/resumo", dependencies=[Depends(utilizador_ativo)])
def resumo(f: Filtros = Depends(filtros_da_query)):
    with db.ligacao() as conn:
        total, itens = procurar(conn, f)
    return {"titulo": _titulo(f), "descricao": descrever_filtros(f), "total": total,
            "em_curso": sum(1 for r in itens if not r["hora_fim"]), "linhas": [linha_resumo(r) for r in itens]}


# ---------------------------------------------------------------------- e-mail

def _registar_envio(utilizador_id, descricao, destinatarios, n, sucesso, erro=None):
    with db.ligacao() as conn:
        conn.execute("INSERT INTO envios_log (quando, utilizador_id, descricao, destinatarios, registos, sucesso, erro) "
                     "VALUES (?,?,?,?,?,?,?)",
                     (db.agora(), utilizador_id, descricao, ", ".join(destinatarios), n, 1 if sucesso else 0, erro))


def _executar_envio(f: Filtros, destinatarios: list[str], assunto: Optional[str], mensagem: Optional[str],
                    incluir_tabela: bool, anexo_csv: bool, anexo_pdf: bool, quem: dict, descricao: str) -> dict:
    if not (incluir_tabela or anexo_csv or anexo_pdf):
        raise HTTPException(status_code=422, detail="Escolha pelo menos: tabela no corpo, CSV ou PDF.")
    cfg = db.obter_definicoes()
    with db.ligacao() as conn:
        _, itens = procurar(conn, f)
    empresa = cfg.get("empresa_nome") or ""
    titulo, desc_filtros = _titulo(f), descrever_filtros(f)
    assunto = assunto or f"{titulo} — {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    if quem:
        mensagem = (mensagem + "\n\n" if mensagem else "") + f"Enviado por {quem['nome']} (n.º {quem['numero']})."
    corpo_html = gerar_html_email(itens, titulo, desc_filtros, empresa, mensagem, incluir_tabela)
    corpo_texto = (f"{titulo}\n{empresa}\nFiltros: {desc_filtros}\nTotal: {len(itens)} registo(s).\n\n"
                   + (mensagem or "") + "\n\nVeja a versão HTML deste e-mail ou os anexos.")
    anexos = []
    if anexo_csv:
        anexos.append((_nome_ficheiro("csv"), gerar_csv(itens), "text/csv"))
    if anexo_pdf:
        anexos.append((_nome_ficheiro("pdf"), gerar_pdf(itens, titulo, desc_filtros, empresa), "application/pdf"))
    try:
        enviar(cfg, destinatarios, assunto, corpo_html, corpo_texto, anexos)
    except ErroEmail as erro:
        _registar_envio(quem and quem["id"], descricao, destinatarios, len(itens), False, str(erro))
        raise HTTPException(status_code=502, detail=str(erro))
    _registar_envio(quem and quem["id"], descricao, destinatarios, len(itens), True)
    return {"ok": True, "enviados_para": destinatarios, "registos": len(itens)}


def _datas_periodo(periodo: str) -> tuple[Optional[str], Optional[str]]:
    hoje = date.today()
    if periodo == "hoje":
        return hoje.isoformat(), hoje.isoformat()
    if periodo == "ontem":
        d = hoje - timedelta(days=1)
        return d.isoformat(), d.isoformat()
    if periodo == "7dias":
        return (hoje - timedelta(days=6)).isoformat(), hoje.isoformat()
    if periodo == "mes":
        return hoje.replace(day=1).isoformat(), hoje.isoformat()
    if periodo == "mes_anterior":
        fim = hoje.replace(day=1) - timedelta(days=1)
        return fim.replace(day=1).isoformat(), fim.isoformat()
    return None, None


def _enviar_modelo(m: dict, turno: Optional[dict], quem: dict) -> dict:
    tipos = [t for t in (m["tipos"] or "").split(",") if t]
    f = Filtros(tipos=tipos, estado=m["estado"], sala=m["sala"])
    if m["periodo"] == "turno" and turno:
        f.turno_id = turno["id"]
        # inclui também o que ficou em curso / foi fechado durante o turno
    else:
        f.data_inicio, f.data_fim = _datas_periodo("hoje" if m["periodo"] == "turno" else m["periodo"])
    try:
        destinos = separar_destinatarios(m["destinatarios"])
    except ErroEmail as erro:
        raise HTTPException(status_code=422, detail=str(erro))
    return _executar_envio(f, destinos, m["assunto"], None, bool(m["incluir_tabela"]), bool(m["anexo_csv"]),
                           bool(m["anexo_pdf"]), quem, f"Modelo: {m['nome']}")


@app.get("/api/modelos", dependencies=[Depends(exigir_admin)])
def listar_modelos():
    with db.ligacao() as conn:
        linhas = conn.execute("SELECT * FROM modelos_envio ORDER BY ativo DESC, nome").fetchall()
    return [dict(r) for r in linhas]


def _modelo_para_bd(m: ModeloEnvioIn) -> tuple:
    try:
        destinos = ", ".join(separar_destinatarios(m.destinatarios))
    except ErroEmail as erro:
        raise HTTPException(status_code=422, detail=str(erro))
    if not (m.incluir_tabela or m.anexo_csv or m.anexo_pdf):
        raise HTTPException(status_code=422, detail="Escolha pelo menos: tabela no corpo, CSV ou PDF.")
    return (m.nome, ",".join(m.tipos), m.estado, m.periodo, m.sala, destinos, m.assunto, int(m.incluir_tabela),
            int(m.anexo_csv), int(m.anexo_pdf), int(m.ao_fechar_turno), int(m.disponivel_vigilantes), int(m.ativo))


CAMPOS_MODELO = ("nome, tipos, estado, periodo, sala, destinatarios, assunto, incluir_tabela, anexo_csv, "
                 "anexo_pdf, ao_fechar_turno, disponivel_vigilantes, ativo")


@app.post("/api/modelos", status_code=201, dependencies=[Depends(exigir_admin)])
def criar_modelo(m: ModeloEnvioIn):
    with db.ligacao() as conn:
        cur = conn.execute(f"INSERT INTO modelos_envio ({CAMPOS_MODELO}) VALUES ({','.join('?' * 13)})", _modelo_para_bd(m))
    return {"ok": True, "id": cur.lastrowid}


@app.put("/api/modelos/{mid}", dependencies=[Depends(exigir_admin)])
def editar_modelo(mid: int, m: ModeloEnvioIn):
    with db.ligacao() as conn:
        sets = ", ".join(f"{c.strip()} = ?" for c in CAMPOS_MODELO.split(","))
        cur = conn.execute(f"UPDATE modelos_envio SET {sets} WHERE id = ?", _modelo_para_bd(m) + (mid,))
        if not cur.rowcount:
            raise HTTPException(status_code=404, detail="Envio não encontrado.")
    return {"ok": True}


@app.delete("/api/modelos/{mid}", dependencies=[Depends(exigir_admin)])
def apagar_modelo(mid: int):
    with db.ligacao() as conn:
        conn.execute("DELETE FROM modelos_envio WHERE id = ?", (mid,))
    return {"ok": True}


@app.post("/api/modelos/{mid}/enviar")
def enviar_modelo(mid: int, u: dict = Depends(exigir_admin)):
    with db.ligacao() as conn:
        m = conn.execute("SELECT * FROM modelos_envio WHERE id = ? AND ativo = 1", (mid,)).fetchone()
    if not m:
        raise HTTPException(status_code=404, detail="Este envio não está disponível.")
    return _enviar_modelo(dict(m), u["turno"], u)


@app.post("/api/email/enviar")
def enviar_email(pedido: PedidoEmail, u: dict = Depends(exigir_admin)):
    cfg = db.obter_definicoes()
    try:
        destinatarios = separar_destinatarios(pedido.destinatarios or cfg.get("email_destinatarios") or "")
    except ErroEmail as erro:
        raise HTTPException(status_code=422, detail=str(erro))
    if not destinatarios:
        raise HTTPException(status_code=422, detail="Indique pelo menos um destinatário.")
    return _executar_envio(pedido.filtros, destinatarios, pedido.assunto, pedido.mensagem, pedido.incluir_tabela,
                           pedido.anexo_csv, pedido.anexo_pdf, u, "Envio personalizado")


@app.get("/api/envios", dependencies=[Depends(exigir_admin)])
def historico_envios(limite: int = Query(default=50, ge=1, le=500)):
    with db.ligacao() as conn:
        linhas = conn.execute(
            "SELECT e.*, u.nome AS utilizador FROM envios_log e LEFT JOIN utilizadores u ON u.id = e.utilizador_id "
            "ORDER BY e.id DESC LIMIT ?", (limite,)).fetchall()
    return [dict(r) for r in linhas]


# ------------------------------------------------------------------ definições

MASCARA = "********"


@app.get("/api/definicoes", dependencies=[Depends(exigir_admin)])
def ler_definicoes():
    cfg = db.obter_definicoes()
    cfg["smtp_password"] = MASCARA if cfg.get("smtp_password") else ""
    cfg["smtp_verificar_cert"] = str(cfg.get("smtp_verificar_cert", "1")) not in ("0", "false")
    return cfg


@app.put("/api/definicoes", dependencies=[Depends(exigir_admin)])
def gravar_definicoes(d: Definicoes):
    novos = d.model_dump(exclude_none=True)
    if novos.get("smtp_password") == MASCARA:
        novos.pop("smtp_password")
    if "smtp_verificar_cert" in novos:
        novos["smtp_verificar_cert"] = "1" if novos["smtp_verificar_cert"] else "0"
    if novos.get("email_destinatarios"):
        try:
            novos["email_destinatarios"] = ", ".join(separar_destinatarios(novos["email_destinatarios"]))
        except ErroEmail as erro:
            raise HTTPException(status_code=422, detail=str(erro))
    db.guardar_definicoes(novos)
    return {"ok": True}


@app.post("/api/email/teste")
def email_teste(destinatario: Optional[str] = None, u: dict = Depends(exigir_admin)):
    cfg = db.obter_definicoes()
    try:
        destinos = separar_destinatarios(destinatario or cfg.get("smtp_remetente") or "")
        enviar(cfg, destinos, "Teste de e-mail da Portaria",
               "<p>O envio de e-mail da <b>Portaria</b> está a funcionar.</p>",
               "O envio de e-mail da Portaria está a funcionar.")
    except ErroEmail as erro:
        _registar_envio(u["id"], "Teste", [destinatario or ""], 0, False, str(erro))
        raise HTTPException(status_code=502, detail=str(erro))
    _registar_envio(u["id"], "Teste", destinos, 0, True)
    return {"ok": True, "enviados_para": destinos}


# ---------------------------------------------------------------- impressoras

LARGURA_TALAO = {"talao80": 48, "talao58": 32}


@app.get("/api/impressoras")
def listar_impressoras(u: dict = Depends(utilizador_ativo)):
    campos = "*" if u["perfil"] == "admin" else "id, nome, tipo, predefinida"
    with db.ligacao() as conn:
        filtro = "" if u["perfil"] == "admin" else "WHERE ativa = 1"
        linhas = conn.execute(f"SELECT {campos} FROM impressoras {filtro} ORDER BY tipo, nome COLLATE NOCASE").fetchall()
    return [dict(r) for r in linhas]


@app.put("/api/impressoras", dependencies=[Depends(exigir_admin)])
def guardar_impressora(i: ImpressoraIn):
    porta = i.porta or (9100 if i.ligacao == "raw" or i.tipo != "a4" else 631)
    if i.tipo != "a4" and i.ligacao != "raw":
        raise HTTPException(status_code=422, detail="As impressoras de talões usam a ligação RAW (porta 9100).")
    caminho = (i.caminho or "/ipp/print").strip()
    if not caminho.startswith("/"):
        caminho = "/" + caminho
    valores = (i.nome.strip(), i.tipo, i.ligacao, i.host.strip(), porta, caminho, int(i.predefinida), int(i.ativa))
    with db.ligacao() as conn:
        if i.predefinida:   # só uma predefinida por tipo de papel (A4 ou talão)
            grupo = ("a4",) if i.tipo == "a4" else ("talao80", "talao58")
            conn.execute(f"UPDATE impressoras SET predefinida = 0 WHERE tipo IN ({','.join('?' * len(grupo))}) AND id <> ?",
                         (*grupo, i.id or 0))
        if i.id:
            conn.execute("UPDATE impressoras SET nome=?, tipo=?, ligacao=?, host=?, porta=?, caminho=?, predefinida=?, ativa=? "
                         "WHERE id=?", valores + (i.id,))
            return {"ok": True, "id": i.id}
        cur = conn.execute("INSERT INTO impressoras (nome, tipo, ligacao, host, porta, caminho, predefinida, ativa) "
                           "VALUES (?,?,?,?,?,?,?,?)", valores)
    return {"ok": True, "id": cur.lastrowid}


@app.delete("/api/impressoras/{iid}", dependencies=[Depends(exigir_admin)])
def apagar_impressora(iid: int):
    with db.ligacao() as conn:
        conn.execute("DELETE FROM impressoras WHERE id = ?", (iid,))
    return {"ok": True}


def _impressora(conn, iid: int) -> dict:
    imp = conn.execute("SELECT * FROM impressoras WHERE id = ? AND ativa = 1", (iid,)).fetchone()
    if not imp:
        raise HTTPException(status_code=404, detail="Impressora não encontrada ou desativada.")
    return dict(imp)


@app.post("/api/impressoras/{iid}/testar", dependencies=[Depends(exigir_admin)])
def testar_impressora(iid: int):
    cfg = db.obter_definicoes()
    empresa = cfg.get("empresa_nome") or ""
    with db.ligacao() as conn:
        imp = _impressora(conn, iid)
    info = {}
    try:
        if imp["tipo"] == "a4" and imp["ligacao"] != "raw":
            a = impressao.atributos_ipp(imp["host"], imp["porta"], imp["caminho"], imp["ligacao"] == "ipps", 8)
            formatos = [f.lower() for f in a.get("document-format-supported", [])]
            info = {"modelo": (a.get("printer-make-and-model") or [None])[0], "aceita_pdf": "application/pdf" in formatos}
            if formatos and "application/pdf" not in formatos:
                raise impressao.ErroImpressao("Esta impressora não aceita PDF por IPP. Experimente a ligação RAW (porta 9100).")
        pdf = gerar_pdf([], "Página de teste da impressora", f"Impressora: {imp['nome']} ({imp['host']})", empresa) \
            if imp["tipo"] == "a4" else None
        talao = impressao.talao_teste(imp["nome"], empresa, LARGURA_TALAO.get(imp["tipo"], 48)) if imp["tipo"] != "a4" else None
        impressao.imprimir(imp, pdf, talao, "Teste Portaria")
    except impressao.ErroImpressao as erro:
        raise HTTPException(status_code=502, detail=str(erro))
    return {"ok": True, **info}


@app.post("/api/impressoras/procurar", dependencies=[Depends(exigir_admin)])
async def procurar_impressoras(rede: Optional[str] = None):
    try:
        r = await impressao.procurar(rede)
    except impressao.ErroImpressao as erro:
        raise HTTPException(status_code=422, detail=str(erro))
    with db.ligacao() as conn:
        existentes = {row[0] for row in conn.execute("SELECT host FROM impressoras")}
    for p in r["impressoras"]:
        p["ja_adicionada"] = p["host"] in existentes
    return r


@app.post("/api/imprimir")
def imprimir_na_rede(pedido: PedidoImpressao, u: dict = Depends(utilizador_ativo)):
    """Gera o documento no servidor e envia-o diretamente para a impressora escolhida."""
    cfg = db.obter_definicoes()
    empresa = cfg.get("empresa_nome") or ""
    with db.ligacao() as conn:
        imp = _impressora(conn, pedido.impressora_id)
        largura = LARGURA_TALAO.get(imp["tipo"], 48)
        if pedido.registo_id:
            r = _obter(conn, pedido.registo_id)
            titulo, descricao, itens = f"Registo n.º {r['id']}", TIPOS_LABEL.get(r["tipo"], ""), [r]
            talao = impressao.talao_registo(r, empresa, largura)
        else:
            f = pedido.filtros or Filtros()
            _, itens = procurar(conn, f)
            titulo, descricao = _titulo(f), descrever_filtros(f)
            linhas = [linha_resumo(x) for x in itens]
            talao = impressao.talao_lista(titulo, descricao, linhas, len(itens),
                                          sum(1 for x in itens if not x["hora_fim"]), empresa, largura)
    pdf = gerar_pdf(itens, titulo, descricao, empresa) if imp["tipo"] == "a4" else None
    try:
        impressao.imprimir(imp, pdf, talao, f"Portaria - {titulo}")
    except impressao.ErroImpressao as erro:
        raise HTTPException(status_code=502, detail=str(erro))
    return {"ok": True, "impressora": imp["nome"], "registos": len(itens)}


# ---------------------------------------------------------- e-mail recebido

def _email_resumo_sql(uid: int) -> str:
    return ("SELECT e.id, e.de_nome, e.de_email, e.assunto, e.data_envio, e.recebido_em, e.n_anexos, e.arquivado, "
            "substr(replace(replace(e.texto, char(10), ' '), char(13), ' '), 1, 160) AS previa, "
            f"EXISTS(SELECT 1 FROM emails_lidos l WHERE l.email_id = e.id AND l.utilizador_id = {int(uid)}) AS lido, "
            "(SELECT COUNT(*) FROM emails_lidos l WHERE l.email_id = e.id) AS n_leitores FROM emails e ")


@app.get("/api/emails/estado")
def estado_emails(u: dict = Depends(utilizador_ativo)):
    """Consultado a cada poucos segundos por todos os postos: alimenta o aviso luminoso."""
    c = correio.cfg_imap()
    with db.ligacao() as conn:
        nao_lidos = conn.execute(
            "SELECT COUNT(*) FROM emails e WHERE e.arquivado = 0 AND NOT EXISTS "
            "(SELECT 1 FROM emails_lidos l WHERE l.email_id = e.id AND l.utilizador_id = ?)", (u["id"],)).fetchone()[0]
        ultimo = conn.execute(
            "SELECT e.id, e.de_nome, e.de_email, e.assunto, e.recebido_em FROM emails e WHERE e.arquivado = 0 AND NOT EXISTS "
            "(SELECT 1 FROM emails_lidos l WHERE l.email_id = e.id AND l.utilizador_id = ?) ORDER BY e.id DESC LIMIT 1",
            (u["id"],)).fetchone()
    return {"ativo": c["ativo"], "nao_lidos": nao_lidos, "ultimo": dict(ultimo) if ultimo else None,
            "ultima_verificacao": correio.estado["ultima_verificacao"], "erro": correio.estado["erro"],
            "intervalo": c["intervalo"], "endereco": c["user"]}


@app.get("/api/emails")
def listar_emails(arquivo: bool = False, q: Optional[str] = None, so_nao_lidos: bool = False,
                  limite: int = Query(default=100, ge=1, le=500), u: dict = Depends(utilizador_ativo)):
    clausulas, params = ["e.arquivado = ?"], [1 if arquivo else 0]
    if q:
        for palavra in db.normalizar_texto(q).split():
            clausulas.append("(norm(e.assunto) LIKE ? OR norm(e.de_nome) LIKE ? OR norm(e.de_email) LIKE ? OR norm(e.texto) LIKE ?)")
            params += [f"%{palavra}%"] * 4
    if so_nao_lidos:
        clausulas.append("NOT EXISTS (SELECT 1 FROM emails_lidos l WHERE l.email_id = e.id AND l.utilizador_id = ?)")
        params.append(u["id"])
    with db.ligacao() as conn:
        linhas = conn.execute(_email_resumo_sql(u["id"]) + "WHERE " + " AND ".join(clausulas) +
                              " ORDER BY e.data_envio DESC, e.id DESC LIMIT ?", params + [limite]).fetchall()
    return [dict(r) for r in linhas]


@app.get("/api/emails/{email_id}")
def abrir_email(email_id: int, u: dict = Depends(utilizador_ativo)):
    """Devolve o e-mail completo e marca-o como lido por este utilizador."""
    with db.ligacao() as conn:
        e = conn.execute("SELECT e.*, (SELECT nome FROM utilizadores WHERE id = e.arquivado_por) AS arquivado_por_nome "
                         "FROM emails e WHERE e.id = ?", (email_id,)).fetchone()
        if not e:
            raise HTTPException(status_code=404, detail="E-mail não encontrado.")
        conn.execute("INSERT OR IGNORE INTO emails_lidos (email_id, utilizador_id, lido_em) VALUES (?,?,?)",
                     (email_id, u["id"], db.agora()))
        leitores = conn.execute("SELECT u.nome, l.lido_em FROM emails_lidos l JOIN utilizadores u ON u.id = l.utilizador_id "
                                "WHERE l.email_id = ? ORDER BY l.lido_em", (email_id,)).fetchall()
        anexos = conn.execute("SELECT id, nome, tipo, tamanho, caminho IS NOT NULL AS disponivel FROM emails_anexos "
                              "WHERE email_id = ?", (email_id,)).fetchall()
    r = dict(e)
    r["leitores"] = [dict(x) for x in leitores]
    r["anexos"] = [dict(x) for x in anexos]
    return r


@app.post("/api/emails/{email_id}/arquivar")
def arquivar_email(email_id: int, arquivar: bool = True, u: dict = Depends(utilizador_ativo)):
    with db.ligacao() as conn:
        cur = conn.execute("UPDATE emails SET arquivado = ?, arquivado_por = ?, arquivado_em = ? WHERE id = ?",
                           (1 if arquivar else 0, u["id"] if arquivar else None, db.agora() if arquivar else None, email_id))
        if not cur.rowcount:
            raise HTTPException(status_code=404, detail="E-mail não encontrado.")
    return {"ok": True}


@app.post("/api/emails/marcar-lidos")
def marcar_todos_lidos(u: dict = Depends(utilizador_ativo)):
    with db.ligacao() as conn:
        conn.execute("INSERT OR IGNORE INTO emails_lidos (email_id, utilizador_id, lido_em) "
                     "SELECT id, ?, ? FROM emails WHERE arquivado = 0", (u["id"], db.agora()))
    return {"ok": True}


@app.delete("/api/emails/{email_id}", dependencies=[Depends(exigir_admin)])
def apagar_email(email_id: int):
    with db.ligacao() as conn:
        caminhos = [r[0] for r in conn.execute("SELECT caminho FROM emails_anexos WHERE email_id = ? AND caminho IS NOT NULL", (email_id,))]
        conn.execute("DELETE FROM emails WHERE id = ?", (email_id,))
    for c in caminhos:
        try:
            correio.caminho_anexo(c).unlink(missing_ok=True)
        except Exception:
            pass
    return {"ok": True}


def _e_pdf(caminho, nome: str, tipo: str | None) -> bool:
    if (tipo or "").lower() == "application/pdf" or nome.lower().endswith(".pdf"):
        try:
            with open(caminho, "rb") as f:
                return f.read(5) == b"%PDF-"
        except OSError:
            return False
    return False


@app.get("/api/emails/anexos/{anexo_id}", dependencies=[Depends(utilizador_ativo)])
def descarregar_anexo(anexo_id: int, ver: bool = False):
    with db.ligacao() as conn:
        a = conn.execute("SELECT * FROM emails_anexos WHERE id = ?", (anexo_id,)).fetchone()
    if not a or not a["caminho"]:
        raise HTTPException(status_code=404, detail="Anexo não disponível (demasiado grande ou removido).")
    caminho = correio.caminho_anexo(a["caminho"])
    if not caminho.exists():
        raise HTTPException(status_code=404, detail="O ficheiro do anexo já não existe.")
    if ver:  # abrir dentro da aplicação: só PDF verdadeiros
        if not _e_pdf(caminho, a["nome"], a["tipo"]):
            raise HTTPException(status_code=415, detail="Só os anexos em PDF podem ser abertos na aplicação.")
        return FileResponse(caminho, media_type="application/pdf", filename=a["nome"], content_disposition_type="inline",
                            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})
    tipo = a["tipo"] or mimetypes.guess_type(a["nome"])[0] or "application/octet-stream"
    return FileResponse(caminho, media_type=tipo, filename=a["nome"])


@app.post("/api/emails/verificar", dependencies=[Depends(utilizador_ativo)])
async def verificar_emails():
    if not correio.cfg_imap()["ativo"]:
        raise HTTPException(status_code=409, detail="A receção de e-mail está desligada (Administração › Servidor de e-mail).")
    r = await asyncio.to_thread(correio.verificar_agora)
    if r.get("erro"):
        raise HTTPException(status_code=502, detail=r["erro"])
    return r


@app.get("/api/imap", dependencies=[Depends(exigir_admin)])
def ler_imap():
    c = correio.cfg_imap()
    return {"imap_ativo": c["ativo"], "imap_host": c["host"], "imap_port": c["port"], "imap_seguranca": c["seguranca"],
            "imap_user": c["user"], "imap_password": MASCARA if c["password"] else "", "imap_pasta": c["pasta"],
            "imap_intervalo": c["intervalo"], "imap_verificar_cert": c["verificar_cert"]}


def _imap_para_bd(d: ImapIn) -> dict:
    novos = d.model_dump()
    if novos.get("imap_password") == MASCARA:
        novos.pop("imap_password")
    for k in ("imap_ativo", "imap_verificar_cert"):
        novos[k] = "1" if novos[k] else "0"
    return novos


@app.put("/api/imap", dependencies=[Depends(exigir_admin)])
def gravar_imap(d: ImapIn):
    antigo = correio.cfg_imap()
    novos = _imap_para_bd(d)
    if (novos.get("imap_host") or "") != antigo["host"] or (novos.get("imap_user") or "") != antigo["user"] \
            or (novos.get("imap_pasta") or "INBOX") != antigo["pasta"]:
        novos.update(imap_uidvalidity="", imap_ultimo_uid="0")  # outra caixa: recomeça a contagem
    db.guardar_definicoes(novos)
    return {"ok": True}


@app.post("/api/imap/testar", dependencies=[Depends(exigir_admin)])
def testar_imap(d: ImapIn):
    c = correio.cfg_imap()
    novos = _imap_para_bd(d)
    c.update(host=(novos.get("imap_host") or "").strip(), port=novos.get("imap_port") or 993,
             seguranca=novos["imap_seguranca"], user=(novos.get("imap_user") or "").strip(),
             pasta=novos.get("imap_pasta") or "INBOX", verificar_cert=novos["imap_verificar_cert"] == "1")
    if "imap_password" in novos:
        c["password"] = novos["imap_password"] or ""
    try:
        n = correio.testar(c)
    except correio.ErroImap as erro:
        raise HTTPException(status_code=502, detail=str(erro))
    return {"ok": True, "mensagens": n}


@app.exception_handler(Exception)
async def erro_inesperado(_, erro: Exception):
    return JSONResponse(status_code=500, content={"detail": f"Erro interno: {erro}"})
