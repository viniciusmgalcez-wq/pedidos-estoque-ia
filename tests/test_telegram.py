import pytest

from app.mensageria import telegram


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


@pytest.mark.asyncio
async def test_alerta_estoque_dispara_na_transicao(cliente_http, headers, produto, monkeypatch):
    enviados = []

    async def fake_enviar(texto, chat_id=None):
        enviados.append(texto)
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
    assert "Alerta de estoque" in enviados[0]

    # segundo ajuste ainda em alerta — não reenvia
    resp2 = await cliente_http.post(
        f"/produtos/{produto.id}/movimentar",
        headers=headers("estoquista"),
        json={"tipo": "ajuste", "quantidade": 1},
    )
    assert resp2.status_code == 200
    assert len(enviados) == 1


@pytest.mark.asyncio
async def test_teste_telegram_endpoint(cliente_http, headers, monkeypatch):
    async def fake_enviar(texto, chat_id=None):
        return {"ok": True}

    monkeypatch.setattr("app.mensageria.telegram.telegram_configurado", lambda: True)
    monkeypatch.setattr("app.mensageria.telegram.enviar_mensagem", fake_enviar)
    resp = await cliente_http.post("/mensageria/telegram/teste", headers=headers("admin"))
    assert resp.status_code == 200
    assert resp.json()["ok"] is True
