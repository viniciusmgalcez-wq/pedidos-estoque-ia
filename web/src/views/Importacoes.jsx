import { useRef, useState } from 'react'
import {
  CircleCheck,
  FileText,
  FileUp,
  PackagePlus,
  ReceiptText,
  TriangleAlert,
  X,
} from 'lucide-react'
import { filialAtivaId, limparSessao, token } from '../api.js'
import { Badge, PageBanner, SelectField, useToast } from '../ui'

/* Contrato real do backend (app/routers/lote.py): multipart/form-data com o
   campo "arquivo" (UploadFile = File(...)), nos endpoints:
   - POST /lote/entradas/preview e /lote/entradas/confirmar (admin, estoquista)
   - POST /lote/pedidos/preview e /lote/pedidos/confirmar (admin, vendedor) */

const TIPOS = {
  entradas: {
    rotulo: 'Entradas de estoque',
    endpoint: 'entradas',
    perfis: ['admin', 'estoquista'],
    icone: PackagePlus,
    descricao: 'Cada linha válida registra uma entrada de estoque do produto na filial ativa, com movimentação rastreada na auditoria.',
    colunas: [
      ['sku', 'Código (SKU) do produto cadastrado'],
      ['quantidade', 'Número inteiro maior que zero'],
      ['observacao', 'Opcional — texto livre'],
    ],
    exemplo: 'sku,quantidade,observacao\nCAMISETA-M,10,nota fiscal 123\nCALCA-38,3',
  },
  pedidos: {
    rotulo: 'Pedidos',
    endpoint: 'pedidos',
    perfis: ['admin', 'vendedor'],
    icone: ReceiptText,
    descricao: 'Linhas consecutivas com o mesmo cliente_documento formam um pedido. O preço vem sempre do banco: pedido com estoque suficiente nasce confirmado, caso contrário nasce rascunho com o motivo no relatório.',
    colunas: [
      ['cliente_documento', 'Documento exato do cliente cadastrado'],
      ['sku', 'Código (SKU) do produto cadastrado'],
      ['quantidade', 'Número inteiro maior que zero'],
    ],
    exemplo: 'cliente_documento,sku,quantidade\n123.456.789-00,CAMISETA-M,2\n123.456.789-00,CALCA-38,1\n987.654.321-11,CAMISETA-M,5',
  },
}

const LIMITE_LINHAS = 1000

function formatarErro(resp, padrao) {
  const detalhe = resp?.detail
  return typeof detalhe === 'string' ? detalhe : padrao
}

async function enviarLote(caminho, arquivo) {
  const corpo = new FormData()
  corpo.append('arquivo', arquivo)
  const filial = filialAtivaId()
  const resp = await fetch(`/api${caminho}`, {
    method: 'POST',
    headers: {
      ...(token() ? { Authorization: `Bearer ${token()}` } : {}),
      ...(filial ? { 'X-Filial-Id': String(filial) } : {}),
    },
    body: corpo,
  })
  if (resp.status === 401) {
    limparSessao()
    window.location.reload()
    throw new Error('Sessão expirada')
  }
  if (!resp.ok) {
    let mensagem
    try {
      mensagem = formatarErro(await resp.json(), resp.statusText)
    } catch {
      mensagem = resp.statusText
    }
    throw new Error(mensagem)
  }
  return resp.json()
}

/* Espelha o parser do backend (_ler_csv): separador ';' ou ',' por contagem
   nas primeiras 5 linhas, células aparadas, linhas vazias ignoradas e
   cabeçalho removido quando detectado. */
function analisarCsv(texto) {
  const brutas = texto.split(/\r?\n/)
  const amostra = brutas.slice(0, 5).join('\n')
  const separador = (amostra.match(/;/g) || []).length > (amostra.match(/,/g) || []).length ? ';' : ','
  const linhas = brutas
    .map((linha) => linha.split(separador).map((cel) => cel.trim()))
    .filter((cel) => cel.some((c) => c))
  if (linhas.length) {
    const cabecalho = linhas[0].map((c) => c.toLowerCase())
    if (cabecalho[0] === 'sku' || (cabecalho.includes('sku') && cabecalho.includes('quantidade'))) {
      linhas.shift()
    }
  }
  return linhas
}

function ResumoContagem({ itens }) {
  return (
    <div className="flex flex-wrap gap-2">
      {itens.map(([rotulo, valor, cor]) => (
        <Badge key={rotulo} cor={cor}>
          {rotulo}: <strong className="font-semibold">{valor}</strong>
        </Badge>
      ))}
    </div>
  )
}

function ListaErros({ erros }) {
  if (!erros?.length) return null
  return (
    <div className="rounded-xl border border-rose-200 bg-rose-50/70 p-4 dark:border-rose-400/20 dark:bg-rose-400/[0.06]">
      <p className="flex items-center gap-2 text-sm font-semibold text-rose-700 dark:text-rose-300">
        <TriangleAlert size={16} /> Linhas rejeitadas ({erros.length})
      </p>
      <ul className="mt-2 max-h-56 space-y-1 overflow-y-auto text-sm text-rose-700 dark:text-rose-300">
        {erros.map((erro) => (
          <li key={`${erro.linha}-${erro.motivo}`} className="flex gap-2">
            <span className="shrink-0 font-mono text-xs font-semibold">Linha {erro.linha}</span>
            <span className="min-w-0">{erro.motivo}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function Importacoes({ perfil }) {
  const toast = useToast()
  const tiposPermitidos = Object.keys(TIPOS).filter((id) => TIPOS[id].perfis.includes(perfil))
  const [tipo, setTipo] = useState(tiposPermitidos[0])
  const [arquivo, setArquivo] = useState(null)
  const [linhasCsv, setLinhasCsv] = useState(null)
  const [preview, setPreview] = useState(null)
  const [relatorio, setRelatorio] = useState(null)
  const [processando, setProcessando] = useState(false)
  const [confirmando, setConfirmando] = useState(false)
  const inputArquivoRef = useRef(null)

  const definicao = TIPOS[tipo]
  const ehPedidos = tipo === 'pedidos'

  function limparSelecao() {
    setArquivo(null)
    setLinhasCsv(null)
    setPreview(null)
    setRelatorio(null)
    if (inputArquivoRef.current) inputArquivoRef.current.value = ''
  }

  function aoTrocarTipo(id) {
    setTipo(id)
    limparSelecao()
  }

  function aoEscolherArquivo(evento) {
    const escolhido = evento.target.files?.[0] || null
    setArquivo(escolhido)
    setPreview(null)
    setRelatorio(null)
    setLinhasCsv(null)
  }

  function descartar() {
    limparSelecao()
    toast.ok('Importação abortada — nada foi gravado.')
  }

  async function preVisualizar() {
    if (!arquivo) return
    setProcessando(true)
    setRelatorio(null)
    try {
      const [texto, rel] = await Promise.all([arquivo.text(), enviarLote(`/lote/${definicao.endpoint}/preview`, arquivo)])
      setLinhasCsv(analisarCsv(texto))
      setPreview(rel)
    } catch (erro) {
      setPreview(null)
      setLinhasCsv(null)
      toast.erro(erro.message)
    } finally {
      setProcessando(false)
    }
  }

  async function confirmar() {
    if (!arquivo || !preview) return
    setConfirmando(true)
    try {
      const rel = await enviarLote(`/lote/${definicao.endpoint}/confirmar`, arquivo)
      setRelatorio(rel)
      const gravadas = ehPedidos ? `confirmados: ${rel.confirmados}, rascunhos: ${rel.rascunhos}` : `gravadas: ${rel.gravadas}`
      toast.ok(`Importação concluída (${gravadas}, rejeitadas: ${rel.rejeitadas}).`)
    } catch (erro) {
      toast.erro(erro.message)
    } finally {
      setConfirmando(false)
    }
  }

  const podeConfirmar = !!arquivo && !!preview && preview.validas > 0 && !processando && !confirmando && !relatorio

  const errosPorLinha = new Map((preview?.erros || relatorio?.erros || []).map((erro) => [erro.linha, erro.motivo]))
  const linhasValidas = (linhasCsv || []).map((celulas, indice) => ({ numero: indice + 1, celulas })).filter((linha) => !errosPorLinha.has(linha.numero))
  const gruposPedidos = preview?.pedidos || relatorio?.pedidos || []

  return (
    <div className="space-y-5">
      <PageBanner
        titulo="Importações em lote"
        sub="Entradas de estoque e pedidos a partir de arquivo CSV"
        icone={FileUp}
      />

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          {/* 1 — seletor de tipo e upload */}
          <section className="glass rounded-2xl p-5">
            <h2 className="flex items-center gap-2 font-display text-lg font-bold text-slate-900 dark:text-white">
              <FileUp size={18} className="text-blue-600 dark:text-blue-300" /> 1. Tipo e arquivo
            </h2>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <label className="block text-sm font-medium text-slate-700 dark:text-slate-200">
                Tipo de importação
                <div className="mt-1.5">
                  <SelectField
                    id="importacao-tipo"
                    name="tipo"
                    value={tipo}
                    ariaLabel="Tipo de importação"
                    onChange={aoTrocarTipo}
                    options={tiposPermitidos.map((id) => ({ value: id, label: TIPOS[id].rotulo }))}
                  />
                </div>
              </label>
              <div className="text-sm font-medium text-slate-700 dark:text-slate-200">
                Arquivo CSV
                <div className="mt-1.5 flex flex-wrap items-center gap-2">
                  <input ref={inputArquivoRef} type="file" accept=".csv,text/csv" className="hidden" onChange={aoEscolherArquivo} aria-label="Selecionar arquivo CSV" />
                  <button
                    type="button"
                    onClick={() => inputArquivoRef.current?.click()}
                    className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 shadow-sm transition-colors hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700 dark:border-white/10 dark:bg-white/[0.03] dark:text-slate-200 dark:hover:bg-white/[0.06]"
                  >
                    <FileUp size={15} /> Escolher arquivo
                  </button>
                  {arquivo && (
                    <span className="flex min-w-0 items-center gap-1.5 rounded-lg bg-slate-100 px-2.5 py-1.5 text-xs text-slate-600 dark:bg-white/[0.06] dark:text-slate-300">
                      <FileText size={13} className="shrink-0" />
                      <span className="max-w-48 truncate font-medium">{arquivo.name}</span>
                      <span className="shrink-0 text-slate-400">({(arquivo.size / 1024).toFixed(1)} KB)</span>
                    </span>
                  )}
                </div>
              </div>
            </div>
            <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">{definicao.descricao}</p>
            <div className="mt-4 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={preVisualizar}
                disabled={!arquivo || processando || confirmando}
                className="btn-neon"
              >
                {processando ? 'Validando…' : 'Pré-visualizar'}
              </button>
              <button
                type="button"
                onClick={descartar}
                disabled={(!arquivo && !preview && !relatorio) || processando || confirmando}
                className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 shadow-sm transition-colors hover:border-rose-300 hover:bg-rose-50 hover:text-rose-700 disabled:cursor-not-allowed disabled:opacity-50 dark:border-white/10 dark:bg-white/[0.03] dark:text-slate-200 dark:hover:bg-rose-400/10"
              >
                <X size={15} /> Abortar / limpar
              </button>
            </div>
          </section>

          {/* 3 — pré-visualização (preview do backend NÃO grava nada) */}
          {preview && !relatorio && (
            <section className="glass anim-fade-up rounded-2xl p-5">
              <h2 className="font-display text-lg font-bold text-slate-900 dark:text-white">2. Pré-visualização — nada foi gravado</h2>
              <div className="mt-3">
                <ResumoContagem
                  itens={[
                    ['Linhas processadas', preview.processadas, 'azul'],
                    ['Válidas', preview.validas, preview.validas > 0 ? 'verde' : 'vermelho'],
                    ['Rejeitadas', preview.rejeitadas, preview.rejeitadas > 0 ? 'vermelho' : 'cinza'],
                    ...(ehPedidos
                      ? [['Confirmados (previstos)', preview.confirmados, 'azul'], ['Rascunhos (previstos)', preview.rascunhos, 'amarelo']]
                      : []),
                  ]}
                />
              </div>

              {gruposPedidos.length > 0 && (
                <div className="mt-4 overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
                  <table className="w-full text-left text-sm">
                    <thead className="bg-slate-50/70 text-xs text-slate-500">
                      <tr>
                        <th className="px-4 py-2.5">Cliente</th>
                        <th className="px-4 py-2.5">Linha inicial</th>
                        <th className="px-4 py-2.5">Linhas</th>
                        <th className="px-4 py-2.5">Status previsto</th>
                        <th className="px-4 py-2.5">Motivo</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-white/[0.05]">
                      {gruposPedidos.map((grupo) => (
                        <tr key={`${grupo.documento}-${grupo.linha_inicial}`} className="text-slate-700 dark:text-slate-300">
                          <td className="px-4 py-2.5 font-medium text-slate-900 dark:text-white">{grupo.documento}</td>
                          <td className="px-4 py-2.5 font-mono text-xs">{grupo.linha_inicial}</td>
                          <td className="px-4 py-2.5">{grupo.linhas}</td>
                          <td className="px-4 py-2.5">
                            {grupo.status === 'confirmado' ? <Badge cor="verde">Confirmado</Badge> : <Badge cor="amarelo">Rascunho</Badge>}
                          </td>
                          <td className="px-4 py-2.5 text-xs">{grupo.motivo || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {linhasValidas.length > 0 && (
                <div className="mt-4 overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
                  <table className="w-full text-left text-sm">
                    <thead className="bg-slate-50/70 text-xs text-slate-500">
                      <tr>
                        <th className="px-4 py-2.5">Linha</th>
                        {ehPedidos && <th className="px-4 py-2.5">Cliente</th>}
                        <th className="px-4 py-2.5">SKU</th>
                        <th className="px-4 py-2.5">Quantidade</th>
                        {!ehPedidos && <th className="px-4 py-2.5">Observação</th>}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-white/[0.05]">
                      {linhasValidas.map((linha) => (
                        <tr key={linha.numero} className="text-slate-700 dark:text-slate-300">
                          <td className="px-4 py-2.5 font-mono text-xs">{linha.numero}</td>
                          {ehPedidos && <td className="px-4 py-2.5">{linha.celulas[0]}</td>}
                          <td className="px-4 py-2.5 font-mono text-xs">{ehPedidos ? linha.celulas[1] : linha.celulas[0]}</td>
                          <td className="px-4 py-2.5 font-semibold">{ehPedidos ? linha.celulas[2] : linha.celulas[1]}</td>
                          {!ehPedidos && <td className="px-4 py-2.5 text-xs text-slate-500">{linha.celulas[2] || '—'}</td>}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <div className="mt-4">
                <ListaErros erros={preview.erros} />
              </div>

              {/* 4 — confirmar (desabilitado sem linhas válidas ou quando abortado/limpo) */}
              <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-slate-50/60 p-4 dark:border-white/10 dark:bg-white/[0.03]">
                <p className="min-w-0 flex-1 text-sm text-slate-600 dark:text-slate-300">
                  {preview.validas > 0
                    ? `${preview.validas} linha(s) válida(s) prontas. Confirmar para gravar.`
                    : 'Nenhuma linha válida: corrija o CSV e pré-visualize novamente. Nada será gravado.'}
                </p>
                <button type="button" onClick={confirmar} disabled={!podeConfirmar} className="btn-neon">
                  {confirmando ? 'Gravando…' : 'Confirmar importação'}
                </button>
              </div>
            </section>
          )}

          {/* 5 — relatório final após confirmar */}
          {relatorio && (
            <section className="glass anim-fade-up rounded-2xl p-5">
              <h2 className="flex items-center gap-2 font-display text-lg font-bold text-slate-900 dark:text-white">
                <CircleCheck size={18} className="text-emerald-500" /> Importação concluída
              </h2>
              <div className="mt-3">
                <ResumoContagem
                  itens={[
                    ['Linhas processadas', relatorio.processadas, 'azul'],
                    ...(ehPedidos
                      ? [
                          ['Confirmados', relatorio.confirmados, relatorio.confirmados > 0 ? 'verde' : 'cinza'],
                          ['Rascunhos', relatorio.rascunhos, relatorio.rascunhos > 0 ? 'amarelo' : 'cinza'],
                        ]
                      : [['Gravadas', relatorio.gravadas, relatorio.gravadas > 0 ? 'verde' : 'cinza']]),
                    ['Rejeitadas', relatorio.rejeitadas, relatorio.rejeitadas > 0 ? 'vermelho' : 'cinza'],
                  ]}
                />
              </div>
              {gruposPedidos.length > 0 && (
                <div className="mt-4 overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
                  <table className="w-full text-left text-sm">
                    <thead className="bg-slate-50/70 text-xs text-slate-500">
                      <tr>
                        <th className="px-4 py-2.5">Cliente</th>
                        <th className="px-4 py-2.5">Linhas</th>
                        <th className="px-4 py-2.5">Status</th>
                        <th className="px-4 py-2.5">Pedido</th>
                        <th className="px-4 py-2.5">Motivo</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-white/[0.05]">
                      {gruposPedidos.map((grupo) => (
                        <tr key={`${grupo.documento}-${grupo.linha_inicial}`} className="text-slate-700 dark:text-slate-300">
                          <td className="px-4 py-2.5 font-medium text-slate-900 dark:text-white">{grupo.documento}</td>
                          <td className="px-4 py-2.5">{grupo.linhas}</td>
                          <td className="px-4 py-2.5">
                            {grupo.status === 'confirmado' ? <Badge cor="verde">Confirmado</Badge> : <Badge cor="amarelo">Rascunho</Badge>}
                          </td>
                          <td className="px-4 py-2.5 font-mono text-xs">{grupo.pedido_id ?? '—'}</td>
                          <td className="px-4 py-2.5 text-xs">{grupo.motivo || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <div className="mt-4">
                <ListaErros erros={relatorio.erros} />
              </div>
              <button type="button" onClick={limparSelecao} className="btn-neon mt-4">Nova importação</button>
            </section>
          )}
        </div>

        {/* 6 — instruções do formato */}
        <aside className="glass h-fit rounded-2xl p-5 lg:sticky lg:top-20">
          <h2 className="flex items-center gap-2 font-display text-lg font-bold text-slate-900 dark:text-white">
            <FileText size={18} className="text-blue-600 dark:text-blue-300" /> Formato do CSV
          </h2>
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">{definicao.descricao}</p>
          <ul className="mt-4 space-y-2 text-sm text-slate-700 dark:text-slate-300">
            {definicao.colunas.map(([coluna, descricao]) => (
              <li key={coluna} className="flex flex-col gap-0.5 rounded-lg bg-slate-50 px-3 py-2 dark:bg-white/[0.04]">
                <code className="text-xs font-semibold text-blue-700 dark:text-blue-300">{coluna}</code>
                <span className="text-xs text-slate-600 dark:text-slate-400">{descricao}</span>
              </li>
            ))}
          </ul>
          <p className="mt-4 text-xs font-medium text-slate-500">Exemplo:</p>
          <pre className="mt-1.5 overflow-x-auto rounded-lg bg-slate-900 p-3 text-xs leading-relaxed text-emerald-300">{definicao.exemplo}</pre>
          <ul className="mt-4 list-disc space-y-1 pl-4 text-xs text-slate-500 dark:text-slate-400">
            <li>Separação por <code>;</code> ou <code>,</code> (detectada automaticamente).</li>
            <li>Cabeçalho na primeira linha é opcional.</li>
            <li>Codificação UTF-8 (aceita Latin-1).</li>
            <li>Limite de {LIMITE_LINHAS} linhas por importação.</li>
            <li>A pré-visualização valida tudo antes de gravar; linhas rejeitadas não bloqueiam as válidas.</li>
          </ul>
        </aside>
      </div>
    </div>
  )
}
