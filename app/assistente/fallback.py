"""Fallback sem LLM: mapeia perguntas comuns em português para SQL pronto.

Usado quando OPENROUTER_API_KEY não está configurada. Cada template
é um SELECT já validado de antemão pelas mesmas regras do validador.
"""

TEMPLATES: list[tuple[tuple[str, ...], str]] = [
    (
        ("mais saíram", "mais vendidos", "top produtos", "mais sai"),
        """
        SELECT p.nome, SUM(i.quantidade) AS quantidade_vendida
        FROM itens_pedido i
        JOIN produtos p ON p.id = i.produto_id
        JOIN pedidos pe ON pe.id = i.pedido_id
        WHERE pe.status = 'confirmado'
          AND pe.created_at >= date_trunc('month', CURRENT_DATE)
        GROUP BY p.id, p.nome
        ORDER BY quantidade_vendida DESC
        LIMIT 10
        """,
    ),
    (
        ("mais saíram", "mais vendidos", "top produtos"),
        """
        SELECT p.nome, SUM(i.quantidade) AS quantidade_vendida
        FROM itens_pedido i
        JOIN produtos p ON p.id = i.produto_id
        JOIN pedidos pe ON pe.id = i.pedido_id
        WHERE pe.status = 'confirmado'
        GROUP BY p.id, p.nome
        ORDER BY quantidade_vendida DESC
        LIMIT 10
        """,
    ),
    (
        ("estoque", "estoque baixo", "repor", "mínimo"),
        """
        SELECT p.sku, p.nome, e.estoque_atual, e.estoque_minimo, f.codigo AS filial
        FROM estoques_filial e
        JOIN produtos p ON p.id = e.produto_id
        JOIN filiais f ON f.id = e.filial_id
        WHERE p.ativo AND e.estoque_atual <= e.estoque_minimo
        ORDER BY e.estoque_atual - e.estoque_minimo
        LIMIT 50
        """,
    ),
    (
        ("faturamento", "vendas", "receita", "faturou"),
        """
        SELECT date_trunc('month', confirmed_at) AS mes, SUM(total_centavos) AS faturamento_centavos
        FROM pedidos
        WHERE status = 'confirmado'
        GROUP BY 1
        ORDER BY 1 DESC
        LIMIT 12
        """,
    ),
    (
        ("clientes", "quantos clientes", "cliente"),
        """
        SELECT nome, documento, email FROM clientes ORDER BY created_at DESC LIMIT 50
        """,
    ),
]


def gerar_sql_fallback(pergunta: str) -> str:
    p = pergunta.lower()
    for chaves, sql in TEMPLATES:
        if any(c in p for c in chaves):
            return sql
    raise LookupError(
        "Sem a chave do LLM, só sei responder perguntas sobre: produtos mais vendidos, "
        "estoque baixo, faturamento por mês e clientes."
    )
