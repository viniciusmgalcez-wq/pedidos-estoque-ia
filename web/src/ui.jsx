import { createContext, useCallback, useContext, useEffect, useId, useRef, useState } from 'react'
import { Check, CheckCircle2, AlertTriangle, ChevronDown, Info, Search, Sun, Moon, X } from 'lucide-react'
import { temaInicial, aplicarTema, alternarTema } from './tema'

export const fmtMoeda = (centavos) =>
  (centavos / 100).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })

/* ---------- tema ---------- */

const TemaCtx = createContext({ tema: 'light', alternar: () => {} })

export function ThemeProvider({ children }) {
  const [tema, setTema] = useState(temaInicial)
  useEffect(() => aplicarTema(tema), [])
  const alternar = () => setTema(alternarTema)
  return <TemaCtx.Provider value={{ tema, alternar }}>{children}</TemaCtx.Provider>
}

export function ThemeToggle({ className = '' }) {
  const { tema, alternar } = useContext(TemaCtx)
  return (
    <button
      onClick={alternar}
      title={tema === 'dark' ? 'Tema claro' : 'Tema escuro'}
      className={`rounded-xl border border-slate-200 p-2 text-slate-500 transition-colors hover:border-slate-400 hover:text-slate-800 dark:border-white/10 dark:text-slate-400 dark:hover:border-white/25 dark:hover:text-white ${className}`}
    >
      {tema === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
    </button>
  )
}

/* ---------- banner de página (identidade visual das telas) ---------- */

const IMAGENS_BANNER = {
  ondas: {
    claro: '/assets/banners/banner-operacao.webp',
    escuro: '/assets/banners/banner-ondas-escuro.webp',
  },
  grafico: {
    claro: '/assets/banners/banner-dashboard.webp',
    escuro: '/assets/banners/banner-dashboard.webp',
  },
  circuito: {
    claro: '/assets/banners/banner-assistente.webp',
    escuro: '/assets/banners/banner-assistente.webp',
  },
}

export function PageBanner({ titulo, sub, icone: Icone, arte = 'ondas', tom = 'claro', acao, className = '' }) {
  const escuro = tom === 'escuro'
  const imgs = IMAGENS_BANNER[arte] || IMAGENS_BANNER.ondas
  return (
    <div
      className={`relative flex min-h-28 items-center overflow-hidden rounded-2xl shadow-sm ${
        escuro ? 'bg-[#0c3472]' : 'border border-slate-200 bg-white dark:border-white/10 dark:bg-slate-950'
      } ${className}`}
    >
      {escuro ? (
        <img
          src={imgs.escuro}
          alt=""
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 h-full w-full object-cover object-right opacity-95"
        />
      ) : (
        <>
          <img
            src={imgs.claro}
            alt=""
            aria-hidden="true"
            className={`pointer-events-none absolute inset-y-0 right-0 h-full w-[58%] object-cover object-right dark:hidden ${
              arte === 'ondas' ? 'opacity-90' : 'opacity-25'
            }`}
          />
          <img
            src={imgs.escuro}
            alt=""
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 right-0 hidden h-full w-[58%] object-cover object-right opacity-45 dark:block"
          />
        </>
      )}
      <div
        className={`pointer-events-none absolute inset-0 ${escuro
          ? 'bg-gradient-to-r from-[#0c3472] via-[#0c3472]/80 to-[#0c3472]/15'
          : 'bg-gradient-to-r from-white via-white/90 to-transparent dark:from-slate-950 dark:via-slate-950/88 dark:to-transparent'}`}
      />
      <div className="relative flex w-full flex-wrap items-center justify-between gap-3 px-5 py-4">
        <div className="flex min-w-0 items-center gap-3">
          {Icone && (
            <span
              className={`hidden shrink-0 rounded-xl p-2.5 sm:block ${
                escuro ? 'border border-white/20 bg-white/10 text-cyan-200' : 'bg-blue-50 text-blue-600 dark:bg-white/[0.06] dark:text-blue-300'
              }`}
            >
              <Icone size={20} />
            </span>
          )}
          <div className="min-w-0">
            <h1 className={`font-display text-2xl font-bold tracking-tight ${escuro ? 'text-white' : 'text-slate-900 dark:text-white'}`}>
              {titulo}
            </h1>
            {sub && <p className={`mt-1 text-sm ${escuro ? 'text-blue-100' : 'text-slate-600 dark:text-slate-300'}`}>{sub}</p>}
          </div>
        </div>
        {acao}
      </div>
    </div>
  )
}

/* ---------- primitivos ---------- */

export function Badge({ cor = 'cinza', children }) {
  const cores = {
    verde: 'border-emerald-500/25 bg-emerald-50 text-emerald-700 dark:border-emerald-400/25 dark:bg-emerald-400/10 dark:text-emerald-300',
    amarelo: 'border-amber-500/25 bg-amber-50 text-amber-700 dark:border-amber-400/25 dark:bg-amber-400/10 dark:text-amber-300',
    vermelho: 'border-rose-500/25 bg-rose-50 text-rose-700 dark:border-rose-400/25 dark:bg-rose-400/10 dark:text-rose-300',
    azul: 'border-cyan-500/25 bg-cyan-50 text-cyan-700 dark:border-cyan-400/25 dark:bg-cyan-400/10 dark:text-cyan-300',
    cinza: 'border-slate-300 bg-slate-100 text-slate-600 dark:border-white/10 dark:bg-white/5 dark:text-slate-400',
  }
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${cores[cor]}`}>
      {children}
    </span>
  )
}

export function SearchField({
  value,
  onChange,
  placeholder,
  ariaLabel,
  className = '',
  compact = false,
  inputRef,
  onKeyDown,
}) {
  const internalRef = useRef(null)
  const fieldRef = inputRef || internalRef

  return (
    <div className={`relative min-w-0 ${className}`}>
      <Search
        size={compact ? 15 : 16}
        aria-hidden="true"
        className={`pointer-events-none absolute top-1/2 -translate-y-1/2 text-slate-500 dark:text-slate-400 ${compact ? 'left-3' : 'left-3.5'}`}
      />
      <input
        ref={fieldRef}
        type="search"
        role="searchbox"
        aria-label={ariaLabel}
        autoComplete="off"
        autoCapitalize="none"
        spellCheck={false}
        className={`search-input ${compact ? 'search-input-compact' : ''}`}
        placeholder={placeholder}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={onKeyDown}
      />
      {value && (
        <button
          type="button"
          aria-label="Limpar busca"
          onClick={() => {
            onChange('')
            fieldRef.current?.focus()
          }}
          className="absolute right-2 top-1/2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-lg text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 dark:text-slate-400 dark:hover:bg-white/10 dark:hover:text-white"
        >
          <X size={15} aria-hidden="true" />
        </button>
      )}
    </div>
  )
}

export function SelectField({
  id,
  name,
  value,
  defaultValue = '',
  onChange,
  options = [],
  placeholder = 'Selecione uma opção...',
  ariaLabel,
  required = false,
  disabled = false,
  searchable,
  className = 'w-full',
}) {
  const generatedId = useId()
  const triggerId = id || `select-${generatedId}`
  const listId = `${triggerId}-options`
  const containerRef = useRef(null)
  const triggerRef = useRef(null)
  const searchRef = useRef(null)
  const controlled = value !== undefined
  const [internalValue, setInternalValue] = useState(String(defaultValue ?? ''))
  const [aberto, setAberto] = useState(false)
  const [busca, setBusca] = useState('')
  const valorAtual = String((controlled ? value : internalValue) ?? '')
  const opcoes = options.map((option) => ({
    value: String(option.value ?? ''),
    label: option.label ?? '',
    description: option.description || '',
  }))
  const selected = opcoes.find((option) => option.value === valorAtual)
  const permiteBusca = searchable ?? opcoes.length > 5
  const filtradas = opcoes.filter((option) =>
    `${option.label} ${option.description}`.toLocaleLowerCase('pt-BR').includes(busca.trim().toLocaleLowerCase('pt-BR')),
  )

  useEffect(() => {
    if (!aberto) return undefined

    function fecharFora(event) {
      if (!containerRef.current?.contains(event.target)) setAberto(false)
    }

    function fecharComEscape(event) {
      if (event.key === 'Escape') {
        setAberto(false)
        setBusca('')
        triggerRef.current?.focus()
      }
    }

    document.addEventListener('pointerdown', fecharFora)
    document.addEventListener('keydown', fecharComEscape)
    return () => {
      document.removeEventListener('pointerdown', fecharFora)
      document.removeEventListener('keydown', fecharComEscape)
    }
  }, [aberto])

  useEffect(() => {
    if (aberto && permiteBusca) searchRef.current?.focus()
  }, [aberto, permiteBusca])

  function selecionar(optionValue) {
    const nextValue = String(optionValue)
    if (!controlled) setInternalValue(nextValue)
    onChange?.(nextValue)
    setAberto(false)
    setBusca('')
    triggerRef.current?.focus()
  }

  function navegarOpcoes(event) {
    const teclas = event.currentTarget.tagName === 'INPUT'
      ? ['ArrowDown']
      : ['ArrowDown', 'ArrowUp', 'Home', 'End']
    if (!teclas.includes(event.key)) return

    const itens = Array.from(containerRef.current?.querySelectorAll('[role="option"]') || [])
    if (itens.length === 0) return

    event.preventDefault()
    const indiceAtual = itens.indexOf(document.activeElement)
    if (event.key === 'Home') return itens[0].focus()
    if (event.key === 'End') return itens[itens.length - 1].focus()
    if (event.key === 'ArrowDown') return itens[(indiceAtual + 1) % itens.length].focus()
    itens[(indiceAtual <= 0 ? itens.length : indiceAtual) - 1].focus()
  }

  return (
    <div ref={containerRef} className={`relative ${className}`}>
      {(name || required) && (
        <select
          aria-hidden="true"
          className="sr-only"
          name={name}
          onChange={(event) => selecionar(event.target.value)}
          onInvalid={(event) => {
            event.preventDefault()
            setAberto(true)
            triggerRef.current?.focus()
          }}
          required={required}
          tabIndex={-1}
          value={valorAtual}
        >
          <option value="" />
          {opcoes.map((option) => (
            <option key={option.value} value={option.value}>{option.label}</option>
          ))}
        </select>
      )}
      <button
        ref={triggerRef}
        id={triggerId}
        type="button"
        aria-label={ariaLabel || selected?.label || placeholder}
        aria-haspopup="listbox"
        aria-expanded={aberto}
        aria-controls={listId}
        aria-required={required || undefined}
        disabled={disabled}
        onClick={() => {
          setBusca('')
          setAberto((current) => !current)
        }}
        onKeyDown={(event) => {
          if (event.key === 'ArrowDown' && !aberto) {
            event.preventDefault()
            setAberto(true)
          }
        }}
        className="select-trigger group flex min-h-11 w-full items-center justify-between gap-3 rounded-xl border border-slate-300 bg-white px-3 py-2 text-left text-sm font-medium text-slate-800 shadow-sm transition-all hover:border-blue-400 hover:shadow-md focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-cyan-500/15 disabled:cursor-not-allowed disabled:opacity-60 dark:border-white/15 dark:bg-slate-950/50 dark:text-slate-100 dark:hover:border-blue-300/40"
      >
        <span className={`min-w-0 flex-1 truncate ${selected ? '' : 'text-slate-500 dark:text-slate-400'}`}>
          {selected?.label || placeholder}
        </span>
        <span className="flex shrink-0 items-center gap-2">
          {selected && <Check size={15} aria-hidden="true" className="text-blue-600 dark:text-blue-300" />}
          <ChevronDown
            size={16}
            aria-hidden="true"
            className={`text-slate-500 transition-transform group-hover:text-blue-600 dark:text-slate-400 dark:group-hover:text-blue-300 ${aberto ? 'rotate-180' : ''}`}
          />
        </span>
      </button>
      {aberto && (
        <div
          id={listId}
          className="anim-fade-up absolute left-0 right-0 top-full z-[70] mt-2 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl shadow-slate-900/10 dark:border-white/10 dark:bg-[#101827] dark:shadow-black/30"
        >
          {permiteBusca && (
            <div className="border-b border-slate-100 p-3 dark:border-white/[0.08]">
              <SearchField
                inputRef={searchRef}
                ariaLabel={`Buscar ${ariaLabel || 'opção'}`}
                compact
                onChange={setBusca}
                onKeyDown={navegarOpcoes}
                placeholder="Buscar..."
                value={busca}
              />
              <p className="mt-2 px-1 text-[11px] font-medium text-slate-500 dark:text-slate-400">
                {filtradas.length} {filtradas.length === 1 ? 'opção encontrada' : 'opções encontradas'}
              </p>
            </div>
          )}
          {filtradas.length > 0 ? (
            <div role="listbox" aria-label={ariaLabel || 'Opções disponíveis'} className="max-h-64 space-y-1 overflow-y-auto p-2">
              {filtradas.map((option) => {
                const isSelected = option.value === valorAtual
                return (
                  <button
                    key={option.value}
                    type="button"
                    role="option"
                    aria-selected={isSelected}
                    onClick={() => selecionar(option.value)}
                    onKeyDown={navegarOpcoes}
                    className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
                      isSelected
                        ? 'bg-blue-50 text-blue-950 dark:bg-blue-400/10 dark:text-white'
                        : 'text-slate-700 hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-white/[0.05]'
                    }`}
                  >
                    <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${
                      isSelected
                        ? 'bg-blue-100 text-blue-700 dark:bg-blue-300/15 dark:text-blue-200'
                        : 'bg-slate-100 text-slate-500 dark:bg-white/[0.06] dark:text-slate-400'
                    }`}>
                      <span className="text-xs font-semibold">{option.label.slice(0, 1).toUpperCase()}</span>
                    </span>
                    <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                      <span className="truncate text-sm font-semibold">{option.label || placeholder}</span>
                      {option.description && <span className="truncate text-xs text-slate-500 dark:text-slate-400">{option.description}</span>}
                    </span>
                    {isSelected && <Check size={17} className="shrink-0 text-blue-600 dark:text-blue-300" />}
                  </button>
                )
              })}
            </div>
          ) : (
            <p role="status" className="px-3 py-8 text-center text-sm text-slate-500 dark:text-slate-400">
              Nenhuma opção encontrada.
            </p>
          )}
        </div>
      )}
    </div>
  )
}

const CORES_KPI = {
  azul: { chip: 'bg-blue-50 text-blue-600 dark:bg-blue-400/10 dark:text-blue-300', brilho: 'bg-blue-500/10 dark:bg-blue-400/15' },
  verde: { chip: 'bg-emerald-50 text-emerald-600 dark:bg-emerald-400/10 dark:text-emerald-300', brilho: 'bg-emerald-500/10 dark:bg-emerald-400/15' },
  ciano: { chip: 'bg-cyan-50 text-cyan-600 dark:bg-cyan-400/10 dark:text-cyan-300', brilho: 'bg-cyan-500/10 dark:bg-cyan-400/15' },
  violeta: { chip: 'bg-violet-50 text-violet-600 dark:bg-violet-400/10 dark:text-violet-300', brilho: 'bg-violet-500/10 dark:bg-violet-400/15' },
  ambar: { chip: 'bg-amber-50 text-amber-600 dark:bg-amber-400/10 dark:text-amber-300', brilho: 'bg-amber-500/10 dark:bg-amber-400/15' },
  vermelho: { chip: 'bg-rose-50 text-rose-600 dark:bg-rose-400/10 dark:text-rose-300', brilho: 'bg-rose-500/10 dark:bg-rose-400/15' },
}

export function Kpi({ titulo, valor, sub, destaque, icone: Icone, cor = 'azul', index = 0 }) {
  const c = CORES_KPI[cor] || CORES_KPI.azul
  return (
    <div className="glass glass-hover anim-fade-up relative overflow-hidden p-5" style={{ animationDelay: `${index * 60}ms` }}>
      <div className={`pointer-events-none absolute -right-10 -top-10 h-32 w-32 rounded-full blur-2xl ${c.brilho}`} />
      <div className="relative flex items-start justify-between gap-2">
        <p className="text-xs font-medium uppercase tracking-wider text-slate-500">{titulo}</p>
        {Icone && (
          <span className={`shrink-0 rounded-lg p-1.5 ${c.chip}`}>
            <Icone size={15} />
          </span>
        )}
      </div>
      <p className={`relative mt-2 font-display text-3xl font-bold tracking-tight ${destaque ? 'text-rose-600 dark:text-rose-400' : 'text-slate-900 dark:text-white'}`}>
        {valor}
      </p>
      {sub && <p className="relative mt-1 text-xs text-slate-500">{sub}</p>}
      <div className={`absolute inset-x-0 bottom-0 h-0.5 opacity-70 ${c.brilho}`} />
    </div>
  )
}

export function Skeleton({ className = '' }) {
  return <div className={`skeleton rounded-lg ${className}`} />
}

export function Vazio({ icone: Icone, titulo, sub, acao }) {
  return (
    <div className="glass anim-fade-up flex flex-col items-center justify-center gap-2 px-6 py-14 text-center">
      {Icone && (
        <div className="mb-1 rounded-2xl border border-slate-200 bg-slate-50 p-3 text-slate-400 dark:border-white/10 dark:bg-white/[0.03]">
          <Icone size={28} strokeWidth={1.5} />
        </div>
      )}
      <p className="font-display font-semibold text-slate-700 dark:text-slate-300">{titulo}</p>
      {sub && <p className="max-w-sm text-sm text-slate-500">{sub}</p>}
      {acao}
    </div>
  )
}

export function Modal({ aberto, titulo, aoFechar, children }) {
  useEffect(() => {
    const esc = (e) => e.key === 'Escape' && aoFechar()
    if (aberto) window.addEventListener('keydown', esc)
    return () => window.removeEventListener('keydown', esc)
  }, [aberto, aoFechar])

  if (!aberto) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-slate-900/40 backdrop-blur-sm dark:bg-black/70" onClick={aoFechar} />
      <div className="glass anim-fade-up relative w-full max-w-lg bg-white/95 p-6 shadow-2xl dark:bg-[#0b101d]/95">
        <div className="mb-4 flex items-center justify-between">
          <h3 className="font-display text-lg font-semibold text-slate-900 dark:text-white">{titulo}</h3>
          <button onClick={aoFechar} className="rounded-lg p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-white/5 dark:hover:text-white">
            ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  )
}

/* ---------- toasts (uso: const toast = useToast(); toast.ok('...'); toast.erro('...')) ---------- */

const ToastCtx = createContext(() => {})

export function ToastProvider({ children }) {
  const [lista, setLista] = useState([])
  const idRef = useRef(0)

  const push = useCallback((tipo, msg) => {
    const id = ++idRef.current
    setLista((l) => [...l, { id, tipo, msg }])
    setTimeout(() => setLista((l) => l.filter((t) => t.id !== id)), 4200)
  }, [])

  const api = {
    ok: (m) => push('ok', m),
    erro: (m) => push('erro', m),
    info: (m) => push('info', m),
  }

  const icone = { ok: CheckCircle2, erro: AlertTriangle, info: Info }
  const cor = {
    ok: 'text-emerald-600 dark:text-emerald-400 border-emerald-500/25 dark:border-emerald-400/20',
    erro: 'text-rose-600 dark:text-rose-400 border-rose-500/25 dark:border-rose-400/20',
    info: 'text-cyan-600 dark:text-cyan-400 border-cyan-500/25 dark:border-cyan-400/20',
  }

  return (
    <ToastCtx.Provider value={api}>
      {children}
      <div className="pointer-events-none fixed bottom-5 right-5 z-[60] flex w-80 flex-col gap-2">
        {lista.map((t) => {
          const Ic = icone[t.tipo]
          return (
            <div key={t.id} className={`anim-toast glass pointer-events-auto flex items-start gap-2.5 p-3.5 shadow-xl ${cor[t.tipo]}`}>
              <Ic size={17} className="mt-0.5 shrink-0" />
              <p className="text-sm text-slate-700 dark:text-slate-200">{t.msg}</p>
            </div>
          )
        })}
      </div>
    </ToastCtx.Provider>
  )
}

export const useToast = () => useContext(ToastCtx)
