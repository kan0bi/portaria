"""Geração de relatórios: CSV (Excel PT), tabela HTML para e-mail e PDF (A4 horizontal)."""
import csv
import html
import io
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .consultas import duracao, fmt_dh, linha_resumo
from .schemas import TIPOS_LABEL

COLUNAS_CSV = [
    ("id", "ID"),
    ("tipo", "Tipo"),
    ("estado", "Estado"),
    ("nome", "Nome / Condutor / Chave entregue a / Objeto"),
    ("categoria", "Categoria"),
    ("departamento", "Departamento / Sala"),
    ("empresa", "Empresa / Entidade"),
    ("documento", "Documento"),
    ("pessoa_visitar", "Pessoa a visitar"),
    ("matricula", "Matrícula (empresa)"),
    ("modelo", "Marca / Modelo"),
    ("matricula_pessoal", "Matrícula (pessoal)"),
    ("lugar", "Lugar estacionamento"),
    ("etiqueta", "Etiqueta"),
    ("telemovel", "Telemóvel"),
    ("encontrado_por", "Encontrado por"),
    ("entregue_a", "Entregue a (achados)"),
    ("km_saida", "Km saída"),
    ("km_entrada", "Km entrada"),
    ("km_percorridos", "Km percorridos"),
    ("destino", "Destino / Motivo"),
    ("chave", "Chave"),
    ("edificio", "Edifício"),
    ("observacoes", "Observações"),
    ("hora_inicio", "Início"),
    ("hora_fim", "Fim"),
    ("duracao", "Duração"),
    ("registado_por", "Registado por"),
    ("fechado_por_nome", "Baixa dada por"),
    ("turno_id", "Turno"),
]

COLUNAS_RESUMO = ["Tipo", "Nome", "Sala / Destino", "Matrícula", "Detalhes", "Início", "Fim", "Duração", "Estado", "Vigilante"]


def gerar_csv(registos: list[dict]) -> bytes:
    """CSV com separador ';' e BOM UTF-8 para abrir corretamente no Excel em português."""
    buffer = io.StringIO()
    escritor = csv.writer(buffer, delimiter=";", quoting=csv.QUOTE_MINIMAL)
    escritor.writerow([titulo for _, titulo in COLUNAS_CSV])
    for r in registos:
        extra = {
            "tipo": TIPOS_LABEL.get(r["tipo"], r["tipo"]),
            "estado": "Concluído" if r.get("hora_fim") else "Em curso",
            "km_percorridos": (
                r["km_entrada"] - r["km_saida"]
                if r.get("km_entrada") is not None and r.get("km_saida") is not None
                else ""
            ),
            "hora_inicio": fmt_dh(r.get("hora_inicio")),
            "hora_fim": fmt_dh(r.get("hora_fim")),
            "duracao": duracao(r.get("hora_inicio"), r.get("hora_fim")),
        }
        linha = []
        for chave, _ in COLUNAS_CSV:
            valor = extra[chave] if chave in extra else r.get(chave)
            linha.append("" if valor is None else valor)
        escritor.writerow(linha)
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


def gerar_html_email(registos: list[dict], titulo: str, descricao_filtros: str,
                     empresa: str, mensagem: str | None = None, incluir_tabela: bool = True) -> str:
    e = html.escape
    gerado = datetime.now().strftime("%d/%m/%Y %H:%M")
    ativos = sum(1 for r in registos if not r.get("hora_fim"))

    partes = [
        '<div style="font-family:Segoe UI,Arial,sans-serif;color:#1f2933;font-size:14px">',
        f'<h2 style="margin:0 0 4px;color:#1e4a55">{e(titulo)}</h2>',
        f'<div style="color:#52606d;margin-bottom:12px">{e(empresa)} · gerado em {gerado}</div>',
    ]
    if mensagem:
        partes.append(f'<p style="white-space:pre-line">{e(mensagem)}</p>')
    partes.append(
        f'<p style="background:#f0f4f8;padding:8px 12px;border-radius:6px">'
        f"<b>Filtros:</b> {e(descricao_filtros)}<br>"
        f"<b>Total:</b> {len(registos)} registo(s) · <b>Em curso:</b> {ativos} · "
        f"<b>Concluídos:</b> {len(registos) - ativos}</p>"
    )

    if incluir_tabela:
        if not registos:
            partes.append("<p><i>Sem registos para os filtros escolhidos.</i></p>")
        else:
            th = "padding:6px 8px;background:#1e4a55;color:#fff;text-align:left;font-size:12px;border:1px solid #1e4a55"
            partes.append('<table cellspacing="0" cellpadding="0" style="border-collapse:collapse;width:100%">')
            partes.append("<tr>" + "".join(f'<th style="{th}">{e(c)}</th>' for c in COLUNAS_RESUMO) + "</tr>")
            for i, r in enumerate(registos):
                linha = linha_resumo(r)
                fundo = "#ffffff" if i % 2 == 0 else "#f5f7fa"
                celulas = []
                for c in COLUNAS_RESUMO:
                    estilo = f"padding:5px 8px;border:1px solid #d9e2ec;font-size:12px;background:{fundo};vertical-align:top"
                    valor = e(linha[c])
                    if c == "Estado":
                        cor = "#1e7b34" if linha[c] == "Em curso" else "#52606d"
                        valor = f'<b style="color:{cor}">{valor}</b>'
                    celulas.append(f'<td style="{estilo}">{valor}</td>')
                partes.append("<tr>" + "".join(celulas) + "</tr>")
            partes.append("</table>")

    partes.append('<p style="color:#7b8a90;font-size:11px;margin-top:16px">'
                  "Mensagem automática do sistema de Portaria &amp; Receção.</p></div>")
    return "".join(partes)


def gerar_pdf(registos: list[dict], titulo: str, descricao_filtros: str, empresa: str) -> bytes:
    buffer = io.BytesIO()
    gerado = datetime.now().strftime("%d/%m/%Y %H:%M")

    def rodape(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#52606d"))
        canvas.drawString(12 * mm, 8 * mm, f"{empresa} · {titulo} · gerado em {gerado}")
        canvas.drawRightString(landscape(A4)[0] - 12 * mm, 8 * mm, f"Página {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buffer, pagesize=landscape(A4),
        leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=14 * mm,
        title=titulo, author=empresa,
    )
    estilos = getSampleStyleSheet()
    s_titulo = ParagraphStyle("t", parent=estilos["Title"], alignment=TA_LEFT, fontSize=16,
                              textColor=colors.HexColor("#1e4a55"), spaceAfter=2)
    s_sub = ParagraphStyle("s", parent=estilos["Normal"], fontSize=9, textColor=colors.HexColor("#52606d"))
    s_cel = ParagraphStyle("c", parent=estilos["Normal"], fontSize=7.5, leading=9)
    s_cab = ParagraphStyle("h", parent=s_cel, textColor=colors.white, fontName="Helvetica-Bold")

    e = html.escape
    ativos = sum(1 for r in registos if not r.get("hora_fim"))
    historia = [
        Paragraph(e(titulo), s_titulo),
        Paragraph(f"{e(empresa)} · {gerado}", s_sub),
        Paragraph(f"<b>Filtros:</b> {e(descricao_filtros)}", s_sub),
        Paragraph(f"<b>Total:</b> {len(registos)} · <b>Em curso:</b> {ativos} · "
                  f"<b>Concluídos:</b> {len(registos) - ativos}", s_sub),
        Spacer(1, 5 * mm),
    ]

    larguras_mm = [24, 34, 28, 32, 56, 23, 23, 15, 16, 22]
    dados = [[Paragraph(e(c), s_cab) for c in COLUNAS_RESUMO]]
    estilo_tabela = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e4a55")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#bcccdc")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    for i, r in enumerate(registos, start=1):
        linha = linha_resumo(r)
        dados.append([Paragraph(e(linha[c]), s_cel) for c in COLUNAS_RESUMO])
        if i % 2 == 0:
            estilo_tabela.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#f5f7fa")))
        if linha["Estado"] == "Em curso":
            estilo_tabela.append(("TEXTCOLOR", (-1, i), (-1, i), colors.HexColor("#1e7b34")))

    if registos:
        tabela = Table(dados, colWidths=[w * mm for w in larguras_mm], repeatRows=1)
        tabela.setStyle(TableStyle(estilo_tabela))
        historia.append(tabela)
    else:
        historia.append(Paragraph("<i>Sem registos para os filtros escolhidos.</i>", s_sub))

    doc.build(historia, onFirstPage=rodape, onLaterPages=rodape)
    return buffer.getvalue()
