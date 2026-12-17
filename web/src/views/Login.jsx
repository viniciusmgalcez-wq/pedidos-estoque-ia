import { useState } from 'react'
import { LogIn, ShieldCheck, BarChart3, Boxes } from 'lucide-react'
import { api, salvarSessao } from '../api.js'
import { ThemeToggle } from '../ui'
import { LogoMark } from '../art'

export default function Login({ aoEntrar }) {
  const [email, setEmail] = useState('admin@local')
  const [senha, setSenha] = useState('admin123')
  const [lembrar, setLembrar] = useState(true)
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
    <div className="grid min-h-screen lg:grid-cols-[1.05fr_0.95fr]">
      {/* painel de marca */}
      <div className="relative hidden overflow-hidden bg-[#071c42] lg:block">
        <img
          src="/assets/banners/login-hero.webp"
          alt=""
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 h-full w-full object-cover object-right-bottom opacity-95"
        />
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-r from-[#071c42]/95 via-[#0a2a63]/75 to-[#071c42]/20" />
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#071c42]/80 via-transparent to-[#071c42]/45" />
        <div className="anim-drift pointer-events-none absolute -right-20 -top-20 h-96 w-96 rounded-full bg-cyan-300/15 blur-[100px]" />
        <div className="anim-drift pointer-events-none absolute bottom-0 left-0 h-80 w-80 rounded-full bg-blue-300/15 blur-[100px]" style={{ animationDelay: '-6s' }} />
        <div
          className="absolute inset-0 opacity-[0.06]"
          style={{
            backgroundImage: 'linear-gradient(rgba(255,255,255,0.35) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.35) 1px, transparent 1px)',
            backgroundSize: '44px 44px',
          }}
        />
        <div className="relative flex h-full flex-col justify-between p-12">
          <div className="flex items-center">
            <img src="/assets/brand-logo.svg" alt="Pedidos & Estoque" className="h-16 w-64 object-contain" />
          </div>
          <div className="max-w-md">
            <h1 className="font-display text-5xl font-bold leading-[1.05] tracking-tight text-white">
              Operação de vendas em
              <span className="text-cyan-200"> tempo real</span>.
            </h1>
            <p className="mt-5 text-base leading-relaxed text-blue-100">
              Estoque com baixa atômica, pedidos concorrentes seguros e um assistente que traduz
              suas perguntas em dados.
            </p>
            <ul className="mt-8 space-y-3 text-sm text-blue-50">
              {[
                [Boxes, 'Controle de estoque com alertas de mínimo'],
                [BarChart3, 'Painel com faturamento e mais vendidos'],
                [ShieldCheck, 'Consultas por IA sempre somente leitura'],
              ].map(([Ic, txt], i) => (
                <li key={i} className="anim-fade-up flex items-center gap-3" style={{ animationDelay: `${200 + i * 120}ms` }}>
                  <span className="rounded-lg border border-white/20 bg-white/10 p-1.5 text-cyan-200 shadow-sm">
                    <Ic size={16} />
                  </span>
                  {txt}
                </li>
              ))}
            </ul>
          </div>
          <p className="font-mono text-xs text-blue-200/70">v0.1.0 — MVP interno</p>
        </div>
      </div>

      {/* formulário */}
      <div className="relative flex items-center justify-center p-6">
        <div className="absolute right-5 top-5"><ThemeToggle /></div>
        <div className="anim-fade-up w-full max-w-sm">
          <div className="mb-8 flex items-center gap-2.5 lg:hidden">
            <LogoMark className="h-10 w-10" />
            <span className="font-display text-lg font-bold tracking-tight text-[#12366f] dark:text-white">
              Pedidos <span className="text-cyan-600 dark:text-cyan-300">&amp;</span> Estoque
            </span>
          </div>
          <h2 className="font-display text-3xl font-bold text-slate-900 dark:text-white">Bem-vindo de volta!</h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400 dark:text-slate-500">Faça login para continuar</p>
          <form onSubmit={entrar} className="mt-8 space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-600 dark:text-slate-400">Usuário ou e-mail</label>
              <input className="input-dark" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-600 dark:text-slate-400">Senha</label>
              <input className="input-dark" type="password" value={senha} onChange={(e) => setSenha(e.target.value)} autoComplete="current-password" required />
            </div>
            <div className="flex items-center justify-between text-sm">
              <label className="flex items-center gap-2 text-slate-600 dark:text-slate-300">
                <input type="checkbox" checked={lembrar} onChange={(e) => setLembrar(e.target.checked)} className="accent-blue-600" />
                Lembrar acesso
              </label>
              <button type="button" className="font-medium text-blue-600 hover:underline" onClick={() => setErro('Recuperação de senha será integrada ao provedor de identidade.')}>
                Esqueci minha senha
              </button>
            </div>
            {erro && (
              <p className="rounded-xl border border-rose-500/25 bg-rose-50 px-3 py-2 text-sm text-rose-700">{erro}</p>
            )}
            <button className="btn-neon flex w-full items-center justify-center gap-2" disabled={carregando}>
              {carregando ? 'Entrando...' : (<><LogIn size={16} /> Entrar</>)}
            </button>
          </form>
          <div className="my-5 flex items-center gap-3 text-xs text-slate-400">
            <span className="h-px flex-1 bg-slate-200 dark:bg-white/10" /> ou <span className="h-px flex-1 bg-slate-200 dark:bg-white/10" />
          </div>
          <button
            type="button"
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 dark:border-white/10 dark:bg-white/[0.03] dark:text-slate-200"
            onClick={() => setErro('Login Microsoft ainda não está configurado no backend.')}
          >
            <span className="grid grid-cols-2 gap-0.5"><i className="h-2 w-2 bg-[#f35325]" /><i className="h-2 w-2 bg-[#81bc06]" /><i className="h-2 w-2 bg-[#05a6f0]" /><i className="h-2 w-2 bg-[#ffba08]" /></span>
            Entrar com Microsoft
          </button>
          <p className="mt-6 rounded-xl border border-slate-200 bg-white/70 px-3 py-2.5 dark:border-white/[0.06] dark:bg-white/[0.02] text-center font-mono text-xs text-slate-500 dark:text-slate-400 dark:text-slate-500">
            ambiente de testes: admin@local · admin123
          </p>
        </div>
      </div>
    </div>
  )
}
