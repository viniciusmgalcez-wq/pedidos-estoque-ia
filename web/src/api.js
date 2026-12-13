const TOKEN_KEY = 'peia_token'
const USER_KEY = 'peia_user'

export function salvarSessao(token, usuario) {
  localStorage.setItem(TOKEN_KEY, token)
  localStorage.setItem(USER_KEY, JSON.stringify(usuario))
}

export function limparSessao() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}

export function token() {
  return localStorage.getItem(TOKEN_KEY)
}

export function usuario() {
  const raw = localStorage.getItem(USER_KEY)
  return raw ? JSON.parse(raw) : null
}

export async function api(caminho, opcoes = {}) {
  const resp = await fetch(`/api${caminho}`, {
    ...opcoes,
    headers: {
      'Content-Type': 'application/json',
      ...(token() ? { Authorization: `Bearer ${token()}` } : {}),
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
  return resp.json()
}
