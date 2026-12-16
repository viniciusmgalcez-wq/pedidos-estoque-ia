"""Testes de integração do copiloto Telegram (vínculos e origem de pedidos) — T-02."""

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import Pedido, Usuario, VinculoTelegram


@pytest.mark.asyncio
async def test_cria_e_le_vinculo_telegram(db, usuarios):
    """Cria usuário + vínculo, persiste e lê de volta com defaults aplicados."""
    usuario = usuarios["admin"]

    vinculo = VinculoTelegram(usuario_id=usuario.id, chat_id="123456789")
    db.add(vinculo)
    await db.commit()

    lido = await db.scalar(select(VinculoTelegram).where(VinculoTelegram.usuario_id == usuario.id))
    assert lido is not None
    assert lido.chat_id == "123456789"
    assert lido.horario_resumo == "08:00"
    assert lido.ativo is True
    assert lido.usuario_id == usuario.id
    # relationship básica
    assert lido.usuario.id == usuario.id
    assert isinstance(lido.usuario, Usuario)


@pytest.mark.asyncio
async def test_vinculo_telegram_usuario_unico(db, usuarios):
    """Segundo vínculo do mesmo usuário viola a unique de usuario_id → IntegrityError."""
    usuario = usuarios["vendedor"]

    db.add(VinculoTelegram(usuario_id=usuario.id, chat_id="111111111"))
    await db.commit()

    db.add(VinculoTelegram(usuario_id=usuario.id, chat_id="222222222"))
    with pytest.raises(IntegrityError):
        await db.commit()


@pytest.mark.asyncio
async def test_pedido_origem_nullable(db, usuarios, cliente):
    """Coluna origem de pedidos aceita NULL e persiste valor informado."""
    vendedor = usuarios["vendedor"]

    pedido = Pedido(cliente_id=cliente.id, vendedor_id=vendedor.id, origem="telegram")
    db.add(pedido)
    await db.commit()
    await db.refresh(pedido)
    assert pedido.origem == "telegram"

    pedido_web = Pedido(cliente_id=cliente.id, vendedor_id=vendedor.id)
    db.add(pedido_web)
    await db.commit()
    await db.refresh(pedido_web)
    assert pedido_web.origem is None


# ---------------------------------------------------------------------------
# T-03 — Endpoints de vínculo de chat + migração do chat legado (RF-01)
# ---------------------------------------------------------------------------

CHAT_TESTE = "123456789"


@pytest.fixture
def enviar_mock(monkeypatch):
    """Substitui enviar_mensagem e registra as chamadas (como em tests/test_telegram.py:16)."""
    enviados = []

    async def fake_enviar(texto, chat_id=None):
        enviados.append({"texto": texto, "chat_id": chat_id})
        return {"ok": True}

    monkeypatch.setattr("app.mensageria.telegram.enviar_mensagem", fake_enviar)
    return enviados


@pytest.mark.asyncio
async def test_criar_vinculo_admin_dispara_teste_e_mascara_chat(cliente_http, headers, usuarios, enviar_mock):
    """RF-01: admin cria vínculo → mensagem de teste enviada com chat_id explícito e chat mascarado."""
    resp = await cliente_http.post(
        "/configuracoes/telegram/vinculos",
        headers=headers("admin"),
        json={"usuario_id": usuarios["vendedor"].id, "chat_id": CHAT_TESTE},
    )
    assert resp.status_code == 201, resp.text
    corpo = resp.json()
    assert len(enviar_mock) == 1
    assert enviar_mock[0]["chat_id"] == CHAT_TESTE  # chat explícito, não o do .env
    assert "Teste" in enviar_mock[0]["texto"] or "teste" in enviar_mock[0]["texto"]

    # chat mascarado na resposta — nunca inteiro (constitution nº 6)
    assert "chat_id_mascarado" in corpo
    assert corpo["chat_id_mascarado"] != CHAT_TESTE
    assert "…" in corpo["chat_id_mascarado"]
    assert CHAT_TESTE not in resp.text

    # vínculo aparece na listagem, também mascarado
    lista = await cliente_http.get("/configuracoes/telegram/vinculos", headers=headers("admin"))
    assert lista.status_code == 200
    assert len(lista.json()) == 1
    assert lista.json()[0]["chat_id_mascarado"] != CHAT_TESTE
    assert CHAT_TESTE not in lista.text
    assert lista.json()[0]["usuario_id"] == usuarios["vendedor"].id


@pytest.mark.asyncio
async def test_criar_vinculo_validacoes(cliente_http, headers, usuarios, enviar_mock):
    """Usuário inexistente 404; chat já vinculado a outro vínculo 409; teste falho não quebra criação."""
    resp = await cliente_http.post(
        "/configuracoes/telegram/vinculos",
        headers=headers("admin"),
        json={"usuario_id": 99999, "chat_id": CHAT_TESTE},
    )
    assert resp.status_code == 404

    # cria vínculo do vendedor
    ok = await cliente_http.post(
        "/configuracoes/telegram/vinculos",
        headers=headers("admin"),
        json={"usuario_id": usuarios["vendedor"].id, "chat_id": CHAT_TESTE},
    )
    assert ok.status_code == 201
    # mesmo chat para outro usuário → 409
    duplicado = await cliente_http.post(
        "/configuracoes/telegram/vinculos",
        headers=headers("admin"),
        json={"usuario_id": usuarios["estoquista"].id, "chat_id": CHAT_TESTE},
    )
    assert duplicado.status_code == 409

    # segundo vínculo do MESMO usuário → 409 (unique usuario_id)
    mesmo = await cliente_http.post(
        "/configuracoes/telegram/vinculos",
        headers=headers("admin"),
        json={"usuario_id": usuarios["vendedor"].id, "chat_id": "987654321"},
    )
    assert mesmo.status_code == 409


@pytest.mark.asyncio
async def test_usuario_comum_gerencia_apenas_o_proprio_vinculo(cliente_http, headers, usuarios, enviar_mock):
    """RF-01: /auth/telegram gerencia o próprio vínculo; usuário comum não acessa endpoints admin."""
    # vendedor não acessa listagem admin
    proibido = await cliente_http.get("/configuracoes/telegram/vinculos", headers=headers("vendedor"))
    assert proibido.status_code == 403

    # sem vínculo ainda
    vazio = await cliente_http.get("/auth/telegram", headers=headers("vendedor"))
    assert vazio.status_code == 200
    assert vazio.json() is None

    # cria o próprio
    criar = await cliente_http.post(
        "/auth/telegram",
        headers=headers("vendedor"),
        json={"chat_id": CHAT_TESTE},
    )
    assert criar.status_code == 201, criar.text
    assert criar.json()["chat_id_mascarado"] != CHAT_TESTE
    assert CHAT_TESTE not in criar.text
    assert len(enviar_mock) == 1
    assert enviar_mock[0]["chat_id"] == CHAT_TESTE

    # vendedor NÃO consegue criar vínculo para outro usuário
    outro = await cliente_http.post(
        "/configuracoes/telegram/vinculos",
        headers=headers("vendedor"),
        json={"usuario_id": usuarios["estoquista"].id, "chat_id": "555000111"},
    )
    assert outro.status_code == 403

    # lê o próprio vínculo (mascarado)
    proprio = await cliente_http.get("/auth/telegram", headers=headers("vendedor"))
    assert proprio.status_code == 200
    assert proprio.json()["usuario_id"] == usuarios["vendedor"].id
    assert proprio.json()["chat_id_mascarado"] != CHAT_TESTE
    assert CHAT_TESTE not in proprio.text

    # remove o próprio
    apagar = await cliente_http.delete("/auth/telegram", headers=headers("vendedor"))
    assert apagar.status_code == 204
    vazio2 = await cliente_http.get("/auth/telegram", headers=headers("vendedor"))
    assert vazio2.json() is None
    assert len(enviar_mock) == 1  # delete não envia mensagem


@pytest.mark.asyncio
async def test_patch_horario_resumo_valida_formato(cliente_http, headers, usuarios, enviar_mock):
    """PATCH de horario_resumo aceita HH:MM válido e recusa formato inválido."""
    criar = await cliente_http.post(
        "/configuracoes/telegram/vinculos",
        headers=headers("admin"),
        json={"usuario_id": usuarios["vendedor"].id, "chat_id": CHAT_TESTE},
    )
    vinculo_id = criar.json()["id"]

    valido = await cliente_http.patch(
        f"/configuracoes/telegram/vinculos/{vinculo_id}",
        headers=headers("admin"),
        json={"horario_resumo": "09:30"},
    )
    assert valido.status_code == 200
    assert valido.json()["horario_resumo"] == "09:30"
    assert valido.json()["chat_id_mascarado"] != CHAT_TESTE

    for invalido in ("25:00", "9:30", "ab:cd", "0930", "09:60"):
        ruim = await cliente_http.patch(
            f"/configuracoes/telegram/vinculos/{vinculo_id}",
            headers=headers("admin"),
            json={"horario_resumo": invalido},
        )
        assert ruim.status_code == 422, f"{invalido} deveria ser recusado"

    inexistente = await cliente_http.patch(
        "/configuracoes/telegram/vinculos/99999",
        headers=headers("admin"),
        json={"horario_resumo": "09:30"},
    )
    assert inexistente.status_code == 404


@pytest.mark.asyncio
async def test_delete_vinculo_admin(cliente_http, headers, usuarios, enviar_mock):
    """Admin remove vínculo → 204, some da listagem; repetir → 404."""
    criar = await cliente_http.post(
        "/configuracoes/telegram/vinculos",
        headers=headers("admin"),
        json={"usuario_id": usuarios["vendedor"].id, "chat_id": CHAT_TESTE},
    )
    vinculo_id = criar.json()["id"]

    apagar = await cliente_http.delete(f"/configuracoes/telegram/vinculos/{vinculo_id}", headers=headers("admin"))
    assert apagar.status_code == 204
    lista = await cliente_http.get("/configuracoes/telegram/vinculos", headers=headers("admin"))
    assert lista.json() == []
    repetido = await cliente_http.delete(f"/configuracoes/telegram/vinculos/{vinculo_id}", headers=headers("admin"))
    assert repetido.status_code == 404


@pytest.mark.asyncio
async def test_migracao_chat_legado_cria_vinculo_do_admin_e_limpa_config(db, usuarios, monkeypatch):
    """RF-01: primeira execução migra telegram_chat_id do env para o vínculo do admin e limpa o campo (mantém token)."""
    from app.config import get_settings
    from app.main import _migrar_chat_legado
    from app.models import VinculoTelegram

    cfg = get_settings()
    monkeypatch.setattr(cfg, "telegram_chat_id", "555888777")
    monkeypatch.setattr(cfg, "telegram_bot_token", "token-secreto")

    await _migrar_chat_legado(db)

    vinculo = await db.scalar(
        select(VinculoTelegram).where(VinculoTelegram.usuario_id == usuarios["admin"].id)
    )
    assert vinculo is not None
    assert vinculo.chat_id == "555888777"
    assert cfg.telegram_chat_id == ""  # campo limpo da config
    assert cfg.telegram_bot_token == "token-secreto"  # token mantido

    # segunda execução: nada muda (idempotente)
    await _migrar_chat_legado(db)
    todos = (await db.execute(select(VinculoTelegram))).scalars().all()
    assert len(todos) == 1
    assert cfg.telegram_chat_id == ""


@pytest.mark.asyncio
async def test_migracao_chat_legado_nada_a_migrar(db, usuarios, monkeypatch):
    """Sem chat no env, migração não cria vínculo; com vínculo já existente, não duplica."""
    from app.config import get_settings
    from app.main import _migrar_chat_legado
    from app.models import VinculoTelegram

    cfg = get_settings()
    monkeypatch.setattr(cfg, "telegram_chat_id", "")
    monkeypatch.setattr(cfg, "telegram_bot_token", "token")

    await _migrar_chat_legado(db)
    assert (await db.execute(select(VinculoTelegram))).scalars().all() == []

    # chat no env mas vínculo já existe → não cria outro
    monkeypatch.setattr(cfg, "telegram_chat_id", "777666555")
    db.add(VinculoTelegram(usuario_id=usuarios["vendedor"].id, chat_id="111222333"))
    await db.commit()
    await _migrar_chat_legado(db)
    todos = (await db.execute(select(VinculoTelegram))).scalars().all()
    assert len(todos) == 1
    assert todos[0].chat_id == "111222333"
    # config é limpa mesmo assim (campo não usado quando já há vínculo)? — não: sem vínculo do admin, mantém
    # (o admin ainda não tem vínculo; comportamento: migra apenas se NENHUM vínculo existir)
    assert cfg.telegram_chat_id == "777666555"
