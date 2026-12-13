export const fmtMoeda = (centavos) =>
  (centavos / 100).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })

export function Badge({ cor, children }) {
  const cores = {
    verde: 'bg-green-100 text-green-800',
    amarelo: 'bg-yellow-100 text-yellow-800',
    vermelho: 'bg-red-100 text-red-800',
    cinza: 'bg-gray-100 text-gray-700',
  }
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${cores[cor] || cores.cinza}`}>
      {children}
    </span>
  )
}

export function Card({ titulo, valor, destaque }) {
  return (
    <div className="rounded-lg border bg-white p-4 shadow-sm">
      <p className="text-sm text-gray-500">{titulo}</p>
      <p className={`mt-1 text-2xl font-semibold ${destaque ? 'text-red-600' : 'text-gray-900'}`}>{valor}</p>
    </div>
  )
}
