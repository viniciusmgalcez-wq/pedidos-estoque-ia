// Arte procedural por produto: gradiente + formas determinísticas a partir do id/sku.
// Sem rede, sem imagens externas — cada produto tem uma "capa" única e estável.

function hash(str) {
  let h = 2166136261
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i)
    h = Math.imul(h, 16777619)
  }
  return h >>> 0
}

const PALETAS = [
  ['#22d3ee', '#6366f1'],
  ['#818cf8', '#e879f9'],
  ['#34d399', '#22d3ee'],
  ['#f472b6', '#818cf8'],
  ['#fbbf24', '#f472b6'],
  ['#a3e635', '#22d3ee'],
]

export function ProductArt({ sku, nome, className = '' }) {
  const h = hash(sku || nome || 'x')
  const [c1, c2] = PALETAS[h % PALETAS.length]
  const ang = 30 + (h % 5) * 25
  const fx = 20 + (h % 60)
  const fy = 15 + ((h >> 3) % 70)
  const r = 30 + ((h >> 6) % 40)
  const iniciais = (nome || sku || '?')
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0])
    .join('')
    .toUpperCase()
  const gid = `g${h}`

  return (
    <svg viewBox="0 0 120 120" className={className} role="img" aria-label={nome}>
      <defs>
        <linearGradient id={gid} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor={c1} />
          <stop offset="100%" stopColor={c2} />
        </linearGradient>
      </defs>
      <rect width="120" height="120" fill={`url(#${gid})`} opacity="0.18" />
      <rect className="only-light" width="120" height="120" fill="#ffffff" opacity="0.55" />
      <rect className="only-dark" width="120" height="120" fill="#05070f" opacity="0.35" />
      <circle cx={fx} cy={fy} r={r} fill={c1} opacity="0.3" />
      <circle cx={120 - fx} cy={120 - fy} r={r * 0.7} fill={c2} opacity="0.25" />
      <rect x={0} y={95 + ((h >> 9) % 12)} width="120" height="2" fill={c2} opacity="0.5" transform={`rotate(${ang / 6} 60 60)`} />
      <text
        x="60" y="68"
        textAnchor="middle"
        fontFamily="'Space Grotesk', sans-serif"
        fontSize="30" fontWeight="700"
        fill="currentColor"
        className="text-slate-800 dark:text-slate-200"
        opacity="0.9"
        letterSpacing="1"
      >
        {iniciais}
      </text>
      <text x="60" y="86" textAnchor="middle" fontFamily="monospace" fontSize="8" fill={c2} opacity="0.9">
        {sku}
      </text>
    </svg>
  )
}

export function LogoMark({ className = 'h-8 w-8' }) {
  return (
    <svg viewBox="0 0 40 40" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="logo-g" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#22d3ee" />
          <stop offset="100%" stopColor="#818cf8" />
        </linearGradient>
      </defs>
      <rect x="2" y="2" width="36" height="36" rx="11" fill="none" stroke="url(#logo-g)" strokeWidth="2.5" />
      <path d="M12 24 L18 14 L23 20 L28 12" fill="none" stroke="url(#logo-g)" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="28" cy="12" r="2.5" fill="#e879f9" />
    </svg>
  )
}
