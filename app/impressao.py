"""Impressão direta em impressoras de rede, a partir do servidor.

- Impressoras A4: protocolo IPP (porta 631) com documentos PDF, ou envio RAW pela porta 9100
  (para impressoras que aceitam PDF diretamente).
- Impressoras de talões térmicas: ESC/POS pela porta 9100 (texto, com corte de papel).
- Pesquisa de impressoras na rede local (portas 631 e 9100), com o modelo obtido por IPP.

Sem dependências externas: o pedido IPP é construído à mão (RFC 8010).
"""
import asyncio
import http.client
import ipaddress
import socket
import ssl
import struct
import unicodedata
from datetime import datetime
from itertools import count

_ids = count(1)


class ErroImpressao(Exception):
    pass


# ======================================================================= IPP

def _atributo(tag: int, nome: str, valor) -> bytes:
    n = nome.encode()
    v = valor if isinstance(valor, bytes) else str(valor).encode("utf-8")
    return struct.pack(">BH", tag, len(n)) + n + struct.pack(">H", len(v)) + v


def _pedido_ipp(operacao: int, uri: str, extra: list[tuple[int, str, object]] | None = None) -> bytes:
    corpo = struct.pack(">BBHI", 2, 0, operacao, next(_ids)) + b"\x01"
    corpo += _atributo(0x47, "attributes-charset", "utf-8")
    corpo += _atributo(0x48, "attributes-natural-language", "pt-pt")
    corpo += _atributo(0x45, "printer-uri", uri)
    corpo += _atributo(0x42, "requesting-user-name", "portaria")
    for tag, nome, valor in extra or []:
        corpo += _atributo(tag, nome, valor)
    return corpo + b"\x03"


def _ler_resposta(dados: bytes) -> tuple[int, dict]:
    if len(dados) < 8:
        raise ErroImpressao("Resposta IPP inválida da impressora.")
    _, _, estado, _ = struct.unpack(">BBHI", dados[:8])
    attrs: dict[str, list] = {}
    i, nome_atual = 8, None
    while i < len(dados):
        tag = dados[i]; i += 1
        if tag == 0x03:
            break
        if tag < 0x10:          # início de um grupo de atributos
            continue
        (ln,) = struct.unpack(">H", dados[i:i + 2]); i += 2
        nome = dados[i:i + ln].decode(errors="replace"); i += ln
        (lv,) = struct.unpack(">H", dados[i:i + 2]); i += 2
        valor = dados[i:i + lv]; i += lv
        if nome:
            nome_atual = nome
        if nome_atual is None:
            continue
        if tag in (0x21, 0x23):          # integer / enum
            valor = int.from_bytes(valor, "big", signed=True) if valor else 0
        elif tag == 0x22:                # boolean
            valor = bool(valor and valor[0])
        elif tag >= 0x40:                # textos
            valor = valor.decode("utf-8", errors="replace")
        attrs.setdefault(nome_atual, []).append(valor)
    return estado, attrs


def _post_ipp(host: str, porta: int, caminho: str, corpo: bytes, seguro: bool, timeout: float = 30) -> tuple[int, dict]:
    try:
        if seguro:
            ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
            c = http.client.HTTPSConnection(host, porta, timeout=timeout, context=ctx)
        else:
            c = http.client.HTTPConnection(host, porta, timeout=timeout)
        c.request("POST", caminho or "/ipp/print", body=corpo, headers={"Content-Type": "application/ipp"})
        r = c.getresponse()
        dados = r.read()
        c.close()
    except (OSError, http.client.HTTPException) as erro:
        raise ErroImpressao(f"Sem ligação à impressora {host}:{porta} ({erro}).")
    if r.status == 426 and not seguro:
        raise ErroImpressao("A impressora exige ligação segura: escolha 'IPPS'.")
    if r.status != 200:
        raise ErroImpressao(f"A impressora respondeu HTTP {r.status}. Confirme o caminho IPP (ex.: /ipp/print).")
    return _ler_resposta(dados)


def _uri(imp: dict) -> str:
    esquema = "ipps" if imp["ligacao"] == "ipps" else "ipp"
    return f"{esquema}://{imp['host']}:{imp['porta']}{imp.get('caminho') or '/ipp/print'}"


def atributos_ipp(host: str, porta: int = 631, caminho: str = "/ipp/print", seguro: bool = False, timeout: float = 5) -> dict:
    uri = f"{'ipps' if seguro else 'ipp'}://{host}:{porta}{caminho}"
    extra = [(0x44, "requested-attributes", "printer-make-and-model")]
    for a in ("printer-name", "printer-info", "document-format-supported", "printer-state", "color-supported"):
        extra.append((0x44, "", a))
    estado, attrs = _post_ipp(host, porta, caminho, _pedido_ipp(0x000B, uri, extra), seguro, timeout)
    if estado > 0x00FF:
        raise ErroImpressao(f"A impressora recusou o pedido (código IPP 0x{estado:04x}).")
    return attrs


def imprimir_ipp(imp: dict, documento: bytes, nome_trabalho: str, formato: str = "application/pdf") -> None:
    corpo = _pedido_ipp(0x0002, _uri(imp), [(0x42, "job-name", nome_trabalho[:120]), (0x49, "document-format", formato)])
    estado, attrs = _post_ipp(imp["host"], imp["porta"], imp.get("caminho"), corpo + documento, imp["ligacao"] == "ipps")
    if estado > 0x00FF:
        motivo = (attrs.get("status-message") or [""])[0]
        if estado == 0x040A:
            motivo = "a impressora não aceita PDF por IPP; experimente a ligação RAW (porta 9100)"
        raise ErroImpressao(f"A impressora recusou o trabalho (0x{estado:04x}){': ' + motivo if motivo else ''}.")


def enviar_raw(host: str, porta: int, dados: bytes, timeout: float = 20) -> None:
    try:
        with socket.create_connection((host, porta), timeout=timeout) as s:
            s.sendall(dados)
    except OSError as erro:
        raise ErroImpressao(f"Sem ligação à impressora {host}:{porta} ({erro}).")


def imprimir(imp: dict, pdf: bytes | None, talao: bytes | None, nome_trabalho: str) -> None:
    """Envia para a impressora: ESC/POS para talões, PDF para A4."""
    if imp["tipo"] in ("talao80", "talao58"):
        if talao is None:
            raise ErroImpressao("Este documento não pode ser impresso numa impressora de talões.")
        enviar_raw(imp["host"], imp["porta"], talao)
    elif imp["ligacao"] == "raw":
        enviar_raw(imp["host"], imp["porta"], pdf)
    else:
        imprimir_ipp(imp, pdf, nome_trabalho)


# ================================================================== talões ESC/POS

ESC, GS = b"\x1b", b"\x1d"


class Talao:
    """Constrói um talão ESC/POS (código de página PC860, português)."""

    def __init__(self, largura: int = 48):
        self.largura = largura
        self.duplo = False
        self.buf = bytearray(ESC + b"@" + ESC + b"t\x03")   # inicializar + tabela PC860

    def _txt(self, texto: str) -> bytes:
        texto = unicodedata.normalize("NFC", str(texto))
        return texto.encode("cp860", errors="replace")

    def alinhar(self, modo: str):
        self.buf += ESC + b"a" + {"esq": b"\x00", "centro": b"\x01", "dir": b"\x02"}[modo]; return self

    def negrito(self, sim: bool):
        self.buf += ESC + b"E" + (b"\x01" if sim else b"\x00"); return self

    def tamanho(self, duplo: bool):
        self.duplo = duplo
        self.buf += GS + b"!" + (b"\x11" if duplo else b"\x00"); return self

    def linha(self, texto: str = ""):
        for parte in self._partir(texto, self.largura // 2 if self.duplo else self.largura):
            self.buf += self._txt(parte) + b"\n"
        return self

    def par(self, rotulo: str, valor):
        if valor in (None, ""):
            return self
        valor = str(valor)
        if len(rotulo) + len(valor) + 1 <= self.largura:
            return self.linha(rotulo + " " * (self.largura - len(rotulo) - len(valor)) + valor)
        return self.linha(f"{rotulo}:").linha("  " + valor)

    def separador(self, c: str = "-"):
        return self.linha(c * self.largura)

    def cortar(self):
        self.buf += b"\n\n\n" + GS + b"V\x42\x00"; return self

    @staticmethod
    def _partir(texto: str, largura: int) -> list[str]:
        linhas = []
        for paragrafo in str(texto).split("\n"):
            atual = ""
            for palavra in paragrafo.split(" "):
                while len(palavra) > largura:
                    if atual:
                        linhas.append(atual); atual = ""
                    linhas.append(palavra[:largura]); palavra = palavra[largura:]
                if len(atual) + len(palavra) + (1 if atual else 0) <= largura:
                    atual = f"{atual} {palavra}" if atual else palavra
                else:
                    linhas.append(atual); atual = palavra
            linhas.append(atual)
        return linhas

    def bytes(self) -> bytes:
        return bytes(self.buf)


ROTULOS = {
    "funcionario": ("FUNCIONÁRIO", "Entrada", "Saída"),
    "viatura": ("VIATURA DA FROTA", "Saída", "Regresso"),
    "visitante": ("VISITANTE", "Entrada", "Saída"),
    "troca": ("VIATURA PESSOAL", "Entrega", "Retorno"),
    "chave": ("CHAVE", "Entrega", "Devolução"),
    "achado": ("PERDIDOS E ACHADOS", "Encontrado", "Entregue"),
}


def _dh(t: str | None) -> str:
    if not t:
        return ""
    try:
        return datetime.strptime(t, "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return t


def talao_registo(r: dict, empresa: str, largura: int) -> bytes:
    titulo, rot_ini, rot_fim = ROTULOS.get(r["tipo"], ("REGISTO", "Início", "Fim"))
    t = Talao(largura).alinhar("centro").negrito(True).linha(empresa).negrito(False).linha(titulo).separador()
    t.tamanho(True).negrito(True).linha(r.get("nome") or "").tamanho(False).negrito(False)
    t.linha(f"{'Visitante' if r['tipo'] == 'visitante' else 'Registo'} n.º {r['id']}").separador().alinhar("esq")
    tipo = r["tipo"]
    if tipo == "funcionario":
        t.par("Departamento", r.get("departamento"))
    elif tipo == "visitante":
        t.par("Categoria", r.get("categoria")).par("Empresa", r.get("empresa")).par("Documento", r.get("documento"))
        t.par("Visita", r.get("pessoa_visitar")).par("Sala", r.get("departamento"))
    elif tipo == "viatura":
        t.par("Matrícula", r.get("matricula")).par("Modelo", r.get("modelo")).par("Destino", r.get("destino"))
        t.par("Km saída", r.get("km_saida")).par("Km entrada", r.get("km_entrada"))
    elif tipo == "troca":
        t.par("Viat. pessoal", r.get("matricula_pessoal")).par("Etiqueta", r.get("etiqueta")).par("Lugar", r.get("lugar"))
        t.par("Telemóvel", r.get("telemovel"))
        t.par("Viat. empresa", r.get("matricula")).par("Modelo", r.get("modelo")).par("Km saída", r.get("km_saida"))
    elif tipo == "achado":
        t.par("Local", r.get("categoria")).par("Sala/estúdio", r.get("departamento")).par("Viatura", r.get("matricula"))
        t.par("Encontrado por", r.get("encontrado_por")).par("Entregue a", r.get("entregue_a"))
    elif tipo == "chave":
        t.par("Edifício", r.get("edificio")).par("Chave", r.get("chave")).par("Sala", r.get("departamento"))
        t.par("Entidade", r.get("empresa"))
    t.separador().par(rot_ini, _dh(r.get("hora_inicio"))).par(rot_fim, _dh(r.get("hora_fim")) or "________")
    if r.get("observacoes"):
        t.separador().linha(f"Obs.: {r['observacoes']}")
    if r.get("registado_por"):
        t.par("Vigilante", r["registado_por"])
    t.separador()
    if tipo == "visitante":
        t.alinhar("centro").linha("Devolva este talão na receção à saída.").alinhar("esq").linha().linha("Assinatura: ______________")
    elif tipo in ("troca", "chave", "achado"):
        t.linha().linha("Assinatura: ______________")
    t.alinhar("centro").linha(f"Impresso em {datetime.now().strftime('%d/%m/%Y %H:%M')}")
    return t.cortar().bytes()


def talao_lista(titulo: str, descricao: str, linhas: list[dict], total: int, em_curso: int, empresa: str, largura: int) -> bytes:
    t = Talao(largura).alinhar("centro").negrito(True).linha(empresa).negrito(False).linha(titulo)
    t.linha(datetime.now().strftime("%d/%m/%Y %H:%M")).separador().alinhar("esq").linha(descricao)
    t.linha(f"Total: {total} | Em curso: {em_curso}").separador()
    for l in linhas:
        t.negrito(True).linha(f"{l['Nome']} [{l['Tipo']}]").negrito(False)
        for campo in ("Sala / Destino", "Matrícula"):
            if l.get(campo):
                t.linha(l[campo])
        fim = l["Fim"] or "EM CURSO"
        t.linha(f"{l['Início']} -> {fim}" + (f" ({l['Duração']})" if l["Fim"] else "")).linha()
    if not linhas:
        t.linha("Sem registos.")
    return t.separador().alinhar("centro").linha("- fim -").cortar().bytes()


def talao_teste(nome: str, empresa: str, largura: int) -> bytes:
    t = Talao(largura).alinhar("centro").negrito(True).tamanho(True).linha("TESTE").tamanho(False).negrito(False)
    t.linha(empresa).linha(nome).separador().alinhar("esq")
    t.linha("Acentos: ação, coração, João, Évora, à, ç, ã, õ, ê")
    t.linha("1234567890" * (largura // 10)).separador().alinhar("centro")
    t.linha(datetime.now().strftime("%d/%m/%Y %H:%M:%S"))
    return t.cortar().bytes()


# ============================================================ pesquisa na rede

def _ip_local() -> str | None:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return None


async def _porta_aberta(host: str, porta: int, sem: asyncio.Semaphore, timeout: float) -> bool:
    async with sem:
        try:
            _, w = await asyncio.wait_for(asyncio.open_connection(host, porta), timeout)
            w.close()
            return True
        except (OSError, asyncio.TimeoutError):
            return False


async def procurar(rede: str | None = None, timeout: float = 0.6) -> dict:
    """Procura impressoras na rede (/24 do servidor, ou a rede indicada, ex. 192.168.1.0/24)."""
    if not rede:
        ip = _ip_local()
        if not ip:
            raise ErroImpressao("Não foi possível descobrir a rede local do servidor.")
        rede = str(ipaddress.ip_network(f"{ip}/24", strict=False))
    try:
        net = ipaddress.ip_network(rede, strict=False)
    except ValueError:
        raise ErroImpressao(f"Rede inválida: {rede}")
    if net.num_addresses > 1024:
        raise ErroImpressao("A rede indicada é demasiado grande (máximo /22).")
    hosts = [str(h) for h in net.hosts()]
    sem = asyncio.Semaphore(256)
    tarefas = {(h, p): asyncio.create_task(_porta_aberta(h, p, sem, timeout)) for h in hosts for p in (631, 9100)}
    await asyncio.gather(*tarefas.values())
    abertos: dict[str, set] = {}
    for (h, p), t in tarefas.items():
        if t.result():
            abertos.setdefault(h, set()).add(p)

    async def detalhar(host: str, portas: set) -> dict:
        info = {"host": host, "portas": sorted(portas), "modelo": None, "pdf": None, "caminho": None, "ligacao": None}
        if 631 in portas:
            for caminho in ("/ipp/print", "/ipp", "/"):
                try:
                    a = await asyncio.to_thread(atributos_ipp, host, 631, caminho, False, 3)
                except ErroImpressao:
                    continue
                formatos = [f.lower() for f in a.get("document-format-supported", [])]
                info.update(modelo=(a.get("printer-make-and-model") or a.get("printer-info") or a.get("printer-name") or [None])[0],
                            pdf="application/pdf" in formatos if formatos else None, caminho=caminho, ligacao="ipp")
                break
        if not info["ligacao"] and 9100 in portas:
            info["ligacao"] = "raw"
        return info

    resultados = await asyncio.gather(*(detalhar(h, p) for h, p in abertos.items()))
    resultados = sorted(resultados, key=lambda r: tuple(int(x) for x in r["host"].split(".")))
    return {"rede": str(net), "impressoras": resultados}
