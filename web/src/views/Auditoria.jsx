import { useEffect, useState } from 'react'
import { ScrollText, ShieldCheck, CircleX } from 'lucide-react'
import { api } from '../api.js'
import { PageBanner, Badge, useToast } from '../ui'

const ACOES = {
  'auth.login': 'Login',
  'usuario.criar': 'Usuário criado',
  'usuario.atualizar': 'Usuário atualizado',
  'auth.alterar_senha': 'Senha alterada',
  'pedido.criar': 'Pedido criado',
  'pedido.confirmar': 'Pedido confirmado',
  'pedido.cancelar': 'Pedido cancelado',
  'estoque.movimentar': 'Movimentação de estoque',
  'assistente.perguntar': 'Consulta IA',
  'assistente.sql_bloqueado': 'SQL bloqueado',
  'config.atualizar': 'Configuração',
  'telegram.teste': 'Teste Telegram',
  'telegram.alerta_estoque': 'Alerta Telegram (estoque)',
  'telegram.alerta_falha': 'Falha Telegram (estoque)',
  'telegram.pedido': 'Telegram (pedido)',
  'telegram.pedido_falha': 'Falha Telegram (pedido)',
  'filial.criar': 'Filial criada',
  'filial.atualizar': 'Filial atualizada',
  'filial.desativar': 'Filial desativada',
}

export default function Auditoria({ perfil }) {
  const [eventos, setEventos] = useState(null)
  const toast = useToast()

  useEffect(() => {
    if (perfil !== 'admin') return
    api('/auditoria?limite=80')
      .then(setEventos)
      .catch((err) => {
        toast.erro(err.message)
        setEventos([])
      })
  }, [perfil])

  if (perfil !== 'admin') {
    return <div className="glass p-8 text-sm text-slate-500">Somente administradores acessam a auditoria.</div>
  }

  if (eventos === null) {
    return <div className="glass h-96 skeleton" />
  }

  return (
    <div className="space-y-5">
      <PageBanner
        imagem="/assets/light-waves.png"
        icone={ScrollText}
        titulo="Auditoria"
        sub="Trilha corporativa de ações sensíveis"
      />

      <div className="glass overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="border-b border-slate-100 bg-slate-50 text-xs uppercase tracking-wide text-slate-500 dark:border-white/[0.06] dark:bg-white/[0.03] dark:text-slate-400">
              <tr>
                <th className="px-4 py-3 font-medium">Quando</th>
                <th className="px-4 py-3 font-medium">Ação</th>
                <th className="px-4 py-3 font-medium">Recurso</th>
                <th className="px-4 py-3 font-medium">Detalhe</th>
                <th className="px-4 py-3 font-medium">IP</th>
                <th className="px-4 py-3 font-medium">Status</th>
              </tr>
            </thead>
            <tbody>
              {eventos.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                    Nenhum evento registrado ainda.
                  </td>
                </tr>
              ) : (
                eventos.map((ev) => (
                  <tr key={ev.id} className="border-b border-slate-50 last:border-0 dark:border-white/[0.04]">
                    <td className="whitespace-nowrap px-4 py-3 text-slate-600 dark:text-slate-300">
                      {ev.created_at ? new Date(ev.created_at).toLocaleString('pt-BR') : '—'}
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-800 dark:text-slate-100">
                      {ACOES[ev.acao] || ev.acao}
                    </td>
                    <td className="px-4 py-3 text-slate-600 dark:text-slate-300">
                      {ev.recurso}{ev.recurso_id != null ? ` #${ev.recurso_id}` : ''}
                    </td>
                    <td className="max-w-xs truncate px-4 py-3 text-slate-500" title={ev.detalhe}>
                      {ev.detalhe || '—'}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-500">{ev.ip || '—'}</td>
                    <td className="px-4 py-3">
                      {ev.sucesso ? (
                        <Badge cor="verde"><span className="inline-flex items-center gap-1"><ShieldCheck size={12} /> OK</span></Badge>
                      ) : (
                        <Badge cor="vermelho"><span className="inline-flex items-center gap-1"><CircleX size={12} /> Falha</span></Badge>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
