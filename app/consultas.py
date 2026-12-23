"""Construção das pesquisas/filtros partilhada pela listagem, impressão, CSV, PDF e e-mail."""
from datetime import datetime

from .database import _sem_hifens, normalizar_texto
from .schemas import TIPOS_LABEL, Filtros

SELECT_REGISTO = (
    "registos.*, "
    "(SELECT u.nome FROM utilizadores u WHERE u.id = registos.criado_por) AS registado_por, "
    "(SELECT u.numero FROM utilizadores u WHERE u.id = registos.criado_por) AS registado_por_numero, "
    "(SELECT u.nome FROM utilizadores u WHERE u.id = registos.fechado_por) AS fechado_por_nome, "
    "(SELECT e.cor FROM chaves c JOIN edificios e ON e.id = c.edificio_id WHERE c.id = registos.chave_id) AS chave_cor, "
    "(SELECT c.edificio_id FROM chaves c WHERE c.id = registos.chave_id) AS edificio_id, "
    "(SELECT u.nome FROM utilizadores u WHERE u.id = registos.hora_corrigida_por) AS hora_corrigida_por_nome, "
    "(SELECT COUNT(*) FROM correcoes_hora ch WHERE ch.registo_id = registos.id) AS n_correcoes, "
    "(SELECT json_group_array(json_object('de', de, 'para', para, 'por', por, 'em', em)) FROM ("
    "  SELECT ch.hora_anterior AS de, ch.hora_nova AS para, u.nome AS por, ch.em AS em FROM correcoes_hora ch "
    "  LEFT JOIN utilizadores u ON u.id = ch.utilizador_id WHERE ch.registo_id = registos.id ORDER BY ch.id)"
    ") AS correcoes_json"
)

COLUNAS_PESQUISA_GLOBAL = (
    "nome", "categoria", "departamento", "empresa", "documento", "pessoa_visitar",
    "matricula", "modelo", "matricula_pessoal", "lugar", "etiqueta", "telemovel", "encontrado_por", "entregue_a", "destino", "chave", "edificio", "observacoes",
)


def construir_where(f: Filtros) -> tuple[str, list]:
    clausulas: list[str] = []
    params: list = []

    if f.tipos:
        clausulas.append(f"tipo IN ({','.join('?' * len(f.tipos))})")
        params.extend(f.tipos)

    if f.estado == "ativos":
        clausulas.append("hora_fim IS NULL")
    elif f.estado == "concluidos":
        clausulas.append("hora_fim IS NOT NULL")

    if f.nome:
        clausulas.append("(norm(nome) LIKE ? OR norm(pessoa_visitar) LIKE ?)")
        termo = f"%{normalizar_texto(f.nome)}%"
        params += [termo, termo]

    if f.sala:
        clausulas.append("norm(departamento) LIKE ?")
        params.append(f"%{normalizar_texto(f.sala)}%")

    if f.matricula:
        termo = f"%{_sem_hifens(f.matricula)}%"
        clausulas.append("(matnorm(matricula) LIKE ? OR matnorm(matricula_pessoal) LIKE ?)")
        params += [termo, termo]

    # Intervalo de datas: o registo conta se esteve "aberto" em algum momento do intervalo.
    if f.data_inicio:
        clausulas.append("(hora_fim IS NULL OR date(hora_fim) >= ?)")
        params.append(f.data_inicio)
    if f.data_fim:
        clausulas.append("date(hora_inicio) <= ?")
        params.append(f.data_fim)

    if f.turno_id:
        # Movimentos do turno: abertos no turno ou com baixa dada durante o turno.
        clausulas.append(
            "(turno_id = ? OR hora_fim BETWEEN (SELECT inicio FROM turnos WHERE id = ?) "
            "AND COALESCE((SELECT fim FROM turnos WHERE id = ?), datetime('now','localtime')))")
        params += [f.turno_id] * 3

    if f.vigilante_id:
        clausulas.append("(criado_por = ? OR fechado_por = ?)")
        params += [f.vigilante_id, f.vigilante_id]

    if f.q:
        palavras = [p for p in normalizar_texto(f.q).split() if p]
        for palavra in palavras:
            partes = [f"norm({c}) LIKE ?" for c in COLUNAS_PESQUISA_GLOBAL]
            partes.append("matnorm(matricula) LIKE ?")
            partes.append("matnorm(matricula_pessoal) LIKE ?")
            clausulas.append("(" + " OR ".join(partes) + ")")
            params += [f"%{palavra}%"] * len(COLUNAS_PESQUISA_GLOBAL)
            params += [f"%{_sem_hifens(palavra)}%"] * 2

    where = ("WHERE " + " AND ".join(clausulas)) if clausulas else ""
    return where, params


def procurar(conn, f: Filtros, limite: int | None = None, offset: int = 0) -> tuple[int, list[dict]]:
    where, params = construir_where(f)
    total = conn.execute(f"SELECT COUNT(*) FROM registos {where}", params).fetchone()[0]
    sql = (
        f"SELECT {SELECT_REGISTO} FROM registos {where} "
        "ORDER BY (hora_fim IS NOT NULL), COALESCE(hora_fim, hora_inicio) DESC, id DESC"
    )
    p = list(params)
    if limite:
        sql += " LIMIT ? OFFSET ?"
        p += [limite, offset]
    linhas = [dict(r) for r in conn.execute(sql, p).fetchall()]
    return total, linhas


# ------------------------------------------------------------------ formatação

def fmt_dh(valor: str | None) -> str:
    if not valor:
        return ""
    try:
        return datetime.strptime(valor, "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return valor


def duracao(inicio: str | None, fim: str | None) -> str:
    if not inicio:
        return ""
    try:
        a = datetime.strptime(inicio, "%Y-%m-%d %H:%M:%S")
        b = datetime.strptime(fim, "%Y-%m-%d %H:%M:%S") if fim else datetime.now()
    except ValueError:
        return ""
    minutos = max(0, int((b - a).total_seconds() // 60))
    dias, resto = divmod(minutos, 1440)
    horas, mins = divmod(resto, 60)
    if dias:
        return f"{dias}d {horas}h{mins:02d}"
    return f"{horas}h{mins:02d}"


def linha_resumo(r: dict) -> dict:
    """Linha legível e comum aos 4 tipos (impressão, PDF e tabela do e-mail)."""
    t = r["tipo"]
    detalhes: list[str] = []
    matricula = ""
    sala = r.get("departamento") or ""

    if t == "funcionario":
        pass
    elif t == "viatura":
        matricula = r.get("matricula") or ""
        if r.get("modelo"):
            detalhes.append(r["modelo"])
        if r.get("km_saida") is not None or r.get("km_entrada") is not None:
            km = f"Km: {r.get('km_saida') if r.get('km_saida') is not None else '?'}"
            km += f" → {r['km_entrada']}" if r.get("km_entrada") is not None else " → —"
            if r.get("km_saida") is not None and r.get("km_entrada") is not None:
                km += f" ({r['km_entrada'] - r['km_saida']} km)"
            detalhes.append(km)
        sala = r.get("destino") or ""
    elif t == "visitante":
        if r.get("categoria"):
            detalhes.append(r["categoria"])
        if r.get("empresa"):
            detalhes.append(r["empresa"])
        if r.get("documento"):
            detalhes.append(f"Doc.: {r['documento']}")
        if r.get("pessoa_visitar"):
            detalhes.append(f"Visita: {r['pessoa_visitar']}")
    elif t == "chave":
        detalhes.append(f"Chave {r.get('chave') or '?'}" + (f", {r['edificio']}" if r.get("edificio") else ""))
        if r.get("empresa"):
            detalhes.append(r["empresa"])
    elif t == "achado":
        matricula = r.get("matricula") or ""
        if r.get("categoria"):
            detalhes.append(f"Encontrado em: {r['categoria']}")
        if r.get("encontrado_por"):
            detalhes.append(f"Encontrado por {r['encontrado_por']}")
        if r.get("entregue_a"):
            detalhes.append(f"Entregue a {r['entregue_a']}")
    elif t == "troca":
        matricula = (f"Frota: {r['matricula']} / Pessoal: {r.get('matricula_pessoal') or '—'}" if r.get("matricula")
                     else f"Pessoal: {r.get('matricula_pessoal') or '—'}")
        if r.get("etiqueta"):
            detalhes.append(f"Etiqueta {r['etiqueta']}")
        if r.get("lugar"):
            detalhes.append(f"Lugar {r['lugar']}")
        if r.get("telemovel"):
            detalhes.append(f"Tlm. {r['telemovel']}")
        if r.get("modelo"):
            detalhes.append(r["modelo"])
        if r.get("km_saida") is not None:
            km = f"Km: {r['km_saida']}"
            km += f" → {r['km_entrada']}" if r.get("km_entrada") is not None else " → —"
            detalhes.append(km)

    if r.get("observacoes"):
        detalhes.append(f"Obs.: {r['observacoes']}")

    return {
        "Tipo": TIPOS_LABEL.get(t, t),
        "Nome": r.get("nome") or "",
        "Sala / Destino": sala,
        "Matrícula": matricula,
        "Detalhes": " · ".join(detalhes),
        "Início": fmt_dh(r.get("hora_inicio")),
        "Fim": fmt_dh(r.get("hora_fim")),
        "Duração": duracao(r.get("hora_inicio"), r.get("hora_fim")),
        "Estado": "Concluído" if r.get("hora_fim") else "Em curso",
        "Vigilante": _vigilantes(r),
    }


def _vigilantes(r: dict) -> str:
    abriu, fechou = r.get("registado_por") or "", r.get("fechado_por_nome") or ""
    if fechou and fechou != abriu:
        return f"{abriu} / {fechou}" if abriu else fechou
    return abriu


def descrever_filtros(f: Filtros) -> str:
    partes = []
    if f.tipos:
        partes.append("Tipos: " + ", ".join(TIPOS_LABEL[t] for t in f.tipos))
    else:
        partes.append("Todos os tipos")
    if f.estado == "ativos":
        partes.append("apenas em curso")
    elif f.estado == "concluidos":
        partes.append("apenas concluídos")
    if f.data_inicio and f.data_fim and f.data_inicio == f.data_fim:
        partes.append(f"dia {_d(f.data_inicio)}")
    else:
        if f.data_inicio:
            partes.append(f"desde {_d(f.data_inicio)}")
        if f.data_fim:
            partes.append(f"até {_d(f.data_fim)}")
    if f.nome:
        partes.append(f"nome contém “{f.nome}”")
    if f.sala:
        partes.append(f"sala/departamento “{f.sala}”")
    if f.matricula:
        partes.append(f"matrícula “{f.matricula}”")
    if f.q:
        partes.append(f"pesquisa “{f.q}”")
    if f.turno_id:
        partes.append(f"turno n.º {f.turno_id}")
    return " · ".join(partes)


def _d(iso: str) -> str:
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return iso
