const KEY = 'peia_tema'

export function temaInicial() {
  return localStorage.getItem(KEY) === 'dark' ? 'dark' : 'light'
}

export function aplicarTema(tema) {
  document.documentElement.classList.toggle('dark', tema === 'dark')
  localStorage.setItem(KEY, tema)
}

export function alternarTema(atual) {
  const novo = atual === 'dark' ? 'light' : 'dark'
  aplicarTema(novo)
  return novo
}
