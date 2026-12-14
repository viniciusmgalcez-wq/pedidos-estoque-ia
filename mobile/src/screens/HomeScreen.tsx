import { useCallback, useEffect, useState } from 'react'
import { RefreshControl, ScrollView, StyleSheet, Text, useWindowDimensions, View } from 'react-native'
import { Ionicons } from '@expo/vector-icons'
import { Notice, Panel, ScreenTitle, colors } from '../components/ui'
import { formatCurrency, type ApiClient } from '../lib/api'
import type { Resumo, Usuario } from '../types'

export function HomeScreen({
  api,
  user,
  branchName,
  onNavigate,
}: {
  api: ApiClient
  user: Usuario
  branchName: string
  onNavigate: (tab: 'stock' | 'orders' | 'clients') => void
}) {
  const { width } = useWindowDimensions()
  const isDesktop = width >= 900
  const [summary, setSummary] = useState<Resumo | null>(null)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setError('')
    try {
      setSummary(await api<Resumo>('/dashboard/resumo'))
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Falha ao carregar o painel.')
    }
  }, [api])

  useEffect(() => {
    void load()
  }, [load])

  async function refresh() {
    setRefreshing(true)
    await load()
    setRefreshing(false)
  }

  return (
    <ScrollView
      contentContainerStyle={styles.content}
      refreshControl={
        <RefreshControl refreshing={refreshing} onRefresh={refresh} tintColor={colors.blue} />
      }
      showsVerticalScrollIndicator={false}
    >
      <ScreenTitle eyebrow={`Olá, ${user.nome.split(' ')[0]}`} title="Visão geral" subtitle={branchName} />
      {error ? <Notice text={error} tone="error" /> : null}
      {summary ? (
        <>
          <View style={[styles.overview, isDesktop && styles.overviewDesktop]}>
            <Panel style={[styles.revenueCard, isDesktop && styles.revenueCardDesktop]}>
              <View style={styles.revenueIcon}>
                <Ionicons name="trending-up" size={20} color={colors.white} />
              </View>
              <Text style={styles.revenueLabel}>Faturamento confirmado</Text>
              <Text style={styles.revenueValue}>{formatCurrency(summary.faturamento_centavos)}</Text>
              <Text style={styles.revenueFootnote}>
                {summary.pedidos_confirmados} pedidos concluídos
              </Text>
            </Panel>

            <View style={[styles.metrics, isDesktop && styles.metricsDesktop]}>
              <Metric icon="receipt-outline" label="Em andamento" value={summary.pedidos_rascunho} tone="blue" desktop={isDesktop} />
              <Metric icon="cube-outline" label="Produtos" value={summary.total_produtos} tone="violet" desktop={isDesktop} />
              <Metric icon="people-outline" label="Clientes" value={summary.total_clientes} tone="cyan" desktop={isDesktop} />
              <Metric
                icon="warning-outline"
                label="Estoque baixo"
                value={summary.produtos_alerta}
                tone="amber"
                desktop={isDesktop}
              />
            </View>
          </View>

          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>Acesso rápido</Text>
            <Text style={styles.sectionHint}>O que você precisa fazer?</Text>
          </View>
          <View style={[styles.shortcuts, isDesktop && styles.shortcutsDesktop]}>
            <Shortcut
              icon="cube"
              title="Ver estoque"
              subtitle="Saldo desta unidade"
              desktop={isDesktop}
              onPress={() => onNavigate('stock')}
            />
            {user.perfil !== 'estoquista' && (
              <>
                <Shortcut
                  icon="receipt"
                  title="Pedidos"
                  subtitle="Acompanhe vendas"
                  desktop={isDesktop}
                  onPress={() => onNavigate('orders')}
                />
                <Shortcut
                  icon="people"
                  title="Clientes"
                  subtitle="Consulte cadastros"
                  desktop={isDesktop}
                  onPress={() => onNavigate('clients')}
                />
              </>
            )}
          </View>
          {summary.produtos_alerta > 0 ? (
            <Notice
              text={`${summary.produtos_alerta} produto(s) precisam de reposição nesta unidade.`}
              tone="error"
            />
          ) : null}
        </>
      ) : (
        !error && <Panel><Text style={styles.loading}>Carregando indicadores…</Text></Panel>
      )}
    </ScrollView>
  )
}

function Metric({
  icon,
  label,
  value,
  tone,
  desktop = false,
}: {
  icon: keyof typeof Ionicons.glyphMap
  label: string
  value: number
  tone: 'blue' | 'violet' | 'cyan' | 'amber'
  desktop?: boolean
}) {
  const background = {
    blue: '#eaf2ff',
    violet: '#f1edff',
    cyan: '#e6f8fb',
    amber: '#fff5df',
  }[tone]
  const foreground = {
    blue: '#2563eb',
    violet: '#7054d8',
    cyan: '#0891b2',
    amber: '#b7790a',
  }[tone]

  return (
    <Panel style={[styles.metricCard, desktop && styles.metricCardDesktop]}>
      <View style={[styles.metricIcon, { backgroundColor: background }]}>
        <Ionicons name={icon} size={17} color={foreground} />
      </View>
      <Text style={styles.metricValue}>{value}</Text>
      <Text style={styles.metricLabel}>{label}</Text>
    </Panel>
  )
}

function Shortcut({
  icon,
  title,
  subtitle,
  onPress,
  desktop = false,
}: {
  icon: keyof typeof Ionicons.glyphMap
  title: string
  subtitle: string
  onPress: () => void
  desktop?: boolean
}) {
  return (
    <Panel style={[styles.shortcut, desktop && styles.shortcutDesktop]}>
      <View style={styles.shortcutIcon}>
        <Ionicons name={`${icon}-outline` as keyof typeof Ionicons.glyphMap} size={18} color={colors.blue} />
      </View>
      <Text style={styles.shortcutTitle}>{title}</Text>
      <Text style={styles.shortcutSubtitle}>{subtitle}</Text>
      <Text accessibilityRole="link" onPress={onPress} style={styles.shortcutLink}>Abrir →</Text>
    </Panel>
  )
}

const styles = StyleSheet.create({
  content: { gap: 16, paddingBottom: 24 },
  overview: { gap: 12 },
  overviewDesktop: { alignItems: 'stretch', flexDirection: 'row', gap: 16 },
  revenueCard: {
    backgroundColor: colors.navy,
    borderColor: colors.navy,
    overflow: 'hidden',
    padding: 21,
  },
  revenueCardDesktop: { flexBasis: '38%', justifyContent: 'center', minHeight: 220 },
  revenueIcon: {
    alignItems: 'center',
    backgroundColor: 'rgba(255,255,255,0.12)',
    borderRadius: 12,
    height: 40,
    justifyContent: 'center',
    marginBottom: 16,
    width: 40,
  },
  revenueLabel: { color: '#c7dcff', fontSize: 12, fontWeight: '600' },
  revenueValue: { color: colors.white, fontSize: 28, fontWeight: '800', letterSpacing: -0.5, marginTop: 5 },
  revenueFootnote: { color: '#c7dcff', fontSize: 12, marginTop: 5 },
  metrics: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  metricsDesktop: { alignContent: 'stretch', flex: 1, gap: 12, justifyContent: 'center' },
  metricCard: { flexBasis: '47%', flexGrow: 1, minHeight: 116, padding: 14 },
  metricCardDesktop: { flexBasis: '47%', minHeight: 102 },
  metricIcon: { alignItems: 'center', borderRadius: 10, height: 33, justifyContent: 'center', width: 33 },
  metricValue: { color: colors.text, fontSize: 22, fontWeight: '800', marginTop: 9 },
  metricLabel: { color: colors.muted, fontSize: 11, marginTop: 2 },
  sectionHeader: { gap: 3, marginTop: 3 },
  sectionTitle: { color: colors.text, fontSize: 17, fontWeight: '800' },
  sectionHint: { color: colors.muted, fontSize: 12 },
  shortcuts: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  shortcutsDesktop: { gap: 14 },
  shortcut: { flexBasis: '47%', flexGrow: 1, minHeight: 135, padding: 14 },
  shortcutDesktop: { flexBasis: '30%' },
  shortcutIcon: { alignItems: 'center', backgroundColor: '#edf4ff', borderRadius: 10, height: 34, justifyContent: 'center', width: 34 },
  shortcutTitle: { color: colors.text, fontSize: 14, fontWeight: '800', marginTop: 12 },
  shortcutSubtitle: { color: colors.muted, fontSize: 11, marginTop: 3 },
  shortcutLink: { color: colors.blue, fontSize: 11, fontWeight: '800', marginTop: 10 },
  loading: { color: colors.muted, fontSize: 13, paddingVertical: 24, textAlign: 'center' },
})
