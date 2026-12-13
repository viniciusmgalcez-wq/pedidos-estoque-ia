/**
 * Contratos REST esperados pelo frontend.
 *
 * Os endpoints abaixo já existem no backend FastAPI atual.
 * Novos serviços devem implementar estes métodos sem alterar os contratos.
 */
import type { Cliente, Pedido, Produto, Usuario } from '../types/models'

export interface ApiService {
  listarProdutos(alerta?: boolean): Promise<Produto[]>
  criarProduto(dados: Partial<Produto>): Promise<Produto>
  atualizarProduto(id: number, dados: Partial<Produto>): Promise<Produto>

  listarClientes(): Promise<Cliente[]>
  criarCliente(dados: Partial<Cliente>): Promise<Cliente>
  atualizarCliente(id: number, dados: Partial<Cliente>): Promise<Cliente>

  listarPedidos(): Promise<Pedido[]>
  criarPedido(dados: { cliente_id: number; itens: Array<{ produto_id: number; quantidade: number }> }): Promise<Pedido>
  confirmarPedido(id: number): Promise<Pedido>
  cancelarPedido(id: number): Promise<Pedido>

  usuarioAtual(token: string): Promise<Usuario>
}
