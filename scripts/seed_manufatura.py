"""Seed de demonstração: empresa de manufatura.

Substitui os dados de demonstração (produtos, clientes, pedidos, itens e
movimentações de estoque) por um conjunto coerente de uma indústria de
máquinas e componentes, com ~4 meses de histórico de vendas.

Uso: uv run python scripts/seed_manufatura.py
"""

import asyncio
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select

from app import auth as auth_service
from app.database import SessionLocal
from app.models import (
    Cliente,
    ConfiguracaoEmpresa,
    Filial,
    ItemPedido,
    MovimentacaoEstoque,
    Pedido,
    Perfil,
    Produto,
    StatusPedido,
    TipoMovimentacao,
    Usuario,
    AuditoriaEvento,
)

random.seed(42)

AGORA = datetime.now(timezone.utc)

# sku, nome, preço (R$), estoque final alvo, estoque mínimo, lote máximo por pedido
PRODUTOS = [
    ("MOT-0450", "Motor elétrico trifásico 5 CV 220/380V", 285000, 42, 10, 6),
    ("ENG-1208", "Engrenagem helicoidal módulo 3 aço 1045", 18990, 320, 80, 60),
    ("ROL-6204", "Rolamento esférico 6204 ZZ", 2450, 1450, 400, 300),
    ("COR-A45", "Correia trapezoidal A45", 3990, 85, 120, 80),
    ("CHA-1020", "Chapa de aço carbono 2mm 1x2m", 31200, 240, 60, 40),
    ("PAR-1618", "Parafuso sextavado 5/16 x 2 pol. (cento)", 1870, 0, 250, 200),
    ("VAL-0312", "Válvula de esfera inox 1/2 pol.", 6740, 210, 50, 60),
    ("SEN-PR18", "Sensor de proximidade indutivo M18", 14800, 38, 40, 25),
    ("CMP-0300", "Compressor de ar 10 pés 150 PSI", 189000, 15, 5, 3),
    ("TIN-EPOX", "Tinta epóxi industrial cinza 18 L", 46500, 96, 30, 20),
    ("HID-UN10", "Conexão hidráulica rápida 1 pol.", 3490, 480, 150, 120),
    ("FIL-AR20", "Filtro de ar comprimido 20 micras", 8990, 74, 90, 60),
]

# nome, documento, email, telefone
CLIENTES = [
    ("Metalúrgica São Jorge Ltda", "12.345.678/0001-90", "compras@saojorge.com.br", "(11) 3355-1200"),
    ("Aços & Perfilados Nordeste S.A.", "23.456.789/0001-01", "suprimentos@acosnordeste.com.br", "(81) 2122-4400"),
    ("Indústria de Plásticos Delta", "34.567.890/0001-12", "compras@plasticosdelta.com.br", "(19) 3777-8800"),
    ("Transportadora Rota Sul", "45.678.901/0001-23", "frota@rotasul.com.br", "(51) 3021-9090"),
    ("Usina Açucareira Vale Verde", "56.789.012/0001-34", "manutencao@valeverde.com.br", "(16) 3944-7700"),
    ("Construtora Horizonte", "67.890.123/0001-45", "almoxarifado@horizonte.com.br", "(31) 3222-6060"),
    ("Agroindústria Boi Forte", "78.901.234/0001-56", "compras@boiforte.com.br", "(62) 3218-5500"),
    ("Fábrica de Embalagens Ponto", "89.012.345/0001-67", "compras@embalagensponto.com.br", "(41) 3255-3300"),
]

USUARIOS = [
    ("Marina Duarte", "vendedor@local", "vendedor123", Perfil.vendedor),
    ("Elzo Prado", "estoquista@local", "estoque123", Perfil.estoquista),
]

EMPRESA = ("MetaSul Indústria de Máquinas Ltda", "Planta Campinas")


async def limpar_demo(db) -> None:
    for modelo in (ItemPedido, Pedido, MovimentacaoEstoque, Produto, Cliente):
        await db.execute(delete(modelo))


async def garantir_usuarios(db) -> list[Usuario]:
    filial = (await db.execute(select(Filial).order_by(Filial.id))).scalars().first()
    usuarios = []
    for nome, email, senha, perfil in USUARIOS:
        existe = await db.execute(select(Usuario).where(Usuario.email == email))
        u = existe.scalar_one_or_none()
        if u is None:
            u = Usuario(
                nome=nome,
                email=email,
                senha_hash=auth_service.hash_senha(senha),
                perfil=perfil,
                filial_id=filial.id if filial else None,
            )
            db.add(u)
            await db.flush()
        elif u.filial_id is None and filial:
            u.filial_id = filial.id
        usuarios.append(u)
    return usuarios


def gerar_pedidos(clientes, produtos, vendedores):
    """Gera pedidos dos últimos ~4 meses com datas, itens e status variados."""
    pedidos = []
    for _ in range(46):
        cliente = random.choice(clientes)
        criado_em = AGORA - timedelta(days=random.randint(2, 118), hours=random.randint(0, 9))
        itens = random.sample(produtos, k=random.randint(1, 4))
        itens = [
            (p, random.randint(1, max(1, p.lote_max)))
            for p in itertools_dedup(itens)
        ]
        sorteio = random.random()
        if sorteio < 0.82:
            status = StatusPedido.confirmado
        elif sorteio < 0.93:
            status = StatusPedido.rascunho
        else:
            status = StatusPedido.cancelado
        pedidos.append({
            "cliente": cliente,
            "vendedor": random.choice(vendedores),
            "status": status,
            "criado_em": criado_em,
            "itens": itens,
        })
    return pedidos


def itertools_dedup(itens):
    vistos = set()
    for p in itens:
        if p.id not in vistos:
            vistos.add(p.id)
            yield p


async def main() -> None:
    async with SessionLocal() as db:
        await limpar_demo(db)
        vendedores = await garantir_usuarios(db)

        produtos = []
        for sku, nome, preco, _, _, lote in PRODUTOS:
            p = Produto(sku=sku, nome=nome, preco_centavos=preco, estoque_atual=0, estoque_minimo=0)
            db.add(p)
            produtos.append(p)
        await db.flush()
        for (sku, _, _, _, minimo, _), p in zip(PRODUTOS, produtos):
            p.estoque_minimo = minimo
            p.lote_max = lote
        await db.flush()

        clientes = []
        for nome, documento, email, telefone in CLIENTES:
            c = Cliente(nome=nome, documento=documento, email=email, telefone=telefone)
            db.add(c)
            clientes.append(c)
        await db.flush()

        por_sku = {p.sku: p for p in produtos}
        for (sku, _, _, alvo, _, lote), p in zip(PRODUTOS, produtos):
            p.estoque_atual = alvo
            p.lote_max = lote
        # itens dos pedidos devem respeitar o lote por produto
        planos = gerar_pedidos(clientes, produtos, vendedores)

        saidas_por_produto: dict[int, list[tuple[datetime, int]]] = {p.id: [] for p in produtos}
        criados = []
        for plano in planos:
            pedido = Pedido(
                cliente_id=plano["cliente"].id,
                vendedor_id=plano["vendedor"].id,
                filial_id=vendedores[0].filial_id,
                status=plano["status"],
                created_at=plano["criado_em"],
                confirmed_at=plano["criado_em"] + timedelta(hours=3) if plano["status"] == StatusPedido.confirmado else None,
                total_centavos=0,
            )
            db.add(pedido)
            await db.flush()
            total = 0
            for produto, qtd in plano["itens"]:
                preco = produto.preco_centavos
                db.add(ItemPedido(
                    pedido_id=pedido.id,
                    produto_id=produto.id,
                    quantidade=qtd,
                    preco_unitario_centavos=preco,
                ))
                total += qtd * preco
                if plano["status"] == StatusPedido.confirmado:
                    saidas_por_produto[produto.id].append((plano["criado_em"], qtd))
            pedido.total_centavos = total
            criados.append(pedido)
        await db.flush()

        # ledger de estoque: entrada inicial + saídas cronológicas por produto
        alvos = {p.id: p.estoque_atual for p in produtos}
        for p in produtos:
            saidas = sorted(saidas_por_produto[p.id])
            total_saidas = sum(q for _, q in saidas)
            saldo = alvos[p.id] + total_saidas
            primeira_saida = saidas[0][0] if saidas else AGORA - timedelta(days=118)
            db.add(MovimentacaoEstoque(
                produto_id=p.id,
                tipo=TipoMovimentacao.entrada,
                quantidade=saldo,
                saldo_apos=saldo,
                origem_tipo="seed",
                usuario_id=None,
                created_at=primeira_saida - timedelta(days=7),
            ))
            for criado_em, qtd in saidas:
                saldo -= qtd
                db.add(MovimentacaoEstoque(
                    produto_id=p.id,
                    tipo=TipoMovimentacao.saida,
                    quantidade=qtd,
                    saldo_apos=saldo,
                    origem_tipo="pedido",
                    usuario_id=None,
                    created_at=criado_em,
                ))
            p.estoque_atual = saldo

        cfg = await db.get(ConfiguracaoEmpresa, 1)
        if cfg is None:
            cfg = ConfiguracaoEmpresa(id=1, empresa_nome=EMPRESA[0], unidade_nome=EMPRESA[1])
            db.add(cfg)
        else:
            cfg.empresa_nome = EMPRESA[0]
            cfg.unidade_nome = EMPRESA[1]

        db.add(AuditoriaEvento(
            acao="seed.manufatura",
            recurso="dados_demo",
            detalhe=f"{len(criados)} pedidos, {len(produtos)} produtos, {len(clientes)} clientes",
            sucesso=True,
        ))
        await db.commit()

        confirmados = sum(1 for p in criados if p.status == StatusPedido.confirmado)
        rascunhos = sum(1 for p in criados if p.status == StatusPedido.rascunho)
        cancelados = sum(1 for p in criados if p.status == StatusPedido.cancelado)
        print(f"Seed concluído: {len(produtos)} produtos, {len(clientes)} clientes, "
              f"{confirmados} confirmados, {rascunhos} rascunhos, {cancelados} cancelados.")


if __name__ == "__main__":
    asyncio.run(main())
