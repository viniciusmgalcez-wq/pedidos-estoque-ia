from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria
from app import auth as auth_service
from app.auth import exige_perfil
from app.database import get_db
from app.models import ConfiguracaoEmpresa, Filial, Perfil, Usuario, VinculoTelegram
from app.schemas.auth import UsuarioCriacao, UsuarioSaida
from app.filiais_svc import garantir_matriz
from app.mensageria import telegram
from app.schemas.configuracao import (
    ConfiguracaoAtualizacao,
    ConfiguracaoSaida,
    UsuarioAtualizacao,
    VinculoHorarioAtualizacao,
    VinculoTelegramCriacao,
    VinculoTelegramCriadoSaida,
    VinculoTelegramSaida,
)
from app.security import cliente_ip

router = APIRouter(prefix="/configuracoes", tags=["configuracoes"])


async def _obter_ou_criar(db: AsyncSession) -> ConfiguracaoEmpresa:
    cfg = await db.get(ConfiguracaoEmpresa, 1)
    if cfg is None:
        cfg = ConfiguracaoEmpresa(id=1)
        db.add(cfg)
        await db.commit()
        await db.refresh(cfg)
    return cfg


def _cfg_saida(cfg: ConfiguracaoEmpresa) -> ConfiguracaoSaida:
    return ConfiguracaoSaida(
        empresa_nome=cfg.empresa_nome,
        unidade_nome=cfg.unidade_nome,
        alertas_estoque=cfg.alertas_estoque,
        exigir_confirmacao_cancelamento=cfg.exigir_confirmacao_cancelamento,
        telegram_alertas_estoque=cfg.telegram_alertas_estoque,
        telegram_alertas_pedidos=cfg.telegram_alertas_pedidos,
        telegram_configurado=telegram.telegram_configurado(),
    )


async def _contar_admins_ativos(db: AsyncSession) -> int:
    stmt = select(func.count()).select_from(Usuario).where(
        Usuario.perfil == Perfil.admin,
        Usuario.ativo.is_(True),
    )
    return int((await db.execute(stmt)).scalar_one())


@router.get("", response_model=ConfiguracaoSaida)
async def ler(
    _: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    return _cfg_saida(await _obter_ou_criar(db))


@router.patch("", response_model=ConfiguracaoSaida)
async def atualizar(
    dados: ConfiguracaoAtualizacao,
    request: Request,
    usuario: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    cfg = await _obter_ou_criar(db)
    mudancas = dados.model_dump(exclude_unset=True)
    for campo, valor in mudancas.items():
        setattr(cfg, campo, valor)
    await db.commit()
    await db.refresh(cfg)
    await auditoria.registrar(
        db,
        acao="config.atualizar",
        recurso="configuracoes_empresa",
        recurso_id=1,
        detalhe=", ".join(mudancas.keys()),
        ip=cliente_ip(request),
        usuario_id=usuario.id,
    )
    return _cfg_saida(cfg)


@router.get("/usuarios", response_model=list[UsuarioSaida])
async def listar_usuarios(
    _: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Usuario).order_by(Usuario.nome)
    return (await db.execute(stmt)).scalars().all()


@router.post("/usuarios", response_model=UsuarioSaida, status_code=201)
async def criar_usuario(
    dados: UsuarioCriacao,
    request: Request,
    admin: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    if dados.perfil not in (p.value for p in Perfil):
        raise HTTPException(status_code=422, detail="Perfil inválido (admin | vendedor | estoquista)")
    existe = await db.execute(select(Usuario).where(Usuario.email == dados.email))
    if existe.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail=f"Email '{dados.email}' já cadastrado")
    matriz = await garantir_matriz(db)
    filial_id = dados.filial_id or matriz.id
    if await db.get(Filial, filial_id) is None:
        raise HTTPException(status_code=404, detail="Filial não encontrada")
    novo = Usuario(
        nome=dados.nome.strip(),
        email=str(dados.email).lower(),
        senha_hash=auth_service.hash_senha(dados.senha),
        perfil=Perfil(dados.perfil),
        filial_id=filial_id,
    )
    db.add(novo)
    await db.commit()
    await db.refresh(novo)
    await auditoria.registrar(
        db,
        acao="usuario.criar",
        recurso="usuarios",
        recurso_id=novo.id,
        detalhe=f"perfil={novo.perfil.value}",
        ip=cliente_ip(request),
        usuario_id=admin.id,
    )
    return novo


@router.patch("/usuarios/{usuario_id}", response_model=UsuarioSaida)
async def atualizar_usuario(
    usuario_id: int,
    dados: UsuarioAtualizacao,
    request: Request,
    admin: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    alvo = await db.get(Usuario, usuario_id)
    if alvo is None:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    if alvo.id == admin.id and dados.ativo is False:
        raise HTTPException(status_code=409, detail="Não é possível desativar a si mesmo")

    mudancas = dados.model_dump(exclude_unset=True)
    senha_nova = mudancas.pop("senha", None)

    # Protege o último admin ativo
    virando_nao_admin = (
        "perfil" in mudancas
        and mudancas["perfil"] != Perfil.admin.value
        and alvo.perfil == Perfil.admin
        and alvo.ativo
    )
    desativando_admin = dados.ativo is False and alvo.perfil == Perfil.admin and alvo.ativo
    if virando_nao_admin or desativando_admin:
        if await _contar_admins_ativos(db) <= 1:
            raise HTTPException(
                status_code=409,
                detail="Não é possível remover ou desativar o último administrador ativo",
            )

    if "perfil" in mudancas:
        if mudancas["perfil"] not in (p.value for p in Perfil):
            raise HTTPException(status_code=422, detail="Perfil inválido")
        alvo.perfil = Perfil(mudancas.pop("perfil"))

    if "filial_id" in mudancas and mudancas["filial_id"] is not None:
        if await db.get(Filial, mudancas["filial_id"]) is None:
            raise HTTPException(status_code=404, detail="Filial não encontrada")

    if senha_nova is not None:
        alvo.senha_hash = auth_service.hash_senha(senha_nova)

    for campo, valor in mudancas.items():
        setattr(alvo, campo, valor)

    await db.commit()
    await db.refresh(alvo)
    campos = list(dados.model_dump(exclude_unset=True).keys())
    await auditoria.registrar(
        db,
        acao="usuario.atualizar",
        recurso="usuarios",
        recurso_id=alvo.id,
        detalhe=f"campos={campos}",
        ip=cliente_ip(request),
        usuario_id=admin.id,
    )
    return alvo


# ---------------------------------------------------------------------------
# Vínculos de Telegram (RF-01) — chat sempre mascarado (constitution nº 6)
# ---------------------------------------------------------------------------


async def _criar_vinculo(
    db: AsyncSession,
    *,
    usuario_id: int,
    chat_id: str,
) -> tuple[VinculoTelegram, bool, str]:
    """Cria o vínculo e dispara a mensagem de teste. Retorna (vínculo, teste_enviado, detalhe)."""
    vinculo = VinculoTelegram(usuario_id=usuario_id, chat_id=chat_id)
    db.add(vinculo)
    await db.commit()
    await db.refresh(vinculo)
    teste_ok, teste_detalhe = await telegram.enviar_teste_vinculo(db, chat_id)
    return vinculo, teste_ok, teste_detalhe


@router.get("/telegram/vinculos", response_model=list[VinculoTelegramSaida])
async def listar_vinculos(
    _: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(VinculoTelegram).order_by(VinculoTelegram.id)
    return [telegram.vinculo_saida(v) for v in (await db.execute(stmt)).scalars().all()]


@router.post("/telegram/vinculos", response_model=VinculoTelegramCriadoSaida, status_code=201)
async def criar_vinculo(
    dados: VinculoTelegramCriacao,
    request: Request,
    admin: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    alvo = await db.get(Usuario, dados.usuario_id)
    if alvo is None:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")

    chat_id = dados.chat_id.strip()
    vinculo_usuario = await db.scalar(select(VinculoTelegram).where(VinculoTelegram.usuario_id == alvo.id))
    if vinculo_usuario is not None:
        raise HTTPException(status_code=409, detail="Este usuário já possui um vínculo de Telegram")
    vinculo_chat = await db.scalar(select(VinculoTelegram).where(VinculoTelegram.chat_id == chat_id))
    if vinculo_chat is not None:
        raise HTTPException(status_code=409, detail="Este chat já está vinculado a outro usuário")

    vinculo, teste_ok, teste_detalhe = await _criar_vinculo(db, usuario_id=alvo.id, chat_id=chat_id)
    await auditoria.registrar(
        db,
        acao="telegram.vinculo_criar",
        recurso="vinculos_telegram",
        recurso_id=vinculo.id,
        detalhe=(
            f"usuario_id={alvo.id} chat={telegram.mascarar_chat(chat_id)} "
            f"teste={'ok' if teste_ok else 'falhou: ' + teste_detalhe[:120]}"
        ),
        ip=cliente_ip(request),
        usuario_id=admin.id,
    )
    saida = telegram.vinculo_saida(vinculo).model_dump()
    return VinculoTelegramCriadoSaida(**saida, teste_enviado=teste_ok, teste_detalhe=teste_detalhe)


@router.patch("/telegram/vinculos/{vinculo_id}", response_model=VinculoTelegramSaida)
async def atualizar_horario_vinculo(
    vinculo_id: int,
    dados: VinculoHorarioAtualizacao,
    request: Request,
    admin: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    vinculo = await db.get(VinculoTelegram, vinculo_id)
    if vinculo is None:
        raise HTTPException(status_code=404, detail="Vínculo não encontrado")
    vinculo.horario_resumo = dados.horario_resumo
    await db.commit()
    await db.refresh(vinculo)
    await auditoria.registrar(
        db,
        acao="telegram.vinculo_horario",
        recurso="vinculos_telegram",
        recurso_id=vinculo.id,
        detalhe=f"horario_resumo={dados.horario_resumo}",
        ip=cliente_ip(request),
        usuario_id=admin.id,
    )
    return telegram.vinculo_saida(vinculo)


@router.delete("/telegram/vinculos/{vinculo_id}", status_code=204)
async def remover_vinculo(
    vinculo_id: int,
    request: Request,
    admin: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    vinculo = await db.get(VinculoTelegram, vinculo_id)
    if vinculo is None:
        raise HTTPException(status_code=404, detail="Vínculo não encontrado")
    detalhe = f"usuario_id={vinculo.usuario_id} chat={telegram.mascarar_chat(vinculo.chat_id)}"
    await db.delete(vinculo)
    await db.commit()
    await auditoria.registrar(
        db,
        acao="telegram.vinculo_remover",
        recurso="vinculos_telegram",
        recurso_id=vinculo_id,
        detalhe=detalhe,
        ip=cliente_ip(request),
        usuario_id=admin.id,
    )
    return None


@router.post("/telegram/resumo-teste")
async def resumo_teste(
    request: Request,
    admin: Usuario = Depends(exige_perfil(Perfil.admin)),
    db: AsyncSession = Depends(get_db),
):
    """RF-10: gera e envia IMEDIATAMENTE o resumo diário do próprio admin,
    para observação manual (texto por regras, sem LLM — RNF-01).

    Degrada (constitution nº 7): sem vínculo ativo ou falha de envio responde
    200 com enviado=false e o motivo (chat nunca exposto por inteiro)."""
    from app.mensageria import resumo as resumo_svc

    texto = await resumo_svc.gerar_resumo(db, admin)
    ok, motivo = await telegram.enviar_para_usuario(db, admin.id, texto)
    await auditoria.registrar(
        db,
        acao="telegram.resumo_teste",
        recurso="vinculos_telegram",
        detalhe=f"usuario_id={admin.id} {'ok' if ok else 'falhou: ' + motivo[:120]}",
        ip=cliente_ip(request),
        usuario_id=admin.id,
    )
    return {"enviado": ok, "detalhe": motivo, "texto": texto}
