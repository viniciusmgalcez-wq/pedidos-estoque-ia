import { useEffect, useState } from 'react'
import { DollarSign, ShoppingCart, Package, Users, TrendingUp, TriangleAlert } from 'lucide-react'
import { api } from '../api.js'
import { Kpi, Skeleton, Vazio, fmtMoeda } from '../ui'
import { GraficoFundo } from '../art'
import { ResponsiveContainer, AreaChart, Area, CartesianGrid, XAxis, YAxis, Tooltip, PieChart, Pie, Cell } from 'recharts'

export default function Dashboard({ irPara, filialId }) {
  const [resumo, setResumo] = useState(null)
  const [porStatus, setPorStatus] = useState([])
  const [faturamentoSerie, setFaturamentoSerie] = useState([])
  const [erro, setErro] = useState('')

  useEffect(() => {
    setResumo(null)
    Promise.all([
      api('/dashboard/resumo'),
      api('/dashboard/series'),
      api('/dashboard/series?tipo=por_status'),
      api('/dashboard/series?tipo=faturamento_por_pedido'),
    ])
      .then(([r, _s, status, faturamento]) => {
        setResumo(r)
        setPorStatus(status.find((x) => x.tipo === 'por_status')?.pontos || [])
        setFaturamentoSerie((faturamento.find((x) => x.tipo === 'faturamento_por_pedido')?.pontos || [])
          .map((p) => ({ label: p.label, valor: p.valor / 100 }))
          .reverse())
      })
      .catch((err) => setErro(err.message))
  }, [filialId])

  if (erro) return <Vazio icone={TriangleAlert} titulo="Não foi possível carregar o painel" sub={erro} />

  if (!resumo) {
    return (
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
        {[...Array(6)].map((_, i) => <Skeleton key={i} className="h-28" />)}
      </div>
    )
  }


  return (
    <div className="space-y-6">
      <div className="relative flex min-h-32 items-center overflow-hidden rounded-2xl bg-[#0c3472]">
        <GraficoFundo className="absolute inset-y-0 right-0 h-full w-[48%]" />
        <div className="absolute inset-0 bg-gradient-to-r from-[#0c3472] via-[#0c3472]/80 to-transparent" />
        <div className="relative px-5 py-5">
          <h1 className="font-display text-2xl font-bold tracking-tight text-white">Visão geral</h1>
          <p className="mt-1 text-sm text-blue-100">Resumo da operação agora.</p>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
        <Kpi index={0} icone={DollarSign} cor="azul" titulo="Faturamento" valor={fmtMoeda(resumo.faturamento_centavos)} sub="pedidos confirmados" />
        <Kpi index={1} icone={ShoppingCart} cor="verde" titulo="Confirmados" valor={resumo.pedidos_confirmados} sub={`${resumo.pedidos_rascunho} em rascunho`} />
        <Kpi index={2} icone={Package} cor="violeta" titulo="Produtos" valor={resumo.total_produtos} sub="no catálogo" />
        <Kpi index={3} icone={Users} cor="ciano" titulo="Clientes" valor={resumo.total_clientes} />
        <Kpi index={4} icone={TriangleAlert} cor="vermelho" titulo="Alertas de estoque" valor={resumo.produtos_alerta} destaque={resumo.produtos_alerta > 0} sub="no mínimo ou abaixo" />
        <button
          onClick={() => irPara('pedidos')}
          className="anim-fade-up group relative flex items-center justify-between overflow-hidden rounded-2xl bg-gradient-to-br from-[#0e3a7d] to-[#09265c] p-5 text-left shadow-[0_8px_24px_rgba(37,99,235,0.18)]"
          style={{ animationDelay: '300ms' }}
        >
          <div className="pointer-events-none absolute -right-8 -top-8 h-32 w-32 rounded-full bg-cyan-400/15 blur-2xl" />
          <div className="relative">
            <p className="text-xs font-medium uppercase tracking-wider text-blue-100">Novo pedido</p>
            <p className="mt-2 font-display text-xl font-semibold text-white">Criar agora</p>
          </div>
          <span className="relative rounded-xl border border-white/20 bg-white/10 p-2 text-cyan-100 transition-transform group-hover:translate-x-1">
            <TrendingUp size={20} />
          </span>
        </button>
      </div>

      <div className="grid gap-4 xl:grid-cols-[1fr_320px]">
        <div className="glass anim-fade-up p-5" style={{ animationDelay: '200ms' }}>
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="font-display font-semibold text-slate-900 dark:text-white">Faturamento dos últimos pedidos</h2>
              <p className="mt-1 text-xs text-slate-500">Pedidos confirmados</p>
            </div>
          </div>
          {faturamentoSerie.length === 0 ? (
            <p className="py-16 text-center text-sm text-slate-500">Nenhuma venda confirmada ainda.</p>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={faturamentoSerie} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
                  <defs>
                    <linearGradient id="faturamento" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#2563eb" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#2563eb" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="label" tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
                  <YAxis tickFormatter={(v) => `R$ ${v}`} tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
                  <Tooltip formatter={(v) => fmtMoeda(Number(v) * 100)} />
                  <Area type="monotone" dataKey="valor" stroke="#2563eb" strokeWidth={2.5} fill="url(#faturamento)" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="glass anim-fade-up p-5" style={{ animationDelay: '260ms' }}>
          <h2 className="font-display font-semibold text-slate-900 dark:text-white">Pedidos por status</h2>
          {porStatus.length === 0 ? (
            <p className="py-16 text-center text-sm text-slate-500">Nenhum pedido cadastrado.</p>
          ) : (
            <div className="mt-3 h-64">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={porStatus.map((p) => ({ name: p.label, value: p.valor }))} dataKey="value" nameKey="name" innerRadius={58} outerRadius={82} paddingAngle={3}>
                    {porStatus.map((p) => (
                      <Cell key={p.label} fill={p.label === 'confirmado' ? '#22c55e' : p.label === 'rascunho' ? '#f59e0b' : '#ef4444'} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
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
