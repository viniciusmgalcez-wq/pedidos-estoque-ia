import pytest


@pytest.mark.asyncio
async def test_estoque_isolado_por_filial(cliente_http, headers, produto, cliente):
    # Cria filial nova (saldo zero) e confirma que matriz continua com 5
    nova = await cliente_http.post(
        "/filiais",
        headers=headers("admin"),
        json={"codigo": "CTLG", "nome": "Filial Catálogo", "cidade": "Curitiba", "uf": "PR"},
    )
    assert nova.status_code == 201, nova.text
    filial_b = nova.json()["id"]

    estoque_matriz = (await cliente_http.get("/produtos", headers=headers("admin"))).json()[0]
    assert estoque_matriz["estoque_atual"] == 5

    estoque_b = (
        await cliente_http.get(
            "/produtos",
            headers={**headers("admin"), "X-Filial-Id": str(filial_b)},
        )
    ).json()[0]
    assert estoque_b["estoque_atual"] == 0

    # Entrada só na filial B
    mov = await cliente_http.post(
        f"/produtos/{produto.id}/movimentar",
        headers={**headers("estoquista"), "X-Filial-Id": str(filial_b)},
        json={"tipo": "entrada", "quantidade": 8},
    )
    assert mov.status_code == 200
    assert mov.json()["estoque_atual"] == 8

    # Matriz intacta
    matriz = (await cliente_http.get("/produtos", headers=headers("admin"))).json()[0]
    assert matriz["estoque_atual"] == 5

    # Pedido na filial B baixa só o estoque B
    pedido = await cliente_http.post(
        "/pedidos",
        headers={**headers("vendedor"), "X-Filial-Id": str(filial_b)},
        json={
            "cliente_id": cliente.id,
            "filial_id": filial_b,
            "itens": [{"produto_id": produto.id, "quantidade": 3}],
        },
    )
    assert pedido.status_code == 201
    conf = await cliente_http.post(
        f"/pedidos/{pedido.json()['id']}/confirmar",
        headers=headers("vendedor"),
    )
    assert conf.status_code == 200, conf.text

    b_apos = (
        await cliente_http.get(
            "/produtos",
            headers={**headers("admin"), "X-Filial-Id": str(filial_b)},
        )
    ).json()[0]
    assert b_apos["estoque_atual"] == 5  # 8 - 3

    matriz_apos = (await cliente_http.get("/produtos", headers=headers("admin"))).json()[0]
    assert matriz_apos["estoque_atual"] == 5


@pytest.mark.asyncio
async def test_pedido_nao_usa_estoque_de_outra_filial(cliente_http, headers, produto, cliente):
    nova = await cliente_http.post(
        "/filiais",
        headers=headers("admin"),
        json={"codigo": "ZERO", "nome": "Sem Estoque", "uf": "RJ"},
    )
    filial_b = nova.json()["id"]

    pedido = await cliente_http.post(
        "/pedidos",
        headers=headers("vendedor"),
        json={
            "cliente_id": cliente.id,
            "filial_id": filial_b,
            "itens": [{"produto_id": produto.id, "quantidade": 1}],
        },
    )
    assert pedido.status_code == 201
    conf = await cliente_http.post(
        f"/pedidos/{pedido.json()['id']}/confirmar",
        headers=headers("vendedor"),
    )
    assert conf.status_code == 409
    assert "estoque insuficiente" in conf.json()["detail"].lower()

    # estoque da matriz permanece 5
    matriz = (await cliente_http.get("/produtos", headers=headers("admin"))).json()[0]
    assert matriz["estoque_atual"] == 5
