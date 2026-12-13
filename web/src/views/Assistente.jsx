import { useEffect, useRef, useState } from 'react'
import { SendHorizonal, Sparkles, Database, Lock } from 'lucide-react'
import { api } from '../api'
import { useToast } from '../ui'

const SUGESTOES = [
  'quais produtos mais saíram este mês?',
  'quais produtos têm estoque baixo?',
  'qual o faturamento por mês?',
  'liste os clientes mais recentes',
]

export default function Assistente() {
  const [mensagens, setMensagens] = useState([])
  const [texto, setTexto] = useState('')
  const [pensando, setPensando] = useState(false)
  const fim = useRef(null)
  const toast = useToast()

  useEffect(() => {
    fim.current?.scrollIntoView({ behavior: 'smooth' })
  }, [mensagens, pensando])

  async function perguntar(pergunta) {
    const q = (pergunta ?? texto).trim()
    if (!q || pensando) return
    setTexto('')
    setMensagens((m) => [...m, { papel: 'user', texto: q }])
    setPensando(true)
    try {
      const r = await api('/assistente/perguntar', { method: 'POST', body: { pergunta: q } })
      setMensagens((m) => [...m, { papel: 'ia', ...r }])
    } catch (err) {
      setMensagens((m) => [...m, { papel: 'ia', erro: err.message }])
    } finally {
      setPensando(false)
    }
  }

  return (
    <div className="mx-auto flex h-[calc(100vh-7.5rem)] max-w-3xl flex-col">
      <div className="flex items-center gap-3">
        <span className="rounded-xl border border-fuchsia-500/20 bg-fuchsia-50 p-2 text-fuchsia-600 dark:border-fuchsia-400/20 dark:bg-fuchsia-400/10 dark:text-fuchsia-300">
          <Sparkles size={18} />
        </span>
        <div>
          <h1 className="font-display text-2xl font-bold tracking-tight text-white dark:text-white">Assistente de dados</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 dark:text-slate-500">Pergunte em português — a resposta é SQL validado, executado somente leitura.</p>
        </div>
      </div>

      <div className="mt-5 min-h-0 flex-1 space-y-4 overflow-y-auto pr-1">
        {mensagens.length === 0 && (
          <div className="glass anim-fade-up p-6">
            <p className="font-display font-semibold text-slate-200 dark:text-slate-100 dark:text-white">Experimente perguntar</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {SUGESTOES.map((s) => (
                <button key={s} onClick={() => perguntar(s)} className="rounded-full border border-white/10 bg-white/[0.03] px-3.5 py-1.5 text-sm text-slate-300 dark:text-slate-400 transition-colors hover:border-cyan-500/40 hover:text-cyan-700 dark:hover:border-cyan-400/40 dark:hover:text-cyan-200">
                  {s}
                </button>
              ))}
            </div>
            <div className="mt-5 flex items-start gap-2 text-xs text-slate-500 dark:text-slate-400 dark:text-slate-500">
              <Lock size={13} className="mt-0.5 shrink-0 text-slate-600 dark:text-slate-300" />
              Toda consulta passa por allowlist de tabelas e roda com um usuário Postgres sem permissão de escrita.
            </div>
          </div>
        )}

        {mensagens.map((m, i) =>
          m.papel === 'user' ? (
            <div key={i} className="anim-fade-up flex justify-end">
              <p className="max-w-[85%] rounded-2xl rounded-br-md border border-cyan-400/20 bg-cyan-400/10 px-4 py-2.5 text-sm text-cyan-50">
                {m.texto}
              </p>
            </div>
          ) : (
            <div key={i} className="anim-fade-up flex justify-start">
              <div className="glass max-w-[92%] p-4">
                {m.erro ? (
                  <p className="text-sm text-rose-300">{m.erro}</p>
                ) : (
                  <>
                    <p className="text-sm text-slate-200 dark:text-slate-100 dark:text-white">{m.interpretacao}</p>
                    {m.linhas.length > 0 && (
                      <div className="mt-3 overflow-x-auto rounded-xl border border-white/[0.06]">
                        <table className="w-full text-left text-xs">
                          <thead>
                            <tr className="border-b border-white/[0.07] text-slate-500 dark:text-slate-400 dark:text-slate-500">
                              {m.colunas.map((c) => (
                                <th key={c} className="px-3 py-2 font-medium uppercase tracking-wider">{c}</th>
                              ))}
                            </tr>
                          </thead>
                          <tbody>
                            {m.linhas.map((l, ri) => (
                              <tr key={ri} className="border-b border-white/[0.04] last:border-0">
                                {l.map((v, ci) => (
                                  <td key={ci} className="px-3 py-2 font-mono text-slate-300 dark:text-slate-400">{String(v)}</td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                    <details className="mt-3 text-xs text-slate-500 dark:text-slate-400 dark:text-slate-500">
                      <summary className="flex cursor-pointer select-none items-center gap-1.5 hover:text-slate-300 dark:text-slate-400">
                        <Database size={12} /> ver SQL executado
                      </summary>
                      <pre className="mt-2 overflow-x-auto rounded-lg bg-black/40 p-3 font-mono text-[11px] leading-relaxed text-cyan-100/90">{m.sql}</pre>
                    </details>
                  </>
                )}
              </div>
            </div>
          )
        )}

        {pensando && (
          <div className="flex justify-start">
            <div className="glass flex items-center gap-1.5 px-4 py-3">
              {[0, 1, 2].map((d) => (
                <span key={d} className="anim-dot h-1.5 w-1.5 rounded-full bg-cyan-300" style={{ animationDelay: `${d * 0.25}s` }} />
              ))}
            </div>
          </div>
        )}
        <div ref={fim} />
      </div>

      <form
        onSubmit={(e) => { e.preventDefault(); perguntar() }}
        className="glass mt-4 flex items-center gap-2 p-2"
      >
        <input
          className="flex-1 bg-transparent px-3 text-sm text-slate-100 dark:text-white placeholder:text-slate-400 dark:placeholder:text-slate-500 dark:text-slate-400 dark:text-slate-500 outline-none"
          placeholder="Pergunte algo sobre produtos, pedidos, estoque..."
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
        />
        <button className="btn-neon flex items-center gap-1.5" disabled={pensando || !texto.trim()}>
          <SendHorizonal size={15} /> Enviar
        </button>
      </form>
    </div>
  )
}
