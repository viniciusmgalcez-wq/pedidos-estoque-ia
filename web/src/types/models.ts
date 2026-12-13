export type Perfil = 'admin' | 'vendedor' | 'estoquista'
export type StatusPedido = 'rascunho' | 'confirmado' | 'cancelado'

export interface Usuario {
  id: number
  nome: string
  email: string
  perfil: Perfil
}

export interface Produto {
  id: number
  sku: string
  nome: string
  preco_centavos: number
  estoque_atual: number
  estoque_minimo: number
  ativo: boolean
  alerta_estoque: boolean
  filial_id?: number | null
}

export interface Cliente {
  id: number
  nome: string
  documento: string
  email: string
  telefone: string
}

export interface ItemPedido {
  produto_id: number
  quantidade: number
  preco_unitario_centavos: number
}

export interface Pedido {
  id: number
  cliente_id: number
  vendedor_id: number
  filial_id?: number | null
  status: StatusPedido
  total_centavos: number
  created_at: string
  confirmed_at?: string | null
  itens: ItemPedido[]
}
