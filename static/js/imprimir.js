/* Página de impressão: relatório A4 ou talão térmico (lista ou registo individual). */
"use strict";

const params = new URLSearchParams(location.search);
let formato = params.get("formato") || "a4";      // a4 | talao | talao58
const idRegisto = params.get("id");
const folha = document.getElementById("folha");

const TIPOS = {
  funcionario: { titulo: "Funcionário", inicio: "Entrada", fim: "Saída" },
  viatura: { titulo: "Viatura da frota", inicio: "Saída", fim: "Regresso" },
  visitante: { titulo: "Visitante", inicio: "Entrada", fim: "Saída" },
  troca: { titulo: "Troca de viatura", inicio: "Entrega", fim: "Retorno" },
  chave: { titulo: "Chave de sala", inicio: "Entrega", fim: "Devolução" },
};

function esc(v) {
  if (v === null || v === undefined) return "";
  return String(v).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
function pad(n) { return String(n).padStart(2, "0"); }
function fmtDH(t) {
  if (!t) return "—";
  const [d, h] = t.split(" ");
  const [a, m, dia] = d.split("-");
  return `${dia}/${m}/${a} ${h.slice(0, 5)}`;
}
function agora() {
  const d = new Date();
  return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function aplicarFormato() {
  document.body.className = formato === "a4" ? "a4" : (formato === "talao58" ? "talao l58" : "talao");
  const regra = formato === "a4"
    ? "@page { size: A4 portrait; margin: 12mm; }"
    : `@page { size: ${formato === "talao58" ? "58mm" : "80mm"} auto; margin: 2mm; }`;
  document.getElementById("estiloPagina").textContent = regra;
}

async function obter(url) {
  const r = await fetch(url);
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.detail || `Erro ${r.status}`);
  return d;
}

/* ------------------------------------------------------ relatório (lista) */
function renderA4(info, dados) {
  const colunas = ["Estado", "Tipo", "Nome", "Sala / Destino", "Matrícula", "Detalhes", "Início", "Fim", "Duração", "Vigilante"];
  const linhas = dados.linhas.map(l => `<tr>${colunas.map(c =>
    `<td class="${c === "Estado" && l[c] === "Em curso" ? "curso" : ""}">${esc(l[c])}</td>`).join("")}</tr>`).join("");
  folha.innerHTML = `
    <img src="/static/img/logo-escuro.png" alt="" style="height:16mm; float:right">
    <h1>${esc(dados.titulo)}</h1>
    <div class="sub"><b>${esc(info.empresa)}</b> · impresso em ${agora()}</div>
    <div class="sub"><b>Filtros:</b> ${esc(dados.descricao)}</div>
    <div class="sub"><b>Total:</b> ${dados.total} · <b>Em curso:</b> ${dados.em_curso} · <b>Concluídos:</b> ${dados.total - dados.em_curso}</div>
    ${dados.linhas.length ? `<table><thead><tr>${colunas.map(c => `<th>${c}</th>`).join("")}</tr></thead><tbody>${linhas}</tbody></table>`
      : `<div class="vazio">Sem registos para os filtros escolhidos.</div>`}
    <div class="assinaturas"><div>Vigilante</div><div>Visto</div></div>`;
}

function renderTalaoLista(info, dados) {
  folha.innerHTML = `
    <div class="centro"><img src="/static/img/logo-escuro.png" alt="${esc(info.empresa)}" style="width:34mm"></div>
    <div class="centro">${esc(dados.titulo)}</div>
    <div class="centro">${agora()}</div>
    <div class="sep"></div>
    <div>${esc(dados.descricao)}</div>
    <div>Total: ${dados.total} | Em curso: ${dados.em_curso}</div>
    <div class="sep"></div>
    ${dados.linhas.map(l => `
      <div class="item">
        <b>${esc(l.Nome)}</b> [${esc(l.Tipo)}]<br>
        ${l["Sala / Destino"] ? `${esc(l["Sala / Destino"])}<br>` : ""}
        ${l["Matrícula"] ? `${esc(l["Matrícula"])}<br>` : ""}
        ${esc(l["Início"])} → ${esc(l.Fim || "EM CURSO")}${l.Fim ? ` (${esc(l["Duração"])})` : ""}
      </div>`).join("") || `<div class="vazio">Sem registos.</div>`}
    <div class="sep"></div>
    <div class="centro">— fim —</div>`;
}

/* -------------------------------------------------- talão de um registo */
function renderTalaoRegisto(info, r) {
  const t = TIPOS[r.tipo];
  const linhas = [];
  const add = (rotulo, valor) => { if (valor !== null && valor !== undefined && valor !== "") linhas.push(`<div class="linha"><span>${rotulo}</span><b>${esc(valor)}</b></div>`); };

  if (r.tipo === "funcionario") {
    add("Departamento", r.departamento);
  } else if (r.tipo === "visitante") {
    add("Categoria", r.categoria);
    add("Empresa", r.empresa);
    add("Documento", r.documento);
    add("Visita", r.pessoa_visitar);
    add("Sala", r.departamento);
  } else if (r.tipo === "viatura") {
    add("Matrícula", r.matricula);
    add("Modelo", r.modelo);
    add("Destino", r.destino);
    add("Km saída", r.km_saida);
    add("Km entrada", r.km_entrada);
  } else if (r.tipo === "chave") {
    add("Edifício", r.edificio);
    add("Chave", r.chave);
    add("Sala", r.departamento);
    add("Entidade", r.empresa);
  } else if (r.tipo === "troca") {
    add("Viat. pessoal", r.matricula_pessoal);
    add("Lugar", r.lugar);
    add("Viat. empresa", r.matricula);
    add("Modelo", r.modelo);
    add("Km saída", r.km_saida);
    add("Km entrada", r.km_entrada);
  }

  folha.innerHTML = `
    <div class="centro"><img src="/static/img/logo-escuro.png" alt="${esc(info.empresa)}" style="width:34mm"></div>
    <div class="centro" style="margin-top:1mm">${esc(t.titulo).toUpperCase()}</div>
    <div class="sep"></div>
    <div class="grande">${esc(r.nome)}</div>
    ${r.tipo === "visitante" ? `<div class="centro">VISITANTE N.º ${r.id}</div>` : `<div class="centro">Registo n.º ${r.id}</div>`}
    <div class="sep"></div>
    ${linhas.join("")}
    <div class="sep"></div>
    <div class="linha"><span>${t.inicio}</span><b>${fmtDH(r.hora_inicio)}</b></div>
    <div class="linha"><span>${t.fim}</span><b>${r.hora_fim ? fmtDH(r.hora_fim) : "________"}</b></div>
    ${r.observacoes ? `<div class="sep"></div><div>Obs.: ${esc(r.observacoes)}</div>` : ""}
    ${r.registado_por ? `<div class="linha"><span>Vigilante</span><b>${esc(r.registado_por)}${r.registado_por_numero ? " n.º " + esc(r.registado_por_numero) : ""}</b></div>` : ""}
    <div class="sep"></div>
    ${r.tipo === "visitante" ? `<div class="centro">Devolva este talão na receção à saída.</div><br><div>Assinatura: _______________</div>` : ""}
    ${r.tipo === "troca" ? `<div>Assinatura técnico: __________</div>` : ""}
    ${r.tipo === "chave" ? `<br><div>Assinatura: _______________</div>` : ""}
    <div class="centro" style="margin-top:2mm">Impresso em ${agora()}</div>`;
}

async function carregar() {
  aplicarFormato();
  try {
    const info = await obter("/api/info");
    const eu = await fetch("/api/eu");
    if (eu.status === 401) throw new Error("Sessão terminada. Volte à aplicação e inicie sessão.");
    if (idRegisto) {
      if (formato === "a4") formato = "talao";
      aplicarFormato();
      renderTalaoRegisto(info, await obter(`/api/registos/${encodeURIComponent(idRegisto)}`));
    } else {
      const filtros = new URLSearchParams(params);
      filtros.delete("formato");
      filtros.delete("auto");
      const dados = await obter(`/api/resumo?${filtros.toString()}`);
      if (formato === "a4") renderA4(info, dados); else renderTalaoLista(info, dados);
    }
    if (params.get("auto") !== "0") setTimeout(() => window.print(), 400);
  } catch (e) {
    folha.innerHTML = `<p style="color:#b42318">⚠️ ${esc(e.message)}</p>`;
  }
}

function mudar(novo) {
  formato = novo;
  params.set("formato", novo);
  params.set("auto", "0");
  history.replaceState(null, "", `?${params.toString()}`);
  carregar();
}
document.getElementById("btnA4").onclick = () => mudar("a4");
if (idRegisto) document.getElementById("btnA4").style.display = "none";
document.getElementById("btn80").onclick = () => mudar("talao");
document.getElementById("btn58").onclick = () => mudar("talao58");
carregar();
