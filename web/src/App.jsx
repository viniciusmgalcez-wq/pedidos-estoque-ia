import { useEffect, useRef, useState } from 'react'
import { BrowserRouter, NavLink, Route, Routes, Navigate, useNavigate } from 'react-router-dom'
import { LayoutDashboard, Package, ReceiptText, Users, Sparkles, Settings, Boxes, LogOut, Menu, X, Bell, Building2, ChevronDown, Check, TriangleAlert, CircleCheck, ScrollText, KeyRound, UserRound, Upload } from 'lucide-react'
import { api, limparSessao, usuario, filialAtivaId, definirFilialAtiva } from './api.js'
import { ThemeProvider, ThemeToggle, ToastProvider } from './ui'
import { OndasFundo } from './art'
import Login from './views/Login'
import Dashboard from './views/Dashboard'
import Produtos from './views/Produtos'
import Pedidos from './views/Pedidos'
import Clientes from './views/Clientes'
import Assistente from './views/Assistente'
import Estoque from './views/Estoque'
import Configuracoes from './views/Configuracoes'
import Auditoria from './views/Auditoria'
import Acessos from './views/Acessos'
import Conta from './views/Conta'
import Filiais from './views/Filiais'
import Importacoes from './views/Importacoes'

const NAV = [
  { id: 'painel', caminho: '/dashboard', rotulo: 'Dashboard', icone: LayoutDashboard, perfis: ['admin', 'vendedor', 'estoquista'] },
  { id: 'produtos', caminho: '/produtos', rotulo: 'Produtos', icone: Package, perfis: ['admin', 'vendedor', 'estoquista'] },
  { id: 'estoque', caminho: '/estoque', rotulo: 'Estoque', icone: Boxes, perfis: ['admin', 'vendedor', 'estoquista'] },
  { id: 'pedidos', caminho: '/pedidos', rotulo: 'Pedidos', icone: ReceiptText, perfis: ['admin', 'vendedor'] },
  { id: 'clientes', caminho: '/clientes', rotulo: 'Clientes', icone: Users, perfis: ['admin', 'vendedor'] },
  { id: 'importacoes', caminho: '/importacoes', rotulo: 'Importações', icone: Upload, perfis: ['admin', 'vendedor', 'estoquista'] },
  { id: 'assistente', caminho: '/assistente', rotulo: 'Assistente de IA', icone: Sparkles, perfis: ['admin', 'vendedor', 'estoquista'] },
  { id: 'filiais', caminho: '/filiais', rotulo: 'Filiais', icone: Building2, perfis: ['admin'] },
  { id: 'acessos', caminho: '/acessos', rotulo: 'Acessos', icone: KeyRound, perfis: ['admin'] },
  { id: 'auditoria', caminho: '/auditoria', rotulo: 'Auditoria', icone: ScrollText, perfis: ['admin'] },
  { id: 'configuracoes', caminho: '/configuracoes', rotulo: 'Configurações', icone: Settings, perfis: ['admin'] },
  { id: 'conta', caminho: '/conta', rotulo: 'Minha conta', icone: UserRound, perfis: ['admin', 'vendedor', 'estoquista'] },
]

function SeletorFilial({ filiais, filialAtual, onChange, className = '' }) {
  const [aberto, setAberto] = useState(false)
  const containerRef = useRef(null)
  const triggerRef = useRef(null)

  useEffect(() => {
    if (!aberto) return undefined

    function fecharFora(event) {
      if (!containerRef.current?.contains(event.target)) setAberto(false)
    }

    function fecharComEscape(event) {
      if (event.key === 'Escape') {
        setAberto(false)
        triggerRef.current?.focus()
      }
    }

    document.addEventListener('pointerdown', fecharFora)
    document.addEventListener('keydown', fecharComEscape)
    return () => {
      document.removeEventListener('pointerdown', fecharFora)
      document.removeEventListener('keydown', fecharComEscape)
    }
  }, [aberto])

  return (
    <div ref={containerRef} className={`relative min-w-0 ${className}`}>
      <button
        ref={triggerRef}
        type="button"
        aria-label={`Unidade ativa: ${filialAtual?.nome || 'carregando'}. Selecionar unidade`}
        aria-haspopup="menu"
        aria-expanded={aberto}
        aria-controls="menu-seletor-filial"
        disabled={filiais.length === 0}
        onClick={() => setAberto((valor) => !valor)}
        className="group flex w-full min-w-0 items-center gap-3 rounded-xl border border-blue-200/80 bg-white px-3 py-2 text-left shadow-sm transition-all hover:border-blue-400 hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/40 disabled:cursor-wait disabled:opacity-70 dark:border-blue-300/15 dark:bg-slate-900/70 dark:hover:border-blue-300/35"
      >
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-blue-50 to-cyan-100 text-blue-700 dark:from-blue-400/15 dark:to-cyan-400/10 dark:text-cyan-200">
          <Building2 size={18} />
        </span>
        <span className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-500 dark:text-slate-400">
            Unidade ativa
          </span>
          <span className="flex min-w-0 items-center gap-2">
            <span className="shrink-0 rounded-md bg-blue-50 px-1.5 py-0.5 font-mono text-[10px] font-bold tracking-wide text-blue-700 dark:bg-blue-400/10 dark:text-blue-200">
              {filialAtual?.codigo || '...'}
            </span>
            <span className="truncate text-sm font-semibold text-slate-900 dark:text-white">
              {filialAtual?.nome || 'Carregando unidades...'}
            </span>
          </span>
        </span>
        {filialAtual && (
          <span className="hidden shrink-0 rounded-full bg-slate-100 px-2 py-1 text-[10px] font-medium text-slate-600 sm:inline-flex dark:bg-white/[0.06] dark:text-slate-300">
            {filialAtual.eh_matriz ? 'Matriz' : 'Filial'}
          </span>
        )}
        <ChevronDown size={16} aria-hidden="true" className={`shrink-0 text-slate-500 transition-transform group-hover:text-blue-600 dark:text-slate-400 dark:group-hover:text-blue-300 ${aberto ? 'rotate-180' : ''}`} />
      </button>
      {aberto && (
        <div
          id="menu-seletor-filial"
          role="menu"
          aria-label="Selecionar unidade"
          className="anim-fade-up absolute left-0 top-full z-50 mt-2 w-full min-w-[280px] overflow-hidden rounded-2xl border border-slate-200 bg-white p-2 shadow-xl shadow-slate-900/10 dark:border-white/10 dark:bg-[#101827] dark:shadow-black/30"
        >
          <div className="flex items-center justify-between px-3 py-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Trocar unidade</span>
            <span className="text-xs tabular-nums text-slate-400 dark:text-slate-500">{filiais.length} disponíveis</span>
          </div>
          <div className="max-h-72 space-y-1 overflow-y-auto">
            {filiais.map((filial) => {
              const selecionada = filial.id === filialAtual?.id
              return (
                <button
                  key={filial.id}
                  type="button"
                  role="menuitemradio"
                  aria-checked={selecionada}
                  onClick={() => {
                    onChange(filial.id)
                    setAberto(false)
                    triggerRef.current?.focus()
                  }}
                  className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left transition-colors ${
                    selecionada
                      ? 'bg-blue-50 text-blue-900 dark:bg-blue-400/10 dark:text-white'
                      : 'text-slate-700 hover:bg-slate-50 dark:text-slate-300 dark:hover:bg-white/[0.05]'
                  }`}
                >
                  <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${
                    selecionada ? 'bg-blue-100 text-blue-700 dark:bg-blue-300/15 dark:text-blue-200' : 'bg-slate-100 text-slate-500 dark:bg-white/[0.06] dark:text-slate-400'
                  }`}>
                    <Building2 size={16} />
                  </span>
                  <span className="flex min-w-0 flex-1 flex-col">
                    <span className="flex min-w-0 items-center gap-2">
                      <span className="shrink-0 font-mono text-[10px] font-bold tracking-wide text-blue-700 dark:text-blue-300">{filial.codigo}</span>
                      <span className="truncate text-sm font-semibold">{filial.nome}</span>
                    </span>
                    <span className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">{filial.eh_matriz ? 'Unidade matriz' : 'Filial'}</span>
                  </span>
                  {selecionada && <Check size={17} aria-label="Selecionada" className="shrink-0 text-blue-600 dark:text-blue-300" />}
                </button>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}

function Shell() {
  const [menuAberto, setMenuAberto] = useState(false)
  const [notificacoesAbertas, setNotificacoesAbertas] = useState(false)
  const [notificacoes, setNotificacoes] = useState(null)
  const [carregandoNotificacoes, setCarregandoNotificacoes] = useState(false)
  const [erroNotificacoes, setErroNotificacoes] = useState('')
  const [filiais, setFiliais] = useState([])
  const [filialId, setFilialId] = useState(filialAtivaId())
  const user = usuario()
  const navigate = useNavigate()
  const itens = NAV.filter((n) => n.perfis.includes(user.perfil))
  const filialAtual = filiais.find((f) => f.id === filialId) || filiais.find((f) => f.eh_matriz) || filiais[0]

  useEffect(() => {
    api('/filiais?ativas=true')
      .then((lista) => {
        setFiliais(lista)
        const salva = filialAtivaId()
        const preferida = lista.find((f) => f.id === salva)
          || lista.find((f) => f.id === user.filial_id)
          || lista.find((f) => f.eh_matriz)
          || lista[0]
        if (preferida) {
          setFilialId(preferida.id)
          definirFilialAtiva(preferida.id)
        }
      })
      .catch(() => {})
  }, [user.filial_id])

  function trocarFilial(id) {
    const num = Number(id)
    setFilialId(num)
    definirFilialAtiva(num)
    setNotificacoes(null)
  }

  async function alternarNotificacoes() {
    const abrir = !notificacoesAbertas
    setNotificacoesAbertas(abrir)
    if (!abrir || notificacoes !== null || carregandoNotificacoes) return

    setCarregandoNotificacoes(true)
    setErroNotificacoes('')
    try {
      setNotificacoes(await api('/produtos?alerta=true'))
    } catch (err) {
      setErroNotificacoes(err.message)
    } finally {
      setCarregandoNotificacoes(false)
    }
  }

  function sair() {
    limparSessao()
    window.location.replace('/login')
  }

  return (
    <div className="flex min-h-screen">
      {/* sidebar desktop */}
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-56 flex-col bg-[#12366f] text-white lg:flex">
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-44">
          <OndasFundo className="h-full w-full" />
        </div>
        <div className="relative flex h-32 items-center justify-center px-4 py-3">
          <img src="/assets/brand-logo.svg" alt="Pedidos & Estoque" className="h-auto w-48 max-w-full object-contain" />
        </div>
        <nav className="relative mt-2 flex-1 space-y-1 px-3">
          {itens.map((n) => (
              <NavLink
                key={n.id}
                to={n.caminho}
                onClick={() => setMenuAberto(false)}
                className={({ isActive }) => `flex w-full items-center gap-3 rounded-lg px-3.5 py-2.5 text-sm font-medium transition-all ${
                  isActive
                    ? 'bg-[#2477d4] text-white shadow-sm'
                    : 'text-blue-100 hover:bg-white/10 hover:text-white'
                }`}
              >
                <n.icone size={17} />
                {n.rotulo}
              </NavLink>
            ))}
        </nav>
        <div className="relative border-t border-white/10 p-3">
          <div className="flex min-w-0 items-center gap-2.5 rounded-lg px-2 py-2">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white/15 font-display text-sm font-bold text-white">
              {user.nome.slice(0, 2).toUpperCase()}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-white">{user.nome}</p>
              <p className="text-[11px] capitalize text-blue-200">{user.perfil}</p>
            </div>
            <button onClick={sair} title="Sair" className="text-blue-200 transition-colors hover:text-white">
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </aside>

      {/* topbar mobile */}
      <div className="fixed inset-x-0 top-0 z-40 flex items-center justify-between border-b border-slate-200 bg-white/90 px-4 py-3 backdrop-blur-md dark:border-white/[0.06] dark:bg-[#05070f]/90 lg:hidden">
        <div className="flex items-center gap-2.5">
          <img src="/favicon.svg" alt="" className="h-9 w-9" />
          <span className="font-display text-base font-bold leading-tight tracking-tight text-[#12366f] dark:text-white">
            Pedidos <span className="text-cyan-600 dark:text-cyan-300">&amp;</span> Estoque
          </span>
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
              <NavLink key={n.id} to={n.caminho} onClick={() => setMenuAberto(false)} className={({ isActive }) => `flex w-full items-center gap-3 rounded-xl px-3.5 py-3 text-sm ${isActive ? 'bg-cyan-50 text-cyan-700 dark:bg-cyan-400/10 dark:text-cyan-200' : 'text-slate-600 dark:text-slate-300'}`}>
                <n.icone size={17} /> {n.rotulo}
              </NavLink>
            ))}
            <button onClick={sair} className="flex w-full items-center gap-3 rounded-xl px-3.5 py-3 text-sm text-rose-600 dark:text-rose-300">
              <LogOut size={17} /> Sair
            </button>
          </nav>
        </div>
      )}

      {/* conteúdo */}
      <main className="min-w-0 flex-1 px-4 pb-10 pt-16 lg:ml-56 lg:px-6 lg:pt-4">
        <div className="mb-4 lg:hidden">
          <SeletorFilial filiais={filiais} filialAtual={filialAtual} onChange={trocarFilial} className="w-full" />
        </div>
        <header className="mb-4 hidden h-12 items-center justify-between gap-3 lg:flex">
          <SeletorFilial filiais={filiais} filialAtual={filialAtual} onChange={trocarFilial} className="w-[280px]" />
          <div className="flex items-center gap-3">
            <div className="relative">
              <button
                type="button"
                title="Notificações de estoque"
                aria-label="Notificações de estoque"
                aria-expanded={notificacoesAbertas}
                onClick={alternarNotificacoes}
                className="relative rounded-lg p-2 text-slate-500 transition-colors hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-white/5"
              >
              <Bell size={18} />
                {notificacoes?.length > 0 && (
                  <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-500 px-1 text-[9px] font-bold text-white">
                    {notificacoes.length}
                  </span>
                )}
              </button>
              {notificacoesAbertas && (
                <div className="absolute right-0 top-full z-50 mt-2 w-80 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl dark:border-white/10 dark:bg-[#0b101d]">
                  <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3 dark:border-white/[0.06]">
                    <p className="text-sm font-semibold text-slate-800 dark:text-white">Alertas de estoque</p>
                    <button
                      type="button"
                      aria-label="Fechar notificações"
                      onClick={() => setNotificacoesAbertas(false)}
                      className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-white/10 dark:hover:text-white"
                    >
                      <X size={15} />
                    </button>
                  </div>
                  <div className="max-h-80 overflow-y-auto p-2">
                    {carregandoNotificacoes ? (
                      <p className="px-3 py-5 text-center text-sm text-slate-500">Carregando alertas...</p>
                    ) : erroNotificacoes ? (
                      <p role="alert" className="px-3 py-5 text-center text-sm text-rose-600 dark:text-rose-300">{erroNotificacoes}</p>
                    ) : notificacoes?.length ? (
                      notificacoes.map((produto) => (
                        <button
                          key={produto.id}
                          type="button"
                          onClick={() => { setNotificacoesAbertas(false); navigate('/estoque') }}
                          className="flex w-full items-start gap-3 rounded-lg px-3 py-2.5 text-left transition-colors hover:bg-slate-50 dark:hover:bg-white/[0.04]"
                        >
                          <TriangleAlert size={16} className="mt-0.5 shrink-0 text-amber-500" />
                          <span className="min-w-0">
                            <span className="block truncate text-sm font-medium text-slate-800 dark:text-slate-100">{produto.nome}</span>
                            <span className="block text-xs text-slate-500">Estoque {produto.estoque_atual} · mínimo {produto.estoque_minimo}</span>
                          </span>
                        </button>
                      ))
                    ) : (
                      <div className="flex items-center gap-2 px-3 py-5 text-sm text-slate-500">
                        <CircleCheck size={16} className="text-emerald-500" /> Nenhum alerta de estoque.
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
            <ThemeToggle />
            <button
              type="button"
              onClick={() => navigate('/conta')}
              className="flex items-center gap-2 rounded-lg px-2 py-1 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-white/5"
              title="Minha conta"
            >
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-slate-200 text-[10px] font-bold dark:bg-white/10">
                {user.nome.slice(0, 2).toUpperCase()}
              </span>
              {user.nome}
            </button>
          </div>
        </header>
        <Routes>
          <Route path="/dashboard" element={<Dashboard irPara={(id) => navigate(`/${id}`)} filialId={filialId} />} />
          <Route path="/produtos" element={<Produtos perfil={user.perfil} filialId={filialId} />} />
          <Route path="/estoque" element={<Estoque perfil={user.perfil} filialId={filialId} />} />
          <Route path="/pedidos" element={<Pedidos perfil={user.perfil} filialId={filialId} />} />
          <Route path="/clientes" element={<Clientes perfil={user.perfil} />} />
          <Route path="/importacoes" element={<Importacoes perfil={user.perfil} />} />
          <Route path="/assistente" element={<Assistente />} />
          <Route path="/filiais" element={<Filiais perfil={user.perfil} />} />
          <Route path="/acessos" element={<Acessos perfil={user.perfil} usuarioAtual={user} />} />
          <Route path="/auditoria" element={<Auditoria perfil={user.perfil} />} />
          <Route path="/configuracoes" element={<Configuracoes perfil={user.perfil} />} />
          <Route path="/conta" element={<Conta />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </main>
    </div>
  )
}

export default function App() {
  const logado = !!usuario()
  return (
    <ThemeProvider>
      <ToastProvider>
        <BrowserRouter>
          {logado ? (
            <Routes>
              <Route path="/login" element={<Navigate to="/dashboard" replace />} />
              <Route path="/*" element={<Shell />} />
            </Routes>
          ) : (
            <Routes>
              <Route path="*" element={<Login aoEntrar={() => window.location.replace('/dashboard')} />} />
            </Routes>
          )}
        </BrowserRouter>
      </ToastProvider>
    </ThemeProvider>
  )
}
