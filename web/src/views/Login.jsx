import { useState } from 'react'
import { LogIn, ShieldCheck, BarChart3, Boxes } from 'lucide-react'
import { api, salvarSessao } from '../api'
import { LogoMark } from '../art'
import { ThemeToggle } from '../ui'

export default function Login({ aoEntrar }) {
  const [email, setEmail] = useState('admin@local')
  const [senha, setSenha] = useState('admin123')
  const [erro, setErro] = useState('')
  const [carregando, setCarregando] = useState(false)

  async function entrar(e) {
    e.preventDefault()
    setErro('')
    setCarregando(true)
    try {
      const { access_token } = await api('/auth/login', { method: 'POST', body: { email, senha } })
      const resp = await fetch('/api/auth/me', { headers: { Authorization: `Bearer ${access_token}` } })
      if (!resp.ok) throw new Error('Falha ao carregar perfil')
      salvarSessao(access_token, await resp.json())
      aoEntrar()
    } catch (err) {
      setErro(err.message)
    } finally {
      setCarregando(false)
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      {/* painel de marca */}
      <div className="relative hidden overflow-hidden lg:block">
        <div className="absolute inset-0 bg-gradient-to-br from-white via-[#eef2fb] to-[#e8f6fb] dark:from-[#0b101d] dark:via-[#05070f] dark:to-[#0b101d]" />
        <div className="anim-drift absolute -left-24 top-1/4 h-96 w-96 rounded-full bg-indigo-300/40 dark:bg-indigo-500/25 blur-[110px]" />
        <div className="anim-drift absolute bottom-0 right-0 h-80 w-80 rounded-full bg-cyan-300/40 dark:bg-cyan-400/20 blur-[100px]" style={{ animationDelay: '-6s' }} />
        <div
          className="absolute inset-0 opacity-[0.06]"
          style={{
            backgroundImage: 'linear-gradient(rgba(15,23,42,0.6) 1px, transparent 1px), linear-gradient(90deg, rgba(15,23,42,0.6) 1px, transparent 1px)',
            backgroundSize: '44px 44px',
          }}
        />
        <div className="relative flex h-full flex-col justify-between p-12">
          <div className="flex items-center gap-3">
            <LogoMark className="h-10 w-10" />
            <span className="font-display text-lg font-bold tracking-tight text-slate-900 dark:text-white">
              Pedidos<span className="gradient-text">&amp;Estoque</span>
            </span>
          </div>
          <div className="max-w-md">
            <h1 className="font-display text-5xl font-bold leading-[1.05] tracking-tight text-slate-900 dark:text-white">
              Operação de vendas em
              <span className="gradient-text"> tempo real</span>.
            </h1>
            <p className="mt-5 text-base leading-relaxed text-slate-600 dark:text-slate-300 dark:text-slate-400">
              Estoque com baixa atômica, pedidos concorrentes seguros e um assistente que traduz
              suas perguntas em dados.
            </p>
            <ul className="mt-8 space-y-3 text-sm text-slate-600 dark:text-slate-300 dark:text-slate-400">
              {[
                [Boxes, 'Controle de estoque com alertas de mínimo'],
                [BarChart3, 'Painel com faturamento e mais vendidos'],
                [ShieldCheck, 'Consultas por IA sempre somente leitura'],
              ].map(([Ic, txt], i) => (
                <li key={i} className="anim-fade-up flex items-center gap-3" style={{ animationDelay: `${200 + i * 120}ms` }}>
                  <span className="rounded-lg border border-slate-200 dark:border-white/10 bg-white p-1.5 text-cyan-600 shadow-sm">
                    <Ic size={16} />
                  </span>
                  {txt}
                </li>
              ))}
            </ul>
          </div>
          <p className="font-mono text-xs text-slate-400 dark:text-slate-500">v0.1.0 — MVP interno</p>
        </div>
      </div>

      {/* formulário */}
      <div className="relative flex items-center justify-center p-6">
        <div className="absolute right-5 top-5"><ThemeToggle /></div>
        <div className="anim-fade-up w-full max-w-sm">
          <div className="mb-8 flex items-center gap-3 lg:hidden">
            <LogoMark className="h-9 w-9" />
            <span className="font-display text-lg font-bold text-slate-900 dark:text-white">
              Pedidos<span className="gradient-text">&amp;Estoque</span>
            </span>
          </div>
          <h2 className="font-display text-2xl font-bold text-slate-900 dark:text-white">Acessar painel</h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400 dark:text-slate-500">Entre com suas credenciais para continuar.</p>
          <form onSubmit={entrar} className="mt-8 space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400 dark:text-slate-500">Email</label>
              <input className="input-dark" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400 dark:text-slate-500">Senha</label>
              <input className="input-dark" type="password" value={senha} onChange={(e) => setSenha(e.target.value)} autoComplete="current-password" />
            </div>
            {erro && (
              <p className="rounded-xl border border-rose-500/25 bg-rose-50 px-3 py-2 text-sm text-rose-700">{erro}</p>
            )}
            <button className="btn-neon flex w-full items-center justify-center gap-2" disabled={carregando}>
              {carregando ? 'Entrando...' : (<><LogIn size={16} /> Entrar</>)}
            </button>
          </form>
          <p className="mt-6 rounded-xl border border-slate-200 bg-white/70 px-3 py-2.5 dark:border-white/[0.06] dark:bg-white/[0.02] text-center font-mono text-xs text-slate-500 dark:text-slate-400 dark:text-slate-500">
            ambiente de testes: admin@local · admin123
          </p>
        </div>
      </div>
    </div>
  )
}
