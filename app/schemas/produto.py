import re
from datetime import datetime

from pydantic import BaseModel, field_validator

_DATA_URI_RE = re.compile(r"^data:image/(svg\+xml|png|jpeg|webp);base64,[A-Za-z0-9+/=]+$")


def _validar_imagem_url(v: str | None) -> str | None:
    if v is None:
        return None
    limpo = v.strip()
    if not limpo:
        return None
    if len(limpo) > 160_000:
        raise ValueError("imagem excede o limite permitido (160 KB)")
    if limpo.startswith("/assets/") or limpo.startswith("https://") or _DATA_URI_RE.match(limpo):
        return limpo
    raise ValueError("imagem_url deve ser /assets/..., https://... ou data:image/*;base64")


class ProdutoEntrada(BaseModel):
    sku: str
    nome: str
    preco_centavos: int
    estoque_atual: int = 0
    estoque_minimo: int = 0
    imagem_url: str | None = None
    filial_id: int | None = None  # onde o saldo inicial entra

    @field_validator("imagem_url")
    @classmethod
    def validar_imagem_url(cls, v: str | None) -> str | None:
        return _validar_imagem_url(v)

    @field_validator("preco_centavos", "estoque_atual", "estoque_minimo")
    @classmethod
    def nao_negativo(cls, v: int) -> int:
        if v < 0:
            raise ValueError("não pode ser negativo")
        return v


class ProdutoAtualizacao(BaseModel):
    sku: str | None = None
    nome: str | None = None
    preco_centavos: int | None = None
    estoque_minimo: int | None = None  # atualiza mínimo da filial (via query) ou catálogo
    imagem_url: str | None = None
    ativo: bool | None = None

    @field_validator("imagem_url")
    @classmethod
    def validar_imagem_url(cls, v: str | None) -> str | None:
        return _validar_imagem_url(v)


class ProdutoSaida(BaseModel):
    id: int
    sku: str
    nome: str
    preco_centavos: int
    estoque_atual: int
    estoque_minimo: int
    imagem_url: str | None = None
    ativo: bool
    alerta_estoque: bool
    filial_id: int | None = None

    model_config = {"from_attributes": True}


class MovimentacaoEntrada(BaseModel):
    tipo: str  # entrada | saida | ajuste
    quantidade: int
    origem_tipo: str = "manual"
    filial_id: int | None = None


class GerarImagemEntrada(BaseModel):
    nome: str
    sku: str = ""
    descricao: str = ""

    @field_validator("nome")
    @classmethod
    def nome_obrigatorio(cls, v: str) -> str:
        limpo = v.strip()
        if len(limpo) < 2:
            raise ValueError("informe o nome do produto para gerar a imagem")
        return limpo


class GerarImagemSaida(BaseModel):
    imagem_url: str
    modelo: str
    fonte: str  # "nemotron" | "fallback"
