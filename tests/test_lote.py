"""RF-11 / RF-13 / RF-15 / RNF-04 — Importação em lote de entradas de estoque."""

import io
import time

import pytest
from sqlalchemy import func, select

from app.models import (
    AuditoriaEvento,
    Cliente,
    EstoqueFilial,
    ItemPedido,
    MovimentacaoEstoque,
    Pedido,
    Produto,
)


def _csv(sep: str = ",", linhas: list[tuple[str, str, str]] | None = None) -> bytes:
    """Monta um CSV com cabeçalho e linhas (sku, quantidade, observacao)."""
    cab = sep.join(["sku", "quantidade", "observacao"])
    corpo = "\n".join(sep.join(l) for l in linhas or [])
    conteudo = f"{cab}\n{corpo}\n" if corpo else f"{cab}\n"
    return conteudo.encode("utf-8")


def _lote_50_com_3_invalidas(sep: str = ",") -> list[tuple[str, str, str]]:
    """50 linhas: 47 válidas alternando SKUs e 3 inválidas (posições 11, 25 e 40
    dos dados = linhas físicas 12, 26 e 41 do arquivo, contando o cabeçalho)."""
    linhas: list[tuple[str, str, str]] = []
    for i in range(1, 51):
        if i == 11:
            linhas.append(("SKU-FANTASMA", "5", "sku inexistente"))
        elif i == 25:
            linhas.append(("SKU-A", "abc", "quantidade não inteira"))
        elif i == 40:
            linhas.append(("SKU-A", "0", "quantidade <= 0"))
        else:
            sku = ["SKU-A", "SKU-B", "SKU-C"][i % 3]
            linhas.append((sku, str(i), f"lote teste linha {i}"))
    return linhas


@pytest.mark.asyncio
async def test_preview_valida_sem_gravar(cliente_http, headers, db, produto):
    # Cria SKUs extras usados pelo lote
    db.add(Produto(sku="SKU-B", nome="Mouse", preco_centavos=5000, estoque_atual=0, estoque_minimo=1))
    db.add(Produto(sku="SKU-C", nome="Monitor", preco_centavos=90000, estoque_atual=0, estoque_minimo=1))
    await db.commit()

    resp = await cliente_http.post(
        "/lote/entradas/preview",
        headers=headers("estoquista"),
        files={"arquivo": ("lote.csv", _csv(linhas=_lote_50_com_3_invalidas()), "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    rel = resp.json()
    assert rel["processadas"] == 50
    assert rel["validas"] == 47
    assert rel["gravadas"] == 0  # preview NÃO grava
    assert rel["rejeitadas"] == 3
    motivos = {e["linha"]: e["motivo"] for e in rel["erros"]}
    assert len(motivos) == 3
    assert any("SKU-FANTASMA" in m for m in motivos.values())
    assert any("quantidade" in m for m in motivos.values())

    # Nada foi gravado: sem movimentações de importação
    total = (
        await db.execute(
            select(func.count()).select_from(MovimentacaoEstoque).where(
                MovimentacaoEstoque.origem_tipo == "importacao"
            )
        )
    ).scalar()
    assert total == 0


@pytest.mark.asyncio
async def test_confirmar_grava_validas_e_reporta_invalidas(cliente_http, headers, db, produto):
    db.add(Produto(sku="SKU-B", nome="Mouse", preco_centavos=5000, estoque_atual=0, estoque_minimo=1))
    db.add(Produto(sku="SKU-C", nome="Monitor", preco_centavos=90000, estoque_atual=0, estoque_minimo=1))
    await db.commit()

    resp = await cliente_http.post(
        "/lote/entradas/confirmar",
        headers=headers("estoquista"),
        files={"arquivo": ("lote.csv", _csv(linhas=_lote_50_com_3_invalidas()), "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    rel = resp.json()
    assert rel["gravadas"] == 47
    assert rel["rejeitadas"] == 3
    erros = rel["erros"]
    assert len(erros) == 3
    assert all("linha" in e and "motivo" in e for e in erros)

    # RF-13: movimentações com origem_tipo="importacao" e usuario do importador
    movs = (
        await db.execute(select(MovimentacaoEstoque).where(MovimentacaoEstoque.origem_tipo == "importacao"))
    ).scalars().all()
    assert len(movs) == 47
    assert all(m.tipo.value == "entrada" for m in movs)
    assert all(m.usuario_id is not None for m in movs)

    # Saldo por filial (fonte de verdade) refletiu as entradas.
    # sku = [A,B,C][i % 3]; linhas inválidas: 11 (SKU-C trocado por SKU-FANTASMA),
    # 25 e 40 (SKU-B com quantidade inválida).
    esperados = {
        "SKU-A": 5 + sum(range(3, 49, 3)),
        "SKU-B": sum(range(1, 50, 3)) - 25 - 40,
        "SKU-C": sum(range(2, 51, 3)) - 11,
    }
    for sku, esperado in esperados.items():
        p = (await db.execute(select(Produto).where(Produto.sku == sku))).scalar_one()
        e = (
            await db.execute(
                select(EstoqueFilial).where(EstoqueFilial.produto_id == p.id, EstoqueFilial.filial_id == 1)
            )
        ).scalar_one()
        assert e.estoque_atual == esperado, sku


@pytest.mark.asyncio
async def test_confirmar_acima_do_limite_recusado(cliente_http, headers, db, produto):
    linhas = [("SKU-A", "1", "") for _ in range(1001)]
    resp = await cliente_http.post(
        "/lote/entradas/confirmar",
        headers=headers("estoquista"),
        files={"arquivo": ("lote.csv", _csv(linhas=linhas), "text/csv")},
    )
    assert resp.status_code == 400, resp.text
    assert "1000" in resp.json()["detail"]

    # Nada gravado
    total = (
        await db.execute(
            select(func.count()).select_from(MovimentacaoEstoque).where(
                MovimentacaoEstoque.origem_tipo == "importacao"
            )
        )
    ).scalar()
    assert total == 0


@pytest.mark.asyncio
async def test_aceita_separador_e_latin1(cliente_http, headers, db, produto):
    csv_latin1 = "sku;quantidade;observacao\nSKU-A;3;reposição de caixa\n".encode("latin-1")
    resp = await cliente_http.post(
        "/lote/entradas/confirmar",
        headers=headers("estoquista"),
        files={"arquivo": ("lote.csv", csv_latin1, "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["gravadas"] == 1


@pytest.mark.asyncio
async def test_vendedor_sem_permissao(cliente_http, headers, produto):
    resp = await cliente_http.post(
        "/lote/entradas/preview",
        headers=headers("vendedor"),
        files={"arquivo": ("lote.csv", _csv(), "text/csv")},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_auditoria_com_contadores(cliente_http, headers, db, produto):
    db.add(Produto(sku="SKU-B", nome="Mouse", preco_centavos=5000, estoque_atual=0, estoque_minimo=1))
    db.add(Produto(sku="SKU-C", nome="Monitor", preco_centavos=90000, estoque_atual=0, estoque_minimo=1))
    await db.commit()
    resp = await cliente_http.post(
        "/lote/entradas/confirmar",
        headers=headers("estoquista"),
        files={"arquivo": ("lote.csv", _csv(linhas=_lote_50_com_3_invalidas()), "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    evento = (
        await db.execute(
            select(AuditoriaEvento).where(AuditoriaEvento.acao == "lote.importar_entradas").order_by(
                AuditoriaEvento.id.desc()
            )
        )
    ).scalars().first()
    assert evento is not None
    assert "processadas=50" in evento.detalhe
    assert "gravadas=47" in evento.detalhe
    assert "rejeitadas=3" in evento.detalhe


@pytest.mark.asyncio
async def test_500_linhas_validas_em_menos_de_30s(cliente_http, headers, db, produto):
    db.add(Produto(sku="SKU-B", nome="Mouse", preco_centavos=5000, estoque_atual=0, estoque_minimo=1))
    await db.commit()
    linhas = [("SKU-A" if i % 2 else "SKU-B", "2", f"linha {i}") for i in range(500)]
    inicio = time.monotonic()
    resp = await cliente_http.post(
        "/lote/entradas/confirmar",
        headers=headers("estoquista"),
        files={"arquivo": ("lote.csv", _csv(linhas=linhas), "text/csv")},
    )
    duracao = time.monotonic() - inicio
    assert resp.status_code == 200, resp.text
    assert resp.json()["gravadas"] == 500
    assert duracao < 30, f"importação de 500 linhas levou {duracao:.1f}s"


# ---------------------------------------------------------------- T-12: pedidos


def _csv_pedidos(sep: str = ",", linhas: list[tuple[str, str, str]] | None = None) -> bytes:
    """Monta um CSV de pedidos com cabeçalho (cliente_documento, sku, quantidade)."""
    cab = sep.join(["cliente_documento", "sku", "quantidade"])
    corpo = "\n".join(sep.join(l) for l in linhas or [])
    conteudo = f"{cab}\n{corpo}\n" if corpo else f"{cab}\n"
    return conteudo.encode("utf-8")


DOC_MARIA = "123.456.789-00"
DOC_JOAO = "987.654.321-00"


# --- Achado 5 (T-R03a): número de linha físico do arquivo ---------------------


@pytest.mark.asyncio
async def test_relatorio_aponta_linha_fisica_do_arquivo(cliente_http, headers, db, produto):
    """T-R03a: os números de linha do relatório batem com as linhas FÍSICAS do
    arquivo — o cabeçalho e as linhas em branco contam no índice, para o
    usuário achar a linha problemática abrindo o arquivo."""
    conteudo = (
        "sku,quantidade,observacao\n"  # linha 1: cabeçalho
        "SKU-A,1,\n"  # linha 2: válida
        "\n"  # linha 3: em branco (não é dado, mas conta no índice)
        "SKU-FANTASMA,2,x\n"  # linha 4: inválida
    ).encode("utf-8")

    resp = await cliente_http.post(
        "/lote/entradas/preview",
        headers=headers("estoquista"),
        files={"arquivo": ("lote.csv", conteudo, "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    rel = resp.json()
    assert rel["processadas"] == 2
    erros = {e["linha"]: e["motivo"] for e in rel["erros"]}
    # sem a correção, o erro apareceria como "linha 2" (índice pós-cabeçalho)
    assert list(erros) == [4]
    assert "SKU-FANTASMA" in erros[4]


@pytest.mark.asyncio
async def test_preview_pedidos_valida_sem_gravar(cliente_http, headers, db, produto, cliente):
    db.add(Cliente(nome="João", documento=DOC_JOAO))
    await db.commit()

    linhas = [
        (DOC_MARIA, "SKU-A", "2"),
        (DOC_MARIA, "SKU-A", "1"),  # mesmo pedido: quantidades somadas
        (DOC_JOAO, "SKU-A", "1"),
        ("DOC-FANTASMA", "SKU-A", "1"),  # cliente inexistente
        (DOC_MARIA, "SKU-FANTASMA", "1"),  # SKU inexistente
        (DOC_MARIA, "SKU-A", "abc"),  # quantidade inválida
    ]
    resp = await cliente_http.post(
        "/lote/pedidos/preview",
        headers=headers("vendedor"),
        files={"arquivo": ("pedidos.csv", _csv_pedidos(linhas=linhas), "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    rel = resp.json()
    assert rel["processadas"] == 6
    assert rel["validas"] == 3
    assert rel["rejeitadas"] == 3
    assert rel["confirmados"] == 2
    assert rel["rascunhos"] == 0
    assert len(rel["pedidos"]) == 2
    assert all(p["status"] == "confirmado" for p in rel["pedidos"])
    assert len(rel["erros"]) == 3
    assert any("DOC-FANTASMA" in e["motivo"] for e in rel["erros"])
    assert "cliente_documento" in rel["formato"]

    # Preview NÃO grava nada
    total_pedidos = (await db.execute(select(func.count()).select_from(Pedido))).scalar()
    assert total_pedidos == 0
    total_movs = (
        await db.execute(select(func.count()).select_from(MovimentacaoEstoque))
    ).scalar()
    assert total_movs == 0


@pytest.mark.asyncio
async def test_pedidos_com_estoque_nascem_confirmados(cliente_http, headers, db, produto, cliente):
    db.add(Cliente(nome="João", documento=DOC_JOAO))
    await db.commit()

    linhas = [
        (DOC_MARIA, "SKU-A", "2"),
        (DOC_MARIA, "SKU-A", "1"),
        (DOC_JOAO, "SKU-A", "1"),
    ]
    resp = await cliente_http.post(
        "/lote/pedidos/confirmar",
        headers=headers("vendedor"),
        files={"arquivo": ("pedidos.csv", _csv_pedidos(linhas=linhas), "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    rel = resp.json()
    assert rel["confirmados"] == 2
    assert rel["rascunhos"] == 0

    pedidos = (await db.execute(select(Pedido).order_by(Pedido.id))).scalars().all()
    assert len(pedidos) == 2
    for pedido in pedidos:
        assert pedido.status.value == "confirmado"
        assert pedido.origem == "importacao"  # RF-13
        assert pedido.confirmed_at is not None
        assert pedido.vendedor_id is not None
    # Preço SEMPRE do banco (15000) e quantidades do mesmo documento somadas
    assert pedidos[0].total_centavos == 3 * 15000
    assert pedidos[1].total_centavos == 15000
    itens = (await db.execute(select(ItemPedido).where(ItemPedido.pedido_id == pedidos[0].id))).scalars().all()
    assert len(itens) == 1 and itens[0].quantidade == 3
    assert itens[0].preco_unitario_centavos == 15000

    # Baixa atômica correta: 5 - 3 - 1 = 1 na filial 1
    estoque = (
        await db.execute(
            select(EstoqueFilial).where(EstoqueFilial.produto_id == produto.id, EstoqueFilial.filial_id == 1)
        )
    ).scalar_one()
    assert estoque.estoque_atual == 1
    # Agregado do produto sincronizado
    await db.refresh(produto)
    assert produto.estoque_atual == 1

    # RF-13: movimentações de saída com origem_tipo="importacao" apontando para o pedido
    movs = (
        await db.execute(
            select(MovimentacaoEstoque)
            .where(MovimentacaoEstoque.origem_tipo == "importacao")
            .order_by(MovimentacaoEstoque.id)
        )
    ).scalars().all()
    assert len(movs) == 2
    assert all(m.tipo.value == "saida" for m in movs)
    assert [m.origem_id for m in movs] == [pedidos[0].id, pedidos[1].id]
    assert [m.saldo_apos for m in movs] == [2, 1]


@pytest.mark.asyncio
async def test_pedido_sem_estoque_nasce_rascunho_com_motivo(cliente_http, headers, db, produto, cliente):
    linhas = [(DOC_MARIA, "SKU-A", "7")]  # estoque é 5
    resp = await cliente_http.post(
        "/lote/pedidos/confirmar",
        headers=headers("admin"),
        files={"arquivo": ("pedidos.csv", _csv_pedidos(linhas=linhas), "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    rel = resp.json()
    assert rel["confirmados"] == 0
    assert rel["rascunhos"] == 1
    assert "estoque insuficiente em SKU-A" in rel["pedidos"][0]["motivo"]

    pedido = (await db.execute(select(Pedido))).scalar_one()
    assert pedido.status.value == "rascunho"
    assert pedido.origem == "importacao"
    # Estoque intocado: sem baixa e sem movimentação
    estoque = (
        await db.execute(
            select(EstoqueFilial).where(EstoqueFilial.produto_id == produto.id, EstoqueFilial.filial_id == 1)
        )
    ).scalar_one()
    assert estoque.estoque_atual == 5
    movs = (await db.execute(select(func.count()).select_from(MovimentacaoEstoque))).scalar()
    assert movs == 0


@pytest.mark.asyncio
async def test_misto_confirmado_e_rascunho_no_mesmo_lote(cliente_http, headers, db, produto, cliente):
    db.add(Cliente(nome="João", documento=DOC_JOAO))
    await db.commit()
    linhas = [
        (DOC_MARIA, "SKU-A", "3"),  # ok: 5 -> 2
        (DOC_JOAO, "SKU-A", "4"),  # sem estoque: restam 2
        (DOC_MARIA, "SKU-FANTASMA", "1"),  # erro de linha não trava o lote
    ]
    resp = await cliente_http.post(
        "/lote/pedidos/confirmar",
        headers=headers("vendedor"),
        files={"arquivo": ("pedidos.csv", _csv_pedidos(linhas=linhas), "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    rel = resp.json()
    assert rel["confirmados"] == 1
    assert rel["rascunhos"] == 1
    assert rel["rejeitadas"] == 1

    por_status = {p["status"]: p for p in rel["pedidos"]}
    assert "estoque insuficiente em SKU-A" in por_status["rascunho"]["motivo"]
    confirmado = por_status["confirmado"]
    assert confirmado["pedido_id"] is not None

    pedidos = (await db.execute(select(Pedido))).scalars().all()
    assert len(pedidos) == 2
    assert {p.status.value for p in pedidos} == {"confirmado", "rascunho"}
    estoque = (
        await db.execute(
            select(EstoqueFilial).where(EstoqueFilial.produto_id == produto.id, EstoqueFilial.filial_id == 1)
        )
    ).scalar_one()
    assert estoque.estoque_atual == 2  # só o confirmado baixou


@pytest.mark.asyncio
async def test_pedidos_acima_do_limite_recusado(cliente_http, headers, db, produto, cliente):
    linhas = [(DOC_MARIA, "SKU-A", "1") for _ in range(1001)]
    resp = await cliente_http.post(
        "/lote/pedidos/confirmar",
        headers=headers("admin"),
        files={"arquivo": ("pedidos.csv", _csv_pedidos(linhas=linhas), "text/csv")},
    )
    assert resp.status_code == 400, resp.text
    assert "1000" in resp.json()["detail"]
    total = (await db.execute(select(func.count()).select_from(Pedido))).scalar()
    assert total == 0


@pytest.mark.asyncio
async def test_estoquista_sem_permissao_pedidos(cliente_http, headers, produto):
    # RF-15: lote de pedidos exige admin ou vendedor — estoquista leva 403
    csv_pedidos = _csv_pedidos(linhas=[(DOC_MARIA, "SKU-A", "1")])
    resp = await cliente_http.post(
        "/lote/pedidos/preview",
        headers=headers("estoquista"),
        files={"arquivo": ("pedidos.csv", csv_pedidos, "text/csv")},
    )
    assert resp.status_code == 403
    resp = await cliente_http.post(
        "/lote/pedidos/confirmar",
        headers=headers("estoquista"),
        files={"arquivo": ("pedidos.csv", csv_pedidos, "text/csv")},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_auditoria_lote_pedidos_com_contadores(cliente_http, headers, db, produto, cliente):
    db.add(Cliente(nome="João", documento=DOC_JOAO))
    await db.commit()
    linhas = [
        (DOC_MARIA, "SKU-A", "2"),
        (DOC_JOAO, "SKU-A", "9"),  # sem estoque -> rascunho
        ("DOC-FANTASMA", "SKU-A", "1"),  # erro de linha
    ]
    resp = await cliente_http.post(
        "/lote/pedidos/confirmar",
        headers=headers("admin"),
        files={"arquivo": ("pedidos.csv", _csv_pedidos(linhas=linhas), "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    evento = (
        await db.execute(
            select(AuditoriaEvento)
            .where(AuditoriaEvento.acao == "lote.importar_pedidos")
            .order_by(AuditoriaEvento.id.desc())
        )
    ).scalars().first()
    assert evento is not None
    assert "processadas=3" in evento.detalhe
    assert "confirmados=1" in evento.detalhe
    assert "rascunhos=1" in evento.detalhe
    assert "rejeitadas=1" in evento.detalhe


@pytest.mark.asyncio
async def test_pedidos_aceita_separador_e_latin1(cliente_http, headers, db, produto, cliente):
    csv_latin1 = f"cliente_documento;sku;quantidade\n{DOC_MARIA};SKU-A;2;pedido urgente\n".encode("latin-1")
    resp = await cliente_http.post(
        "/lote/pedidos/confirmar",
        headers=headers("vendedor"),
        files={"arquivo": ("pedidos.csv", csv_latin1, "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["confirmados"] == 1
