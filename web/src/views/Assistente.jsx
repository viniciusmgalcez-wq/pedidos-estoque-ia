import { useEffect, useRef, useState } from 'react'
import { SendHorizonal, Sparkles, Database, Lock } from 'lucide-react'
import { api } from '../api.js'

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
      <div className="relative min-h-24 overflow-hidden rounded-2xl border border-blue-100 bg-[#09265c] px-5 py-4 shadow-sm dark:border-white/10">
        <img
          src="/assets/banners/banner-assistente.webp"
          alt=""
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 h-full w-full object-cover object-right opacity-85"
        />
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-r from-[#09265c] via-[#09265c]/90 to-[#09265c]/25" />
        <div className="relative flex items-center gap-3">
          <span className="shrink-0 rounded-xl border border-white/20 bg-white/10 p-2 text-cyan-200">
            <Sparkles size={18} />
          </span>
          <div className="min-w-0">
            <h1 className="font-display text-xl font-bold tracking-tight text-white sm:text-2xl">Assistente de dados</h1>
            <p className="text-sm text-blue-100">Pergunte em português — respostas com consultas somente leitura.</p>
          </div>
        </div>
      </div>

      <div className="mt-5 min-h-0 flex-1 space-y-4 overflow-y-auto pr-1">
        {mensagens.length === 0 && (
          <div className="glass anim-fade-up p-6">
            <p className="font-display font-semibold text-slate-900 dark:text-white">Experimente perguntar</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {SUGESTOES.map((s) => (
                <button key={s} onClick={() => perguntar(s)} className="rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-sm text-slate-700 transition-colors hover:border-cyan-500/40 hover:text-cyan-700 dark:border-white/10 dark:bg-white/[0.03] dark:text-slate-300 dark:hover:border-cyan-400/40 dark:hover:text-cyan-200">
                  {s}
                </button>
              ))}
            </div>
            <div className="mt-5 flex items-start gap-2 text-xs text-slate-500 dark:text-slate-400 dark:text-slate-500">
              <Lock size={13} className="mt-0.5 shrink-0 text-slate-600 dark:text-slate-300" />
              <span className="text-slate-600 dark:text-slate-500">Toda consulta passa por allowlist de tabelas e roda com um usuário Postgres sem permissão de escrita.</span>
            </div>
          </div>
        )}

        {mensagens.map((m, i) =>
          m.papel === 'user' ? (
            <div key={i} className="anim-fade-up flex justify-end">
              <p className="max-w-[85%] rounded-2xl rounded-br-md border border-cyan-500/20 bg-cyan-50 px-4 py-2.5 text-sm text-cyan-900 dark:border-cyan-400/20 dark:bg-cyan-400/10 dark:text-cyan-50">
                {m.texto}
              </p>
            </div>
          ) : (
            <div key={i} className="anim-fade-up flex justify-start">
              <div className="glass max-w-[92%] p-4">
                {m.erro ? (
                  <p className="text-sm text-rose-700 dark:text-rose-300">{m.erro}</p>
                ) : (
                  <>
                    <p className="text-sm text-slate-800 dark:text-white">{m.interpretacao}</p>
                    {m.linhas.length > 0 && (
                      <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200 dark:border-white/[0.06]">
                        <table className="w-full text-left text-xs">
                          <thead>
                            <tr className="border-b border-slate-200 text-slate-600 dark:border-white/[0.07] dark:text-slate-400">
                              {m.colunas.map((c) => (
                                <th key={c} className="px-3 py-2 font-medium uppercase tracking-wider">{c}</th>
                              ))}
                            </tr>
                          </thead>
                          <tbody>
                            {m.linhas.map((l, ri) => (
                              <tr key={ri} className="border-b border-slate-100 last:border-0 dark:border-white/[0.04]">
                                {l.map((v, ci) => (
                                  <td key={ci} className="px-3 py-2 font-mono text-slate-700 dark:text-slate-300">{String(v)}</td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                    <details className="mt-3 text-xs text-slate-600 dark:text-slate-400">
                      <summary className="flex cursor-pointer select-none items-center gap-1.5 hover:text-slate-900 dark:hover:text-white">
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
                <span key={d} className="anim-dot h-1.5 w-1.5 rounded-full bg-cyan-600 dark:bg-cyan-300" style={{ animationDelay: `${d * 0.25}s` }} />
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
          className="flex-1 bg-transparent px-3 text-sm text-slate-800 outline-none placeholder:text-slate-500 dark:text-white dark:placeholder:text-slate-500"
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
