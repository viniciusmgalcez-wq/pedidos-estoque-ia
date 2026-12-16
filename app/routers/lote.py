"""Importação em lote de entradas de estoque (RF-11).

O CSV vem via upload; a filial destino vem do contexto do usuário
(X-Filial-Id ou padrão do projeto, mesma regra dos routers existentes).
A gravação passa pelo mesmo fluxo de movimentação de produtos.py:
atualiza estoques_filial via estoque_svc, cria MovimentacaoEstoque com
origem_tipo="importacao" e sincroniza o agregado do produto.
"""

from __future__ import annotations

import csv
import io
import logging

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria, estoque_svc
from app.auth import exige_perfil
from app.database import get_db
from app.filiais_svc import garantir_matriz
from app.models import Filial, MovimentacaoEstoque, Perfil, Produto, TipoMovimentacao, Usuario
from app.schemas.lote import ErroLinha, LoteEntradasRelatorio
from app.security import cliente_ip

log = logging.getLogger("lote")

router = APIRouter(prefix="/lote", tags=["lote"])

MAX_LINHAS = 1000
COLUNAS = ("sku", "quantidade", "observacao")


def _decodificar(conteudo: bytes) -> str:
    """UTF-8 com fallback Latin-1."""
    try:
        return conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        return conteudo.decode("latin-1")


def _sniff_separador(texto: str) -> str:
    """Escolhe ';' ou ',' pelo que aparecer mais nas primeiras linhas."""
    amostra = "\n".join(texto.splitlines()[:5])
    if amostra.count(";") > amostra.count(","):
        return ";"
    return ","


def _ler_csv(conteudo: bytes) -> list[list[str]]:
    """Devolve as linhas do CSV (listas de células), sem o cabeçalho."""
    texto = _decodificar(conteudo)
    separador = _sniff_separador(texto)
    leitor = csv.reader(io.StringIO(texto), delimiter=separador)
    linhas = [[cel.strip() for cel in linha] for linha in leitor if any(cel.strip() for cel in linha)]
    if linhas:
        cabecalho = [cel.lower() for cel in linhas[0]]
        if cabecalho[:1] == ["sku"] or all(c in cabecalho for c in ("sku", "quantidade")):
            linhas = linhas[1:]
    return linhas


async def _filial_do_lote(
    db: AsyncSession,
    filial_id: int | None,
    x_filial_id: int | None,
    usuario: Usuario,
) -> Filial | None:
    """Mesma resolução de contexto dos routers; devolve None se inacessível."""
    try:
        matriz = await garantir_matriz(db)
        escolhida = filial_id or x_filial_id or usuario.filial_id or matriz.id
        filial = await db.get(Filial, escolhida)
        if filial is None or not filial.ativa:
            return None
        return filial
    except Exception:
        log.exception("Falha ao resolver filial do lote")
        return None


def _validar_linha(
    numero: int,
    celulas: list[str],
    produtos_por_sku: dict[str, Produto],
) -> tuple[str, int] | ErroLinha:
    """Valida uma linha; devolve (sku, quantidade) ou o erro da linha."""
    if len(celulas) < 2:
        return ErroLinha(linha=numero, motivo="colunas insuficientes: esperado sku,quantidade[,observacao]")
    sku, quantidade_txt = celulas[0], celulas[1]
    if not sku:
        return ErroLinha(linha=numero, motivo="sku vazio")
    if sku not in produtos_por_sku:
        return ErroLinha(linha=numero, motivo=f"SKU '{sku}' não existe no catálogo")
    try:
        quantidade = int(quantidade_txt)
    except ValueError:
        return ErroLinha(linha=numero, motivo=f"quantidade '{quantidade_txt}' não é um inteiro")
    if quantidade <= 0:
        return ErroLinha(linha=numero, motivo=f"quantidade {quantidade} deve ser maior que zero")
    return (sku, quantidade)


def _processar(
    linhas: list[list[str]],
    produtos_por_sku: dict[str, Produto],
) -> tuple[list[ErroLinha], list[tuple[int, str, int]]]:
    """Validação linha a linha; erro em uma linha não trava o lote."""
    erros: list[ErroLinha] = []
    validas: list[tuple[int, str, int]] = []  # (linha, sku, quantidade)
    for indice, celulas in enumerate(linhas, start=1):
        resultado = _validar_linha(indice, celulas, produtos_por_sku)
        if isinstance(resultado, ErroLinha):
            erros.append(resultado)
        else:
            validas.append((indice, resultado[0], resultado[1]))
    return erros, validas


async def _produtos_por_sku(db: AsyncSession, skus: set[str]) -> dict[str, Produto]:
    if not skus:
        return {}
    encontrados = (
        await db.execute(select(Produto).where(Produto.sku.in_(skus)))
    ).scalars().all()
    return {p.sku: p for p in encontrados}


def _recusar_acima_do_limite(linhas: list[list[str]]) -> None:
    if len(linhas) > MAX_LINHAS:
        raise HTTPException(
            status_code=400,
            detail=f"Arquivo com {len(linhas)} linhas: o limite é {MAX_LINHAS} por importação",
        )


@router.post("/entradas/preview", response_model=LoteEntradasRelatorio)
async def preview_entradas(
    filial_id: int | None = Query(default=None),
    x_filial_id: int | None = Header(default=None, alias="X-Filial-Id"),
    usuario: Usuario = Depends(exige_perfil(Perfil.admin, Perfil.estoquista)),
    db: AsyncSession = Depends(get_db),
    arquivo: UploadFile = File(...),
) -> LoteEntradasRelatorio:
    """Valida o CSV inteiro e devolve o relatório — NÃO grava nada."""
    linhas = _ler_csv(await arquivo.read())
    _recusar_acima_do_limite(linhas)

    filial = await _filial_do_lote(db, filial_id, x_filial_id, usuario)
    if filial is None:
        return LoteEntradasRelatorio(
            processadas=len(linhas),
            validas=0,
            rejeitadas=len(linhas),
            erros=[ErroLinha(linha=i, motivo="filial inacessível para o usuário") for i in range(1, len(linhas) + 1)],
        )

    erros, validas = _processar(linhas, await _produtos_por_sku(db, {l[0] for l in linhas}))
    return LoteEntradasRelatorio(
        processadas=len(linhas),
        validas=len(validas),
        gravadas=0,
        rejeitadas=len(erros),
        erros=erros,
    )


@router.post("/entradas/confirmar", response_model=LoteEntradasRelatorio)
async def confirmar_entradas(
    request: Request,
    filial_id: int | None = Query(default=None),
    x_filial_id: int | None = Header(default=None, alias="X-Filial-Id"),
    usuario: Usuario = Depends(exige_perfil(Perfil.admin, Perfil.estoquista)),
    db: AsyncSession = Depends(get_db),
    arquivo: UploadFile = File(...),
) -> LoteEntradasRelatorio:
    """Grava as linhas válidas pelo fluxo de movimentação e audita o lote."""
    linhas = _ler_csv(await arquivo.read())
    _recusar_acima_do_limite(linhas)

    filial = await _filial_do_lote(db, filial_id, x_filial_id, usuario)
    if filial is None:
        return LoteEntradasRelatorio(
            processadas=len(linhas),
            validas=0,
            rejeitadas=len(linhas),
            erros=[ErroLinha(linha=i, motivo="filial inacessível para o usuário") for i in range(1, len(linhas) + 1)],
        )

    catalogo = await _produtos_por_sku(db, {l[0] for l in linhas})
    erros, validas = _processar(linhas, catalogo)

    # Mesma lógica de produtos.movimentar (tipo=entrada), acumulando saldo
    # por produto dentro do lote antes de sincronizar o agregado.
    saldo_por_produto: dict[int, int] = {}
    for _, sku, quantidade in validas:
        produto = catalogo[sku]
        estoque = await estoque_svc.obter_ou_criar_estoque(db, produto_id=produto.id, filial_id=filial.id)
        estoque.estoque_atual += quantidade
        saldo_por_produto[produto.id] = estoque.estoque_atual
        db.add(
            MovimentacaoEstoque(
                produto_id=produto.id,
                filial_id=filial.id,
                tipo=TipoMovimentacao.entrada,
                quantidade=quantidade,
                saldo_apos=estoque.estoque_atual,
                origem_tipo="importacao",
                usuario_id=usuario.id,
            )
        )
    for produto_id in saldo_por_produto:
        await estoque_svc.sincronizar_produto_agregado(db, produto_id)
    await db.commit()

    relatorio = LoteEntradasRelatorio(
        processadas=len(linhas),
        validas=len(validas),
        gravadas=len(validas),
        rejeitadas=len(erros),
        erros=erros,
    )
    await auditoria.registrar(
        db,
        acao="lote.importar_entradas",
        recurso="lote",
        detalhe=(
            f"processadas={relatorio.processadas} gravadas={relatorio.gravadas} "
            f"rejeitadas={relatorio.rejeitadas} filial={filial.codigo}"
        ),
        ip=cliente_ip(request),
        usuario_id=usuario.id,
    )
    return relatorio
