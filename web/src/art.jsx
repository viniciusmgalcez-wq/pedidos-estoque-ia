import { useState } from 'react'

// Arte por produto: render 3D de estúdio para o catálogo principal, com fallback
// procedural determinístico (gradiente + formas por SKU) para novos SKUs cadastrados.

const SKUS_COM_IMAGEM = new Set([
  'MOT-0450',
  'ENG-1208',
  'ROL-6204',
  'COR-A45',
  'CHA-1020',
  'PAR-1618',
  'VAL-0312',
  'SEN-PR18',
  'CMP-0300',
  'TIN-EPOX',
  'HID-UN10',
  'FIL-AR20',
])

function imagemProdutoUrl(sku) {
  const codigo = (sku || '').trim().toUpperCase()
  return SKUS_COM_IMAGEM.has(codigo) ? `/assets/produtos/${codigo}.webp` : null
}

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

export function ProductArt({ sku, nome, imagemUrl, fit = 'contain', className = '' }) {
  const [falhou, setFalhou] = useState(false)
  const foto = !falhou ? (imagemUrl || imagemProdutoUrl(sku)) : null

  if (foto) {
    const modo = fit === 'cover' ? 'object-cover' : 'object-contain'
    return (
      <img
        src={foto}
        alt={nome || sku || 'Produto'}
        loading="lazy"
        decoding="async"
        onError={() => setFalhou(true)}
        className={`bg-gradient-to-b from-[#e4ebf3] to-[#f4f7fb] ${modo} object-center dark:from-slate-800 dark:to-slate-900 ${className}`}
      />
    )
  }

  const h = hash(sku || nome || 'x')
  const [c1, c2] = PALETAS[h % PALETAS.length]
  const ang = 30 + (h % 5) * 25
  const fx = 20 + (h % 60)
  const fy = 15 + ((h >>> 3) % 70)
  // Shifts precisam ser SEM sinal: `h` pode passar de 2^31 e `>>` tornaria
  // fy/r negativos (r negativo em <circle> gera warning de parse no SVG).
  const r = 30 + ((h >>> 6) % 40)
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
      <rect x={0} y={95 + ((h >>> 9) % 12)} width="120" height="2" fill={c2} opacity="0.5" transform={`rotate(${ang / 6} 60 60)`} />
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
    <svg viewBox="0 0 64 64" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="logo-bg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#09265c" />
          <stop offset="100%" stopColor="#0879cf" />
        </linearGradient>
        <linearGradient id="logo-accent" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="#27d5ed" />
          <stop offset="100%" stopColor="#8beaff" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="62" height="62" rx="15" fill="url(#logo-bg)" />
      <path d="M7 29h9M5 36h11" fill="none" stroke="url(#logo-accent)" strokeWidth="3" strokeLinecap="round" />
      <path d="M34 10h5v9h-5zM42 6h5v13h-5zM50 3h5v16h-5z" fill="url(#logo-accent)" />
      <path d="M17 19h4l4.7 24h24L55 26H23" fill="none" stroke="#fff" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M26 30h25M27 36h22" fill="none" stroke="#fff" strokeWidth="2.5" strokeLinecap="round" />
      <circle cx="29" cy="51" r="3.2" fill="#fff" />
      <circle cx="46" cy="51" r="3.2" fill="#fff" />
    </svg>
  )
}

/* ---------- fundos decorativos vetoriais para banners ---------- */

export function OndasFundo({ className = '' }) {
  return (
    <svg viewBox="0 0 480 240" preserveAspectRatio="xMaxYMax slice" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="onda-a" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#38bdf8" stopOpacity="0" />
          <stop offset="100%" stopColor="#0284c7" stopOpacity="0.45" />
        </linearGradient>
        <linearGradient id="onda-b" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="#22d3ee" stopOpacity="0" />
          <stop offset="100%" stopColor="#06b6d4" stopOpacity="0.5" />
        </linearGradient>
      </defs>
      <path d="M120 240 C 190 150 260 200 330 140 S 440 60 480 90 L 480 240 Z" fill="url(#onda-a)" />
      <path d="M40 240 C 130 180 210 230 300 175 S 430 120 480 150 L 480 240 Z" fill="url(#onda-b)" opacity="0.8" />
      <path d="M0 210 C 110 160 230 215 340 170 S 445 130 480 150" fill="none" stroke="#67e8f9" strokeOpacity="0.45" strokeWidth="2.5" strokeLinecap="round" />
      <path d="M60 240 C 150 195 260 235 360 195 S 450 165 480 180" fill="none" stroke="#0ea5e9" strokeOpacity="0.3" strokeWidth="2" strokeLinecap="round" />
    </svg>
  )
}

export function GraficoFundo({ className = '' }) {
  const barras = [46, 82, 64, 110, 92, 140, 120]
  const pontos = [[260, 160], [380, 120], [440, 95]]
  return (
    <svg viewBox="0 0 480 240" preserveAspectRatio="xMaxYMid slice" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="grafico-barra" x1="0" y1="1" x2="0" y2="0">
          <stop offset="0%" stopColor="#0ea5e9" stopOpacity="0.12" />
          <stop offset="100%" stopColor="#22d3ee" stopOpacity="0.7" />
        </linearGradient>
      </defs>
      {[60, 110, 160, 210].map((y) => (
        <line key={y} x1="0" y1={y} x2="480" y2={y} stroke="#ffffff" strokeOpacity="0.08" strokeWidth="1" />
      ))}
      {barras.map((h, i) => (
        <rect key={i} x={210 + i * 36} y={240 - h} width="22" height={h} rx="4" fill="url(#grafico-barra)" />
      ))}
      <path d="M200 190 L 260 160 L 320 170 L 380 120 L 440 95 L 480 80" fill="none" stroke="#67e8f9" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
      {pontos.map(([x, y]) => (
        <circle key={x} cx={x} cy={y} r="4" fill="#a5f3fc" />
      ))}
    </svg>
  )
}

export function CircuitoFundo({ className = '' }) {
  const trilhas = [
    'M60 40 H200 V96 H330',
    'M30 120 H150 V180 H300 V232',
    'M110 232 V190 H260 V130 H420',
    'M200 8 V60 H360 V16',
    'M420 60 V150 H360 V210 H460',
  ]
  const nosFim = [[330, 96], [300, 232], [420, 130], [360, 16], [460, 210]]
  const nosInicio = [[60, 40], [30, 120], [110, 232], [200, 8], [420, 60]]
  return (
    <svg viewBox="0 0 480 240" preserveAspectRatio="xMidYMid slice" className={className} aria-hidden="true">
      <g fill="none" stroke="#38bdf8" strokeOpacity="0.4" strokeWidth="1.6" strokeLinecap="round">
        {trilhas.map((d) => <path key={d} d={d} />)}
      </g>
      <g fill="#22d3ee" fillOpacity="0.7">
        {nosFim.map(([x, y]) => <circle key={`${x}-${y}`} cx={x} cy={y} r="4" />)}
      </g>
      <g fill="#67e8f9" fillOpacity="0.45">
        {nosInicio.map(([x, y]) => <circle key={`${x}-${y}`} cx={x} cy={y} r="3" />)}
      </g>
    </svg>
  )
}

export function PainelLoginFundo({ className = '' }) {
  // Estanteria industrial com armazenamento cheio: 4 níveis, cada um lotado.
  const niveis = [
    { y: 200, caixas: [[64, 60], [134, 44], [188, 78], [276, 52], [338, 44]] },
    { y: 300, caixas: [[52, 78], [140, 56], [206, 64], [280, 82], [372, 38]] },
    { y: 400, caixas: [[64, 50], [124, 72], [206, 46], [262, 78], [350, 60]] },
    { y: 500, caixas: [[52, 66], [128, 48], [186, 84], [280, 60], [350, 58]] },
  ]
  const tons = ['url(#login-caixa-a)', 'url(#login-caixa-b)', 'url(#login-caixa-c)']
  return (
    <svg viewBox="0 0 420 640" preserveAspectRatio="xMidYMax slice" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="login-caixa-a" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#67e8f9" stopOpacity="0.85" />
          <stop offset="100%" stopColor="#0ea5e9" stopOpacity="0.5" />
        </linearGradient>
        <linearGradient id="login-caixa-b" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.5" />
          <stop offset="100%" stopColor="#bae6fd" stopOpacity="0.25" />
        </linearGradient>
        <linearGradient id="login-caixa-c" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#93c5fd" stopOpacity="0.55" />
          <stop offset="100%" stopColor="#3b82f6" stopOpacity="0.35" />
        </linearGradient>
      </defs>

      {/* estrutura da estanteria */}
      <rect x="30" y="120" width="360" height="10" rx="5" fill="#ffffff" opacity="0.24" />
      <rect x="30" y="120" width="10" height="440" rx="5" fill="#ffffff" opacity="0.22" />
      <rect x="380" y="120" width="10" height="440" rx="5" fill="#ffffff" opacity="0.22" />
      <rect x="20" y="560" width="380" height="8" rx="4" fill="#ffffff" opacity="0.2" />

      {/* níveis lotados de caixas */}
      {niveis.map((n) => (
        <g key={n.y}>
          {n.caixas.map(([x, w], i) => {
            const h = Math.round(w * 0.8)
            return (
              <g key={i}>
                <rect x={x} y={n.y - h} width={w} height={h} rx="7" fill={tons[i % 3]} opacity="0.85" />
                {w >= 60 && (
                  <rect x={x + w / 2 - 2.5} y={n.y - h + 4} width="5" height={h - 8} rx="2" fill="#ffffff" opacity="0.28" />
                )}
              </g>
            )
          })}
          <rect x="36" y={n.y} width="348" height="8" rx="4" fill="#ffffff" opacity="0.26" />
        </g>
      ))}

      {/* detalhes de movimento */}
      <circle cx="66" cy="84" r="6" fill="#67e8f9" fillOpacity="0.55" />
      <path d="M84 84 H 200" stroke="#67e8f9" strokeOpacity="0.35" strokeWidth="2" strokeLinecap="round" strokeDasharray="2 9" />
      <circle cx="330" cy="66" r="26" fill="none" stroke="#67e8f9" strokeOpacity="0.35" strokeWidth="2" />
    </svg>
  )
}
