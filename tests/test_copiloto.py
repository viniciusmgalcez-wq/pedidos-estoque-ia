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
