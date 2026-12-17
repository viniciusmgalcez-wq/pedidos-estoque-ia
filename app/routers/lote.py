"""Importação em lote de entradas de estoque (RF-11) e de pedidos (RF-12).

O CSV vem via upload; a filial destino vem do contexto do usuário
(X-Filial-Id ou padrão do projeto, mesma regra dos routers existentes).
A gravação passa pelos mesmos fluxos dos routers produtos.py e pedidos.py:
- entradas: atualiza estoques_filial via estoque_svc, cria MovimentacaoEstoque
  com origem_tipo="importacao" e sincroniza o agregado do produto;
- pedidos: preço sempre do banco, cliente por documento (busca exata), pedido
  com estoque suficiente em TODAS as linhas nasce confirmado pela baixa
  atômica (baixar_estoque_atomico) com MovimentacaoEstoque
  origem_tipo="importacao"; sem estoque nasce rascunho com motivo no
  relatório; pedidos recebem origem="importacao".
"""

from __future__ import annotations

import csv
import io
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import auditoria, estoque_svc
from app.auth import exige_perfil
from app.database import get_db
from app.filiais_svc import garantir_matriz
from app.models import (
    Cliente,
    EstoqueFilial,
    Filial,
    ItemPedido,
    MovimentacaoEstoque,
    Pedido,
    Perfil,
    Produto,
    StatusPedido,
    TipoMovimentacao,
    Usuario,
)
from app.schemas.lote import (
    ErroLinha,
    LoteEntradasRelatorio,
    LotePedidosRelatorio,
    PedidoLoteRelatorio,
)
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


def _ler_csv(conteudo: bytes) -> list[tuple[int, list[str]]]:
    """Devolve as linhas do CSV (sem o cabeçalho) com o NÚMERO FÍSICO da linha
    no arquivo (1-based) — T-R03a: cabeçalho e linhas em branco contam no
    índice, para o relatório apontar a linha que o usuário vê no arquivo."""
    texto = _decodificar(conteudo)
    separador = _sniff_separador(texto)
    leitor = csv.reader(io.StringIO(texto), delimiter=separador)
    linhas: list[tuple[int, list[str]]] = []
    for linha in leitor:
        celulas = [cel.strip() for cel in linha]
        if not any(celulas):
            continue
        # leitor.line_num = linha física do arquivo em que a linha termina
        linhas.append((leitor.line_num, celulas))
    if linhas:
        cabecalho = [cel.lower() for cel in linhas[0][1]]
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
    linhas: list[tuple[int, list[str]]],
    produtos_por_sku: dict[str, Produto],
) -> tuple[list[ErroLinha], list[tuple[int, str, int]]]:
    """Validação linha a linha; erro em uma linha não trava o lote."""
    erros: list[ErroLinha] = []
    validas: list[tuple[int, str, int]] = []  # (linha, sku, quantidade)
    for numero, celulas in linhas:
        resultado = _validar_linha(numero, celulas, produtos_por_sku)
        if isinstance(resultado, ErroLinha):
            erros.append(resultado)
        else:
            validas.append((numero, resultado[0], resultado[1]))
    return erros, validas


async def _produtos_por_sku(db: AsyncSession, skus: set[str]) -> dict[str, Produto]:
    if not skus:
        return {}
    encontrados = (
        await db.execute(select(Produto).where(Produto.sku.in_(skus)))
    ).scalars().all()
    return {p.sku: p for p in encontrados}


def _recusar_acima_do_limite(linhas: list[tuple[int, list[str]]]) -> None:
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
            erros=[ErroLinha(linha=numero, motivo="filial inacessível para o usuário") for numero, _ in linhas],
        )

    erros, validas = _processar(linhas, await _produtos_por_sku(db, {celulas[0] for _, celulas in linhas}))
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
            erros=[ErroLinha(linha=numero, motivo="filial inacessível para o usuário") for numero, _ in linhas],
        )

    catalogo = await _produtos_por_sku(db, {celulas[0] for _, celulas in linhas})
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


# --------------------------------------------------------------------------
# Lote de pedidos (RF-12 / RF-13 / RF-15)
# --------------------------------------------------------------------------

FORMATO_PEDIDOS = (
    "CSV com colunas cliente_documento,sku,quantidade. Linhas consecutivas com o "
    "mesmo cliente_documento formam um pedido (busca exata em clientes.documento); "
    "SKUs repetidos dentro do mesmo pedido têm as quantidades somadas. O preço vem "
    "sempre do banco; pedido com estoque suficiente em todas as linhas nasce "
    "confirmado, caso contrário nasce rascunho com o motivo no relatório."
)


class _EstoqueInsuficiente(Exception):
    """Sinal interno para desfazer o savepoint de um pedido que não pôde ser baixado."""

    def __init__(self, sku: str):
        self.sku = sku


def _validar_linha_pedido(
    numero: int,
    celulas: list[str],
    clientes_por_doc: dict[str, Cliente],
    produtos_por_sku: dict[str, Produto],
) -> tuple[str, str, int] | ErroLinha:
    """Valida uma linha do CSV de pedidos; devolve (documento, sku, quantidade) ou o erro."""
    if len(celulas) < 3:
        return ErroLinha(
            linha=numero, motivo="colunas insuficientes: esperado cliente_documento,sku,quantidade"
        )
    documento, sku, quantidade_txt = celulas[0], celulas[1], celulas[2]
    if not documento:
        return ErroLinha(linha=numero, motivo="cliente_documento vazio")
    if documento not in clientes_por_doc:
        return ErroLinha(linha=numero, motivo=f"cliente '{documento}' não existe no cadastro")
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
    return (documento, sku, quantidade)


def _agrupar_pedidos(
    linhas: list[tuple[int, list[str]]],
    clientes_por_doc: dict[str, Cliente],
    produtos_por_sku: dict[str, Produto],
) -> tuple[list[ErroLinha], list[dict]]:
    """Valida linha a linha e agrupa linhas consecutivas de mesmo documento.

    Cada grupo carrega as quantidades somadas por SKU. Erro em uma linha é
    reportado, mas não trava o lote nem o pedido das demais linhas.
    """
    erros: list[ErroLinha] = []
    grupos: list[dict] = []  # {documento, linha_inicial, linhas, itens: {sku: qtd}}
    for numero, celulas in linhas:
        resultado = _validar_linha_pedido(numero, celulas, clientes_por_doc, produtos_por_sku)
        if isinstance(resultado, ErroLinha):
            erros.append(resultado)
            continue
        documento, sku, quantidade = resultado
        if not grupos or grupos[-1]["documento"] != documento:
            grupos.append({"documento": documento, "linha_inicial": numero, "linhas": 0, "itens": {}})
        grupo = grupos[-1]
        grupo["linhas"] += 1
        grupo["itens"][sku] = grupo["itens"].get(sku, 0) + quantidade
    return erros, grupos


async def _clientes_por_documento(db: AsyncSession, documentos: set[str]) -> dict[str, Cliente]:
    if not documentos:
        return {}
    encontrados = (
        await db.execute(select(Cliente).where(Cliente.documento.in_(documentos)))
    ).scalars().all()
    return {c.documento: c for c in encontrados}


async def _saldos_filial(db: AsyncSession, produto_ids: set[int], filial_id: int) -> dict[int, int]:
    """Saldo atual (fonte de verdade estoques_filial) sem criar linhas; ausente = 0."""
    if not produto_ids:
        return {}
    linhas = (
        await db.execute(
            select(EstoqueFilial).where(
                EstoqueFilial.produto_id.in_(produto_ids),
                EstoqueFilial.filial_id == filial_id,
            )
        )
    ).scalars().all()
    return {e.produto_id: e.estoque_atual for e in linhas}


async def _preparar_lote_pedidos(
    db: AsyncSession,
    linhas: list[tuple[int, list[str]]],
    filial: Filial,
) -> LotePedidosRelatorio:
    """Valida e agrupa o CSV de pedidos; devolve o relatório sem gravar nada.

    O estoque disponível é simulado em sequência (pedidos anteriores do lote
    consomem saldo), refletindo o efeito real da confirmação.
    """
    catalogo = await _produtos_por_sku(db, {celulas[1] for _, celulas in linhas if len(celulas) >= 2 and celulas[1]})
    clientes = await _clientes_por_documento(db, {celulas[0] for _, celulas in linhas if celulas and celulas[0]})
    erros, grupos = _agrupar_pedidos(linhas, clientes, catalogo)

    disponivel = await _saldos_filial(
        db, {catalogo[sku].id for g in grupos for sku in g["itens"]}, filial.id
    )
    rel_pedidos: list[PedidoLoteRelatorio] = []
    confirmados = rascunhos = 0
    for grupo in grupos:
        motivo: str | None = None
        for sku, quantidade in grupo["itens"].items():
            if disponivel.get(catalogo[sku].id, 0) < quantidade:
                motivo = f"estoque insuficiente em {sku}"
                break
        if motivo is None:  # nasceria confirmado: simula o consumo do saldo
            for sku, quantidade in grupo["itens"].items():
                disponivel[catalogo[sku].id] -= quantidade
            confirmados += 1
            status = "confirmado"
        else:
            rascunhos += 1
            status = "rascunho"
        rel_pedidos.append(
            PedidoLoteRelatorio(
                documento=grupo["documento"],
                linha_inicial=grupo["linha_inicial"],
                linhas=grupo["linhas"],
                status=status,
                motivo=motivo,
            )
        )
    return LotePedidosRelatorio(
        formato=FORMATO_PEDIDOS,
        processadas=len(linhas),
        validas=sum(g["linhas"] for g in grupos),
        rejeitadas=len(erros),
        confirmados=confirmados,
        rascunhos=rascunhos,
        pedidos=rel_pedidos,
        erros=erros,
    )


async def _gravar_pedido(
    db: AsyncSession,
    grupo: dict,
    clientes_por_doc: dict[str, Cliente],
    catalogo: dict[str, Produto],
    filial: Filial,
    usuario: Usuario,
    disponivel: dict[int, int],
) -> tuple[PedidoLoteRelatorio, int | None]:
    """Cria UM pedido do lote e o confirma (baixa atômica) ou deixa em rascunho.

    O saldo simulado em `disponivel` decide o destino: se cabe, o pedido nasce
    confirmado com UPDATE condicional por linha (savepoint por pedido — se
    alguma baixa falhar, o pedido volta a nascer rascunho, sem mexer no resto
    do lote). Sem saldo, nasce rascunho com o motivo, sem tocar o estoque.
    """
    pedido_dados = {
        "cliente_id": clientes_por_doc[grupo["documento"]].id,
        "vendedor_id": usuario.id,
        "filial_id": filial.id,
        "origem": "importacao",
        "itens": [(catalogo[sku], quantidade) for sku, quantidade in grupo["itens"].items()],
    }
    faltando = next(
        (
            sku
            for sku, quantidade in grupo["itens"].items()
            if disponivel.get(catalogo[sku].id, 0) < quantidade
        ),
        None,
    )

    if faltando is None:
        try:
            async with db.begin_nested():
                pedido = Pedido(
                    cliente_id=pedido_dados["cliente_id"],
                    vendedor_id=pedido_dados["vendedor_id"],
                    filial_id=pedido_dados["filial_id"],
                    origem=pedido_dados["origem"],
                )
                total = 0
                for produto, quantidade in pedido_dados["itens"]:
                    # Preço vem SEMPRE do banco, nunca do CSV.
                    db.add(
                        ItemPedido(
                            pedido=pedido,
                            produto=produto,
                            quantidade=quantidade,
                            preco_unitario_centavos=produto.preco_centavos,
                        )
                    )
                    total += produto.preco_centavos * quantidade
                pedido.total_centavos = total
                db.add(pedido)
                await db.flush()
                for produto, quantidade in pedido_dados["itens"]:
                    saldo = await estoque_svc.baixar_estoque_atomico(
                        db,
                        produto_id=produto.id,
                        filial_id=filial.id,
                        quantidade=quantidade,
                    )
                    if saldo is None:
                        raise _EstoqueInsuficiente(produto.sku)
                    db.add(
                        MovimentacaoEstoque(
                            produto_id=produto.id,
                            filial_id=filial.id,
                            tipo=TipoMovimentacao.saida,
                            quantidade=quantidade,
                            saldo_apos=saldo,
                            origem_tipo="importacao",
                            origem_id=pedido.id,
                            usuario_id=usuario.id,
                        )
                    )
                    await estoque_svc.sincronizar_produto_agregado(db, produto.id)
                pedido.status = StatusPedido.confirmado
                pedido.confirmed_at = datetime.now(timezone.utc)
            for produto, quantidade in pedido_dados["itens"]:  # savepoint OK: consumiu saldo
                disponivel[produto.id] -= quantidade
            return (
                PedidoLoteRelatorio(
                    documento=grupo["documento"],
                    linha_inicial=grupo["linha_inicial"],
                    linhas=grupo["linhas"],
                    status="confirmado",
                    pedido_id=pedido.id,
                ),
                pedido.id,
            )
        except _EstoqueInsuficiente:
            pass  # corrida rara: cai no rascunho abaixo, sem abortar o lote

    # Rascunho: itens e total gravados normalmente, sem baixa de estoque.
    pedido = Pedido(
        cliente_id=pedido_dados["cliente_id"],
        vendedor_id=pedido_dados["vendedor_id"],
        filial_id=pedido_dados["filial_id"],
        origem=pedido_dados["origem"],
    )
    total = 0
    for produto, quantidade in pedido_dados["itens"]:
        db.add(
            ItemPedido(
                pedido=pedido,
                produto=produto,
                quantidade=quantidade,
                preco_unitario_centavos=produto.preco_centavos,
            )
        )
        total += produto.preco_centavos * quantidade
    pedido.total_centavos = total
    db.add(pedido)
    await db.flush()
    motivo = f"estoque insuficiente em {faltando}" if faltando else None
    return (
        PedidoLoteRelatorio(
            documento=grupo["documento"],
            linha_inicial=grupo["linha_inicial"],
            linhas=grupo["linhas"],
            status="rascunho",
            pedido_id=pedido.id,
            motivo=motivo,
        ),
        pedido.id,
    )


@router.post("/pedidos/preview", response_model=LotePedidosRelatorio)
async def preview_pedidos(
    filial_id: int | None = Query(default=None),
    x_filial_id: int | None = Header(default=None, alias="X-Filial-Id"),
    usuario: Usuario = Depends(exige_perfil(Perfil.admin, Perfil.vendedor)),
    db: AsyncSession = Depends(get_db),
    arquivo: UploadFile = File(...),
) -> LotePedidosRelatorio:
    """Valida o CSV de pedidos inteiro e devolve o relatório — NÃO grava nada."""
    linhas = _ler_csv(await arquivo.read())
    _recusar_acima_do_limite(linhas)

    filial = await _filial_do_lote(db, filial_id, x_filial_id, usuario)
    if filial is None:
        erros = [ErroLinha(linha=numero, motivo="filial inacessível para o usuário") for numero, _ in linhas]
        return LotePedidosRelatorio(
            formato=FORMATO_PEDIDOS,
            processadas=len(linhas),
            validas=0,
            rejeitadas=len(linhas),
            erros=erros,
        )
    return await _preparar_lote_pedidos(db, linhas, filial)


@router.post("/pedidos/confirmar", response_model=LotePedidosRelatorio)
async def confirmar_pedidos(
    request: Request,
    filial_id: int | None = Query(default=None),
    x_filial_id: int | None = Header(default=None, alias="X-Filial-Id"),
    usuario: Usuario = Depends(exige_perfil(Perfil.admin, Perfil.vendedor)),
    db: AsyncSession = Depends(get_db),
    arquivo: UploadFile = File(...),
) -> LotePedidosRelatorio:
    """Cria os pedidos do CSV: confirmados com baixa atômica, rascunhos sem estoque."""
    linhas = _ler_csv(await arquivo.read())
    _recusar_acima_do_limite(linhas)

    filial = await _filial_do_lote(db, filial_id, x_filial_id, usuario)
    if filial is None:
        erros = [ErroLinha(linha=numero, motivo="filial inacessível para o usuário") for numero, _ in linhas]
        return LotePedidosRelatorio(
            formato=FORMATO_PEDIDOS,
            processadas=len(linhas),
            validas=0,
            rejeitadas=len(linhas),
            erros=erros,
        )

    catalogo = await _produtos_por_sku(db, {celulas[1] for _, celulas in linhas if len(celulas) >= 2 and celulas[1]})
    clientes = await _clientes_por_documento(db, {celulas[0] for _, celulas in linhas if celulas and celulas[0]})
    erros, grupos = _agrupar_pedidos(linhas, clientes, catalogo)

    disponivel = await _saldos_filial(
        db, {catalogo[sku].id for g in grupos for sku in g["itens"]}, filial.id
    )
    rel_pedidos: list[PedidoLoteRelatorio] = []
    confirmados = rascunhos = 0
    for grupo in grupos:
        entrada, _pedido_id = await _gravar_pedido(
            db, grupo, clientes, catalogo, filial, usuario, disponivel
        )
        rel_pedidos.append(entrada)
        if entrada.status == "confirmado":
            confirmados += 1
        else:
            rascunhos += 1
    await db.commit()

    relatorio = LotePedidosRelatorio(
        formato=FORMATO_PEDIDOS,
        processadas=len(linhas),
        validas=sum(g["linhas"] for g in grupos),
        rejeitadas=len(erros),
        confirmados=confirmados,
        rascunhos=rascunhos,
        pedidos=rel_pedidos,
        erros=erros,
    )
    await auditoria.registrar(
        db,
        acao="lote.importar_pedidos",
        recurso="lote",
        detalhe=(
            f"processadas={relatorio.processadas} pedidos={len(grupos)} "
            f"confirmados={relatorio.confirmados} rascunhos={relatorio.rascunhos} "
            f"rejeitadas={relatorio.rejeitadas} filial={filial.codigo}"
        ),
        ip=cliente_ip(request),
        usuario_id=usuario.id,
    )
    return relatorio
