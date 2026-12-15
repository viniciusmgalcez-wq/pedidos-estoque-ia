import { useEffect, useMemo, useState } from 'react'
import {
  KeyRound, Plus, Pencil, UserCheck, UserX, Key, Shield, Trash2,
} from 'lucide-react'
import { api } from '../api.js'
import { Badge, Modal, PageBanner, SearchField, SelectField, Vazio, useToast } from '../ui'

const PERFIS = [
  { valor: 'admin', rotulo: 'Administrador', desc: 'Acesso total, configurações e auditoria' },
  { valor: 'vendedor', rotulo: 'Vendedor', desc: 'Clientes, pedidos e consultoria' },
  { valor: 'estoquista', rotulo: 'Estoquista', desc: 'Produtos e movimentações de estoque' },
]

function gerarSenha() {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$'
  let s = ''
  for (let i = 0; i < 12; i++) s += chars[Math.floor(Math.random() * chars.length)]
  return s
}

export default function Acessos({ perfil, usuarioAtual }) {
  const toast = useToast()
  const [usuarios, setUsuarios] = useState(null)
  const [busca, setBusca] = useState('')
  const [filtroPerfil, setFiltroPerfil] = useState('todos')
  const [filtroStatus, setFiltroStatus] = useState('todos')
  const [modalCriar, setModalCriar] = useState(false)
  const [editando, setEditando] = useState(null)
  const [resetSenha, setResetSenha] = useState(null)
  const [removendo, setRemovendo] = useState(null)
  const [senha, setSenha] = useState('')
  const [senha2, setSenha2] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [filiais, setFiliais] = useState([])

  function preencherSenhaGerada() {
    const s = gerarSenha()
    setSenha(s)
    setSenha2(s)
  }

  function limparSenhas() {
    setSenha('')
    setSenha2('')
  }

  async function carregar() {
    try {
      const [users, fils] = await Promise.all([
        api('/configuracoes/usuarios'),
        api('/filiais?ativas=true'),
      ])
      setUsuarios(users)
      setFiliais(fils)
    } catch (err) {
      toast.erro(err.message)
      setUsuarios([])
    }
  }

  useEffect(() => {
    if (perfil === 'admin') carregar()
  }, [perfil])

  function nomeFilial(id) {
    return filiais.find((f) => f.id === id)?.nome || (id ? `#${id}` : '—')
  }

  const filtrados = useMemo(() => {
    const termo = busca.toLocaleLowerCase()
    return (usuarios || []).filter((u) => {
      const bateBusca = !termo
        || u.nome.toLocaleLowerCase().includes(termo)
        || u.email.toLocaleLowerCase().includes(termo)
      const batePerfil = filtroPerfil === 'todos' || u.perfil === filtroPerfil
      const bateStatus = filtroStatus === 'todos'
        || (filtroStatus === 'ativo' && u.ativo)
        || (filtroStatus === 'inativo' && !u.ativo)
      return bateBusca && batePerfil && bateStatus
    })
  }, [usuarios, busca, filtroPerfil, filtroStatus])

  const totais = useMemo(() => {
    const lista = usuarios || []
    return {
      total: lista.length,
      ativos: lista.filter((u) => u.ativo).length,
      admins: lista.filter((u) => u.perfil === 'admin' && u.ativo).length,
    }
  }, [usuarios])

  async function criarAcesso(e) {
    e.preventDefault()
    const f = e.target
    if (senha !== senha2) {
      toast.erro('As senhas não coincidem')
      return
    }
    setEnviando(true)
    try {
      await api('/configuracoes/usuarios', {
        method: 'POST',
        body: {
          nome: f.nome.value.trim(),
          email: f.email.value.trim(),
          senha,
          perfil: f.perfil.value,
          filial_id: Number(f.filial_id.value),
        },
      })
      toast.ok('Acesso criado com sucesso')
      setModalCriar(false)
      limparSenhas()
      carregar()
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setEnviando(false)
    }
  }

  async function salvarEdicao(e) {
    e.preventDefault()
    const f = e.target
    setEnviando(true)
    try {
      const atualizado = await api(`/configuracoes/usuarios/${editando.id}`, {
        method: 'PATCH',
        body: {
          nome: f.nome.value.trim(),
          perfil: f.perfil.value,
          filial_id: Number(f.filial_id.value),
        },
      })
      setUsuarios((lista) => lista.map((x) => (x.id === atualizado.id ? atualizado : x)))
      toast.ok('Acesso atualizado')
      setEditando(null)
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setEnviando(false)
    }
  }

  async function salvarNovaSenha(e) {
    e.preventDefault()
    if (senha !== senha2) {
      toast.erro('As senhas não coincidem')
      return
    }
    setEnviando(true)
    try {
      await api(`/configuracoes/usuarios/${resetSenha.id}`, {
        method: 'PATCH',
        body: { senha },
      })
      toast.ok(`Senha de ${resetSenha.nome} redefinida`)
      setResetSenha(null)
      limparSenhas()
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setEnviando(false)
    }
  }

  async function alternarAtivo(u) {
    try {
      const atualizado = await api(`/configuracoes/usuarios/${u.id}`, {
        method: 'PATCH',
        body: { ativo: !u.ativo },
      })
      setUsuarios((lista) => lista.map((x) => (x.id === u.id ? atualizado : x)))
      toast.ok(atualizado.ativo ? `${u.nome} reativado` : `${u.nome} desativado`)
    } catch (err) {
      toast.erro(err.message)
    }
  }

  async function remover() {
    if (!removendo) return
    setEnviando(true)
    try {
      await api(`/auth/usuarios/${removendo.id}`, { method: 'DELETE' })
      setUsuarios((lista) => lista.filter((x) => x.id !== removendo.id))
      toast.ok(`${removendo.nome} removido`)
      setRemovendo(null)
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setEnviando(false)
    }
  }

  if (perfil !== 'admin') {
    return <div className="glass p-8 text-sm text-slate-500">Somente administradores gerenciam acessos.</div>
  }

  if (usuarios === null) {
    return <div className="glass h-96 skeleton" />
  }

  return (
    <div className="space-y-5">
      <PageBanner
        arte="circuito"
        icone={KeyRound}
        titulo="Acessos"
        sub="Crie contas, defina perfis e redefina senhas"
        acao={(
          <button
            type="button"
            className="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-blue-700"
            onClick={() => { limparSenhas(); setModalCriar(true) }}
          >
            <Plus size={16} /> Criar acesso
          </button>
        )}
      />

      <div className="grid gap-3 sm:grid-cols-3">
        <div className="glass px-4 py-3">
          <p className="text-xs uppercase tracking-wide text-slate-500">Total</p>
          <p className="mt-1 font-display text-2xl font-bold text-slate-900 dark:text-white">{totais.total}</p>
        </div>
        <div className="glass px-4 py-3">
          <p className="text-xs uppercase tracking-wide text-slate-500">Ativos</p>
          <p className="mt-1 font-display text-2xl font-bold text-emerald-600 dark:text-emerald-400">{totais.ativos}</p>
        </div>
        <div className="glass px-4 py-3">
          <p className="text-xs uppercase tracking-wide text-slate-500">Admins ativos</p>
          <p className="mt-1 font-display text-2xl font-bold text-blue-600 dark:text-blue-400">{totais.admins}</p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <SearchField
          ariaLabel="Buscar acessos por nome ou e-mail"
          className="min-w-[220px] flex-1"
          onChange={setBusca}
          placeholder="Buscar por nome ou e-mail"
          value={busca}
        />
        <SelectField
          ariaLabel="Filtrar por perfil"
          className="w-auto min-w-[180px]"
          onChange={setFiltroPerfil}
          options={[
            { value: 'todos', label: 'Todos os perfis' },
            ...PERFIS.map((p) => ({ value: p.valor, label: p.rotulo, description: p.desc })),
          ]}
          value={filtroPerfil}
        />
        <SelectField
          ariaLabel="Filtrar por status"
          className="w-auto min-w-[180px]"
          onChange={setFiltroStatus}
          options={[
            { value: 'todos', label: 'Todos os status' },
            { value: 'ativo', label: 'Somente ativos' },
            { value: 'inativo', label: 'Somente inativos' },
          ]}
          value={filtroStatus}
        />
      </div>

      {filtrados.length === 0 ? (
        <Vazio
          icone={KeyRound}
          titulo="Nenhum acesso encontrado"
          sub="Ajuste os filtros ou crie um novo acesso."
          acao={(
            <button type="button" className="mt-2 rounded-lg bg-blue-600 px-3 py-2 text-sm font-medium text-white" onClick={() => setModalCriar(true)}>
              Criar acesso
            </button>
          )}
        />
      ) : (
        <div className="glass overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="border-b border-slate-100 bg-slate-50 text-xs uppercase tracking-wide text-slate-500 dark:border-white/[0.06] dark:bg-white/[0.03] dark:text-slate-400">
                <tr>
                  <th className="px-4 py-3 font-medium">Usuário</th>
                  <th className="px-4 py-3 font-medium">Perfil</th>
                  <th className="px-4 py-3 font-medium">Filial</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Criado em</th>
                  <th className="px-4 py-3 font-medium text-right">Ações</th>
                </tr>
              </thead>
              <tbody>
                {filtrados.map((u) => (
                  <tr key={u.id} className="border-b border-slate-50 last:border-0 dark:border-white/[0.04]">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-blue-50 text-xs font-bold text-blue-700 dark:bg-white/10 dark:text-blue-200">
                          {u.nome.slice(0, 2).toUpperCase()}
                        </span>
                        <div className="min-w-0">
                          <p className="truncate font-medium text-slate-800 dark:text-slate-100">
                            {u.nome}
                            {usuarioAtual?.id === u.id && (
                              <span className="ml-2 text-[10px] font-semibold uppercase text-slate-400">você</span>
                            )}
                          </p>
                          <p className="truncate text-xs text-slate-500">{u.email}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3"><Badge cor="azul">{u.perfil}</Badge></td>
                    <td className="px-4 py-3 text-slate-600 dark:text-slate-300">{nomeFilial(u.filial_id)}</td>
                    <td className="px-4 py-3">
                      <Badge cor={u.ativo ? 'verde' : 'cinza'}>{u.ativo ? 'ativo' : 'inativo'}</Badge>
                    </td>
                    <td className="px-4 py-3 text-slate-500">
                      {u.created_at ? new Date(u.created_at).toLocaleDateString('pt-BR') : '—'}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap justify-end gap-1.5">
                        <button
                          type="button"
                          title="Editar"
                          onClick={() => setEditando(u)}
                          className="rounded-lg border border-slate-200 p-2 text-slate-500 hover:bg-slate-50 dark:border-white/10 dark:hover:bg-white/5"
                        >
                          <Pencil size={14} />
                        </button>
                        <button
                          type="button"
                          title="Redefinir senha"
                          onClick={() => { limparSenhas(); setResetSenha(u) }}
                          className="rounded-lg border border-slate-200 p-2 text-slate-500 hover:bg-slate-50 dark:border-white/10 dark:hover:bg-white/5"
                        >
                          <Key size={14} />
                        </button>
                        <button
                          type="button"
                          title={u.ativo ? 'Desativar' : 'Reativar'}
                          onClick={() => alternarAtivo(u)}
                          disabled={usuarioAtual?.id === u.id && u.ativo}
                          className="rounded-lg border border-slate-200 p-2 text-slate-500 hover:bg-slate-50 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/5"
                        >
                          {u.ativo ? <UserX size={14} /> : <UserCheck size={14} />}
                        </button>
                        <button
                          type="button"
                          title="Remover acesso"
                          onClick={() => setRemovendo(u)}
                          disabled={usuarioAtual?.id === u.id}
                          className="rounded-lg border border-slate-200 p-2 text-rose-500 hover:bg-rose-50 disabled:opacity-40 dark:border-white/10 dark:hover:bg-rose-400/10"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <Modal aberto={modalCriar} titulo="Criar acesso" aoFechar={() => setModalCriar(false)}>
        <form onSubmit={criarAcesso} className="space-y-3">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-500">Nome completo</label>
            <input name="nome" className="input-dark" required maxLength={120} placeholder="Ex.: Ana Souza" />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-500">E-mail de login</label>
            <input name="email" type="email" className="input-dark" required placeholder="ana@empresa.com" />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="novo-perfil" className="mb-1.5 block text-xs font-medium text-slate-500">Perfil</label>
              <SelectField
                id="novo-perfil"
                name="perfil"
                defaultValue="vendedor"
                options={PERFIS.map((p) => ({ value: p.valor, label: p.rotulo, description: p.desc }))}
                required
              />
            </div>
            <div>
              <label htmlFor="novo-filial" className="mb-1.5 block text-xs font-medium text-slate-500">Filial</label>
              <SelectField
                id="novo-filial"
                name="filial_id"
                defaultValue={filiais.find((f) => f.eh_matriz)?.id || filiais[0]?.id || ''}
                options={filiais.map((f) => ({
                  value: f.id,
                  label: `${f.codigo} · ${f.nome}`,
                  description: f.eh_matriz ? 'Matriz' : 'Unidade operacional',
                }))}
                required
              />
            </div>
          </div>
          <p className="flex items-start gap-1.5 text-[11px] text-slate-500">
            <Shield size={12} className="mt-0.5 shrink-0" />
            O perfil define permissões; a filial vincula o usuário à unidade operacional.
          </p>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-500">Senha inicial</label>
              <input
                type="text"
                className="input-dark font-mono text-sm"
                required
                minLength={8}
                value={senha}
                onChange={(e) => setSenha(e.target.value)}
                placeholder="mín. 8 caracteres"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-500">Confirmar senha</label>
              <input
                type="text"
                className="input-dark font-mono text-sm"
                required
                minLength={8}
                value={senha2}
                onChange={(e) => setSenha2(e.target.value)}
              />
            </div>
          </div>
          <button
            type="button"
            className="text-xs font-medium text-blue-600 hover:underline"
            onClick={preencherSenhaGerada}
          >
            Gerar senha segura
          </button>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" className="rounded-lg border border-slate-200 px-3 py-2 text-sm dark:border-white/10" onClick={() => setModalCriar(false)}>Cancelar</button>
            <button disabled={enviando} className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60">
              {enviando ? 'Criando…' : 'Criar acesso'}
            </button>
          </div>
        </form>
      </Modal>

      <Modal aberto={!!editando} titulo="Editar acesso" aoFechar={() => setEditando(null)}>
        {editando && (
          <form onSubmit={salvarEdicao} className="space-y-3">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-500">Nome</label>
              <input name="nome" className="input-dark" required defaultValue={editando.nome} maxLength={120} />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-500">E-mail</label>
              <input className="input-dark opacity-70" value={editando.email} disabled readOnly />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="editar-perfil" className="mb-1.5 block text-xs font-medium text-slate-500">Perfil</label>
                <SelectField
                  id="editar-perfil"
                  name="perfil"
                  defaultValue={editando.perfil}
                  options={PERFIS.map((p) => ({ value: p.valor, label: p.rotulo, description: p.desc }))}
                  required
                />
              </div>
              <div>
                <label htmlFor="editar-filial" className="mb-1.5 block text-xs font-medium text-slate-500">Filial</label>
                <SelectField
                  id="editar-filial"
                  name="filial_id"
                  defaultValue={editando.filial_id || ''}
                  options={filiais.map((f) => ({
                    value: f.id,
                    label: `${f.codigo} · ${f.nome}`,
                    description: f.eh_matriz ? 'Matriz' : 'Unidade operacional',
                  }))}
                  required
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" className="rounded-lg border border-slate-200 px-3 py-2 text-sm dark:border-white/10" onClick={() => setEditando(null)}>Cancelar</button>
              <button disabled={enviando} className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60">
                {enviando ? 'Salvando…' : 'Salvar'}
              </button>
            </div>
          </form>
        )}
      </Modal>

      <Modal aberto={!!resetSenha} titulo="Redefinir senha" aoFechar={() => setResetSenha(null)}>
        {resetSenha && (
          <form onSubmit={salvarNovaSenha} className="space-y-3">
            <p className="text-sm text-slate-600 dark:text-slate-300">
              Nova senha para <strong>{resetSenha.nome}</strong> ({resetSenha.email}).
            </p>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-500">Nova senha</label>
              <input
                type="text"
                className="input-dark font-mono text-sm"
                required
                minLength={8}
                value={senha}
                onChange={(e) => setSenha(e.target.value)}
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-500">Confirmar</label>
              <input
                type="text"
                className="input-dark font-mono text-sm"
                required
                minLength={8}
                value={senha2}
                onChange={(e) => setSenha2(e.target.value)}
              />
            </div>
            <button type="button" className="text-xs font-medium text-blue-600 hover:underline" onClick={preencherSenhaGerada}>
              Gerar senha segura
            </button>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" className="rounded-lg border border-slate-200 px-3 py-2 text-sm dark:border-white/10" onClick={() => setResetSenha(null)}>Cancelar</button>
              <button disabled={enviando} className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60">
                {enviando ? 'Salvando…' : 'Redefinir'}
              </button>
            </div>
          </form>
        )}
      </Modal>

      <Modal aberto={!!removendo} titulo="Remover acesso" aoFechar={() => setRemovendo(null)}>
        {removendo && (
          <div className="space-y-4">
            <p className="text-sm text-slate-600 dark:text-slate-300">
              Deseja remover definitivamente <strong>{removendo.nome}</strong> ({removendo.email})? O login deixa de
              existir e o histórico de auditoria é mantido sem vínculo à conta. Usuários com pedidos no histórico não
              podem ser removidos — nesse caso, desative o acesso.
            </p>
            <div className="flex gap-3">
              <button type="button" className="btn-ghost flex-1" onClick={() => setRemovendo(null)}>Cancelar</button>
              <button
                type="button"
                disabled={enviando}
                className="flex-1 rounded-xl bg-rose-600 px-4 py-2 text-sm font-semibold text-white disabled:cursor-wait disabled:opacity-60"
                onClick={remover}
              >
                {enviando ? 'Removendo…' : 'Remover definitivamente'}
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}
