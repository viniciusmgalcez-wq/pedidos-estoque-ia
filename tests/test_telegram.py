import pytest
import pytest_asyncio
from sqlalchemy import select

from app.filiais_svc import garantir_matriz
from app.mensageria import telegram
from app.models import AuditoriaEvento, ConfiguracaoEmpresa, Filial, Perfil, Usuario, VinculoTelegram


def test_formatar_alerta_escapa_html():
    texto = telegram.formatar_alerta_estoque(
        empresa="A & B",
        unidade="Matriz <1>",
        sku="SKU<script>",
        nome="Cabo > USB",
        estoque_atual=0,
        estoque_minimo=2,
        origem="teste",
    )
    assert "&amp;" in texto
    assert "&lt;" in texto
    assert "&gt;" in texto
    assert "<script>" not in texto


@pytest.mark.asyncio
async def test_status_telegram_admin(cliente_http, headers, monkeypatch):
    monkeypatch.setattr("app.mensageria.telegram.telegram_configurado", lambda: True)
    monkeypatch.setattr(
        "app.routers.mensageria.get_settings",
        lambda: type("S", (), {"telegram_chat_id": "123456789", "telegram_bot_token": "x"})(),
    )
    resp = await cliente_http.get("/mensageria/telegram/status", headers=headers("admin"))
    assert resp.status_code == 200
    assert resp.json()["configurado"] is True
    assert "…" in resp.json()["chat_id_mascarado"]

    assert (await cliente_http.get("/mensageria/telegram/status", headers=headers("vendedor"))).status_code == 403


# ---------------------------------------------------------------- T-05: helpers


@pytest_asyncio.fixture
async def filial_secundaria(db):
    f = Filial(codigo="FIL2", nome="Filial Secundária", cidade="", uf="", ativa=True)
    db.add(f)
    await db.commit()
    await db.refresh(f)
    return f


async def criar_usuario_com_vinculo(db, filial_id, perfil: Perfil, email: str, chat_id: str) -> Usuario:
    u = Usuario(
        nome=email.split("@")[0],
        email=email,
        senha_hash="x",
        perfil=perfil,
        filial_id=filial_id,
        ativo=True,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    db.add(VinculoTelegram(usuario_id=u.id, chat_id=chat_id, ativo=True))
    await db.commit()
    await db.refresh(u)
    return u


@pytest.mark.asyncio
async def test_enviar_para_usuario_sem_vinculo_degrada(db, usuarios, monkeypatch):
    async def fake_enviar(texto, chat_id=None):  # pragma: no cover
        raise AssertionError("não deveria chamar Telegram sem vínculo")

    monkeypatch.setattr("app.mensageria.telegram.enviar_mensagem", fake_enviar)
    ok, motivo = await telegram.enviar_para_usuario(db, usuarios["vendedor"].id, "oi")
    assert ok is False
    assert "vínculo" in motivo


@pytest.mark.asyncio
async def test_enviar_para_usuario_usa_chat_do_vinculo(db, usuarios, monkeypatch):
    usados = []

    async def fake_enviar(texto, chat_id=None):
        usados.append(chat_id)
        return {"ok": True}

    monkeypatch.setattr("app.mensageria.telegram.enviar_mensagem", fake_enviar)
    db.add(VinculoTelegram(usuario_id=usuarios["vendedor"].id, chat_id="555000", ativo=True))
    await db.commit()

    ok, motivo = await telegram.enviar_para_usuario(db, usuarios["vendedor"].id, "oi")
    assert ok is True
    assert usados == ["555000"]


@pytest.mark.asyncio
async def test_destinatarios_por_perfil_filtra_filial_ativo_e_vinculo(db, usuarios, filial_secundaria):
    matriz = await garantir_matriz(db)
    db.add(VinculoTelegram(usuario_id=usuarios["estoquista"].id, chat_id="710", ativo=True))
    db.add(VinculoTelegram(usuario_id=usuarios["admin"].id, chat_id="711", ativo=True))
    await criar_usuario_com_vinculo(db, matriz.id, Perfil.estoquista, "est2@teste", "701")
    # estoquista em outra filial — não pode aparecer
    await criar_usuario_com_vinculo(db, filial_secundaria.id, Perfil.estoquista, "est3@teste", "702")
    # vendedor (perfil fora do filtro)
    await criar_usuario_com_vinculo(db, matriz.id, Perfil.vendedor, "ven2@teste", "703")
    await db.commit()

    ids = await telegram.destinatarios_por_perfil(db, matriz.id, (Perfil.estoquista, Perfil.admin))
    nomes = set()
    for uid in ids:
        nomes.add((await db.get(Usuario, uid)).email)
    assert nomes == {"estoquista@teste", "est2@teste", "admin@teste"}


# ------------------------------------------------------- RF-03: alerta de estoque


@pytest.mark.asyncio
async def test_alerta_estoque_dispara_na_transicao(cliente_http, headers, produto, usuarios, db, monkeypatch):
    matriz = await garantir_matriz(db)
    db.add(VinculoTelegram(usuario_id=usuarios["estoquista"].id, chat_id="111111", ativo=True))
    await db.commit()
    del matriz

    enviados = []

    async def fake_enviar(texto, chat_id=None):
        enviados.append(chat_id)
        return {"ok": True}

    monkeypatch.setattr("app.mensageria.telegram.telegram_configurado", lambda: True)
    monkeypatch.setattr("app.mensageria.telegram.enviar_mensagem", fake_enviar)

    # estoque 5, mínimo 2 — ajuste para 2 dispara alerta
    resp = await cliente_http.post(
        f"/produtos/{produto.id}/movimentar",
        headers=headers("estoquista"),
        json={"tipo": "ajuste", "quantidade": 2},
    )
    assert resp.status_code == 200
    assert len(enviados) == 1

    # segundo ajuste ainda em alerta — não reenvia
    resp2 = await cliente_http.post(
        f"/produtos/{produto.id}/movimentar",
        headers=headers("estoquista"),
        json={"tipo": "ajuste", "quantidade": 1},
    )
    assert resp2.status_code == 200
    assert len(enviados) == 1


@pytest.mark.asyncio
async def test_rf03_alerta_estoque_somente_filial_do_estoque(
    db, cliente_http, headers, produto, usuarios, filial_secundaria, monkeypatch
):
    """Movimentação ok→baixo envia a estoquista/admin da MESMA filial; nunca a
    usuário de outra filial nem a vendedor."""
    matriz = await garantir_matriz(db)
    await criar_usuario_com_vinculo(db, matriz.id, Perfil.vendedor, "ven3@teste", "333333")
    await criar_usuario_com_vinculo(db, filial_secundaria.id, Perfil.estoquista, "est4@teste", "444444")
    db.add(VinculoTelegram(usuario_id=usuarios["estoquista"].id, chat_id="111111", ativo=True))
    db.add(VinculoTelegram(usuario_id=usuarios["admin"].id, chat_id="222222", ativo=True))
    await db.commit()

    chats = []

    async def fake_enviar(texto, chat_id=None):
        chats.append(chat_id)
        return {"ok": True}

    monkeypatch.setattr("app.mensageria.telegram.telegram_configurado", lambda: True)
    monkeypatch.setattr("app.mensageria.telegram.enviar_mensagem", fake_enviar)

    resp = await cliente_http.post(
        f"/produtos/{produto.id}/movimentar",
        headers=headers("estoquista"),
        json={"tipo": "ajuste", "quantidade": 1},  # 5 → 1 ≤ mínimo 2
    )
    assert resp.status_code == 200
    assert set(chats) == {"111111", "222222"}


@pytest.mark.asyncio
async def test_rf03_sem_ninguem_com_vinculo_nao_envia(cliente_http, headers, produto, monkeypatch):
    enviados = []

    async def fake_enviar(texto, chat_id=None):
        enviados.append(chat_id)
        return {"ok": True}

    monkeypatch.setattr("app.mensageria.telegram.telegram_configurado", lambda: True)
    monkeypatch.setattr("app.mensageria.telegram.enviar_mensagem", fake_enviar)

    resp = await cliente_http.post(
        f"/produtos/{produto.id}/movimentar",
        headers=headers("estoquista"),
        json={"tipo": "ajuste", "quantidade": 2},
    )
    assert resp.status_code == 200
    assert enviados == []


@pytest.mark.asyncio
async def test_rf03_falha_envio_nao_quebra_fluxo_e_audita(
    db, cliente_http, headers, produto, usuarios, monkeypatch
):
    """Falha de envio para um usuário não impede os demais nem quebra o fluxo."""
    db.add(VinculoTelegram(usuario_id=usuarios["estoquista"].id, chat_id="111111", ativo=True))
    db.add(VinculoTelegram(usuario_id=usuarios["admin"].id, chat_id="222222", ativo=True))
    await db.commit()

    async def fake_enviar(texto, chat_id=None):
        if chat_id == "222222":
            raise telegram.TelegramErro("Telegram HTTP 400: chat not found")
        return {"ok": True}

    monkeypatch.setattr("app.mensageria.telegram.telegram_configurado", lambda: True)
    monkeypatch.setattr("app.mensageria.telegram.enviar_mensagem", fake_enviar)

    resp = await cliente_http.post(
        f"/produtos/{produto.id}/movimentar",
        headers=headers("estoquista"),
        json={"tipo": "ajuste", "quantidade": 2},
    )
    assert resp.status_code == 200  # fluxo não quebra

    eventos = (
        (await db.execute(select(AuditoriaEvento).where(AuditoriaEvento.acao == "telegram.alerta_falha")))
        .scalars()
        .all()
    )
    assert len(eventos) == 1
    assert eventos[0].sucesso is False
    assert "22…22" in eventos[0].detalhe  # chat mascarado, nunca por inteiro
    assert "222222" not in eventos[0].detalhe


# ------------------------------------------------------- RF-04: alerta de pedido


@pytest.mark.asyncio
async def test_rf04_alerta_pedido_criador_e_admins_da_filial(
    db, cliente_http, headers, produto, cliente, usuarios, filial_secundaria, monkeypatch
):
    """Confirmação de pedido envia ao vendedor criador + admins da filial do pedido."""
    cfg = await db.get(ConfiguracaoEmpresa, 1)
    if cfg is None:
        cfg = ConfiguracaoEmpresa(id=1)
        db.add(cfg)
    cfg.telegram_alertas_pedidos = True
    await db.commit()

    matriz = await garantir_matriz(db)
    await criar_usuario_com_vinculo(db, matriz.id, Perfil.vendedor, "ven4@teste", "103")
    await criar_usuario_com_vinculo(db, filial_secundaria.id, Perfil.admin, "admin2@teste", "104")
    db.add(VinculoTelegram(usuario_id=usuarios["vendedor"].id, chat_id="101", ativo=True))
    db.add(VinculoTelegram(usuario_id=usuarios["admin"].id, chat_id="102", ativo=True))
    await db.commit()

    chats = []

    async def fake_enviar(texto, chat_id=None):
        chats.append(chat_id)
        return {"ok": True}

    monkeypatch.setattr("app.mensageria.telegram.telegram_configurado", lambda: True)
    monkeypatch.setattr("app.mensageria.telegram.enviar_mensagem", fake_enviar)

    resp = await cliente_http.post(
        "/pedidos",
        headers=headers("vendedor"),
        json={"cliente_id": cliente.id, "itens": [{"produto_id": produto.id, "quantidade": 1}]},
    )
    assert resp.status_code == 201, resp.text
    pedido_id = resp.json()["id"]

    resp2 = await cliente_http.post(f"/pedidos/{pedido_id}/confirmar", headers=headers("vendedor"))
    assert resp2.status_code == 200, resp2.text

    # criador (101) + admin da filial do pedido (102); não: outro vendedor (103),
    # admin de outra filial (104)
    assert set(chats) == {"101", "102"}


@pytest.mark.asyncio
async def test_rf04_falha_envio_pedido_nao_quebra_fluxo_e_audita(
    db, cliente_http, headers, produto, cliente, usuarios, monkeypatch
):
    cfg = await db.get(ConfiguracaoEmpresa, 1)
    if cfg is None:
        cfg = ConfiguracaoEmpresa(id=1)
        db.add(cfg)
    cfg.telegram_alertas_pedidos = True
    await db.commit()

    db.add(VinculoTelegram(usuario_id=usuarios["vendedor"].id, chat_id="101", ativo=True))
    db.add(VinculoTelegram(usuario_id=usuarios["admin"].id, chat_id="102", ativo=True))
    await db.commit()

    async def fake_enviar(texto, chat_id=None):
        raise telegram.TelegramErro("Telegram HTTP 400: chat not found")

    monkeypatch.setattr("app.mensageria.telegram.telegram_configurado", lambda: True)
    monkeypatch.setattr("app.mensageria.telegram.enviar_mensagem", fake_enviar)

    resp = await cliente_http.post(
        "/pedidos",
        headers=headers("vendedor"),
        json={"cliente_id": cliente.id, "itens": [{"produto_id": produto.id, "quantidade": 1}]},
    )
    pedido_id = resp.json()["id"]
    resp2 = await cliente_http.post(f"/pedidos/{pedido_id}/confirmar", headers=headers("vendedor"))
    assert resp2.status_code == 200  # fluxo não quebra

    eventos = (
        (await db.execute(select(AuditoriaEvento).where(AuditoriaEvento.acao == "telegram.pedido_falha")))
        .scalars()
        .all()
    )
    assert len(eventos) >= 1
    assert all(ev.sucesso is False for ev in eventos)
    assert all("101" not in ev.detalhe and "102" not in ev.detalhe for ev in eventos)  # mascarado


@pytest.mark.asyncio
async def test_teste_telegram_endpoint(cliente_http, headers, usuarios, db, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "telegram_chat_id", "")  # sem fallback global

    async def fake_enviar(texto, chat_id=None):
        return {"ok": True}

    monkeypatch.setattr("app.mensageria.telegram.telegram_configurado", lambda: True)
    monkeypatch.setattr("app.mensageria.telegram.enviar_mensagem", fake_enviar)
    # Sem vínculo nem chat global: recusa orientativa (não há destino possível).
    resp = await cliente_http.post("/mensageria/telegram/teste", headers=headers("admin"))
    assert resp.status_code == 422

    # Com vínculo ativo do admin, envia ao chat do vínculo.
    db.add(VinculoTelegram(usuario_id=usuarios["admin"].id, chat_id="888777", ativo=True))
    await db.commit()
    resp2 = await cliente_http.post("/mensageria/telegram/teste", headers=headers("admin"))
    assert resp2.status_code == 200
    assert resp2.json()["ok"] is True


# ------------------------------------- T-R01: gate pós-migração do chat legado


@pytest.mark.asyncio
async def test_telegram_configurado_basta_o_token(monkeypatch):
    """T-R01: envio é por vínculo — telegram_configurado() não pode exigir o chat global."""
    from app.config import get_settings

    cfg = get_settings()
    monkeypatch.setattr(cfg, "telegram_bot_token", "token-valido")
    monkeypatch.setattr(cfg, "telegram_chat_id", "")  # limpo pela migração do chat legado
    assert telegram.telegram_configurado() is True

    monkeypatch.setattr(cfg, "telegram_bot_token", "")
    assert telegram.telegram_configurado() is False


@pytest.mark.asyncio
async def test_alerta_estoque_envia_apos_migracao_chat_legado(
    cliente_http, headers, produto, usuarios, db, monkeypatch
):
    """T-R01 (criterio): token + vinculo ativo e TELEGRAM_CHAT_ID removido →
    talvez_alertar_estoque envia de verdade (sem monkeypatch do gate)."""
    from app.config import get_settings

    cfg = get_settings()
    monkeypatch.setattr(cfg, "telegram_bot_token", "token-valido")
    monkeypatch.setattr(cfg, "telegram_chat_id", "")  # limpo pela migração do chat legado

    matriz = await garantir_matriz(db)
    db.add(VinculoTelegram(usuario_id=usuarios["estoquista"].id, chat_id="222333", ativo=True))
    await db.commit()
    del matriz

    enviados = []

    async def fake_enviar(texto, chat_id=None):
        enviados.append(chat_id)
        return {"ok": True}

    monkeypatch.setattr("app.mensageria.telegram.enviar_mensagem", fake_enviar)

    # estoque 5 → ajuste para 2 (mínimo) dispara alerta
    resp = await cliente_http.post(
        f"/produtos/{produto.id}/movimentar",
        headers=headers("estoquista"),
        json={"tipo": "ajuste", "quantidade": 2},
    )
    assert resp.status_code == 200
    assert enviados == ["222333"]


@pytest.mark.asyncio
async def test_teste_telegram_endpoint_usa_vinculo_sem_chat_global(
    cliente_http, headers, usuarios, db, monkeypatch
):
    """T-R01: com chat global vazio, o teste de envio vai ao chat do vínculo do admin."""
    from app.config import get_settings

    cfg = get_settings()
    monkeypatch.setattr(cfg, "telegram_bot_token", "token-valido")
    monkeypatch.setattr(cfg, "telegram_chat_id", "")

    db.add(VinculoTelegram(usuario_id=usuarios["admin"].id, chat_id="999888", ativo=True))
    await db.commit()

    usados = []

    async def fake_enviar(texto, chat_id=None):
        usados.append(chat_id)
        return {"ok": True}

    monkeypatch.setattr("app.mensageria.telegram.enviar_mensagem", fake_enviar)

    resp = await cliente_http.post("/mensageria/telegram/teste", headers=headers("admin"))
    assert resp.status_code == 200
    assert resp.json()["ok"] is True
    assert usados == ["999888"]


@pytest.mark.asyncio
async def test_status_telegram_sem_chat_global_mostra_vinculo(
    cliente_http, headers, usuarios, db, monkeypatch
):
    """T-R01: com chat global vazio, o status continua 'configurado' e mostra o chat
    (mascarado) do vínculo ativo do admin — telas não podem mostrar 'Configure o .env'."""
    from app.config import get_settings

    cfg = get_settings()
    monkeypatch.setattr(cfg, "telegram_bot_token", "token-valido")
    monkeypatch.setattr(cfg, "telegram_chat_id", "")

    db.add(VinculoTelegram(usuario_id=usuarios["admin"].id, chat_id="999888", ativo=True))
    await db.commit()

    resp = await cliente_http.get("/mensageria/telegram/status", headers=headers("admin"))
    assert resp.status_code == 200
    corpo = resp.json()
    assert corpo["configurado"] is True
    assert corpo["chat_id_mascarado"] == "99…88"
