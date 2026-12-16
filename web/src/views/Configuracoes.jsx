import { useEffect, useState } from 'react'
import { Building2, Bell, Shield, Save, KeyRound, Send, CircleCheck, CircleAlert, Clock, Trash2 } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api.js'
import { PageBanner, Badge, useToast } from '../ui'

export default function Configuracoes({ perfil }) {
  const toast = useToast()
  const navigate = useNavigate()
  const [cfg, setCfg] = useState(null)
  const [statusTg, setStatusTg] = useState(null)
  const [vinculos, setVinculos] = useState([])
  const [usuarios, setUsuarios] = useState([])
  const [novoVinculo, setNovoVinculo] = useState({ usuario_id: '', chat_id: '' })
  const [criandoVinculo, setCriandoVinculo] = useState(false)
  const [horariosVinculos, setHorariosVinculos] = useState({})
  const [removendoId, setRemovendoId] = useState(null)
  const [salvando, setSalvando] = useState(false)
  const [testando, setTestando] = useState(false)

  async function carregar() {
    try {
      const [c, s, v, u] = await Promise.all([
        api('/configuracoes'),
        api('/mensageria/telegram/status'),
        api('/configuracoes/telegram/vinculos'),
        api('/configuracoes/usuarios'),
      ])
      setCfg(c)
      setStatusTg(s)
      setVinculos(v)
      setUsuarios(u)
    } catch (err) {
      toast.erro(err.message)
    }
  }

  useEffect(() => {
    if (perfil === 'admin') carregar()
  }, [perfil])

  async function salvar(e) {
    e.preventDefault()
    const f = e.target
    setSalvando(true)
    try {
      const atualizado = await api('/configuracoes', {
        method: 'PATCH',
        body: {
          empresa_nome: f.empresa_nome.value.trim(),
          unidade_nome: f.unidade_nome.value.trim(),
          alertas_estoque: f.alertas_estoque.checked,
          exigir_confirmacao_cancelamento: f.exigir_confirmacao.checked,
          telegram_alertas_estoque: f.telegram_estoque.checked,
          telegram_alertas_pedidos: f.telegram_pedidos.checked,
        },
      })
      setCfg(atualizado)
      toast.ok('Configurações salvas')
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setSalvando(false)
    }
  }

  async function testarTelegram() {
    setTestando(true)
    try {
      const resp = await api('/mensageria/telegram/teste', { method: 'POST' })
      toast.ok(resp.detalhe || 'Mensagem enviada')
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setTestando(false)
    }
  }

  async function criarVinculo() {
    if (!novoVinculo.usuario_id || !novoVinculo.chat_id.trim()) {
      toast.erro('Selecione o usuário e informe o chat_id do Telegram')
      return
    }
    setCriandoVinculo(true)
    try {
      const criado = await api('/configuracoes/telegram/vinculos', {
        method: 'POST',
        body: { usuario_id: Number(novoVinculo.usuario_id), chat_id: novoVinculo.chat_id.trim() },
      })
      setNovoVinculo({ usuario_id: '', chat_id: '' })
      if (criado.teste_enviado) {
        toast.ok(`Vínculo criado · teste enviado ao chat ${criado.chat_id_mascarado}`)
      } else {
        toast.erro(`Vínculo criado, mas o teste falhou: ${criado.teste_detalhe || 'sem detalhe'}`)
      }
      await carregar()
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setCriandoVinculo(false)
    }
  }

  async function salvarHorario(vinculo) {
    const valor = horariosVinculos[vinculo.id]
    if (!valor || valor === vinculo.horario_resumo) return
    try {
      const atualizado = await api(`/configuracoes/telegram/vinculos/${vinculo.id}`, {
        method: 'PATCH',
        body: { horario_resumo: valor },
      })
      setVinculos((atuais) => atuais.map((v) => (v.id === atualizado.id ? atualizado : v)))
      setHorariosVinculos((h) => ({ ...h, [vinculo.id]: undefined }))
      toast.ok(`Horário de resumo de ${atualizado.usuario_nome || 'usuário'} alterado para ${atualizado.horario_resumo}`)
    } catch (err) {
      toast.erro(err.message)
    }
  }

  async function removerVinculo(vinculo) {
    const nome = vinculo.usuario_nome || `usuário #${vinculo.usuario_id}`
    if (!window.confirm(`Remover o vínculo de ${nome} com o chat ${vinculo.chat_id_mascarado}?`)) return
    setRemovendoId(vinculo.id)
    try {
      await api(`/configuracoes/telegram/vinculos/${vinculo.id}`, { method: 'DELETE' })
      toast.ok(`Vínculo de ${nome} removido`)
      await carregar()
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setRemovendoId(null)
    }
  }

  if (perfil !== 'admin') {
    return <div className="glass p-8 text-sm text-slate-500">Somente administradores podem acessar configurações.</div>
  }

  if (!cfg) {
    return <div className="glass h-64 skeleton" />
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <PageBanner
        arte="ondas"
        icone={Building2}
        titulo="Configurações"
        sub="Unidade, Telegram e preferências de segurança"
      />

      <button
        type="button"
        onClick={() => navigate('/acessos')}
        className="glass flex w-full items-center justify-between gap-3 p-5 text-left transition-colors hover:bg-slate-50 dark:hover:bg-white/[0.03]"
      >
        <div className="flex items-center gap-3">
          <span className="rounded-xl bg-blue-50 p-2.5 text-blue-600 dark:bg-white/[0.06] dark:text-blue-300">
            <KeyRound size={18} />
          </span>
          <div>
            <p className="font-semibold text-slate-800 dark:text-white">Gestão de acessos</p>
            <p className="text-sm text-slate-500">Criar contas, alterar perfis e redefinir senhas</p>
          </div>
        </div>
        <span className="text-sm font-medium text-blue-600">Abrir →</span>
      </button>

      <form onSubmit={salvar} className="space-y-4">
        <div className="glass p-5">
          <div className="mb-4 flex items-center gap-2 font-semibold text-slate-800 dark:text-white">
            <Building2 size={18} className="text-blue-600" /> Dados da unidade
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-500">Nome da empresa</label>
              <input name="empresa_nome" className="input-dark" defaultValue={cfg.empresa_nome} required maxLength={160} />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-500">Unidade principal</label>
              <input name="unidade_nome" className="input-dark" defaultValue={cfg.unidade_nome} required maxLength={120} />
            </div>
          </div>
        </div>

        <div className="glass p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 font-semibold text-slate-800 dark:text-white">
              <Send size={18} className="text-sky-600" /> Mensageria Telegram
            </div>
            {statusTg?.configurado ? (
              <Badge cor="verde"><span className="inline-flex items-center gap-1"><CircleCheck size={12} /> Conectado{statusTg.chat_id_mascarado ? <> · chat {statusTg.chat_id_mascarado}</> : null}</span></Badge>
            ) : (
              <Badge cor="amarelo"><span className="inline-flex items-center gap-1"><CircleAlert size={12} /> Configure TELEGRAM_BOT_TOKEN no .env</span></Badge>
            )}
          </div>
          <p className="mb-4 text-sm text-slate-500">
            Credenciais vêm de <code className="rounded bg-slate-100 px-1 dark:bg-white/10">TELEGRAM_BOT_TOKEN</code> no servidor.
            Cada mensagem vai ao chat do vínculo ativo de cada usuário (o chat global antigo é opcional, apenas fallback).
            Alertas disparam só na transição para estoque baixo (evita spam).
          </p>
          <div className="space-y-3">
            <label className="flex items-center justify-between gap-3 text-sm text-slate-600 dark:text-slate-300">
              <span>Enviar alerta quando o estoque cair no mínimo</span>
              <input name="telegram_estoque" type="checkbox" defaultChecked={cfg.telegram_alertas_estoque} className="accent-blue-600" />
            </label>
            <label className="flex items-center justify-between gap-3 text-sm text-slate-600 dark:text-slate-300">
              <span>Enviar resumo ao confirmar pedido</span>
              <input name="telegram_pedidos" type="checkbox" defaultChecked={cfg.telegram_alertas_pedidos} className="accent-blue-600" />
            </label>
          </div>
          <button
            type="button"
            disabled={testando || !statusTg?.configurado}
            onClick={testarTelegram}
            className="mt-4 inline-flex items-center gap-2 rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-sm font-medium text-sky-800 disabled:opacity-50 dark:border-sky-400/20 dark:bg-sky-400/10 dark:text-sky-200"
          >
            <Send size={15} /> {testando ? 'Enviando…' : 'Enviar mensagem de teste'}
          </button>

          <div className="mt-5 border-t border-slate-200 pt-4 dark:border-white/10">
            <p className="mb-1 text-sm font-medium text-slate-700 dark:text-slate-200">Vínculos de usuários</p>
            <p className="mb-3 text-sm text-slate-500">
              Cada usuário vinculado recebe o resumo do pedido no horário escolhido. Ao criar o vínculo, o bot envia
              uma mensagem de teste ao chat informado.
            </p>
            {vinculos.length === 0 ? (
              <p className="mb-3 text-sm text-slate-500">Nenhum usuário vinculado ainda.</p>
            ) : (
              <ul className="mb-3 space-y-2">
                {vinculos.map((v) => {
                  const nome = v.usuario_nome || `Usuário #${v.usuario_id}`
                  return (
                    <li
                      key={v.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 dark:border-white/10"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-slate-800 dark:text-white">{nome}</p>
                        <p className="text-xs text-slate-500">chat {v.chat_id_mascarado}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <label className="flex items-center gap-1.5 text-xs text-slate-500">
                          <Clock size={14} /> Resumo às
                          <input
                            type="time"
                            value={horariosVinculos[v.id] ?? v.horario_resumo}
                            onChange={(e) => setHorariosVinculos((h) => ({ ...h, [v.id]: e.target.value }))}
                            onBlur={() => salvarHorario(v)}
                            aria-label={`Horário do resumo de ${nome}`}
                            className="input-dark w-28 px-2 py-1 text-xs"
                          />
                        </label>
                        <button
                          type="button"
                          onClick={() => removerVinculo(v)}
                          disabled={removendoId === v.id}
                          aria-label={`Remover vínculo de ${nome}`}
                          className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-xs font-medium text-rose-700 disabled:opacity-50 dark:border-rose-400/20 dark:bg-rose-400/10 dark:text-rose-300"
                        >
                          <Trash2 size={14} /> {removendoId === v.id ? 'Removendo…' : 'Remover'}
                        </button>
                      </div>
                    </li>
                  )
                })}
              </ul>
            )}
            <div className="flex flex-wrap items-end gap-2">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-500">Usuário</label>
                <select
                  value={novoVinculo.usuario_id}
                  onChange={(e) => setNovoVinculo((n) => ({ ...n, usuario_id: e.target.value }))}
                  aria-label="Usuário para novo vínculo"
                  className="input-dark min-w-48"
                >
                  <option value="">Selecione…</option>
                  {usuarios.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.nome} ({u.email})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-500">chat_id do Telegram</label>
                <input
                  value={novoVinculo.chat_id}
                  onChange={(e) => setNovoVinculo((n) => ({ ...n, chat_id: e.target.value }))}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') e.preventDefault()
                  }}
                  placeholder="Ex.: 123456789 ou -100…"
                  maxLength={64}
                  aria-label="chat_id do Telegram"
                  className="input-dark w-56"
                />
              </div>
              <button
                type="button"
                onClick={criarVinculo}
                disabled={criandoVinculo}
                className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-3 py-2 text-sm font-semibold text-white disabled:opacity-60"
              >
                <Send size={15} /> {criandoVinculo ? 'Criando…' : 'Vincular e testar'}
              </button>
            </div>
          </div>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div className="glass p-5">
            <div className="mb-4 flex items-center gap-2 font-semibold text-slate-800 dark:text-white">
              <Bell size={18} className="text-amber-600" /> Notificações
            </div>
            <label className="flex items-center justify-between text-sm text-slate-600 dark:text-slate-300">
              <span>Alertas de estoque mínimo (app + Telegram)</span>
              <input name="alertas_estoque" type="checkbox" defaultChecked={cfg.alertas_estoque} className="accent-blue-600" />
            </label>
          </div>
          <div className="glass p-5">
            <div className="mb-4 flex items-center gap-2 font-semibold text-slate-800 dark:text-white">
              <Shield size={18} className="text-emerald-600" /> Segurança
            </div>
            <label className="flex items-center justify-between text-sm text-slate-600 dark:text-slate-300">
              <span>Exigir confirmação em cancelamentos</span>
              <input name="exigir_confirmacao" type="checkbox" defaultChecked={cfg.exigir_confirmacao_cancelamento} className="accent-blue-600" />
            </label>
          </div>
        </div>

        <button
          disabled={salvando}
          className="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60"
        >
          <Save size={16} /> {salvando ? 'Salvando…' : 'Salvar configurações'}
        </button>
      </form>
    </div>
  )
}
