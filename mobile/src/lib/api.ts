export interface ApiOptions {
  token?: string | null
  filialId?: number | null
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'
  body?: unknown
}

export type ApiClient = <T>(
  path: string,
  options?: Pick<ApiOptions, 'method' | 'body'>,
) => Promise<T>

export class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

const API_BASE_URL = (
  process.env.EXPO_PUBLIC_API_URL?.trim() || 'http://localhost:8000'
).replace(/\/+$/, '')

export async function apiRequest<T>(
  path: string,
  options: ApiOptions = {},
): Promise<T> {
  const headers: Record<string, string> = {}
  if (options.body !== undefined) headers['Content-Type'] = 'application/json'
  if (options.token) headers.Authorization = `Bearer ${options.token}`
  if (options.filialId) headers['X-Filial-Id'] = String(options.filialId)

  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method: options.method || 'GET',
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    })
  } catch {
    throw new ApiError(
      `Não foi possível conectar à API em ${API_BASE_URL}. Confira EXPO_PUBLIC_API_URL e a rede.`,
      0,
    )
  }

  if (!response.ok) {
    let message = response.statusText || 'Erro na solicitação'
    try {
      const payload = await response.json()
      if (typeof payload.detail === 'string') message = payload.detail
      else if (payload.detail) message = JSON.stringify(payload.detail)
    } catch {
      // Mantém a mensagem HTTP quando a resposta não contém JSON.
    }
    throw new ApiError(message, response.status)
  }

  if (response.status === 204) return null as T
  const text = await response.text()
  return text ? (JSON.parse(text) as T) : (null as T)
}

export function formatCurrency(cents: number): string {
  return (cents / 100).toLocaleString('pt-BR', {
    style: 'currency',
    currency: 'BRL',
  })
}
