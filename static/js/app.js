/* Portaria & Receção — frontend (JavaScript simples, sem bibliotecas externas) */
"use strict";

/* ================================================================ utilitários */
const $ = (sel, raiz = document) => raiz.querySelector(sel);
const $$ = (sel, raiz = document) => Array.from(raiz.querySelectorAll(sel));

function esc(v) {
  if (v === null || v === undefined) return "";
  return String(v).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

function toast(mensagem, tipo = "") {
  const el = document.createElement("div");
  el.className = `toast ${tipo}`;
  el.textContent = mensagem;
  $("#toasts").appendChild(el);
  setTimeout(() => el.remove(), tipo === "erro" ? 7000 : 4000);
}

const estado = {
  info: { empresa: "Portaria" },
  eu: null,
  ativos: [],
  filtroAtivos: { q: "", tipo: "" },
  historico: { pagina: 0, limite: 50, total: 0 },
  modelos: [],
};
const ehAdmin = () => estado.eu && estado.eu.perfil === "admin";
const numVig = u => (u && (u.numero_vigilante || u.numero)) || "";

class ErroApi extends Error { constructor(msg, status) { super(msg); this.status = status; } }

async function api(metodo, url, corpo, { silencioso401 = false } = {}) {
  const opcoes = { method: metodo, headers: {}, credentials: "same-origin" };
  if (corpo !== undefined) { opcoes.headers["Content-Type"] = "application/json"; opcoes.body = JSON.stringify(corpo); }
  let resposta;
  try { resposta = await fetch(url, opcoes); }
  catch (e) { throw new ErroApi("Sem ligação ao servidor. Verifique a rede.", 0); }
  let dados = null;
  try { dados = await resposta.json(); } catch (e) { /* sem corpo */ }
  if (!resposta.ok) {
    let detalhe = dados && dados.detail;
    if (Array.isArray(detalhe)) detalhe = detalhe.map(d => d.msg).join("; ");
    if (resposta.status === 401 && !silencioso401 && !url.endsWith("/api/login")) sessaoTerminada();
    throw new ErroApi(detalhe || `Erro ${resposta.status}`, resposta.status);
  }
  return dados;
}

/* --------------------------------------------------------------- datas */
const pad = n => String(n).padStart(2, "0");
const isoData = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
function paraDate(t) {
  if (!t) return null;
  const [d, h = "00:00:00"] = t.split(" ");
  const [a, m, dia] = d.split("-").map(Number);
  const [hh, mm, ss = 0] = h.split(":").map(Number);
  return new Date(a, m - 1, dia, hh, mm, ss);
}
const hm = d => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
function fmtDH(t) {
  const d = paraDate(t);
  return d ? `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()} ${hm(d)}` : "";
}
function fmtHora(t) {
  const d = paraDate(t);
  if (!d) return "";
  return isoData(d) === isoData(new Date()) ? hm(d) : `${pad(d.getDate())}/${pad(d.getMonth() + 1)} ${hm(d)}`;
}
function duracao(inicio, fim) {
  const a = paraDate(inicio);
  if (!a) return "";
  const b = fim ? paraDate(fim) : new Date();
  let m = Math.max(0, Math.floor((b - a) / 60000));
  const dias = Math.floor(m / 1440); m -= dias * 1440;
  const h = Math.floor(m / 60), mi = m % 60;
  if (dias) return `${dias}d ${h}h${pad(mi)}`;
  return h ? `${h}h${pad(mi)}` : `${mi} min`;
}
const isoAgora = () => { const d = new Date(); return `${isoData(d)} ${hm(d)}:${pad(d.getSeconds())}`; };
const paraLocal = t => (t ? t.slice(0, 16).replace(" ", "T") : "");
function periodo(nome) {
  const hoje = new Date(), r = { data_inicio: "", data_fim: "" };
  if (nome === "hoje") r.data_inicio = r.data_fim = isoData(hoje);
  else if (nome === "ontem") { const d = new Date(); d.setDate(d.getDate() - 1); r.data_inicio = r.data_fim = isoData(d); }
  else if (nome === "7dias") { const d = new Date(); d.setDate(d.getDate() - 6); r.data_inicio = isoData(d); r.data_fim = isoData(hoje); }
  else if (nome === "mes") { r.data_inicio = isoData(new Date(hoje.getFullYear(), hoje.getMonth(), 1)); r.data_fim = isoData(hoje); }
  else if (nome === "mes_anterior") {
    r.data_inicio = isoData(new Date(hoje.getFullYear(), hoje.getMonth() - 1, 1));
    r.data_fim = isoData(new Date(hoje.getFullYear(), hoje.getMonth(), 0));
  }
  return r;
}
function normalizarMatricula(v) {
  if (!v) return "";
  let m = v.toUpperCase().replace(/[\s._]/g, "");
  const a = m.replace(/[^A-Z0-9]/g, "");
  if (a.length === 6 && !m.includes("-")) m = `${a.slice(0, 2)}-${a.slice(2, 4)}-${a.slice(4, 6)}`;
  return m;
}
const mat = v => (v ? `<span class="mat"><span>${esc(v)}</span></span>` : "—");
const iniciais = nome => (nome || "?").split(/\s+/).filter(Boolean).map(p => p[0]).slice(0, 2).join("").toUpperCase();

/* ================================================================== ícones */
const SVG = p => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
const ICONES = {
  funcionario: SVG('<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>'),
  viatura: SVG('<path d="M5 16V11l2-5h10l2 5v5"/><path d="M3 16h18v3H3z"/><circle cx="7.5" cy="19" r="1.5"/><circle cx="16.5" cy="19" r="1.5"/><path d="M5 11h14"/>'),
  visitante: SVG('<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="11" r="2.2"/><path d="M5.8 16c.6-1.6 1.8-2.4 3.2-2.4s2.6.8 3.2 2.4"/><path d="M15 10h3M15 13h3"/>'),
  troca: SVG('<path d="M4 8h13l-3-3"/><path d="M20 16H7l3 3"/>'),
  talao: SVG('<path d="M6 3h12v18l-2-1.5-2 1.5-2-1.5-2 1.5-2-1.5L6 21z"/><path d="M9 8h6M9 12h6"/>'),
  editar: SVG('<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M14 6l4 4"/>'),
  certo: SVG('<path d="M5 12.5l4.5 4.5L19 7.5"/>'),
  chave: SVG('<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M16 7l3 3M14 9l2 2"/>'),
  mapa: SVG('<path d="M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3z"/><path d="M9 3v15M15 6v15"/>'),
  achado: SVG('<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5.5 5.5"/><path d="M8.5 8.8a2.2 2.2 0 1 1 3 2c-.6.3-1 .8-1 1.4"/><path d="M10.5 14.3v.01"/>'),
};

/* ========================================================= os 4 tipos */
const TIPOS = {
  funcionario: {
    titulo: "Funcionário", curto: "Funcionário", cor: "var(--funcionario)", tecla: "F1",
    inicio: "Entrada", fim: "Saída", acaoAbrir: "Registar entrada", acaoFechar: "Registar saída",
    estadoAtivo: "No interior", contagem: "no interior",
    campos: [
      { n: "nome", l: "Nome", req: true, dl: "funcionarios", largo: true },
      { n: "departamento", l: "Sala/Departamento", dl: "departamento" },
      { n: "empresa", l: "Empresa", dl: "empresa" },
      { n: "observacoes", l: "Observações", t: "textarea", largo: true },
    ],
  },
  viatura: {
    titulo: "Viatura da frota", curto: "Viatura", cor: "var(--viatura)", tecla: "F2",
    inicio: "Saída", fim: "Regresso", acaoAbrir: "Registar saída da viatura", acaoFechar: "Registar regresso",
    estadoAtivo: "Viatura fora", contagem: "fora",
    campos: [
      { n: "matricula", l: "Matrícula", req: true, t: "frota" },
      { n: "modelo", l: "Marca e modelo", dl: "modelo" },
      { n: "nome", l: "Condutor", req: true, dl: "nome" },
      { n: "km_saida", l: "Km à saída", t: "number" },
      { n: "destino", l: "Destino ou motivo", dl: "destino", largo: true },
      { n: "observacoes", l: "Observações", t: "textarea", largo: true },
    ],
  },
  visitante: {
    titulo: "Cliente, freelancer ou visitante", curto: "Visitante", cor: "var(--visitante)", tecla: "F3",
    inicio: "Entrada", fim: "Saída", acaoAbrir: "Registar entrada", acaoFechar: "Registar saída",
    estadoAtivo: "No interior", contagem: "no interior",
    campos: [
      { n: "nome", l: "Nome", req: true, dl: "nome" },
      { n: "categoria", l: "Categoria", t: "select", opcoes: ["Visitante", "Cliente", "Freelancer", "Fornecedor", "Outro"] },
      { n: "empresa", l: "Empresa ou entidade", dl: "empresa" },
      { n: "documento", l: "Documento (CC, BI ou NIF)", ajuda: "opcional" },
      { n: "pessoa_visitar", l: "Pessoa a visitar", dl: "pessoa_visitar" },
      { n: "departamento", l: "Sala de destino", dl: "departamento" },
      { n: "observacoes", l: "Observações", t: "textarea", largo: true },
    ],
  },
  troca: {
    titulo: "Viatura pessoal", curto: "Viatura pessoal", cor: "var(--troca)", tecla: "F3",
    inicio: "Entrega", fim: "Retorno", acaoAbrir: "Registar viatura pessoal", acaoFechar: "Registar retorno",
    estadoAtivo: "Carro no parque", contagem: "no parque",
    campos: [
      { n: "nome", l: "Nome", req: true, dl: "nome" },
      { n: "telemovel", l: "Telemóvel", req: true, t: "tel", ph: "ex.: 912 345 678" },
      { n: "matricula_pessoal", l: "Matrícula da viatura pessoal", req: true, dl: "matricula_pessoal", mat: true },
      { n: "etiqueta", l: "N.º da etiqueta" },
      { n: "lugar", l: "Lugar de estacionamento" },
      { n: "matricula", l: "Matrícula da viatura da empresa", ajuda: "opcional", t: "frota" },
      { n: "modelo", l: "Marca e modelo da viatura da empresa", dl: "modelo" },
      { n: "km_saida", l: "Km à saída", t: "number" },
      { n: "observacoes", l: "Observações", t: "textarea", largo: true },
    ],
  },
  chave: {
    titulo: "Chave de sala", curto: "Chave", cor: "var(--chave)", tecla: "",
    inicio: "Entrega", fim: "Devolução", acaoAbrir: "Entregar chave", acaoFechar: "Registar devolução",
    estadoAtivo: "Chave entregue", contagem: "entregues",
    campos: [
      { n: "edificio_id", l: "Edifício", req: true, t: "edificio" },
      { n: "chave", l: "Chave", req: true, t: "chave" },
      { n: "departamento", l: "Sala", dl: "departamento" },
      { n: "nome", l: "Entregue a", req: true, dl: "nome" },
      { n: "empresa", l: "Departamento ou empresa", dl: "empresa", ajuda: "opcional" },
      { n: "observacoes", l: "Observações", t: "textarea", largo: true },
    ],
  },
};
TIPOS.achado = {
  titulo: "Perdidos e achados", curto: "Achado", cor: "var(--achado)", tecla: "F4",
  inicio: "Encontrado", fim: "Entregue", acaoAbrir: "Registar objeto encontrado", acaoFechar: "Registar entrega",
  estadoAtivo: "Por entregar", contagem: "por entregar",
  campos: [
    { n: "nome", l: "Objeto encontrado", req: true, largo: true, ph: "ex.: carteira castanha, telemóvel, chaves de casa" },
    { n: "categoria", l: "Onde foi encontrado", t: "select", opcoes: ["Sala", "Viatura", "Estúdio", "Outro"] },
    { n: "departamento", l: "Sala, estúdio ou local", dl: "departamento" },
    { n: "matricula", l: "Matrícula da viatura", ajuda: "se foi numa viatura", mat: true },
    { n: "encontrado_por", l: "Encontrado por", dl: "nome" },
    { n: "observacoes", l: "Observações", t: "textarea", largo: true, ph: "ex.: guardado na gaveta 2 da receção" },
  ],
};
const SUBTITULO = { funcionario: "Entrada", viatura: "", visitante: "Entrada", troca: "", chave: "Entregar chave", achado: "Objeto encontrado" };
/* tipos com botão no painel (os visitantes saíram do painel; os registos antigos continuam no histórico) */
const TIPOS_PAINEL = ["funcionario", "viatura", "chave", "troca", "achado"];
const TITULO_ACAO = { funcionario: "Funcionário", viatura: "Viatura da frota", visitante: "Visitante", troca: "Viaturas pessoais", chave: "Chave de sala", achado: "Perdidos & Achados" };
const chaveMini = (c, cor) => (c ? `<span class="chave-mini${cor ? " com-cor" : ""}" style="${cor ? varsCor(cor) : ""}">${esc(c)}</span>` : "—");

function badgeEstado(r) {
  return r.hora_fim ? `<span class="estado fim">Concluído</span>` : `<span class="estado curso">${esc(TIPOS[r.tipo].estadoAtivo)}</span>`;
}
function detalheTexto(r, { semSala = false } = {}) {
  const p = [];
  if (r.tipo === "funcionario") { if (r.departamento && !semSala) p.push(r.departamento); if (r.empresa) p.push(r.empresa); }
  else if (r.tipo === "viatura") {
    if (r.modelo) p.push(r.modelo);
    if (r.destino && !semSala) p.push(`destino ${r.destino}`);
    if (r.km_saida != null) p.push(r.km_entrada != null ? `${r.km_saida} → ${r.km_entrada} km (${r.km_entrada - r.km_saida} km)` : `${r.km_saida} km à saída`);
  } else if (r.tipo === "visitante") {
    if (r.categoria) p.push(r.categoria);
    if (r.empresa) p.push(r.empresa);
    if (r.pessoa_visitar) p.push(`visita ${r.pessoa_visitar}`);
    if (r.departamento && !semSala) p.push(r.departamento);
    if (r.documento) p.push(`doc. ${r.documento}`);
  } else if (r.tipo === "chave") {
    if (r.departamento && !semSala) p.push(r.departamento);
    if (r.empresa) p.push(r.empresa);
  } else if (r.tipo === "achado") {
    if (r.categoria) p.push(`encontrado em: ${r.categoria}`);
    if (r.departamento && !semSala) p.push(r.departamento);
    if (r.matricula) p.push(r.matricula);
    if (r.encontrado_por) p.push(`por ${r.encontrado_por}`);
    if (r.entregue_a) p.push(`entregue a ${r.entregue_a}`);
  } else if (r.tipo === "troca") {
    if (r.telemovel) p.push(`tlm. ${r.telemovel}`);
    if (r.lugar) p.push(`lugar ${r.lugar}`);
    if (r.modelo) p.push(r.modelo);
    if (r.km_saida != null) p.push(r.km_entrada != null ? `${r.km_saida} → ${r.km_entrada} km` : `${r.km_saida} km à saída`);
  }
  if (r.observacoes) p.push(r.observacoes);
  if (r.hora_original) p.push(`hora corrigida${r.hora_corrigida_por_nome ? ` por ${r.hora_corrigida_por_nome}` : ""} (registada às ${fmtHora(r.hora_original)})`);
  return p.map(esc).join(", ");
}

/* ================================================================= ecrãs */
function mostrarEcra(nome) {
  for (const id of ["ecraEntrar", "ecraPassword", "ecraTurno", "app"]) $(`#${id}`).classList.toggle("hidden", id !== nome);
}

let avisoSessao = false;
function sessaoTerminada() {
  estado.eu = null;
  mostrarEcra("ecraEntrar");
  if (!avisoSessao) { avisoSessao = true; setTimeout(() => (avisoSessao = false), 3000); }
  setTimeout(() => $("#formEntrar").numero.focus(), 50);
}

async function rotear() {
  try { estado.eu = await api("GET", "/api/eu", undefined, { silencioso401: true }); }
  catch (e) { mostrarEcra("ecraEntrar"); setTimeout(() => $("#formEntrar").numero.focus(), 50); return; }
  const eu = estado.eu;
  if (eu.mudar_password) { mostrarEcra("ecraPassword"); setTimeout(() => $("#formPasswordInicial").atual.focus(), 50); return; }
  if (!eu.turno && !ehAdmin()) { await mostrarInicioTurno(); return; }   // a administração não faz turnos
  entrarNaApp();
}

async function mostrarInicioTurno() {
  const eu = estado.eu;
  const h = new Date().getHours();
  $("#saudacao").textContent = `${h < 13 ? "Bom dia" : h < 20 ? "Boa tarde" : "Boa noite"}, ${eu.nome.split(" ")[0]}`;
  $("#saudacaoSub").textContent = `Vigilante n.º ${numVig(eu)}. Inicie o turno para começar a registar.`;
  $("#passagemTurno").innerHTML = "";
  mostrarEcra("ecraTurno");
  try {
    const p = await api("GET", "/api/turnos/passagem");
    let html = "";
    if (p.anterior && p.anterior.notas_fim) {
      html += `<div class="passagem"><b>Passagem de turno de ${esc(p.anterior.vigilante)}, ${esc(fmtDH(p.anterior.fim))}</b><p>${esc(p.anterior.notas_fim)}</p></div>`;
    }
    if (p.abertos_outros.length) {
      html += `<div class="passagem"><b>Turnos ainda abertos</b><p>${p.abertos_outros.map(t => `${esc(t.vigilante)} (n.º ${esc(t.numero)}) desde ${esc(fmtDH(t.inicio))}`).join("\n")}</p></div>`;
    }
    if (p.em_curso) html += `<p class="subtil" style="margin-top:0">Há <b>${p.em_curso}</b> registo(s) em curso deixados pelos turnos anteriores.</p>`;
    $("#passagemTurno").innerHTML = html;
  } catch (e) { /* informação opcional */ }
  setTimeout(() => $("#btnIniciarTurno").focus(), 50);
}

function entrarNaApp() {
  mostrarEcra("app");
  $$(".so-admin").forEach(el => el.classList.toggle("hidden", !ehAdmin()));
  $$('[data-periodo="turno"]').forEach(el => el.classList.toggle("hidden", ehAdmin()));
  atualizarCartaoTurno();
  carregarSugestoes();
  carregarPainel();
  correio.contagem = null;
  verificarCorreio();
  verificarNotas();
  carregarEdificios();
  if (ehAdmin()) api("GET", "/api/definicoes").then(c => {
    estado.destinatariosPadrao = c.email_destinatarios || "";
    if (!$("#formEmail").destinatarios.value) $("#formEmail").destinatarios.value = estado.destinatariosPadrao;
  }).catch(() => {});
  const inicial = location.hash.replace("#", "");
  mudarVista(["chaves", "email", "historico", "relatorios", "admin"].includes(inicial) && (!["admin", "relatorios"].includes(inicial) || ehAdmin()) ? inicial : "painel");
}

function atualizarCartaoTurno() {
  const eu = estado.eu;
  if (!eu) return;
  $("#iniciais").textContent = iniciais(eu.nome);
  $("#nomeUtilizador").textContent = eu.nome;
  $("#numeroUtilizador").textContent = eu.perfil === "admin" ? `Administração · ${eu.numero}` : `Vigilante n.º ${numVig(eu)}`;
  $("#btnTerminarTurno").classList.toggle("hidden", eu.perfil === "admin");
  if (eu.perfil === "admin") {
    $("#estadoTurno").textContent = "Acesso total. A administração não faz turnos.";
  } else if (eu.turno) {
    $("#estadoTurno").innerHTML = `Turno desde ${esc(fmtHora(eu.turno.inicio))}<br><span class="num">${duracao(eu.turno.inicio)}</span> de serviço`;
    $("#btnTerminarTurno").textContent = "Terminar turno";
  } else {
    $("#estadoTurno").textContent = "Sem turno iniciado.";
    $("#btnTerminarTurno").textContent = "Iniciar turno";
  }
}

/* ================================================================= relógio */
function atualizarRelogio() {
  const d = new Date();
  let data = d.toLocaleDateString("pt-PT", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  data = data.charAt(0).toUpperCase() + data.slice(1);
  $$(".js-relogio").forEach(el => (el.textContent = `${hm(d)}:${pad(d.getSeconds())}`));
  $$(".js-relogio-grande").forEach(el => (el.innerHTML = `${hm(d)}<span class="seg">:${pad(d.getSeconds())}</span>`));
  $$(".js-data").forEach(el => (el.textContent = data));
  if (d.getSeconds() === 0) atualizarCartaoTurno();
}

/* =============================================================== navegação */
const TITULOS = { painel: "Painel", chaves: "Chaves", email: "E-mail", notas: "Notas", historico: "Histórico", relatorios: "Relatórios e e-mail", admin: "Administração" };
function mudarVista(nome) {
  if (["admin", "relatorios"].includes(nome) && !ehAdmin()) nome = "painel";
  $$("#navegacao button").forEach(b => b.classList.toggle("ativo", b.dataset.vista === nome));
  $$(".vista").forEach(s => s.classList.toggle("ativa", s.id === `vista-${nome}`));
  $("#tituloVista").textContent = TITULOS[nome];
  if (nome === "historico") carregarHistorico();
  if (nome === "chaves") carregarChaves();
  if (nome === "email") carregarEmails();
  if (nome === "notas") carregarNotas(true);
  if (nome === "relatorios") { carregarModelosVigilante(); atualizarPrevisualizacao(); }
  if (nome === "admin") mudarSubAdmin($("#subAdmin .ativo").dataset.sub);
  history.replaceState(null, "", `#${nome}`);
}

/* ============================================================== sugestões */
async function carregarSugestoes() {
  try {
    const s = await api("GET", "/api/sugestoes");
    for (const [campo, valores] of Object.entries(s)) {
      const dl = $(`#dl-${campo}`);
      if (dl) dl.innerHTML = valores.map(v => `<option value="${esc(v)}">`).join("");
    }
    const nomes = [...new Set([...(s.funcionarios || []), ...(s.nome || [])])];
    $("#dl-funcionarios").innerHTML = nomes.map(v => `<option value="${esc(v)}">`).join("");
    const todas = [...new Set([...(s.matricula || []), ...(s.matricula_pessoal || [])])];
    $("#dl-matriculas").innerHTML = todas.map(v => `<option value="${esc(v)}">`).join("");
  } catch (e) { /* opcional */ }
  await carregarFrota();
  try { estado.funcionarios = await api("GET", "/api/funcionarios"); } catch (e) { estado.funcionarios = estado.funcionarios || []; }
}
const semAcentos = t => (t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
const funcionarioPorNome = nome => (estado.funcionarios || []).find(f => f.ativo && semAcentos(f.nome) === semAcentos(nome));

async function carregarFrota() {
  try { estado.frota = await api("GET", "/api/viaturas"); } catch (e) { estado.frota = estado.frota || []; return; }
  // a lista de matrículas mostra também o modelo de cada viatura
  $("#dl-matricula").innerHTML = estado.frota.filter(v => v.ativa)
    .map(v => `<option value="${esc(v.matricula)}">${esc([v.modelo, v.fora_com ? `fora com ${v.fora_com}` : ""].filter(Boolean).join(", "))}</option>`).join("");
}
const semHifens = v => (v || "").toUpperCase().replace(/[^A-Z0-9]/g, "");
function viaturaDaFrota(matricula) {
  const m = semHifens(matricula);
  return m ? (estado.frota || []).find(v => semHifens(v.matricula) === m) : null;
}

/* ================================================================== painel */
async function carregarPainel() {
  if (!estado.eu) return;
  try {
    const d = await api("GET", "/api/painel");
    estado.ativos = d.ativos;
    renderRegua(d.regua);
    renderAcoes(d.contagem);
    renderAtivos();
  } catch (e) {
    if (e.status !== 401) $("#listaAtivos").innerHTML = `<div class="livro-vazio"><b>Não foi possível atualizar</b>${esc(e.message)}</div>`;
  }
}

function renderRegua(r) {
  const inicio = paraDate(r.inicio), agora = paraDate(r.agora);
  let fim = new Date(Math.max(inicio.getTime() + 8 * 3600e3, agora.getTime() + 45 * 60e3));
  fim.setMinutes(0, 0, 0); fim = new Date(fim.getTime() + 3600e3);
  const total = fim - inicio;
  const pos = d => Math.min(100, Math.max(0, ((d - inicio) / total) * 100));
  const horas = Math.ceil(total / 3600e3);
  const passo = horas > 16 ? 3 : horas > 10 ? 2 : 1;

  let marcasHora = "";
  const h0 = new Date(inicio); h0.setMinutes(0, 0, 0);
  for (let t = new Date(h0.getTime() + 3600e3); t <= fim; t = new Date(t.getTime() + 3600e3)) {
    if (t.getHours() % passo) continue;
    marcasHora += `<div class="regua-hora" style="left:${pos(t)}%"><span>${pad(t.getHours())}h</span></div>`;
  }
  const abre = r.eventos.filter(e => e.acao === "abre"), fecha = r.eventos.filter(e => e.acao === "fecha");
  const marcas = r.eventos.map(e => {
    const t = TIPOS[e.tipo];
    const acao = e.acao === "abre" ? t.inicio : t.fim;
    return `<div class="regua-marca ${e.acao}" style="left:${pos(paraDate(e.hora))}%; background:${t.cor}" title="${esc(fmtHora(e.hora))}, ${esc(acao)}: ${esc(e.nome)}"></div>`;
  }).join("");
  const titulo = r.do_turno
    ? `Turno de <b>${esc(estado.eu.nome)}</b>, desde as ${hm(inicio)}`
    : `<b>Últimas 8 horas</b>${ehAdmin() ? "" : ' <span class="subtil">(sem turno iniciado)</span>'}`;

  $("#regua").innerHTML = `
    <div class="regua-topo">
      <div>${titulo}</div>
      <div class="totais">
        <span><span class="num">${abre.length}</span>registos abertos</span>
        <span><span class="num">${fecha.length}</span>saídas e regressos</span>
      </div>
    </div>
    <div class="regua-pista" role="img" aria-label="Linha do turno: ${abre.length} registos abertos e ${fecha.length} saídas desde as ${hm(inicio)}">
      <div class="regua-eixo"></div>
      <div class="regua-passado" style="width:${pos(agora)}%"></div>
      ${marcasHora}${marcas}
      <div class="regua-agora" style="left:${pos(agora)}%"><span>${hm(agora)}</span></div>
    </div>
    <div class="regua-legenda">
      ${TIPOS_PAINEL.map(k => TIPOS[k]).map(t => `<span><i style="background:${t.cor}"></i>${esc(t.curto)}</span>`).join("")}
      <span><i style="background:var(--tinta-3)"></i>Saídas e regressos (por baixo da linha)</span>
    </div>`;
}

function renderAcoes(contagem) {
  $("#acoesRegisto").innerHTML = TIPOS_PAINEL.map(k => [k, TIPOS[k]]).map(([k, t]) => `
    <button class="acao" style="--cor:${t.cor}" data-novo="${k}">
      <span class="ico">${ICONES[k]}</span>
      <span><b>${TITULO_ACAO[k]}</b><span>${SUBTITULO[k]}${t.tecla ? `<kbd>${t.tecla}</kbd>` : ""}</span></span>
      <span class="contagem"><span class="num">${contagem[k] || 0}</span><small>${t.contagem}</small></span>
    </button>`).join("");
}

/* ========================================================= mapa das instalações */
async function abrirMapa() {
  let eds = [];
  try { eds = await api("GET", "/api/edificios"); } catch (e) { /* a legenda é opcional */ }
  const legenda = eds.filter(e => e.nome !== "Chaves Várias").map(e => `
    <li><span class="amostra" style="background:${e.cor}"></span><b>${esc(e.nome)}</b>${e.descricao ? `<span>${esc(e.descricao)}</span>` : ""}</li>`).join("");
  // se estava minimizado, volta a abrir tal como estava (mesma vista)
  if (!$("#jmCorpo").innerHTML) $("#jmCorpo").innerHTML = `
    <iframe class="mapa-3d" src="/mapa" title="Mapa 3D das instalações, com os edifícios e os balões de informação"></iframe>
    ${legenda ? `<ul class="legenda-mapa">${legenda}</ul>` : ""}`;
  $("#mapaMinimizado").classList.add("hidden");
  $("#janelaMapa").classList.remove("hidden");
}
function minimizarMapa() {
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  $("#janelaMapa").classList.add("hidden");
  $("#mapaMinimizado").classList.remove("hidden");
}
function fecharMapa() {
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  $("#janelaMapa").classList.add("hidden");
  $("#mapaMinimizado").classList.add("hidden");
  $("#jmCaixa").classList.remove("cheio");
  $("#jmCorpo").innerHTML = "";
}
const ehPdf = a => (a.tipo || "").toLowerCase() === "application/pdf" || /\.pdf$/i.test(a.nome || "");
function abrirPdf(id, nome) {
  $("#jpTitulo").textContent = nome;
  $("#jpTitulo").title = nome;
  $("#jpDescarregar").href = `/api/emails/anexos/${id}`;
  $("#jpDescarregar").setAttribute("download", nome);
  $("#jpCorpo").innerHTML = `<iframe src="/api/emails/anexos/${id}?ver=1#toolbar=0&navpanes=0&view=FitH" title="${esc(nome)}"></iframe>`;
  $("#janelaPdf").classList.remove("hidden");
}
function fecharPdf() {
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  $("#janelaPdf").classList.add("hidden");
  $("#jpCaixa").classList.remove("cheio");
  $("#jpCorpo").innerHTML = "";
}
function alternarCheioPdf() {
  const caixa = $("#jpCaixa");
  if (document.fullscreenElement) { document.exitFullscreen().catch(() => {}); return; }
  if (caixa.requestFullscreen) caixa.requestFullscreen().catch(() => caixa.classList.toggle("cheio"));
  else caixa.classList.toggle("cheio");
}
function alternarEcraInteiro() {
  const caixa = $("#jmCaixa");
  if (document.fullscreenElement) { document.exitFullscreen().catch(() => {}); return; }
  if (caixa.requestFullscreen) caixa.requestFullscreen().catch(() => caixa.classList.toggle("cheio"));
  else caixa.classList.toggle("cheio");
}
document.addEventListener("fullscreenchange", () => {
  const cheio = document.fullscreenElement === $("#jmCaixa");
  $("#jmCaixa").classList.toggle("cheio", cheio);
  const cheioPdf = document.fullscreenElement === $("#jpCaixa");
  $("#jpCaixa").classList.toggle("cheio", cheioPdf);
  $("#jpCheio").title = $("#jpCheio").ariaLabel = cheioPdf ? "Sair do ecrã inteiro" : "Ecrã inteiro";
  $("#jmCheio").title = $("#jmCheio").ariaLabel = cheio ? "Sair do ecrã inteiro" : "Ecrã inteiro";
});

function textoPesquisavel(r) {
  return [r.nome, r.departamento, r.empresa, r.pessoa_visitar, r.matricula, r.matricula_pessoal,
    (r.matricula || "").replace(/-/g, ""), (r.matricula_pessoal || "").replace(/-/g, ""),
    r.modelo, r.destino, r.lugar, r.etiqueta, r.telemovel, r.encontrado_por, r.entregue_a, r.documento, r.categoria, r.chave, r.observacoes]
    .filter(Boolean).join(" ").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

function renderAtivos() {
  const { q, tipo } = estado.filtroAtivos;
  const termos = q.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().split(/\s+/).filter(Boolean);
  const lista = estado.ativos.filter(r => (!tipo || r.tipo === tipo) && termos.every(t => textoPesquisavel(r).includes(t)));
  $("#contadorAtivos").textContent = lista.length;
  if (!lista.length) {
    $("#listaAtivos").innerHTML = estado.ativos.length
      ? `<div class="livro-vazio"><b>Sem resultados</b>Nenhum registo em curso corresponde à pesquisa.</div>`
      : `<div class="livro-vazio"><b>Ninguém no interior</b>Use os botões acima para registar uma entrada ou saída de viatura.</div>`;
    return;
  }
  $("#listaAtivos").innerHTML = lista.map(linhaLivro).join("");
}

function linhaLivro(r) {
  const t = TIPOS[r.tipo];
  let placas = "";
  if (r.tipo === "viatura") placas = `<div>${mat(r.matricula)}</div>`;
  if (r.tipo === "troca") placas = `${r.matricula ? `<div>${mat(r.matricula)} frota</div>` : ""}<div>${mat(r.matricula_pessoal)} no parque</div>${r.etiqueta ? `<div><span class="etq">Etiqueta ${esc(r.etiqueta)}</span></div>` : ""}`;
  if (r.tipo === "chave") placas = `<div>${chaveMini(r.chave, r.chave_cor)} ${r.edificio ? `<span class="ed-nome" style="${varsCor(r.chave_cor)}">${esc(r.edificio)}</span>` : "chave"}</div>`;
  return `
    <div class="linha-livro" style="--cor:${t.cor}">
      <div class="faixa"></div>
      <div class="quando${ehAdmin() && r.hora_original ? " hora-alterada" : ""}"${ehAdmin() && r.hora_original ? ` title="${esc(`Hora alterada ${correcoesDe(r).length} vez(es):\n` + correcoesDe(r).map(textoCorrecao).join("\n"))}"` : ""}><span class="num">${esc(fmtHora(r.hora_inicio))}${r.tipo === "viatura" ? "" : `<button class="lapis-hora" data-hora="${r.id}" title="Corrigir a hora de ${esc(t.inicio.toLowerCase())}" aria-label="Corrigir a hora de ${esc(t.inicio.toLowerCase())}">${ICONES.editar}</button>`}</span><small>há ${duracao(r.hora_inicio)}${r.hora_original && !ehAdmin() ? " · corrigida" : ""}</small>${ehAdmin() ? marcaAlterada(r) : ""}</div>
      <div class="quem"><b>${esc(r.nome)}</b><span class="tipo">${esc(t.curto)}</span><div class="det">${detalheTexto(r) || "&nbsp;"}</div></div>
      <div class="placas">${placas}</div>
      <div class="botoes">
        <button class="btn saida" data-fechar="${r.id}">${ICONES.certo}${esc(t.acaoFechar)}</button>
        ${ehAdmin() ? `<button class="btn icone" title="Editar" aria-label="Editar" data-editar="${r.id}">${ICONES.editar}</button>` : ""}
      </div>
    </div>`;
}

/* Junta o texto de cada rótulo (nome, *, ajuda) num só bloco, antes do campo. */
function arrumarRotulos(raiz = document) {
  $$("label.campo", raiz).forEach(label => {
    if (label.querySelector(":scope > .rotulo")) return;
    const campo = label.querySelector("input, select, textarea");
    const nos = [];
    for (const n of Array.from(label.childNodes)) { if (n === campo) break; nos.push(n); }
    if (!nos.some(n => n.textContent.trim())) return;
    const span = document.createElement("span");
    span.className = "rotulo";
    nos.forEach(n => span.appendChild(n));
    label.insertBefore(span, label.firstChild);
  });
}

/* =================================================================== modal */
function abrirModal(titulo, html, { estreita = false, cor = "" } = {}) {
  $("#modalTitulo").innerHTML = titulo;
  $("#modalCorpo").innerHTML = html;
  arrumarRotulos($("#modalCorpo"));
  const caixa = $("#modalCaixa");
  caixa.classList.toggle("estreita", estreita);
  caixa.style.setProperty("--cor", cor || "var(--guarita)");
  $("#modal").classList.remove("hidden");
  $("#modal").setAttribute("data-aberto", "");
  const foco = $("#modalCorpo [data-foco]") || $("#modalCorpo input:not([type=hidden]):not([disabled]), #modalCorpo select, #modalCorpo textarea, #modalCorpo .btn");
  if (foco) setTimeout(() => foco.focus(), 30);
}
function fecharModal() {
  $("#modalCaixa").classList.remove("modal-mapa");
  $("#modal").classList.add("hidden");
  $("#modal").removeAttribute("data-aberto");
  $("#modalCorpo").innerHTML = "";
}

/* ========================================================= formulário registo */
function htmlCampo(c, valor) {
  const id = `f_${c.n}`;
  const rotulo = `<span>${esc(c.l)}${c.req ? ' <span class="req">*</span>' : ""}${c.ajuda ? ` <small>(${esc(c.ajuda)})</small>` : ""}</span>`;
  const v = valor == null ? "" : valor;
  const comum = `id="${id}" name="${c.n}" ${c.req ? "required" : ""} ${c.ph ? `placeholder="${esc(c.ph)}"` : ""}`;
  let input;
  if (c.t === "edificio") {
    const ed = edificioDe(v);
    return `<label class="campo campo-edificio ${c.largo ? "largo" : ""}" for="${id}" style="${ed ? varsCor(ed.cor) : ""}">${rotulo}
      <select ${comum}><option value="">Escolha o edifício</option>${estado.edificios.map(e => `<option value="${e.id}" ${String(e.id) === String(v) ? "selected" : ""}>${esc(e.nome)} (${esc(nomeCor(e.cor))})</option>`).join("")}</select>
      <span class="amostra-sel"></span></label>`;
  }
  if (c.t === "frota") {
    return `<label class="campo ${c.largo ? "largo" : ""}" for="${id}">${rotulo}
      <select ${comum} class="select-mat" data-atual="${esc(v)}"><option value="">A carregar a frota…</option></select>
      <input type="text" name="matricula_outra" class="input-mat hidden" placeholder="Matrícula da viatura nova" autocomplete="off"></label>`;
  }
  if (c.t === "chave") {
    return `<label class="campo ${c.largo ? "largo" : ""}" for="${id}">${rotulo}
      <select ${comum} data-atual="${esc(v)}"><option value="">Escolha primeiro o edifício</option></select>
      <input type="text" name="chave_outra" class="input-chave hidden" placeholder="Número ou código da chave" autocomplete="off"></label>`;
  }
  if (c.t === "textarea") input = `<textarea ${comum} rows="2">${esc(v)}</textarea>`;
  else if (c.t === "select") input = `<select ${comum}>${c.opcoes.map(o => `<option ${o === v ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`;
  else if (c.t === "tel") input = `<input type="tel" inputmode="tel" pattern="[+0-9 ]{9,20}" title="Pelo menos 9 algarismos" ${comum} value="${esc(v)}" autocomplete="off">`;
  else if (c.t === "number") input = `<input type="number" min="0" step="1" inputmode="numeric" ${comum} value="${esc(v)}">`;
  else input = `<input type="text" ${comum} value="${esc(v)}" ${c.dl ? `list="dl-${c.dl}"` : ""} ${c.mat ? 'class="input-mat"' : c.cls ? `class="${c.cls}"` : ""} autocomplete="off">`;
  return `<label class="campo ${c.largo ? "largo" : ""}" for="${id}">${rotulo}${input}</label>`;
}

function abrirFormulario(tipo, registo = null, preenchido = {}) {
  if (tipo === "chave" && !abrirFormulario.edificiosOk) {   // garante a lista de edifícios atualizada
    carregarEdificios().then(() => { abrirFormulario.edificiosOk = true; abrirFormulario(tipo, registo, preenchido); abrirFormulario.edificiosOk = false; });
    return;
  }
  const t0 = TIPOS[tipo];
  const t = tipo === "chave" && !estado.edificios.length ? { ...t0, campos: t0.campos.filter(c => c.n !== "edificio_id") } : t0;
  const edicao = !!registo;
  if (!edicao && !estado.eu.turno && !ehAdmin()) { toast("Inicie o seu turno antes de fazer registos.", "erro"); return; }
  const campos = t.campos.map(c => htmlCampo(c, registo ? registo[c.n] : (preenchido[c.n] ?? (c.t === "select" ? c.opcoes[0] : ""))));
  if (edicao) {
    if (tipo === "viatura" || tipo === "troca") campos.push(htmlCampo({ n: "km_entrada", l: "Km à entrada", t: "number" }, registo.km_entrada));
    campos.push(`
      <label class="campo">${esc(t.inicio)}<input type="datetime-local" name="hora_inicio" value="${paraLocal(registo.hora_inicio)}" required></label>
      <label class="campo">${esc(t.fim)}<input type="datetime-local" name="hora_fim" value="${paraLocal(registo.hora_fim)}"></label>
      ${registo.hora_fim ? `<label class="check largo"><input type="checkbox" name="reabrir"> Reabrir o registo (volta a ficar em curso)</label>` : ""}
      <p class="mini largo" style="margin:0">Registado por ${esc(registo.registado_por || "—")}${registo.fechado_por_nome ? `, baixa dada por ${esc(registo.fechado_por_nome)}` : ""}.</p>
      ${registo.hora_original ? `<div class="largo caixa-correcoes"><b>Hora alterada ${correcoesDe(registo).length} vez(es)</b><ol class="lista-correcoes">${correcoesDe(registo).map((c, i) => `<li>${esc(textoCorrecao(c, i).replace(/^\d+\.ª: /, ""))}</li>`).join("")}</ol></div>` : ""}`);
  }
  abrirModal(edicao ? `Editar registo n.º ${registo.id}` : esc(t.acaoAbrir === "Registar entrada" ? `${t.titulo}: registar entrada` : preenchido.chave ? `Entregar a chave ${preenchido.chave}${edificioDe(preenchido.edificio_id) ? ` do ${edificioDe(preenchido.edificio_id).nome}` : ""}` : t.acaoAbrir), `
    <form id="formRegisto" autocomplete="off" novalidate>
      <div class="grelha-form">${campos.join("")}</div>
      ${edicao ? "" : `<p class="mini" style="margin:.9rem 0 0">A hora de ${esc(t.inicio.toLowerCase())} fica registada automaticamente (${hm(new Date())}), em nome de ${esc(estado.eu.nome)}.</p>`}
      <div class="linha-acoes">
        ${edicao ? `<button type="button" class="btn perigo esq" id="btnApagar">Apagar registo</button>` : ""}
        <button type="button" class="btn grande" data-cancelar>Cancelar</button>
        <button type="submit" class="btn primario grande">${edicao ? "Guardar alterações" : esc(t.acaoAbrir)}</button>
      </div>
    </form>`, { cor: t.cor });

  const form = $("#formRegisto");
  $("[data-cancelar]", form).onclick = fecharModal;
  $$(".input-mat", form).forEach(inp => inp.addEventListener("blur", () => (inp.value = normalizarMatricula(inp.value))));
  const selMat = form.elements.matricula;
  if (selMat && selMat.tagName === "SELECT") {
    const outra = form.elements.matricula_outra, atual = selMat.dataset.atual || "";
    const dica = document.createElement("small");
    dica.className = "dica-viatura";
    selMat.closest("label").appendChild(dica);
    const auto = el => el && (el.value === "" || el.dataset.auto === "1");
    for (const el of [form.elements.modelo, form.elements.km_saida]) if (el) el.addEventListener("input", () => (el.dataset.auto = ""));
    const preencherLista = () => {
      const frota = (estado.frota || []).filter(v => v.ativa || v.matricula === atual);
      const livres = frota.filter(v => !v.fora_com || v.matricula === atual);
      const fora = frota.filter(v => v.fora_com && v.matricula !== atual);
      selMat.innerHTML = `<option value="">${tipo === "troca" ? "Sem viatura da empresa" : livres.length ? "Escolha a matrícula" : "Sem viaturas disponíveis na frota"}</option>` +
        livres.map(v => `<option value="${esc(v.matricula)}">${esc(v.matricula)}</option>`).join("") +
        (fora.length ? `<optgroup label="Fora">${fora.map(v => `<option disabled>${esc(v.matricula)} — com ${esc(v.fora_com)}</option>`).join("")}</optgroup>` : "") +
        `<option value="__outra">Outra matrícula (viatura nova)…</option>`;
      if (atual && [...selMat.options].some(o => o.value === atual)) selMat.value = atual;
      else if (atual) { selMat.value = "__outra"; outra.value = atual; }
      else if (!livres.length && !fora.length) selMat.value = "__outra";
      aoEscolher(false);
    };
    const aoEscolher = (focar = true) => {
      const nova = selMat.value === "__outra";
      outra.classList.toggle("hidden", !nova);
      const v = nova ? null : viaturaDaFrota(selMat.value);
      if (v) {
        if (auto(form.elements.modelo) && !edicao) { form.elements.modelo.value = v.modelo || ""; form.elements.modelo.dataset.auto = "1"; }
        if (form.elements.km_saida && auto(form.elements.km_saida) && !edicao) { form.elements.km_saida.value = v.km_atual ?? ""; form.elements.km_saida.dataset.auto = "1"; }
        dica.textContent = `${v.modelo || "Viatura da frota"}${v.km_atual != null ? `, ${v.km_atual} km` : ""}`;
      } else {
        for (const el of [form.elements.modelo, form.elements.km_saida]) if (el && el.dataset.auto === "1") { el.value = ""; el.dataset.auto = ""; }
        dica.textContent = nova ? "Viatura nova: escreva a matrícula e o modelo. Fica acrescentada à frota." : "";
      }
      if (focar && nova) outra.focus();
      else if (focar && v && form.elements.nome && !form.elements.nome.value && TIPOS[tipo].campos.findIndex(c => c.n === "nome") > TIPOS[tipo].campos.findIndex(c => c.n === "matricula")) form.elements.nome.focus();
    };
    selMat.addEventListener("change", () => aoEscolher(true));
    outra.addEventListener("blur", () => (outra.value = normalizarMatricula(outra.value)));
    outra.addEventListener("input", () => {   // matrícula escrita que afinal já existe na frota
      const v = viaturaDaFrota(outra.value);
      if (v && !v.fora_com && [...selMat.options].some(o => o.value === v.matricula)) { selMat.value = v.matricula; aoEscolher(false); }
    });
    carregarFrota().then(preencherLista);
    if (!edicao && tipo === "viatura") setTimeout(() => selMat.focus(), 60);
  }
  // Funcionário da lista: o departamento é preenchido sozinho
  if (tipo === "funcionario" && form.elements.nome && form.elements.departamento) {
    const campos = [["departamento", form.elements.departamento], ["empresa", form.elements.empresa]].filter(([, el]) => el);
    campos.forEach(([, el]) => el.addEventListener("input", () => (el.dataset.auto = "")));
    const aoEscreverNome = () => {
      const f = funcionarioPorNome(form.elements.nome.value);
      campos.forEach(([k, el]) => {
        if (f && f[k] && (el.value === "" || el.dataset.auto === "1")) { el.value = f[k]; el.dataset.auto = "1"; }
        else if (!f && el.dataset.auto === "1") { el.value = ""; el.dataset.auto = ""; }
      });
    };
    form.elements.nome.addEventListener("input", aoEscreverNome);
    form.elements.nome.addEventListener("change", aoEscreverNome);
  }
  const selChave = form.elements.chave;
  if (selChave && selChave.tagName === "SELECT") {
    const selEd = form.elements.edificio_id, outra = form.elements.chave_outra;
    const atual = selChave.dataset.atual || "";
    const descricaoChave = c => [c.sala, c.descricao].filter(Boolean).join(", ");
    const preencherChaves = () => {
      const eid = selEd ? selEd.value : "";
      if (selEd && !eid) { selChave.innerHTML = `<option value="">Escolha primeiro o edifício</option>`; return; }
      const doEdificio = quadro.filter(c => c.ativa && String(c.edificio_id || "") === String(eid || ""));
      const livres = doEdificio.filter(c => !c.registo_id || (edicao && c.codigo === atual));
      const fora = doEdificio.filter(c => c.registo_id && !(edicao && c.codigo === atual));
      selChave.innerHTML = `<option value="">${livres.length ? "Escolha a chave" : "Não há chaves livres neste edifício"}</option>` +
        livres.map(c => `<option value="${esc(c.codigo)}">${esc(c.codigo)}${descricaoChave(c) ? ` — ${esc(descricaoChave(c))}` : ""}</option>`).join("") +
        (fora.length ? `<optgroup label="Entregues">${fora.map(c => `<option disabled>${esc(c.codigo)} — com ${esc(c.entregue_a)}</option>`).join("")}</optgroup>` : "") +
        `<option value="__outra">Outra chave (escrever o número)…</option>`;
      const alvo = preenchido.chave || atual;
      if (alvo && [...selChave.options].some(o => o.value === alvo)) selChave.value = alvo;
      else if (alvo && edicao) { selChave.value = "__outra"; outra.value = alvo; }
      outra.classList.toggle("hidden", selChave.value !== "__outra");
    };
    const aoEscolher = () => {
      outra.classList.toggle("hidden", selChave.value !== "__outra");
      if (selChave.value === "__outra") { outra.focus(); return; }
      const c = quadro.find(k => k.codigo === selChave.value && String(k.edificio_id || "") === String(selEd ? selEd.value : ""));
      const sala = form.elements.departamento;
      if (c && sala && (sala.value === "" || sala.dataset.auto === "1")) { sala.value = c.sala || ""; sala.dataset.auto = "1"; }
    };
    if (form.elements.departamento) form.elements.departamento.addEventListener("input", e => (e.target.dataset.auto = ""));
    selChave.addEventListener("change", () => { aoEscolher(); if (!edicao && selChave.value && selChave.value !== "__outra") form.elements.nome.focus(); });
    if (selEd) selEd.addEventListener("change", () => {
      const ed = edificioDe(selEd.value), label = selEd.closest(".campo-edificio");
      label.setAttribute("style", ed ? varsCor(ed.cor) : "");
      preencherChaves(); if (!edicao) selChave.focus();
    });
    api("GET", "/api/chaves").then(l => { quadro = l; preencherChaves(); aoEscolher(); }).catch(preencherChaves);
    if (!edicao) {
      if (preenchido.chave) setTimeout(() => form.elements.nome.focus(), 60);
      else if (selEd && !selEd.value) setTimeout(() => selEd.focus(), 60);
    }
  }
  if (edicao) $("#btnApagar").onclick = () => apagarRegisto(registo);

  form.onsubmit = async ev => {
    ev.preventDefault();
    const faltam = t.campos.filter(c => c.req && !form.elements[c.n].value.trim()).map(c => c.l);
    if (faltam.length) { toast(`Preencha: ${faltam.join(", ")}.`, "erro"); return; }
    const corpo = {};
    for (const c of t.campos) {
      let v = form.elements[c.n].value.trim();
      if (c.t === "frota" && v === "__outra") {
        v = normalizarMatricula(form.elements.matricula_outra.value.trim());
        if (!v) { toast("Escreva a matrícula da viatura nova.", "erro"); return; }
      }
      if (c.t === "chave" && v === "__outra") {
        v = form.elements.chave_outra.value.trim().toUpperCase();
        if (!v) { toast("Escreva o número da chave.", "erro"); return; }
      }
      if (c.mat) v = normalizarMatricula(v);
      if (c.cls === "input-chave") v = v.toUpperCase();
      corpo[c.n] = c.t === "number" || c.t === "edificio" ? (v === "" ? null : parseInt(v, 10)) : (v || null);
    }
    const botao = $('button[type="submit"]', form);
    botao.disabled = true;
    try {
      if (edicao) {
        if (form.elements.km_entrada) { const v = form.elements.km_entrada.value.trim(); corpo.km_entrada = v === "" ? null : parseInt(v, 10); }
        corpo.hora_inicio = form.elements.hora_inicio.value;
        corpo.hora_fim = form.elements.hora_fim.value || null;
        corpo.reabrir = !!(form.elements.reabrir && form.elements.reabrir.checked);
        await api("PUT", `/api/registos/${registo.id}`, corpo);
        toast("Alterações guardadas.", "ok");
      } else {
        corpo.tipo = tipo;
        const novo = await api("POST", "/api/registos", corpo);
        toast(`${t.inicio} registada: ${novo.nome}, ${hm(paraDate(novo.hora_inicio))}.`, "ok");
      }
      fecharModal();
      atualizarTudo();
    } catch (e) { toast(e.message, "erro"); botao.disabled = false; }
  };
}

/* ================================================================ baixa */
async function obterRegisto(id) { return estado.ativos.find(r => r.id === id) || api("GET", `/api/registos/${id}`); }

/* Histórico das correções de hora de um registo (para a administração) */
function correcoesDe(r) {
  if (!r.hora_original) return [];
  try { const l = JSON.parse(r.correcoes_json || "[]"); if (l.length) return l; } catch (e) { /* formato antigo */ }
  return [{ de: r.hora_original, para: r.hora_inicio, por: r.hora_corrigida_por_nome, em: r.hora_corrigida_em }];
}
const textoCorrecao = (c, i) => `${i + 1}.ª: ${fmtHora(c.de)} → ${fmtHora(c.para)}${c.por ? ` por ${c.por}` : ""}${c.em ? ` às ${fmtHora(c.em)}` : ""}`;
function marcaAlterada(r, { detalhe = false } = {}) {
  const l = correcoesDe(r);
  if (!l.length) return "";
  const vezes = l.length > 1 ? ` ${l.length}×` : "";
  if (!detalhe) return `<span class="marca-alterada">Alterada${vezes}<br>era ${esc(fmtHora(l[0].de))}</span>`;
  return `<span class="marca-alterada">Alterada${vezes}</span><ol class="lista-correcoes">${l.map((c, i) => `<li>${esc(textoCorrecao(c, i).replace(/^\d+\.ª: /, ""))}</li>`).join("")}</ol>`;
}

/* Corrigir a hora de início de um registo em curso (o vigilante anotou em papel e regista mais tarde) */
async function corrigirHora(id) {
  let r;
  try { r = await obterRegisto(id); } catch (e) { toast(e.message, "erro"); return; }
  const t = TIPOS[r.tipo];
  const quando = t.inicio.toLowerCase();
  const atual = paraDate(r.hora_inicio);
  // a hora escolhida fica no dia de hoje; se ainda não chegou, é de ontem
  const dataDe = hhmm => {
    const [h, m] = hhmm.split(":").map(Number);
    const d = new Date(); d.setHours(h, m, 0, 0);
    if (d > new Date()) d.setDate(d.getDate() - 1);
    return d;
  };
  abrirModal(`Corrigir hora de ${esc(quando)}`, `
    <form id="formHora" autocomplete="off">
      <p style="margin-top:0"><b>${esc(r.nome)}</b> · ${esc(t.curto)}<br>Hora registada: <b>${esc(fmtDH(r.hora_inicio))}</b>${r.hora_original ? ` <small>(original ${esc(fmtDH(r.hora_original))})</small>` : ""}</p>
      <div class="grelha-form">
        <label class="campo largo">Hora certa de ${esc(quando)} <input type="time" name="hora" required data-foco value="${atual ? hm(atual) : ""}"></label>
      </div>
      <p class="mini" id="horaPrevia"></p>
      <div class="linha-acoes">
        <button type="button" class="btn grande" data-cancelar>Cancelar</button>
        <button class="btn primario grande">Guardar hora</button>
      </div>
    </form>`, { estreita: true, cor: t.cor });
  const f = $("#formHora");
  const previa = () => {
    if (!f.hora.value) { $("#horaPrevia").textContent = ""; return; }
    const d = dataDe(f.hora.value);
    const ontem = isoData(d) !== isoData(new Date());
    $("#horaPrevia").textContent = `Fica registado: ${fmtDH(isoData(d) + " " + hm(d) + ":00")}${ontem ? " (ontem)" : ""}. Pode corrigir até 24 horas para trás.`;
  };
  f.hora.addEventListener("input", previa); previa();
  f.querySelector("[data-cancelar]").onclick = fecharModal;
  f.onsubmit = async ev => {
    ev.preventDefault();
    const d = dataDe(f.hora.value);
    try {
      await api("POST", `/api/registos/${id}/hora`, { hora_inicio: `${isoData(d)}T${hm(d)}:00` });
      toast(`Hora de ${quando} corrigida para ${hm(d)}.`, "ok");
      fecharModal();
      atualizarTudo();
    } catch (e) { toast(e.message, "erro"); }
  };
}

async function fecharRegisto(id) {
  const r = await obterRegisto(id);
  const t = TIPOS[r.tipo];
  if (r.tipo === "funcionario" || r.tipo === "visitante" || r.tipo === "chave") {
    try {
      await api("POST", `/api/registos/${id}/fechar`, {});
      toast(r.tipo === "chave" ? `Chave ${r.chave} devolvida por ${r.nome}.` : `${t.fim} registada: ${r.nome} (${duracao(r.hora_inicio)}).`, "ok");
      atualizarTudo();
    } catch (e) { toast(e.message, "erro"); }
    return;
  }
  if (r.tipo === "achado") {
    abrirModal(esc(t.acaoFechar), `
      <form id="formFecho" autocomplete="off">
        <p style="margin-top:0"><b>${esc(r.nome)}</b>${r.departamento || r.categoria ? `, encontrado em ${esc(r.departamento || r.categoria)}` : ""}${r.encontrado_por ? ` por ${esc(r.encontrado_por)}` : ""}, há ${duracao(r.hora_inicio)}.</p>
        <div class="grelha-form">
          <label class="campo largo">Entregue a <input type="text" name="entregue_a" required data-foco placeholder="nome de quem recebeu o objeto"></label>
          <label class="campo largo">Observações <small>(opcional)</small><input type="text" name="observacoes" placeholder="ex.: identificou-se com o cartão de funcionário"></label>
        </div>
        <div class="linha-acoes">
          <button type="button" class="btn grande" data-cancelar>Cancelar</button>
          <button class="btn saida grande">${ICONES.certo}${esc(t.acaoFechar)}</button>
        </div>
      </form>`, { estreita: true, cor: t.cor });
    $("#formFecho [data-cancelar]").onclick = fecharModal;
    $("#formFecho").onsubmit = async ev => {
      ev.preventDefault();
      try {
        await api("POST", `/api/registos/${id}/fechar`, { entregue_a: ev.target.entregue_a.value.trim(), observacoes: ev.target.observacoes.value.trim() || null });
        toast(`${r.nome} entregue a ${ev.target.entregue_a.value.trim()}.`, "ok");
        fecharModal();
        atualizarTudo();
      } catch (e) { toast(e.message, "erro"); }
    };
    return;
  }
  const lembrete = r.tipo === "troca"
    ? `<div class="aviso" style="margin-bottom:1rem">${esc(r.nome)}${r.matricula ? ` devolve ${mat(r.matricula)} e` : ""} leva a viatura pessoal ${mat(r.matricula_pessoal)}${r.lugar ? `, lugar ${esc(r.lugar)}` : ""}${r.etiqueta ? `. Recolha a etiqueta n.º <b>${esc(r.etiqueta)}</b>` : ""}.</div>`
    : `<p style="margin-top:0">${mat(r.matricula)} ${esc(r.modelo || "")}, condutor ${esc(r.nome)}</p>`;
  abrirModal(esc(t.acaoFechar), `
    <form id="formFecho" autocomplete="off">
      ${lembrete}
      <div class="grelha-form">
        ${r.tipo === "troca" ? `<label class="campo largo">Telemóvel <span class="req">*</span>${r.telemovel ? "" : " <small>(em falta: obrigatório para fechar)</small>"}<input type="tel" inputmode="tel" name="telemovel" required pattern="[+0-9 ]{9,20}" title="Pelo menos 9 algarismos" value="${esc(r.telemovel || "")}" placeholder="ex.: 912 345 678" ${r.telemovel ? "" : "data-foco"}></label>` : ""}
        ${r.tipo === "troca" && !r.matricula ? "" : `<label class="campo">Km à saída<input type="text" value="${r.km_saida ?? "—"}" disabled></label>
        <label class="campo">Km à entrada <small>(opcional)</small><input type="number" name="km_entrada" min="${r.km_saida ?? 0}" inputmode="numeric" data-foco></label>`}
        <label class="campo largo">Observações <small>(opcional)</small><input type="text" name="observacoes" placeholder="ex.: sem danos, depósito a meio"></label>
      </div>
      <div class="linha-acoes">
        <button type="button" class="btn grande" data-cancelar>Cancelar</button>
        <button class="btn saida grande">${ICONES.certo}${esc(t.acaoFechar)}</button>
      </div>
    </form>`, { estreita: true, cor: t.cor });
  $("#formFecho [data-cancelar]").onclick = fecharModal;
  $("#formFecho").onsubmit = async ev => {
    ev.preventDefault();
    const km = ev.target.km_entrada ? ev.target.km_entrada.value.trim() : "";
    try {
      await api("POST", `/api/registos/${id}/fechar`, { km_entrada: km === "" ? null : parseInt(km, 10), observacoes: ev.target.observacoes.value.trim() || null,
        ...(ev.target.telemovel ? { telemovel: ev.target.telemovel.value.trim() } : {}) });
      toast(`${t.fim} registado: ${r.matricula || r.matricula_pessoal || r.nome} (${duracao(r.hora_inicio)}).`, "ok");
      fecharModal();
      atualizarTudo();
    } catch (e) { toast(e.message, "erro"); }
  };
}

async function editarRegisto(id) {
  try { const r = await api("GET", `/api/registos/${id}`); abrirFormulario(r.tipo, r); }
  catch (e) { toast(e.message, "erro"); }
}

async function apagarRegisto(r) {
  if (!confirm(`Apagar o registo n.º ${r.id} (${r.nome})? Esta ação não pode ser desfeita.`)) return;
  try { await api("DELETE", `/api/registos/${r.id}`); toast("Registo apagado.", "ok"); fecharModal(); atualizarTudo(); }
  catch (e) { toast(e.message, "erro"); }
}

const imprimirTalao = id => window.open(`/imprimir?id=${id}&formato=talao`, "_blank");

/* ================================================================== turnos */
async function iniciarTurno(notas) {
  await api("POST", "/api/turnos/iniciar", { notas: notas || null });
  sessionStorage.removeItem("semTurno");
  estado.eu = await api("GET", "/api/eu");
  toast(`Turno iniciado às ${hm(new Date())}.`, "ok");
}

async function abrirTerminarTurno() {
  if (!estado.eu.turno) {
    abrirModal("Iniciar turno", `
      <form id="formTurnoModal"><label class="campo">Notas de início <small>opcional</small><textarea name="notas" rows="2"></textarea></label>
      <div class="linha-acoes"><button type="button" class="btn" data-cancelar>Cancelar</button><button class="btn sinal grande">Iniciar turno</button></div></form>`, { estreita: true });
    $("#formTurnoModal [data-cancelar]").onclick = fecharModal;
    $("#formTurnoModal").onsubmit = async ev => {
      ev.preventDefault();
      try { await iniciarTurno(ev.target.notas.value.trim()); fecharModal(); atualizarCartaoTurno(); carregarPainel(); }
      catch (e) { toast(e.message, "erro"); }
    };
    return;
  }
  let info;
  try { info = await api("GET", "/api/turnos/atual/resumo"); } catch (e) { toast(e.message, "erro"); return; }
  const s = info.resumo;
  const envios = info.envios_automaticos.length
    ? `<p class="subtil">Ao terminar, são enviados automaticamente:</p><ul style="margin:.2rem 0 1rem; padding-left:1.2rem">${info.envios_automaticos.map(m => `<li><b>${esc(m.nome)}</b> para ${esc(m.destinatarios)}</li>`).join("")}</ul>`
    : "";
  abrirModal("Terminar turno", `
    <form id="formTerminar">
      <p style="margin-top:0">${esc(estado.eu.nome)}, turno das ${esc(fmtHora(info.turno.inicio))} às ${hm(new Date())} (${duracao(info.turno.inicio)}).</p>
      <div class="resumo-turno">
        <div><span class="num">${s.total_abertos}</span><small>registos abertos</small></div>
        <div><span class="num">${s.fechados}</span><small>saídas e regressos</small></div>
        <div><span class="num">${s.em_curso_agora}</span><small>ainda em curso</small></div>
      </div>
      ${s.em_curso_agora ? `<div class="aviso" style="margin-bottom:1rem">Os registos em curso continuam visíveis para o próximo turno. Mencione-os nas notas, se necessário.</div>` : ""}
      ${envios}
      <label class="campo">Notas de passagem de turno <small>o próximo vigilante vê estas notas ao iniciar</small>
        <textarea name="notas" rows="3" data-foco placeholder="ex.: visitante da ACME volta às 9h; portão 2 avariado"></textarea></label>
      <div class="linha-acoes">
        <button type="button" class="btn grande" data-cancelar>Continuar no turno</button>
        <button class="btn sinal grande">Terminar turno e sair</button>
      </div>
    </form>`, { cor: "var(--sinal)" });
  $("#formTerminar [data-cancelar]").onclick = fecharModal;
  $("#formTerminar").onsubmit = async ev => {
    ev.preventDefault();
    const botao = $("button:not([data-cancelar])", ev.target);
    botao.disabled = true; botao.textContent = "A terminar…";
    try {
      const r = await api("POST", "/api/turnos/terminar", { notas: ev.target.notas.value.trim() || null });
      await api("POST", "/api/logout", {});
      estado.eu = null;
      mostrarEcra("ecraEntrar");
      const linhas = r.envios.map(e => e.ok ? `<li>${esc(e.modelo)}: enviado para ${esc(e.destinatarios.join(", "))}</li>` : `<li style="color:var(--perigo)">${esc(e.modelo)}: não enviado. ${esc(e.erro)}</li>`).join("");
      abrirModal("Turno terminado", `
        <p style="margin-top:0">Turno das ${esc(fmtHora(r.turno.inicio))} às ${esc(fmtHora(r.turno.fim))}: ${r.resumo.total_abertos} registos abertos e ${r.resumo.fechados} saídas e regressos.</p>
        ${linhas ? `<ul style="padding-left:1.2rem">${linhas}</ul>` : ""}
        <div class="linha-acoes"><button class="btn primario" data-cancelar>Fechar</button></div>`, { estreita: true, cor: "var(--presenca)" });
      $("#modalCorpo [data-cancelar]").onclick = () => { fecharModal(); $("#formEntrar").numero.focus(); };
    } catch (e) { toast(e.message, "erro"); botao.disabled = false; botao.textContent = "Terminar turno e sair"; }
  };
}

function abrirMudarPassword() {
  abrirModal("Mudar palavra-passe", `
    <form id="formMudarPw" autocomplete="off">
      <label class="campo">Palavra-passe atual <input type="password" name="atual" required data-foco></label>
      <label class="campo" style="margin-top:.9rem">Nova palavra-passe <small>mínimo 6 caracteres</small><input type="password" name="nova" minlength="6" required autocomplete="new-password"></label>
      <label class="campo" style="margin-top:.9rem">Repetir a nova palavra-passe <input type="password" name="repetir" minlength="6" required autocomplete="new-password"></label>
      <div class="linha-acoes"><button type="button" class="btn" data-cancelar>Cancelar</button><button class="btn primario">Guardar palavra-passe</button></div>
    </form>`, { estreita: true });
  $("#formMudarPw [data-cancelar]").onclick = fecharModal;
  $("#formMudarPw").onsubmit = async ev => {
    ev.preventDefault();
    const f = ev.target;
    if (f.nova.value !== f.repetir.value) { toast("As palavras-passe novas não coincidem.", "erro"); return; }
    try { await api("PUT", "/api/eu/password", { atual: f.atual.value, nova: f.nova.value }); toast("Palavra-passe alterada.", "ok"); fecharModal(); }
    catch (e) { toast(e.message, "erro"); }
  };
}

async function sair() {
  try { await api("POST", "/api/logout", {}); } catch (e) { /* ignora */ }
  estado.eu = null;
  sessionStorage.removeItem("semTurno");
  mostrarEcra("ecraEntrar");
  $("#formEntrar").reset();
  $("#formEntrar").numero.focus();
}

/* ================================================================= filtros */
function filtrosDoFormulario(form) {
  const f = {};
  for (const n of ["q", "nome", "sala", "matricula", "data_inicio", "data_fim", "estado", "turno_id"]) {
    const el = form.elements[n];
    if (el && el.value.trim()) f[n] = el.value.trim();
  }
  if (form.elements.tipos) { if (form.elements.tipos.value) f.tipos = form.elements.tipos.value; }
  else {
    const marcados = $$('input[name="tipo"]:checked', form).map(i => i.value);
    if (marcados.length && marcados.length < Object.keys(TIPOS).length) f.tipos = marcados.join(",");
    if (!marcados.length) f.tipos = "nenhum";
  }
  if (f.estado === "todos") delete f.estado;
  return f;
}
function query(f, extra = {}) {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries({ ...f, ...extra })) if (v !== undefined && v !== null && v !== "") p.set(k, v);
  return p.toString();
}
function aplicarPeriodo(form, nome, grupo) {
  if (nome === "turno") {
    if (!estado.eu.turno) { toast("Não tem nenhum turno iniciado.", "erro"); return false; }
    form.elements.turno_id.value = estado.eu.turno.id;
    form.elements.data_inicio.value = form.elements.data_fim.value = "";
  } else {
    const p = periodo(nome);
    form.elements.turno_id.value = "";
    form.elements.data_inicio.value = p.data_inicio;
    form.elements.data_fim.value = p.data_fim;
  }
  if (grupo) $$("button", grupo).forEach(b => b.classList.toggle("ativo", b.dataset.periodo === nome));
  return true;
}

/* =============================================================== histórico */
async function carregarHistorico() {
  const f = filtrosDoFormulario($("#formHistorico"));
  const { pagina, limite } = estado.historico;
  $("#corpoHistorico").innerHTML = `<tr><td colspan="11" class="subtil">A carregar…</td></tr>`;
  try {
    const d = await api("GET", `/api/registos?${query(f, { limite, offset: pagina * limite })}`);
    estado.historico.total = d.total;
    $("#resumoHistorico").innerHTML = `<b>${d.total}</b> registo(s). ${esc(d.descricao)}.`;
    $("#corpoHistorico").innerHTML = d.itens.length ? d.itens.map(linhaHistorico).join("")
      : `<tr><td colspan="11"><div class="livro-vazio"><b>Sem resultados</b>Alargue o intervalo de datas ou limpe os filtros.</div></td></tr>`;
    renderPaginacao();
  } catch (e) { $("#corpoHistorico").innerHTML = `<tr><td colspan="11" class="subtil">${esc(e.message)}</td></tr>`; }
}

function linhaHistorico(r) {
  const t = TIPOS[r.tipo];
  let m = "";
  if (r.tipo === "viatura") m = mat(r.matricula);
  if (r.tipo === "troca") m = `${r.matricula ? `<div>${mat(r.matricula)}</div>` : ""}<div style="margin-top:.25rem">${mat(r.matricula_pessoal)}</div>${r.etiqueta ? `<span class="etq">Etiq. ${esc(r.etiqueta)}</span>` : ""}`;
  if (r.tipo === "chave") m = `${chaveMini(r.chave, r.chave_cor)}${r.edificio ? `<div class="ed-nome" style="margin-top:.25rem;${varsCor(r.chave_cor)}">${esc(r.edificio)}</div>` : ""}`;
  const sala = r.tipo === "viatura" ? r.destino : r.departamento;
  const vig = r.fechado_por_nome && r.fechado_por_nome !== r.registado_por ? `${esc(r.registado_por || "—")}<br><span class="mini">baixa: ${esc(r.fechado_por_nome)}</span>` : esc(r.registado_por || "—");
  return `<tr>
    <td>${badgeEstado(r)}</td>
    <td><span class="tipo-tag" style="--cor:${t.cor}">${esc(t.curto)}</span></td>
    <td style="min-width:130px"><b>${esc(r.nome)}</b></td>
    <td>${esc(sala || "")}</td>
    <td>${m}</td>
    <td class="det">${detalheTexto(r, { semSala: true })}</td>
    <td class="num${ehAdmin() && r.hora_original ? " hora-alterada" : ""}" style="white-space:nowrap">${fmtDH(r.hora_inicio)}${ehAdmin() ? marcaAlterada(r, { detalhe: true }) : ""}</td>
    <td class="num" style="white-space:nowrap">${fmtDH(r.hora_fim)}</td>
    <td class="num" style="white-space:nowrap">${duracao(r.hora_inicio, r.hora_fim)}</td>
    <td>${vig}</td>
    <td class="acoes">
      ${r.hora_fim ? "" : `<button class="btn peq" data-fechar="${r.id}">${esc(t.acaoFechar)}</button>`}
      ${ehAdmin() ? `<button class="btn icone" title="Editar" aria-label="Editar" data-editar="${r.id}">${ICONES.editar}</button>` : ""}
    </td></tr>`;
}

function renderPaginacao() {
  const { pagina, limite, total } = estado.historico;
  const n = Math.max(1, Math.ceil(total / limite));
  $("#paginacao").innerHTML = n <= 1 ? "" : `
    <button class="btn" data-pag="${pagina - 1}" ${pagina === 0 ? "disabled" : ""}>Anterior</button>
    <span class="subtil">Página ${pagina + 1} de ${n}</span>
    <button class="btn" data-pag="${pagina + 1}" ${pagina >= n - 1 ? "disabled" : ""}>Seguinte</button>`;
}

/* ===================================================== exportação / e-mail */
const imprimir = (f, formato) => window.open(`/imprimir?${query(f, { formato })}`, "_blank");
const descarregar = (f, tipo) => (window.location.href = `/api/exportar/${tipo}?${query(f)}`);
function filtrosParaCorpo(f) {
  return {
    q: f.q || null, nome: f.nome || null, sala: f.sala || null, matricula: f.matricula || null,
    data_inicio: f.data_inicio || null, data_fim: f.data_fim || null, turno_id: f.turno_id ? Number(f.turno_id) : null,
    estado: f.estado || "todos", tipos: f.tipos ? f.tipos.split(",") : [],
  };
}

async function enviarEmailPersonalizado(f, form) {
  const corpo = {
    filtros: filtrosParaCorpo(f),
    destinatarios: form.destinatarios.value.trim() ? [form.destinatarios.value.trim()] : [],
    assunto: form.assunto.value.trim() || null, mensagem: form.mensagem.value.trim() || null,
    incluir_tabela: form.incluir_tabela.checked, anexo_csv: form.anexo_csv.checked, anexo_pdf: form.anexo_pdf.checked,
  };
  const botao = $('button[type="submit"]', form);
  const texto = botao.textContent;
  botao.disabled = true; botao.textContent = "A enviar…";
  try {
    const r = await api("POST", "/api/email/enviar", corpo);
    toast(`E-mail enviado para ${r.enviados_para.join(", ")} (${r.registos} registos).`, "ok");
    return true;
  } catch (e) { toast(e.message, "erro"); return false; }
  finally { botao.disabled = false; botao.textContent = texto; }
}

function abrirEmailHistorico() {
  const f = filtrosDoFormulario($("#formHistorico"));
  abrirModal("Enviar resultados por e-mail", `
    <p class="pre-vis" style="margin-top:0">${$("#resumoHistorico").innerHTML}</p>
    <form id="formEmailModal" autocomplete="off">
      <label class="campo">Destinatários <small>separados por vírgula</small><input type="text" name="destinatarios" value="${esc(estado.destinatariosPadrao || "")}" data-foco></label>
      <label class="campo" style="margin-top:.9rem">Assunto <small>opcional</small><input type="text" name="assunto"></label>
      <label class="campo" style="margin-top:.9rem">Mensagem <small>opcional</small><textarea name="mensagem" rows="2"></textarea></label>
      <div style="margin-top:.6rem">
        <label class="check"><input type="checkbox" name="incluir_tabela" checked> Tabela no corpo do e-mail</label>
        <label class="check"><input type="checkbox" name="anexo_csv" checked> Anexar CSV</label>
        <label class="check"><input type="checkbox" name="anexo_pdf"> Anexar PDF</label>
      </div>
      <div class="linha-acoes"><button type="button" class="btn" data-cancelar>Cancelar</button><button type="submit" class="btn primario grande">Enviar e-mail</button></div>
    </form>`);
  $("#formEmailModal [data-cancelar]").onclick = fecharModal;
  $("#formEmailModal").onsubmit = async ev => { ev.preventDefault(); if (await enviarEmailPersonalizado(f, ev.target)) fecharModal(); };
}

const PERIODOS = { turno: "Movimentos do seu turno", hoje: "Movimentos de hoje", ontem: "Movimentos de ontem", "7dias": "Últimos 7 dias", mes: "Este mês", mes_anterior: "Mês anterior" };
function descreverModelo(m) {
  const tipos = m.tipos ? m.tipos.split(",").map(t => TIPOS[t].curto.toLowerCase()).join(", ") : "todos os tipos";
  const estadoTxt = m.estado === "ativos" ? ", só em curso" : m.estado === "concluidos" ? ", só concluídos" : "";
  const formato = [m.incluir_tabela ? "tabela" : null, m.anexo_csv ? "CSV" : null, m.anexo_pdf ? "PDF" : null].filter(Boolean).join(" + ");
  return `${PERIODOS[m.periodo]}: ${tipos}${estadoTxt}${m.sala ? `, sala ${esc(m.sala)}` : ""}. Para ${esc(m.destinatarios)} (${formato}).`;
}

async function carregarModelosVigilante() {
  try {
    const lista = (await api("GET", "/api/modelos")).filter(m => m.ativo === undefined || m.ativo);
    estado.modelos = lista;
    $("#listaModelosVigilante").innerHTML = lista.length ? lista.map(m => `
      <div class="envio"><div><b>${esc(m.nome)}</b><div class="subtil">${descreverModelo(m)}</div></div>
      <button class="btn primario" data-enviar-modelo="${m.id}">Enviar agora</button></div>`).join("")
      : `<p class="subtil" style="margin:0">Ainda não há envios preparados.${ehAdmin() ? " Crie-os em Administração, Envios por e-mail." : " Peça à administração para os configurar."}</p>`;
  } catch (e) { $("#listaModelosVigilante").innerHTML = `<p class="subtil">${esc(e.message)}</p>`; }
}

async function enviarModelo(id, botao) {
  const m = estado.modelos.find(x => x.id === id);
  botao.disabled = true; const texto = botao.textContent; botao.textContent = "A enviar…";
  try { const r = await api("POST", `/api/modelos/${id}/enviar`); toast(`Enviado para ${r.enviados_para.join(", ")} (${r.registos} registos).`, "ok"); }
  catch (e) { toast(e.message, "erro"); }
  finally { botao.disabled = false; botao.textContent = texto; }
}

let temporizadorPrevis = null;
function atualizarPrevisualizacao() {
  clearTimeout(temporizadorPrevis);
  temporizadorPrevis = setTimeout(async () => {
    const f = filtrosDoFormulario($("#formExportar"));
    if (f.tipos === "nenhum") { $("#previsExp").textContent = "Escolha pelo menos um tipo de registo."; return; }
    try {
      const d = await api("GET", `/api/registos?${query(f, { limite: 1 })}`);
      $("#previsExp").innerHTML = `<b>${d.total}</b> registo(s) incluídos. ${esc(d.descricao)}.`;
    } catch (e) { $("#previsExp").textContent = e.message; }
  }, 250);
}
function filtrosExportacao() {
  const f = filtrosDoFormulario($("#formExportar"));
  if (f.tipos === "nenhum") { toast("Escolha pelo menos um tipo de registo.", "erro"); return null; }
  return f;
}

/* =========================================================== administração */
function mudarSubAdmin(nome) {
  $$("#subAdmin button").forEach(b => b.classList.toggle("ativo", b.dataset.sub === nome));
  $$("#vista-admin .sub-vista").forEach(s => s.classList.toggle("ativa", s.id === `sub-${nome}`));
  ({ utilizadores: carregarUtilizadores, turnos: carregarTurnos, envios: carregarEnvios, smtp: () => { carregarDefinicoes(); carregarImap(); }, frota: carregarViaturas, funcionarios: carregarFuncionariosAdmin, notas: carregarCfgNotas, chaves: carregarChavesAdmin, impressoras: carregarImpressoras })[nome]();
}

async function carregarUtilizadores() {
  try {
    const lista = await api("GET", "/api/utilizadores");
    $("#corpoUtilizadores").innerHTML = lista.map(u => `<tr>
      <td class="num" style="font-size:1.1rem; font-weight:600">${esc(u.numero)}</td>
      <td class="num" style="font-size:1.1rem; font-weight:600">${u.numero_vigilante ? esc(u.numero_vigilante) : '<span class="subtil">—</span>'}</td>
      <td><b>${esc(u.nome)}</b>${u.mudar_password ? '<span class="etiqueta auto">Palavra-passe por definir</span>' : ""}</td>
      <td>${u.perfil === "admin" ? "Administração" : "Vigilante"}</td>
      <td>${u.ativo ? '<span class="estado curso">Ativa</span>' : '<span class="estado fim">Desativada</span>'}</td>
      <td>${u.turno_aberto ? `Em turno desde ${esc(fmtHora(u.turno_aberto))}` : '<span class="subtil">—</span>'}</td>
      <td class="num">${u.ultimo_login ? fmtDH(u.ultimo_login) : '<span class="subtil">nunca</span>'}</td>
      <td class="acoes"><button class="btn peq" data-editar-utilizador='${esc(JSON.stringify(u))}'>Editar</button>
        ${estado.eu && estado.eu.id === u.id ? "" : `<button class="btn peq perigo" data-apagar-utilizador="${u.id}" data-util-nome="${esc(u.nome)}" data-util-num="${esc(u.numero)}">Apagar</button>`}</td></tr>`).join("");
  } catch (e) { toast(e.message, "erro"); }
}

function abrirFormUtilizador(u = null) {
  abrirModal(u ? `Editar ${esc(u.nome)}` : "Adicionar vigilante", `
    <form id="formUtilizador" autocomplete="off">
      <div class="grelha-form">
        <label class="campo">Número de vigilante <small>serve para entrar</small><input type="text" name="numero_vigilante" maxlength="30" value="${esc(u && u.numero_vigilante ? u.numero_vigilante : "")}" data-foco></label>
        <label class="campo">Utilizador <span class="req">*</span> <small>também serve para entrar</small><input type="text" name="numero" required value="${esc(u ? u.numero : "")}"></label>
        <label class="campo">Perfil
          <select name="perfil"><option value="vigilante">Vigilante</option><option value="admin" ${u && u.perfil === "admin" ? "selected" : ""}>Administração</option></select>
        </label>
        <label class="campo largo">Nome completo <span class="req">*</span><input type="text" name="nome" required value="${esc(u ? u.nome : "")}"></label>
        <label class="campo largo">${u ? "Nova palavra-passe <small>deixe vazio para manter a atual</small>" : 'Palavra-passe inicial <span class="req">*</span> <small>o vigilante tem de a mudar no primeiro acesso</small>'}
          <input type="text" name="password" minlength="6" ${u ? "" : "required"} autocomplete="off"></label>
        <label class="check largo"><input type="checkbox" name="ativo" ${!u || u.ativo ? "checked" : ""}> Conta ativa (pode iniciar sessão)</label>
      </div>
      <div class="linha-acoes"><button type="button" class="btn" data-cancelar>Cancelar</button><button class="btn primario">${u ? "Guardar alterações" : "Adicionar vigilante"}</button></div>
    </form>`);
  $("#formUtilizador [data-cancelar]").onclick = fecharModal;
  $("#formUtilizador").onsubmit = async ev => {
    ev.preventDefault();
    const f = ev.target;
    const corpo = { numero: f.numero.value.trim(), numero_vigilante: f.numero_vigilante.value.trim() || null, nome: f.nome.value.trim(), perfil: f.perfil.value, ativo: f.ativo.checked, password: f.password.value || null };
    try {
      if (u) await api("PUT", `/api/utilizadores/${u.id}`, corpo); else await api("POST", "/api/utilizadores", corpo);
      toast(u ? "Conta atualizada." : `${corpo.nome} adicionado.`, "ok");
      fecharModal(); carregarUtilizadores();
    } catch (e) { toast(e.message, "erro"); }
  };
}

async function carregarTurnos() {
  try {
    const lista = await api("GET", "/api/turnos?limite=100");
    $("#corpoTurnos").innerHTML = lista.length ? lista.map(t => `<tr>
      <td class="num">${t.id}</td>
      <td><b>${esc(t.vigilante)}</b> <span class="mini">n.º ${esc(t.numero)}</span></td>
      <td class="num">${fmtDH(t.inicio)}</td>
      <td class="num">${t.fim ? fmtDH(t.fim) : '<span class="estado curso">Em turno</span>'}</td>
      <td class="num">${duracao(t.inicio, t.fim)}</td>
      <td class="num">${t.registos}</td>
      <td class="det">${esc(t.notas_fim || "")}</td>
      <td class="acoes">
        <button class="btn peq" data-ver-turno="${t.id}">Ver registos</button>
        ${t.fim ? "" : `<button class="btn peq sinal" data-terminar-turno="${t.id}">Terminar</button>`}
      </td></tr>`).join("") : `<tr><td colspan="8" class="subtil">Ainda não há turnos.</td></tr>`;
  } catch (e) { toast(e.message, "erro"); }
}

async function carregarEnvios() {
  try {
    const [modelos, log] = await Promise.all([api("GET", "/api/modelos"), api("GET", "/api/envios?limite=30")]);
    $("#listaModelosAdmin").innerHTML = modelos.length ? modelos.map(m => `
      <div class="envio"><div>
        <b>${esc(m.nome)}</b>
        ${m.ao_fechar_turno ? '<span class="etiqueta auto">Automático no fim do turno</span>' : ""}
        ${m.ativo ? "" : '<span class="etiqueta off">Desativado</span>'}
        <div class="subtil">${descreverModelo(m)}</div></div>
        <button class="btn" data-editar-modelo='${esc(JSON.stringify(m))}'>Editar</button></div>`).join("")
      : `<p class="subtil" style="margin:0">Crie o primeiro envio, por exemplo "Relatório de fim de turno" para a direção, enviado automaticamente.</p>`;
    $("#corpoEnviosLog").innerHTML = log.length ? log.map(e => `<tr>
      <td class="num" style="white-space:nowrap">${fmtDH(e.quando)}</td><td>${esc(e.descricao || "")}</td><td>${esc(e.utilizador || "—")}</td>
      <td>${esc(e.destinatarios || "")}</td><td class="num">${e.registos ?? ""}</td>
      <td>${e.sucesso ? '<span class="estado curso">Enviado</span>' : `<span class="estado" style="color:var(--perigo)">Falhou</span><div class="mini">${esc(e.erro || "")}</div>`}</td></tr>`).join("")
      : `<tr><td colspan="6" class="subtil">Ainda não foram enviados e-mails.</td></tr>`;
  } catch (e) { toast(e.message, "erro"); }
}

function abrirFormModelo(m = null) {
  const tipos = m && m.tipos ? m.tipos.split(",") : [];
  const marc = (cond) => (cond ? "checked" : "");
  abrirModal(m ? "Editar envio" : "Novo envio por e-mail", `
    <form id="formModelo" autocomplete="off">
      <div class="grelha-form">
        <label class="campo largo">Nome do envio <span class="req">*</span><input type="text" name="nome" required value="${esc(m ? m.nome : "")}" placeholder="ex.: Relatório de fim de turno" data-foco></label>
        <label class="campo">Período
          <select name="periodo">${Object.entries(PERIODOS).map(([k, v]) => `<option value="${k}" ${m && m.periodo === k ? "selected" : ""}>${v}</option>`).join("")}</select>
        </label>
        <label class="campo">Estado
          <select name="estado"><option value="todos">Todos</option><option value="ativos" ${m && m.estado === "ativos" ? "selected" : ""}>Só em curso</option><option value="concluidos" ${m && m.estado === "concluidos" ? "selected" : ""}>Só concluídos</option></select>
        </label>
        <div class="largo"><div class="campo">Tipos de registo <small>nenhum marcado = todos</small></div>
          ${Object.entries(TIPOS).map(([k, t]) => `<label class="check" style="display:inline-flex; margin-right:1.2rem"><input type="checkbox" name="tipo" value="${k}" ${marc(tipos.includes(k))}> ${esc(t.curto)}</label>`).join("")}
        </div>
        <label class="campo">Sala ou departamento <small>opcional</small><input type="text" name="sala" list="dl-departamento" value="${esc(m && m.sala ? m.sala : "")}"></label>
        <label class="campo">Assunto <small>opcional</small><input type="text" name="assunto" value="${esc(m && m.assunto ? m.assunto : "")}"></label>
        <label class="campo largo">Destinatários <span class="req">*</span> <small>separados por vírgula</small><input type="text" name="destinatarios" required value="${esc(m ? m.destinatarios : "")}"></label>
        <div><div class="campo">Formato</div>
          <label class="check"><input type="checkbox" name="incluir_tabela" ${marc(!m || m.incluir_tabela)}> Tabela no corpo</label>
          <label class="check"><input type="checkbox" name="anexo_csv" ${marc(!m || m.anexo_csv)}> Anexo CSV</label>
          <label class="check"><input type="checkbox" name="anexo_pdf" ${marc(m && m.anexo_pdf)}> Anexo PDF</label>
        </div>
        <div><div class="campo">Quando</div>
          <label class="check"><input type="checkbox" name="ao_fechar_turno" ${marc(m && m.ao_fechar_turno)}> Enviar automaticamente no fim de cada turno</label>
          <label class="check"><input type="checkbox" name="ativo" ${marc(!m || m.ativo)}> Ativo</label>
        </div>
      </div>
      <div class="linha-acoes">
        ${m ? '<button type="button" class="btn perigo esq" id="btnApagarModelo">Apagar envio</button>' : ""}
        <button type="button" class="btn" data-cancelar>Cancelar</button><button class="btn primario">${m ? "Guardar envio" : "Criar envio"}</button>
      </div>
    </form>`);
  $("#formModelo [data-cancelar]").onclick = fecharModal;
  if (m) $("#btnApagarModelo").onclick = async () => {
    if (!confirm(`Apagar o envio "${m.nome}"?`)) return;
    try { await api("DELETE", `/api/modelos/${m.id}`); toast("Envio apagado.", "ok"); fecharModal(); carregarEnvios(); } catch (e) { toast(e.message, "erro"); }
  };
  $("#formModelo").onsubmit = async ev => {
    ev.preventDefault();
    const f = ev.target;
    const corpo = {
      nome: f.nome.value.trim(), periodo: f.periodo.value, estado: f.estado.value,
      tipos: $$('input[name="tipo"]:checked', f).map(i => i.value), sala: f.sala.value.trim() || null,
      assunto: f.assunto.value.trim() || null, destinatarios: f.destinatarios.value.trim(),
      incluir_tabela: f.incluir_tabela.checked, anexo_csv: f.anexo_csv.checked, anexo_pdf: f.anexo_pdf.checked,
      ao_fechar_turno: f.ao_fechar_turno.checked, disponivel_vigilantes: false, ativo: f.ativo.checked,
    };
    try {
      if (m) await api("PUT", `/api/modelos/${m.id}`, corpo); else await api("POST", "/api/modelos", corpo);
      toast(m ? "Envio guardado." : "Envio criado.", "ok"); fecharModal(); carregarEnvios();
    } catch (e) { toast(e.message, "erro"); }
  };
}

async function carregarDefinicoes() {
  try {
    const cfg = await api("GET", "/api/definicoes");
    const form = $("#formDefinicoes");
    for (const [k, v] of Object.entries(cfg)) {
      const el = form.elements[k];
      if (!el) continue;
      if (el.type === "checkbox") el.checked = !!v; else el.value = v ?? "";
    }
  } catch (e) { toast(e.message, "erro"); }
}

async function carregarViaturas() {
  try {
    const lista = await api("GET", "/api/viaturas");
    $("#corpoViaturas").innerHTML = lista.length ? lista.map(v => `<tr>
      <td>${mat(v.matricula)}</td><td>${esc(v.modelo || "")}</td><td class="num">${v.km_atual ?? ""}</td>
      <td>${!v.ativa ? '<span class="estado fim">Inativa</span>' : v.fora_com ? `<span class="estado curso">Fora, com ${esc(v.fora_com)}</span>` : '<span class="estado fim">No parque</span>'}</td>
      <td class="acoes"><button class="btn peq" data-viatura-editar='${esc(JSON.stringify(v))}'>Editar</button>
        <button class="btn peq perigo" data-viatura-apagar="${esc(v.matricula)}">Remover</button></td></tr>`).join("")
      : `<tr><td colspan="5" class="subtil">Ainda sem viaturas.</td></tr>`;
  } catch (e) { toast(e.message, "erro"); }
}

async function carregarFuncionariosAdmin() {
  try {
    const lista = await api("GET", "/api/funcionarios");
    estado.funcionarios = lista;
    $("#corpoFuncionarios").innerHTML = lista.length ? lista.map(f => `<tr>
      <td class="num">${esc(f.numero || "")}</td><td><b>${esc(f.nome)}</b></td><td>${esc(f.departamento || "")}</td><td>${esc(f.empresa || "")}</td>
      <td>${!f.ativo ? '<span class="estado fim">Inativo</span>' : f.no_interior_desde ? `<span class="estado curso">No interior desde ${esc(fmtHora(f.no_interior_desde))}</span>` : '<span class="estado fim">Ativo</span>'}</td>
      <td class="acoes"><button class="btn peq" data-func-editar='${esc(JSON.stringify(f))}'>Editar</button>
        <button class="btn peq perigo" data-func-apagar="${f.id}" data-func-nome="${esc(f.nome)}">Remover</button></td></tr>`).join("")
      : `<tr><td colspan="6" class="subtil">Ainda sem funcionários. Adicione-os um a um ou importe um ficheiro CSV.</td></tr>`;
  } catch (e) { toast(e.message, "erro"); }
}

/* ================================================================= chaves */
const filtroChaves = { estado: "", q: "", edificio: "" };
let quadro = [];
estado.edificios = [];
const PALETA = [
  ["Azul", "#2f6db5"], ["Amarelo", "#e0b81f"], ["Verde", "#2e8b57"], ["Vermelho", "#c0392b"], ["Laranja", "#e67e22"],
  ["Roxo", "#8e44ad"], ["Rosa", "#d35d9c"], ["Castanho", "#8b5a2b"], ["Cinzento", "#7f8c8d"], ["Preto", "#2b2b2b"], ["Branco", "#f4f4f4"],
];
const SEM_EDIFICIO = "#9aa5a8";

function corTexto(hex) {
  const h = (hex || "#888888").replace("#", "");
  const [r, g, b] = [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16) / 255).map(c => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.4 ? "#1b2a30" : "#ffffff";
}
const varsCor = cor => `--ed:${cor || SEM_EDIFICIO};--ed-txt:${corTexto(cor || SEM_EDIFICIO)}`;
const nomeCor = hex => (PALETA.find(([, c]) => c === (hex || "").toLowerCase()) || [hex])[0];
function edificioDe(id) { return estado.edificios.find(e => e.id === Number(id)); }

async function carregarEdificios() {
  try { estado.edificios = await api("GET", "/api/edificios"); } catch (e) { estado.edificios = []; }
  preencherSelectsEdificios();
  return estado.edificios;
}

function preencherSelectsEdificios() {
  $$("[data-select-edificio]").forEach(sel => {
    const modo = sel.dataset.selectEdificio, atual = sel.value;
    const opcoes = estado.edificios.map(e => `<option value="${e.id}">${esc(e.nome)} (${esc(nomeCor(e.cor))})</option>`).join("");
    sel.innerHTML = (modo === "todos" ? `<option value="">Todos os edifícios</option><option value="0">Sem edifício</option>`
      : modo === "opcional" ? `<option value="">Sem edifício</option>` : "") + opcoes;
    if ([...sel.options].some(o => o.value === atual)) sel.value = atual;
  });
}

async function carregarChaves() {
  try {
    const [lista, mov] = await Promise.all([api("GET", "/api/chaves"), api("GET", "/api/registos?tipos=chave&limite=15"), carregarEdificios()]);
    quadro = lista;
    renderSegEdificios();
    renderQuadro();
    $("#corpoMovChaves").innerHTML = mov.itens.length ? mov.itens.map(r => `<tr>
      <td>${chaveMini(r.chave, r.chave_cor)}</td><td>${r.edificio ? `<span class="ed-nome" style="${varsCor(r.chave_cor)}">${esc(r.edificio)}</span>` : ""}</td>
      <td>${esc(r.departamento || "")}</td>
      <td><b>${esc(r.nome)}</b>${r.empresa ? `<div class="mini">${esc(r.empresa)}</div>` : ""}</td>
      <td class="num">${fmtDH(r.hora_inicio)}</td>
      <td class="num">${r.hora_fim ? fmtDH(r.hora_fim) : '<span class="estado curso" style="color:var(--chave)">Por devolver</span>'}</td>
      <td class="num">${duracao(r.hora_inicio, r.hora_fim)}</td>
      <td>${esc(r.registado_por || "—")}${r.fechado_por_nome && r.fechado_por_nome !== r.registado_por ? `<div class="mini">devolução: ${esc(r.fechado_por_nome)}</div>` : ""}</td></tr>`).join("")
      : `<tr><td colspan="8" class="subtil">Ainda não há movimentos de chaves.</td></tr>`;
  } catch (e) { if (e.status !== 401) toast(e.message, "erro"); }
}

function renderSegEdificios() {
  const seg = $("#segEdificios");
  const temSem = quadro.some(c => !c.edificio_id && (c.ativa || ehAdmin()));
  seg.classList.toggle("hidden", estado.edificios.length < 2 && !(estado.edificios.length && temSem));
  if (filtroChaves.edificio && filtroChaves.edificio !== "0" && !edificioDe(filtroChaves.edificio)) filtroChaves.edificio = "";
  seg.innerHTML = `<button data-edificio="" class="${filtroChaves.edificio === "" ? "ativo" : ""}">Todos os edifícios</button>` +
    estado.edificios.map(e => `<button data-edificio="${e.id}" style="${varsCor(e.cor)}" class="${filtroChaves.edificio === String(e.id) ? "ativo" : ""}"><i></i>${esc(e.nome)}</button>`).join("") +
    (temSem ? `<button data-edificio="0" style="${varsCor(SEM_EDIFICIO)}" class="${filtroChaves.edificio === "0" ? "ativo" : ""}"><i></i>Sem edifício</button>` : "");
}

function etiquetaChave(c) {
  return `<button class="etiqueta-chave com-cor ${c.registo_id ? "entregue" : ""} ${c.ativa ? "" : "inativa"}" style="${varsCor(c.cor)}" data-chave='${esc(JSON.stringify(c))}'
      aria-label="Chave ${esc(c.codigo)}${c.edificio ? ` do ${esc(c.edificio)}` : ""}${c.sala ? `, ${esc(c.sala)}` : ""}${c.registo_id ? `, entregue a ${esc(c.entregue_a)}` : ", no quadro"}">
      <span class="codigo">${esc(c.codigo)}</span>
      <span class="sala">${esc(c.sala || c.descricao || "")}</span>
      <span class="situacao">${!c.ativa ? "Desativada" : c.registo_id ? `<b>${esc(c.entregue_a)}</b>há ${duracao(c.desde)}` : "No quadro"}</span>
    </button>`;
}

function renderQuadro() {
  const termos = filtroChaves.q.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().split(/\s+/).filter(Boolean);
  const visiveis = quadro.filter(c => c.ativa || ehAdmin());
  const entregues = visiveis.filter(c => c.registo_id).length;
  $("#contadorChaves").textContent = visiveis.length ? `${entregues} de ${visiveis.length} entregues` : "";
  if (!visiveis.length) {
    $("#quadroChaves").innerHTML = `<div class="livro-vazio"><b>O quadro de chaves está vazio</b>
      Use "Entregar chave" e a chave entra no quadro automaticamente.${ehAdmin() ? " Também pode criar os edifícios e as chaves em Administração, Chaves." : ""}</div>`;
    return;
  }
  const lista = visiveis.filter(c => {
    if (filtroChaves.estado === "quadro" && c.registo_id) return false;
    if (filtroChaves.estado === "entregue" && !c.registo_id) return false;
    if (filtroChaves.edificio !== "" && String(c.edificio_id || 0) !== filtroChaves.edificio) return false;
    const txt = [c.codigo, c.sala, c.descricao, c.entregue_a, c.entidade, c.edificio].filter(Boolean).join(" ").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    return termos.every(t => txt.includes(t));
  });
  if (!lista.length) { $("#quadroChaves").innerHTML = `<div class="livro-vazio"><b>Sem resultados</b>Nenhuma chave corresponde à pesquisa.</div>`; return; }
  // agrupa por edifício, mantendo a ordem do servidor
  const grupos = [];
  for (const c of lista) {
    const chave = c.edificio_id || 0;
    let g = grupos.find(x => x.id === chave);
    if (!g) grupos.push(g = { id: chave, nome: c.edificio || "Sem edifício", descricao: c.edificio_descricao || "", cor: c.cor || SEM_EDIFICIO, chaves: [] });
    g.chaves.push(c);
  }
  $("#quadroChaves").innerHTML = grupos.map(g => {
    const todas = visiveis.filter(c => (c.edificio_id || 0) === g.id);
    const n = todas.filter(c => c.registo_id).length;
    return `<section class="grupo-edificio" style="${varsCor(g.cor)}">
      <header><span class="amostra"></span><h3>${esc(g.nome)}</h3>${g.descricao ? `<span class="ed-descricao">${esc(g.descricao)}</span>` : ""}<span class="subtil">${n ? `${n} de ${todas.length} entregues` : `${todas.length} chaves, todas no quadro`}</span></header>
      <div class="quadro-chaves">${g.chaves.map(etiquetaChave).join("")}</div>
    </section>`;
  }).join("");
}

function acaoChave(c) {
  const nome = `${c.codigo}${c.edificio ? ` do ${c.edificio}` : ""}`;
  if (!c.ativa) { toast(`A chave ${nome} está desativada.`, "erro"); return; }
  if (!c.registo_id) { abrirFormulario("chave", null, { chave: c.codigo, departamento: c.sala || "", edificio_id: c.edificio_id || "" }); return; }
  abrirModal(`Devolução da chave ${esc(nome)}`, `
    <p style="margin-top:0">${chaveMini(c.codigo, c.cor)} ${c.edificio ? `<span class="ed-nome" style="${varsCor(c.cor)}">${esc(c.edificio)}</span>` : ""} ${esc(c.sala || "")}</p>
    <p>Entregue a <b>${esc(c.entregue_a)}</b>${c.entidade ? ` (${esc(c.entidade)})` : ""} às ${esc(fmtHora(c.desde))}, há ${duracao(c.desde)}${c.entregue_por ? `, por ${esc(c.entregue_por)}` : ""}.</p>
    <div class="linha-acoes">
      <button class="btn" data-cancelar>Cancelar</button>
      <button class="btn saida grande" id="btnDevolver">${ICONES.certo}Registar devolução</button>
    </div>`, { estreita: true, cor: c.cor || "var(--chave)" });
  $("#modalCorpo [data-cancelar]").onclick = fecharModal;
  $("#btnDevolver").onclick = async () => {
    try {
      await api("POST", `/api/registos/${c.registo_id}/fechar`, {});
      toast(`Chave ${nome} devolvida por ${c.entregue_a}.`, "ok");
      fecharModal(); atualizarTudo();
    } catch (e) { toast(e.message, "erro"); }
  };
}

/* ---------------------------------------------------- administração: chaves */
let cacheChavesAdmin = [];

async function carregarChavesAdmin() {
  await carregarEdificios();
  renderEdificiosAdmin();
  try { cacheChavesAdmin = await api("GET", "/api/chaves"); } catch (e) { toast(e.message, "erro"); return; }
  renderChavesAdmin();
}

function renderEdificiosAdmin() {
  $("#listaEdificios").innerHTML = estado.edificios.length ? estado.edificios.map(e => `
    <div class="cartao-edificio" style="${varsCor(e.cor)}">
      <span class="amostra">1</span>
      <div><b>${esc(e.nome)}</b>${e.descricao ? `<span class="mini">${esc(e.descricao)}</span>` : ""}<span class="mini">${esc(nomeCor(e.cor))}, ${e.n_chaves} chave(s)${e.n_entregues ? `, ${e.n_entregues} entregue(s)` : ""}</span></div>
      <button class="btn peq" data-edificio-editar='${esc(JSON.stringify(e))}'>Editar</button>
      <button class="btn peq perigo" data-edificio-apagar='${esc(JSON.stringify(e))}'>Remover</button>
    </div>`).join("")
    : `<p class="subtil" style="margin:0">Ainda não há edifícios. Adicione o primeiro abaixo, por exemplo "Edifício 6" com a cor azul.</p>`;
}

function renderChavesAdmin() {
  const filtro = $("#filtroEdificioAdmin").value;
  const lista = cacheChavesAdmin.filter(c => filtro === "" || String(c.edificio_id || 0) === filtro);
  $("#contagemChavesAdmin").textContent = `${lista.length} chave(s)`;
  $("#corpoChavesAdmin").innerHTML = lista.length ? lista.map(c => `<tr>
      <td>${c.edificio ? `<span class="ed-nome" style="${varsCor(c.cor)}">${esc(c.edificio)}</span>` : '<span class="subtil">Sem edifício</span>'}</td>
      <td>${chaveMini(c.codigo, c.cor)}</td><td>${esc(c.sala || "")}</td><td class="det">${esc(c.descricao || "")}</td>
      <td>${!c.ativa ? '<span class="estado fim">Desativada</span>' : c.registo_id ? `<span class="estado curso" style="color:var(--chave)">Com ${esc(c.entregue_a)}</span>` : '<span class="estado fim">No quadro</span>'}</td>
      <td class="acoes"><button class="btn peq" data-chave-editar='${esc(JSON.stringify(c))}'>Editar</button>
        <button class="btn peq perigo" data-chave-apagar='${esc(JSON.stringify({ id: c.id, codigo: c.codigo, edificio: c.edificio }))}'>Remover</button></td></tr>`).join("")
    : `<tr><td colspan="6" class="subtil">Sem chaves${filtro !== "" ? " neste edifício" : ""}. Use "Criar chaves numeradas" ao lado.</td></tr>`;
}

function montarPaleta(corAtual) {
  const f = $("#formEdificio");
  const atual = (corAtual || PALETA[0][1]).toLowerCase();
  $("#paletaCores").innerHTML = PALETA.map(([nome, cor]) =>
    `<button type="button" title="${nome}" aria-label="${nome}" data-cor="${cor}" style="background:${cor}" class="${cor === atual ? "escolhida" : ""}"></button>`).join("") +
    `<input type="color" name="cor" value="${atual}" title="Outra cor" aria-label="Escolher outra cor">`;
  $$("#paletaCores [data-cor]").forEach(b => b.onclick = () => { f.cor.value = b.dataset.cor; montarPaleta(b.dataset.cor); });
  f.cor.oninput = () => $$("#paletaCores [data-cor]").forEach(b => b.classList.toggle("escolhida", b.dataset.cor === f.cor.value.toLowerCase()));
}

/* ================================================================= e-mail */
const correio = { contagem: null, ultimoId: 0, arquivo: false, q: "", selecionado: null, lista: [] };

function tocarAviso() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [[880, 0], [660, 0.22]].forEach(([freq, t]) => {
      const osc = ctx.createOscillator(), g = ctx.createGain();
      osc.type = "sine"; osc.frequency.value = freq;
      g.gain.setValueAtTime(0.0001, ctx.currentTime + t);
      g.gain.exponentialRampToValueAtTime(0.25, ctx.currentTime + t + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + t + 0.35);
      osc.connect(g).connect(ctx.destination); osc.start(ctx.currentTime + t); osc.stop(ctx.currentTime + t + 0.4);
    });
  } catch (e) { /* sem som disponível */ }
}

/* =============================================================== notas */
const TIPOS_NOTA = { incidente: "Incidente", avaria: "Avaria", informacao: "Informação", outro: "Outro" };
const notas = { lista: [], filtro: "", q: "", envio: "imediato", temDest: false };
const chaveVistas = () => `portaria_notas_vistas_${estado.eu ? estado.eu.id : 0}`;
function notaNova(n) {
  const visto = localStorage.getItem(chaveVistas()) || "";
  return n.criado_por !== (estado.eu && estado.eu.id) && n.criado_em > visto;
}
async function verificarNotas() {
  if (!estado.eu || $("#app").classList.contains("hidden")) return;
  let r; try { r = await api("GET", "/api/notas?limite=50"); } catch (e) { return; }
  if ($("#vista-notas").classList.contains("ativa")) { notas.lista = r.itens; desenharNotas(); return marcarNotasVistas(); }
  const n = r.itens.filter(notaNova).length;
  $("#badgeNotas").textContent = n; $("#badgeNotas").classList.toggle("hidden", !n);
}
function marcarNotasVistas() {
  const ultima = notas.lista.reduce((m, n) => (n.criado_em > m ? n.criado_em : m), "");
  if (ultima) setTimeout(() => localStorage.setItem(chaveVistas(), ultima), 4000);   // o destaque "Nova" fica alguns segundos
  $("#badgeNotas").classList.add("hidden");
}
async function carregarNotas(ao_abrir) {
  try {
    const r = await api("GET", `/api/notas?limite=300${notas.q ? `&q=${encodeURIComponent(notas.q)}` : ""}`);
    Object.assign(notas, { lista: r.itens, envio: r.envio, temDest: r.tem_destinatarios });
  } catch (e) { toast(e.message, "erro"); return; }
  const aviso = !notas.temDest || notas.envio === "desligado" ? "Fica visível para todos os vigilantes."
    : notas.envio === "imediato" ? "Fica visível para todos os vigilantes e segue logo por e-mail para a administração."
    : "Fica visível para todos os vigilantes e segue por e-mail para a administração no fim do turno.";
  $("#notaAvisoEnvio").textContent = aviso;
  $(".nota-urgente small").textContent = notas.temDest && notas.envio !== "desligado" ? "a administração recebe logo o e-mail" : "fica destacada a vermelho";
  const locais = new Set([...(estado.edificios || []).map(e => e.nome), ...notas.lista.map(n => n.local).filter(Boolean)]);
  $("#dl-locais-nota").innerHTML = [...locais].map(l => `<option value="${esc(l)}">`).join("");
  desenharNotas();
  if (ao_abrir) marcarNotasVistas();
}
function estadoEmailNota(n) {
  if (n.email_estado === "enviada") return `<span class="email-ok" title="${esc(n.email_para || "")}">✉ Enviada por e-mail às ${esc(fmtHora(n.email_em))}</span>`;
  if (n.email_estado === "a_enviar") return `<span>✉ A enviar…</span>`;
  if (n.email_estado === "erro") return `<span class="email-erro" title="${esc(n.email_erro || "")}">✉ Não foi possível enviar</span>`;
  if (n.email_estado === "pendente") return `<span>✉ ${notas.envio === "fim_turno" ? "Segue no fim do turno" : "Por enviar"}</span>`;
  return "";
}
function desenharNotas() {
  const f = notas.filtro;
  const lista = notas.lista.filter(n => !f || (f === "urgente" ? n.urgente : n.tipo === f));
  if (!lista.length) {
    $("#listaNotas").innerHTML = `<div class="bloco vazio">${notas.lista.length ? "Não há notas com este filtro." : "Ainda não há notas. Use o formulário para deixar a primeira."}</div>`;
    return;
  }
  let dia = "", html = "";
  const hoje = isoData(new Date()), ontem = isoData(new Date(Date.now() - 864e5));
  for (const n of lista) {
    const d = n.criado_em.slice(0, 10);
    if (d !== dia) {
      dia = d;
      const dt = paraDate(n.criado_em);
      html += `<div class="dia-notas">${d === hoje ? "Hoje" : d === ontem ? "Ontem" : dt.toLocaleDateString("pt-PT", { weekday: "long", day: "numeric", month: "long" })}</div>`;
    }
    html += `<article class="nota t-${esc(n.tipo)}${n.urgente ? " urgente" : ""}">
      <div class="nota-topo">
        <span class="nota-tipo">${esc(TIPOS_NOTA[n.tipo] || n.tipo)}</span>
        ${n.urgente ? '<span class="nota-urg">URGENTE</span>' : ""}
        ${notaNova(n) ? '<span class="nota-nova">Nova</span>' : ""}
        ${n.local ? `<span class="nota-local">${esc(n.local)}</span>` : ""}
        <span class="nota-hora">${esc(hm(paraDate(n.criado_em)))}</span>
      </div>
      <p class="nota-texto">${esc(n.texto)}</p>
      <div class="nota-rodape">
        <span>${esc(n.autor || "—")}${n.autor_numero ? ` · n.º ${esc(n.autor_numero)}` : ""}</span>
        ${estadoEmailNota(n)}
        ${ehAdmin() ? `<span class="acoes">
          <button class="btn peq" data-nota-enviar="${n.id}">${n.email_estado === "enviada" ? "Reenviar" : "Enviar agora"}</button>
          <button class="btn peq perigo" data-nota-apagar="${n.id}">Apagar</button></span>` : ""}
      </div>
    </article>`;
  }
  $("#listaNotas").innerHTML = html;
}
async function carregarCfgNotas() {
  try {
    const c = await api("GET", "/api/notas/config"), f = $("#formCfgNotas");
    f.destinatarios.value = c.destinatarios || "";
    f.querySelector(`[name=envio][value="${c.envio}"]`).checked = true;
    f.urgentes_logo.checked = !!c.urgentes_logo;
  } catch (e) { toast(e.message, "erro"); }
}

async function verificarCorreio() {
  if (!estado.eu || $("#app").classList.contains("hidden")) return;
  let e;
  try { e = await api("GET", "/api/emails/estado"); } catch (err) { return; }
  const n = e.nao_lidos;
  const badge = $("#badgeEmail"), farol = $("#farolEmail");
  badge.textContent = n; badge.classList.toggle("hidden", !n);
  farol.classList.toggle("hidden", !n);
  $("#farolTexto").textContent = n === 1 ? "1 e-mail por ler" : `${n} e-mails por ler`;
  document.title = `${n ? `(${n}) ` : ""}Portaria, ${estado.info.empresa}`;
  const chegou = e.ultimo && correio.contagem !== null && e.ultimo.id > correio.ultimoId;
  if (chegou) {
    farol.classList.remove("novo"); void farol.offsetWidth; farol.classList.add("novo");
    toast(`Chegou e-mail de ${e.ultimo.de_nome || e.ultimo.de_email}: ${e.ultimo.assunto}`, "ok");
    if (localStorage.getItem("portaria_som") !== "0") tocarAviso();
    if ($("#vista-email").classList.contains("ativa")) carregarEmails();
  }
  correio.contagem = n;
  if (e.ultimo) correio.ultimoId = Math.max(correio.ultimoId, e.ultimo.id);
  // estado da ligação, visível no separador
  let txt;
  if (!e.ativo) txt = ehAdmin() ? "A receção de e-mail está desligada. Ligue-a em Administração, Servidor de e-mail." : "A receção de e-mail ainda não foi configurada pela administração.";
  else if (e.erro) txt = `<span class="erro">Sem ligação à caixa de correio: ${esc(e.erro)}</span>`;
  else txt = `${esc(e.endereco)}, verificado ${e.ultima_verificacao ? `às ${esc(fmtHora(e.ultima_verificacao))}` : "em breve"}, a cada ${e.intervalo} s.`;
  $("#estadoEmail").innerHTML = txt;
}

async function carregarEmails() {
  try {
    const lista = await api("GET", `/api/emails?${query({ arquivo: correio.arquivo ? "true" : "", q: correio.q })}`);
    correio.lista = lista;
    $("#tituloCaixa").firstChild.textContent = correio.arquivo ? "Arquivo" : "Caixa de entrada";
    $("#contadorEmails").textContent = lista.length ? lista.length : "";
    $("#listaEmails").innerHTML = lista.length ? lista.map(itemEmail).join("")
      : `<div class="livro-vazio"><b>${correio.arquivo ? "Arquivo vazio" : "Sem e-mails"}</b>${correio.q ? "Nenhum e-mail corresponde à pesquisa." : correio.arquivo ? "Os e-mails arquivados aparecem aqui." : "Os e-mails novos aparecem aqui e acendem o aviso no topo."}</div>`;
    if (correio.selecionado && !lista.some(m => m.id === correio.selecionado)) correio.selecionado = null;
    if (!correio.selecionado) $("#leituraEmail").innerHTML = `<div class="livro-vazio"><b>Escolha um e-mail</b>O conteúdo aparece aqui.</div>`;
  } catch (e) { if (e.status !== 401) toast(e.message, "erro"); }
}

function itemEmail(m) {
  const quando = paraDate(m.data_envio || m.recebido_em);
  const hora = quando ? (isoData(quando) === isoData(new Date()) ? hm(quando) : `${pad(quando.getDate())}/${pad(quando.getMonth() + 1)}`) : "";
  return `<button class="item-email ${m.lido ? "" : "por-ler"} ${correio.selecionado === m.id ? "selecionado" : ""}" data-email="${m.id}">
    <span class="ponto"></span>
    <span class="de">${esc(m.de_nome || m.de_email)}</span>
    <span class="hora">${m.n_anexos ? "📎 " : ""}${hora}</span>
    <span class="assunto">${esc(m.assunto)}</span>
    <span class="previa">${esc(m.previa || "")}</span>
  </button>`;
}

const tamanho = b => (b < 1024 ? `${b} B` : b < 1048576 ? `${Math.round(b / 1024)} KB` : `${(b / 1048576).toFixed(1)} MB`);

function htmlSeguro(conteudo) {
  // Mostrado numa moldura isolada: sem scripts, sem formulários e sem carregar nada da internet.
  const limpo = conteudo.replace(/<script[\s\S]*?<\/script>/gi, "").replace(/<meta[^>]*http-equiv[^>]*>/gi, "");
  const csp = `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; font-src data:">`;
  const base = `<base target="_blank"><style>body{font-family:Barlow,Segoe UI,Arial,sans-serif;font-size:15px;color:#1b2a30;margin:14px;overflow-wrap:anywhere}img{max-width:100%}img[src^="http"],img[src^="//"]{display:none}</style>`;
  return csp + base + limpo;
}

async function abrirEmail(id) {
  correio.selecionado = id;
  $$(".item-email").forEach(b => b.classList.toggle("selecionado", Number(b.dataset.email) === id));
  try {
    const m = await api("GET", `/api/emails/${id}`);
    const item = $(`.item-email[data-email="${id}"]`);
    if (item) item.classList.remove("por-ler");
    const lidos = m.leitores.map(l => `${esc(l.nome)} (${esc(fmtHora(l.lido_em))})`).join(", ");
    $("#leituraEmail").innerHTML = `
      <h2>${esc(m.assunto)}</h2>
      <dl class="meta">
        <dt>De</dt><dd><b>${esc(m.de_nome || "")}</b> ${m.de_email ? `&lt;${esc(m.de_email)}&gt;` : ""}</dd>
        ${m.para ? `<dt>Para</dt><dd>${esc(m.para)}</dd>` : ""}
        ${m.cc ? `<dt>Cc</dt><dd>${esc(m.cc)}</dd>` : ""}
        <dt>Data</dt><dd class="num">${esc(fmtDH(m.data_envio || m.recebido_em))}</dd>
      </dl>
      <div class="lido-por">Lido por ${lidos || "—"}${m.arquivado ? `. Arquivado por ${esc(m.arquivado_por_nome || "—")} (${esc(fmtHora(m.arquivado_em))})` : ""}.</div>
      <div class="linha-acoes" style="justify-content:flex-start; margin-top:0">
        <button class="btn" data-arquivar="${m.id}" data-valor="${m.arquivado ? "0" : "1"}">${m.arquivado ? "Repor na entrada" : "Arquivar"}</button>
        ${m.html && m.texto ? `<button class="btn" id="btnAlternarVista">Ver só texto</button>` : ""}
        ${ehAdmin() ? `<button class="btn perigo" data-apagar-email="${m.id}">Apagar</button>` : ""}
      </div>
      ${m.anexos.length ? `<div class="anexos">${m.anexos.map(a => a.disponivel
        ? (ehPdf(a)
          ? `<span class="anexo-pdf"><button type="button" class="btn peq primario" data-abrir-pdf="${a.id}" data-pdf-nome="${esc(a.nome)}" title="Abrir o PDF aqui na aplicação">📄 Abrir ${esc(a.nome)} <span class="mini">${tamanho(a.tamanho)}</span></button><a class="btn peq" href="/api/emails/anexos/${a.id}" download title="Descarregar">⬇</a></span>`
          : `<a class="btn peq" href="/api/emails/anexos/${a.id}" download>📎 ${esc(a.nome)} <span class="mini">${tamanho(a.tamanho)}</span></a>`)
        : `<span class="btn peq" title="Anexo demasiado grande para guardar">📎 ${esc(a.nome)} (não guardado)</span>`).join("")}</div>` : ""}
      <div id="corpoEmail"></div>`;
    const mostrar = formatado => {
      const alvo = $("#corpoEmail");
      if (formatado && m.html) {
        alvo.innerHTML = `<iframe sandbox="allow-popups allow-popups-to-escape-sandbox" title="Conteúdo do e-mail"></iframe>`;
        $("iframe", alvo).srcdoc = htmlSeguro(m.html);
      } else alvo.innerHTML = `<div class="corpo-texto">${esc(m.texto || "(sem texto)")}</div>`;
      const b = $("#btnAlternarVista"); if (b) b.textContent = formatado ? "Ver só texto" : "Ver formatado";
    };
    let formatado = !!m.html;
    mostrar(formatado);
    const alternar = $("#btnAlternarVista");
    if (alternar) alternar.onclick = () => { formatado = !formatado; mostrar(formatado); };
    verificarCorreio();
  } catch (e) { toast(e.message, "erro"); }
}

async function carregarImap() {
  try {
    const c = await api("GET", "/api/imap");
    const f = $("#formImap");
    for (const [k, v] of Object.entries(c)) { const el = f.elements[k]; if (!el) continue; if (el.type === "checkbox") el.checked = !!v; else el.value = v ?? ""; }
  } catch (e) { toast(e.message, "erro"); }
}
function dadosImap() {
  const f = $("#formImap");
  return {
    imap_ativo: f.imap_ativo.checked, imap_host: f.imap_host.value.trim() || null, imap_port: parseInt(f.imap_port.value || "993", 10),
    imap_seguranca: f.imap_seguranca.value, imap_user: f.imap_user.value.trim() || null, imap_password: f.imap_password.value,
    imap_pasta: f.imap_pasta.value.trim() || "INBOX", imap_intervalo: parseInt(f.imap_intervalo.value || "60", 10),
    imap_verificar_cert: f.imap_verificar_cert.checked,
  };
}

/* ============================================================ impressoras */
const TIPO_IMP = { a4: "Folhas A4", talao80: "Talões 80 mm", talao58: "Talões 58 mm" };
const LIGACAO_IMP = { ipp: "IPP", ipps: "IPPS", raw: "RAW 9100" };

async function carregarImpressoras() {
  try {
    const lista = await api("GET", "/api/impressoras");
    $("#listaImpressoras").innerHTML = lista.length ? lista.map(i => `
      <div class="envio"><div>
        <b>${esc(i.nome)}</b>${i.predefinida ? '<span class="etiqueta auto">Predefinida</span>' : ""}${i.ativa ? "" : '<span class="etiqueta off">Desativada</span>'}
        <div class="subtil">${TIPO_IMP[i.tipo]}, ${LIGACAO_IMP[i.ligacao]}, ${esc(i.host)}:${i.porta}${i.ligacao !== "raw" ? esc(i.caminho || "") : ""}</div></div>
        <div class="grupo" style="display:flex; gap:.4rem">
          <button class="btn peq" data-testar-imp="${i.id}">Imprimir teste</button>
          <button class="btn peq" data-editar-imp='${esc(JSON.stringify(i))}'>Editar</button>
          <button class="btn peq perigo" data-apagar-imp='${esc(JSON.stringify({ id: i.id, nome: i.nome }))}'>Remover</button>
        </div></div>`).join("")
      : `<p class="subtil" style="margin:0">Ainda não há impressoras. Use "Procurar impressoras" ou adicione uma pelo endereço IP.</p>`;
  } catch (e) { toast(e.message, "erro"); }
}

function ajustarFormImpressora() {
  const f = $("#formImpressora");
  if (f.tipo.value !== "a4") f.ligacao.value = "raw";
  [...f.ligacao.options].forEach(o => (o.disabled = f.tipo.value !== "a4" && o.value !== "raw"));
  $(".campo-caminho", f).classList.toggle("hidden", f.ligacao.value === "raw");
  f.porta.placeholder = f.ligacao.value === "raw" ? "9100" : "631";
}

function preencherFormImpressora(i) {
  const f = $("#formImpressora");
  f.id.value = i.id || ""; f.nome.value = i.nome || ""; f.tipo.value = i.tipo || "a4"; f.ligacao.value = i.ligacao || "ipp";
  f.host.value = i.host || ""; f.porta.value = i.porta || ""; f.caminho.value = i.caminho || "/ipp/print";
  f.predefinida.checked = !!i.predefinida; f.ativa.checked = i.ativa === undefined ? true : !!i.ativa;
  $("#tituloFormImp").textContent = i.id ? "Editar impressora" : "Adicionar impressora";
  ajustarFormImpressora(); f.nome.focus();
}

/* ========================================================= importação CSV */
const MODELOS_CSV = {
  viaturas: "Matrícula;Marca e modelo;Km;Estado;Notas\nAA-12-BB;Renault Clio;45210;Ativa;\nCC-34-DD;Peugeot Partner;88020;Ativa;Técnicos\n",
  chaves: "Edifício;Código;Sala;Descrição;Estado\nEdifício 6;1;Sala 6.01;;Ativa\nEdifício 6;2;Sala 6.02;;Ativa\nEdifício 7;1;Receção;gancho 14;Ativa\n",
  funcionarios: "Nome;Sala/Departamento;Empresa;N.º;Estado\nJoão Silva;Contabilidade;Grupo Nova Imagem;101;Ativo\nInês Marques;Recursos Humanos;Grupo Nova Imagem;102;Ativo\nPedro Lopes;Manutenção;Light Film;;Ativo\n",
};

function descarregarTexto(nome, texto) {
  const blob = new Blob(["\ufeff" + texto], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = nome; document.body.appendChild(a); a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
}

async function exportarLista(tipo) {
  const celula = v => { const t = v == null ? "" : String(v); return /[;"\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t; };
  try {
    const lista = await api("GET", tipo === "viaturas" ? "/api/viaturas" : tipo === "funcionarios" ? "/api/funcionarios" : "/api/chaves");
    if (tipo === "funcionarios") {
      const linhasF = [["Nome", "Sala/Departamento", "Empresa", "N.º", "Estado", "Notas"], ...lista.map(f => [f.nome, f.departamento, f.empresa, f.numero, f.ativo ? "Ativo" : "Inativo", f.notas])];
      descarregarTexto(`funcionarios_${isoData(new Date())}.csv`, linhasF.map(l => l.map(celula).join(";")).join("\r\n") + "\r\n");
      return;
    }
    const linhas = tipo === "viaturas"
      ? [["Matrícula", "Marca e modelo", "Km", "Estado", "Notas"], ...lista.map(v => [v.matricula, v.modelo, v.km_atual, v.ativa ? "Ativa" : "Inativa", v.notas])]
      : [["Edifício", "Código", "Sala", "Descrição", "Estado"], ...lista.map(c => [c.edificio, c.codigo, c.sala, c.descricao, c.ativa ? "Ativa" : "Inativa"])];
    descarregarTexto(`${tipo === "viaturas" ? "frota" : "chaves"}_${isoData(new Date())}.csv`, linhas.map(l => l.map(celula).join(";")).join("\r\n") + "\r\n");
  } catch (e) { toast(e.message, "erro"); }
}

async function lerFicheiroTexto(ficheiro) {
  const bytes = await ficheiro.arrayBuffer();
  try { return new TextDecoder("utf-8", { fatal: true }).decode(bytes); }
  catch (e) { return new TextDecoder("windows-1252").decode(bytes); }  // CSV antigo do Excel
}

async function importarCSV(tipo, ficheiro) {
  if (ficheiro.size > 2_500_000) { toast("O ficheiro é demasiado grande (máximo 2,5 MB).", "erro"); return; }
  const conteudo = await lerFicheiroTexto(ficheiro);
  const atualizar = $(`#atualizar-${tipo}`).checked;
  let r;
  const edificio_id = tipo === "chaves" && $("#importEdificio").value ? Number($("#importEdificio").value) : null;
  const edDefeito = edificioDe(edificio_id);
  try { r = await api("POST", `/api/importar/${tipo}`, { conteudo, atualizar, simular: true, edificio_id }); }
  catch (e) { toast(e.message, "erro"); return; }
  const nome = tipo === "viaturas" ? "viatura(s)" : tipo === "funcionarios" ? "funcionário(s)" : "chave(s)";
  const total = r.novas + r.atualizadas;
  const exemplos = r.exemplos.map(x => tipo === "funcionarios"
    ? `<tr><td class="num">${esc(x.numero || "")}</td><td><b>${esc(x.nome)}</b></td><td>${esc(x.departamento || "")}</td><td>${esc(x.empresa || "")}</td><td>${x.ativo ? "Ativo" : "Inativo"}</td></tr>`
    : tipo === "viaturas"
    ? `<tr><td>${mat(x.matricula)}</td><td>${esc(x.modelo || "")}</td><td class="num">${x.km_atual ?? ""}</td><td>${x.ativa ? "Ativa" : "Inativa"}</td></tr>`
    : `<tr><td>${esc(x.edificio || (edDefeito ? edDefeito.nome : "Sem edifício"))}</td><td>${chaveMini(x.codigo)}</td><td>${esc(x.sala || "")}</td><td>${esc(x.descricao || "")}</td><td>${x.ativa ? "Ativa" : "Inativa"}</td></tr>`).join("");
  abrirModal(`Importar ${esc(ficheiro.name)}`, `
    <div class="resumo-turno">
      <div><span class="num">${r.novas}</span><small>${nome} ${tipo === "funcionarios" ? "novos" : "novas"}</small></div>
      <div><span class="num">${r.atualizadas}</span><small>a atualizar</small></div>
      <div><span class="num" style="${r.erros.length ? "color:var(--perigo)" : ""}">${r.erros.length}</span><small>linhas com erro</small></div>
    </div>
    ${r.edificios_novos && r.edificios_novos.length ? `<p class="aviso">Edifícios novos a criar: <b>${r.edificios_novos.map(esc).join(", ")}</b>. Recebem uma cor automática, que pode mudar depois.</p>` : ""}
    ${r.ignoradas ? `<p class="subtil">${r.ignoradas} já existem e não serão alteradas (a opção "Atualizar" está desligada).</p>` : ""}
    ${r.colunas_ignoradas && r.colunas_ignoradas.length ? `<p class="aviso">Colunas não reconhecidas, que não serão importadas: <b>${r.colunas_ignoradas.map(esc).join(", ")}</b>.</p>` : ""}
    ${r.com_cabecalho ? "" : `<p class="aviso">O ficheiro não tem cabeçalho. As colunas foram lidas pela ordem: ${tipo === "viaturas" ? "matrícula, modelo, km, estado, notas" : tipo === "funcionarios" ? "nome, departamento, n.º, empresa, estado, notas" : "código, sala, descrição, estado"}.</p>`}
    ${r.erros.length ? `<details ${r.erros.length < 8 ? "open" : ""} style="margin:.8rem 0"><summary><b>Linhas que não serão importadas</b></summary>
      <ul style="margin:.4rem 0; padding-left:1.2rem">${r.erros.slice(0, 50).map(e => `<li>Linha ${e.linha}: ${esc(e.erro)}</li>`).join("")}${r.erros.length > 50 ? `<li>… e mais ${r.erros.length - 50}</li>` : ""}</ul></details>` : ""}
    ${exemplos ? `<p class="subtil" style="margin-bottom:.3rem">Primeiras linhas:</p><div class="tabela-wrap"><table class="dados"><tbody>${exemplos}</tbody></table></div>` : ""}
    <div class="linha-acoes">
      <button class="btn" data-cancelar>Cancelar</button>
      <button class="btn primario grande" id="btnConfirmarImport" ${total ? "" : "disabled"}>Importar ${total} ${nome}</button>
    </div>`);
  $("#modalCorpo [data-cancelar]").onclick = fecharModal;
  $("#btnConfirmarImport").onclick = async ev => {
    ev.currentTarget.disabled = true;
    try {
      const f = await api("POST", `/api/importar/${tipo}`, { conteudo, atualizar, simular: false, edificio_id });
      toast(`Importação concluída: ${f.novas} nova(s), ${f.atualizadas} atualizada(s).`, "ok");
      fecharModal(); carregarSugestoes();
      tipo === "viaturas" ? carregarViaturas() : tipo === "funcionarios" ? carregarFuncionariosAdmin() : carregarChavesAdmin();
    } catch (e) { toast(e.message, "erro"); ev.currentTarget.disabled = false; }
  };
}

/* ============================================================= atualização */
function atualizarTudo() {
  carregarPainel();
  carregarSugestoes();
  if ($("#vista-historico").classList.contains("ativa")) carregarHistorico();
  if ($("#vista-chaves").classList.contains("ativa")) carregarChaves();
  if ($("#vista-relatorios").classList.contains("ativa")) atualizarPrevisualizacao();
}

/* ================================================================= eventos */
function ligarEventos() {
  // Entrar
  $("#formEntrar").addEventListener("submit", async ev => {
    ev.preventDefault();
    const f = ev.target;
    $("#erroEntrar").textContent = "";
    if (!f.numero.value.trim() || !f.password.value) { $("#erroEntrar").textContent = "Indique o número e a palavra-passe."; return; }
    const botao = $("button", f); botao.disabled = true;
    try {
      await api("POST", "/api/login", { numero: f.numero.value.trim(), password: f.password.value });
      f.reset();
      await rotear();
    } catch (e) { $("#erroEntrar").textContent = e.message; f.password.value = ""; f.password.focus(); }
    botao.disabled = false;
  });

  $("#formPasswordInicial").addEventListener("submit", async ev => {
    ev.preventDefault();
    const f = ev.target;
    $("#erroPassword").textContent = "";
    if (f.nova.value !== f.repetir.value) { $("#erroPassword").textContent = "As palavras-passe novas não coincidem."; return; }
    try { await api("PUT", "/api/eu/password", { atual: f.atual.value, nova: f.nova.value }); f.reset(); toast("Palavra-passe guardada.", "ok"); await rotear(); }
    catch (e) { $("#erroPassword").textContent = e.message; }
  });

  $("#formIniciarTurno").addEventListener("submit", async ev => {
    ev.preventDefault();
    try { await iniciarTurno(ev.target.notas.value.trim()); ev.target.reset(); entrarNaApp(); }
    catch (e) { toast(e.message, "erro"); }
  });
  $$("[data-sair]").forEach(b => b.addEventListener("click", sair));
  $("#btnTerminarTurno").addEventListener("click", abrirTerminarTurno);
  $("#btnMudarPassword").addEventListener("click", abrirMudarPassword);

  $("#navegacao").addEventListener("click", ev => { const b = ev.target.closest("[data-vista]"); if (b) mudarVista(b.dataset.vista); });
  $("#subAdmin").addEventListener("click", ev => { const b = ev.target.closest("[data-sub]"); if (b) mudarSubAdmin(b.dataset.sub); });

  // Ações delegadas
  document.addEventListener("click", async ev => {
    if (ev.target.closest("#btnMapa")) { abrirMapa(); return; }
    const lapis = ev.target.closest("[data-hora]");
    if (lapis) { corrigirHora(Number(lapis.dataset.hora)); return; }
    const el = ev.target.closest("[data-novo],[data-fechar],[data-editar],[data-talao],[data-pag],[data-viatura-editar],[data-viatura-apagar],[data-func-editar],[data-func-apagar],[data-editar-utilizador],[data-apagar-utilizador],[data-terminar-turno],[data-ver-turno],[data-editar-modelo],[data-enviar-modelo],[data-chave],[data-chave-editar],[data-chave-apagar],[data-edificio-editar],[data-edificio-apagar],[data-testar-imp],[data-editar-imp],[data-apagar-imp],[data-usar-imp],#segEdificios [data-edificio],[data-email],[data-arquivar],[data-apagar-email]");
    if (!el) return;
    const d = el.dataset;
    if (d.novo) abrirFormulario(d.novo);
    else if (d.fechar) { el.disabled = true; await fecharRegisto(Number(d.fechar)); el.disabled = false; }
    else if (d.editar) editarRegisto(Number(d.editar));
    else if (d.talao) imprimirTalao(Number(d.talao));
    else if (d.pag !== undefined) { estado.historico.pagina = Number(d.pag); carregarHistorico(); }
    else if (d.editarUtilizador) abrirFormUtilizador(JSON.parse(d.editarUtilizador));
    else if (d.editarModelo) abrirFormModelo(JSON.parse(d.editarModelo));
    else if (d.enviarModelo) enviarModelo(Number(d.enviarModelo), el);
    else if (d.chave) acaoChave(JSON.parse(d.chave));
    else if (d.email) abrirEmail(Number(d.email));
    else if (d.arquivar) {
      try {
        await api("POST", `/api/emails/${d.arquivar}/arquivar?arquivar=${d.valor === "1"}`);
        toast(d.valor === "1" ? "E-mail arquivado." : "E-mail reposto na entrada.", "ok");
        correio.selecionado = null; carregarEmails(); verificarCorreio();
      } catch (e) { toast(e.message, "erro"); }
    } else if (d.apagarEmail) {
      if (!confirm("Apagar este e-mail da aplicação? Não é apagado da caixa de correio no servidor.")) return;
      try { await api("DELETE", `/api/emails/${d.apagarEmail}`); correio.selecionado = null; carregarEmails(); verificarCorreio(); }
      catch (e) { toast(e.message, "erro"); }
    }
    else if (d.chaveEditar) {
      const c = JSON.parse(d.chaveEditar), f = $("#formChave");
      f.id.value = c.id; f.edificio_id.value = c.edificio_id || ""; f.codigo.value = c.codigo; f.sala.value = c.sala || "";
      f.descricao.value = c.descricao || ""; f.ativa.checked = !!c.ativa; f.scrollIntoView({ block: "center" }); f.sala.focus();
    } else if (d.chaveApagar) {
      const c = JSON.parse(d.chaveApagar);
      if (!confirm(`Remover a chave ${c.codigo}${c.edificio ? ` do ${c.edificio}` : ""} do quadro? O histórico mantém-se.`)) return;
      try { await api("DELETE", `/api/chaves/${c.id}`); carregarChavesAdmin(); } catch (e) { toast(e.message, "erro"); }
    } else if (d.testarImp) {
      el.disabled = true;
      try { const r = await api("POST", `/api/impressoras/${d.testarImp}/testar`); toast(`Página de teste enviada${r.modelo ? ` para ${r.modelo}` : ""}.`, "ok"); }
      catch (e) { toast(e.message, "erro"); }
      el.disabled = false;
    } else if (d.editarImp) preencherFormImpressora(JSON.parse(d.editarImp));
    else if (d.usarImp) preencherFormImpressora(JSON.parse(d.usarImp));
    else if (d.apagarImp) {
      const i = JSON.parse(d.apagarImp);
      if (!confirm(`Remover a impressora ${i.nome}?`)) return;
      try { await api("DELETE", `/api/impressoras/${i.id}`); carregarImpressoras(); } catch (e) { toast(e.message, "erro"); }
    } else if (d.edificioEditar) {
      const e = JSON.parse(d.edificioEditar), f = $("#formEdificio");
      f.id.value = e.id; f.nome.value = e.nome; f.descricao.value = e.descricao || ""; f.ordem.value = e.ordem || ""; montarPaleta(e.cor);
      $("#btnGuardarEdificio").textContent = "Guardar alterações"; f.nome.focus();
    } else if (d.edificioApagar) {
      const e = JSON.parse(d.edificioApagar);
      const msg = e.n_chaves ? `Remover o ${e.nome} e as suas ${e.n_chaves} chave(s) do quadro? O histórico de entregas mantém-se.` : `Remover o ${e.nome}?`;
      if (!confirm(msg)) return;
      try { await api("DELETE", `/api/edificios/${e.id}?com_chaves=true`); toast(`${e.nome} removido.`, "ok"); carregarChavesAdmin(); } catch (err) { toast(err.message, "erro"); }
    } else if (d.edificio !== undefined && el.closest("#segEdificios")) {
      filtroChaves.edificio = d.edificio; renderSegEdificios(); renderQuadro();
    }
    else if (d.verTurno) {
      const f = $("#formHistorico"); f.reset(); f.elements.turno_id.value = d.verTurno;
      $$("#periodosHist button").forEach(b => b.classList.remove("ativo"));
      estado.historico.pagina = 0; mudarVista("historico");
    } else if (d.terminarTurno) {
      if (!confirm(`Terminar o turno n.º ${d.terminarTurno}? Os envios automáticos de fim de turno serão feitos.`)) return;
      try { await api("POST", `/api/turnos/${d.terminarTurno}/terminar`, {}); toast("Turno terminado.", "ok"); carregarTurnos(); } catch (e) { toast(e.message, "erro"); }
    } else if (d.viaturaEditar) {
      const v = JSON.parse(d.viaturaEditar), f = $("#formViatura");
      f.matricula.value = v.matricula; f.modelo.value = v.modelo || ""; f.km_atual.value = v.km_atual ?? ""; f.ativa.checked = !!v.ativa; f.modelo.focus();
    } else if (d.funcEditar) {
      const v = JSON.parse(d.funcEditar), f = $("#formFuncionario");
      f.id.value = v.id; f.numero.value = v.numero || ""; f.nome.value = v.nome; f.departamento.value = v.departamento || "";
      f.empresa.value = v.empresa || ""; f.ativo.checked = !!v.ativo;
      $("#tituloFormFunc").textContent = "Editar funcionário"; f.nome.focus();
    } else if (d.funcApagar) {
      if (!confirm(`Remover ${d.funcNome} da lista de funcionários? Os registos de entradas e saídas mantêm-se.`)) return;
      try { await api("DELETE", `/api/funcionarios/${d.funcApagar}`); carregarFuncionariosAdmin(); carregarSugestoes(); } catch (e) { toast(e.message, "erro"); }
    } else if (d.apagarUtilizador) {
      if (!confirm(`Apagar a conta de ${d.utilNome} (n.º ${d.utilNum})?\n\nDeixa de poder iniciar sessão e sai da lista. Os turnos e registos já feitos continuam no histórico, com o mesmo nome.`)) return;
      try { await api("DELETE", `/api/utilizadores/${d.apagarUtilizador}`); toast(`Conta de ${d.utilNome} apagada.`); carregarUtilizadores(); } catch (e) { toast(e.message, "erro"); }
    } else if (d.viaturaApagar) {
      if (!confirm(`Remover ${d.viaturaApagar} da lista da frota? O histórico mantém-se.`)) return;
      try { await api("DELETE", `/api/viaturas/${encodeURIComponent(d.viaturaApagar)}`); carregarViaturas(); carregarSugestoes(); } catch (e) { toast(e.message, "erro"); }
    }
  });

  // Modal e teclado
  $("#modalFechar").onclick = fecharModal;
  $("#jmMinimizar").onclick = minimizarMapa;
  $("#jmCheio").onclick = alternarEcraInteiro;
  $("#jmFechar").onclick = fecharMapa;
  $("#mmAbrir").onclick = abrirMapa;
  $("#mmFechar").onclick = fecharMapa;
  $("#jpCheio").onclick = alternarCheioPdf;
  $("#jpFechar").onclick = fecharPdf;
  $("#janelaPdf").addEventListener("mousedown", ev => { if (ev.target.id === "janelaPdf") fecharPdf(); });
  document.addEventListener("click", ev => {
    const b = ev.target.closest("[data-abrir-pdf]");
    if (b) abrirPdf(b.dataset.abrirPdf, b.dataset.pdfNome);
  });

  // notas
  $("#formNota").onsubmit = async ev => {
    ev.preventDefault();
    const f = ev.target, botao = f.querySelector("[type=submit]");
    const corpo = { tipo: f.tipo.value, urgente: f.urgente.checked, local: f.local.value.trim() || null, texto: f.texto.value.trim() };
    if (corpo.texto.length < 3) { toast("Escreva o que aconteceu.", "erro"); f.texto.focus(); return; }
    botao.disabled = true;
    try {
      const n = await api("POST", "/api/notas", corpo);
      toast(n.email_estado === "a_enviar" ? "Nota guardada e enviada à administração." : "Nota guardada.", "ok");
      f.reset(); f.querySelector("[name=tipo][value=informacao]").checked = true;
      await carregarNotas();
      if (n.email_estado === "a_enviar") setTimeout(() => carregarNotas(), 4000);
    } catch (e) { toast(e.message, "erro"); }
    finally { botao.disabled = false; }
  };
  $("#segNotas").addEventListener("click", ev => {
    const b = ev.target.closest("button"); if (!b) return;
    $$("#segNotas button").forEach(x => x.classList.toggle("ativo", x === b));
    notas.filtro = b.dataset.fn; desenharNotas();
  });
  let tPesqNotas;
  $("#pesqNotas").addEventListener("input", ev => { clearTimeout(tPesqNotas); tPesqNotas = setTimeout(() => { notas.q = ev.target.value.trim(); carregarNotas(); }, 300); });
  $("#listaNotas").addEventListener("click", async ev => {
    const env = ev.target.closest("[data-nota-enviar]"), apg = ev.target.closest("[data-nota-apagar]");
    if (env) {
      env.disabled = true;
      try { const r = await api("POST", `/api/notas/${env.dataset.notaEnviar}/enviar`); toast(`Nota enviada para ${r.destinatarios.join(", ")}.`, "ok"); }
      catch (e) { toast(e.message, "erro"); }
      carregarNotas();
    } else if (apg) {
      if (!confirm("Apagar esta nota? Deixa de estar visível para os vigilantes.")) return;
      try { await api("DELETE", `/api/notas/${apg.dataset.notaApagar}`); toast("Nota apagada.", "ok"); carregarNotas(); } catch (e) { toast(e.message, "erro"); }
    }
  });
  $("#formCfgNotas").onsubmit = async ev => {
    ev.preventDefault();
    const f = ev.target;
    try {
      await api("PUT", "/api/notas/config", { destinatarios: f.destinatarios.value, envio: f.envio.value, urgentes_logo: f.urgentes_logo.checked });
      toast("Envio das notas guardado.", "ok"); carregarCfgNotas();
    } catch (e) { toast(e.message, "erro"); }
  };
  $("#janelaMapa").addEventListener("mousedown", ev => { if (ev.target.id === "janelaMapa") minimizarMapa(); });
  $("#modal").addEventListener("mousedown", ev => { if (ev.target.id === "modal") fecharModal(); });
  document.addEventListener("keydown", ev => {
    const modalAberto = !$("#modal").classList.contains("hidden");
    if (ev.key === "Escape" && !$("#janelaPdf").classList.contains("hidden") && !document.fullscreenElement) { fecharPdf(); return; }
    if (ev.key === "Escape" && modalAberto) fecharModal();
    else if (ev.key === "Escape" && !$("#janelaMapa").classList.contains("hidden") && !document.fullscreenElement) minimizarMapa();
    const atalhos = { F1: "funcionario", F2: "viatura", F3: "troca", F4: "achado" };
    if (atalhos[ev.key] && !modalAberto && !$("#app").classList.contains("hidden")) { ev.preventDefault(); abrirFormulario(atalhos[ev.key]); }
  });

  // Painel
  $("#pesquisaAtivos").addEventListener("input", ev => { estado.filtroAtivos.q = ev.target.value; renderAtivos(); });
  $("#segAtivos").addEventListener("click", ev => {
    const b = ev.target.closest("button"); if (!b) return;
    $$("#segAtivos button").forEach(x => x.classList.toggle("ativo", x === b));
    estado.filtroAtivos.tipo = b.dataset.tipo; renderAtivos();
  });

  // Impressoras
  const fi = $("#formImpressora");
  fi.tipo.addEventListener("change", ajustarFormImpressora);
  fi.ligacao.addEventListener("change", ajustarFormImpressora);
  fi.addEventListener("reset", () => setTimeout(() => {
    [...fi.ligacao.options].forEach(o => (o.disabled = false));
    fi.id.value = ""; fi.tipo.value = "a4"; fi.ligacao.value = "ipp"; fi.caminho.value = "/ipp/print";
    $("#tituloFormImp").textContent = "Adicionar impressora"; ajustarFormImpressora();
  }, 0));
  fi.addEventListener("submit", async ev => {
    ev.preventDefault();
    try {
      await api("PUT", "/api/impressoras", { id: fi.id.value ? Number(fi.id.value) : null, nome: fi.nome.value.trim(), tipo: fi.tipo.value,
        ligacao: fi.ligacao.value, host: fi.host.value.trim(), porta: fi.porta.value ? Number(fi.porta.value) : null,
        caminho: fi.caminho.value.trim() || "/ipp/print", predefinida: fi.predefinida.checked, ativa: fi.ativa.checked });
      toast(`Impressora ${fi.nome.value.trim()} guardada.`, "ok"); fi.reset(); carregarImpressoras();
    } catch (e) { toast(e.message, "erro"); }
  });
  $("#formProcurarImp").addEventListener("submit", async ev => {
    ev.preventDefault();
    const b = $("button", ev.target), t = b.textContent; b.disabled = true; b.textContent = "A procurar…";
    $("#resultadoProcura").innerHTML = `<p class="subtil" style="margin:0">A pesquisar a rede…</p>`;
    try {
      const r = await api("POST", `/api/impressoras/procurar?${query({ rede: ev.target.rede.value.trim() })}`);
      $("#resultadoProcura").innerHTML = r.impressoras.length ? r.impressoras.map(p => {
        const sugestao = { nome: p.modelo || `Impressora ${p.host}`, host: p.host, tipo: p.ligacao === "raw" ? "talao80" : "a4",
          ligacao: p.ligacao === "raw" ? "raw" : "ipp", porta: p.ligacao === "raw" ? 9100 : 631, caminho: p.caminho || "/ipp/print" };
        return `<div class="envio"><div><b>${esc(p.modelo || "Impressora sem nome")}</b>${p.ja_adicionada ? '<span class="etiqueta">Já adicionada</span>' : ""}
          <div class="subtil">${esc(p.host)}, portas ${p.portas.join(" e ")}${p.pdf === true ? ", aceita PDF" : p.pdf === false ? ", não aceita PDF por IPP" : ""}${p.ligacao === "raw" && !p.modelo ? " (provavelmente impressora de talões)" : ""}</div></div>
          <button class="btn peq primario" data-usar-imp='${esc(JSON.stringify(sugestao))}'>Usar esta</button></div>`;
      }).join("") : `<p class="subtil" style="margin:0">Não foram encontradas impressoras em ${esc(r.rede)}. Confirme que estão ligadas e na mesma rede, ou adicione pelo endereço IP.</p>`;
    } catch (e) { $("#resultadoProcura").innerHTML = ""; toast(e.message, "erro"); }
    b.disabled = false; b.textContent = t;
  });
  ajustarFormImpressora();

  // Importação / exportação CSV
  $$("[data-importar]").forEach(inp => inp.addEventListener("change", () => {
    if (inp.files[0]) importarCSV(inp.dataset.importar, inp.files[0]);
    inp.value = "";
  }));
  $$("[data-modelo-csv]").forEach(b => b.addEventListener("click", () =>
    descarregarTexto(`modelo_${b.dataset.modeloCsv}.csv`, MODELOS_CSV[b.dataset.modeloCsv])));
  $$("[data-exportar-csv]").forEach(b => b.addEventListener("click", () => exportarLista(b.dataset.exportarCsv)));

  // E-mail
  $("#farolEmail").onclick = () => { mudarVista("email"); };
  $("#segEmail").addEventListener("click", ev => {
    const b = ev.target.closest("button"); if (!b) return;
    $$("#segEmail button").forEach(x => x.classList.toggle("ativo", x === b));
    correio.arquivo = b.dataset.arquivo === "1"; correio.selecionado = null; carregarEmails();
  });
  let tPesqEmail;
  $("#pesquisaEmails").addEventListener("input", ev => { clearTimeout(tPesqEmail); tPesqEmail = setTimeout(() => { correio.q = ev.target.value.trim(); carregarEmails(); }, 300); });
  $("#btnMarcarLidos").onclick = async () => {
    try { await api("POST", "/api/emails/marcar-lidos"); carregarEmails(); verificarCorreio(); } catch (e) { toast(e.message, "erro"); }
  };
  $("#btnVerificarEmail").onclick = async ev => {
    const b = ev.currentTarget; b.disabled = true; const t = b.textContent; b.textContent = "A verificar…";
    try { const r = await api("POST", "/api/emails/verificar"); toast(r.novos ? `${r.novos} e-mail(s) novo(s).` : "Sem e-mails novos.", "ok"); await verificarCorreio(); carregarEmails(); }
    catch (e) { toast(e.message, "erro"); }
    b.disabled = false; b.textContent = t;
  };
  const som = $("#somAviso");
  som.checked = localStorage.getItem("portaria_som") !== "0";
  som.addEventListener("change", () => { localStorage.setItem("portaria_som", som.checked ? "1" : "0"); if (som.checked) tocarAviso(); });
  $("#formImap").addEventListener("submit", async ev => {
    ev.preventDefault();
    try { await api("PUT", "/api/imap", dadosImap()); toast("Receção de e-mail guardada.", "ok"); carregarImap(); setTimeout(verificarCorreio, 1500); }
    catch (e) { toast(e.message, "erro"); }
  });
  $("#btnTesteImap").addEventListener("click", async ev => {
    const b = ev.currentTarget; b.disabled = true;
    try { const r = await api("POST", "/api/imap/testar", dadosImap()); toast(`Ligação bem-sucedida: ${r.mensagens} mensagem(ns) na pasta. Guarde para ativar.`, "ok"); }
    catch (e) { toast(e.message, "erro"); }
    b.disabled = false;
  });

  // Chaves
  $("#btnEntregarChave").onclick = () => abrirFormulario("chave");
  $("#pesquisaChaves").addEventListener("input", ev => { filtroChaves.q = ev.target.value; renderQuadro(); });
  $("#segChaves").addEventListener("click", ev => {
    const b = ev.target.closest("button"); if (!b) return;
    $$("#segChaves button").forEach(x => x.classList.toggle("ativo", x === b));
    filtroChaves.estado = b.dataset.estado; renderQuadro();
  });
  $("#formChave").addEventListener("submit", async ev => {
    ev.preventDefault();
    const f = ev.target;
    try {
      await api("PUT", "/api/chaves", { id: f.id.value ? Number(f.id.value) : null, edificio_id: f.edificio_id.value ? Number(f.edificio_id.value) : null,
        codigo: f.codigo.value.trim(), sala: f.sala.value.trim() || null, descricao: f.descricao.value.trim() || null, ativa: f.ativa.checked });
      toast(`Chave ${f.codigo.value.trim().toUpperCase()} guardada.`, "ok");
      const ed = f.edificio_id.value; f.reset(); f.id.value = ""; f.edificio_id.value = ed; carregarChavesAdmin();
    } catch (e) { toast(e.message, "erro"); }
  });
  $("#formChave").addEventListener("reset", () => setTimeout(() => ($("#formChave").id.value = ""), 0));
  $("#formEdificio").addEventListener("submit", async ev => {
    ev.preventDefault();
    const f = ev.target;
    try {
      await api("PUT", "/api/edificios", { id: f.id.value ? Number(f.id.value) : null, nome: f.nome.value.trim(), descricao: f.descricao.value.trim() || null, cor: f.cor.value, ordem: f.ordem.value ? Number(f.ordem.value) : 0 });
      toast(`${f.nome.value.trim()} guardado.`, "ok");
      f.reset(); f.id.value = ""; montarPaleta(); $("#btnGuardarEdificio").textContent = "Adicionar edifício"; carregarChavesAdmin();
    } catch (e) { toast(e.message, "erro"); }
  });
  $("#formEdificio").addEventListener("reset", () => setTimeout(() => {
    $("#formEdificio").id.value = ""; montarPaleta(); $("#btnGuardarEdificio").textContent = "Adicionar edifício";
  }, 0));
  $("#formSequencia").addEventListener("submit", async ev => {
    ev.preventDefault();
    const f = ev.target;
    const de = Number(f.de.value), ate = Number(f.ate.value);
    if (!(ate >= de)) { toast("O número final tem de ser maior ou igual ao inicial.", "erro"); return; }
    const ed = edificioDe(f.edificio_id.value);
    try {
      const r = await api("POST", "/api/chaves/sequencia", { edificio_id: ed ? ed.id : null, de, ate, prefixo: f.prefixo.value.trim(), sala: f.sala.value.trim() || null });
      toast(`${r.criadas} chave(s) criadas${ed ? ` no ${ed.nome}` : ""}${r.existentes ? ` (${r.existentes} já existiam)` : ""}.`, "ok");
      $("#filtroEdificioAdmin").value = ed ? String(ed.id) : ""; carregarChavesAdmin();
    } catch (e) { toast(e.message, "erro"); }
  });
  $("#filtroEdificioAdmin").addEventListener("change", renderChavesAdmin);
  montarPaleta();
  // Histórico
  const fh = $("#formHistorico");
  const recarregar = () => { estado.historico.pagina = 0; carregarHistorico(); };
  fh.addEventListener("submit", ev => { ev.preventDefault(); recarregar(); });
  fh.addEventListener("reset", () => setTimeout(() => { $$("#periodosHist button").forEach(b => b.classList.remove("ativo")); fh.elements.turno_id.value = ""; recarregar(); }, 0));
  fh.elements.estado.addEventListener("change", recarregar);
  fh.elements.tipos.addEventListener("change", recarregar);
  for (const n of ["data_inicio", "data_fim"]) fh.elements[n].addEventListener("change", () => { fh.elements.turno_id.value = ""; $$("#periodosHist button").forEach(b => b.classList.remove("ativo")); });
  $("#periodosHist").addEventListener("click", ev => { const b = ev.target.closest("button"); if (b && aplicarPeriodo(fh, b.dataset.periodo, $("#periodosHist"))) recarregar(); });
  fh.elements.matricula.addEventListener("blur", ev => (ev.target.value = normalizarMatricula(ev.target.value)));
  $("#hImprimirA4").onclick = () => imprimir(filtrosDoFormulario(fh), "a4");
  $("#hPdf").onclick = () => descarregar(filtrosDoFormulario(fh), "pdf");
  $("#hEmail").onclick = abrirEmailHistorico;

  // Relatórios
  const fe = $("#formExportar");
  fe.addEventListener("input", atualizarPrevisualizacao);
  fe.addEventListener("change", ev => {
    if (ev.target.name === "data_inicio" || ev.target.name === "data_fim") { fe.elements.turno_id.value = ""; $$("#periodosExp button").forEach(b => b.classList.remove("ativo")); }
    atualizarPrevisualizacao();
  });
  $("#periodosExp").addEventListener("click", ev => { const b = ev.target.closest("button"); if (b && aplicarPeriodo(fe, b.dataset.periodo, $("#periodosExp"))) atualizarPrevisualizacao(); });
  $("#eImprimirA4").onclick = () => { const f = filtrosExportacao(); if (f) imprimir(f, "a4"); };
  $("#eImprimirTalao").onclick = () => { const f = filtrosExportacao(); if (f) imprimir(f, "talao"); };
  $("#eCsv").onclick = () => { const f = filtrosExportacao(); if (f) descarregar(f, "csv"); };
  $("#ePdf").onclick = () => { const f = filtrosExportacao(); if (f) descarregar(f, "pdf"); };
  $("#formEmail").addEventListener("submit", ev => { ev.preventDefault(); const f = filtrosExportacao(); if (f) enviarEmailPersonalizado(f, ev.target); });

  // Administração
  $("#btnNovoUtilizador").onclick = () => abrirFormUtilizador();
  $("#btnNovoModelo").onclick = () => abrirFormModelo();
  $("#formDefinicoes").addEventListener("submit", async ev => {
    ev.preventDefault();
    const corpo = {};
    for (const el of ev.target.elements) if (el.name) corpo[el.name] = el.type === "checkbox" ? el.checked : el.value.trim();
    try { await api("PUT", "/api/definicoes", corpo); toast("Definições guardadas.", "ok"); carregarInfo(); } catch (e) { toast(e.message, "erro"); }
  });
  $("#btnTesteEmail").addEventListener("click", async ev => {
    const destino = prompt("Enviar um e-mail de teste para:", $("#formDefinicoes").smtp_remetente.value || "");
    if (!destino) return;
    ev.target.disabled = true;
    try { const r = await api("POST", `/api/email/teste?destinatario=${encodeURIComponent(destino)}`); toast(`E-mail de teste enviado para ${r.enviados_para.join(", ")}. Guarde as definições se ainda não o fez.`, "ok"); }
    catch (e) { toast(e.message, "erro"); }
    ev.target.disabled = false;
  });
  $("#formFuncionario").addEventListener("reset", () => { $("#tituloFormFunc").textContent = "Adicionar funcionário"; setTimeout(() => ($("#formFuncionario").id.value = ""), 0); });
  $("#formFuncionario").addEventListener("submit", async ev => {
    ev.preventDefault();
    const f = ev.target;
    try {
      await api("PUT", "/api/funcionarios", { id: f.id.value ? Number(f.id.value) : null, numero: f.numero.value.trim() || null,
        nome: f.nome.value.trim(), departamento: f.departamento.value.trim() || null, empresa: f.empresa.value.trim() || null, ativo: f.ativo.checked });
      toast("Funcionário guardado.", "ok"); f.reset(); carregarFuncionariosAdmin(); carregarSugestoes();
    } catch (e) { toast(e.message, "erro"); }
  });
  $("#formViatura").addEventListener("submit", async ev => {
    ev.preventDefault();
    const f = ev.target;
    try {
      await api("PUT", "/api/viaturas", { matricula: normalizarMatricula(f.matricula.value), modelo: f.modelo.value.trim() || null,
        km_atual: f.km_atual.value === "" ? null : parseInt(f.km_atual.value, 10), ativa: f.ativa.checked });
      toast("Viatura guardada.", "ok"); f.reset(); carregarViaturas(); carregarSugestoes();
    } catch (e) { toast(e.message, "erro"); }
  });
}

async function carregarInfo() {
  try {
    estado.info = await api("GET", "/api/info");
    $$(".js-empresa").forEach(el => (el.textContent = estado.info.empresa));
    $$(".js-versao").forEach(el => (el.textContent = `v${estado.info.versao}`));
    document.title = `Portaria, ${estado.info.empresa}`;
  } catch (e) { /* servidor indisponível: o ecrã de entrada mostra o erro ao tentar entrar */ }
}

/* ================================================================= arranque */
document.addEventListener("DOMContentLoaded", async () => {
  arrumarRotulos();
  ligarEventos();
  atualizarRelogio();
  setInterval(atualizarRelogio, 1000);
  const fe = $("#formExportar"); const p = periodo("hoje");
  fe.elements.data_inicio.value = p.data_inicio; fe.elements.data_fim.value = p.data_fim;
  await carregarInfo();
  await rotear();
  setInterval(() => { if (!document.hidden && estado.eu && !$("#app").classList.contains("hidden")) carregarPainel(); }, 15000);
  setInterval(() => { if (estado.eu) carregarSugestoes(); }, 5 * 60000);
  setInterval(verificarCorreio, 15000);
  setInterval(verificarNotas, 30000);
});
