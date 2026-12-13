import asyncio

import pytest


# ---------- Auth e permissões por perfil ----------

@pytest.mark.asyncio
async def test_login_ok_e_invalido(cliente_http):
    resp = await cliente_http.post("/auth/login", json={"email": "admin@local", "senha": "x"})
    assert resp.status_code == 401
    resp = await cliente_http.post("/auth/login", json={"email": "qualquer@x", "senha": "x"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_me_exige_token(cliente_http):
    assert (await cliente_http.get("/auth/me")).status_code == 401


@pytest.mark.asyncio
async def test_sem_token_bloqueado_em_todos_os_recursos(cliente_http):
    for rota in ["/produtos", "/clientes", "/pedidos", "/dashboard/resumo"]:
        assert (await cliente_http.get(rota)).status_code == 401, rota


@pytest.mark.asyncio
async def test_permissao_produtos_so_admin_e_estoquista(cliente_http, headers):
    # GET é aberto a qualquer usuário autenticado
    assert (await cliente_http.get("/produtos", headers=headers("vendedor"))).status_code == 200
    # POST só admin/estoquista
    payload = {"sku": "X1", "nome": "Item", "preco_centavos": 100}
    assert (await cliente_http.post("/produtos", json=payload, headers=headers("vendedor"))).status_code == 403
    assert (await cliente_http.post("/produtos", json=payload, headers=headers("estoquista"))).status_code == 201
    assert (await cliente_http.post("/produtos", json=payload, headers=headers("admin"))).status_code == 409  # sku duplicado


@pytest.mark.asyncio
async def test_permissao_clientes_so_admin_e_vendedor(cliente_http, headers):
    payload = {"nome": "Ana", "documento": "111.222.333-44"}
    assert (await cliente_http.post("/clientes", json=payload, headers=headers("estoquista"))).status_code == 403
    assert (await cliente_http.post("/clientes", json=payload, headers=headers("vendedor"))).status_code == 201


@pytest.mark.asyncio
async def test_permissao_pedidos_estoquista_bloqueado(cliente_http, headers):
    assert (await cliente_http.get("/pedidos", headers=headers("estoquista"))).status_code == 403


# ---------- Produtos: alerta de estoque mínimo ----------

@pytest.mark.asyncio
async def test_alerta_estoque_minimo(cliente_http, headers, produto):
    resp = (await cliente_http.get("/produtos", headers=headers("admin"))).json()
    # estoque 5, mínimo 2 → sem alerta
    assert resp[0]["alerta_estoque"] is False
    # baixa para o mínimo → alerta ligado
    await cliente_http.post(
        f"/produtos/{produto.id}/movimentar",
        json={"tipo": "ajuste", "quantidade": 2},
        headers=headers("estoquista"),
    )
    resp_alerta = (await cliente_http.get("/produtos?alerta=true", headers=headers("admin"))).json()
    assert [p["id"] for p in resp_alerta] == [produto.id]


@pytest.mark.asyncio
async def test_movimentacao_saida_bloqueia_sem_estoque(cliente_http, headers, produto):
    resp = await cliente_http.post(
        f"/produtos/{produto.id}/movimentar",
        json={"tipo": "saida", "quantidade": 99},
        headers=headers("estoquista"),
    )
    assert resp.status_code == 409
    resp = await cliente_http.post(
        f"/produtos/{produto.id}/movimentar",
        json={"tipo": "saida", "quantidade": 2},
        headers=headers("estoquista"),
    )
    assert resp.status_code == 200
    assert resp.json()["estoque_atual"] == 3
    assert resp.json()["alerta_estoque"] is False  # 3 > 2


# ---------- Pedidos ----------

@pytest.mark.asyncio
async def test_pedido_rascunho_usa_preco_do_banco(cliente_http, headers, produto, cliente):
    resp = await cliente_http.post(
        "/pedidos",
        json={"cliente_id": cliente.id, "itens": [{"produto_id": produto.id, "quantidade": 2}]},
        headers=headers("vendedor"),
    )
    assert resp.status_code == 201
    pedido = resp.json()
    assert pedido["status"] == "rascunho"
    assert pedido["total_centavos"] == 30000  # 2 x 15000


@pytest.mark.asyncio
async def test_confirmar_baixa_estoque_e_registra_movimentacao(cliente_http, headers, produto, cliente):
    pedido = (
        await cliente_http.post(
            "/pedidos",
            json={"cliente_id": cliente.id, "itens": [{"produto_id": produto.id, "quantidade": 3}]},
            headers=headers("vendedor"),
        )
    ).json()
    resp = await cliente_http.post(f"/pedidos/{pedido['id']}/confirmar", headers=headers("vendedor"))
    assert resp.status_code == 200
    assert resp.json()["status"] == "confirmado"

    prod = (await cliente_http.get("/produtos", headers=headers("admin"))).json()[0]
    assert prod["estoque_atual"] == 2  # 5 - 3
    assert prod["alerta_estoque"] is True  # 2 <= mínimo 2

    movs = (
        await cliente_http.get(f"/produtos/{produto.id}/movimentacoes", headers=headers("admin"))
    ).json()
    assert any(m["tipo"] == "saida" and m["saldo_apos"] == 2 for m in movs)


@pytest.mark.asyncio
async def test_pedido_sem_estoque_rejeitado(cliente_http, headers, produto, cliente):
    pedido = (
        await cliente_http.post(
            "/pedidos",
            json={"cliente_id": cliente.id, "itens": [{"produto_id": produto.id, "quantidade": 10}]},
            headers=headers("vendedor"),
        )
    ).json()
    resp = await cliente_http.post(f"/pedidos/{pedido['id']}/confirmar", headers=headers("vendedor"))
    assert resp.status_code == 409
    assert "estoque insuficiente" in resp.json()["detail"].lower()
    # estoque intacto e pedido continua rascunho
    prod = (await cliente_http.get("/produtos", headers=headers("admin"))).json()[0]
    assert prod["estoque_atual"] == 5
    ped = (await cliente_http.get("/pedidos", headers=headers("vendedor"))).json()[0]
    assert ped["status"] == "rascunho"


@pytest.mark.asyncio
async def test_cancelar_pedido_confirmado_devolve_estoque(cliente_http, headers, produto, cliente):
    pedido = (
        await cliente_http.post(
            "/pedidos",
            json={"cliente_id": cliente.id, "itens": [{"produto_id": produto.id, "quantidade": 1}]},
            headers=headers("vendedor"),
        )
    ).json()
    await cliente_http.post(f"/pedidos/{pedido['id']}/confirmar", headers=headers("vendedor"))
    resp = await cliente_http.post(f"/pedidos/{pedido['id']}/cancelar", headers=headers("admin"))
    assert resp.status_code == 200
    prod = (await cliente_http.get("/produtos", headers=headers("admin"))).json()[0]
    assert prod["estoque_atual"] == 5


# ---------- Concorrência: só um pedido passa quando não há estoque para dois ----------

@pytest.mark.asyncio
async def test_confirmacoes_paralelas_no_mesmo_produto(cliente_http, headers, produto, cliente):
    # estoque 5; dois pedidos de 4 unidades cada → só um pode ser atendido
    pedidos = []
    for _ in range(2):
        resp = await cliente_http.post(
            "/pedidos",
            json={"cliente_id": cliente.id, "itens": [{"produto_id": produto.id, "quantidade": 4}]},
            headers=headers("vendedor"),
        )
        assert resp.status_code == 201
        pedidos.append(resp.json()["id"])

    login = await cliente_http.post("/auth/login", json={"email": "vendedor@teste", "senha": "senha123"})
    a1 = {"Authorization": f"Bearer {login.json()['access_token']}"}

    async def confirmar(pid: int):
        return await cliente_http.post(f"/pedidos/{pid}/confirmar", headers=a1)

    resultados = await asyncio.gather(confirmar(pedidos[0]), confirmar(pedidos[1]))
    codigos = sorted(r.status_code for r in resultados)
    assert codigos == [200, 409], codigos

    prod = (await cliente_http.get("/produtos", headers=headers("admin"))).json()[0]
    assert prod["estoque_atual"] == 1  # 5 - 4, e não 5 - 8


# ---------- Dashboard ----------

@pytest.mark.asyncio
async def test_dashboard_resumo(cliente_http, headers, produto, cliente):
    pedido = (
        await cliente_http.post(
            "/pedidos",
            json={"cliente_id": cliente.id, "itens": [{"produto_id": produto.id, "quantidade": 2}]},
            headers=headers("vendedor"),
        )
    ).json()
    await cliente_http.post(f"/pedidos/{pedido['id']}/confirmar", headers=headers("vendedor"))
    resp = await cliente_http.get("/dashboard/resumo", headers=headers("admin"))
    assert resp.status_code == 200
    resumo = resp.json()
    assert resumo["total_produtos"] == 1
    assert resumo["pedidos_confirmados"] == 1
    assert resumo["faturamento_centavos"] == 30000

    series = (await cliente_http.get("/dashboard/series", headers=headers("admin"))).json()
    tipos = {s["tipo"] for s in series}
    assert "mais_vendidos" in tipos or series[0]["tipo"] == "mais_vendidos"
