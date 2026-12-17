import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Plus, PackagePlus, PackageMinus, PackageSearch, Pencil, Trash2, TriangleAlert, Sparkles, Loader2, X } from 'lucide-react'
import { api } from '../api.js'
import { Badge, Modal, PageBanner, SearchField, Skeleton, Vazio, useToast, fmtMoeda } from '../ui'
import { ProductArt } from '../art'

const PODE_EDITAR = ['admin', 'estoquista']

export default function Produtos({ perfil, filialId }) {
  const [searchParams, setSearchParams] = useSearchParams()
  const [produtos, setProdutos] = useState(null)
  const [busca, setBusca] = useState('')
  const [modal, setModal] = useState(false)
  const somenteAlerta = searchParams.get('alerta') === '1'
  const [editando, setEditando] = useState(null)
  const [formSku, setFormSku] = useState('')
  const [formNome, setFormNome] = useState('')
  const [formImagem, setFormImagem] = useState(null)
  const [imagemFonte, setImagemFonte] = useState('')
  const [gerandoImagem, setGerandoImagem] = useState(false)
  const [excluindo, setExcluindo] = useState(null)
  const [movimento, setMovimento] = useState(null)
  const [quantidade, setQuantidade] = useState('1')
  const [salvando, setSalvando] = useState(false)
  const toast = useToast()
  const podeEditar = PODE_EDITAR.includes(perfil)

  function abrirModalProduto(produto = null) {
    setEditando(produto)
    setFormSku(produto?.sku || '')
    setFormNome(produto?.nome || '')
    setFormImagem(produto?.imagem_url || null)
    setImagemFonte('')
    setGerandoImagem(false)
    setModal(true)
  }

  function fecharModalProduto() {
    setModal(false)
    setEditando(null)
    setFormSku('')
    setFormNome('')
    setFormImagem(null)
    setImagemFonte('')
    setGerandoImagem(false)
  }

  async function gerarImagemComNemotron() {
    const nome = formNome.trim()
    if (nome.length < 2) {
      toast.erro('Informe o nome do produto antes de gerar a imagem')
      return
    }
    setGerandoImagem(true)
    try {
      const r = await api('/produtos/gerar-imagem', {
        method: 'POST',
        body: { nome, sku: formSku.trim() },
      })
      setFormImagem(r.imagem_url)
      setImagemFonte(r.fonte)
      toast.ok(
        r.fonte === 'nemotron'
          ? 'Imagem gerada com Nemotron (IA)'
          : 'Imagem vetorial gerada (fallback local)'
      )
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setGerandoImagem(false)
    }
  }

  function alternarFiltroAlerta() {
    const parametros = new URLSearchParams(searchParams)
    if (somenteAlerta) parametros.delete('alerta')
    else parametros.set('alerta', '1')
    setSearchParams(parametros, { replace: true })
  }

  function limparFiltros() {
    setBusca('')
    if (somenteAlerta) {
      const parametros = new URLSearchParams(searchParams)
      parametros.delete('alerta')
      setSearchParams(parametros, { replace: true })
    }
  }

  const carregar = async () => {
    try {
      setProdutos(await api('/produtos'))
    } catch (err) {
      toast.erro(err.message)
      setProdutos([])
    }
  }
  useEffect(() => { carregar() }, [filialId])

  async function criar(e) {
    e.preventDefault()
    const f = e.target
    const preco = Number(f.preco.value.replace(',', '.'))
    if (!Number.isFinite(preco) || preco < 0) {
      toast.erro('Informe um preço válido')
      return
    }
    setSalvando(true)
    try {
      const dados = {
        sku: formSku.trim(),
        nome: formNome.trim(),
        preco_centavos: Math.round(preco * 100),
        estoque_atual: parseInt(f.estoque.value || '0'),
        estoque_minimo: parseInt(f.minimo.value || '0'),
        imagem_url: formImagem || null,
      }
      if (editando) {
        await api(`/produtos/${editando.id}`, { method: 'PATCH', body: dados })
        toast.ok(`Produto "${dados.nome}" atualizado`)
      } else {
        await api('/produtos', { method: 'POST', body: dados })
        toast.ok(`Produto "${dados.nome}" criado`)
      }
      await carregar()
      fecharModalProduto()
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setSalvando(false)
    }
  }

  function movimentar(p, tipo) {
    setQuantidade('1')
    setMovimento({ produto: p, tipo })
  }

  async function confirmarMovimentacao(e) {
    e.preventDefault()
    const qtd = Number(quantidade)
    if (!Number.isInteger(qtd) || qtd < 1) {
      toast.erro('Informe uma quantidade inteira maior que zero')
      return
    }
    if (movimento.tipo === 'saida' && qtd > movimento.produto.estoque_atual) {
      toast.erro(`Há apenas ${movimento.produto.estoque_atual} unidade(s) em estoque`)
      return
    }
    setSalvando(true)
    try {
      const { produto, tipo } = movimento
      const r = await api(`/produtos/${produto.id}/movimentar`, {
        method: 'POST',
        body: { tipo, quantidade: qtd, origem_tipo: 'ajuste_manual' },
      })
      toast.ok(`${produto.nome}: estoque agora em ${r.estoque_atual}`)
      setMovimento(null)
      await carregar()
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setSalvando(false)
    }
  }

  async function excluir() {
    setSalvando(true)
    try {
      await api(`/produtos/${excluindo.id}`, { method: 'PATCH', body: { ativo: false } })
      toast.ok(`Produto "${excluindo.nome}" excluído`)
      setExcluindo(null)
      await carregar()
    } catch (err) {
      toast.erro(err.message)
    } finally {
      setSalvando(false)
    }
  }

  if (produtos === null) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {[...Array(6)].map((_, i) => <Skeleton key={i} className="h-52" />)}
      </div>
    )
  }

  const totalAlertas = produtos.filter((p) => p.alerta_estoque).length
  const filtrados = produtos.filter((p) =>
    (p.nome.toLowerCase().includes(busca.toLowerCase()) || p.sku.toLowerCase().includes(busca.toLowerCase())) &&
    (!somenteAlerta || p.alerta_estoque)
  )

  return (
    <div className="space-y-5">
      <PageBanner
        tom="escuro"
        arte="grafico"
        icone={PackageSearch}
        titulo="Produtos"
        sub={`${filtrados.length} de ${produtos.length} produto(s) · ${totalAlertas} com alerta de estoque`}
        acao={podeEditar && (
          <button type="button" className="flex items-center gap-2 rounded-lg bg-white px-4 py-2.5 text-sm font-semibold text-blue-800 shadow-sm transition-colors hover:bg-blue-50" onClick={() => abrirModalProduto(null)}>
            <Plus size={16} /> Novo produto
          </button>
        )}
      />

      <div className="flex flex-wrap items-center gap-3">
        <SearchField
          ariaLabel="Buscar produtos por nome ou SKU"
          className="min-w-0 flex-1 sm:max-w-md"
          onChange={setBusca}
          placeholder="Buscar por nome ou SKU..."
          value={busca}
        />
        <button
          type="button"
          aria-pressed={somenteAlerta}
          onClick={alternarFiltroAlerta}
          className={`flex items-center gap-2 rounded-xl border px-3.5 py-2 text-sm font-medium transition-colors ${
            somenteAlerta
              ? 'border-amber-500/40 bg-amber-50 text-amber-800 dark:border-amber-400/30 dark:bg-amber-400/10 dark:text-amber-200'
              : 'border-slate-300 bg-white text-slate-600 hover:border-amber-300 hover:text-amber-700 dark:border-white/10 dark:bg-white/[0.03] dark:text-slate-300'
          }`}
        >
          <TriangleAlert size={15} />
          {somenteAlerta ? 'Mostrar todos' : `Só alertas (${totalAlertas})`}
        </button>
      </div>

      {filtrados.length === 0 ? (
        <Vazio
          icone={PackageSearch}
          titulo={produtos.length === 0 ? 'Nenhum produto cadastrado' : 'Nenhum produto encontrado'}
          sub={somenteAlerta && !busca
            ? 'Não há produtos abaixo do estoque mínimo.'
            : busca ? 'Ajuste a busca ou limpe os filtros.' : 'Cadastre o primeiro produto do catálogo.'}
          acao={busca || somenteAlerta ? (
            <button type="button" onClick={limparFiltros} className="mt-2 text-sm font-medium text-blue-600 hover:underline dark:text-blue-300">
              Limpar filtros
            </button>
          ) : null}
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {filtrados.map((p, i) => (
            <div key={p.id} className="glass glass-hover anim-fade-up group overflow-hidden" style={{ animationDelay: `${Math.min(i, 8) * 50}ms` }}>
              <div className="relative h-44 overflow-hidden border-b border-slate-100 bg-gradient-to-b from-[#e4ebf3] to-[#f4f7fb] dark:border-white/[0.06] dark:from-slate-800 dark:to-slate-900">
                <ProductArt sku={p.sku} nome={p.nome} imagemUrl={p.imagem_url} className="h-full w-full p-2 transition-transform duration-300 group-hover:scale-[1.04]" />
                <div className="absolute right-3 top-3">
                  {p.alerta_estoque
                    ? <Badge cor="vermelho">repor · mín {p.estoque_minimo}</Badge>
                    : <Badge cor="verde">ok</Badge>}
                </div>
                {!p.ativo && (
                  <div className="absolute inset-0 flex items-center justify-center bg-white/70 font-display text-sm font-bold text-slate-500 dark:bg-black/60 dark:text-slate-400 dark:text-slate-500">INATIVO</div>
                )}
              </div>
              <div className="p-4">
                <p className="font-mono text-[11px] text-cyan-700">{p.sku}</p>
                <p className="mt-0.5 font-display font-semibold text-slate-900 dark:text-white">{p.nome}</p>
                <div className="mt-2 flex items-baseline justify-between">
                  <span className="font-display text-xl font-bold gradient-text">{fmtMoeda(p.preco_centavos)}</span>
                  <span className={`text-sm font-semibold ${p.estoque_atual <= p.estoque_minimo ? 'text-rose-600 dark:text-rose-300' : 'text-slate-700 dark:text-slate-200'}`}>
                    {p.estoque_atual} <span className="text-xs font-normal text-slate-500 dark:text-slate-400 dark:text-slate-500">un</span>
                  </span>
                </div>
                {podeEditar && (
                  <div className="mt-4 flex flex-wrap gap-2">
                    <button type="button" className="btn-ghost flex min-w-24 flex-1 items-center justify-center gap-1.5 py-1.5 text-xs" onClick={() => movimentar(p, 'entrada')}>
                      <PackagePlus size={14} /> entrada
                    </button>
                    <button type="button" className="btn-ghost flex min-w-24 flex-1 items-center justify-center gap-1.5 py-1.5 text-xs" onClick={() => movimentar(p, 'saida')}>
                      <PackageMinus size={14} /> saída
                    </button>
                    <button type="button" title={`Editar ${p.nome}`} aria-label={`Editar ${p.nome}`} className="rounded-xl border border-slate-300 p-2 text-blue-600 transition-colors hover:bg-blue-50 dark:border-white/10 dark:hover:bg-blue-400/10" onClick={() => abrirModalProduto(p)}><Pencil size={14} /></button>
                    <button type="button" title={`Desativar ${p.nome}`} aria-label={`Desativar ${p.nome}`} className="rounded-xl border border-slate-300 p-2 text-rose-500 transition-colors hover:bg-rose-50 dark:border-white/10 dark:hover:bg-rose-400/10" onClick={() => setExcluindo(p)}><Trash2 size={14} /></button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal aberto={modal} titulo={editando ? 'Editar produto' : 'Novo produto'} aoFechar={fecharModalProduto}>
        <form onSubmit={criar} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">SKU</label>
              <input
                name="sku"
                required
                value={formSku}
                onChange={(e) => setFormSku(e.target.value)}
                className="input-dark font-mono"
                placeholder="SKU-001"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">Preço (R$)</label>
              <input name="preco" required defaultValue={editando ? (editando.preco_centavos / 100).toFixed(2).replace('.', ',') : ''} className="input-dark" placeholder="199,90" />
            </div>
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">Nome</label>
            <input
              name="nome"
              required
              value={formNome}
              onChange={(e) => setFormNome(e.target.value)}
              className="input-dark"
              placeholder="Bomba centrífuga industrial 3 CV"
            />
          </div>

          <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 dark:border-white/10 dark:bg-white/[0.03]">
            <div className="mb-2 flex items-center justify-between gap-2">
              <span className="text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
                Imagem do produto (Nemotron IA)
              </span>
              {imagemFonte && (
                <Badge cor={imagemFonte === 'nemotron' ? 'azul' : 'cinza'}>
                  {imagemFonte === 'nemotron' ? 'Nemotron IA' : 'Fallback vetorial'}
                </Badge>
              )}
            </div>
            <div className="relative h-36 overflow-hidden rounded-lg border border-slate-200/80 bg-gradient-to-b from-[#e4ebf3] to-[#f4f7fb] dark:border-white/10 dark:from-slate-800 dark:to-slate-900">
              <ProductArt
                sku={formSku || 'NOVO'}
                nome={formNome || 'Novo produto'}
                imagemUrl={formImagem}
                className="h-full w-full p-2"
              />
              {gerandoImagem && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-slate-900/55 text-xs font-medium text-white backdrop-blur-[2px]">
                  <Loader2 size={20} className="animate-spin text-cyan-300" />
                  Gerando ilustração de estúdio com Nemotron...
                </div>
              )}
            </div>
            <div className="mt-2.5 flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={gerarImagemComNemotron}
                disabled={gerandoImagem || formNome.trim().length < 2}
                className="flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-xs font-semibold text-blue-700 transition-colors hover:bg-blue-100 disabled:cursor-not-allowed disabled:opacity-50 dark:border-cyan-400/25 dark:bg-cyan-400/10 dark:text-cyan-200 dark:hover:bg-cyan-400/20"
              >
                {gerandoImagem ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
                {formImagem ? 'Regerar com Nemotron' : 'Gerar imagem com Nemotron'}
              </button>
              {formImagem && (
                <button
                  type="button"
                  onClick={() => { setFormImagem(null); setImagemFonte('') }}
                  disabled={gerandoImagem}
                  title="Remover imagem gerada"
                  className="flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-xs font-medium text-slate-600 transition-colors hover:border-rose-300 hover:text-rose-600 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-300"
                >
                  <X size={13} /> Limpar
                </button>
              )}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">Estoque inicial</label>
              <input name="estoque" type="number" min="0" defaultValue={editando?.estoque_atual ?? 0} className="input-dark" />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">Estoque mínimo</label>
              <input name="minimo" type="number" min="0" defaultValue={editando?.estoque_minimo ?? 0} className="input-dark" />
            </div>
          </div>
          <button type="submit" disabled={salvando || gerandoImagem} className="btn-neon w-full disabled:cursor-wait disabled:opacity-60">
            {salvando ? 'Salvando...' : editando ? 'Salvar alterações' : 'Criar produto'}
          </button>
        </form>
      </Modal>
      <Modal aberto={!!movimento} titulo={movimento?.tipo === 'entrada' ? 'Registrar entrada' : 'Registrar saída'} aoFechar={() => setMovimento(null)}>
        {movimento && (
          <form onSubmit={confirmarMovimentacao} className="space-y-4">
            <div className="rounded-xl bg-slate-50 p-4 dark:bg-white/[0.04]">
              <p className="font-medium text-slate-900 dark:text-white">{movimento.produto.nome}</p>
              <p className="mt-1 text-sm text-slate-500">Estoque atual: {movimento.produto.estoque_atual} unidade(s)</p>
            </div>
            <div>
              <label htmlFor="quantidade-movimento" className="mb-1.5 block text-xs font-medium text-slate-600 dark:text-slate-300">Quantidade</label>
              <input
                id="quantidade-movimento"
                type="number"
                min="1"
                step="1"
                required
                autoFocus
                value={quantidade}
                onChange={(e) => setQuantidade(e.target.value)}
                className="input-dark"
              />
            </div>
            <button type="submit" disabled={salvando} className="btn-neon w-full disabled:cursor-wait disabled:opacity-60">
              {salvando ? 'Salvando...' : `Confirmar ${movimento.tipo}`}
            </button>
          </form>
        )}
      </Modal>
      <Modal aberto={!!excluindo} titulo="Excluir produto" aoFechar={() => setExcluindo(null)}>
        {excluindo && (
          <div className="space-y-4">
            <p className="text-sm text-slate-600 dark:text-slate-300">Deseja desativar <strong>{excluindo.nome}</strong>? O produto deixará de aparecer nas operações, mas o histórico será preservado.</p>
            <div className="flex gap-3">
              <button type="button" className="btn-ghost flex-1" onClick={() => setExcluindo(null)}>Voltar</button>
              <button type="button" disabled={salvando} className="flex-1 rounded-xl bg-rose-600 px-4 py-2 text-sm font-semibold text-white disabled:cursor-wait disabled:opacity-60" onClick={excluir}>
                {salvando ? 'Desativando...' : 'Desativar produto'}
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}
