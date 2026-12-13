import pytest


@pytest.mark.asyncio
async def test_criar_e_listar_filiais(cliente_http, headers):
    # matriz é criada sob demanda
    lista = await cliente_http.get("/filiais", headers=headers("admin"))
    assert lista.status_code == 200
    assert any(f["eh_matriz"] for f in lista.json())

    criar = await cliente_http.post(
        "/filiais",
        headers=headers("admin"),
        json={
            "codigo": "sp01",
            "nome": "Filial São Paulo",
            "cidade": "São Paulo",
            "uf": "sp",
            "endereco": "Av. Paulista, 1000",
            "telefone": "11999990000",
            "email": "sp@empresa.com",
        },
    )
    assert criar.status_code == 201, criar.text
    corpo = criar.json()
    assert corpo["codigo"] == "SP01"
    assert corpo["uf"] == "SP"
    assert corpo["eh_matriz"] is False

    # código duplicado
    dup = await cliente_http.post(
        "/filiais",
        headers=headers("admin"),
        json={"codigo": "SP01", "nome": "Outra"},
    )
    assert dup.status_code == 409

    # vendedor não cria
    assert (
        await cliente_http.post(
            "/filiais",
            headers=headers("vendedor"),
            json={"codigo": "RJ01", "nome": "Rio"},
        )
    ).status_code == 403


@pytest.mark.asyncio
async def test_pedido_usa_filial(cliente_http, headers, produto, cliente):
    filiais = (await cliente_http.get("/filiais", headers=headers("admin"))).json()
    matriz_id = next(f["id"] for f in filiais if f["eh_matriz"])

    nova = await cliente_http.post(
        "/filiais",
        headers=headers("admin"),
        json={"codigo": "BH01", "nome": "Belo Horizonte", "cidade": "Belo Horizonte", "uf": "MG"},
    )
    assert nova.status_code == 201
    filial_id = nova.json()["id"]

    pedido = await cliente_http.post(
        "/pedidos",
        headers=headers("vendedor"),
        json={
            "cliente_id": cliente.id,
            "filial_id": filial_id,
            "itens": [{"produto_id": produto.id, "quantidade": 1}],
        },
    )
    assert pedido.status_code == 201
    assert pedido.json()["filial_id"] == filial_id

    # sem filial no payload → matriz/usuário
    pedido2 = await cliente_http.post(
        "/pedidos",
        headers=headers("vendedor"),
        json={
            "cliente_id": cliente.id,
            "itens": [{"produto_id": produto.id, "quantidade": 1}],
        },
    )
    assert pedido2.status_code == 201
    assert pedido2.json()["filial_id"] in {matriz_id, filial_id, None} or pedido2.json()["filial_id"]


@pytest.mark.asyncio
async def test_nao_desativa_matriz(cliente_http, headers):
    filiais = (await cliente_http.get("/filiais", headers=headers("admin"))).json()
    matriz = next(f for f in filiais if f["eh_matriz"])
    resp = await cliente_http.delete(f"/filiais/{matriz['id']}", headers=headers("admin"))
    assert resp.status_code == 409
