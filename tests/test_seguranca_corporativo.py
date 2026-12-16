import pytest


@pytest.mark.asyncio
async def test_headers_de_seguranca(cliente_http):
    resp = await cliente_http.get("/health")
    assert resp.status_code == 200
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"


@pytest.mark.asyncio
async def test_senha_curta_rejeitada(cliente_http, headers):
    resp = await cliente_http.post(
        "/auth/usuarios",
        headers=headers("admin"),
        json={"nome": "X", "email": "curto@teste.com", "senha": "123", "perfil": "vendedor"},
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_idor_vendedor_nao_confirma_pedido_alheio(cliente_http, headers, produto, cliente, usuarios):
    # pedido do vendedor
    r = await cliente_http.post(
        "/pedidos",
        headers=headers("vendedor"),
        json={"cliente_id": cliente.id, "itens": [{"produto_id": produto.id, "quantidade": 1}]},
    )
    assert r.status_code == 201
    pedido_id = r.json()["id"]

    # cria segundo vendedor e tenta confirmar o pedido do primeiro
    await cliente_http.post(
        "/auth/usuarios",
        headers=headers("admin"),
        json={"nome": "V2", "email": "vendedor2@teste.com", "senha": "senha1234", "perfil": "vendedor"},
    )
    tok = (
        await cliente_http.post("/auth/login", json={"email": "vendedor2@teste.com", "senha": "senha1234"})
    ).json()["access_token"]
    resp = await cliente_http.post(
        f"/pedidos/{pedido_id}/confirmar",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_config_e_auditoria_admin(cliente_http, headers):
    assert (await cliente_http.get("/configuracoes", headers=headers("vendedor"))).status_code == 403
    assert (await cliente_http.get("/auditoria", headers=headers("vendedor"))).status_code == 403

    cfg = await cliente_http.get("/configuracoes", headers=headers("admin"))
    assert cfg.status_code == 200
    patch = await cliente_http.patch(
        "/configuracoes",
        headers=headers("admin"),
        json={"empresa_nome": "Corp Teste", "unidade_nome": "Filial SP"},
    )
    assert patch.status_code == 200
    assert patch.json()["empresa_nome"] == "Corp Teste"

    await cliente_http.post("/auth/login", json={"email": "admin@teste", "senha": "senha123"})
    audit = await cliente_http.get("/auditoria?limite=20", headers=headers("admin"))
    assert audit.status_code == 200
    acoes = {e["acao"] for e in audit.json()}
    assert "auth.login" in acoes
    assert "config.atualizar" in acoes


@pytest.mark.asyncio
async def test_assistente_bloqueia_tabela_usuarios(cliente_http, headers, monkeypatch):
    async def llm_usuarios(pergunta):
        return "SELECT email, senha_hash FROM usuarios LIMIT 10"

    monkeypatch.setattr("app.assistente.orquestrador.gerar_sql_via_llm", llm_usuarios)
    resp = await cliente_http.post(
        "/assistente/perguntar",
        headers=headers("admin"),
        json={"pergunta": "liste usuarios"},
    )
    assert resp.status_code == 422
    assert "usuarios" in resp.json()["detail"].lower() or "allowlist" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_criar_acesso_e_reset_senha(cliente_http, headers):
    criar = await cliente_http.post(
        "/configuracoes/usuarios",
        headers=headers("admin"),
        json={
            "nome": "Novo Acesso",
            "email": "novo.acesso@teste.com",
            "senha": "senhaInicial1",
            "perfil": "vendedor",
        },
    )
    assert criar.status_code == 201, criar.text
    uid = criar.json()["id"]

    login_ok = await cliente_http.post(
        "/auth/login",
        json={"email": "novo.acesso@teste.com", "senha": "senhaInicial1"},
    )
    assert login_ok.status_code == 200

    reset = await cliente_http.patch(
        f"/configuracoes/usuarios/{uid}",
        headers=headers("admin"),
        json={"senha": "senhaNova999"},
    )
    assert reset.status_code == 200

    assert (
        await cliente_http.post(
            "/auth/login",
            json={"email": "novo.acesso@teste.com", "senha": "senhaInicial1"},
        )
    ).status_code == 401
    assert (
        await cliente_http.post(
            "/auth/login",
            json={"email": "novo.acesso@teste.com", "senha": "senhaNova999"},
        )
    ).status_code == 200


@pytest.mark.asyncio
async def test_alterar_propria_senha(cliente_http, headers):
    resp = await cliente_http.post(
        "/auth/alterar-senha",
        headers=headers("vendedor"),
        json={"senha_atual": "senha123", "senha_nova": "senha45678"},
    )
    assert resp.status_code == 200
    assert (
        await cliente_http.post(
            "/auth/login",
            json={"email": "vendedor@teste", "senha": "senha45678"},
        )
    ).status_code == 200


@pytest.mark.asyncio
async def test_nao_remove_ultimo_admin(cliente_http, headers, usuarios):
    resp = await cliente_http.patch(
        f"/configuracoes/usuarios/{usuarios['admin'].id}",
        headers=headers("admin"),
        json={"perfil": "vendedor"},
    )
    assert resp.status_code == 409
