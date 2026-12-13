import { useEffect, useState } from 'react'
import { Plus, Search, Eye, Pencil, Users } from 'lucide-react'
import { api } from '../api.js'
import { Badge, Modal, PageBanner, Vazio, useToast } from '../ui'

export default function Clientes({ perfil }) {
  const [clientes, setClientes] = useState(null)
  const [busca, setBusca] = useState('')
  const [modal, setModal] = useState(false)
  const [editando, setEditando] = useState(null)
  const [visualizando, setVisualizando] = useState(null)
  const toast = useToast()
  const podeEditar = ['admin', 'vendedor'].includes(perfil)

  async function carregar() {
    try {
      setClientes(await api('/clientes'))
    } catch (err) {
      toast.erro(err.message)
      setClientes([])
    }
  }

  useEffect(() => { carregar() }, [])

  async function salvar(e) {
    e.preventDefault()
    const f = e.target
    try {
      if (editando) {
        await api(`/clientes/${editando.id}`, {
          method: 'PATCH',
          body: { nome: f.nome.value, email: f.email.value, telefone: f.telefone.value },
        })
        toast.ok('Cliente atualizado')
      } else {
        await api('/clientes', {
          method: 'POST',
          body: {
            nome: f.nome.value,
            documento: f.documento.value,
            email: f.email.value,
            telefone: f.telefone.value,
          },
        })
        toast.ok('Cliente criado')
      }
      setModal(false)
      setEditando(null)
      carregar()
    } catch (err) {
      toast.erro(err.message)
    }
  }

  const filtrados = (clientes || []).filter((c) => {
    const termo = busca.toLocaleLowerCase()
    return c.nome.toLocaleLowerCase().includes(termo)
      || c.documento.toLocaleLowerCase().includes(termo)
      || c.email.toLocaleLowerCase().includes(termo)
  })

  if (clientes === null) {
    return <div className="glass h-96 skeleton" />
  }

  return (
    <div className="space-y-5">
      <PageBanner
        arte="ondas"
        icone={Users}
        titulo="Clientes"
        sub="Cadastre e gerencie seus clientes"
        acao={podeEditar && (
          <button
            className="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-blue-700"
            onClick={() => { setEditando(null); setModal(true) }}
          >
            <Plus size={16} /> Novo Cliente
          </button>
        )}
      />

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-white/10 dark:bg-white/[0.02]">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 p-4 dark:border-white/[0.06]">
          <div className="relative min-w-64 flex-1">
            <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              className="w-full rounded-lg border-0 bg-slate-50 py-2 pl-9 pr-3 text-sm outline-none placeholder:text-slate-400 focus:ring-2 focus:ring-blue-500/20 dark:bg-white/[0.04]"
              placeholder="Buscar por nome, CPF ou e-mail..."
              value={busca}
              onChange={(e) => setBusca(e.target.value)}
            />
          </div>
        </div>

        {filtrados.length === 0 ? (
          <Vazio icone={Users} titulo="Nenhum cliente encontrado" sub="Cadastre um cliente ou ajuste a busca." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50/70 text-xs text-slate-500 dark:bg-white/[0.03] dark:text-slate-400">
                <tr>
                  <th className="px-5 py-3 font-medium">Código</th>
                  <th className="px-4 py-3 font-medium">Nome</th>
                  <th className="px-4 py-3 font-medium">CPF/CNPJ</th>
                  <th className="px-4 py-3 font-medium">E-mail</th>
                  <th className="px-4 py-3 font-medium">Telefone</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-5 py-3 text-right font-medium">Ações</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-white/[0.05]">
                {filtrados.map((c) => (
                  <tr key={c.id} className="text-slate-700 hover:bg-slate-50/60 dark:text-slate-300 dark:hover:bg-white/[0.025]">
                    <td className="px-5 py-3.5 font-mono text-xs text-slate-500">CLI{String(c.id).padStart(3, '0')}</td>
                    <td className="px-4 py-3.5 font-medium text-slate-900 dark:text-white">{c.nome}</td>
                    <td className="px-4 py-3.5 font-mono text-xs">{c.documento}</td>
                    <td className="px-4 py-3.5">{c.email || '-'}</td>
                    <td className="px-4 py-3.5">{c.telefone || '-'}</td>
                    <td className="px-4 py-3.5"><Badge cor="verde">Ativo</Badge></td>
                    <td className="px-5 py-3.5">
                      <div className="flex justify-end gap-2 text-slate-400">
                        <button
                          type="button"
                          title="Visualizar"
                          aria-label={`Visualizar ${c.nome}`}
                          className="hover:text-blue-600"
                          onClick={() => setVisualizando(c)}
                        >
                          <Eye size={15} />
                        </button>
                        {podeEditar && (
                          <button
                            title="Editar"
                            className="hover:text-blue-600"
                            onClick={() => { setEditando(c); setModal(true) }}
                          >
                            <Pencil size={15} />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Modal aberto={modal} titulo={editando ? 'Editar cliente' : 'Novo cliente'} aoFechar={() => { setModal(false); setEditando(null) }}>
        <form onSubmit={salvar} className="space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-500">Nome</label>
            <input name="nome" required defaultValue={editando?.nome || ''} className="input-dark" />
          </div>
          {!editando && (
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-500">CPF/CNPJ</label>
              <input name="documento" required className="input-dark" />
            </div>
          )}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-500">E-mail</label>
              <input name="email" type="email" defaultValue={editando?.email || ''} className="input-dark" />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-500">Telefone</label>
              <input name="telefone" defaultValue={editando?.telefone || ''} className="input-dark" />
            </div>
          </div>
          <button className="btn-neon w-full">{editando ? 'Salvar alterações' : 'Criar cliente'}</button>
        </form>
      </Modal>
      <Modal aberto={!!visualizando} titulo="Detalhes do cliente" aoFechar={() => setVisualizando(null)}>
        {visualizando && (
          <div className="space-y-4">
            <div className="rounded-xl bg-slate-50 p-4 dark:bg-white/[0.04]">
              <p className="font-display text-lg font-bold text-slate-900 dark:text-white">{visualizando.nome}</p>
              <p className="mt-1 font-mono text-xs text-slate-500">CLI{String(visualizando.id).padStart(3, '0')}</p>
            </div>
            <dl className="grid gap-3 sm:grid-cols-2">
              <div><dt className="text-xs text-slate-500">CPF/CNPJ</dt><dd className="mt-1 text-sm text-slate-800 dark:text-slate-200">{visualizando.documento || '-'}</dd></div>
              <div><dt className="text-xs text-slate-500">Status</dt><dd className="mt-1"><Badge cor="verde">Ativo</Badge></dd></div>
              <div><dt className="text-xs text-slate-500">E-mail</dt><dd className="mt-1 break-all text-sm text-slate-800 dark:text-slate-200">{visualizando.email || '-'}</dd></div>
              <div><dt className="text-xs text-slate-500">Telefone</dt><dd className="mt-1 text-sm text-slate-800 dark:text-slate-200">{visualizando.telefone || '-'}</dd></div>
            </dl>
            <button type="button" className="btn-ghost w-full" onClick={() => setVisualizando(null)}>Fechar</button>
          </div>
        )}
      </Modal>
    </div>
  )
}
