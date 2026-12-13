import { useEffect, useState } from 'react'
import { Download, Package, PackageCheck, TriangleAlert, CircleAlert, Search, PackagePlus, PackageMinus } from 'lucide-react'
import { api } from '../api.js'
import { Badge, Modal, Vazio, useToast } from '../ui'
import { OndasFundo } from '../art'

export default function Estoque({ perfil, filialId }) {
  const [produtos, setProdutos] = useState(null)
  const [busca, setBusca] = useState('')
  const [filtroSituacao, setFiltroSituacao] = useState('todos')
  const [movimento, setMovimento] = useState(null)
  const [quantidade, setQuantidade] = useState(1)
  const toast = useToast()
  const podeEditar = ['admin', 'estoquista'].includes(perfil)

  async function carregar() {
    try {
      setProdutos(await api('/produtos'))
    } catch (err) {
      toast.erro(err.message)
      setProdutos([])
    }
  }

  useEffect(() => { carregar() }, [filialId])

  async function movimentar(e) {
    e.preventDefault()
    try {
      await api(`/produtos/${movimento.id}/movimentar`, {
        method: 'POST',
        body: { tipo: movimento.tipo, quantidade: Number(quantidade), origem_tipo: 'ajuste_manual' },
      })
      toast.ok(`${movimento.nome}: estoque atualizado`)
      setMovimento(null)
      carregar()
    } catch (err) {
      toast.erro(err.message)
    }
  }

  function exportar() {
    const linhas = [
      ['Código', 'Produto', 'Estoque atual', 'Estoque mínimo', 'Situação'],
      ...(filtrados || []).map((p) => [
        p.sku, p.nome, p.estoque_atual, p.estoque_minimo,
        p.estoque_atual === 0 ? 'Crítico' : p.estoque_atual <= p.estoque_minimo ? 'Abaixo do mínimo' : 'Adequado',
      ]),
    ]
    const csv = linhas.map((linha) => linha.map((v) => `"${String(v).replaceAll('"', '""')}"`).join(',')).join('\n')
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    link.download = 'controle-estoque.csv'
    link.click()
    URL.revokeObjectURL(url)
  }

  if (produtos === null) return <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{[1, 2, 3, 4].map((n) => <div key={n} className="glass h-28 skeleton" />)}</div>

  const filtrados = produtos.filter((p) =>
    (p.nome.toLocaleLowerCase().includes(busca.toLocaleLowerCase()) ||
      p.sku.toLocaleLowerCase().includes(busca.toLocaleLowerCase())) &&
    (filtroSituacao === 'todos' ||
      (filtroSituacao === 'critico' && p.estoque_atual === 0) ||
      (filtroSituacao === 'abaixo' && p.estoque_atual > 0 && p.estoque_atual <= p.estoque_minimo) ||
      (filtroSituacao === 'adequado' && p.estoque_atual > p.estoque_minimo))
  )
  const adequados = produtos.filter((p) => p.estoque_atual > p.estoque_minimo).length
  const abaixo = produtos.filter((p) => p.estoque_atual > 0 && p.estoque_atual <= p.estoque_minimo).length
  const criticos = produtos.filter((p) => p.estoque_atual === 0).length

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-stretch gap-3">
        <div className="relative min-h-28 min-w-0 flex-1 overflow-hidden rounded-2xl border border-slate-200 bg-white px-5 py-4 shadow-sm dark:border-white/10 dark:bg-slate-950">
          <OndasFundo className="absolute inset-y-0 right-0 h-full w-[40%]" />
          <div className="absolute inset-0 bg-gradient-to-r from-white via-white/95 to-white/20 dark:from-slate-950 dark:via-slate-950/95 dark:to-slate-950/20" />
          <div className="relative flex h-full flex-col justify-center">
            <h1 className="font-display text-2xl font-bold text-slate-900 dark:text-white">Controle de Estoque</h1>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">Monitore níveis e movimentações</p>
          </div>
        </div>
        <button type="button" onClick={exportar} className="flex items-center justify-center gap-2 self-center rounded-lg border border-slate-200 bg-white px-3.5 py-2.5 text-sm font-medium text-slate-700 shadow-sm transition-colors hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700 dark:border-white/10 dark:bg-white/[0.03] dark:text-slate-200 dark:hover:bg-white/[0.06]">
          <Download size={15} /> Exportar dados
        </button>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          ['todos', 'Total de produtos', produtos.length, Package, 'text-blue-600', 'bg-blue-50', 'Todos os níveis'],
          ['adequado', 'Estoque adequado', adequados, PackageCheck, 'text-emerald-600', 'bg-emerald-50', 'Acima do mínimo'],
          ['abaixo', 'Abaixo do mínimo', abaixo, TriangleAlert, 'text-amber-600', 'bg-amber-50', 'Requer reposição'],
          ['critico', 'Situação crítica', criticos, CircleAlert, 'text-rose-600', 'bg-rose-50', 'Sem unidades'],
        ].map(([id, titulo, valor, Icone, cor, fundo, descricao]) => (
          <button
            key={id}
            type="button"
            aria-pressed={filtroSituacao === id}
            onClick={() => setFiltroSituacao(id)}
            className={`glass group flex items-center gap-3 rounded-2xl border p-4 text-left transition-all hover:-translate-y-0.5 hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
              filtroSituacao === id
                ? 'border-blue-300 shadow-sm ring-2 ring-blue-500/15 dark:border-blue-400/40'
                : 'border-transparent'
            }`}
          >
            <span className={`rounded-xl p-2.5 ${fundo} ${cor} transition-transform group-hover:scale-105`}><Icone size={20} /></span>
            <span className="min-w-0 flex-1">
              <span className="block text-xs font-medium text-slate-500">{titulo}</span>
              <span className="mt-1 block font-display text-2xl font-bold text-slate-900 dark:text-white">{valor}</span>
              <span className="mt-0.5 block text-[11px] text-slate-500">{descricao}</span>
            </span>
          </button>
        ))}
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-white/10 dark:bg-white/[0.02]">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 p-4 dark:border-white/[0.06]">
          <div className="relative min-w-0 max-w-md flex-1">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              aria-label="Buscar produto ou SKU"
              className="w-full rounded-lg border border-transparent bg-slate-50 py-2.5 pl-9 pr-3 text-sm text-slate-800 outline-none transition focus:border-blue-300 focus:bg-white focus:ring-2 focus:ring-blue-500/10 dark:bg-white/[0.04] dark:text-white dark:focus:border-blue-400/40 dark:focus:bg-white/[0.06]"
              placeholder="Buscar produto ou SKU..."
              value={busca}
              onChange={(e) => setBusca(e.target.value)}
            />
          </div>
          <p aria-live="polite" className="text-xs text-slate-500">
            {filtrados.length} de {produtos.length} produto(s)
          </p>
        </div>
        {filtrados.length === 0 ? (
          <Vazio
            icone={Package}
            titulo="Nenhum produto encontrado"
            sub={busca || filtroSituacao !== 'todos' ? 'Altere a busca ou selecione outro indicador acima.' : 'Cadastre produtos para começar a controlar o estoque.'}
            acao={busca || filtroSituacao !== 'todos' ? (
              <button type="button" onClick={() => { setBusca(''); setFiltroSituacao('todos') }} className="mt-2 text-sm font-medium text-blue-600 hover:underline dark:text-blue-300">
                Limpar filtros
              </button>
            ) : null}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50/70 text-xs text-slate-500">
                <tr>
                  <th className="px-5 py-3">Código</th>
                  <th className="px-4 py-3">Produto</th>
                  <th className="px-4 py-3">Quantidade atual</th>
                  <th className="px-4 py-3">Quantidade mínima</th>
                  <th className="px-4 py-3">Situação</th>
                  <th className="px-5 py-3 text-right">Ações</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-white/[0.05]">
                {filtrados.map((p) => {
                  const critica = p.estoque_atual === 0
                  const abaixoMinimo = p.estoque_atual <= p.estoque_minimo
                  return (
                    <tr key={p.id} className="text-slate-700 dark:text-slate-300">
                      <td className="px-5 py-3.5 font-mono text-xs">{p.sku}</td>
                      <td className="px-4 py-3.5 font-medium text-slate-900 dark:text-white">{p.nome}</td>
                      <td className="px-4 py-3.5 font-semibold">{p.estoque_atual} un</td>
                      <td className="px-4 py-3.5">{p.estoque_minimo} un</td>
                      <td className="px-4 py-3.5">
                        {critica ? <Badge cor="vermelho">Crítico</Badge> : abaixoMinimo ? <Badge cor="amarelo">Abaixo do mínimo</Badge> : <Badge cor="verde">Adequado</Badge>}
                      </td>
                      <td className="px-5 py-3.5">
                        {podeEditar && (
                          <div className="flex justify-end gap-2">
                            <button type="button" title={`Registrar entrada: ${p.nome}`} aria-label={`Registrar entrada para ${p.nome}`} onClick={() => { setQuantidade(1); setMovimento({ ...p, tipo: 'entrada' }) }} className="rounded-lg border border-emerald-200 p-1.5 text-emerald-600 transition-colors hover:bg-emerald-50 dark:border-emerald-400/20 dark:hover:bg-emerald-400/10"><PackagePlus size={14} /></button>
                            <button type="button" title={`Registrar saída: ${p.nome}`} aria-label={`Registrar saída para ${p.nome}`} onClick={() => { setQuantidade(1); setMovimento({ ...p, tipo: 'saida' }) }} className="rounded-lg border border-amber-200 p-1.5 text-amber-600 transition-colors hover:bg-amber-50 dark:border-amber-400/20 dark:hover:bg-amber-400/10"><PackageMinus size={14} /></button>
                          </div>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Modal aberto={!!movimento} titulo={movimento?.tipo === 'entrada' ? 'Entrada de estoque' : 'Saída de estoque'} aoFechar={() => setMovimento(null)}>
        <form onSubmit={movimentar} className="space-y-4">
          <p className="text-sm text-slate-600">{movimento?.nome}</p>
          <input type="number" min="1" required value={quantidade} onChange={(e) => setQuantidade(e.target.value)} className="input-dark" />
          <button className="btn-neon w-full">Confirmar movimentação</button>
        </form>
      </Modal>
    </div>
  )
}
