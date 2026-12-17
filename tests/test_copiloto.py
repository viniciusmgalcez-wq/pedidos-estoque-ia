"""Testes de integração do copiloto Telegram (vínculos e origem de pedidos) — T-02."""

import pytest
import pytest_asyncio  # noqa: E402
from sqlalchemy import select  # noqa: E402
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


async def test_erro_no_handler_nao_bloqueia_proxima_mensagem_do_lote(
    db, engine, usuarios
):
    """Achado 6 (T-R03b): handler que falha no meio do lote (flush que viola
    constraint → sessão inválida, PendingRollbackError) não impede o
    processamento das mensagens seguintes — o polling desfaz com rollback
    (constitution nº 7)."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    db.add(VinculoTelegram(usuario_id=usuarios["admin"].id, chat_id="123"))
    await db.commit()

    processadas: list[str] = []

    async def handler(mensagem, chat_id, sessao):
        if mensagem["texto"] == "quebra":
            # flush que viola a unique de chat_id: IntegrityError propaga e a
            # sessão fica em estado "rollback required"
            sessao.add(VinculoTelegram(usuario_id=usuarios["admin"].id, chat_id="123"))
            await sessao.flush()
            return
        # segunda mensagem: precisa de uma sessão utilizável
        await sessao.execute(select(1))
        processadas.append(mensagem["texto"])

    updates = [
        {"update_id": 1, "message": {"message_id": 1, "text": "quebra", "chat": {"id": 7}}},
        {"update_id": 2, "message": {"message_id": 2, "text": "segunda", "chat": {"id": 7}}},
    ]
    poller = polling.TelegramPoller(handler=handler, fabrica_db=async_sessionmaker(engine))

    await poller.processar_updates(updates)

    assert processadas == ["segunda"]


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

    # T-07: o lifespan registra copiloto.handler via definir_handler(),
    # sobrescrevendo polling._handler — interceptamos no ponto certo.
    monkeypatch.setattr(copiloto, "handler", handler)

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


# ---------------------------------------------------------------------------
# T-07 — Comandos determinísticos e recusa de chat desconhecido (RF-02, RF-06)
# ---------------------------------------------------------------------------

from app import auditoria  # noqa: E402
from app.mensageria import copiloto, polling as polling_mod  # noqa: E402
from app.models import AuditoriaEvento, EstoqueFilial, Filial  # noqa: E402

CHAT_VINCULADO = "5511999990000"


@pytest_asyncio.fixture
async def chat_vinculado(db, usuarios):
    """Cria vínculo ativo para o chat usado nos testes do handler."""
    vinculo = VinculoTelegram(usuario_id=usuarios["vendedor"].id, chat_id=CHAT_VINCULADO)
    db.add(vinculo)
    await db.commit()
    return vinculo


@pytest.fixture
async def segunda_filial(db):
    filial = Filial(codigo="F2", nome="Filial Oeste", cidade="Campinas", uf="SP", ativa=True)
    db.add(filial)
    await db.commit()
    await db.refresh(filial)
    return filial


@pytest.fixture
async def pedido_com_itens(db, usuarios, cliente, produto):
    from app.models import ItemPedido, Pedido

    pedido = Pedido(
        cliente_id=cliente.id,
        vendedor_id=usuarios["vendedor"].id,
        origem="web",
        total_centavos=45000,
    )
    db.add(pedido)
    await db.flush()
    db.add(
        ItemPedido(
            pedido_id=pedido.id,
            produto_id=produto.id,
            quantidade=3,
            preco_unitario_centavos=15000,
        )
    )
    await db.commit()
    await db.refresh(pedido)
    return pedido


@pytest.fixture
def enviar_mock(monkeypatch):
    """Captura as chamadas de telegram.enviar_mensagem feitas pelo copiloto."""
    enviados = []

    async def fake_enviar(texto, chat_id=None):
        enviados.append({"texto": texto, "chat_id": chat_id})
        return {"ok": True}

    monkeypatch.setattr("app.mensageria.telegram.enviar_mensagem", fake_enviar)
    return enviados


# --- RF-02: chat desconhecido -----------------------------------------------


@pytest.mark.asyncio
async def test_chat_desconhecido_responde_amigavel_e_audita(db, enviar_mock):
    """RF-02: chat sem vínculo → resposta amigável, nada executado, auditoria com chat mascarado."""
    await copiloto.handler(polling_mod.parse_mensagem("/estoque SKU-A"), "9988776655", db)

    assert len(enviar_mock) == 1
    resposta = enviar_mock[0]["texto"]
    assert enviar_mock[0]["chat_id"] == "9988776655"
    assert "admin" in resposta.lower()
    # nenhum dado do sistema vazou na resposta
    assert "SKU-A" not in resposta
    assert "Teclado" not in resposta

    evento = await db.scalar(
        select(AuditoriaEvento).where(AuditoriaEvento.acao == "copiloto.chat_desconhecido")
    )
    assert evento is not None
    assert "9988776655" not in evento.detalhe  # chat nunca por inteiro (constitution nº 6)
    assert "…" in evento.detalhe


@pytest.mark.asyncio
async def test_chat_desconhecido_vinculo_inativo_tambem_recusa(db, usuarios, enviar_mock):
    """Vínculo existente porém inativo → trata como chat desconhecido."""
    db.add(VinculoTelegram(usuario_id=usuarios["admin"].id, chat_id="4444", ativo=False))
    await db.commit()

    await copiloto.handler(polling_mod.parse_mensagem("/ajuda"), "4444", db)

    assert len(enviar_mock) == 1
    assert "admin" in enviar_mock[0]["texto"].lower()
    evento = await db.scalar(
        select(AuditoriaEvento).where(AuditoriaEvento.acao == "copiloto.chat_desconhecido")
    )
    assert evento is not None


# --- Achado 2 (T-R02): usuário desativado não usa o chat ---------------------


@pytest.mark.asyncio
async def test_usuario_desativado_com_vinculo_ativo_recusa(db, usuarios, enviar_mock):
    """T-R02: admin DESATIVADO com vínculo ativo não consulta nada pelo chat —
    recebe a mesma recusa orientativa de chat desconhecido (constitution nº 2)."""
    db.add(VinculoTelegram(usuario_id=usuarios["admin"].id, chat_id="7777"))
    await db.commit()
    usuarios["admin"].ativo = False
    await db.commit()

    await copiloto.handler(polling_mod.parse_mensagem("/estoque SKU-A"), "7777", db)

    assert len(enviar_mock) == 1
    resposta = enviar_mock[0]["texto"]
    # recusa orientativa: aponta para um admin, sem executar a consulta
    assert "admin" in resposta.lower()
    assert "SKU-A" not in resposta and "Teclado" not in resposta
    # tratado como chat desconhecido (nenhum comando executado)
    evento = await db.scalar(
        select(AuditoriaEvento).where(AuditoriaEvento.acao == "copiloto.chat_desconhecido")
    )
    assert evento is not None


# --- RF-06: comandos determinísticos (sem LLM) -------------------------------


@pytest.mark.asyncio
async def test_ajuda_lista_comandos(db, chat_vinculado, enviar_mock):
    await copiloto.handler(polling_mod.parse_mensagem("/ajuda"), CHAT_VINCULADO, db)

    assert len(enviar_mock) == 1
    texto = enviar_mock[0]["texto"]
    assert "/estoque" in texto and "/pedidos" in texto and "/ajuda" in texto


@pytest.mark.asyncio
async def test_comando_desconhecido_sugere_ajuda(db, chat_vinculado, enviar_mock):
    await copiloto.handler(polling_mod.parse_mensagem("/zzz nada"), CHAT_VINCULADO, db)

    assert len(enviar_mock) == 1
    assert "/ajuda" in enviar_mock[0]["texto"]


@pytest.mark.asyncio
async def test_estoque_responde_por_todas_as_filiais_ativas(
    db, chat_vinculado, enviar_mock, produto, segunda_filial
):
    """RF-06: /estoque <sku> traz nome, filial, estoque, mínimo e status por filial ativa."""
    db.add(
        EstoqueFilial(
            produto_id=produto.id, filial_id=segunda_filial.id, estoque_atual=0, estoque_minimo=3
        )
    )
    await db.commit()

    await copiloto.handler(polling_mod.parse_mensagem("/estoque SKU-A"), CHAT_VINCULADO, db)

    assert len(enviar_mock) == 1
    texto = enviar_mock[0]["texto"]
    assert "Teclado" in texto
    assert "Matriz" in texto and "Filial Oeste" in texto
    assert "SKU-A" in texto
    assert "0" in texto and "3" in texto  # estoque e mínimo da filial em crítico


@pytest.mark.asyncio
async def test_estoque_sku_inexistente_responde_amigavel(db, chat_vinculado, enviar_mock):
    await copiloto.handler(polling_mod.parse_mensagem("/estoque NAO-EXISTE"), CHAT_VINCULADO, db)

    assert len(enviar_mock) == 1
    assert "NAO-EXISTE" in enviar_mock[0]["texto"]


@pytest.mark.asyncio
async def test_estoque_sem_argumento_pede_sku(db, chat_vinculado, enviar_mock):
    await copiloto.handler(polling_mod.parse_mensagem("/estoque"), CHAT_VINCULADO, db)

    assert len(enviar_mock) == 1
    assert "SKU" in enviar_mock[0]["texto"]


@pytest.mark.asyncio
async def test_pedidos_mostra_dados_reais(
    db, chat_vinculado, enviar_mock, pedido_com_itens, cliente
):
    """RF-06: /pedidos <n> com dados reais do banco, sem LLM (RNF-01)."""
    await copiloto.handler(
        polling_mod.parse_mensagem(f"/pedidos {pedido_com_itens.id}"), CHAT_VINCULADO, db
    )

    assert len(enviar_mock) == 1
    texto = enviar_mock[0]["texto"]
    assert str(pedido_com_itens.id) in texto
    assert cliente.nome in texto
    assert "rascunho" in texto.lower()  # status do pedido
    assert "Teclado" in texto  # item
    assert "450,00" in texto  # total formatado


@pytest.mark.asyncio
async def test_pedidos_inexistente_responde_amigavel(db, chat_vinculado, enviar_mock):
    await copiloto.handler(polling_mod.parse_mensagem("/pedidos 999999"), CHAT_VINCULADO, db)

    assert len(enviar_mock) == 1
    assert "999999" in enviar_mock[0]["texto"]


# T-08: mensagem livre de chat vinculado agora usa o pipeline do assistente
# (RF-05) — testes na seção "T-08" no fim deste arquivo. A resposta fora de
# template continua amigável, com a lista do fallback (RNF-01).


@pytest.mark.asyncio
async def test_main_registra_handler_do_copiloto():
    """O lifespan do app/main.py registra o handler da T-07 via definir_handler()."""
    import inspect

    import app.main as main_mod

    codigo_fonte = inspect.getsource(main_mod.lifespan)
    assert "definir_handler" in codigo_fonte
    assert "copiloto" in codigo_fonte


# ---------------------------------------------------------------------------
# T-14 — Resumo diário por perfil com horário configurável (RF-10, sem LLM — RNF-01)
# ---------------------------------------------------------------------------

from datetime import date, datetime, timedelta, timezone  # noqa: E402

from app.mensageria import resumo  # noqa: E402
from app.models import (  # noqa: E402
    EstoqueFilial,
    MovimentacaoEstoque,
    Produto,
    StatusPedido,
    TipoMovimentacao,
)


async def _matriz(db):
    from app.filiais_svc import garantir_matriz

    return await garantir_matriz(db)


async def _produto_em_falta(db, filial_id, sku="SKU-B", nome="Cabo USB", atual=0, minimo=2):
    p = Produto(sku=sku, nome=nome, preco_centavos=2500, estoque_atual=atual, estoque_minimo=minimo)
    db.add(p)
    await db.flush()
    db.add(
        EstoqueFilial(
            produto_id=p.id,
            filial_id=filial_id,
            estoque_atual=atual,
            estoque_minimo=minimo,
        )
    )
    await db.commit()
    await db.refresh(p)
    return p


# --- gerar_resumo: conteúdo correto por perfil/filial -----------------------


@pytest.mark.asyncio
async def test_gerar_resumo_estoquista_alertas_e_movimentacoes(db, usuarios):
    """RF-10: estoquista recebe alertas de estoque da filial + movimentações do dia."""
    matriz = await _matriz(db)
    est = usuarios["estoquista"]
    est.filial_id = matriz.id
    await db.commit()

    produto = await _produto_em_falta(db, matriz.id)
    db.add(
        MovimentacaoEstoque(
            produto_id=produto.id,
            filial_id=matriz.id,
            tipo=TipoMovimentacao.saida,
            quantidade=3,
            saldo_apos=0,
            origem_tipo="manual",
            usuario_id=est.id,
        )
    )
    await db.commit()

    texto = await resumo.gerar_resumo(db, est)
    assert "Resumo" in texto
    assert matriz.nome in texto
    assert "SKU-B" in texto  # alerta de estoque da filial
    assert "Cabo USB" in texto
    assert "ovimenta" in texto  # movimentações do dia
    assert "saida" in texto
    assert "3 un" in texto or "qtd 3" in texto or "× 3" in texto


@pytest.mark.asyncio
async def test_gerar_resumo_vendedor_pedidos_do_dia_e_rascunhos(db, usuarios, cliente):
    """RF-10: vendedor recebe pedidos do dia (criados/confirmados) e rascunhos próprios — sem alertas de estoque."""
    matriz = await _matriz(db)
    vend = usuarios["vendedor"]
    vend.filial_id = matriz.id
    await db.commit()

    agora = datetime.now(timezone.utc)
    ontem = agora - timedelta(days=1)
    db.add(
        Pedido(
            cliente_id=cliente.id,
            vendedor_id=vend.id,
            filial_id=matriz.id,
            status=StatusPedido.confirmado,
            total_centavos=15000,
            created_at=agora,
        )
    )
    db.add(
        Pedido(
            cliente_id=cliente.id,
            vendedor_id=vend.id,
            filial_id=matriz.id,
            status=StatusPedido.rascunho,
            total_centavos=20000,
            created_at=agora,
        )
    )
    # pedido de ONTEM (confirmado) — não entra em "pedidos de hoje"
    db.add(
        Pedido(
            cliente_id=cliente.id,
            vendedor_id=vend.id,
            filial_id=matriz.id,
            status=StatusPedido.confirmado,
            total_centavos=99900,
            created_at=ontem,
        )
    )
    await db.commit()

    texto = await resumo.gerar_resumo(db, vend)
    assert "R$ 150,00" in texto  # pedido confirmado de hoje
    assert "R$ 999,00" not in texto  # pedido de ontem fora
    assert "ascunho" in texto  # rascunhos próprios
    assert "R$ 200,00" in texto
    assert "SKU-B" not in texto  # vendedor não recebe alerta de estoque
    assert "Alertas" not in texto


@pytest.mark.asyncio
async def test_gerar_resumo_admin_recebe_alertas_e_contadores_gerais(db, usuarios, cliente):
    """RF-10: admin recebe (também) contadores gerais da filial, além de alertas e movimentações."""
    matriz = await _matriz(db)
    admin = usuarios["admin"]
    admin.filial_id = matriz.id
    await db.commit()

    produto = await _produto_em_falta(db, matriz.id)
    db.add(
        MovimentacaoEstoque(
            produto_id=produto.id,
            filial_id=matriz.id,
            tipo=TipoMovimentacao.entrada,
            quantidade=10,
            saldo_apos=10,
            origem_tipo="manual",
            usuario_id=admin.id,
        )
    )
    db.add(
        Pedido(
            cliente_id=cliente.id,
            vendedor_id=usuarios["vendedor"].id,
            filial_id=matriz.id,
            status=StatusPedido.rascunho,
            total_centavos=5000,
        )
    )
    await db.commit()

    texto = await resumo.gerar_resumo(db, admin)
    assert "SKU-B" in texto  # alertas da filial
    assert "ovimenta" in texto
    assert "isão geral" in texto  # contadores gerais da filial
    assert "1" in texto  # contagens presentes


# --- enviar_resumos: controle diário (envia UMA vez por dia) ----------------


@pytest.fixture
def resumo_enviar_mock(monkeypatch):
    """Captura chamadas de enviar_mensagem feitas pelo módulo resumo."""
    enviados = []

    async def fake_enviar(texto, chat_id=None):
        enviados.append({"texto": texto, "chat_id": chat_id})
        return {"ok": True}

    monkeypatch.setattr("app.mensageria.resumo.enviar_mensagem", fake_enviar)
    return enviados


@pytest.fixture
def relogio_fixe(monkeypatch):
    """Fixa agora_utc() em 2026-12-14 12:00 UTC (= 09:00 BRT, T-R06/D4)."""
    fixo = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(resumo, "agora_utc", lambda: fixo)
    return fixo


@pytest.mark.asyncio
async def test_enviar_resumos_envia_uma_vez_por_dia(db, usuarios, resumo_enviar_mock, relogio_fixe, monkeypatch):
    """RF-10: horario_resumo vencido envia; segunda chamada no mesmo dia NÃO reenvia."""
    db.add(VinculoTelegram(usuario_id=usuarios["vendedor"].id, chat_id="111", horario_resumo="09:00"))
    db.add(VinculoTelegram(usuario_id=usuarios["estoquista"].id, chat_id="222", horario_resumo="23:59"))
    await db.commit()

    n1 = await resumo.enviar_resumos(db)
    assert n1 == 1  # só o vínculo com horário já vencido (09:00 <= 10:00)
    assert [e["chat_id"] for e in resumo_enviar_mock] == ["111"]

    n2 = await resumo.enviar_resumos(db)
    assert n2 == 0
    assert len(resumo_enviar_mock) == 1  # não reenviou no mesmo dia

    vinculo = await db.scalar(select(VinculoTelegram).where(VinculoTelegram.chat_id == "111"))
    assert vinculo.ultimo_resumo_enviado == date(2026, 12, 14)
    # o do estoquista (horário futuro) continua sem marca de envio
    futuro = await db.scalar(select(VinculoTelegram).where(VinculoTelegram.chat_id == "222"))
    assert futuro.ultimo_resumo_enviado is None

    # mudando o relógio para o dia seguinte, o estoquista ainda não (23:59 > 09:00 BRT)…
    n3 = await resumo.enviar_resumos(db)
    assert n3 == 0
    # …e o vendedor só reenvia no dia seguinte (12:00 UTC = 09:00 BRT de 15/12)
    monkeypatch.setattr(
        resumo, "agora_utc", lambda: datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
    )
    n4 = await resumo.enviar_resumos(db)
    assert n4 == 1
    assert len(resumo_enviar_mock) == 2
    assert resumo_enviar_mock[-1]["chat_id"] == "111"


@pytest.mark.asyncio
async def test_enviar_resumos_falha_nao_marca_enviado(db, usuarios, relogio_fixe, monkeypatch):
    """Constitution nº 7: falha de envio degrada — não marca enviado, tenta de novo no próximo ciclo."""
    tentativas = []

    async def fake_enviar(texto, chat_id=None):
        tentativas.append(chat_id)
        raise resumo.TelegramErro("Telegram HTTP 500: boom")

    monkeypatch.setattr("app.mensageria.resumo.enviar_mensagem", fake_enviar)
    db.add(VinculoTelegram(usuario_id=usuarios["vendedor"].id, chat_id="333", horario_resumo="08:00"))
    await db.commit()

    n1 = await resumo.enviar_resumos(db)
    assert n1 == 0
    vinculo = await db.scalar(select(VinculoTelegram).where(VinculoTelegram.chat_id == "333"))
    assert vinculo.ultimo_resumo_enviado is None  # não marcou

    n2 = await resumo.enviar_resumos(db)
    assert n2 == 0
    assert len(tentativas) == 2  # tentou de novo no próximo ciclo


@pytest.mark.asyncio
async def test_enviar_resumos_ignora_usuario_inativo(db, usuarios, resumo_enviar_mock, relogio_fixe):
    """Vínculo ativo de usuário inativo não recebe resumo."""
    usu = usuarios["vendedor"]
    usu.ativo = False
    db.add(VinculoTelegram(usuario_id=usu.id, chat_id="444", horario_resumo="08:00"))
    await db.commit()

    n = await resumo.enviar_resumos(db)
    assert n == 0
    assert resumo_enviar_mock == []


# --- agendador: kill switch + ciclo por minuto ------------------------------


@pytest.mark.asyncio
async def test_agendador_kill_switch_reutiliza_telegram_polling_disabled(monkeypatch):
    """Kill switch documentado: TELEGRAM_POLLING_DISABLED=1 desliga polling E o agendador de resumos."""
    cfg = get_settings()
    monkeypatch.setattr(cfg, "telegram_polling_disabled", True)
    assert resumo.iniciar_agendador() is None
    assert resumo._task is None


@pytest.mark.asyncio
async def test_agendador_roda_a_cada_ciclo_e_para_limpo(monkeypatch):
    """O loop chama enviar_resumos a cada ciclo e é cancelável (shutdown limpo)."""
    chamadas = []

    async def fake_enviar_resumos(db=None):
        chamadas.append(1)
        if len(chamadas) >= 2:
            raise asyncio.CancelledError()

    monkeypatch.setattr(resumo, "enviar_resumos", fake_enviar_resumos)

    class _SessaoDummy:
        async def __aenter__(self):
            return None

        async def __aexit__(self, *args):
            return False

    with pytest.raises(asyncio.CancelledError):
        await resumo._loop_agendador(intervalo_s=0.01, fabrica_db=_SessaoDummy)
    assert len(chamadas) == 2


@pytest.mark.asyncio
async def test_lifespan_inicia_e_para_agendador(monkeypatch):
    """main.py: lifespan cria a task do agendador e o shutdown a cancela."""
    cfg = get_settings()
    monkeypatch.setattr(cfg, "telegram_polling_disabled", False)
    monkeypatch.setattr(cfg, "telegram_bot_token", "")  # polling fica desligado; só o agendador sobe
    monkeypatch.setattr(cfg, "telegram_chat_id", "")

    import app.main as main_mod

    async def _noop(*args, **kwargs):
        return None

    monkeypatch.setattr(main_mod, "_garantir_admin", _noop)
    monkeypatch.setattr(main_mod, "_migrar_chat_legado", _noop)

    async with main_mod.app.router.lifespan_context(main_mod.app):
        assert resumo._task is not None and not resumo._task.done()
    assert resumo._task is None  # shutdown limpo


# --- endpoint de teste do resumo (observação manual do RF-10) ---------------


@pytest.mark.asyncio
async def test_endpoint_resumo_teste_admin_envia_imediatamente(cliente_http, headers, usuarios, enviar_mock):
    """POST /configuracoes/telegram/resumo-teste (admin): gera e envia o resumo do próprio admin."""
    admin = usuarios["admin"]
    criar = await cliente_http.post(
        "/configuracoes/telegram/vinculos",
        headers=headers("admin"),
        json={"usuario_id": admin.id, "chat_id": CHAT_TESTE},
    )
    assert criar.status_code == 201, criar.text

    resp = await cliente_http.post("/configuracoes/telegram/resumo-teste", headers=headers("admin"))
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert corpo["enviado"] is True
    assert "Resumo" in corpo["texto"]
    assert len(enviar_mock) == 2  # 1º: teste do vínculo; 2º: o resumo em si

    # vendedor não pode (endpoint é admin)
    proibido = await cliente_http.post("/configuracoes/telegram/resumo-teste", headers=headers("vendedor"))
    assert proibido.status_code == 403


@pytest.mark.asyncio
async def test_endpoint_resumo_teste_sem_vinculo_degrada(cliente_http, headers, usuarios, enviar_mock):
    """Sem vínculo ativo, responde 200 com enviado=False (degrada, não quebra — constitution nº 7)."""
    resp = await cliente_http.post("/configuracoes/telegram/resumo-teste", headers=headers("admin"))
    assert resp.status_code == 200
    corpo = resp.json()
    assert corpo["enviado"] is False
    assert "vínculo" in corpo["detalhe"].lower()


# ---------------------------------------------------------------------------
# T-08 — Consulta livre pelo chat via pipeline do assistente (RF-05)
# ---------------------------------------------------------------------------

from sqlalchemy import text as sql_text  # noqa: E402

from app.assistente import execucao as execucao_assistente  # noqa: E402
from app.assistente import orquestrador  # noqa: E402
from app.routers import assistente as router_assistente  # noqa: E402


@pytest.fixture
def sem_llm(monkeypatch):
    """Simula ambiente sem OPENROUTER_API_KEY (RNF-01): LLM indisponível."""
    async def sem_chave(pergunta):
        raise RuntimeError("OPENROUTER_API_KEY não configurada")

    monkeypatch.setattr(orquestrador, "gerar_sql_via_llm", sem_chave)


@pytest.fixture
def executar_no_banco_teste(monkeypatch, db):
    """Redireciona execucao.executar_sql para o banco de teste (app_test).

    Em produção o pipeline usa a conexão read-only `assistente_db_url`; nos
    testes apontamos a execução para o app_test para validar dado REAL criado
    pelas fixtures (RF-05).
    """
    async def executar(sql):
        resultado = await db.execute(sql_text(sql))
        colunas = list(resultado.keys())
        linhas = [[v for v in r] for r in resultado.fetchall()]
        return colunas, linhas

    monkeypatch.setattr(execucao_assistente, "executar_sql", executar)


def test_chat_e_endpoint_usam_a_mesma_funcao_de_orquestracao():
    """Aceite T-08: chat e endpoint HTTP compartilham a MESMA função (import comum)."""
    assert copiloto.perguntar is orquestrador.perguntar
    assert router_assistente.orquestrador is orquestrador


@pytest.mark.asyncio
async def test_mensagem_livre_responde_dado_real_do_banco(
    db, chat_vinculado, enviar_mock, produto, segunda_filial, sem_llm, executar_no_banco_teste
):
    """RF-05: "estoque do MOT-0450?" de chat vinculado responde dado real do banco."""
    db.add(
        EstoqueFilial(
            produto_id=produto.id, filial_id=segunda_filial.id, estoque_atual=0, estoque_minimo=3
        )
    )
    await db.commit()

    await copiloto.handler(polling_mod.parse_mensagem("estoque do MOT-0450?"), CHAT_VINCULADO, db)

    assert len(enviar_mock) == 1
    texto = enviar_mock[0]["texto"]
    # dado REAL do banco (produto "Teclado" com estoque 0 ≤ mínimo 3 na filial F2;
    # o SQL do fallback retorna f.codigo AS filial)
    assert "Teclado" in texto
    assert "SKU-A" in texto
    assert "F2" in texto
    assert "0" in texto and "3" in texto
    # tabela em HTML do Telegram (<pre>, sem <table> que o Telegram não suporta)
    assert "<pre>" in texto and "</pre>" in texto
    assert "<table" not in texto
    # auditoria do pipeline do assistente com o usuário do vínculo (constitution nº 5)
    evento = await db.scalar(
        select(AuditoriaEvento).where(AuditoriaEvento.acao == "assistente.perguntar")
    )
    assert evento is not None
    assert evento.usuario_id == (await db.scalar(select(VinculoTelegram.usuario_id)))


@pytest.mark.asyncio
async def test_mensagem_livre_passa_pela_funcao_compartilhada(
    db, chat_vinculado, enviar_mock, produto, segunda_filial, sem_llm, executar_no_banco_teste,
    monkeypatch,
):
    """A resposta livre passa pela MESMA função que o endpoint HTTP chama."""
    chamadas = []
    real = copiloto.perguntar

    async def espiao(db_, pergunta_, **kwargs):
        chamadas.append(pergunta_)
        return await real(db_, pergunta_, **kwargs)

    monkeypatch.setattr(copiloto, "perguntar", espiao)

    db.add(
        EstoqueFilial(
            produto_id=produto.id, filial_id=segunda_filial.id, estoque_atual=0, estoque_minimo=3
        )
    )
    await db.commit()

    await copiloto.handler(polling_mod.parse_mensagem("estoque do MOT-0450?"), CHAT_VINCULADO, db)

    assert chamadas == ["estoque do MOT-0450?"]
    assert "Teclado" in enviar_mock[0]["texto"]


@pytest.mark.asyncio
async def test_mensagem_livre_fora_de_template_responde_amigavel(
    db, chat_vinculado, enviar_mock, sem_llm
):
    """RNF-01: sem LLM e fora dos templates → mensagem amigável com a lista do fallback."""
    await copiloto.handler(
        polling_mod.parse_mensagem("previsão do tempo para amanhã?"), CHAT_VINCULADO, db
    )

    assert len(enviar_mock) == 1
    texto = enviar_mock[0]["texto"]
    assert "só sei responder perguntas sobre" in texto  # mensagem do fallback reaproveitada
    assert "/ajuda" in texto
    assert "<pre>" not in texto  # nenhum dado de consulta foi executado


@pytest.mark.asyncio
async def test_mensagem_livre_llm_falho_sem_template_responde_amigavel(
    db, chat_vinculado, enviar_mock, monkeypatch
):
    """Falha genérica do LLM + sem template (HTTP 502) → mensagem amigável, sem stacktrace."""
    async def llm_quebrado(pergunta):
        raise ValueError("boom interno")

    monkeypatch.setattr(orquestrador, "gerar_sql_via_llm", llm_quebrado)

    await copiloto.handler(
        polling_mod.parse_mensagem("previsão do tempo para amanhã?"), CHAT_VINCULADO, db
    )

    assert len(enviar_mock) == 1
    texto = enviar_mock[0]["texto"]
    assert "/ajuda" in texto
    assert "boom" not in texto  # detalhe interno não vaza para o chat


def test_formatar_tabela_limita_linhas_e_tamanho():
    """Limites do RF-05: ~15 linhas e resposta curta o bastante para o Telegram."""
    colunas = ["id", "nome"]
    linhas = [[i, f"produto {i} " + "x" * 60] for i in range(40)]

    tabela = copiloto._formatar_tabela(colunas, linhas)

    # cabeçalho + separador + no máximo LIMITE_LINHAS_TABELA linhas
    assert tabela.count("\n") == copiloto.LIMITE_LINHAS_TABELA + 1
    assert len(tabela) <= copiloto.LIMITE_CHARS_TABELA


def test_formatar_tabela_escapa_html_e_celula_longa():
    tabela = copiloto._formatar_tabela(["nome"], [["<b>aco & cia " + "y" * 50]])
    assert "&lt;b&gt;" in tabela and "&amp;" in tabela
    assert "<b>aco" not in tabela
    # célula é resumida, nunca estoura a largura
    assert max(len(l) for l in tabela.split("\n")) < 120


def test_formatar_tabela_sem_resultados():
    tabela = copiloto._formatar_tabela(["nome"], [])
    assert "sem resultados" in tabela.lower()


# ---------------------------------------------------------------------------
# T-09 — Sugestão de reposição: cálculo, cliente especial e comando (RF-07)
# ---------------------------------------------------------------------------

from app.mensageria import reposicao as reposicao_mod  # noqa: E402
from app.models import Cliente  # noqa: E402


def _agora():
    from app.mensageria.resumo import agora_utc

    return agora_utc()


async def _produto_com_estoque(db, filial, sku, nome, estoque, minimo, saidas=0, antiga=False):
    """Cria produto + estoque_filial + movimentações sintéticas de saída.

    `saidas` = soma das quantidades de saída nos últimos 60 dias (1 mov.).
    `antiga` = adiciona saída de 500 un. há 90 dias (fora da janela) e uma
    entrada de 1000 (nunca conta como consumo).
    """
    p = Produto(sku=sku, nome=nome, preco_centavos=1000, estoque_atual=estoque, estoque_minimo=minimo)
    db.add(p)
    await db.flush()
    db.add(
        EstoqueFilial(
            produto_id=p.id, filial_id=filial.id, estoque_atual=estoque, estoque_minimo=minimo
        )
    )
    if saidas:
        db.add(
            MovimentacaoEstoque(
                produto_id=p.id,
                filial_id=filial.id,
                tipo=TipoMovimentacao.saida,
                quantidade=saidas,
                saldo_apos=max(0, estoque - saidas),
            )
        )
    if antiga:
        db.add(
            MovimentacaoEstoque(
                produto_id=p.id,
                filial_id=filial.id,
                tipo=TipoMovimentacao.saida,
                quantidade=500,
                saldo_apos=0,
                created_at=_agora() - timedelta(days=90),
            )
        )
        db.add(
            MovimentacaoEstoque(
                produto_id=p.id,
                filial_id=filial.id,
                tipo=TipoMovimentacao.entrada,
                quantidade=1000,
                saldo_apos=1000,
            )
        )
    await db.flush()
    return p


@pytest.mark.asyncio
async def test_reposicao_consumo_alto_sugere_14_dias_menos_estoque(db, usuarios):
    """180 un. saídas/60d = 3,0/dia; estoque 5 → sugerido ceil(3*14-5)=37; cobertura 1,7d → crítico."""
    matriz = await _matriz(db)
    p = await _produto_com_estoque(db, matriz, "PAR-100", "Parafuso", 5, 10, saidas=180, antiga=True)

    sugestoes = await reposicao_mod.sugerir_reposicao(db, matriz.id)

    assert len(sugestoes) == 1
    s = sugestoes[0]
    assert s["sku"] == "PAR-100"
    assert s["produto"] == "Parafuso"
    assert s["estoque_atual"] == 5
    assert s["minimo"] == 10
    # entrada antiga e saída de 90 dias atrás NÃO entram no consumo
    assert s["consumo_medio"] == pytest.approx(3.0)
    assert s["cobertura_dias"] == pytest.approx(5 / 3)
    assert s["sugerido"] == 37
    assert s["urgencia"] == "critico"
    await db.refresh(p)


@pytest.mark.asyncio
async def test_reposicao_sem_consumo_lista_sem_sugestao(db, usuarios):
    """Sem saídas → consumo 0, sem sugestão (sugerido 0, cobertura None), só listado."""
    matriz = await _matriz(db)
    await _produto_com_estoque(db, matriz, "SEM-01", "Produto parado", 2, 5)

    sugestoes = await reposicao_mod.sugerir_reposicao(db, matriz.id)

    assert len(sugestoes) == 1
    s = sugestoes[0]
    assert s["consumo_medio"] == 0.0
    assert s["sugerido"] == 0
    assert s["cobertura_dias"] is None
    assert s["urgencia"] == "atencao"


@pytest.mark.asyncio
async def test_reposicao_estoque_zero_e_critico(db, usuarios):
    """Estoque 0 → urgência crítica independente da cobertura."""
    matriz = await _matriz(db)
    await _produto_com_estoque(db, matriz, "ZER-01", "Item zerado", 0, 5, saidas=60)

    sugestoes = await reposicao_mod.sugerir_reposicao(db, matriz.id)

    assert len(sugestoes) == 1
    s = sugestoes[0]
    assert s["estoque_atual"] == 0
    assert s["consumo_medio"] == pytest.approx(1.0)
    assert s["sugerido"] == 14
    assert s["urgencia"] == "critico"


@pytest.mark.asyncio
async def test_reposicao_cobertura_6_dias_e_critico(db, usuarios):
    """Cobertura = 6/1 = 6 dias < 7 → crítico."""
    matriz = await _matriz(db)
    await _produto_com_estoque(db, matriz, "COB-06", "Cobertura curta", 6, 10, saidas=60)

    sugestoes = await reposicao_mod.sugerir_reposicao(db, matriz.id)

    assert len(sugestoes) == 1
    s = sugestoes[0]
    assert s["cobertura_dias"] == pytest.approx(6.0)
    assert s["sugerido"] == 8
    assert s["urgencia"] == "critico"


@pytest.mark.asyncio
async def test_reposicao_cobertura_8_dias_e_atencao(db, usuarios):
    """Cobertura = 8/1 = 8 dias >= 7 → apenas atenção."""
    matriz = await _matriz(db)
    await _produto_com_estoque(db, matriz, "COB-08", "Cobertura ok", 8, 10, saidas=60)

    sugestoes = await reposicao_mod.sugerir_reposicao(db, matriz.id)

    assert len(sugestoes) == 1
    s = sugestoes[0]
    assert s["cobertura_dias"] == pytest.approx(8.0)
    assert s["sugerido"] == 6
    assert s["urgencia"] == "atencao"


@pytest.mark.asyncio
async def test_reposicao_produto_acima_do_minimo_nao_aparece(db, usuarios):
    """Só produtos com estoque_atual <= estoque_minimo entram na lista."""
    matriz = await _matriz(db)
    await _produto_com_estoque(db, matriz, "OK-01", "Estoque bom", 50, 10, saidas=60)

    sugestoes = await reposicao_mod.sugerir_reposicao(db, matriz.id)

    assert sugestoes == []


@pytest.mark.asyncio
async def test_garantir_cliente_reposicao_e_idempotente(db, usuarios):
    """Cliente especial criado uma única vez; segunda chamada devolve o MESMO registro."""
    primeiro = await reposicao_mod.garantir_cliente_reposicao(db)
    await db.commit()
    segundo = await reposicao_mod.garantir_cliente_reposicao(db)
    await db.commit()

    assert segundo.id == primeiro.id
    assert primeiro.nome == "FORNECEDOR - REPOSIÇÃO"
    assert primeiro.documento == "00000000000000"

    total = len((await db.execute(select(Cliente).where(Cliente.documento == "00000000000000"))).all())
    assert total == 1


@pytest.mark.asyncio
async def test_comando_reposicao_lista_sugestoes_da_filial_do_usuario(
    db, chat_vinculado, enviar_mock, usuarios, segunda_filial
):
    """/reposicao: lista numerada só da filial do usuário vinculado, coerente com os dados (RF-07)."""
    matriz = await _matriz(db)
    # baixo estoque na filial do usuário (vendedor está na matriz)
    await _produto_com_estoque(db, matriz, "PAR-1618", "Parafuso sextavado", 5, 10, saidas=180)
    # baixo estoque em OUTRA filial → não deve aparecer
    await _produto_com_estoque(db, segunda_filial, "OUT-99", "Produto de outra filial", 0, 5, saidas=60)
    # estoque bom → não aparece
    await _produto_com_estoque(db, matriz, "OK-01", "Estoque bom", 50, 10, saidas=60)

    await copiloto.handler(polling_mod.parse_mensagem("/reposicao"), CHAT_VINCULADO, db)

    assert len(enviar_mock) == 1
    texto = enviar_mock[0]["texto"]
    assert "1. <b>PAR-1618</b>" in texto
    assert "Parafuso sextavado" in texto
    assert "estoque 5/10" in texto
    assert "consumo 3,0/dia" in texto
    assert "sugerido 37" in texto
    assert "CRÍTICO" in texto
    assert "OUT-99" not in texto  # escopo por filial
    assert "OK-01" not in texto  # acima do mínimo
    assert "confirmar" in texto.lower()  # dica de como confirmar (T-10)
    # auditoria do comando (constitution nº 5)
    evento = await db.scalar(select(AuditoriaEvento).where(AuditoriaEvento.acao == "copiloto.comando"))
    assert evento is not None


@pytest.mark.asyncio
async def test_comando_reposicao_guarda_lista_em_cache_para_t10(db, chat_vinculado, enviar_mock):
    """A lista numerada fica em cache em memória (chat_id → lista) para a T-10 consumir."""
    matriz = await _matriz(db)
    await _produto_com_estoque(db, matriz, "PAR-1618", "Parafuso sextavado", 0, 10, saidas=120)

    await copiloto.handler(polling_mod.parse_mensagem("/reposicao"), CHAT_VINCULADO, db)

    em_cache = copiloto.obter_sugestoes_cache(CHAT_VINCULADO)
    assert em_cache is not None
    assert len(em_cache) == 1
    assert em_cache[0]["sku"] == "PAR-1618"
    assert em_cache[0]["sugerido"] == 28
    # chat sem sugestões geradas → nada em cache
    assert copiloto.obter_sugestoes_cache("outro-chat") is None


@pytest.mark.asyncio
async def test_comando_reposicao_sem_estoque_baixo_responde_lista_vazia(db, chat_vinculado, enviar_mock):
    """Filial sem produto abaixo do mínimo → mensagem amigável, sem CRÍTICO."""
    copiloto._CACHE_REPOSICAO.clear()  # cache é em memória e persiste entre testes
    await copiloto.handler(polling_mod.parse_mensagem("/reposicao"), CHAT_VINCULADO, db)

    assert len(enviar_mock) == 1
    texto = enviar_mock[0]["texto"]
    assert "CRÍTICO" not in texto and "ATENÇÃO" not in texto
    assert copiloto.obter_sugestoes_cache(CHAT_VINCULADO) in (None, [])


def test_cache_sugestoes_expira_por_ttl():
    """Cache em memória tem TTL: entrada expirada não é mais devolvida."""
    import time

    copiloto.guardar_sugestoes_cache("chat-ttl", [{"sku": "X"}])
    assert copiloto.obter_sugestoes_cache("chat-ttl") is not None
    # simula entrada antiga (timestamp no passado além do TTL)
    copiloto._CACHE_REPOSICAO["chat-ttl"] = (
        time.monotonic() - copiloto.TTL_CACHE_REPOSICAO - 1,
        [{"sku": "X"}],
    )
    assert copiloto.obter_sugestoes_cache("chat-ttl") is None


@pytest.mark.asyncio
async def test_ajuda_menciona_reposicao(db, chat_vinculado, enviar_mock):
    """RF-06: /reposicao é um comando determinístico → aparece no /ajuda."""
    await copiloto.handler(polling_mod.parse_mensagem("/ajuda"), CHAT_VINCULADO, db)

    assert "/reposicao" in enviar_mock[0]["texto"]


# ---------------------------------------------------------------------------
# T-10 — Confirmação de reposição pelo chat (RF-08, RF-09)
# ---------------------------------------------------------------------------

from app.models import ItemPedido  # noqa: E402

CHAT_ESTOQUISTA = "5511999990001"


@pytest_asyncio.fixture
async def chat_estoquista(db, usuarios):
    """Vínculo ativo do estoquista (perfil que pode confirmar reposição, RF-09)."""
    vinculo = VinculoTelegram(usuario_id=usuarios["estoquista"].id, chat_id=CHAT_ESTOQUISTA)
    db.add(vinculo)
    await db.commit()
    return vinculo


async def _preparar_sugestao(db, matriz):
    """Cria um produto em falta com consumo e popula o cache via /reposicao."""
    copiloto._CACHE_REPOSICAO.clear()  # cache é em memória e persiste entre testes
    produto = await _produto_com_estoque(db, matriz, "PAR-1618", "Parafuso sextavado", 0, 10, saidas=120)
    return produto


@pytest.mark.asyncio
async def test_confirmar_reposicao_cria_pedido_rascunho_origem_copiloto(
    db, usuarios, enviar_mock, chat_estoquista
):
    """RF-08: confirmação cria pedido RASCUNHO no cliente especial, com origem
    copiloto_telegram, item com preço do banco e estoque INALTERADO."""
    matriz = await _matriz(db)
    produto = await _preparar_sugestao(db, matriz)
    estoque_antes = produto.estoque_atual
    saldo_antes = (
        await db.scalar(
            select(EstoqueFilial).where(
                EstoqueFilial.produto_id == produto.id,
                EstoqueFilial.filial_id == matriz.id,
            )
        )
    ).estoque_atual

    await copiloto.handler(polling_mod.parse_mensagem("/reposicao"), CHAT_ESTOQUISTA, db)
    await copiloto.handler(
        polling_mod.parse_mensagem("confirmar reposição 1"), CHAT_ESTOQUISTA, db
    )

    # resposta menciona o número do pedido e a nota da entrada física separada
    assert len(enviar_mock) == 2
    resposta = enviar_mock[1]["texto"]
    assert "#" in resposta and "rascunho" in resposta.lower()
    assert "entrada física" in resposta.lower()

    pedido = await db.scalar(
        select(Pedido).where(Pedido.origem == "copiloto_telegram")
    )
    assert pedido is not None
    assert pedido.status.value == "rascunho"
    assert pedido.vendedor_id == usuarios["estoquista"].id
    assert pedido.filial_id == usuarios["estoquista"].filial_id
    assert pedido.total_centavos == produto.preco_centavos * 28

    cliente = await db.get(Cliente, pedido.cliente_id)
    assert cliente.documento == "00000000000000"  # FORNECEDOR - REPOSIÇÃO

    item = (await db.execute(
        select(ItemPedido).where(ItemPedido.pedido_id == pedido.id)
    )).scalar_one()
    assert item.produto_id == produto.id
    assert item.quantidade == 28
    assert item.preco_unitario_centavos == produto.preco_centavos  # preço do banco

    # estoque INALTERADO (rascunho não toca estoque, constitution nº 4)
    await db.refresh(produto)
    assert produto.estoque_atual == estoque_antes
    saldo_depois = (
        await db.scalar(
            select(EstoqueFilial).where(
                EstoqueFilial.produto_id == produto.id,
                EstoqueFilial.filial_id == matriz.id,
            )
        )
    ).estoque_atual
    assert saldo_depois == saldo_antes


@pytest.mark.asyncio
async def test_confirmar_reposicao_audita_com_chat_mascarado(db, usuarios, enviar_mock, chat_estoquista):
    """Constitution nº 5/6: auditoria copiloto.acao com produto, quantidade,
    pedido_id e chat mascarado (nunca inteiro)."""
    matriz = await _matriz(db)
    await _preparar_sugestao(db, matriz)

    await copiloto.handler(polling_mod.parse_mensagem("/reposicao"), CHAT_ESTOQUISTA, db)
    await copiloto.handler(
        polling_mod.parse_mensagem("confirmar reposição 1"), CHAT_ESTOQUISTA, db
    )

    pedido = await db.scalar(select(Pedido).where(Pedido.origem == "copiloto_telegram"))
    evento = await db.scalar(
        select(AuditoriaEvento).where(AuditoriaEvento.acao == "copiloto.acao")
    )
    assert evento is not None
    assert evento.recurso_id == pedido.id
    assert f"pedido_id={pedido.id}" in evento.detalhe
    assert "produto=PAR-1618" in evento.detalhe
    assert "quantidade=28" in evento.detalhe
    assert CHAT_ESTOQUISTA not in evento.detalhe  # chat mascarado
    assert evento.usuario_id == usuarios["estoquista"].id


@pytest.mark.asyncio
async def test_confirmar_reposicao_remove_do_cache_e_repeticao_recusa(
    db, enviar_mock, chat_estoquista
):
    """RF-08: sugestão confirmada sai do cache; repetir a confirmação recusa
    com 'reposição já confirmada ou sugestão expirada' e não cria 2º pedido."""
    matriz = await _matriz(db)
    await _preparar_sugestao(db, matriz)

    await copiloto.handler(polling_mod.parse_mensagem("/reposicao"), CHAT_ESTOQUISTA, db)
    assert copiloto.obter_sugestoes_cache(CHAT_ESTOQUISTA) is not None

    await copiloto.handler(
        polling_mod.parse_mensagem("confirmar reposição 1"), CHAT_ESTOQUISTA, db
    )
    assert copiloto.obter_sugestoes_cache(CHAT_ESTOQUISTA) in (None, [])

    qtd_antes = len(enviar_mock)
    await copiloto.handler(
        polling_mod.parse_mensagem("confirmar reposição 1"), CHAT_ESTOQUISTA, db
    )
    recusa = enviar_mock[qtd_antes]["texto"]
    assert "já confirmada" in recusa or "expirad" in recusa.lower()
    assert "/reposicao" in recusa  # RNF-05: orienta repetir o comando

    pedidos = (await db.execute(
        select(Pedido).where(Pedido.origem == "copiloto_telegram")
    )).scalars().all()
    assert len(pedidos) == 1  # nenhuma confirmação dupla


@pytest.mark.asyncio
async def test_confirmar_reposicao_vendedor_recusa_com_explicacao(
    db, chat_vinculado, enviar_mock
):
    """RF-09: vendedor não confirma reposição → recusa explicando que é papel
    do estoque; nenhum pedido criado; sugestão permanece em cache."""
    matriz = await _matriz(db)
    await _preparar_sugestao(db, matriz)

    await copiloto.handler(polling_mod.parse_mensagem("/reposicao"), CHAT_VINCULADO, db)
    qtd_antes = len(enviar_mock)
    await copiloto.handler(
        polling_mod.parse_mensagem("confirmar reposição 1"), CHAT_VINCULADO, db
    )

    resposta = enviar_mock[qtd_antes]["texto"]
    assert "estoque" in resposta.lower()  # explica o papel do estoque
    assert "rascunho" not in resposta.lower() or "#" not in resposta

    pedido = await db.scalar(select(Pedido).where(Pedido.origem == "copiloto_telegram"))
    assert pedido is None
    # sugestão NÃO é consumida por quem não pode confirmar
    assert copiloto.obter_sugestoes_cache(CHAT_VINCULADO) is not None


@pytest.mark.asyncio
async def test_confirmar_reposicao_usuario_desativado_recusa(
    db, usuarios, enviar_mock, chat_estoquista
):
    """Regressão T-R02: estoquista desativado com vínculo ativo não confirma
    reposição — o caminho da confirmação passa pelo mesmo vínculo válido."""
    matriz = await _matriz(db)
    await _preparar_sugestao(db, matriz)
    usuarios["estoquista"].ativo = False
    await db.commit()

    await copiloto.handler(polling_mod.parse_mensagem("/reposicao"), CHAT_ESTOQUISTA, db)
    qtd_antes = len(enviar_mock)
    await copiloto.handler(
        polling_mod.parse_mensagem("confirmar reposição 1"), CHAT_ESTOQUISTA, db
    )

    resposta = enviar_mock[qtd_antes]["texto"]
    assert "admin" in resposta.lower()  # recusa orientativa, sem dados do sistema
    assert "#" not in resposta  # nenhum pedido criado

    pedido = await db.scalar(select(Pedido).where(Pedido.origem == "copiloto_telegram"))
    assert pedido is None


@pytest.mark.asyncio
async def test_confirmar_reposicao_filial_inativa_recusa(db, usuarios, enviar_mock, chat_estoquista):
    """Achado 7 (T-R03c): confirmação não cria pedido para filial inativa —
    mesma regra do router de pedidos (409 em pedidos.py), com mensagem amigável."""
    matriz = await _matriz(db)
    await _preparar_sugestao(db, matriz)
    filial = await db.get(Filial, usuarios["estoquista"].filial_id)
    filial.ativa = False
    await db.commit()

    await copiloto.handler(polling_mod.parse_mensagem("/reposicao"), CHAT_ESTOQUISTA, db)
    qtd_antes = len(enviar_mock)
    await copiloto.handler(
        polling_mod.parse_mensagem("confirmar reposição 1"), CHAT_ESTOQUISTA, db
    )

    resposta = enviar_mock[qtd_antes]["texto"]
    assert "filial" in resposta.lower() and "inativa" in resposta.lower()
    assert "#" not in resposta  # nenhum pedido criado

    pedido = await db.scalar(select(Pedido).where(Pedido.origem == "copiloto_telegram"))
    assert pedido is None


@pytest.mark.asyncio
async def test_confirmar_reposicao_sem_cache_recusa_pedindo_reposicao(
    db, enviar_mock, chat_estoquista
):
    """RNF-05: cache vazio/expirado → recusa amigável pedindo /reposicao de novo."""
    copiloto._CACHE_REPOSICAO.clear()

    await copiloto.handler(
        polling_mod.parse_mensagem("confirmar reposição 3"), CHAT_ESTOQUISTA, db
    )

    assert len(enviar_mock) == 1
    resposta = enviar_mock[0]["texto"]
    assert "expirad" in resposta.lower() or "confirmada" in resposta.lower()
    assert "/reposicao" in resposta
    pedido = await db.scalar(select(Pedido).where(Pedido.origem == "copiloto_telegram"))
    assert pedido is None


@pytest.mark.asyncio
async def test_confirmar_reposicao_indice_invalido_recusa(db, enviar_mock, chat_estoquista):
    """Índice fora da lista → recusa amigável, nenhum pedido criado."""
    matriz = await _matriz(db)
    await _preparar_sugestao(db, matriz)

    await copiloto.handler(polling_mod.parse_mensagem("/reposicao"), CHAT_ESTOQUISTA, db)
    qtd_antes = len(enviar_mock)
    await copiloto.handler(
        polling_mod.parse_mensagem("confirmar reposição 9"), CHAT_ESTOQUISTA, db
    )

    resposta = enviar_mock[qtd_antes]["texto"]
    assert "9" in resposta
    pedido = await db.scalar(select(Pedido).where(Pedido.origem == "copiloto_telegram"))
    assert pedido is None
    # lista continua em cache para nova tentativa
    assert copiloto.obter_sugestoes_cache(CHAT_ESTOQUISTA) is not None


@pytest.mark.asyncio
async def test_confirmar_forma_curta_funciona_com_cache(db, usuarios, enviar_mock, chat_estoquista):
    """'confirmar <n>' (forma curta) é aceito quando há sugestões em cache."""
    matriz = await _matriz(db)
    await _preparar_sugestao(db, matriz)

    await copiloto.handler(polling_mod.parse_mensagem("/reposicao"), CHAT_ESTOQUISTA, db)
    await copiloto.handler(polling_mod.parse_mensagem("confirmar 1"), CHAT_ESTOQUISTA, db)

    resposta = enviar_mock[1]["texto"]
    assert "#" in resposta
    pedido = await db.scalar(select(Pedido).where(Pedido.origem == "copiloto_telegram"))
    assert pedido is not None
    assert pedido.vendedor_id == usuarios["estoquista"].id


@pytest.mark.asyncio
async def test_confirmar_forma_curta_sem_cache_vai_para_consulta_livre(
    db, chat_vinculado, enviar_mock, sem_llm
):
    """Sem cache, 'confirmar <n>' NÃO é comando: cai no texto livre (não cria pedido)."""
    copiloto._CACHE_REPOSICAO.clear()

    await copiloto.handler(polling_mod.parse_mensagem("confirmar 1"), CHAT_VINCULADO, db)

    resposta = enviar_mock[0]["texto"]
    assert "#" not in resposta  # nenhuma confirmação executada
    assert "só sei responder perguntas sobre" in resposta  # fallback do texto livre
    pedido = await db.scalar(select(Pedido).where(Pedido.origem == "copiloto_telegram"))
    assert pedido is None


@pytest.mark.asyncio
async def test_confirmar_sugestao_sem_quantidade_recusa(db, usuarios, enviar_mock, chat_estoquista):
    """Sugestão sem quantidade sugerida (sugerido=0) → recusa, nenhum pedido."""
    matriz = await _matriz(db)
    copiloto._CACHE_REPOSICAO.clear()
    await _produto_com_estoque(db, matriz, "SEM-01", "Produto sem consumo", 2, 10, saidas=0)

    await copiloto.handler(polling_mod.parse_mensagem("/reposicao"), CHAT_ESTOQUISTA, db)
    qtd_antes = len(enviar_mock)
    await copiloto.handler(
        polling_mod.parse_mensagem("confirmar reposição 1"), CHAT_ESTOQUISTA, db
    )

    resposta = enviar_mock[qtd_antes]["texto"]
    assert "quantidade" in resposta.lower() or "sugest" in resposta.lower()
    pedido = await db.scalar(select(Pedido).where(Pedido.origem == "copiloto_telegram"))
    assert pedido is None


# ---------------------------------------------------------------------------
# T-R04 — Endpoint de sugestões de reposição (Achado 4, RF-07 emendado)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_endpoint_sugestoes_200_com_dados_coerentes(cliente_http, headers, db, usuarios):
    """T-R04: admin/estoquista recebe 200 com produto, filial, estoque, consumo
    médio, sugestão e urgência coerentes com os dados (RF-07 emendado)."""
    matriz = await _matriz(db)
    est = usuarios["estoquista"]
    est.filial_id = matriz.id
    await db.commit()

    await _produto_com_estoque(db, matriz, "REP-01", "Cabo HDMI", estoque=4, minimo=10, saidas=60)
    await db.commit()
    copiloto._CACHE_REPOSICAO.clear()

    resp = await cliente_http.get(
        "/mensageria/reposicao/sugestoes", headers=headers("estoquista")
    )
    assert resp.status_code == 200, resp.text
    dados = resp.json()
    assert dados["filial_id"] == matriz.id
    assert dados["filial"] == matriz.nome

    assert len(dados["sugestoes"]) == 1
    item = dados["sugestoes"][0]
    assert item["produto_id"] > 0
    assert item["produto"] == "Cabo HDMI"
    assert item["sku"] == "REP-01"
    assert item["filial_id"] == matriz.id
    assert item["estoque_atual"] == 4
    assert item["minimo"] == 10
    assert item["consumo_medio"] == pytest.approx(1.0)  # 60 saídas / 60 dias
    assert item["sugerido"] == 10  # ceil(1,0 × 14 − 4)
    assert item["urgencia"] == "critico"  # cobertura de 4 dias < 7


@pytest.mark.asyncio
async def test_endpoint_sugestoes_escopo_filial(cliente_http, headers, db, usuarios, segunda_filial):
    """T-R04: o endpoint vê a filial do usuário (padrão dos routers) — estoque
    em falta em OUTRA filial não vira sugestão aqui."""
    matriz = await _matriz(db)
    est = usuarios["estoquista"]
    est.filial_id = matriz.id
    await db.commit()

    await _produto_com_estoque(db, matriz, "REP-02", "Teclado numérico", estoque=0, minimo=5)
    await _produto_com_estoque(db, segunda_filial, "REP-03", "Monitor 24\"", estoque=0, minimo=5)
    await db.commit()
    copiloto._CACHE_REPOSICAO.clear()

    resp = await cliente_http.get(
        "/mensageria/reposicao/sugestoes", headers=headers("estoquista")
    )
    assert resp.status_code == 200
    dados = resp.json()
    assert dados["filial_id"] == matriz.id
    skus = [s["sku"] for s in dados["sugestoes"]]
    assert "REP-02" in skus
    assert "REP-03" not in skus  # outra filial: fora do escopo

    # admin também acessa (mesma filial dele)
    admin = usuarios["admin"]
    admin.filial_id = matriz.id
    await db.commit()
    resp_admin = await cliente_http.get(
        "/mensageria/reposicao/sugestoes", headers=headers("admin")
    )
    assert resp_admin.status_code == 200
    assert any(s["sku"] == "REP-02" for s in resp_admin.json()["sugestoes"])


@pytest.mark.asyncio
async def test_endpoint_sugestoes_vendedor_403(cliente_http, headers, db, usuarios):
    """T-R04: vendedor não tem permissão → 403 (somente admin/estoquista)."""
    matriz = await _matriz(db)
    await _produto_com_estoque(db, matriz, "REP-04", "Mouse", estoque=0, minimo=5)
    await db.commit()

    resp = await cliente_http.get(
        "/mensageria/reposicao/sugestoes", headers=headers("vendedor")
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_endpoint_sugestoes_sem_autenticacao_401(cliente_http, db):
    """T-R04: sem token → 401."""
    resp = await cliente_http.get("/mensageria/reposicao/sugestoes")
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# T-R05 — Idempotência persistida do polling (Achado 8)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_restart_nao_reprocessa_update_ja_confirmado(db, engine, usuarios):
    """T-R05: o update_id confirmado é persistido no banco; um "restart"
    (poller novo) carrega o offset salvo e NÃO reprocessa o mesmo update."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.models import ConfiguracaoEmpresa

    recebidas: list[str] = []

    async def handler(mensagem, chat_id, sessao):
        recebidas.append(mensagem["texto"])

    update = {"update_id": 77, "message": {"message_id": 1, "text": "/estoque MOT-0450", "chat": {"id": 42}}}
    fabrica = async_sessionmaker(engine)

    # "primeira vida": processa e confirma (offset vai para o banco)
    poller1 = polling.TelegramPoller(handler=handler, fabrica_db=fabrica)
    await poller1.processar_updates([update])
    assert recebidas == ["/estoque MOT-0450"]

    cfg = await db.get(ConfiguracaoEmpresa, 1)
    assert cfg is not None
    assert cfg.telegram_ultimo_update_id == 77

    # "restart": poller novo (cache em memória vazio) carrega o offset do banco
    poller2 = polling.TelegramPoller(handler=handler, fabrica_db=fabrica)
    assert await poller2.carregar_offset() == 78  # último confirmado + 1

    await poller2.processar_updates([update])  # mesmo update_id de antes
    assert recebidas == ["/estoque MOT-0450"]  # não reprocessou

    # update mais antigo que o offset salvo também é ignorado
    antigo = {"update_id": 76, "message": {"message_id": 2, "text": "/ajuda", "chat": {"id": 42}}}
    await poller2.processar_updates([antigo])
    assert recebidas == ["/estoque MOT-0450"]

    # update NOVO continua sendo processado e avança o offset persistido
    novo = {"update_id": 90, "message": {"message_id": 3, "text": "/pedidos 1", "chat": {"id": 42}}}
    await poller2.processar_updates([novo])
    assert recebidas == ["/estoque MOT-0450", "/pedidos 1"]
    db.expire_all()
    cfg = await db.get(ConfiguracaoEmpresa, 1)
    assert cfg.telegram_ultimo_update_id == 90


@pytest.mark.asyncio
async def test_carregar_offset_sem_config_nao_quebra(db, engine):
    """T-R05: sem linha de configuração (banco zerado), carregar_offset devolve
    0 e o polling começa do início — degrada, não quebra (constitution nº 7)."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    poller = polling.TelegramPoller(fabrica_db=async_sessionmaker(engine))
    assert await poller.carregar_offset() == 0


# ---------------------------------------------------------------------------
# T-R06 — Fuso do resumo diário: America/Sao_Paulo (decisão D4)
# ---------------------------------------------------------------------------


def test_fuso_resumo_default_e_sao_paulo():
    """T-R06: FUSO_RESUMO padrão é America/Sao_Paulo (override via env)."""
    assert resumo.FUSO_RESUMO.key == "America/Sao_Paulo"


@pytest.mark.asyncio
async def test_resumo_horario_local_dispara_08h_brt_nao_08h_utc(db, usuarios, resumo_enviar_mock, monkeypatch):
    """T-R06 (D4): horario_resumo "08:00" dispara quando o relógio UTC está às
    11:00 (08:00 BRT, fora do horário de verão) e NÃO às 08:00 UTC (05:00 BRT)."""
    db.add(VinculoTelegram(usuario_id=usuarios["vendedor"].id, chat_id="555", horario_resumo="08:00"))
    await db.commit()

    # 08:00 UTC = 05:00 BRT → horário ainda não venceu
    monkeypatch.setattr(
        resumo, "agora_utc", lambda: datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc)
    )
    assert await resumo.enviar_resumos(db) == 0
    assert resumo_enviar_mock == []

    # 11:00 UTC = 08:00 BRT → venceu: envia
    monkeypatch.setattr(
        resumo, "agora_utc", lambda: datetime(2026, 12, 14, 11, 0, tzinfo=timezone.utc)
    )
    assert await resumo.enviar_resumos(db) == 1
    assert len(resumo_enviar_mock) == 1

    vinculo = await db.scalar(select(VinculoTelegram).where(VinculoTelegram.chat_id == "555"))
    assert vinculo.ultimo_resumo_enviado == date(2026, 12, 14)  # data LOCAL (14/12 no Brasil)


@pytest.mark.asyncio
async def test_resumo_uma_vez_por_dia_local_nao_utc(db, usuarios, resumo_enviar_mock, monkeypatch):
    """T-R06: "uma vez por dia" passa a ser por dia LOCAL — virar o dia UTC
    (00:30 UTC = 21:30 BRT do mesmo dia) NÃO reenvia; o novo dia local sim."""
    db.add(VinculoTelegram(usuario_id=usuarios["vendedor"].id, chat_id="556", horario_resumo="08:00"))
    await db.commit()

    # 11:00 UTC = 08:00 BRT de 14/12 → envia
    monkeypatch.setattr(
        resumo, "agora_utc", lambda: datetime(2026, 12, 14, 11, 0, tzinfo=timezone.utc)
    )
    assert await resumo.enviar_resumos(db) == 1

    # 00:30 UTC de 15/12 = 21:30 BRT de 14/12 → MESMO dia local: não reenvia
    monkeypatch.setattr(
        resumo, "agora_utc", lambda: datetime(2026, 12, 15, 0, 30, tzinfo=timezone.utc)
    )
    assert await resumo.enviar_resumos(db) == 0
    assert len(resumo_enviar_mock) == 1

    # 11:00 UTC de 15/12 = 08:00 BRT de 15/12 → novo dia local: reenvia
    monkeypatch.setattr(
        resumo, "agora_utc", lambda: datetime(2026, 12, 15, 11, 0, tzinfo=timezone.utc)
    )
    assert await resumo.enviar_resumos(db) == 1
    assert len(resumo_enviar_mock) == 2
