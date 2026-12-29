"""Importação de ficheiros CSV para a frota, o quadro de chaves e a lista de funcionários.

Aceita CSV com ';', ',' ou tabulação, com ou sem linha de cabeçalho, e reconhece
as colunas pelo nome (sem distinguir maiúsculas nem acentos).
"""
import csv
import io
import re

from . import database as db

COLUNAS = {
    "viaturas": {
        "matricula": ("matricula", "matriculas", "placa", "viatura matricula"),
        "modelo": ("modelo", "marca", "marca e modelo", "marca/modelo", "marca / modelo", "viatura", "descricao"),
        "km_atual": ("km", "kms", "km atual", "km atuais", "km_atual", "quilometragem", "quilometros"),
        "ativa": ("ativa", "ativo", "estado", "situacao"),
        "notas": ("notas", "observacoes", "obs", "nota"),
    },
    "chaves": {
        "codigo": ("codigo", "chave", "codigo da chave", "n chave", "numero", "n.o", "no", "id"),
        "edificio": ("edificio", "edificios", "bloco", "predio", "edif", "edificio/bloco"),
        "sala": ("sala", "local", "divisao", "espaco", "porta"),
        "descricao": ("descricao", "observacoes", "obs", "notas", "gancho"),
        "ativa": ("ativa", "ativo", "estado", "situacao"),
    },
    "funcionarios": {
        "nome": ("nome", "nome completo", "funcionario", "colaborador", "trabalhador", "nome do funcionario"),
        "numero": ("numero", "n", "n.o", "no", "n.o funcionario", "numero de funcionario", "numero funcionario",
                   "n funcionario", "n.o mecanografico", "mecanografico", "codigo", "id"),
        "departamento": ("departamento", "dept", "depart", "seccao", "setor", "sector", "area", "sala", "servico",
                         "sala/departamento", "sala / departamento", "departamento/sala", "departamento / sala",
                         "sala ou departamento", "departamento ou sala", "sala-departamento", "local"),
        "empresa": ("empresa", "entidade", "companhia"),
        "ativo": ("ativo", "ativa", "estado", "situacao"),
        "notas": ("notas", "observacoes", "obs", "nota"),
    },
}
# Ordem assumida quando o ficheiro não tem cabeçalho
ORDEM_SEM_CABECALHO = {"viaturas": ["matricula", "modelo", "km_atual", "ativa", "notas"],
                       "chaves": ["codigo", "sala", "descricao", "ativa"],
                       "funcionarios": ["nome", "departamento", "numero", "empresa", "ativo", "notas"]}
CORES_NOVOS_EDIFICIOS = ["#2f6db5", "#e0b81f", "#2e8b57", "#c0392b", "#e67e22", "#8e44ad", "#d35d9c", "#7f8c8d"]
OBRIGATORIA = {"viaturas": "matricula", "chaves": "codigo", "funcionarios": "nome"}
NOME_OBRIGATORIA = {"viaturas": "Matrícula", "chaves": "Código", "funcionarios": "Nome"}
MAX_LINHAS = 5000

NAO = {"0", "nao", "n", "false", "inativa", "inativo", "desativada", "desativado", "abatida", "vendida"}


def _norm(t: str) -> str:
    t = db.normalizar_texto(t or "").strip()
    t = re.sub(r"[ºª°]", "o", t)
    return re.sub(r"\s+", " ", t.replace("_", " "))


def _compacto(t: str) -> str:
    """Título de coluna só com letras e algarismos: "Sala / Departamento:" -> "saladepartamento"."""
    return re.sub(r"[^a-z0-9]", "", _norm(t))


# palavras que, contidas num título, identificam a coluna (por ordem de prioridade)
PALAVRAS = {"funcionarios": [("depart", "departamento"), ("sala", "departamento"), ("seccao", "departamento"),
                             ("setor", "departamento"), ("sector", "departamento"), ("servico", "departamento"),
                             ("empresa", "empresa"), ("entidade", "empresa"), ("nome", "nome"),
                             ("numero", "numero"), ("estado", "ativo"), ("nota", "notas"), ("obs", "notas")]}


def _separador(texto: str) -> str:
    amostra = "\n".join(texto.splitlines()[:20])
    try:
        return csv.Sniffer().sniff(amostra, delimiters=";,\t").delimiter
    except csv.Error:
        contagens = {d: amostra.count(d) for d in ";,\t"}
        return max(contagens, key=contagens.get) if any(contagens.values()) else ";"


def _km(valor: str):
    v = re.sub(r"[^\d]", "", valor or "")
    return int(v) if v else None


def _ativa(valor: str) -> int:
    return 0 if _norm(valor) in NAO else 1


def analisar(tipo: str, conteudo: str) -> dict:
    if tipo not in COLUNAS:
        raise ValueError("Tipo de importação desconhecido.")
    texto = conteudo.lstrip("\ufeff").strip()
    if not texto:
        raise ValueError("O ficheiro está vazio.")
    leitor = list(csv.reader(io.StringIO(texto), delimiter=_separador(texto)))
    leitor = [l for l in leitor if any(c.strip() for c in l)]
    if len(leitor) > MAX_LINHAS + 1:
        raise ValueError(f"O ficheiro tem mais de {MAX_LINHAS} linhas.")

    sinonimos = {_compacto(s): campo for campo, lista in COLUNAS[tipo].items() for s in lista}
    cabecalho = [_compacto(c) for c in leitor[0]]
    mapa = {i: sinonimos[c] for i, c in enumerate(cabecalho) if c in sinonimos}
    # títulos que não coincidem exatamente ("Sala / Departamento:", "Departamentos", "Sala de trabalho"…)
    for i, c in enumerate(cabecalho):
        if i in mapa or not c:
            continue
        for palavra, campo in PALAVRAS.get(tipo, ()):
            if palavra in c and campo not in mapa.values():
                mapa[i] = campo
                break
    ignoradas = [leitor[0][i].strip() for i in range(len(leitor[0])) if i not in mapa and leitor[0][i].strip()]
    tem_cabecalho = OBRIGATORIA[tipo] in mapa.values()
    if not tem_cabecalho:
        if len(set(mapa.values())) >= 1:
            raise ValueError(f"O cabeçalho não tem a coluna obrigatória "
                             f"'{NOME_OBRIGATORIA[tipo]}'.")
        mapa = dict(enumerate(ORDEM_SEM_CABECALHO[tipo]))
    linhas = leitor[1:] if tem_cabecalho else leitor

    registos, erros, vistos = [], [], set()
    n_inicial = 2 if tem_cabecalho else 1
    for n, linha in enumerate(linhas, start=n_inicial):
        dados = {campo: (linha[i].strip() if i < len(linha) else "") for i, campo in mapa.items()}
        if tipo == "viaturas":
            chave = db.normalizar_matricula(dados.get("matricula"))
            if not chave:
                erros.append({"linha": n, "erro": "sem matrícula"}); continue
            if len(chave) > 20:
                erros.append({"linha": n, "erro": f"matrícula inválida: {dados['matricula']}"}); continue
            km_txt = dados.get("km_atual", "")
            km = _km(km_txt)
            if km_txt and km is None:
                erros.append({"linha": n, "erro": f"km inválidos: {km_txt}"}); continue
            reg = {"matricula": chave, "modelo": dados.get("modelo") or None, "km_atual": km,
                   "ativa": _ativa(dados.get("ativa", "")), "notas": dados.get("notas") or None}
        elif tipo == "funcionarios":
            nome = re.sub(r"\s+", " ", dados.get("nome") or "").strip()
            if not nome:
                erros.append({"linha": n, "erro": "sem nome"}); continue
            if len(nome) < 2 or len(nome) > 150:
                erros.append({"linha": n, "erro": f"nome inválido: {nome[:40]}"}); continue
            numero = (dados.get("numero") or "").strip() or None
            if numero and len(numero) > 30:
                erros.append({"linha": n, "erro": f"n.º demasiado longo: {numero}"}); continue
            chave = numero or db.normalizar_texto(nome)
            reg = {"nome": nome, "numero": numero, "chave": db.normalizar_texto(nome),
                   "departamento": dados.get("departamento") or None, "empresa": dados.get("empresa") or None,
                   "ativo": _ativa(dados.get("ativo", "")), "notas": dados.get("notas") or None}
        else:
            chave = (dados.get("codigo") or "").strip().upper()
            if not chave:
                erros.append({"linha": n, "erro": "sem código da chave"}); continue
            if len(chave) > 30:
                erros.append({"linha": n, "erro": f"código demasiado longo: {chave}"}); continue
            reg = {"codigo": chave, "sala": dados.get("sala") or None, "descricao": dados.get("descricao") or None,
                   "ativa": _ativa(dados.get("ativa", "")), "edificio": (dados.get("edificio") or "").strip() or None}
        identificador = (_norm(reg.get("edificio") or ""), chave)
        if identificador in vistos:
            nome = f"{chave} ({reg['edificio']})" if reg.get("edificio") else chave
            erros.append({"linha": n, "erro": f"repetida no ficheiro: {nome}"}); continue
        vistos.add(identificador)
        registos.append(reg)
    return {"registos": registos, "erros": erros, "com_cabecalho": tem_cabecalho,
            "colunas": sorted(set(mapa.values())), "colunas_ignoradas": ignoradas if tem_cabecalho else []}


def importar(tipo: str, conteudo: str, atualizar: bool, simular: bool, edificio_id: int | None = None) -> dict:
    r = analisar(tipo, conteudo)
    novas, atualizadas, ignoradas, edificios_novos = [], [], [], []
    with db.ligacao() as conn:
        cache_edificios = {_norm(e["nome"]): e["id"] for e in conn.execute("SELECT id, nome FROM edificios")}
        n_edificios = len(cache_edificios)
        if tipo == "chaves" and edificio_id and edificio_id not in cache_edificios.values():
            raise ValueError("O edifício escolhido não existe.")
        for reg in [dict(x) for x in r["registos"]]:
            if tipo == "funcionarios":
                if reg["numero"]:
                    existe = conn.execute("SELECT * FROM funcionarios WHERE numero = ?", (reg["numero"],)).fetchone()
                    if not existe:   # mesmo nome ainda sem número: completa-o em vez de duplicar
                        existe = conn.execute("SELECT * FROM funcionarios WHERE chave = ? AND IFNULL(numero, '') = ''",
                                              (reg["chave"],)).fetchone()
                else:
                    existe = conn.execute("SELECT * FROM funcionarios WHERE chave = ?", (reg["chave"],)).fetchone()
                chave_bd = ("funcionarios", "id = ?", [existe["id"]] if existe else [])
                campos_reg = reg
                ident = reg["numero"] or reg["chave"]
            elif tipo == "viaturas":
                existe = conn.execute("SELECT * FROM viaturas WHERE matricula = ?", (reg["matricula"],)).fetchone()
                chave_bd = ("viaturas", "matricula = ?", [reg["matricula"]])
                campos_reg = reg
                ident = reg["matricula"]
            else:
                nome_ed = reg.pop("edificio", None)
                eid = edificio_id
                if nome_ed:
                    eid = cache_edificios.get(_norm(nome_ed))
                    if eid is None:
                        edificios_novos.append(nome_ed)
                        cor = CORES_NOVOS_EDIFICIOS[(n_edificios + len(edificios_novos) - 1) % len(CORES_NOVOS_EDIFICIOS)]
                        eid = conn.execute("INSERT INTO edificios (nome, cor, ordem) VALUES (?, ?, "
                                           "(SELECT IFNULL(MAX(ordem), 0) + 1 FROM edificios))", (nome_ed, cor)).lastrowid
                        cache_edificios[_norm(nome_ed)] = eid
                existe = conn.execute("SELECT * FROM chaves WHERE IFNULL(edificio_id, 0) = ? AND codigo = ? COLLATE NOCASE",
                                      (eid or 0, reg["codigo"])).fetchone()
                chave_bd = ("chaves", "id = ?", [existe["id"]] if existe else [])
                campos_reg = {**reg, "edificio_id": eid}
                ident = f"{reg['codigo']}@{eid or 0}"
            if existe and not atualizar:
                ignoradas.append(ident); continue
            (atualizadas if existe else novas).append(ident)
            if simular:
                continue
            tabela, onde, params = chave_bd
            if existe:
                # Só substitui os campos que vêm preenchidos no ficheiro (e "ativa" se a coluna existir).
                campos = {k: v for k, v in campos_reg.items()
                          if k not in ("matricula", "codigo", "edificio_id") and v is not None and v != ""}
                for estado in ("ativa", "ativo"):
                    if estado not in r["colunas"]:
                        campos.pop(estado, None)
                if campos:
                    conn.execute(f"UPDATE {tabela} SET {', '.join(f'{k} = ?' for k in campos)} WHERE {onde}",
                                 list(campos.values()) + params)
            else:
                colunas = list(campos_reg.keys())
                conn.execute(f"INSERT INTO {tabela} ({', '.join(colunas)}) VALUES ({', '.join('?' * len(colunas))})",
                             list(campos_reg.values()))
        if simular:
            conn.rollback()
    exemplos = r["registos"][:8]
    return {"novas": len(novas), "atualizadas": len(atualizadas), "ignoradas": len(ignoradas),
            "edificios_novos": sorted(set(edificios_novos)), "erros": r["erros"],
            "com_cabecalho": r["com_cabecalho"], "colunas": r["colunas"], "colunas_ignoradas": r["colunas_ignoradas"], "exemplos": exemplos, "simulacao": simular}
