import { useState } from 'react'
import { UserRound, KeyRound } from 'lucide-react'
import { api, usuario as lerUsuario } from '../api.js'
import { PageBanner, Badge, useToast } from '../ui'

export default function Conta() {
  const toast = useToast()
  const user = lerUsuario()
  const [enviando, setEnviando] = useState(false)

  async function alterarSenha(e) {
    e.preventDefault()
    const f = e.target
    if (f.nova.value !== f.confirma.value) {
      toast.erro('As senhas novas não coincidem')
      return
    }
    setEnviando(true)
    try {
      await api('/auth/alterar-senha', {
        method: 'POST',
        body: {
          senha_atual: f.atual.value,
          senha_nova: f.nova.value,
        },
      })
      toast.ok('Senha alterada')
      f.reset()
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <PageBanner
        arte="ondas"
        icone={UserRound}
        titulo="Minha conta"
        sub="Dados do seu acesso e alteração de senha"
      />

      <div className="glass flex items-center gap-4 p-5">
        <span className="flex h-14 w-14 items-center justify-center rounded-full bg-blue-50 font-display text-lg font-bold text-blue-700 dark:bg-white/10 dark:text-blue-200">
          {user.nome.slice(0, 2).toUpperCase()}
        </span>
        <div className="min-w-0">
          <p className="truncate font-display text-lg font-semibold text-slate-900 dark:text-white">{user.nome}</p>
          <p className="truncate text-sm text-slate-500">{user.email || '—'}</p>
          <div className="mt-2"><Badge cor="azul">{user.perfil}</Badge></div>
        </div>
      </div>

      <form onSubmit={alterarSenha} className="glass space-y-3 p-5">
        <div className="mb-1 flex items-center gap-2 font-semibold text-slate-800 dark:text-white">
          <KeyRound size={18} className="text-blue-600" /> Alterar minha senha
        </div>
        <div>
          <label className="mb-1.5 block text-xs font-medium text-slate-500">Senha atual</label>
          <input name="atual" type="password" className="input-dark" required autoComplete="current-password" />
        </div>
        <div>
          <label className="mb-1.5 block text-xs font-medium text-slate-500">Nova senha</label>
          <input name="nova" type="password" className="input-dark" required minLength={8} autoComplete="new-password" />
        </div>
        <div>
          <label className="mb-1.5 block text-xs font-medium text-slate-500">Confirmar nova senha</label>
          <input name="confirma" type="password" className="input-dark" required minLength={8} autoComplete="new-password" />
        </div>
        <button
          disabled={enviando}
          className="rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60"
        >
          {enviando ? 'Salvando…' : 'Atualizar senha'}
        </button>
      </form>
    </div>
  )
}
