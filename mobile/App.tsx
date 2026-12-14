import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  ActivityIndicator,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
  useWindowDimensions,
} from 'react-native'
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context'
import { Ionicons } from '@expo/vector-icons'
import { StatusBar } from 'expo-status-bar'
import { Notice, colors } from './src/components/ui'
import { ApiError, apiRequest, type ApiClient } from './src/lib/api'
import {
  clearBranchId,
  clearToken,
  readBranchId,
  readToken,
  saveBranchId,
  saveToken,
} from './src/lib/session'
import { CustomersScreen } from './src/screens/CustomersScreen'
import { HomeScreen } from './src/screens/HomeScreen'
import { InventoryScreen } from './src/screens/InventoryScreen'
import { LoginScreen } from './src/screens/LoginScreen'
import { OrdersScreen } from './src/screens/OrdersScreen'
import type { Filial, Usuario } from './src/types'

type TabKey = 'home' | 'stock' | 'orders' | 'clients'
type Session = { token: string; user: Usuario }

const TABS: Array<{ id: TabKey; label: string; icon: keyof typeof Ionicons.glyphMap }> = [
  { id: 'home', label: 'Início', icon: 'home-outline' },
  { id: 'stock', label: 'Estoque', icon: 'cube-outline' },
  { id: 'orders', label: 'Pedidos', icon: 'receipt-outline' },
  { id: 'clients', label: 'Clientes', icon: 'people-outline' },
]

export default function App() {
  return (
    <SafeAreaProvider>
      <AppRoot />
    </SafeAreaProvider>
  )
}

function AppRoot() {
  const { width } = useWindowDimensions()
  const isDesktop = width >= 900
  const [session, setSession] = useState<Session | null>(null)
  const [booting, setBooting] = useState(true)
  const [bootError, setBootError] = useState('')
  const [branches, setBranches] = useState<Filial[]>([])
  const [branchId, setBranchId] = useState<number | null>(null)
  const [branchPickerOpen, setBranchPickerOpen] = useState(false)
  const [activeTab, setActiveTab] = useState<TabKey>('home')
  const [toast, setToast] = useState<{ text: string; tone: 'success' | 'error' } | null>(null)

  const showMessage = useCallback((text: string, tone: 'success' | 'error') => {
    setToast({ text, tone })
    setTimeout(() => setToast(null), 3500)
  }, [])

  const logout = useCallback(async () => {
    await Promise.all([clearToken(), clearBranchId()])
    setSession(null)
    setBranches([])
    setBranchId(null)
    setActiveTab('home')
  }, [])

  useEffect(() => {
    let active = true
    async function restore() {
      try {
        const token = await readToken()
        if (!token) return
        const user = await apiRequest<Usuario>('/auth/me', { token })
        if (active) setSession({ token, user })
      } catch (caught) {
        if (caught instanceof ApiError && caught.status === 401) {
          await clearToken()
        } else if (active) {
          setBootError(caught instanceof Error ? caught.message : 'Não foi possível validar a sessão.')
        }
      } finally {
        if (active) setBooting(false)
      }
    }
    void restore()
    return () => { active = false }
  }, [])

  const mobileApi: ApiClient = useCallback(async <T,>(
    path: string,
    options: { method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'; body?: unknown } = {},
  ): Promise<T> => {
    if (!session) throw new ApiError('Sua sessão expirou. Entre novamente.', 401)
    try {
      return await apiRequest<T>(path, {
        ...options,
        token: session.token,
        filialId: branchId,
      })
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) await logout()
      throw caught
    }
  }, [branchId, logout, session])

  useEffect(() => {
    if (!session) return
    const activeSession = session
    let active = true
    async function loadBranches() {
      try {
        const [list, savedBranch] = await Promise.all([
          apiRequest<Filial[]>('/filiais?ativas=true', { token: activeSession.token }),
          readBranchId(),
        ])
        if (!active) return
        setBranches(list)
        const preferred = list.find((branch) => branch.id === savedBranch)
          || list.find((branch) => branch.id === activeSession.user.filial_id)
          || list.find((branch) => branch.eh_matriz)
          || list[0]
        if (preferred) {
          setBranchId(preferred.id)
          await saveBranchId(preferred.id)
        }
      } catch (caught) {
        if (active) showMessage(caught instanceof Error ? caught.message : 'Não foi possível listar unidades.', 'error')
      }
    }
    void loadBranches()
    return () => { active = false }
  }, [session, showMessage])

  const onAuthenticated = useCallback(async (token: string, user: Usuario) => {
    await saveToken(token)
    setSession({ token, user })
  }, [])

  const branch = useMemo(
    () => branches.find((item) => item.id === branchId)
      || branches.find((item) => item.id === session?.user.filial_id)
      || branches.find((item) => item.eh_matriz),
    [branchId, branches, session?.user.filial_id],
  )

  async function selectBranch(selected: Filial) {
    setBranchId(selected.id)
    setBranchPickerOpen(false)
    await saveBranchId(selected.id)
    showMessage(`Unidade alterada para ${selected.nome}.`, 'success')
  }

  async function reloadApp() {
    setBooting(true)
    try {
      const token = await readToken()
      if (token) setSession({ token, user: await apiRequest<Usuario>('/auth/me', { token }) })
    } catch (caught) {
      setBootError(caught instanceof Error ? caught.message : 'Falha ao validar a sessão.')
    } finally {
      setBooting(false)
    }
  }

  if (booting) return <LoadingScreen label="Preparando seu ambiente…" />

  if (bootError && !session) {
    return (
      <SafeAreaView style={styles.centered}>
        <View style={styles.bootError}>
          <Ionicons name="cloud-offline-outline" size={28} color={colors.red} />
          <Text style={styles.bootTitle}>Não foi possível validar a sessão</Text>
          <Notice text={bootError} tone="error" />
          <Pressable onPress={() => { setBootError(''); void reloadApp() }} style={styles.retryButton}>
            <Text style={styles.retryText}>Tentar novamente</Text>
          </Pressable>
          <Pressable onPress={() => { void logout(); setBootError('') }}>
            <Text style={styles.logoutLink}>Voltar ao login</Text>
          </Pressable>
        </View>
      </SafeAreaView>
    )
  }

  if (!session) return <LoginScreen onAuthenticated={onAuthenticated} />

  const visibleTabs = TABS.filter((tab) =>
    tab.id !== 'orders' || session.user.perfil === 'admin' || session.user.perfil === 'vendedor',
  )

  return (
    <SafeAreaView edges={['top', 'left', 'right', 'bottom']} style={styles.safeArea}>
      <StatusBar style="dark" />
      <View style={[styles.appFrame, isDesktop && styles.desktopAppFrame, !isDesktop && width >= 640 && styles.tabletAppFrame]}>
        {isDesktop ? (
          <View style={styles.sidebar}>
            <View style={styles.sidebarBrand}>
              <View style={styles.brandMark}>
                <Ionicons name="cart" size={19} color={colors.white} />
              </View>
              <View>
                <Text style={styles.brandText}>Pedidos &amp; Estoque</Text>
                <Text style={styles.brandCaption}>GESTÃO OPERACIONAL</Text>
              </View>
            </View>
            <Text style={styles.sidebarSection}>MENU PRINCIPAL</Text>
            <View style={styles.desktopNav}>
              {visibleTabs.map((tab) => {
                const selected = activeTab === tab.id
                return (
                  <Pressable
                    key={tab.id}
                    accessibilityRole="tab"
                    accessibilityState={{ selected }}
                    onPress={() => setActiveTab(tab.id)}
                    style={[styles.desktopNavItem, selected && styles.desktopNavItemSelected]}
                  >
                    <Ionicons name={tab.icon} size={19} color={selected ? colors.blue : colors.muted} />
                    <Text style={[styles.desktopNavLabel, selected && styles.desktopNavLabelSelected]}>{tab.label}</Text>
                    {selected ? <View style={styles.desktopNavIndicator} /> : null}
                  </Pressable>
                )
              })}
            </View>
            <View style={styles.sidebarFooter}>
              <View style={styles.userAvatar}>
                <Text style={styles.userAvatarText}>{session.user.nome.slice(0, 1).toUpperCase()}</Text>
              </View>
              <View style={styles.userCopy}>
                <Text numberOfLines={1} style={styles.userName}>{session.user.nome}</Text>
                <Text style={styles.userRole}>{session.user.perfil}</Text>
              </View>
            </View>
          </View>
        ) : null}
        <View style={styles.mainPane}>
          <View style={[styles.topBar, isDesktop && styles.topBarDesktop]}>
            {!isDesktop ? (
              <View style={styles.brand}>
                <View style={styles.brandMark}>
                  <Ionicons name="cart" size={19} color={colors.white} />
                </View>
                <View>
                  <Text style={styles.brandText}>Pedidos &amp; Estoque</Text>
                  <Text style={styles.brandCaption}>OPERAÇÃO MOBILE</Text>
                </View>
              </View>
            ) : (
              <View style={styles.desktopGreeting}>
                <Text style={styles.desktopGreetingTitle}>Central de operações</Text>
                <Text style={styles.desktopGreetingSubtitle}>Acompanhe sua unidade em tempo real</Text>
              </View>
            )}
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Selecionar unidade"
            onPress={() => setBranchPickerOpen(true)}
            style={({ pressed }) => [styles.branchButton, pressed && styles.pressed]}
          >
            <View style={styles.branchCode}>
              <Text style={styles.branchCodeText}>{branch?.codigo || '...'}</Text>
            </View>
            <View style={styles.branchCopy}>
              <Text style={styles.branchCaption}>UNIDADE ATIVA</Text>
              <Text numberOfLines={1} style={styles.branchName}>{branch?.nome || 'Carregando…'}</Text>
            </View>
            <Ionicons name="chevron-down" size={15} color={colors.muted} />
          </Pressable>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Sair"
            onPress={() => void logout()}
            style={({ pressed }) => [styles.logoutButton, pressed && styles.pressed]}
          >
            <Ionicons name="log-out-outline" size={18} color={colors.muted} />
          </Pressable>
        </View>

        <View style={[styles.screen, isDesktop && styles.screenDesktop]}>
          {activeTab === 'home' ? (
            <HomeScreen
              api={mobileApi}
              user={session.user}
              branchName={branch ? `${branch.codigo} · ${branch.nome}` : 'Unidade'}
              onNavigate={setActiveTab}
            />
          ) : activeTab === 'stock' ? (
            <InventoryScreen api={mobileApi} user={session.user} onMessage={showMessage} />
          ) : activeTab === 'orders' ? (
            <OrdersScreen api={mobileApi} onMessage={showMessage} />
          ) : (
            <CustomersScreen api={mobileApi} user={session.user} onMessage={showMessage} />
          )}
        </View>

        {!isDesktop ? (
          <View style={styles.bottomBar}>
            {visibleTabs.map((tab) => {
              const selected = activeTab === tab.id
              return (
                <Pressable
                  key={tab.id}
                  accessibilityRole="tab"
                  accessibilityState={{ selected }}
                  onPress={() => setActiveTab(tab.id)}
                  style={styles.tab}
                >
                  <View style={[styles.tabIconWrap, selected && styles.tabIconWrapSelected]}>
                    <Ionicons name={tab.icon} size={19} color={selected ? colors.blue : '#8290a5'} />
                  </View>
                  <Text style={[styles.tabLabel, selected && styles.tabLabelSelected]}>{tab.label}</Text>
                </Pressable>
              )
            })}
          </View>
        ) : null}
        </View>

        {toast ? (
          <View pointerEvents="none" style={[styles.toast, isDesktop && styles.toastDesktop]}>
            <Ionicons
              name={toast.tone === 'success' ? 'checkmark-circle' : 'alert-circle'}
              size={18}
              color={toast.tone === 'success' ? colors.green : colors.red}
            />
            <Text style={styles.toastText}>{toast.text}</Text>
          </View>
        ) : null}
      </View>

      <Modal
        animationType="fade"
        onRequestClose={() => setBranchPickerOpen(false)}
        transparent
        visible={branchPickerOpen}
      >
        <Pressable
          style={[styles.branchBackdrop, isDesktop && styles.branchBackdropDesktop]}
          onPress={() => setBranchPickerOpen(false)}
        >
          <Pressable
            style={[styles.branchSheet, isDesktop && styles.branchSheetDesktop]}
            onPress={() => undefined}
          >
            <View style={styles.sheetHeading}>
              <View>
                <Text style={styles.sheetEyebrow}>CONTEXTO OPERACIONAL</Text>
                <Text style={styles.sheetTitle}>Escolha a unidade</Text>
              </View>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Fechar"
                onPress={() => setBranchPickerOpen(false)}
                style={styles.closeButton}
              >
                <Ionicons name="close" size={20} color={colors.text} />
              </Pressable>
            </View>
            <Text style={styles.sheetDescription}>
              Estoque e indicadores serão carregados para a unidade selecionada.
            </Text>
            <ScrollView style={styles.branchList} showsVerticalScrollIndicator={false}>
              {branches.map((item) => {
                const selected = item.id === branch?.id
                return (
                  <Pressable
                    key={item.id}
                    accessibilityRole="radio"
                    accessibilityState={{ checked: selected }}
                    onPress={() => void selectBranch(item)}
                    style={[styles.branchOption, selected && styles.branchOptionSelected]}
                  >
                    <View style={[styles.branchIcon, selected && styles.branchIconSelected]}>
                      <Ionicons name="business-outline" size={18} color={selected ? colors.blue : colors.muted} />
                    </View>
                    <View style={styles.branchOptionCopy}>
                      <View style={styles.branchOptionTitle}>
                        <Text style={styles.optionCode}>{item.codigo}</Text>
                        <Text numberOfLines={1} style={styles.optionName}>{item.nome}</Text>
                      </View>
                      <Text style={styles.optionType}>{item.eh_matriz ? 'Unidade matriz' : 'Filial'}</Text>
                    </View>
                    {selected ? <Ionicons name="checkmark-circle" size={20} color={colors.blue} /> : null}
                  </Pressable>
                )
              })}
              {branches.length === 0 ? <Notice text="Nenhuma unidade ativa foi encontrada." tone="error" /> : null}
            </ScrollView>
          </Pressable>
        </Pressable>
      </Modal>
    </SafeAreaView>
  )
}

function LoadingScreen({ label }: { label: string }) {
  return (
    <SafeAreaView style={styles.centered}>
      <ActivityIndicator color={colors.blue} size="large" />
      <Text style={styles.loadingLabel}>{label}</Text>
    </SafeAreaView>
  )
}

const styles = StyleSheet.create({
  safeArea: { backgroundColor: colors.canvas, flex: 1 },
  appFrame: { alignSelf: 'center', backgroundColor: colors.canvas, flex: 1, maxWidth: 620, width: '100%' },
  tabletAppFrame: { maxWidth: '100%' },
  desktopAppFrame: { flexDirection: 'row', maxWidth: 1600 },
  mainPane: { flex: 1, minWidth: 0 },
  sidebar: { backgroundColor: colors.white, borderRightColor: colors.border, borderRightWidth: 1, paddingHorizontal: 20, paddingTop: 24, width: 248 },
  sidebarBrand: { alignItems: 'center', flexDirection: 'row', gap: 10, marginBottom: 42, paddingHorizontal: 4 },
  sidebarSection: { color: '#91a0b4', fontSize: 9, fontWeight: '800', letterSpacing: 1.1, marginBottom: 10, paddingHorizontal: 10 },
  desktopNav: { gap: 5 },
  desktopNavItem: { alignItems: 'center', borderRadius: 12, flexDirection: 'row', gap: 12, minHeight: 46, paddingHorizontal: 11 },
  desktopNavItemSelected: { backgroundColor: '#edf4ff' },
  desktopNavLabel: { color: colors.muted, flex: 1, fontSize: 13, fontWeight: '700' },
  desktopNavLabelSelected: { color: colors.blue },
  desktopNavIndicator: { backgroundColor: colors.blue, borderRadius: 4, height: 7, width: 7 },
  sidebarFooter: { alignItems: 'center', borderTopColor: colors.border, borderTopWidth: 1, flexDirection: 'row', gap: 10, marginTop: 'auto', paddingHorizontal: 4, paddingTop: 18 },
  userAvatar: { alignItems: 'center', backgroundColor: '#eaf2ff', borderRadius: 20, height: 38, justifyContent: 'center', width: 38 },
  userAvatarText: { color: colors.blue, fontSize: 15, fontWeight: '800' },
  userCopy: { flex: 1, minWidth: 0 },
  userName: { color: colors.text, fontSize: 12, fontWeight: '800' },
  userRole: { color: colors.muted, fontSize: 10, marginTop: 2, textTransform: 'capitalize' },
  topBar: { alignItems: 'center', flexDirection: 'row', gap: 8, paddingHorizontal: 16, paddingVertical: 11 },
  topBarDesktop: { borderBottomColor: colors.border, borderBottomWidth: 1, gap: 14, minHeight: 76, paddingHorizontal: 28, paddingVertical: 12 },
  desktopGreeting: { flex: 1 },
  desktopGreetingTitle: { color: colors.text, fontSize: 15, fontWeight: '800' },
  desktopGreetingSubtitle: { color: colors.muted, fontSize: 11, marginTop: 3 },
  brand: { alignItems: 'center', flexDirection: 'row', gap: 8, marginRight: 'auto', minWidth: 0 },
  brandMark: { alignItems: 'center', backgroundColor: colors.navy, borderRadius: 12, height: 38, justifyContent: 'center', width: 38 },
  brandText: { color: colors.navy, fontSize: 12, fontWeight: '900', letterSpacing: -0.25 },
  brandCaption: { color: '#8190a5', fontSize: 8, fontWeight: '800', letterSpacing: 0.9, marginTop: 2 },
  branchButton: { alignItems: 'center', backgroundColor: colors.white, borderColor: colors.border, borderRadius: 13, borderWidth: 1, flexDirection: 'row', gap: 7, maxWidth: 190, minHeight: 44, paddingHorizontal: 8 },
  branchCode: { alignItems: 'center', backgroundColor: '#eaf2ff', borderRadius: 8, justifyContent: 'center', minHeight: 27, minWidth: 37, paddingHorizontal: 5 },
  branchCodeText: { color: colors.blue, fontFamily: 'monospace', fontSize: 9, fontWeight: '900' },
  branchCopy: { flex: 1, minWidth: 0 },
  branchCaption: { color: colors.muted, fontSize: 8, fontWeight: '800', letterSpacing: 0.5 },
  branchName: { color: colors.text, fontSize: 11, fontWeight: '800', marginTop: 2 },
  logoutButton: { alignItems: 'center', backgroundColor: colors.white, borderColor: colors.border, borderRadius: 13, borderWidth: 1, height: 42, justifyContent: 'center', width: 42 },
  pressed: { opacity: 0.78 },
  screen: { flex: 1, paddingHorizontal: 17, paddingTop: 10 },
  screenDesktop: { alignSelf: 'center', maxWidth: 1240, paddingHorizontal: 30, paddingTop: 24, width: '100%' },
  bottomBar: { alignItems: 'center', backgroundColor: colors.white, borderColor: colors.border, borderTopWidth: 1, flexDirection: 'row', justifyContent: 'space-around', paddingHorizontal: 8, paddingTop: 8 },
  tab: { alignItems: 'center', flex: 1, gap: 2, minHeight: 51 },
  tabIconWrap: { alignItems: 'center', borderRadius: 10, height: 28, justifyContent: 'center', width: 48 },
  tabIconWrapSelected: { backgroundColor: '#eaf2ff' },
  tabLabel: { color: '#8290a5', fontSize: 9, fontWeight: '700' },
  tabLabelSelected: { color: colors.blue },
  toast: { alignItems: 'center', alignSelf: 'center', backgroundColor: colors.white, borderColor: colors.border, borderRadius: 14, borderWidth: 1, bottom: 85, flexDirection: 'row', gap: 8, maxWidth: '90%', paddingHorizontal: 14, paddingVertical: 11, position: 'absolute', shadowColor: '#0f172a', shadowOpacity: 0.12, shadowRadius: 16, elevation: 5 },
  toastDesktop: { bottom: 24 },
  toastText: { color: colors.text, flexShrink: 1, fontSize: 12, fontWeight: '700' },
  branchBackdrop: { backgroundColor: 'rgba(10,20,40,0.48)', flex: 1, justifyContent: 'flex-end' },
  branchBackdropDesktop: { justifyContent: 'center', padding: 24 },
  branchSheet: { backgroundColor: colors.canvas, borderTopLeftRadius: 26, borderTopRightRadius: 26, gap: 12, maxHeight: '75%', paddingBottom: 26, paddingHorizontal: 18, paddingTop: 20 },
  branchSheetDesktop: { alignSelf: 'center', borderRadius: 24, maxWidth: 560, width: '100%' },
  sheetHeading: { alignItems: 'center', flexDirection: 'row', justifyContent: 'space-between' },
  sheetEyebrow: { color: colors.blue, fontSize: 9, fontWeight: '800', letterSpacing: 1.1 },
  sheetTitle: { color: colors.text, fontSize: 21, fontWeight: '800', marginTop: 3 },
  closeButton: { alignItems: 'center', backgroundColor: '#e9eef5', borderRadius: 20, height: 36, justifyContent: 'center', width: 36 },
  sheetDescription: { color: colors.muted, fontSize: 12, lineHeight: 18, marginBottom: 2 },
  branchList: { flexGrow: 0 },
  branchOption: { alignItems: 'center', backgroundColor: colors.white, borderColor: colors.border, borderRadius: 15, borderWidth: 1, flexDirection: 'row', gap: 11, marginBottom: 8, padding: 11 },
  branchOptionSelected: { backgroundColor: '#f1f7ff', borderColor: '#a8cdfb' },
  branchIcon: { alignItems: 'center', backgroundColor: '#f1f5f9', borderRadius: 11, height: 40, justifyContent: 'center', width: 40 },
  branchIconSelected: { backgroundColor: '#e3efff' },
  branchOptionCopy: { flex: 1, gap: 4, minWidth: 0 },
  branchOptionTitle: { alignItems: 'center', flexDirection: 'row', gap: 8 },
  optionCode: { color: colors.blue, fontFamily: 'monospace', fontSize: 10, fontWeight: '900' },
  optionName: { color: colors.text, flex: 1, fontSize: 13, fontWeight: '800' },
  optionType: { color: colors.muted, fontSize: 10 },
  centered: { alignItems: 'center', backgroundColor: colors.canvas, flex: 1, gap: 14, justifyContent: 'center', padding: 24 },
  loadingLabel: { color: colors.muted, fontSize: 13 },
  bootError: { alignItems: 'center', backgroundColor: colors.white, borderColor: colors.border, borderRadius: 22, borderWidth: 1, gap: 13, maxWidth: 420, padding: 24, width: '100%' },
  bootTitle: { color: colors.text, fontSize: 17, fontWeight: '800', textAlign: 'center' },
  retryButton: { alignItems: 'center', backgroundColor: colors.blue, borderRadius: 12, minHeight: 44, justifyContent: 'center', paddingHorizontal: 16, width: '100%' },
  retryText: { color: colors.white, fontSize: 13, fontWeight: '800' },
  logoutLink: { color: colors.muted, fontSize: 12, fontWeight: '700', padding: 8 },
})
