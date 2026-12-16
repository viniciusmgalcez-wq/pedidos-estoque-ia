"""RF-11 / RF-13 / RF-15 / RNF-04 — Importação em lote de entradas de estoque."""

import io
import time

import pytest
from sqlalchemy import func, select

from app.models import AuditoriaEvento, EstoqueFilial, MovimentacaoEstoque, Produto


def _csv(sep: str = ",", linhas: list[tuple[str, str, str]] | None = None) -> bytes:
    """Monta um CSV com cabeçalho e linhas (sku, quantidade, observacao)."""
    cab = sep.join(["sku", "quantidade", "observacao"])
    corpo = "\n".join(sep.join(l) for l in linhas or [])
    conteudo = f"{cab}\n{corpo}\n" if corpo else f"{cab}\n"
    return conteudo.encode("utf-8")


def _lote_50_com_3_invalidas(sep: str = ",") -> list[tuple[str, str, str]]:
    """50 linhas: 47 válidas alternando SKUs e 3 inválidas (linhas 11, 25, 40 do arquivo)."""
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
