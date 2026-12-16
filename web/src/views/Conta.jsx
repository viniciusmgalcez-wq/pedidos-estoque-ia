import { useEffect, useState } from 'react'
import { UserRound, KeyRound, Send, Trash2, CircleCheck, CircleAlert } from 'lucide-react'
import { api, usuario as lerUsuario } from '../api.js'
import { PageBanner, Badge, useToast } from '../ui'

export default function Conta() {
  const toast = useToast()
  const user = lerUsuario()
  const [enviando, setEnviando] = useState(false)
  const [vinculo, setVinculo] = useState(null)
  const [carregandoTg, setCarregandoTg] = useState(true)
  const [chatId, setChatId] = useState('')
  const [criandoTg, setCriandoTg] = useState(false)
  const [removendoTg, setRemovendoTg] = useState(false)
  const [versaoTg, setVersaoTg] = useState(0)

  useEffect(() => {
    let ativo = true
    api('/auth/telegram')
      .then((v) => {
        if (ativo) setVinculo(v)
      })
      .catch((err) => {
        if (ativo) toast.erro(err.message)
      })
      .finally(() => {
        if (ativo) setCarregandoTg(false)
      })
    return () => {
      ativo = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [versaoTg])

  async function criarVinculo(e) {
    e.preventDefault()
    if (!chatId.trim()) {
      toast.erro('Informe o chat_id do Telegram')
      return
    }
    setCriandoTg(true)
    try {
      const criado = await api('/auth/telegram', {
        method: 'POST',
        body: { chat_id: chatId.trim() },
      })
      setChatId('')
      if (criado.teste_enviado) {
        toast.ok(`Vínculo criado · mensagem de teste enviada ao chat ${criado.chat_id_mascarado}`)
      } else {
        toast.erro(`Vínculo criado, mas o teste falhou: ${criado.teste_detalhe || 'sem detalhe'}`)
      }
      setVersaoTg((v) => v + 1)
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setCriandoTg(false)
    }
  }

  async function removerVinculo() {
    if (!window.confirm(`Remover seu vínculo com o chat ${vinculo.chat_id_mascarado}?`)) return
    setRemovendoTg(true)
    try {
      await api('/auth/telegram', { method: 'DELETE' })
      toast.ok('Vínculo com o Telegram removido')
      setVinculo(null)
      setVersaoTg((v) => v + 1)
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setRemovendoTg(false)
    }
  }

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

      <div className="glass space-y-3 p-5">
        <div className="mb-1 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-semibold text-slate-800 dark:text-white">
            <Send size={18} className="text-sky-600" /> Meu Telegram
          </div>
          {carregandoTg ? null : vinculo ? (
            <Badge cor="verde"><span className="inline-flex items-center gap-1"><CircleCheck size={12} /> Vinculado · chat {vinculo.chat_id_mascarado}</span></Badge>
          ) : (
            <Badge cor="amarelo"><span className="inline-flex items-center gap-1"><CircleAlert size={12} /> Sem vínculo</span></Badge>
          )}
        </div>
        {carregandoTg ? (
          <div className="h-16 skeleton" />
        ) : vinculo ? (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 dark:border-white/10">
            <div>
              <p className="text-sm font-medium text-slate-800 dark:text-white">chat {vinculo.chat_id_mascarado}</p>
              <p className="text-xs text-slate-500">Resumo diário às {vinculo.horario_resumo}</p>
            </div>
            <button
              type="button"
              onClick={removerVinculo}
              disabled={removendoTg}
              className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-xs font-medium text-rose-700 disabled:opacity-50 dark:border-rose-400/20 dark:bg-rose-400/10 dark:text-rose-300"
            >
              <Trash2 size={14} /> {removendoTg ? 'Removendo…' : 'Remover vínculo'}
            </button>
          </div>
        ) : (
          <form onSubmit={criarVinculo} className="space-y-3">
            <p className="text-sm text-slate-500">
              Envie uma mensagem ao bot da empresa no Telegram e informe aqui o seu chat_id para receber o resumo
              diário. Ao vincular, o bot envia uma mensagem de teste.
            </p>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-500">chat_id do Telegram</label>
              <input
                value={chatId}
                onChange={(e) => setChatId(e.target.value)}
                placeholder="Ex.: 123456789 ou -100…"
                maxLength={64}
                className="input-dark"
              />
            </div>
            <button
              type="submit"
              disabled={criandoTg}
              className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60"
            >
              <Send size={15} /> {criandoTg ? 'Vinculando…' : 'Vincular e testar'}
            </button>
          </form>
        )}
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
