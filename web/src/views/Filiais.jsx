import { useEffect, useMemo, useState } from 'react'
import { Building2, Plus, Pencil, MapPin, Star, Power } from 'lucide-react'
import { api } from '../api.js'
import { Badge, Modal, PageBanner, SelectField, Vazio, useToast } from '../ui'

const UFS = [
  'AC','AL','AP','AM','BA','CE','DF','ES','GO','MA','MT','MS','MG',
  'PA','PB','PR','PE','PI','RJ','RN','RS','RO','RR','SC','SP','SE','TO',
]

export default function Filiais({ perfil }) {
  const toast = useToast()
  const [filiais, setFiliais] = useState(null)
  const [modal, setModal] = useState(false)
  const [editando, setEditando] = useState(null)
  const [enviando, setEnviando] = useState(false)

  async function carregar() {
    try {
      setFiliais(await api('/filiais'))
    } catch (err) {
      toast.erro(err.message)
      setFiliais([])
    }
  }

  useEffect(() => {
    if (perfil === 'admin') carregar()
  }, [perfil])

  const totais = useMemo(() => {
    const lista = filiais || []
    return {
      total: lista.length,
      ativas: lista.filter((f) => f.ativa).length,
      matriz: lista.find((f) => f.eh_matriz)?.nome || '—',
    }
  }, [filiais])

  async function salvar(e) {
    e.preventDefault()
    const f = e.target
    const body = {
      codigo: f.codigo.value.trim(),
      nome: f.nome.value.trim(),
      cidade: f.cidade.value.trim(),
      uf: f.uf.value,
      endereco: f.endereco.value.trim(),
      telefone: f.telefone.value.trim(),
      email: f.email.value.trim(),
      ativa: f.ativa.checked,
      eh_matriz: f.eh_matriz.checked,
    }
    setEnviando(true)
    try {
      if (editando) {
        await api(`/filiais/${editando.id}`, { method: 'PATCH', body })
        toast.ok('Filial atualizada')
      } else {
        await api('/filiais', { method: 'POST', body })
        toast.ok('Filial criada')
      }
      setModal(false)
      setEditando(null)
      carregar()
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setEnviando(false)
    }
  }

  async function desativar(filial) {
    if (!confirm(`Desativar a filial ${filial.nome}?`)) return
    try {
      await api(`/filiais/${filial.id}`, { method: 'DELETE' })
      toast.ok('Filial desativada')
      carregar()
    } catch (err) {
      toast.erro(err.message)
    }
  }

  if (perfil !== 'admin') {
    return <div className="glass p-8 text-sm text-slate-500">Somente administradores gerenciam filiais.</div>
  }

  if (filiais === null) {
    return <div className="glass h-96 skeleton" />
  }

  return (
    <div className="space-y-5">
      <PageBanner
        arte="ondas"
        icone={Building2}
        titulo="Filiais"
        sub="Cadastre unidades operacionais da empresa"
        acao={(
          <button
            type="button"
            className="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white"
            onClick={() => { setEditando(null); setModal(true) }}
          >
            <Plus size={16} /> Nova filial
          </button>
        )}
      />

      <div className="grid gap-3 sm:grid-cols-3">
        <div className="glass px-4 py-3">
          <p className="text-xs uppercase tracking-wide text-slate-500">Total</p>
          <p className="mt-1 font-display text-2xl font-bold text-slate-900 dark:text-white">{totais.total}</p>
        </div>
        <div className="glass px-4 py-3">
          <p className="text-xs uppercase tracking-wide text-slate-500">Ativas</p>
          <p className="mt-1 font-display text-2xl font-bold text-emerald-600">{totais.ativas}</p>
        </div>
        <div className="glass px-4 py-3">
          <p className="text-xs uppercase tracking-wide text-slate-500">Matriz</p>
          <p className="mt-1 truncate font-display text-xl font-bold text-blue-600">{totais.matriz}</p>
        </div>
      </div>

      {filiais.length === 0 ? (
        <Vazio icone={Building2} titulo="Nenhuma filial" sub="Crie a primeira unidade." />
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {filiais.map((f) => (
            <div key={f.id} className={`glass p-5 ${!f.ativa ? 'opacity-60' : ''}`}>
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="font-display text-lg font-semibold text-slate-900 dark:text-white">{f.nome}</h2>
                    <Badge cor="azul">{f.codigo}</Badge>
                    {f.eh_matriz && <Badge cor="amarelo"><span className="inline-flex items-center gap-1"><Star size={11} /> Matriz</span></Badge>}
                    <Badge cor={f.ativa ? 'verde' : 'cinza'}>{f.ativa ? 'ativa' : 'inativa'}</Badge>
                  </div>
                  <p className="mt-2 flex items-center gap-1.5 text-sm text-slate-500">
                    <MapPin size={14} />
                    {[f.cidade, f.uf].filter(Boolean).join(' / ') || 'Local não informado'}
                  </p>
                  {f.endereco && <p className="mt-1 text-sm text-slate-500">{f.endereco}</p>}
                  {(f.telefone || f.email) && (
                    <p className="mt-1 text-xs text-slate-400">
                      {[f.telefone, f.email].filter(Boolean).join(' · ')}
                    </p>
                  )}
                </div>
                <div className="flex shrink-0 gap-1">
                  <button
                    type="button"
                    title="Editar"
                    className="rounded-lg border border-slate-200 p-2 text-slate-500 hover:bg-slate-50 dark:border-white/10 dark:hover:bg-white/5"
                    onClick={() => { setEditando(f); setModal(true) }}
                  >
                    <Pencil size={14} />
                  </button>
                  {!f.eh_matriz && f.ativa && (
                    <button
                      type="button"
                      title="Desativar"
                      className="rounded-lg border border-slate-200 p-2 text-slate-500 hover:bg-slate-50 dark:border-white/10 dark:hover:bg-white/5"
                      onClick={() => desativar(f)}
                    >
                      <Power size={14} />
                    </button>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal aberto={modal} titulo={editando ? 'Editar filial' : 'Nova filial'} aoFechar={() => { setModal(false); setEditando(null) }}>
        <form onSubmit={salvar} className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-500">Código</label>
              <input name="codigo" className="input-dark uppercase" required minLength={2} maxLength={20} defaultValue={editando?.codigo || ''} placeholder="SP01" />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-500">Nome</label>
              <input name="nome" className="input-dark" required maxLength={120} defaultValue={editando?.nome || ''} placeholder="Filial São Paulo" />
            </div>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="sm:col-span-2">
              <label className="mb-1.5 block text-xs font-medium text-slate-500">Cidade</label>
              <input name="cidade" className="input-dark" maxLength={100} defaultValue={editando?.cidade || ''} />
            </div>
            <div>
              <label htmlFor="filial-uf" className="mb-1.5 block text-xs font-medium text-slate-500">UF</label>
              <SelectField
                id="filial-uf"
                name="uf"
                defaultValue={editando?.uf || ''}
                options={[
                  { value: '', label: '—' },
                  ...UFS.map((uf) => ({ value: uf, label: uf })),
                ]}
                searchable
              />
            </div>
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-500">Endereço</label>
            <input name="endereco" className="input-dark" maxLength={200} defaultValue={editando?.endereco || ''} />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-500">Telefone</label>
              <input name="telefone" className="input-dark" maxLength={30} defaultValue={editando?.telefone || ''} />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-500">E-mail</label>
              <input name="email" type="email" className="input-dark" maxLength={180} defaultValue={editando?.email || ''} />
            </div>
          </div>
          <div className="flex flex-wrap gap-4 pt-1 text-sm text-slate-600 dark:text-slate-300">
            <label className="inline-flex items-center gap-2">
              <input name="ativa" type="checkbox" defaultChecked={editando?.ativa ?? true} className="accent-blue-600" /> Ativa
            </label>
            <label className="inline-flex items-center gap-2">
              <input name="eh_matriz" type="checkbox" defaultChecked={editando?.eh_matriz ?? false} className="accent-blue-600" /> Definir como matriz
            </label>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" className="rounded-lg border border-slate-200 px-3 py-2 text-sm dark:border-white/10" onClick={() => setModal(false)}>Cancelar</button>
            <button disabled={enviando} className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60">
              {enviando ? 'Salvando…' : 'Salvar'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
