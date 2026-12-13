import { useEffect, useState } from 'react'
import { Plus, PackagePlus, PackageMinus, Search, PackageSearch } from 'lucide-react'
import { api } from '../api'
import { Badge, Modal, Skeleton, Vazio, useToast, fmtMoeda } from '../ui'
import { ProductArt } from '../art'

const PODE_EDITAR = ['admin', 'estoquista']

export default function Produtos({ perfil }) {
  const [produtos, setProdutos] = useState(null)
  const [busca, setBusca] = useState('')
  const [modal, setModal] = useState(false)
  const [somenteAlerta, setSomenteAlerta] = useState(false)
  const toast = useToast()
  const podeEditar = PODE_EDITAR.includes(perfil)

  const carregar = async () => {
    try {
      setProdutos(await api(`/produtos${somenteAlerta ? '?alerta=true' : ''}`))
    } catch (err) {
      toast.erro(err.message)
      setProdutos([])
    }
  }
  useEffect(() => { carregar() }, [somenteAlerta])

  async function criar(e) {
    e.preventDefault()
    const f = e.target
    try {
      await api('/produtos', {
        method: 'POST',
        body: {
          sku: f.sku.value,
          nome: f.nome.value,
          preco_centavos: Math.round(parseFloat(f.preco.value.replace(',', '.')) * 100),
          estoque_atual: parseInt(f.estoque.value || '0'),
          estoque_minimo: parseInt(f.minimo.value || '0'),
        },
      })
      toast.ok(`Produto "${f.nome.value}" criado`)
      setModal(false)
      carregar()
    } catch (err) {
      toast.erro(err.message)
    }
  }

  async function movimentar(p, tipo, qtd) {
    try {
      const r = await api(`/produtos/${p.id}/movimentar`, { method: 'POST', body: { tipo, quantidade: qtd } })
      toast.ok(`${p.nome}: estoque agora em ${r.estoque_atual}`)
      carregar()
    } catch (err) {
      toast.erro(err.message)
    }
  }

  if (produtos === null) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {[...Array(6)].map((_, i) => <Skeleton key={i} className="h-52" />)}
      </div>
    )
  }

  const filtrados = produtos.filter(
    (p) => p.nome.toLowerCase().includes(busca.toLowerCase()) || p.sku.toLowerCase().includes(busca.toLowerCase())
  )

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold tracking-tight text-slate-900 dark:text-white">Produtos</h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400 dark:text-slate-500">{filtrados.length} item(ns) no catálogo</p>
        </div>
        {podeEditar && (
          <button className="btn-neon flex items-center gap-2" onClick={() => setModal(true)}>
            <Plus size={16} /> Novo produto
          </button>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 sm:max-w-xs">
          <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 dark:text-slate-500" />
          <input className="input-dark pl-9" placeholder="Buscar por nome ou SKU..." value={busca} onChange={(e) => setBusca(e.target.value)} />
        </div>
        <button
          onClick={() => setSomenteAlerta(!somenteAlerta)}
          className={`rounded-xl border px-3.5 py-2 text-sm font-medium transition-colors ${
            somenteAlerta
              ? 'border-amber-500/40 bg-amber-50 text-amber-700'
              : 'border-slate-300 dark:border-white/10 text-slate-500 dark:text-slate-400 dark:text-slate-500 hover:text-slate-900 dark:text-white'
          }`}
        >
          só alertas
        </button>
      </div>

      {filtrados.length === 0 ? (
        <Vazio icone={PackageSearch} titulo="Nenhum produto encontrado" sub={busca ? 'Tente outro termo de busca.' : 'Cadastre o primeiro produto do catálogo.'} />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {filtrados.map((p, i) => (
            <div key={p.id} className="glass glass-hover anim-fade-up group overflow-hidden" style={{ animationDelay: `${Math.min(i, 8) * 50}ms` }}>
              <div className="relative h-28 overflow-hidden border-b border-slate-100">
                <ProductArt sku={p.sku} nome={p.nome} className="h-full w-full transition-transform duration-300 group-hover:scale-[1.04]" />
                <div className="absolute right-3 top-3">
                  {p.alerta_estoque
                    ? <Badge cor="vermelho">repor · mín {p.estoque_minimo}</Badge>
                    : <Badge cor="verde">ok</Badge>}
                </div>
                {!p.ativo && (
                  <div className="absolute inset-0 flex items-center justify-center bg-white/70 font-display text-sm font-bold text-slate-500 dark:bg-black/60 dark:text-slate-400 dark:text-slate-500">INATIVO</div>
                )}
              </div>
              <div className="p-4">
                <p className="font-mono text-[11px] text-cyan-700">{p.sku}</p>
                <p className="mt-0.5 font-display font-semibold text-slate-900 dark:text-white">{p.nome}</p>
                <div className="mt-2 flex items-baseline justify-between">
                  <span className="font-display text-xl font-bold gradient-text">{fmtMoeda(p.preco_centavos)}</span>
                  <span className={`text-sm font-semibold ${p.estoque_atual <= p.estoque_minimo ? 'text-rose-600' : 'text-slate-700 dark:text-slate-200'}`}>
                    {p.estoque_atual} <span className="text-xs font-normal text-slate-500 dark:text-slate-400 dark:text-slate-500">un</span>
                  </span>
                </div>
                {podeEditar && (
                  <div className="mt-4 flex gap-2">
                    <button className="btn-ghost flex flex-1 items-center justify-center gap-1.5 py-1.5 text-xs" onClick={() => movimentar(p, 'entrada', 10)}>
                      <PackagePlus size={14} /> entrada
                    </button>
                    <button className="btn-ghost flex flex-1 items-center justify-center gap-1.5 py-1.5 text-xs" onClick={() => movimentar(p, 'saida', 1)}>
                      <PackageMinus size={14} /> saída
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal aberto={modal} titulo="Novo produto" aoFechar={() => setModal(false)}>
        <form onSubmit={criar} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400 dark:text-slate-500">SKU</label>
              <input name="sku" required className="input-dark font-mono" placeholder="SKU-001" />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400 dark:text-slate-500">Preço (R$)</label>
              <input name="preco" required className="input-dark" placeholder="199,90" />
            </div>
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400 dark:text-slate-500">Nome</label>
            <input name="nome" required className="input-dark" placeholder="Teclado mecânico" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400 dark:text-slate-500">Estoque inicial</label>
              <input name="estoque" type="number" min="0" defaultValue="0" className="input-dark" />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400 dark:text-slate-500">Estoque mínimo</label>
              <input name="minimo" type="number" min="0" defaultValue="0" className="input-dark" />
            </div>
          </div>
          <button className="btn-neon w-full">Criar produto</button>
        </form>
      </Modal>
    </div>
  )
}
