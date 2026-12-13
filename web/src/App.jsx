import { useEffect, useState } from 'react'
import { api, salvarSessao, limparSessao, usuario } from './api'
import { Badge, Card, fmtMoeda } from './ui'

const PODE_VER_PEDIDOS = ['admin', 'vendedor']
const PODE_EDITAR_PRODUTOS = ['admin', 'estoquista']

function Login({ aoEntrar }) {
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
      if (!resp.ok) throw new Error('Falha ao buscar perfil')
      salvarSessao(access_token, await resp.json())
      aoEntrar()
    } catch (err) {
      setErro(err.message)
    } finally {
      setCarregando(false)
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-gray-100">
      <form onSubmit={entrar} className="w-full max-w-sm space-y-4 rounded-lg bg-white p-6 shadow">
        <h1 className="text-xl font-bold">Pedidos &amp; Estoque</h1>
        <input className="w-full rounded border p-2" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} />
        <input className="w-full rounded border p-2" type="password" placeholder="Senha" value={senha} onChange={(e) => setSenha(e.target.value)} />
        {erro && <p className="text-sm text-red-600">{erro}</p>}
        <button className="w-full rounded bg-blue-600 p-2 text-white hover:bg-blue-700 disabled:opacity-50" disabled={carregando}>
          {carregando ? 'Entrando...' : 'Entrar'}
        </button>
      </form>
    </div>
  )
}

function Produtos({ perfil }) {
  const [produtos, setProdutos] = useState([])
  const [erro, setErro] = useState('')
  const [novo, setNovo] = useState(null)
  const podeEditar = PODE_EDITAR_PRODUTOS.includes(perfil)

  const carregar = async () => {
    try { setProdutos(await api('/produtos')) } catch (err) { setErro(err.message) }
  }
  useEffect(() => { carregar() }, [])

  async function criarProduto(e) {
    e.preventDefault()
    const f = e.target
    try {
      await api('/produtos', {
        method: 'POST',
        body: {
          sku: f.sku.value, nome: f.nome.value,
          preco_centavos: Math.round(parseFloat(f.preco.value.replace(',', '.')) * 100),
          estoque_atual: parseInt(f.estoque.value || '0'), estoque_minimo: parseInt(f.minimo.value || '0'),
        },
      })
      setNovo(false)
      carregar()
    } catch (err) { setErro(err.message) }
  }

  async function movimentar(p, tipo, qtd) {
    setErro('')
    try {
      await api(`/produtos/${p.id}/movimentar`, { method: 'POST', body: { tipo, quantidade: qtd } })
      carregar()
    } catch (err) { setErro(err.message) }
  }

  return (
    <div>
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-lg font-bold">Produtos</h2>
        {podeEditar && (
          <button className="rounded bg-blue-600 px-3 py-1 text-sm text-white" onClick={() => setNovo(!novo)}>Novo produto</button>
        )}
      </div>
      {erro && <p className="mb-2 text-sm text-red-600">{erro}</p>}
      {novo && (
        <form onSubmit={criarProduto} className="mb-4 flex flex-wrap gap-2 rounded border bg-white p-3">
          <input name="sku" required placeholder="SKU" className="rounded border p-2 w-28" />
          <input name="nome" required placeholder="Nome" className="rounded border p-2 flex-1" />
          <input name="preco" required placeholder="Preço (R$)" className="rounded border p-2 w-32" />
          <input name="estoque" type="number" placeholder="Estoque" className="rounded border p-2 w-24" />
          <input name="minimo" type="number" placeholder="Mínimo" className="rounded border p-2 w-24" />
          <button className="rounded bg-green-600 px-3 text-white">Salvar</button>
        </form>
      )}
      <table className="w-full bg-white rounded-lg shadow text-sm">
        <thead>
          <tr className="text-left text-gray-500 border-b">
            <th className="p-3">SKU</th><th>Nome</th><th>Preço</th><th>Estoque</th><th>Status</th>
            {podeEditar && <th className="p-3">Ações</th>}
          </tr>
        </thead>
        <tbody>
          {produtos.map((p) => (
            <tr key={p.id} className="border-b last:border-0">
              <td className="p-3 font-mono">{p.sku}</td>
              <td>{p.nome}</td>
              <td>{fmtMoeda(p.preco_centavos)}</td>
              <td>{p.estoque_atual}</td>
              <td>
                {p.alerta_estoque
                  ? <Badge cor="vermelho">repor ({p.estoque_minimo})</Badge>
                  : <Badge cor="verde">ok</Badge>}
              </td>
              {podeEditar && (
                <td className="p-3 space-x-1">
                  <button className="rounded bg-gray-100 px-2 py-1" onClick={() => movimentar(p, 'entrada', 10)}>+10</button>
                  <button className="rounded bg-gray-100 px-2 py-1" onClick={() => movimentar(p, 'saida', 1)}>-1</button>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Pedidos() {
  const [pedidos, setPedidos] = useState([])
  const [produtos, setProdutos] = useState([])
  const [clientes, setClientes] = useState([])
  const [itens, setItens] = useState([])
  const [clienteId, setClienteId] = useState('')
  const [erro, setErro] = useState('')

  const carregar = async () => {
    try {
      setPedidos(await api('/pedidos'))
      setProdutos(await api('/produtos'))
      setClientes(await api('/clientes'))
    } catch (err) { setErro(err.message) }
  }
  useEffect(() => { carregar() }, [])

  async function criarRascunho(e) {
    e.preventDefault()
    if (!clienteId || itens.length === 0) { setErro('Escolha cliente e pelo menos um item'); return }
    try {
      const pedido = await api('/pedidos', {
        method: 'POST',
        body: { cliente_id: parseInt(clienteId), itens: itens.map((i) => ({ produto_id: i.produto_id, quantidade: i.quantidade })) },
      })
      setItens([]); setClienteId('')
      await api(`/pedidos/${pedido.id}/confirmar`, { method: 'POST' })
      carregar()
    } catch (err) { setErro(err.message) }
  }

  async function acao(id, acao_) {
    setErro('')
    try { await api(`/pedidos/${id}/${acao_}`, { method: 'POST' }); carregar() } catch (err) { setErro(err.message) }
  }

  return (
    <div>
      <h2 className="mb-4 text-lg font-bold">Novo pedido</h2>
      {erro && <p className="mb-2 text-sm text-red-600">{erro}</p>}
      <form onSubmit={criarRascunho} className="mb-6 space-y-3 rounded-lg border bg-white p-4 shadow-sm">
        <select value={clienteId} onChange={(e) => setClienteId(e.target.value)} className="rounded border p-2">
          <option value="">Cliente...</option>
          {clientes.map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
        </select>
        <div className="flex gap-2">
          <select className="rounded border p-2" value="" onChange={(e) => {
            const p = produtos.find((x) => x.id === parseInt(e.target.value))
            if (p) setItens([...itens, { produto_id: p.id, nome: p.nome, preco_centavos: p.preco_centavos, quantidade: 1 }])
          }}>
            <option value="">Adicionar produto...</option>
            {produtos.filter((p) => p.ativo).map((p) => <option key={p.id} value={p.id}>{p.nome} ({fmtMoeda(p.preco_centavos)})</option>)}
          </select>
        </div>
        {itens.length > 0 && (
          <ul className="text-sm">
            {itens.map((i, idx) => (
              <li key={idx} className="flex items-center gap-2 py-1">
                <span className="flex-1">{i.nome}</span>
                <input type="number" min="1" value={i.quantidade}
                  onChange={(e) => setItens(itens.map((x, n) => n === idx ? { ...x, quantidade: parseInt(e.target.value) || 1 } : x))}
                  className="w-16 rounded border p-1" />
                <span className="w-24 text-right">{fmtMoeda(i.preco_centavos * i.quantidade)}</span>
                <button type="button" className="text-red-500" onClick={() => setItens(itens.filter((_, n) => n !== idx))}>x</button>
              </li>
            ))}
            <li className="border-t pt-1 font-semibold">
              Total: {fmtMoeda(itens.reduce((s, i) => s + i.preco_centavos * i.quantidade, 0))}
            </li>
          </ul>
        )}
        <button className="rounded bg-blue-600 px-4 py-2 text-white">Criar e confirmar pedido</button>
      </form>

      <h2 className="mb-2 text-lg font-bold">Pedidos</h2>
      <table className="w-full bg-white rounded-lg shadow text-sm">
        <thead>
          <tr className="text-left text-gray-500 border-b"><th className="p-3">#</th><th>Cliente</th><th>Total</th><th>Status</th><th className="p-3">Ações</th></tr>
        </thead>
        <tbody>
          {pedidos.map((p) => (
            <tr key={p.id} className="border-b last:border-0">
              <td className="p-3">{p.id}</td>
              <td>{clientes.find((c) => c.id === p.cliente_id)?.nome || p.cliente_id}</td>
              <td>{fmtMoeda(p.total_centavos)}</td>
              <td>
                <Badge cor={p.status === 'confirmado' ? 'verde' : p.status === 'rascunho' ? 'amarelo' : 'vermelho'}>{p.status}</Badge>
              </td>
              <td className="p-3 space-x-1">
                {p.status === 'rascunho' && <button className="rounded bg-green-100 px-2 py-1" onClick={() => acao(p.id, 'confirmar')}>Confirmar</button>}
                {p.status !== 'cancelado' && <button className="rounded bg-red-100 px-2 py-1" onClick={() => acao(p.id, 'cancelar')}>Cancelar</button>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Painel() {
  const [resumo, setResumo] = useState(null)
  const [series, setSeries] = useState([])
  const [erro, setErro] = useState('')

  useEffect(() => {
    Promise.all([api('/dashboard/resumo'), api('/dashboard/series')])
      .then(([r, s]) => { setResumo(r); setSeries(s) })
      .catch((err) => setErro(err.message))
  }, [])

  if (erro) return <p className="text-sm text-red-600">{erro}</p>
  if (!resumo) return <p className="text-sm text-gray-500">Carregando...</p>
  const maisVendidos = series.find((s) => s.tipo === 'mais_vendidos')?.pontos || []
  const maxQtd = Math.max(1, ...maisVendidos.map((p) => p.valor))

  return (
    <div className="space-y-6">
      <h2 className="text-lg font-bold">Painel</h2>
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
        <Card titulo="Faturamento" valor={fmtMoeda(resumo.faturamento_centavos)} />
        <Card titulo="Pedidos confirmados" valor={resumo.pedidos_confirmados} />
        <Card titulo="Pedidos em rascunho" valor={resumo.pedidos_rascunho} />
        <Card titulo="Produtos" valor={resumo.total_produtos} />
        <Card titulo="Clientes" valor={resumo.total_clientes} />
        <Card titulo="Alertas de estoque" valor={resumo.produtos_alerta} destaque={resumo.produtos_alerta > 0} />
      </div>
      <div className="rounded-lg border bg-white p-4 shadow-sm">
        <h3 className="mb-3 text-sm font-semibold text-gray-500">Produtos mais vendidos (confirmados)</h3>
        {maisVendidos.length === 0 && <p className="text-sm text-gray-400">Nenhuma venda confirmada ainda.</p>}
        <ul className="space-y-2">
          {maisVendidos.map((p) => (
            <li key={p.label} className="flex items-center gap-3 text-sm">
              <span className="w-40 truncate">{p.label}</span>
              <div className="h-3 flex-1 rounded bg-gray-100">
                <div className="h-3 rounded bg-blue-500" style={{ width: `${(p.valor / maxQtd) * 100}%` }} />
              </div>
              <span className="w-10 text-right font-medium">{p.valor}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

function Assistente() {
  const [pergunta, setPergunta] = useState('')
  const [resposta, setResposta] = useState(null)
  const [erro, setErro] = useState('')

  async function perguntar(e) {
    e.preventDefault()
    setErro(''); setResposta(null)
    try { setResposta(await api('/assistente/perguntar', { method: 'POST', body: { pergunta } })) }
    catch (err) { setErro(err.message) }
  }

  return (
    <div className="max-w-2xl space-y-4">
      <h2 className="text-lg font-bold">Assistente de dados</h2>
      <form onSubmit={perguntar} className="flex gap-2">
        <input className="flex-1 rounded border p-2" placeholder="Ex.: quais produtos mais saíram este mês?" value={pergunta} onChange={(e) => setPergunta(e.target.value)} />
        <button className="rounded bg-blue-600 px-4 text-white">Perguntar</button>
      </form>
      {erro && <p className="text-sm text-red-600">{erro}</p>}
      {resposta && (
        <div className="rounded-lg border bg-white p-4 text-sm shadow-sm">
          <p className="text-gray-500">{resposta.interpretacao}</p>
          <pre className="mt-2 overflow-x-auto rounded bg-gray-50 p-2 text-xs text-gray-600">{resposta.sql}</pre>
          {resposta.linhas.length > 0 && (
            <table className="mt-2 w-full">
              <thead><tr className="text-left text-gray-500">{resposta.colunas.map((c) => <th key={c} className="py-1">{c}</th>)}</tr></thead>
              <tbody>{resposta.linhas.map((l, i) => <tr key={i} className="border-t">{l.map((v, j) => <td key={j} className="py-1">{String(v)}</td>)}</tr>)}</tbody>
            </table>
          )}
        </div>
      )}
    </div>
  )
}

export default function App() {
  const [logado, setLogado] = useState(!!usuario())
  const [aba, setAba] = useState('produtos')
  const user = usuario()
  if (!logado || !user) return <Login aoEntrar={() => setLogado(true)} />

  const abas = [
    { id: 'produtos', rotulo: 'Produtos' },
    ...PODE_VER_PEDIDOS.includes(user.perfil) ? [{ id: 'pedidos', rotulo: 'Pedidos' }] : [],
    { id: 'painel', rotulo: 'Painel' },
    { id: 'assistente', rotulo: 'Assistente' },
  ]

  return (
    <div className="min-h-screen bg-gray-100">
      <header className="flex items-center justify-between bg-white px-6 py-3 shadow">
        <span className="font-bold">Pedidos &amp; Estoque</span>
        <nav className="flex gap-1">
          {abas.map((a) => (
            <button key={a.id}
              className={`rounded px-3 py-1.5 text-sm ${aba === a.id ? 'bg-blue-600 text-white' : 'text-gray-600 hover:bg-gray-100'}`}
              onClick={() => setAba(a.id)}>
              {a.rotulo}
            </button>
          ))}
        </nav>
        <div className="flex items-center gap-3 text-sm">
          <span className="text-gray-500">{user.nome} <Badge cor="cinza">{user.perfil}</Badge></span>
          <button className="text-red-500" onClick={() => { limparSessao(); setLogado(false) }}>Sair</button>
        </div>
      </header>
      <main className="mx-auto max-w-4xl p-6">
        {aba === 'produtos' && <Produtos perfil={user.perfil} />}
        {aba === 'pedidos' && <Pedidos />}
        {aba === 'painel' && <Painel />}
        {aba === 'assistente' && <Assistente />}
      </main>
    </div>
  )
}
