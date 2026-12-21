"""Importação de ficheiros CSV para a frota e o quadro de chaves.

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
        "sala": ("sala", "local", "divisao", "espaco", "porta"),
        "descricao": ("descricao", "observacoes", "obs", "notas", "gancho"),
        "ativa": ("ativa", "ativo", "estado", "situacao"),
    },
}
# Ordem assumida quando o ficheiro não tem cabeçalho
ORDEM_SEM_CABECALHO = {"viaturas": ["matricula", "modelo", "km_atual", "ativa", "notas"],
                       "chaves": ["codigo", "sala", "descricao", "ativa"]}
OBRIGATORIA = {"viaturas": "matricula", "chaves": "codigo"}
MAX_LINHAS = 5000

NAO = {"0", "nao", "n", "false", "inativa", "inativo", "desativada", "desativado", "abatida", "vendida"}


def _norm(t: str) -> str:
    t = db.normalizar_texto(t or "").strip()
    t = re.sub(r"[ºª°]", "o", t)
    return re.sub(r"\s+", " ", t.replace("_", " "))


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

    sinonimos = {s: campo for campo, lista in COLUNAS[tipo].items() for s in lista}
    cabecalho = [_norm(c) for c in leitor[0]]
    mapa = {i: sinonimos[c] for i, c in enumerate(cabecalho) if c in sinonimos}
    tem_cabecalho = OBRIGATORIA[tipo] in mapa.values()
    if not tem_cabecalho:
        if len(set(mapa.values())) >= 1:
            raise ValueError(f"O cabeçalho não tem a coluna obrigatória "
                             f"'{'Matrícula' if tipo == 'viaturas' else 'Código'}'.")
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
        else:
            chave = (dados.get("codigo") or "").strip().upper()
            if not chave:
                erros.append({"linha": n, "erro": "sem código da chave"}); continue
            if len(chave) > 30:
                erros.append({"linha": n, "erro": f"código demasiado longo: {chave}"}); continue
            reg = {"codigo": chave, "sala": dados.get("sala") or None, "descricao": dados.get("descricao") or None,
                   "ativa": _ativa(dados.get("ativa", ""))}
        if chave in vistos:
            erros.append({"linha": n, "erro": f"repetida no ficheiro: {chave}"}); continue
        vistos.add(chave)
        registos.append(reg)
    return {"registos": registos, "erros": erros, "com_cabecalho": tem_cabecalho,
            "colunas": sorted(set(mapa.values()))}


def importar(tipo: str, conteudo: str, atualizar: bool, simular: bool) -> dict:
    r = analisar(tipo, conteudo)
    tabela, pk = ("viaturas", "matricula") if tipo == "viaturas" else ("chaves", "codigo")
    novas, atualizadas, ignoradas = [], [], []
    with db.ligacao() as conn:
        for reg in r["registos"]:
            existe = conn.execute(f"SELECT * FROM {tabela} WHERE {pk} = ?", (reg[pk],)).fetchone()
            if existe and not atualizar:
                ignoradas.append(reg[pk]); continue
            (atualizadas if existe else novas).append(reg[pk])
            if simular:
                continue
            if existe:
                # Só substitui os campos que vêm preenchidos no ficheiro (e a coluna "ativa" se existir).
                campos = {k: v for k, v in reg.items() if k != pk and (v is not None and v != "" or False)}
                if "ativa" not in r["colunas"]:
                    campos.pop("ativa", None)
                if campos:
                    conn.execute(f"UPDATE {tabela} SET {', '.join(f'{k} = ?' for k in campos)} WHERE {pk} = ?",
                                 list(campos.values()) + [reg[pk]])
            else:
                colunas = list(reg.keys())
                conn.execute(f"INSERT INTO {tabela} ({', '.join(colunas)}) VALUES ({', '.join('?' * len(colunas))})",
                             list(reg.values()))
        if simular:
            conn.rollback()
    return {"novas": len(novas), "atualizadas": len(atualizadas), "ignoradas": len(ignoradas),
            "erros": r["erros"], "com_cabecalho": r["com_cabecalho"], "colunas": r["colunas"],
            "exemplos": r["registos"][:8], "simulacao": simular}
