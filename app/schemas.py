"""Modelos de dados (validação dos pedidos à API)."""
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

Tipo = Literal["funcionario", "viatura", "visitante", "troca", "chave", "achado"]

TIPOS_LABEL = {
    "funcionario": "Funcionário",
    "viatura": "Viatura da frota",
    "visitante": "Visitante",
    "troca": "Viatura pessoal",
    "chave": "Chave",
    "achado": "Perdidos e achados",
}


def _limpar(valor):
    if isinstance(valor, str):
        valor = valor.strip()
        return valor or None
    return valor


class RegistoBase(BaseModel):
    nome: Optional[str] = Field(default=None, max_length=150)
    categoria: Optional[str] = Field(default=None, max_length=40)
    departamento: Optional[str] = Field(default=None, max_length=120)
    empresa: Optional[str] = Field(default=None, max_length=150)
    documento: Optional[str] = Field(default=None, max_length=40)
    pessoa_visitar: Optional[str] = Field(default=None, max_length=150)
    matricula: Optional[str] = Field(default=None, max_length=20)
    modelo: Optional[str] = Field(default=None, max_length=80)
    matricula_pessoal: Optional[str] = Field(default=None, max_length=20)
    lugar: Optional[str] = Field(default=None, max_length=30)
    etiqueta: Optional[str] = Field(default=None, max_length=30)
    telemovel: Optional[str] = Field(default=None, max_length=30)
    encontrado_por: Optional[str] = Field(default=None, max_length=150)
    entregue_a: Optional[str] = Field(default=None, max_length=150)
    km_saida: Optional[int] = Field(default=None, ge=0, le=9_999_999)
    km_entrada: Optional[int] = Field(default=None, ge=0, le=9_999_999)
    destino: Optional[str] = Field(default=None, max_length=200)
    chave: Optional[str] = Field(default=None, max_length=30)
    edificio_id: Optional[int] = None      # chaves: edifício a que a chave pertence
    observacoes: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("*", mode="before")
    @classmethod
    def limpar_strings(cls, v):
        return _limpar(v)


class RegistoCriar(RegistoBase):
    tipo: Tipo


class RegistoEditar(RegistoBase):
    hora_inicio: Optional[str] = None  # "YYYY-MM-DDTHH:MM" ou "YYYY-MM-DD HH:MM:SS"
    hora_fim: Optional[str] = None
    reabrir: bool = False  # True = apaga a hora de fim (volta a "em curso")


class CorrecaoHora(BaseModel):
    """O vigilante corrige a hora de início de um registo em curso (ex.: anotou em papel e registou mais tarde)."""
    hora_inicio: datetime


class Fecho(BaseModel):
    km_entrada: Optional[int] = Field(default=None, ge=0, le=9_999_999)
    observacoes: Optional[str] = Field(default=None, max_length=1000)
    entregue_a: Optional[str] = Field(default=None, max_length=150)   # perdidos e achados
    telemovel: Optional[str] = Field(default=None, max_length=30)     # viaturas pessoais, se faltar

    @field_validator("observacoes", "entregue_a", "telemovel", mode="before")
    @classmethod
    def limpar(cls, v):
        return _limpar(v)


class Filtros(BaseModel):
    q: Optional[str] = None                 # pesquisa global
    tipos: list[Tipo] = []                  # vazio = todos
    estado: Literal["todos", "ativos", "concluidos"] = "todos"
    nome: Optional[str] = None
    sala: Optional[str] = None              # sala / departamento
    matricula: Optional[str] = None         # empresa ou pessoal
    data_inicio: Optional[str] = None       # YYYY-MM-DD
    data_fim: Optional[str] = None          # YYYY-MM-DD
    turno_id: Optional[int] = None          # registos de um turno
    vigilante_id: Optional[int] = None      # registos abertos por um vigilante

    @field_validator("q", "nome", "sala", "matricula", "data_inicio", "data_fim", mode="before")
    @classmethod
    def limpar(cls, v):
        return _limpar(v)


class PedidoEmail(BaseModel):
    filtros: Filtros = Filtros()
    destinatarios: list[str] = []
    assunto: Optional[str] = None
    mensagem: Optional[str] = None
    incluir_tabela: bool = True
    anexo_csv: bool = True
    anexo_pdf: bool = False


class Definicoes(BaseModel):
    empresa_nome: Optional[str] = None
    smtp_host: Optional[str] = None
    smtp_port: Optional[str] = None
    smtp_user: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_seguranca: Optional[Literal["starttls", "ssl", "nenhuma"]] = None
    smtp_verificar_cert: Optional[bool] = None
    smtp_remetente: Optional[str] = None
    smtp_remetente_nome: Optional[str] = None
    email_destinatarios: Optional[str] = None


class ViaturaIn(BaseModel):
    matricula: str = Field(min_length=2, max_length=20)
    modelo: Optional[str] = Field(default=None, max_length=80)
    km_atual: Optional[int] = Field(default=None, ge=0)
    ativa: bool = True
    notas: Optional[str] = Field(default=None, max_length=300)


class FuncionarioIn(BaseModel):
    id: Optional[int] = None
    numero: Optional[str] = Field(default=None, max_length=30)
    nome: str = Field(min_length=2, max_length=150)
    departamento: Optional[str] = Field(default=None, max_length=150)
    empresa: Optional[str] = Field(default=None, max_length=150)
    ativo: bool = True
    notas: Optional[str] = Field(default=None, max_length=300)

    @field_validator("numero", "nome", "departamento", "empresa", "notas", mode="before")
    @classmethod
    def limpar(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v


# ------------------------------------------------------------ contas e turnos

Perfil = Literal["vigilante", "admin"]


class Login(BaseModel):
    numero: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=200)


class MudarPassword(BaseModel):
    atual: str = Field(min_length=1, max_length=200)
    nova: str = Field(min_length=6, max_length=200)


TIPOS_NOTA = {"incidente": "Incidente", "avaria": "Avaria", "informacao": "Informação", "outro": "Outro"}


class NotaIn(BaseModel):
    tipo: Literal["incidente", "avaria", "informacao", "outro"] = "informacao"
    urgente: bool = False
    local: Optional[str] = Field(default=None, max_length=120)
    texto: str = Field(min_length=3, max_length=4000)

    @field_validator("local", "texto", mode="before")
    @classmethod
    def limpar(cls, v):
        v = v.strip() if isinstance(v, str) else v
        return v or None


class NotasConfig(BaseModel):
    destinatarios: str = Field(default="", max_length=1000)
    envio: Literal["imediato", "fim_turno", "desligado"] = "imediato"
    urgentes_logo: bool = True


class UtilizadorIn(BaseModel):
    numero: str = Field(min_length=1, max_length=40)
    nome: str = Field(min_length=2, max_length=120)
    perfil: Perfil = "vigilante"
    ativo: bool = True
    password: Optional[str] = Field(default=None, max_length=200)  # obrigatória ao criar
    numero_vigilante: Optional[str] = Field(default=None, max_length=30)  # n.º de cartão; também serve para entrar

    @field_validator("numero", "nome", mode="before")
    @classmethod
    def limpar(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("numero_vigilante", mode="before")
    @classmethod
    def limpar_num(cls, v):
        v = v.strip() if isinstance(v, str) else v
        return v or None


class NotasTurno(BaseModel):
    notas: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("notas", mode="before")
    @classmethod
    def limpar(cls, v):
        return _limpar(v)


Periodo = Literal["turno", "hoje", "ontem", "7dias", "mes", "mes_anterior"]


class ModeloEnvioIn(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    tipos: list[Tipo] = []
    estado: Literal["todos", "ativos", "concluidos"] = "todos"
    periodo: Periodo = "turno"
    sala: Optional[str] = Field(default=None, max_length=120)
    destinatarios: str = Field(min_length=3, max_length=1000)
    assunto: Optional[str] = Field(default=None, max_length=200)
    incluir_tabela: bool = True
    anexo_csv: bool = True
    anexo_pdf: bool = False
    ao_fechar_turno: bool = False
    disponivel_vigilantes: bool = True
    ativo: bool = True

    @field_validator("sala", "assunto", mode="before")
    @classmethod
    def limpar(cls, v):
        return _limpar(v)


class ChaveIn(BaseModel):
    id: Optional[int] = None
    edificio_id: Optional[int] = None
    codigo: str = Field(min_length=1, max_length=30)
    sala: Optional[str] = Field(default=None, max_length=120)
    descricao: Optional[str] = Field(default=None, max_length=200)
    ativa: bool = True

    @field_validator("codigo", "sala", "descricao", mode="before")
    @classmethod
    def limpar(cls, v):
        return _limpar(v)


class ImapIn(BaseModel):
    imap_ativo: bool = False
    imap_host: Optional[str] = Field(default=None, max_length=200)
    imap_port: Optional[int] = Field(default=993, ge=1, le=65535)
    imap_seguranca: Literal["ssl", "starttls", "nenhuma"] = "ssl"
    imap_user: Optional[str] = Field(default=None, max_length=200)
    imap_password: Optional[str] = Field(default=None, max_length=500)
    imap_pasta: Optional[str] = Field(default="INBOX", max_length=200)
    imap_intervalo: int = Field(default=60, ge=30, le=3600)
    imap_verificar_cert: bool = True


class EdificioIn(BaseModel):
    id: Optional[int] = None
    nome: str = Field(min_length=1, max_length=80)
    cor: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    ordem: int = 0
    descricao: Optional[str] = Field(default=None, max_length=200)

    @field_validator("nome", "descricao", mode="before")
    @classmethod
    def limpar(cls, v):
        return v.strip() if isinstance(v, str) else v


class BalaoMapaIn(BaseModel):
    titulo: str = Field(min_length=1, max_length=60)
    texto: Optional[str] = Field(default="", max_length=1000)
    x: float = Field(ge=-1000, le=1000)
    z: float = Field(ge=-1000, le=1000)
    altura: float = Field(default=0, ge=0, le=100)
    zona: Literal["ed6", "ed7", "ed8", "parque", ""] = ""
    dentro: bool = False

    @field_validator("titulo", "texto", mode="before")
    @classmethod
    def limpar(cls, v):
        return v.strip() if isinstance(v, str) else v


class SequenciaChaves(BaseModel):
    edificio_id: Optional[int] = None
    de: int = Field(ge=0, le=99999)
    ate: int = Field(ge=0, le=99999)
    prefixo: Optional[str] = Field(default="", max_length=10)
    sala: Optional[str] = Field(default=None, max_length=120)


class ImpressoraIn(BaseModel):
    id: Optional[int] = None
    nome: str = Field(min_length=1, max_length=80)
    tipo: Literal["a4", "talao80", "talao58"] = "a4"
    ligacao: Literal["ipp", "ipps", "raw"] = "ipp"
    host: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9.\-]+$")
    porta: Optional[int] = Field(default=None, ge=1, le=65535)
    caminho: Optional[str] = Field(default="/ipp/print", max_length=120)
    predefinida: bool = False
    ativa: bool = True


class PedidoImpressao(BaseModel):
    impressora_id: int
    registo_id: Optional[int] = None       # talão de um registo
    filtros: Optional[Filtros] = None      # relatório (lista)
