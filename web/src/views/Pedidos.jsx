import { useEffect, useState } from 'react'
import { Trash2, ShoppingCart, CheckCheck, Ban, ReceiptText } from 'lucide-react'
import { api } from '../api'
import { Badge, Vazio, useToast, fmtMoeda } from '../ui'
import { ProductArt } from '../art'

const COR_STATUS = { confirmado: 'verde', rascunho: 'amarelo', cancelado: 'vermelho' }

export default function Pedidos() {
  const [pedidos, setPedidos] = useState(null)
  const [produtos, setProdutos] = useState([])
  const [clientes, setClientes] = useState([])
  const [clienteId, setClienteId] = useState('')
  const [carrinho, setCarrinho] = useState([])
  const [salvando, setSalvando] = useState(false)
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
  useEffect(() => { carregar() }, [])

  const total = carrinho.reduce((s, i) => s + i.preco_centavos * i.quantidade, 0)

  function addItem(p) {
    setCarrinho((c) => {
      const existe = c.find((i) => i.produto_id === p.id)
      if (existe) return c.map((i) => (i.produto_id === p.id ? { ...i, quantidade: i.quantidade + 1 } : i))
      return [...c, { produto_id: p.id, nome: p.nome, sku: p.sku, preco_centavos: p.preco_centavos, quantidade: 1 }]
    })
  }

  async function finalizar() {
    if (!clienteId) return toast.erro('Escolha um cliente')
    if (carrinho.length === 0) return toast.erro('Adicione itens ao pedido')
    setSalvando(true)
    try {
      const pedido = await api('/pedidos', {
        method: 'POST',
        body: { cliente_id: parseInt(clienteId), itens: carrinho.map((i) => ({ produto_id: i.produto_id, quantidade: i.quantidade })) },
      })
      await api(`/pedidos/${pedido.id}/confirmar`, { method: 'POST' })
      toast.ok(`Pedido #${pedido.id} confirmado — estoque baixado`)
      setCarrinho([])
      setClienteId('')
      carregar()
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setSalvando(false)
    }
  }

  async function acao(id, qual) {
    try {
      await api(`/pedidos/${id}/${qual}`, { method: 'POST' })
      toast.ok(qual === 'confirmar' ? `Pedido #${id} confirmado` : `Pedido #${id} cancelado — estoque devolvido`)
      carregar()
    } catch (err) {
      toast.erro(err.message)
    }
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
      {/* lista de pedidos */}
      <div className="space-y-4">
        <div>
          <h1 className="font-display text-2xl font-bold tracking-tight text-white dark:text-white">Pedidos</h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400 dark:text-slate-500">Confirmação dá baixa no estoque de forma atômica.</p>
        </div>
        {pedidos === null ? (
          <div className="glass h-40 skeleton" />
        ) : pedidos.length === 0 ? (
          <Vazio icone={ReceiptText} titulo="Nenhum pedido ainda" sub="Monte o primeiro no carrinho ao lado." />
        ) : (
          <div className="space-y-3">
            {pedidos.map((p, i) => (
              <div key={p.id} className="glass glass-hover anim-fade-up flex items-center gap-4 p-4" style={{ animationDelay: `${Math.min(i, 8) * 50}ms` }}>
                <span className="font-mono text-sm text-slate-500 dark:text-slate-400 dark:text-slate-500">#{String(p.id).padStart(3, '0')}</span>
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium text-slate-200 dark:text-slate-100 dark:text-white">
                    {clientes.find((c) => c.id === p.cliente_id)?.nome || `Cliente ${p.cliente_id}`}
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 dark:text-slate-500">
                    {p.itens.length} item(ns) · {new Date(p.created_at).toLocaleDateString('pt-BR')}
                  </p>
                </div>
                <span className="font-display font-bold text-white dark:text-white">{fmtMoeda(p.total_centavos)}</span>
                <Badge cor={COR_STATUS[p.status]}>{p.status}</Badge>
                <div className="flex gap-1.5">
                  {p.status === 'rascunho' && (
                    <button title="Confirmar" onClick={() => acao(p.id, 'confirmar')} className="rounded-lg border border-emerald-400/30 p-1.5 text-emerald-300 transition-colors hover:bg-emerald-400/10">
                      <CheckCheck size={15} />
                    </button>
                  )}
                  {p.status !== 'cancelado' && (
                    <button title="Cancelar" onClick={() => acao(p.id, 'cancelar')} className="rounded-lg border border-rose-400/30 p-1.5 text-rose-300 transition-colors hover:bg-rose-400/10">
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
          <h2 className="font-display font-semibold text-white dark:text-white">Novo pedido</h2>
        </div>

        <select value={clienteId} onChange={(e) => setClienteId(e.target.value)} className="input-dark mt-4">
          <option value="">Cliente...</option>
          {clientes.map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
        </select>

        <div className="mt-3 flex flex-wrap gap-1.5">
          {produtos.map((p) => (
            <button
              key={p.id}
              onClick={() => addItem(p)}
              title={`${p.nome} — ${fmtMoeda(p.preco_centavos)}`}
              className="glass glass-hover relative h-12 w-12 overflow-hidden rounded-lg p-0"
            >
              <ProductArt sku={p.sku} nome={p.nome} className="h-full w-full" />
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
                <ProductArt sku={i.sku} nome={i.nome} className="h-8 w-8 shrink-0 rounded" />
                <span className="min-w-0 flex-1 truncate text-sm text-slate-200 dark:text-slate-100 dark:text-white">{i.nome}</span>
                <input
                  type="number" min="1" value={i.quantidade}
                  onChange={(e) => setCarrinho(carrinho.map((x) => (x.produto_id === i.produto_id ? { ...x, quantidade: Math.max(1, parseInt(e.target.value) || 1) } : x)))}
                  className="w-14 rounded-lg border border-slate-300 bg-white px-1.5 py-1 text-center text-sm text-slate-800 outline-none focus:border-cyan-500/60 dark:border-white/10 dark:bg-white/[0.04] dark:text-white"
                />
                <span className="w-20 text-right text-sm font-medium text-slate-300 dark:text-slate-400">{fmtMoeda(i.preco_centavos * i.quantidade)}</span>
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
            {salvando ? 'Confirmando...' : (<><CheckCheck size={16} /> Criar e confirmar</>)}
          </button>
        </div>
      </aside>
    </div>
  )
}
