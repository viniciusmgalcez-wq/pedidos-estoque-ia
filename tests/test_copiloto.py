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


# ---------------------------------------------------------------------------
# T-06: polling do Telegram com idempotência
# ---------------------------------------------------------------------------

import asyncio

from app.config import Settings, get_settings
from app.mensageria import polling


# --- parser de comandos -----------------------------------------------------


def test_parser_comando_com_argumentos():
    r = polling.parse_mensagem("/estoque SKU-A 5")
    assert r["tipo"] == "comando"
    assert r["comando"] == "estoque"
    assert r["argumentos"] == "SKU-A 5"
    assert r["texto"] == "/estoque SKU-A 5"


def test_parser_comando_sem_argumentos():
    r = polling.parse_mensagem("/ajuda")
    assert r["tipo"] == "comando"
    assert r["comando"] == "ajuda"
    assert r["argumentos"] == ""


def test_parser_comando_case_insensitive_e_sufixo_bot():
    r1 = polling.parse_mensagem("/ESTOQUE abc")
    assert r1["comando"] == "estoque"
    r2 = polling.parse_mensagem("/Ajuda@MeuBot")
    assert r2["comando"] == "ajuda"


def test_parser_texto_livre():
    r = polling.parse_mensagem("  oi, qual o estoque do teclado?  ")
    assert r["tipo"] == "livre"
    assert r["comando"] == ""
    assert r["texto"] == "oi, qual o estoque do teclado?"


# --- backoff ----------------------------------------------------------------


def test_backoff_exponencial_limitado_a_60s():
    atrasos = [polling.atraso_backoff(i) for i in range(10)]
    assert atrasos[:4] == [1.0, 2.0, 4.0, 8.0]
    assert max(atrasos) == 60.0


# --- kill switch ------------------------------------------------------------


def test_env_telegram_polling_disabled(monkeypatch):
    monkeypatch.setenv("TELEGRAM_POLLING_DISABLED", "1")
    assert Settings().telegram_polling_disabled is True
    monkeypatch.setenv("TELEGRAM_POLLING_DISABLED", "0")
    assert Settings().telegram_polling_disabled is False


async def test_kill_switch_task_nao_roda(monkeypatch):
    cfg = get_settings()
    monkeypatch.setattr(cfg, "telegram_polling_disabled", True)
    monkeypatch.setattr(cfg, "telegram_bot_token", "token-fake")

    # iniciar_polling não cria task
    assert polling.iniciar_polling() is None
    assert polling._task is None

    # executar retorna imediatamente, sem buscar nada
    chamadas = []

    async def buscar(client, offset, timeout):
        chamadas.append(offset)
        return []

    poller = polling.TelegramPoller(buscar=buscar)
    await asyncio.wait_for(poller.executar(), timeout=2)
    assert chamadas == []


# --- idempotência ------------------------------------------------------------


async def test_mesmo_update_id_processado_uma_vez(monkeypatch):
    chamadas = []

    async def handler(mensagem, chat_id, db):
        chamadas.append((mensagem["texto"], chat_id))

    update = {"update_id": 100, "message": {"message_id": 1, "text": "/oi", "chat": {"id": 42}}}
    poller = polling.TelegramPoller(handler=handler)

    await poller.processar_updates([update])
    await poller.processar_updates([update])  # mesmo update_id de novo

    assert chamadas == [("/oi", "42")]


# --- loop completo via lifespan (task ativa, offset, shutdown limpo) ---------


async def test_api_sobe_com_task_ativa_e_shutdown_limpo(monkeypatch):
    cfg = get_settings()
    monkeypatch.setattr(cfg, "telegram_polling_disabled", False)
    monkeypatch.setattr(cfg, "telegram_bot_token", "token-fake")
    monkeypatch.setattr(cfg, "telegram_chat_id", "")  # migração legado vira no-op

    import app.main as main_mod

    async def _noop():
        return None

    monkeypatch.setattr(main_mod, "_garantir_admin", _noop)
    monkeypatch.setattr(main_mod, "_migrar_chat_legado", _noop)

    recebidos = []

    async def handler(mensagem, chat_id, db):
        recebidos.append((mensagem["texto"], chat_id))

    monkeypatch.setattr(polling, "_handler", handler)

    offsets = []
    updates = [
        {"update_id": 100, "message": {"message_id": 1, "text": "/estoque", "chat": {"id": 42}}},
        {"update_id": 101, "message": {"message_id": 2, "text": "livre qualquer", "chat": {"id": 42}}},
    ]

    async def buscar_fake(client, offset, timeout):
        offsets.append(offset)
        return updates  # sempre os mesmos update_ids: só pode processar 1x cada

    monkeypatch.setattr(polling, "buscar_updates", buscar_fake)

    async with main_mod.app.router.lifespan_context(main_mod.app):
        assert polling._task is not None and not polling._task.done()
        await asyncio.sleep(0.2)

    # shutdown limpo: task cancelada e concluída
    assert polling._task is None
    assert recebidos == [("/estoque", "42"), ("livre qualquer", "42")]
    # offset avança para último update_id + 1
    assert offsets[0] == 0
    assert 102 in offsets
