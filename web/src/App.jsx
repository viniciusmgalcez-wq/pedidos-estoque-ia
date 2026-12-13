import { useState } from 'react'
import { LayoutDashboard, Package, ReceiptText, Sparkles, LogOut, Menu, X } from 'lucide-react'
import { limparSessao, usuario } from './api'
import { ThemeProvider, ThemeToggle, Badge } from './ui'
import { LogoMark } from './art'
import Login from './views/Login'
import Dashboard from './views/Dashboard'
import Produtos from './views/Produtos'
import Pedidos from './views/Pedidos'
import Assistente from './views/Assistente'

const NAV = [
  { id: 'painel', rotulo: 'Painel', icone: LayoutDashboard, perfis: ['admin', 'vendedor', 'estoquista'] },
  { id: 'produtos', rotulo: 'Produtos', icone: Package, perfis: ['admin', 'vendedor', 'estoquista'] },
  { id: 'pedidos', rotulo: 'Pedidos', icone: ReceiptText, perfis: ['admin', 'vendedor'] },
  { id: 'assistente', rotulo: 'Assistente', icone: Sparkles, perfis: ['admin', 'vendedor', 'estoquista'] },
]

function Shell() {
  const [aba, setAba] = useState('painel')
  const [menuAberto, setMenuAberto] = useState(false)
  const user = usuario()
  const itens = NAV.filter((n) => n.perfis.includes(user.perfil))

  function sair() {
    limparSessao()
    window.location.reload()
  }

  function irPara(id) {
    setAba(id)
    setMenuAberto(false)
  }

  return (
    <div className="flex min-h-screen">
      {/* sidebar desktop */}
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-60 flex-col border-r border-slate-200 bg-white/80 backdrop-blur-md dark:border-white/[0.06] dark:bg-[#0b101d]/80 lg:flex">
        <div className="flex items-center gap-2.5 px-5 py-5">
          <LogoMark className="h-9 w-9" />
          <span className="font-display font-bold tracking-tight text-slate-900 dark:text-white">
            Pedidos<span className="gradient-text">&amp;Estoque</span>
          </span>
        </div>
        <nav className="mt-2 flex-1 space-y-1 px-3">
          {itens.map((n) => {
            const ativo = aba === n.id
            return (
              <button
                key={n.id}
                onClick={() => irPara(n.id)}
                className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-all ${
                  ativo
                    ? 'border border-cyan-500/25 bg-cyan-50 text-cyan-700 dark:border-cyan-400/20 dark:bg-cyan-400/10 dark:text-cyan-200'
                    : 'border border-transparent text-slate-500 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-white/[0.04] dark:hover:text-white'
                }`}
              >
                <n.icone size={17} strokeWidth={ativo ? 2.2 : 1.8} />
                {n.rotulo}
                {ativo && <span className="anim-dot ml-auto h-1.5 w-1.5 rounded-full bg-cyan-500 dark:bg-cyan-300" />}
              </button>
            )
          })}
        </nav>
        <div className="flex items-center gap-2 border-t border-slate-200 p-4 dark:border-white/[0.06]">
          <div className="glass flex min-w-0 flex-1 items-center gap-2.5 p-3">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-cyan-500 to-indigo-500 font-display text-sm font-bold text-white">
              {user.nome.slice(0, 2).toUpperCase()}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-slate-900 dark:text-white">{user.nome}</p>
              <Badge cor="azul">{user.perfil}</Badge>
            </div>
            <button onClick={sair} title="Sair" className="text-slate-400 transition-colors hover:text-rose-500">
              <LogOut size={16} />
            </button>
          </div>
          <ThemeToggle />
        </div>
      </aside>

      {/* topbar mobile */}
      <div className="fixed inset-x-0 top-0 z-40 flex items-center justify-between border-b border-slate-200 bg-white/90 px-4 py-3 backdrop-blur-md dark:border-white/[0.06] dark:bg-[#05070f]/90 lg:hidden">
        <div className="flex items-center gap-2">
          <LogoMark className="h-8 w-8" />
          <span className="font-display font-bold text-slate-900 dark:text-white">P&amp;E</span>
        </div>
        <div className="flex items-center gap-2">
          <ThemeToggle />
          <button onClick={() => setMenuAberto(!menuAberto)} className="rounded-xl border border-slate-200 p-2 text-slate-500 dark:border-white/10 dark:text-slate-300">
            {menuAberto ? <X size={18} /> : <Menu size={18} />}
          </button>
        </div>
      </div>
      {menuAberto && (
        <div className="fixed inset-0 z-30 bg-slate-900/40 lg:hidden dark:bg-black/60" onClick={() => setMenuAberto(false)}>
          <nav className="anim-fade-up absolute inset-x-4 top-16 space-y-1 rounded-2xl border border-slate-200 bg-white p-3 dark:border-white/10 dark:bg-[#0b101d]">
            {itens.map((n) => (
              <button key={n.id} onClick={() => irPara(n.id)} className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-3 text-sm ${aba === n.id ? 'bg-cyan-50 text-cyan-700 dark:bg-cyan-400/10 dark:text-cyan-200' : 'text-slate-600 dark:text-slate-300'}`}>
                <n.icone size={17} /> {n.rotulo}
              </button>
            ))}
            <button onClick={sair} className="flex w-full items-center gap-3 rounded-xl px-3.5 py-3 text-sm text-rose-600 dark:text-rose-300">
              <LogOut size={17} /> Sair
            </button>
          </nav>
        </div>
      )}

      {/* conteúdo */}
      <main className="flex-1 px-4 pb-10 pt-16 lg:ml-60 lg:px-8 lg:pt-8">
        {aba === 'painel' && <Dashboard irPara={irPara} />}
        {aba === 'produtos' && <Produtos perfil={user.perfil} />}
        {aba === 'pedidos' && <Pedidos />}
        {aba === 'assistente' && <Assistente />}
      </main>
    </div>
  )
}

export default function App() {
  const logado = !!usuario()
  return (
    <ThemeProvider>
      {logado ? <Shell /> : <Login aoEntrar={() => window.location.reload()} />}
    </ThemeProvider>
  )
}
