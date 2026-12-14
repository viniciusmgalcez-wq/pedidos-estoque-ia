import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  ActivityIndicator,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  useWindowDimensions,
  View,
} from 'react-native'
import { Ionicons } from '@expo/vector-icons'
import { Notice, Panel, ScreenTitle, colors } from '../components/ui'
import { formatCurrency, type ApiClient } from '../lib/api'
import type { Produto, Usuario } from '../types'

export function InventoryScreen({
  api,
  user,
  onMessage,
}: {
  api: ApiClient
  user: Usuario
  onMessage: (message: string, tone: 'success' | 'error') => void
}) {
  const { width } = useWindowDimensions()
  const isDesktop = width >= 1000
  const [products, setProducts] = useState<Produto[]>([])
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [movingId, setMovingId] = useState<number | null>(null)
  const canMoveStock = user.perfil === 'admin' || user.perfil === 'estoquista'

  const load = useCallback(async () => {
    setError('')
    try {
      setProducts(await api<Produto[]>('/produtos'))
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Falha ao carregar o estoque.')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [api])

  useEffect(() => {
    setLoading(true)
    void load()
  }, [load])

  const filtered = useMemo(() => {
    const query = search.trim().toLocaleLowerCase('pt-BR')
    return products.filter((product) =>
      `${product.nome} ${product.sku}`.toLocaleLowerCase('pt-BR').includes(query),
    )
  }, [products, search])

  async function move(product: Produto, type: 'entrada' | 'saida', quantity: number) {
    setMovingId(product.id)
    try {
      await api<Produto>(`/produtos/${product.id}/movimentar`, {
        method: 'POST',
        body: { tipo: type, quantidade: quantity },
      })
      onMessage(type === 'entrada' ? `Entrada registrada: ${product.nome}` : `Saída registrada: ${product.nome}`, 'success')
      await load()
    } catch (caught) {
      onMessage(caught instanceof Error ? caught.message : 'Falha ao movimentar estoque.', 'error')
    } finally {
      setMovingId(null)
    }
  }

  async function refresh() {
    setRefreshing(true)
    await load()
  }

  return (
    <ScrollView
      contentContainerStyle={styles.content}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={refresh} tintColor={colors.blue} />}
      showsVerticalScrollIndicator={false}
    >
      <ScreenTitle eyebrow="CATÁLOGO DA UNIDADE" title="Estoque" subtitle={`${filtered.length} produtos`} />
      <View style={styles.search}>
        <Ionicons name="search" size={17} color="#8290a5" />
        <TextInput
          accessibilityLabel="Buscar produto ou SKU"
          onChangeText={setSearch}
          placeholder="Buscar produto ou SKU"
          placeholderTextColor="#94a3b8"
          style={styles.searchInput}
          value={search}
        />
      </View>
      {error ? <Notice text={error} tone="error" /> : null}
      {loading ? (
        <ActivityIndicator color={colors.blue} style={styles.loader} />
      ) : filtered.length === 0 ? (
        <Panel><Text style={styles.empty}>{search ? 'Nenhum produto encontrado.' : 'Nenhum produto cadastrado.'}</Text></Panel>
      ) : (
        <View style={[styles.list, isDesktop && styles.listDesktop]}>
          {filtered.map((product) => (
            <Panel key={product.id} style={[styles.productCard, isDesktop && styles.productCardDesktop]}>
              <View style={styles.productHeading}>
                <View style={styles.productCopy}>
                  <Text style={styles.sku}>{product.sku}</Text>
                  <Text style={styles.productName}>{product.nome}</Text>
                  <Text style={styles.price}>{formatCurrency(product.preco_centavos)}</Text>
                </View>
                <View style={[
                  styles.stockBadge,
                  product.alerta_estoque ? styles.stockBadgeLow : styles.stockBadgeOk,
                ]}>
                  <Text style={[
                    styles.stockNumber,
                    product.alerta_estoque ? styles.stockNumberLow : styles.stockNumberOk,
                  ]}>{product.estoque_atual}</Text>
                  <Text style={styles.stockUnit}>un</Text>
                </View>
              </View>
              <View style={styles.stockMeta}>
                <Text style={styles.stockMetaText}>Mínimo: {product.estoque_minimo} un</Text>
                <Text style={[
                  styles.statusText,
                  product.alerta_estoque ? styles.statusLow : styles.statusOk,
                ]}>
                  {product.alerta_estoque ? 'Repor' : 'Adequado'}
                </Text>
              </View>
              {canMoveStock ? (
                <View style={styles.actions}>
                  <StockAction
                    label="−1"
                    title="Registrar saída de uma unidade"
                    disabled={movingId === product.id || product.estoque_atual <= 0}
                    onPress={() => void move(product, 'saida', 1)}
                  />
                  <StockAction
                    label="+10"
                    title="Registrar entrada de dez unidades"
                    disabled={movingId === product.id}
                    positive
                    onPress={() => void move(product, 'entrada', 10)}
                  />
                </View>
              ) : null}
            </Panel>
          ))}
        </View>
      )}
    </ScrollView>
  )
}

function StockAction({
  label,
  title,
  onPress,
  disabled,
  positive = false,
}: {
  label: string
  title: string
  onPress: () => void
  disabled: boolean
  positive?: boolean
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={title}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => [
        styles.action,
        positive && styles.actionPositive,
        pressed && styles.actionPressed,
        disabled && styles.actionDisabled,
      ]}
    >
      <Text style={[styles.actionText, positive && styles.actionTextPositive]}>{label}</Text>
    </Pressable>
  )
}

const styles = StyleSheet.create({
  content: { gap: 14, paddingBottom: 24 },
  search: {
    alignItems: 'center',
    backgroundColor: colors.white,
    borderColor: colors.border,
    borderRadius: 14,
    borderWidth: 1,
    flexDirection: 'row',
    gap: 9,
    minHeight: 48,
    paddingHorizontal: 13,
  },
  searchInput: { color: colors.text, flex: 1, fontSize: 14, minHeight: 44 },
  loader: { marginTop: 48 },
  empty: { color: colors.muted, fontSize: 13, padding: 12, textAlign: 'center' },
  list: { gap: 11 },
  listDesktop: { flexDirection: 'row', flexWrap: 'wrap' },
  productCard: { gap: 12, padding: 15 },
  productCardDesktop: { flexBasis: '31%', flexGrow: 1, maxWidth: 400, minWidth: 260 },
  productHeading: { alignItems: 'flex-start', flexDirection: 'row', gap: 10, justifyContent: 'space-between' },
  productCopy: { flex: 1, gap: 4 },
  sku: { color: colors.blue, fontFamily: 'monospace', fontSize: 10, fontWeight: '800', letterSpacing: 0.6 },
  productName: { color: colors.text, fontSize: 14, fontWeight: '700', lineHeight: 20 },
  price: { color: '#6250c9', fontSize: 13, fontWeight: '800', marginTop: 2 },
  stockBadge: { alignItems: 'center', borderRadius: 13, minWidth: 66, paddingHorizontal: 11, paddingVertical: 9 },
  stockBadgeLow: { backgroundColor: '#fff3e8' },
  stockBadgeOk: { backgroundColor: '#ecfdf5' },
  stockNumber: { fontSize: 20, fontWeight: '800' },
  stockNumberLow: { color: colors.amber },
  stockNumberOk: { color: colors.green },
  stockUnit: { color: colors.muted, fontSize: 10, marginTop: 1 },
  stockMeta: { alignItems: 'center', borderTopColor: '#edf1f6', borderTopWidth: 1, flexDirection: 'row', justifyContent: 'space-between', paddingTop: 10 },
  stockMetaText: { color: colors.muted, fontSize: 11 },
  statusText: { fontSize: 11, fontWeight: '800' },
  statusLow: { color: colors.red },
  statusOk: { color: colors.green },
  actions: { flexDirection: 'row', gap: 8 },
  action: { alignItems: 'center', backgroundColor: '#f1f5f9', borderRadius: 10, flex: 1, justifyContent: 'center', minHeight: 38 },
  actionPositive: { backgroundColor: '#eaf2ff' },
  actionPressed: { opacity: 0.72 },
  actionDisabled: { opacity: 0.45 },
  actionText: { color: colors.text, fontSize: 12, fontWeight: '800' },
  actionTextPositive: { color: colors.blue },
})
