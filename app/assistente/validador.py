"""Validação de SQL gerado pelo assistente.

Regras:
- Uma única instrução, sem ';'
- Deve começar com SELECT
- Só tabelas da allowlist
- Nenhuma palavra-chave de escrita/DDL/sistema
- LIMIT obrigatório (aplica 200 se ausente)
"""

import re

import httpx

from app.config import get_settings

TABELAS_PERMITIDAS = {
    "produtos",
    "clientes",
    "pedidos",
    "itens_pedido",
    "movimentacoes_estoque",
    "estoques_filial",
    "filiais",
    # usuarios propositalmente fora: evita vazamento de email/senha_hash via LLM
}

PALAVRAS_PROIBIDAS = {
    "insert", "update", "delete", "drop", "alter", "create", "truncate",
    "grant", "revoke", "copy", "vacuum", "analyze", "call", "do", "set",
    "reset", "reindex", "comment", "lock", "listen", "notify", "with",
}

_FORBIDDEN_RE = re.compile(r"\b(" + "|".join(PALAVRAS_PROIBIDAS) + r")\b", re.IGNORECASE)
_TABLE_RE = re.compile(r"\b(?:from|join)\s+([a-zA-Z_][a-zA-Z0-9_.]*)", re.IGNORECASE)


class SQLError(Exception):
    """SQL gerado viola as regras de segurança."""


def validar_sql(sql: str) -> str:
    """Valida e devolve o SQL pronto para executar (com LIMIT). Levanta SQLError."""
    sql = sql.strip().rstrip(";").strip()
    if not sql:
        raise SQLError("SQL vazio")
    if ";" in sql:
        raise SQLError("Múltiplas instruções não são permitidas")
    if not re.match(r"^select\b", sql, re.IGNORECASE):
        raise SQLError("Apenas SELECT é permitido")
    proibida = _FORBIDDEN_RE.search(sql)
    if proibida:
        raise SQLError(f"Palavra proibida no SQL: {proibida.group(1).upper()}")
    for tabela in _TABLE_RE.findall(sql):
        nome = tabela.split(".")[-1].lower()
        if nome in {"pg_catalog", "information_schema"} or tabela.lower().startswith("pg_"):
            raise SQLError("Acesso a tabelas de sistema não é permitido")
        if nome not in TABELAS_PERMITIDAS:
            raise SQLError(f"Tabela '{nome}' não está na allowlist")
    if not re.search(r"\blimit\s+\d+\b", sql, re.IGNORECASE):
        sql += "\nLIMIT 200"
    return sql


ESQUEMA_PARA_PROMPT = """
Tabelas (PostgreSQL):
- produtos(id, sku, nome, preco_centavos, estoque_atual, estoque_minimo, ativo) — estoque_atual é soma agregada de todas as filiais
- estoques_filial(id, produto_id -> produtos.id, filial_id -> filiais.id, estoque_atual, estoque_minimo) — saldo por filial (fonte de verdade)
- filiais(id, codigo, nome, cidade, uf, ativa, eh_matriz)
- clientes(id, nome, documento, email, telefone, created_at)
- pedidos(id, cliente_id -> clientes.id, vendedor_id -> usuarios.id, filial_id -> filiais.id, status ('rascunho'|'confirmado'|'cancelado'), total_centavos, created_at, confirmed_at)
- itens_pedido(id, pedido_id -> pedidos.id, produto_id -> produtos.id, quantidade, preco_unitario_centavos)
- movimentacoes_estoque(id, produto_id -> produtos.id, filial_id -> filiais.id, tipo ('entrada'|'saida'|'ajuste'), quantidade, saldo_apos, origem_tipo, origem_id, usuario_id, created_at)
Regras: gere APENAS uma instrução SELECT válida em PostgreSQL, sem ';', sem subconsultas em tabelas fora da lista, com LIMIT no máximo 200. Valores monetários estão em centavos. Nunca consulte a tabela usuarios. Para estoque operacional, prefira estoques_filial.
"""


PROMPT_SISTEMA = (
    "Você é um gerador de SQL somente leitura para um sistema de pedidos e estoque. "
    "Responda APENAS com o SQL, sem explicações, sem markdown, sem ponto e vírgula."
    + ESQUEMA_PARA_PROMPT
)


def _limpar_cercas(texto: str) -> str:
    return (
        texto.strip()
        .removeprefix("```sql")
        .removeprefix("```")
        .removesuffix("```")
        .strip()
    )


def _extrair_sql_de_reasoning(reasoning: str) -> str:
    """Modelos reasoning às vezes deixam o SQL só no campo reasoning."""
    # Pega o último bloco SELECT... até ';' ou fim (o rascunho final costuma ser o último).
    blocos = re.findall(r"(?is)\b(select\b.*?)(?:;|\Z)", reasoning)
    return _limpar_cercas(blocos[-1]) if blocos else ""


async def gerar_sql_via_llm(pergunta: str) -> str:
    """Chama o OpenRouter. Levanta RuntimeError se não houver chave ou falhar."""
    cfg = get_settings()
    if not cfg.openrouter_api_key:
        raise RuntimeError("OPENROUTER_API_KEY não configurada")
    async with httpx.AsyncClient(timeout=60) as client:
        payload = {
            "model": cfg.openrouter_model,
            "messages": [
                {"role": "system", "content": PROMPT_SISTEMA},
                {"role": "user", "content": pergunta},
            ],
            "max_tokens": 1500,
            "temperature": 0,
        }
        headers = {"Authorization": f"Bearer {cfg.openrouter_api_key}"}
        url = f"{cfg.openrouter_base_url.rstrip('/')}/chat/completions"
        # 1 retry: os modelos gratuitos falham com 429/5xx de vez em quando
        for tentativa in range(2):
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code == 429:
                reset = resp.headers.get("x-ratelimit-reset")
                detalhe = ""
                if reset and reset.isdigit():
                    from datetime import datetime, timezone
                    quando = datetime.fromtimestamp(int(reset) / 1000, tz=timezone.utc)
                    detalhe = f" (reseta em {quando:%H:%M} UTC)"
                raise RuntimeError(f"Cota diária do OpenRouter gratuita esgotada{detalhe}")
            if resp.status_code in (500, 502, 503, 504) and tentativa == 0:
                continue
            break
    resp.raise_for_status()
    mensagem = resp.json()["choices"][0]["message"]
    sql = _limpar_cercas(mensagem.get("content") or "")
    if not sql:
        sql = _extrair_sql_de_reasoning(mensagem.get("reasoning") or "")
    if not sql:
        raise RuntimeError("LLM não retornou SQL utilizável")
    return sql
