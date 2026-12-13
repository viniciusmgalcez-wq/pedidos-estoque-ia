const TOKEN_KEY = 'peia_token'
const USER_KEY = 'peia_user'
const FILIAL_KEY = 'peia_filial_id'

export function salvarSessao(token, usuario) {
  localStorage.setItem(TOKEN_KEY, token)
  localStorage.setItem(USER_KEY, JSON.stringify(usuario))
  if (usuario?.filial_id && !localStorage.getItem(FILIAL_KEY)) {
    localStorage.setItem(FILIAL_KEY, String(usuario.filial_id))
  }
}

export function limparSessao() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
  localStorage.removeItem(FILIAL_KEY)
}

export function token() {
  return localStorage.getItem(TOKEN_KEY)
}

export function usuario() {
  const raw = localStorage.getItem(USER_KEY)
  return raw ? JSON.parse(raw) : null
}

export function filialAtivaId() {
  const raw = localStorage.getItem(FILIAL_KEY)
  return raw ? Number(raw) : null
}

export function definirFilialAtiva(id) {
  if (id == null) localStorage.removeItem(FILIAL_KEY)
  else localStorage.setItem(FILIAL_KEY, String(id))
}

export async function api(caminho, opcoes = {}) {
  const filial = filialAtivaId()
  const resp = await fetch(`/api${caminho}`, {
    ...opcoes,
    headers: {
      'Content-Type': 'application/json',
      ...(token() ? { Authorization: `Bearer ${token()}` } : {}),
      ...(filial ? { 'X-Filial-Id': String(filial) } : {}),
      ...(opcoes.headers || {}),
    },
    body: opcoes.body ? JSON.stringify(opcoes.body) : undefined,
  })
  if (resp.status === 401) {
    limparSessao()
    window.location.reload()
    throw new Error('Sessão expirada')
  }
  if (!resp.ok) {
    let detalhe = resp.statusText
    try {
      const corpo = await resp.json()
      detalhe = typeof corpo.detail === 'string' ? corpo.detail : JSON.stringify(corpo.detail)
    } catch { /* resposta sem JSON */ }
    throw new Error(detalhe)
  }
  if (resp.status === 204) return null
  const texto = await resp.text()
  if (!texto) return null
  return JSON.parse(texto)
}
