import { useEffect, useState } from 'react'
import { DollarSign, ShoppingCart, Package, Users, TrendingUp, TriangleAlert } from 'lucide-react'
import { api } from '../api'
import { Kpi, Skeleton, Vazio, fmtMoeda } from '../ui'

export default function Dashboard({ irPara }) {
  const [resumo, setResumo] = useState(null)
  const [maisVendidos, setMaisVendidos] = useState([])
  const [erro, setErro] = useState('')

  useEffect(() => {
    Promise.all([api('/dashboard/resumo'), api('/dashboard/series')])
      .then(([r, s]) => {
        setResumo(r)
        setMaisVendidos(s.find((x) => x.tipo === 'mais_vendidos')?.pontos || [])
      })
      .catch((err) => setErro(err.message))
  }, [])

  if (erro) return <Vazio icone={TriangleAlert} titulo="Não foi possível carregar o painel" sub={erro} />

  if (!resumo) {
    return (
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
        {[...Array(6)].map((_, i) => <Skeleton key={i} className="h-28" />)}
      </div>
    )
  }

  const maxQtd = Math.max(1, ...maisVendidos.map((p) => p.valor))
  const barW = 36
  const gap = 18
  const altura = 160
  const largura = maisVendidos.length * (barW + gap)

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold tracking-tight text-slate-900 dark:text-white">Visão geral</h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400 dark:text-slate-500">Resumo da operação agora.</p>
      </div>

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
        <Kpi index={0} icone={DollarSign} titulo="Faturamento" valor={fmtMoeda(resumo.faturamento_centavos)} sub="pedidos confirmados" />
        <Kpi index={1} icone={ShoppingCart} titulo="Confirmados" valor={resumo.pedidos_confirmados} sub={`${resumo.pedidos_rascunho} em rascunho`} />
        <Kpi index={2} icone={Package} titulo="Produtos" valor={resumo.total_produtos} sub="no catálogo" />
        <Kpi index={3} icone={Users} titulo="Clientes" valor={resumo.total_clientes} />
        <Kpi index={4} icone={TriangleAlert} titulo="Alertas de estoque" valor={resumo.produtos_alerta} destaque={resumo.produtos_alerta > 0} sub="no mínimo ou abaixo" />
        <button
          onClick={() => irPara('pedidos')}
          className="glass glass-hover anim-fade-up group flex items-center justify-between p-5 text-left"
          style={{ animationDelay: '300ms' }}
        >
          <div>
            <p className="text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400 dark:text-slate-500">Novo pedido</p>
            <p className="mt-2 font-display text-xl font-semibold text-slate-900 dark:text-white">Criar agora</p>
          </div>
          <span className="rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-white/[0.03] p-2 text-cyan-600 transition-transform group-hover:translate-x-1">
            <TrendingUp size={20} />
          </span>
        </button>
      </div>

      <div className="glass anim-fade-up p-6" style={{ animationDelay: '200ms' }}>
        <div className="mb-5 flex items-center justify-between">
          <h2 className="font-display font-semibold text-slate-900 dark:text-white">Produtos mais vendidos</h2>
          <span className="font-mono text-xs text-slate-500 dark:text-slate-400 dark:text-slate-500">unidades confirmadas</span>
        </div>
        {maisVendidos.length === 0 ? (
          <p className="py-8 text-center text-sm text-slate-500 dark:text-slate-400 dark:text-slate-500">Nenhuma venda confirmada ainda — confirme um pedido para ver o gráfico.</p>
        ) : (
          <div className="overflow-x-auto pb-2">
            <svg width={Math.max(largura, 300)} height={altura + 46} className="min-w-full">
              <defs>
                <linearGradient id="barra" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#06b6d4" />
                  <stop offset="100%" stopColor="#6366f1" />
                </linearGradient>
              </defs>
              {[0.25, 0.5, 0.75, 1].map((f) => (
                <line key={f} x1="0" x2={largura} y1={altura * f} y2={altura * f} stroke="rgba(15,23,42,0.08)" strokeDasharray="3 5" />
              ))}
              {maisVendidos.map((p, i) => {
                const h = (p.valor / maxQtd) * (altura - 20)
                const x = i * (barW + gap)
                return (
                  <g key={p.label} className="group cursor-default">
                    <rect x={x} y={altura - h} width={barW} height={h} rx="6" fill="url(#barra)" className="transition-opacity group-hover:opacity-80" />
                    <text x={x + barW / 2} y={altura - h - 8} textAnchor="middle" fontSize="13" fontWeight="700" fill="#334155" fontFamily="'Space Grotesk', sans-serif">
                      {p.valor}
                    </text>
                    <text x={x + barW / 2} y={altura + 18} textAnchor="middle" fontSize="11" fill="#64748b">
                      {p.label.length > 10 ? p.label.slice(0, 9) + '…' : p.label}
                    </text>
                    <text x={x + barW / 2} y={altura + 34} textAnchor="middle" fontSize="10" fill="#94a3b8">
                      estoque {p.extra}
                    </text>
                  </g>
                )
              })}
            </svg>
          </div>
        )}
      </div>

      {resumo.produtos_alerta > 0 && (
        <div className="glass anim-fade-up border-amber-500/30 bg-amber-50/80 p-5 dark:border-amber-400/20 dark:bg-amber-400/[0.06]" style={{ animationDelay: '300ms' }}>
          <div className="flex items-center gap-3">
            <span className="anim-dot rounded-xl border border-amber-500/30 bg-white p-2 text-amber-600">
              <TriangleAlert size={18} />
            </span>
            <div>
              <p className="font-medium text-amber-800">{resumo.produtos_alerta} produto(s) no estoque mínimo</p>
              <button onClick={() => irPara('produtos')} className="text-sm text-amber-700/90 underline-offset-2 hover:underline">
                ver produtos →
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
