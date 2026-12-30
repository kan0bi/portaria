"""Acesso à base de dados SQLite: criação/migração automática, contas, cópias de segurança e utilitários."""
import hashlib
import hmac
import re
import secrets
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import date, datetime

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS utilizadores (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    numero          TEXT NOT NULL UNIQUE COLLATE NOCASE,   -- n.º de vigilante / utilizador
    nome            TEXT NOT NULL,
    perfil          TEXT NOT NULL CHECK (perfil IN ('vigilante','admin')),
    password_hash   TEXT NOT NULL,
    mudar_password  INTEGER NOT NULL DEFAULT 0,
    ativo           INTEGER NOT NULL DEFAULT 1,
    criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    ultimo_login    TEXT
);

CREATE TABLE IF NOT EXISTS sessoes (
    token          TEXT PRIMARY KEY,
    utilizador_id  INTEGER NOT NULL REFERENCES utilizadores(id) ON DELETE CASCADE,
    criado_em      TEXT NOT NULL,
    expira_em      TEXT NOT NULL,
    ip             TEXT
);

CREATE TABLE IF NOT EXISTS turnos (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    utilizador_id  INTEGER NOT NULL REFERENCES utilizadores(id),
    inicio         TEXT NOT NULL,
    fim            TEXT,
    notas_inicio   TEXT,
    notas_fim      TEXT,                 -- notas de passagem de turno
    fechado_por    INTEGER REFERENCES utilizadores(id)
);
CREATE INDEX IF NOT EXISTS idx_turnos_util ON turnos(utilizador_id);
CREATE INDEX IF NOT EXISTS idx_turnos_fim  ON turnos(fim);

CREATE TABLE IF NOT EXISTS registos (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo              TEXT NOT NULL CHECK (tipo IN ('funcionario','viatura','visitante','troca','chave','achado')),
    nome              TEXT NOT NULL,      -- funcionário / condutor / visitante / técnico / quem levou a chave / objeto achado
    categoria         TEXT,               -- visitantes: Cliente | Freelancer | ...; achados: Sala | Viatura | Estúdio | Outro
    departamento      TEXT,               -- departamento / sala / sala de destino
    empresa           TEXT,               -- visitantes: empresa / entidade
    documento         TEXT,               -- visitantes: CC / BI / NIF (opcional)
    pessoa_visitar    TEXT,               -- visitantes: pessoa a visitar
    matricula         TEXT,               -- viatura da empresa (frota)
    modelo            TEXT,
    matricula_pessoal TEXT,               -- troca: viatura pessoal que fica no parque
    lugar             TEXT,               -- troca: lugar de estacionamento
    etiqueta          TEXT,               -- viaturas pessoais: n.º da etiqueta entregue ao técnico
    telemovel         TEXT,               -- viaturas pessoais: telemóvel de contacto (obrigatório para fechar)
    encontrado_por    TEXT,               -- perdidos e achados: quem encontrou o objeto
    entregue_a        TEXT,               -- perdidos e achados: a quem foi entregue
    hora_original     TEXT,               -- hora de início registada antes de ser corrigida
    hora_corrigida_por INTEGER,           -- quem corrigiu a hora de início
    hora_corrigida_em TEXT,
    km_saida          INTEGER,
    km_entrada        INTEGER,
    destino           TEXT,               -- viaturas: destino / motivo
    chave             TEXT,               -- chaves: código da chave entregue
    chave_id          INTEGER,            -- chaves: referência ao quadro de chaves
    edificio          TEXT,               -- chaves: nome do edifício no momento da entrega
    observacoes       TEXT,
    hora_inicio       TEXT NOT NULL,      -- entrada / saída da viatura / entrega do carro / entrega da chave
    hora_fim          TEXT,               -- saída / regresso / retorno / devolução da chave
    criado_em         TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    atualizado_em     TEXT,
    turno_id          INTEGER REFERENCES turnos(id),
    criado_por        INTEGER REFERENCES utilizadores(id),
    fechado_por       INTEGER REFERENCES utilizadores(id)
);

-- Edifícios (cada um com a cor das etiquetas das suas chaves)
CREATE TABLE IF NOT EXISTS edificios (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    nome   TEXT NOT NULL UNIQUE COLLATE NOCASE,
    cor    TEXT NOT NULL DEFAULT '#a3405f',
    ordem  INTEGER NOT NULL DEFAULT 0
);

-- Quadro de chaves: o código é único dentro de cada edifício (a chave 1 pode existir em vários)
CREATE TABLE IF NOT EXISTS chaves (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    edificio_id  INTEGER REFERENCES edificios(id),
    codigo       TEXT NOT NULL COLLATE NOCASE,
    sala         TEXT,
    descricao    TEXT,
    ativa        INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS viaturas (
    matricula  TEXT PRIMARY KEY,
    modelo     TEXT,
    km_atual   INTEGER,
    ativa      INTEGER NOT NULL DEFAULT 1,
    notas      TEXT
);

CREATE TABLE IF NOT EXISTS funcionarios (      -- lista de funcionários (importável por CSV)
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    numero       TEXT,                      -- n.º de funcionário (opcional)
    nome         TEXT NOT NULL,
    chave        TEXT NOT NULL,             -- nome sem acentos e em minúsculas (para não duplicar)
    departamento TEXT,
    empresa      TEXT,
    ativo        INTEGER NOT NULL DEFAULT 1,
    notas        TEXT
);

CREATE TABLE IF NOT EXISTS definicoes (
    chave TEXT PRIMARY KEY,
    valor TEXT
);

-- Envios de e-mail pré-definidos pela administração
CREATE TABLE IF NOT EXISTS modelos_envio (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    nome                   TEXT NOT NULL,
    tipos                  TEXT NOT NULL DEFAULT '',          -- vazio = todos; senão 'viatura,troca'
    estado                 TEXT NOT NULL DEFAULT 'todos',     -- todos | ativos | concluidos
    periodo                TEXT NOT NULL DEFAULT 'turno',     -- turno | hoje | ontem | 7dias | mes | mes_anterior
    sala                   TEXT,
    destinatarios          TEXT NOT NULL,
    assunto                TEXT,
    incluir_tabela         INTEGER NOT NULL DEFAULT 1,
    anexo_csv              INTEGER NOT NULL DEFAULT 1,
    anexo_pdf              INTEGER NOT NULL DEFAULT 0,
    ao_fechar_turno        INTEGER NOT NULL DEFAULT 0,        -- enviado automaticamente no fim de cada turno
    disponivel_vigilantes  INTEGER NOT NULL DEFAULT 1,        -- vigilantes podem enviá-lo manualmente
    ativo                  INTEGER NOT NULL DEFAULT 1
);

-- E-mails recebidos (IMAP), visíveis para todos os utilizadores
CREATE TABLE IF NOT EXISTS emails (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    uidvalidity    TEXT,
    uid            INTEGER,
    message_id     TEXT,
    de_nome        TEXT,
    de_email       TEXT,
    para           TEXT,
    cc             TEXT,
    assunto        TEXT,
    data_envio     TEXT,
    recebido_em    TEXT NOT NULL,
    texto          TEXT,
    html           TEXT,
    n_anexos       INTEGER NOT NULL DEFAULT 0,
    arquivado      INTEGER NOT NULL DEFAULT 0,
    arquivado_por  INTEGER REFERENCES utilizadores(id),
    arquivado_em   TEXT
);
CREATE INDEX IF NOT EXISTS idx_emails_msgid ON emails(message_id);
CREATE INDEX IF NOT EXISTS idx_emails_receb ON emails(recebido_em);

CREATE TABLE IF NOT EXISTS emails_anexos (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    email_id  INTEGER NOT NULL REFERENCES emails(id) ON DELETE CASCADE,
    nome      TEXT NOT NULL,
    tipo      TEXT,
    tamanho   INTEGER,
    caminho   TEXT
);

CREATE TABLE IF NOT EXISTS emails_lidos (
    email_id       INTEGER NOT NULL REFERENCES emails(id) ON DELETE CASCADE,
    utilizador_id  INTEGER NOT NULL REFERENCES utilizadores(id) ON DELETE CASCADE,
    lido_em        TEXT NOT NULL,
    PRIMARY KEY (email_id, utilizador_id)
);

-- Impressoras de rede (impressão direta a partir do servidor)
CREATE TABLE IF NOT EXISTS impressoras (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    nome         TEXT NOT NULL,
    tipo         TEXT NOT NULL DEFAULT 'a4',        -- a4 | talao80 | talao58
    ligacao      TEXT NOT NULL DEFAULT 'ipp',       -- ipp | ipps | raw
    host         TEXT NOT NULL,
    porta        INTEGER NOT NULL DEFAULT 631,
    caminho      TEXT DEFAULT '/ipp/print',
    predefinida  INTEGER NOT NULL DEFAULT 0,
    ativa        INTEGER NOT NULL DEFAULT 1
);

-- Balões de informação do mapa 3D das instalações (x/z: posição na planta)
CREATE TABLE IF NOT EXISTS mapa_baloes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo     TEXT NOT NULL,
    texto      TEXT,
    x          REAL NOT NULL,
    z          REAL NOT NULL,
    altura     REAL NOT NULL DEFAULT 0,
    zona       TEXT NOT NULL DEFAULT '',      -- ed6 | ed7 | ed8 | parque | '' (exterior)
    dentro     INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS envios_log (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    quando         TEXT NOT NULL,
    utilizador_id  INTEGER,
    descricao      TEXT,
    destinatarios  TEXT,
    registos       INTEGER,
    sucesso        INTEGER NOT NULL,
    erro           TEXT
);
"""

INDICES = """
CREATE UNIQUE INDEX IF NOT EXISTS idx_funcionarios_numero ON funcionarios(numero) WHERE numero IS NOT NULL AND numero <> '';
CREATE INDEX IF NOT EXISTS idx_funcionarios_chave ON funcionarios(chave);
CREATE TABLE IF NOT EXISTS correcoes_hora (     -- cada correção da hora de início feita pelo lápis
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    registo_id    INTEGER NOT NULL,
    hora_anterior TEXT NOT NULL,
    hora_nova     TEXT NOT NULL,
    utilizador_id INTEGER,
    em            TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_correcoes_registo ON correcoes_hora(registo_id);
CREATE INDEX IF NOT EXISTS idx_registos_tipo   ON registos(tipo);
CREATE INDEX IF NOT EXISTS idx_registos_fim    ON registos(hora_fim);
CREATE INDEX IF NOT EXISTS idx_registos_inicio ON registos(hora_inicio);
CREATE INDEX IF NOT EXISTS idx_registos_mat    ON registos(matricula);
CREATE INDEX IF NOT EXISTS idx_registos_matp   ON registos(matricula_pessoal);
CREATE INDEX IF NOT EXISTS idx_registos_turno  ON registos(turno_id);
CREATE INDEX IF NOT EXISTS idx_registos_chave  ON registos(chave);
CREATE INDEX IF NOT EXISTS idx_registos_chaveid ON registos(chave_id);
CREATE UNIQUE INDEX IF NOT EXISTS ux_chaves_edificio_codigo ON chaves(IFNULL(edificio_id, 0), codigo COLLATE NOCASE);
"""

FORMATO_DATA_HORA = "%Y-%m-%d %H:%M:%S"


def agora() -> str:
    return datetime.now().strftime(FORMATO_DATA_HORA)


def normalizar_texto(valor) -> str:
    """Minúsculas e sem acentos — usado nas pesquisas (João == joao)."""
    if valor is None:
        return ""
    texto = unicodedata.normalize("NFKD", str(valor))
    return "".join(c for c in texto if not unicodedata.combining(c)).lower()


def normalizar_matricula(valor) -> str | None:
    """Matrícula em maiúsculas, sem espaços; 'aa00aa' -> 'AA-00-AA'."""
    if not valor:
        return None
    m = re.sub(r"[\s.]", "", str(valor).upper()).replace("_", "-")
    so_alnum = re.sub(r"[^A-Z0-9]", "", m)
    if len(so_alnum) == 6 and "-" not in m:
        return f"{so_alnum[0:2]}-{so_alnum[2:4]}-{so_alnum[4:6]}"
    return m or None


def _sem_hifens(valor) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(valor or "").upper())


def ligar() -> sqlite3.Connection:
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    conn.create_function("norm", 1, normalizar_texto, deterministic=True)
    conn.create_function("matnorm", 1, _sem_hifens, deterministic=True)
    return conn


@contextmanager
def ligacao():
    conn = ligar()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ------------------------------------------------------------- palavras-passe

def hash_password(password: str) -> str:
    sal = secrets.token_hex(16)
    iteracoes = 240_000
    chave = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(sal), iteracoes)
    return f"pbkdf2_sha256${iteracoes}${sal}${chave.hex()}"


def verificar_password(password: str, guardado: str) -> bool:
    try:
        _, iteracoes, sal, chave = guardado.split("$")
        calculada = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(sal), int(iteracoes))
        return hmac.compare_digest(calculada.hex(), chave)
    except (ValueError, AttributeError):
        return False


# -------------------------------------------------------------- inicialização

def _bloco_schema(nome: str) -> str:
    inicio = SCHEMA.index(f"CREATE TABLE IF NOT EXISTS {nome} ")
    return SCHEMA[inicio:SCHEMA.index(");", inicio) + 2]


def _migrar(conn) -> None:
    _migrar_registos(conn)
    _migrar_chaves(conn)
    if "descricao" not in {r["name"] for r in conn.execute("PRAGMA table_info(edificios)")}:
        conn.execute("ALTER TABLE edificios ADD COLUMN descricao TEXT")
    if "apagado" not in {r["name"] for r in conn.execute("PRAGMA table_info(utilizadores)")}:
        conn.execute("ALTER TABLE utilizadores ADD COLUMN apagado INTEGER NOT NULL DEFAULT 0")
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS notas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tipo TEXT NOT NULL DEFAULT 'informacao',
        urgente INTEGER NOT NULL DEFAULT 0,
        local TEXT,
        texto TEXT NOT NULL,
        criado_por INTEGER REFERENCES utilizadores(id),
        turno_id INTEGER REFERENCES turnos(id),
        criado_em TEXT NOT NULL,
        email_estado TEXT NOT NULL DEFAULT 'pendente',
        email_em TEXT,
        email_para TEXT,
        email_erro TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_notas_data ON notas(criado_em);
    CREATE INDEX IF NOT EXISTS idx_notas_turno ON notas(turno_id);
    """)
    if "numero_vigilante" not in {r["name"] for r in conn.execute("PRAGMA table_info(utilizadores)")}:
        conn.execute("ALTER TABLE utilizadores ADD COLUMN numero_vigilante TEXT")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_util_num_vig ON utilizadores(numero_vigilante COLLATE NOCASE) "
                 "WHERE numero_vigilante IS NOT NULL AND numero_vigilante <> ''")
    # colunas acrescentadas em versões mais recentes
    existentes = {r["name"] for r in conn.execute("PRAGMA table_info(registos)")}
    for coluna, definicao in (("chave_id", "INTEGER"), ("edificio", "TEXT"), ("etiqueta", "TEXT"),
                                ("encontrado_por", "TEXT"), ("entregue_a", "TEXT"),
                                ("hora_original", "TEXT"), ("hora_corrigida_por", "INTEGER"), ("hora_corrigida_em", "TEXT"),
                                ("telemovel", "TEXT")):
        if coluna not in existentes:
            conn.execute(f"ALTER TABLE registos ADD COLUMN {coluna} {definicao}")
    # registos de chaves antigos: liga-os à chave do quadro pelo código (chaves ainda sem edifício)
    conn.execute("UPDATE registos SET chave_id = (SELECT c.id FROM chaves c WHERE c.codigo = registos.chave "
                 "AND c.edificio_id IS NULL) WHERE tipo = 'chave' AND chave_id IS NULL AND chave IS NOT NULL")
    conn.commit()


def _migrar_chaves(conn) -> None:
    """v1.2 → v1.3: a chave passa a ter um id e a pertencer a um edifício."""
    colunas = {r["name"] for r in conn.execute("PRAGMA table_info(chaves)")}
    if "id" in colunas:
        return
    print("[INFO] A atualizar o quadro de chaves (edifícios)…")
    conn.commit()
    conn.execute("ALTER TABLE chaves RENAME TO chaves_antigo")
    conn.execute(_bloco_schema("chaves"))
    conn.execute("INSERT INTO chaves (codigo, sala, descricao, ativa) SELECT codigo, sala, descricao, ativa FROM chaves_antigo")
    conn.execute("DROP TABLE chaves_antigo")
    conn.commit()


def _migrar_registos(conn) -> None:
    """Bases de dados de versões anteriores: reconstrói a tabela de registos (novo tipo 'chave'
    e colunas de vigilante/turno), copiando todos os dados existentes."""
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='registos'").fetchone()[0]
    if "'achado'" in sql:
        return
    print("[INFO] A atualizar a tabela de registos para a nova versão…")
    antigas = [r["name"] for r in conn.execute("PRAGMA table_info(registos)")]
    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("ALTER TABLE registos RENAME TO registos_antigo")
    conn.execute(_bloco_schema("registos"))
    novas = {r["name"] for r in conn.execute("PRAGMA table_info(registos)")}
    comuns = ", ".join(c for c in antigas if c in novas)
    conn.execute(f"INSERT INTO registos ({comuns}) SELECT {comuns} FROM registos_antigo")
    conn.execute("DROP TABLE registos_antigo")
    conn.commit()
    conn.execute("PRAGMA foreign_keys = ON")


# Edifícios do Grupo Nova Imagem, criados uma única vez (só se ainda não existir nenhum).
EDIFICIOS_INICIAIS = [
    ("Edifício 6", "#2f6db5"),       # azul
    ("Edifício 7", "#2e8b57"),       # verde
    ("Edifício 8", "#e0b81f"),       # amarelo
    ("Parque Externo", "#c0392b"),   # vermelho
    ("Chaves Várias", "#7a5a9e"),    # roxo
]

# Descrição de cada edifício (mostrada ao lado do nome no quadro de chaves) — v1.6
DESCRICOES_EDIFICIOS = {
    "Edifício 6": "Nova Imagem",
    "Edifício 7": "Est. 3, Est. 4, NBN, Refeitório, Garagem",
    "Edifício 8": "Light Film, Laboratório",
    "Parque Externo": "Armazéns, Oficina, Portões",
}


def _atualizar_edificios_v16(conn) -> None:
    """Uma única vez: «Zona do Parque» passa a «Parque Externo», descrições dos edifícios
    e novo grupo «Chaves Várias»."""
    if conn.execute("SELECT 1 FROM definicoes WHERE chave = 'edificios_v16'").fetchone():
        return
    if not conn.execute("SELECT 1 FROM edificios WHERE nome = 'Parque Externo' COLLATE NOCASE").fetchone():
        conn.execute("UPDATE edificios SET nome = 'Parque Externo' WHERE nome = 'Zona do Parque' COLLATE NOCASE")
        conn.execute("UPDATE registos SET edificio = 'Parque Externo' WHERE tipo = 'chave' AND hora_fim IS NULL "
                     "AND edificio = 'Zona do Parque'")
    for nome, descricao in DESCRICOES_EDIFICIOS.items():
        conn.execute("UPDATE edificios SET descricao = ? WHERE nome = ? COLLATE NOCASE "
                     "AND (descricao IS NULL OR descricao = '')", (descricao, nome))
    if conn.execute("SELECT COUNT(*) FROM edificios").fetchone()[0] and \
            not conn.execute("SELECT 1 FROM edificios WHERE nome = 'Chaves Várias' COLLATE NOCASE").fetchone():
        ordem = conn.execute("SELECT IFNULL(MAX(ordem), 0) + 1 FROM edificios").fetchone()[0]
        conn.execute("INSERT INTO edificios (nome, cor, ordem) VALUES ('Chaves Várias', '#7a5a9e', ?)", (ordem,))
    conn.execute("INSERT INTO definicoes (chave, valor) VALUES ('edificios_v16', '1')")


def _criar_edificios_iniciais(conn) -> None:
    if conn.execute("SELECT 1 FROM definicoes WHERE chave = 'edificios_iniciais'").fetchone():
        return
    if conn.execute("SELECT COUNT(*) FROM edificios").fetchone()[0] == 0:
        for ordem, (nome, cor) in enumerate(EDIFICIOS_INICIAIS, start=1):
            conn.execute("INSERT INTO edificios (nome, cor, ordem) VALUES (?,?,?)", (nome, cor, ordem))
        print("[INFO] Criados os edifícios iniciais: " + ", ".join(n for n, _ in EDIFICIOS_INICIAIS))
    conn.execute("INSERT INTO definicoes (chave, valor) VALUES ('edificios_iniciais', '1')")


def _criar_admin_inicial(conn) -> None:
    if conn.execute("SELECT COUNT(*) FROM utilizadores").fetchone()[0] == 0:
        conn.execute(
            "INSERT INTO utilizadores (numero, nome, perfil, password_hash, mudar_password) "
            "VALUES (?, ?, 'admin', ?, 1)",
            (config.ADMIN_NUMERO, "Administrador", hash_password(config.ADMIN_PASSWORD)),
        )
        print(f"[INFO] Criada a conta de administração '{config.ADMIN_NUMERO}'. "
              "A palavra-passe tem de ser alterada no primeiro início de sessão.")


# Contas de administração pedidas em dezembro de 2026. A palavra-passe inicial é comum a todas e
# só serve para o primeiro acesso: a aplicação obriga cada pessoa a definir a sua.
# Guarda-se apenas o resumo (hash) da palavra-passe inicial, nunca o texto.
ADMINS_V165 = (
    ("pedro.achando", "Pedro Achando"),
    ("ana.cristina", "Ana Cristina"),
    ("joaquim.carvalho", "Joaquim Carvalho"),
    ("tania.nunes", "Tânia Nunes"),
)
_HASH_INICIAL_V165 = "pbkdf2_sha256$240000$dffc7eaf60404b6cbc58c554a7e3cb2e$1b3e285431602fc34f1abcbebfcfdab7f6d256d620bbf7be1bdc42a24c6f04ee"


def _criar_admins_v165(conn) -> None:
    """Uma única vez: cria as contas de administração novas (se o número ainda não existir)."""
    if conn.execute("SELECT 1 FROM definicoes WHERE chave = 'admins_v165'").fetchone():
        return
    for numero, nome in ADMINS_V165:
        if not conn.execute("SELECT 1 FROM utilizadores WHERE numero = ? COLLATE NOCASE", (numero,)).fetchone():
            conn.execute("INSERT INTO utilizadores (numero, nome, perfil, password_hash, mudar_password) "
                         "VALUES (?, ?, 'admin', ?, 1)", (numero, nome, _HASH_INICIAL_V165))
            print(f"[INFO] Criada a conta de administração '{numero}' ({nome}).")
    conn.execute("INSERT INTO definicoes (chave, valor) VALUES ('admins_v165', '1')")


def inicializar() -> None:
    """Cria/migra as tabelas, ativa WAL, cria o admin inicial e faz a cópia de segurança diária."""
    with ligacao() as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
        _migrar(conn)
        conn.executescript(INDICES)
        _criar_admin_inicial(conn)
        _criar_admins_v165(conn)
        # correções feitas antes de existir o histórico de correções (v1.6.2 a v1.6.5): fica uma entrada
        conn.execute("INSERT INTO correcoes_hora (registo_id, hora_anterior, hora_nova, utilizador_id, em) "
                     "SELECT id, hora_original, hora_inicio, hora_corrigida_por, COALESCE(hora_corrigida_em, atualizado_em) "
                     "FROM registos WHERE hora_original IS NOT NULL "
                     "AND id NOT IN (SELECT registo_id FROM correcoes_hora)")
        _criar_edificios_iniciais(conn)
        _atualizar_edificios_v16(conn)
        # a administração deixou de fazer turnos: fecha os que tenham ficado abertos
        conn.execute("UPDATE turnos SET fim = ?, notas_fim = COALESCE(notas_fim, "
                     "'Fechado automaticamente: a administração não faz turnos.') "
                     "WHERE fim IS NULL AND utilizador_id IN (SELECT id FROM utilizadores WHERE perfil = 'admin')", (agora(),))
        conn.execute("DELETE FROM sessoes WHERE expira_em < ?", (agora(),))
    copia_seguranca_diaria()


def copia_seguranca_diaria() -> None:
    try:
        config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        destino = config.BACKUP_DIR / f"portaria-{date.today().isoformat()}.db"
        if not destino.exists():
            origem = ligar()
            copia = sqlite3.connect(destino)
            with copia:
                origem.backup(copia)
            copia.close()
            origem.close()
        copias = sorted(config.BACKUP_DIR.glob("portaria-*.db"))
        for antiga in copias[: max(0, len(copias) - config.BACKUP_DIAS)]:
            antiga.unlink(missing_ok=True)
    except Exception as erro:  # a cópia nunca deve impedir o arranque
        print(f"[AVISO] Cópia de segurança falhou: {erro}")


# ---------------------------------------------------------------- definições

def obter_definicoes() -> dict:
    """Definições efetivas: valores guardados na Administração sobrepõem-se ao .env."""
    valores = dict(config.SMTP_DEFAULTS)
    with ligacao() as conn:
        for linha in conn.execute("SELECT chave, valor FROM definicoes"):
            if linha["valor"] is not None and linha["valor"] != "":
                valores[linha["chave"]] = linha["valor"]
    return valores


def guardar_definicoes(novos: dict) -> None:
    with ligacao() as conn:
        for chave, valor in novos.items():
            conn.execute(
                "INSERT INTO definicoes (chave, valor) VALUES (?, ?) "
                "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
                (chave, "" if valor is None else str(valor)),
            )
