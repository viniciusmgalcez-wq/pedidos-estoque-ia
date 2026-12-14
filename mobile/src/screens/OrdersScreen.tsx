import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  ActivityIndicator,
  Modal,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
} from 'react-native'
import { Ionicons } from '@expo/vector-icons'
import { ActionButton, Notice, Panel, ScreenTitle, colors } from '../components/ui'
import { formatCurrency, type ApiClient } from '../lib/api'
import type { Cliente, Pedido, Produto } from '../types'

export function OrdersScreen({
  api,
  onMessage,
}: {
  api: ApiClient
  onMessage: (message: string, tone: 'success' | 'error') => void
}) {
  const { width } = useWindowDimensions()
  const isDesktop = width >= 900
  const useGrid = width >= 1200
  const [orders, setOrders] = useState<Pedido[]>([])
  const [clients, setClients] = useState<Cliente[]>([])
  const [products, setProducts] = useState<Produto[]>([])
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [modalOpen, setModalOpen] = useState(false)
  const [loadingForm, setLoadingForm] = useState(false)
  const [saving, setSaving] = useState(false)
  const [clientId, setClientId] = useState<number | null>(null)
  const [quantities, setQuantities] = useState<Record<number, number>>({})

  const load = useCallback(async () => {
    setError('')
    try {
      setOrders(await api<Pedido[]>('/pedidos'))
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Falha ao carregar pedidos.')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [api])

  useEffect(() => {
    setLoading(true)
    void load()
  }, [load])

  const total = useMemo(() => products.reduce(
    (sum, product) => sum + product.preco_centavos * (quantities[product.id] || 0),
    0,
  ), [products, quantities])

  async function openCreateOrder() {
    setModalOpen(true)
    setLoadingForm(true)
    setError('')
    try {
      const [clientList, productList] = await Promise.all([
        api<Cliente[]>('/clientes'),
        api<Produto[]>('/produtos'),
      ])
      setClients(clientList)
      setProducts(productList.filter((product) => product.ativo && product.estoque_atual > 0))
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Não foi possível carregar os dados do pedido.')
    } finally {
      setLoadingForm(false)
    }
  }

  async function createOrder() {
    const items = Object.entries(quantities)
      .filter(([, quantity]) => quantity > 0)
      .map(([productId, quantity]) => ({ produto_id: Number(productId), quantidade: quantity }))

    if (!clientId) {
      setError('Selecione um cliente para continuar.')
      return
    }
    if (items.length === 0) {
      setError('Adicione ao menos um produto ao pedido.')
      return
    }

    setSaving(true)
    setError('')
    try {
      const order = await api<Pedido>('/pedidos', {
        method: 'POST',
        body: { cliente_id: clientId, itens: items },
      })
      setModalOpen(false)
      setClientId(null)
      setQuantities({})
      onMessage(`Pedido #${order.id} criado como rascunho.`, 'success')
      await load()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Não foi possível criar o pedido.')
    } finally {
      setSaving(false)
    }
  }

  async function confirmOrder(orderId: number) {
    try {
      await api<Pedido>(`/pedidos/${orderId}/confirmar`, { method: 'POST' })
      onMessage(`Pedido #${orderId} confirmado.`, 'success')
      await load()
    } catch (caught) {
      onMessage(caught instanceof Error ? caught.message : 'Falha ao confirmar o pedido.', 'error')
    }
  }

  function changeQuantity(productId: number, delta: number) {
    setQuantities((current) => {
      const next = Math.max(0, Math.min(99, (current[productId] || 0) + delta))
      const result = { ...current }
      if (next === 0) delete result[productId]
      else result[productId] = next
      return result
    })
  }

  return (
    <>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); void load() }} tintColor={colors.blue} />}
        showsVerticalScrollIndicator={false}
      >
        <ScreenTitle
          eyebrow="VENDAS DA UNIDADE"
          title="Pedidos"
          subtitle={`${orders.length} pedidos`}
          action={
            <Pressable
              accessibilityRole="button"
              onPress={() => void openCreateOrder()}
              style={({ pressed }) => [styles.newButton, pressed && styles.pressed]}
            >
              <Ionicons name="add" size={19} color={colors.white} />
              <Text style={styles.newButtonText}>Novo</Text>
            </Pressable>
          }
        />
        {error && !modalOpen ? <Notice text={error} tone="error" /> : null}
        {loading ? (
          <ActivityIndicator color={colors.blue} style={styles.loader} />
        ) : orders.length === 0 ? (
          <Panel style={styles.emptyPanel}>
            <Ionicons name="receipt-outline" size={28} color="#91a2ba" />
            <Text style={styles.emptyTitle}>Sem pedidos por aqui</Text>
            <Text style={styles.emptyText}>Crie um pedido para começar a acompanhar as vendas.</Text>
          </Panel>
        ) : (
          <View style={[styles.list, useGrid && styles.listGrid]}>
            {orders.map((order) => {
              const client = clients.find((item) => item.id === order.cliente_id)
              return (
                <Panel key={order.id} style={[styles.orderCard, useGrid && styles.orderCardGrid]}>
                  <View style={styles.orderTop}>
                    <View style={styles.orderTitle}>
                      <Text style={styles.orderNumber}>PEDIDO #{String(order.id).padStart(3, '0')}</Text>
                      <Text numberOfLines={1} style={styles.clientName}>{client?.nome || `Cliente ${order.cliente_id}`}</Text>
                    </View>
                    <StatusPill status={order.status} />
                  </View>
                  <View style={styles.orderBottom}>
                    <Text style={styles.orderMeta}>
                      {order.itens.length} {order.itens.length === 1 ? 'item' : 'itens'} · {new Date(order.created_at).toLocaleDateString('pt-BR')}
                    </Text>
                    <Text style={styles.orderTotal}>{formatCurrency(order.total_centavos)}</Text>
                  </View>
                  {order.status === 'rascunho' ? (
                    <ActionButton
                      compact
                      label="Confirmar pedido"
                      onPress={() => void confirmOrder(order.id)}
                    />
                  ) : null}
                </Panel>
              )
            })}
          </View>
        )}
      </ScrollView>

      <Modal
        animationType="slide"
        onRequestClose={() => setModalOpen(false)}
        transparent
        visible={modalOpen}
      >
        <View style={[styles.modalBackdrop, isDesktop && styles.modalBackdropDesktop]}>
          <View style={[styles.sheet, isDesktop && styles.sheetDesktop]}>
            <View style={styles.sheetHeading}>
              <View style={styles.sheetTitleGroup}>
                <Text style={styles.sheetEyebrow}>NOVO RASCUNHO</Text>
                <Text style={styles.sheetTitle}>Montar pedido</Text>
              </View>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Fechar"
                onPress={() => setModalOpen(false)}
                style={styles.closeButton}
              >
                <Ionicons name="close" size={20} color={colors.text} />
              </Pressable>
            </View>
            {error ? <Notice text={error} tone="error" /> : null}
            {loadingForm ? (
              <ActivityIndicator color={colors.blue} style={styles.formLoader} />
            ) : (
              <>
                <Text style={styles.fieldLabel}>Cliente</Text>
                <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.clientScroller}>
                  <View style={styles.clientOptions}>
                    {clients.map((client) => (
                      <Pressable
                        key={client.id}
                        onPress={() => setClientId(client.id)}
                        style={[
                          styles.clientChip,
                          clientId === client.id && styles.clientChipSelected,
                        ]}
                      >
                        <Text
                          numberOfLines={1}
                          style={[
                            styles.clientChipText,
                            clientId === client.id && styles.clientChipTextSelected,
                          ]}
                        >
                          {client.nome}
                        </Text>
                      </Pressable>
                    ))}
                  </View>
                </ScrollView>
                <Text style={styles.fieldLabel}>Produtos disponíveis</Text>
                <ScrollView style={styles.productPicker} showsVerticalScrollIndicator={false}>
                  {products.map((product) => {
                    const quantity = quantities[product.id] || 0
                    return (
                      <View key={product.id} style={styles.pickProduct}>
                        <View style={styles.pickCopy}>
                          <Text numberOfLines={1} style={styles.pickName}>{product.nome}</Text>
                          <Text style={styles.pickPrice}>{formatCurrency(product.preco_centavos)} · {product.estoque_atual} un.</Text>
                        </View>
                        <View style={styles.quantityControl}>
                          <Pressable
                            accessibilityRole="button"
                            accessibilityLabel={`Remover uma unidade de ${product.nome}`}
                            disabled={quantity === 0}
                            onPress={() => changeQuantity(product.id, -1)}
                            style={[styles.quantityButton, quantity === 0 && styles.quantityDisabled]}
                          >
                            <Ionicons name="remove" size={16} color={colors.text} />
                          </Pressable>
                          <Text style={styles.quantityValue}>{quantity}</Text>
                          <Pressable
                            accessibilityRole="button"
                            accessibilityLabel={`Adicionar uma unidade de ${product.nome}`}
                            disabled={quantity >= product.estoque_atual}
                            onPress={() => changeQuantity(product.id, 1)}
                            style={[styles.quantityButton, quantity >= product.estoque_atual && styles.quantityDisabled]}
                          >
                            <Ionicons name="add" size={16} color={colors.text} />
                          </Pressable>
                        </View>
                      </View>
                    )
                  })}
                  {products.length === 0 ? <Text style={styles.emptyText}>Não há produtos com saldo nesta unidade.</Text> : null}
                </ScrollView>
                <View style={styles.sheetFooter}>
                  <View>
                    <Text style={styles.totalLabel}>Total estimado</Text>
                    <Text style={styles.totalValue}>{formatCurrency(total)}</Text>
                  </View>
                  <ActionButton label="Criar rascunho" loading={saving} onPress={() => void createOrder()} />
                </View>
              </>
            )}
          </View>
        </View>
      </Modal>
    </>
  )
}

function StatusPill({ status }: { status: Pedido['status'] }) {
  const presentation = {
    confirmado: { label: 'Confirmado', background: '#e8f8f0', color: colors.green },
    rascunho: { label: 'Rascunho', background: '#fff5df', color: colors.amber },
    cancelado: { label: 'Cancelado', background: '#fff0f2', color: colors.red },
  }[status]

  return (
    <View style={[styles.statusPill, { backgroundColor: presentation.background }]}>
      <Text style={[styles.statusText, { color: presentation.color }]}>{presentation.label}</Text>
    </View>
  )
}

const styles = StyleSheet.create({
  content: { gap: 14, paddingBottom: 24 },
  newButton: { alignItems: 'center', backgroundColor: colors.blue, borderRadius: 12, flexDirection: 'row', gap: 4, minHeight: 40, paddingHorizontal: 11 },
  newButtonText: { color: colors.white, fontSize: 12, fontWeight: '800' },
  pressed: { opacity: 0.8 },
  loader: { marginTop: 44 },
  list: { gap: 11 },
  listGrid: { flexDirection: 'row', flexWrap: 'wrap' },
  orderCard: { gap: 12, padding: 15 },
  orderCardGrid: { flexBasis: '48%', flexGrow: 1, maxWidth: 620, minWidth: 300 },
  orderTop: { alignItems: 'flex-start', flexDirection: 'row', gap: 8, justifyContent: 'space-between' },
  orderTitle: { flex: 1, gap: 4 },
  orderNumber: { color: colors.blue, fontFamily: 'monospace', fontSize: 10, fontWeight: '800', letterSpacing: 0.6 },
  clientName: { color: colors.text, fontSize: 14, fontWeight: '700' },
  statusPill: { borderRadius: 99, paddingHorizontal: 9, paddingVertical: 5 },
  statusText: { fontSize: 10, fontWeight: '800' },
  orderBottom: { alignItems: 'center', borderTopColor: '#edf1f6', borderTopWidth: 1, flexDirection: 'row', justifyContent: 'space-between', paddingTop: 10 },
  orderMeta: { color: colors.muted, fontSize: 11 },
  orderTotal: { color: colors.text, fontSize: 14, fontWeight: '800' },
  emptyPanel: { alignItems: 'center', gap: 8, paddingVertical: 30 },
  emptyTitle: { color: colors.text, fontSize: 15, fontWeight: '800' },
  emptyText: { color: colors.muted, fontSize: 12, lineHeight: 18, textAlign: 'center' },
  modalBackdrop: { backgroundColor: 'rgba(10,20,40,0.48)', flex: 1, justifyContent: 'flex-end' },
  modalBackdropDesktop: { justifyContent: 'center', padding: 24 },
  sheet: { backgroundColor: colors.canvas, borderTopLeftRadius: 26, borderTopRightRadius: 26, gap: 13, maxHeight: '92%', paddingBottom: 24, paddingHorizontal: 18, paddingTop: 20 },
  sheetDesktop: { alignSelf: 'center', borderRadius: 24, maxHeight: '90%', maxWidth: 760, width: '100%' },
  sheetHeading: { alignItems: 'center', flexDirection: 'row', justifyContent: 'space-between' },
  sheetTitleGroup: { gap: 3 },
  sheetEyebrow: { color: colors.blue, fontSize: 9, fontWeight: '800', letterSpacing: 1.1 },
  sheetTitle: { color: colors.text, fontSize: 21, fontWeight: '800' },
  closeButton: { alignItems: 'center', backgroundColor: '#e9eef5', borderRadius: 20, height: 36, justifyContent: 'center', width: 36 },
  formLoader: { marginVertical: 35 },
  fieldLabel: { color: colors.text, fontSize: 12, fontWeight: '800', marginTop: 2 },
  clientScroller: { flexGrow: 0 },
  clientOptions: { flexDirection: 'row', gap: 7, paddingVertical: 1 },
  clientChip: { backgroundColor: colors.white, borderColor: colors.border, borderRadius: 99, borderWidth: 1, maxWidth: 180, paddingHorizontal: 12, paddingVertical: 9 },
  clientChipSelected: { backgroundColor: colors.navy, borderColor: colors.navy },
  clientChipText: { color: colors.text, fontSize: 11, fontWeight: '700' },
  clientChipTextSelected: { color: colors.white },
  productPicker: { flexGrow: 0, maxHeight: 310 },
  pickProduct: { alignItems: 'center', borderBottomColor: colors.border, borderBottomWidth: 1, flexDirection: 'row', gap: 8, minHeight: 62, paddingVertical: 8 },
  pickCopy: { flex: 1, gap: 4 },
  pickName: { color: colors.text, fontSize: 12, fontWeight: '700' },
  pickPrice: { color: colors.muted, fontSize: 10 },
  quantityControl: { alignItems: 'center', flexDirection: 'row', gap: 9 },
  quantityButton: { alignItems: 'center', backgroundColor: '#eaf2ff', borderRadius: 10, height: 32, justifyContent: 'center', width: 32 },
  quantityDisabled: { opacity: 0.42 },
  quantityValue: { color: colors.text, fontSize: 13, fontVariant: ['tabular-nums'], fontWeight: '800', minWidth: 16, textAlign: 'center' },
  sheetFooter: { alignItems: 'center', borderTopColor: colors.border, borderTopWidth: 1, flexDirection: 'row', justifyContent: 'space-between', paddingTop: 12 },
  totalLabel: { color: colors.muted, fontSize: 10 },
  totalValue: { color: colors.text, fontSize: 18, fontWeight: '800', marginTop: 2 },
})
