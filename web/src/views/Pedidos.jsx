import { useEffect, useState } from 'react'
import { Trash2, ShoppingCart, CheckCheck, Ban, ReceiptText, Eye } from 'lucide-react'
import { api, filialAtivaId } from '../api.js'
import { Badge, Modal, PageBanner, SearchField, SelectField, Vazio, useToast, fmtMoeda } from '../ui'
import { ProductArt } from '../art'

const COR_STATUS = { confirmado: 'verde', rascunho: 'amarelo', cancelado: 'vermelho' }

export default function Pedidos({ perfil, filialId }) {
  const [pedidos, setPedidos] = useState(null)
  const [produtos, setProdutos] = useState([])
  const [clientes, setClientes] = useState([])
  const [clienteId, setClienteId] = useState('')
  const [carrinho, setCarrinho] = useState([])
  const [salvando, setSalvando] = useState(false)
  const [busca, setBusca] = useState('')
  const [confirmando, setConfirmando] = useState(null)
  const [cancelando, setCancelando] = useState(null)
  const [visualizando, setVisualizando] = useState(null)
  const [filtroStatus, setFiltroStatus] = useState('todos')
  const [pedidoEmAcao, setPedidoEmAcao] = useState(null)
  const toast = useToast()

  const carregar = async () => {
    try {
      const [ps, pr, cs] = await Promise.all([api('/pedidos'), api('/produtos'), api('/clientes')])
      setPedidos(ps)
      setProdutos(pr.filter((p) => p.ativo))
      setClientes(cs)
    } catch (err) {
      toast.erro(err.message)
      setPedidos([])
    }
  }
  useEffect(() => {
    if (!perfil || perfil === 'admin' || perfil === 'vendedor') carregar()
  }, [filialId, perfil])

  if (perfil && perfil !== 'admin' && perfil !== 'vendedor') {
    return <div className="glass p-8 text-sm text-slate-500">Somente administradores e vendedores podem acessar pedidos.</div>
  }

  const total = carrinho.reduce((s, i) => s + i.preco_centavos * i.quantidade, 0)

  function addItem(p) {
    setCarrinho((c) => {
      const existe = c.find((i) => i.produto_id === p.id)
      if (existe) return c.map((i) => (i.produto_id === p.id ? { ...i, quantidade: i.quantidade + 1 } : i))
      return [...c, { produto_id: p.id, nome: p.nome, sku: p.sku, imagem_url: p.imagem_url, preco_centavos: p.preco_centavos, quantidade: 1 }]
    })
  }

  async function finalizar() {
    if (!clienteId) return toast.erro('Escolha um cliente')
    if (carrinho.length === 0) return toast.erro('Adicione itens ao pedido')
    setSalvando(true)
    try {
      const pedido = await api('/pedidos', {
        method: 'POST',
        body: {
          cliente_id: parseInt(clienteId),
          filial_id: filialAtivaId() || undefined,
          itens: carrinho.map((i) => ({ produto_id: i.produto_id, quantidade: i.quantidade })),
        },
      })
      setCarrinho([])
      setClienteId('')
      await carregar()
      setConfirmando(pedido)
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setSalvando(false)
    }
  }

  async function acao(id, qual) {
    setPedidoEmAcao(id)
    try {
      await api(`/pedidos/${id}/${qual}`, { method: 'POST' })
      toast.ok(qual === 'confirmar' ? `Pedido #${id} confirmado` : `Pedido #${id} cancelado — estoque devolvido`)
      setConfirmando(null)
      setCancelando(null)
      await carregar()
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setPedidoEmAcao(null)
    }
  }

  const statusFiltros = [
    { id: 'todos', rotulo: 'Todos' },
    { id: 'rascunho', rotulo: 'Em andamento' },
    { id: 'confirmado', rotulo: 'Confirmados' },
    { id: 'cancelado', rotulo: 'Cancelados' },
  ]

  const pedidosFiltrados = (pedidos || []).filter((p) => {
    const cliente = clientes.find((c) => c.id === p.cliente_id)?.nome || ''
    const termo = busca.toLocaleLowerCase()
    const correspondeBusca = String(p.id).includes(termo) || cliente.toLocaleLowerCase().includes(termo)
    return correspondeBusca && (filtroStatus === 'todos' || p.status === filtroStatus)
  })

  return (
    <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
      {/* lista de pedidos */}
      <div className="space-y-4">
        <PageBanner
          tom="escuro"
          arte="ondas"
          icone={ShoppingCart}
          titulo="Pedidos"
          sub="Confirmação dá baixa no estoque de forma atômica."
        />
        <div className="flex gap-3">
          <SearchField
            ariaLabel="Buscar pedido por número ou cliente"
            className="min-w-0 flex-1"
            onChange={setBusca}
            placeholder="Buscar pedido ou cliente..."
            value={busca}
          />
        </div>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Filtrar pedidos por status">
          {statusFiltros.map((filtro) => (
            <button
              key={filtro.id}
              type="button"
              aria-pressed={filtroStatus === filtro.id}
              onClick={() => setFiltroStatus(filtro.id)}
              className={`rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
                filtroStatus === filtro.id
                  ? 'border-blue-600 bg-blue-600 text-white shadow-sm'
                  : 'border-slate-200 bg-white text-slate-600 hover:border-blue-300 hover:text-blue-700 dark:border-white/10 dark:bg-white/[0.03] dark:text-slate-300 dark:hover:border-blue-400/40'
              }`}
            >
              {filtro.rotulo}
              <span className={`ml-1.5 ${filtroStatus === filtro.id ? 'text-blue-100' : 'text-slate-400'}`}>
                {(pedidos || []).filter((p) => filtro.id === 'todos' || p.status === filtro.id).length}
              </span>
            </button>
          ))}
        </div>
        {pedidos === null ? (
          <div className="glass h-40 skeleton" />
        ) : pedidosFiltrados.length === 0 ? (
          <Vazio
            icone={ReceiptText}
            titulo={busca || filtroStatus !== 'todos' ? 'Nenhum pedido encontrado' : 'Nenhum pedido ainda'}
            sub={busca || filtroStatus !== 'todos' ? 'Ajuste a busca ou escolha outro status.' : 'Monte o primeiro no carrinho ao lado.'}
          />
        ) : (
          <div className="space-y-3">
            {pedidosFiltrados.map((p, i) => (
              <div key={p.id} className="glass glass-hover anim-fade-up flex flex-wrap items-center gap-3 p-4 sm:gap-4" style={{ animationDelay: `${Math.min(i, 8) * 50}ms` }}>
                <span className="font-mono text-sm text-slate-500 dark:text-slate-400 dark:text-slate-500">#{String(p.id).padStart(3, '0')}</span>
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium text-slate-800 dark:text-white">
                    {clientes.find((c) => c.id === p.cliente_id)?.nome || `Cliente ${p.cliente_id}`}
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 dark:text-slate-500">
                    {p.itens.length} item(ns) · {new Date(p.created_at).toLocaleDateString('pt-BR')}
                  </p>
                </div>
                <span className="font-display font-bold text-slate-900 dark:text-white">{fmtMoeda(p.total_centavos)}</span>
                <Badge cor={COR_STATUS[p.status]}>{p.status}</Badge>
                <div className="flex gap-1.5">
                  <button
                    type="button"
                    title="Visualizar pedido"
                    aria-label={`Visualizar pedido ${p.id}`}
                    onClick={() => setVisualizando(p)}
                    className="rounded-lg border border-slate-300 p-1.5 text-slate-600 transition-colors hover:bg-slate-100 hover:text-blue-700 dark:border-white/10 dark:text-slate-300 dark:hover:bg-white/5"
                  >
                    <Eye size={15} />
                  </button>
                  {p.status === 'rascunho' && (
                    <button type="button" title="Confirmar" onClick={() => setConfirmando(p)} className="rounded-lg border border-emerald-500/30 p-1.5 text-emerald-700 transition-colors hover:bg-emerald-400/10 dark:border-emerald-400/30 dark:text-emerald-300">
                      <CheckCheck size={15} />
                    </button>
                  )}
                  {p.status !== 'cancelado' && (
                    <button type="button" title="Cancelar" onClick={() => setCancelando(p)} className="rounded-lg border border-rose-500/30 p-1.5 text-rose-700 transition-colors hover:bg-rose-400/10 dark:border-rose-400/30 dark:text-rose-300">
                      <Ban size={15} />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* carrinho */}
      <aside className="glass anim-fade-up sticky top-6 flex h-fit max-h-[calc(100vh-3rem)] flex-col p-5">
        <div className="flex items-center gap-2.5">
          <span className="rounded-xl border border-cyan-500/20 bg-cyan-50 p-2 text-cyan-600 dark:border-cyan-400/20 dark:bg-cyan-400/10 dark:text-cyan-300">
            <ShoppingCart size={17} />
          </span>
          <h2 className="font-display font-semibold text-slate-900 dark:text-white">Novo pedido</h2>
        </div>

        <div className="mt-4">
          <label htmlFor="pedido-cliente" className="mb-1.5 block text-xs font-semibold text-slate-600 dark:text-slate-300">
            Cliente do pedido
          </label>
          <SelectField
            id="pedido-cliente"
            ariaLabel="Selecionar cliente do pedido"
            value={clienteId}
            onChange={setClienteId}
            placeholder="Selecione um cliente..."
            options={clientes.map((cliente) => ({
              value: cliente.id,
              label: cliente.nome,
              description: [cliente.documento, cliente.email].filter(Boolean).join(' · '),
            }))}
            searchable
          />
        </div>

        <div className="mt-3 flex flex-wrap gap-1.5">
          {produtos.map((p) => (
            <button
              key={p.id}
              onClick={() => addItem(p)}
              title={`${p.nome} — ${fmtMoeda(p.preco_centavos)}`}
              className="glass glass-hover relative h-12 w-12 overflow-hidden rounded-lg p-0"
            >
              <ProductArt sku={p.sku} nome={p.nome} imagemUrl={p.imagem_url} className="h-full w-full p-0.5" />
              <span className="absolute bottom-0 right-0 rounded-tl bg-slate-900/80 px-1 font-mono dark:bg-black/70 text-[9px] text-cyan-300">
                {p.estoque_atual}
              </span>
            </button>
          ))}
        </div>

        <div className="mt-4 min-h-0 flex-1 space-y-2 overflow-y-auto">
          {carrinho.length === 0 ? (
            <p className="rounded-xl border border-dashed border-slate-300 px-3 py-6 dark:border-white/10 text-center text-sm text-slate-500 dark:text-slate-400 dark:text-slate-500">
              Toque em um produto acima para adicionar
            </p>
          ) : (
            carrinho.map((i) => (
              <div key={i.produto_id} className="flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 dark:border-white/[0.06] dark:bg-white/[0.02]">
                <ProductArt sku={i.sku} nome={i.nome} imagemUrl={i.imagem_url} className="h-8 w-8 shrink-0 rounded p-0.5" />
                <span className="min-w-0 flex-1 truncate text-sm text-slate-800 dark:text-white">{i.nome}</span>
                <input
                  type="number" min="1" value={i.quantidade}
                  onChange={(e) => setCarrinho(carrinho.map((x) => (x.produto_id === i.produto_id ? { ...x, quantidade: Math.max(1, parseInt(e.target.value) || 1) } : x)))}
                  className="w-14 rounded-lg border border-slate-300 bg-white px-1.5 py-1 text-center text-sm text-slate-800 outline-none focus:border-cyan-500/60 dark:border-white/10 dark:bg-white/[0.04] dark:text-white"
                />
                <span className="w-20 text-right text-sm font-medium text-slate-700 dark:text-slate-300">{fmtMoeda(i.preco_centavos * i.quantidade)}</span>
                <button onClick={() => setCarrinho(carrinho.filter((x) => x.produto_id !== i.produto_id))} className="text-slate-500 dark:text-slate-400 dark:text-slate-500 transition-colors hover:text-rose-400">
                  <Trash2 size={14} />
                </button>
              </div>
            ))
          )}
        </div>

        <div className="mt-4 border-t border-white/[0.07] pt-4">
          <div className="mb-3 flex items-baseline justify-between">
            <span className="text-sm text-slate-500 dark:text-slate-400 dark:text-slate-500">Total</span>
            <span className="font-display text-2xl font-bold gradient-text">{fmtMoeda(total)}</span>
          </div>
          <button onClick={finalizar} disabled={salvando} className="btn-neon flex w-full items-center justify-center gap-2">
            {salvando ? 'Criando...' : (<><CheckCheck size={16} /> Criar pedido</>)}
          </button>
        </div>
      </aside>
      <Modal aberto={!!confirmando} titulo="Confirmar pedido" aoFechar={() => setConfirmando(null)}>
        {confirmando && (
          <div className="space-y-5">
            <div className="rounded-xl bg-emerald-50 p-4 text-center dark:bg-emerald-400/10">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-emerald-500 text-white"><CheckCheck size={24} /></div>
              <p className="mt-3 font-display text-lg font-bold text-slate-900 dark:text-white">Pedido #{String(confirmando.id).padStart(3, '0')}</p>
              <p className="text-sm text-slate-500">A confirmação fará a baixa no estoque.</p>
            </div>
            <div className="grid grid-cols-3 gap-3 text-center">
              <div className="rounded-lg border border-slate-200 p-3"><p className="text-xs text-slate-500">Itens</p><p className="mt-1 font-bold">{confirmando.itens.length}</p></div>
              <div className="rounded-lg border border-slate-200 p-3"><p className="text-xs text-slate-500">Cliente</p><p className="mt-1 truncate font-bold">{clientes.find((c) => c.id === confirmando.cliente_id)?.nome || '-'}</p></div>
              <div className="rounded-lg border border-slate-200 p-3"><p className="text-xs text-slate-500">Total</p><p className="mt-1 font-bold">{fmtMoeda(confirmando.total_centavos)}</p></div>
            </div>
            <div className="flex gap-3">
              <button className="btn-ghost flex-1" onClick={() => setConfirmando(null)}>Voltar</button>
              <button className="btn-neon flex-1" disabled={pedidoEmAcao === confirmando.id} onClick={() => acao(confirmando.id, 'confirmar')}>
                {pedidoEmAcao === confirmando.id ? 'Confirmando...' : 'Confirmar pedido'}
              </button>
            </div>
          </div>
        )}
      </Modal>
      <Modal aberto={!!cancelando} titulo="Cancelar pedido" aoFechar={() => setCancelando(null)}>
        {cancelando && (
          <div className="space-y-4">
            <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-center dark:border-rose-400/20 dark:bg-rose-400/10">
              <p className="font-display text-lg font-bold text-slate-900 dark:text-white">Pedido #{String(cancelando.id).padStart(3, '0')}</p>
              <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">A operação devolverá os itens ao estoque quando o pedido estiver confirmado.</p>
            </div>
            <p className="text-xs text-slate-500">A API atual não registra motivo de cancelamento. O estoque de pedidos confirmados será devolvido automaticamente.</p>
            <div className="flex gap-3">
              <button type="button" className="btn-ghost flex-1" onClick={() => setCancelando(null)}>Voltar</button>
              <button type="button" disabled={pedidoEmAcao === cancelando.id} className="flex-1 rounded-xl bg-rose-600 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-700 disabled:cursor-wait disabled:opacity-60" onClick={() => acao(cancelando.id, 'cancelar')}>
                {pedidoEmAcao === cancelando.id ? 'Cancelando...' : 'Confirmar cancelamento'}
              </button>
            </div>
          </div>
        )}
      </Modal>
      <Modal aberto={!!visualizando} titulo="Detalhes do pedido" aoFechar={() => setVisualizando(null)}>
        {visualizando && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3 rounded-xl bg-slate-50 p-4 dark:bg-white/[0.04]">
              <div>
                <p className="font-display text-lg font-bold text-slate-900 dark:text-white">Pedido #{String(visualizando.id).padStart(3, '0')}</p>
                <p className="mt-1 text-sm text-slate-500">{clientes.find((c) => c.id === visualizando.cliente_id)?.nome || `Cliente ${visualizando.cliente_id}`}</p>
                <p className="mt-1 text-xs text-slate-500">{new Date(visualizando.created_at).toLocaleString('pt-BR')}</p>
              </div>
              <Badge cor={COR_STATUS[visualizando.status]}>{visualizando.status}</Badge>
            </div>
            <div className="space-y-2">
              {visualizando.itens.map((item) => {
                const produto = produtos.find((p) => p.id === item.produto_id)
                return (
                  <div key={item.id} className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 px-3 py-2.5 text-sm dark:border-white/10">
                    <span className="min-w-0 truncate text-slate-700 dark:text-slate-200">{produto?.nome || `Produto ${item.produto_id}`} × {item.quantidade}</span>
                    <span className="shrink-0 font-medium text-slate-900 dark:text-white">{fmtMoeda(item.preco_unitario_centavos * item.quantidade)}</span>
                  </div>
                )
              })}
            </div>
            <div className="flex items-center justify-between border-t border-slate-200 pt-3 font-semibold dark:border-white/10">
              <span>Total</span><span>{fmtMoeda(visualizando.total_centavos)}</span>
            </div>
            <button type="button" className="btn-ghost w-full" onClick={() => setVisualizando(null)}>Fechar</button>
          </div>
        )}
      </Modal>
    </div>
  )
}
