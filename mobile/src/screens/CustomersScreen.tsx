import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  ActivityIndicator,
  Modal,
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
import { ActionButton, Notice, Panel, ScreenTitle, colors } from '../components/ui'
import type { ApiClient } from '../lib/api'
import type { Cliente, Usuario } from '../types'

export function CustomersScreen({
  api,
  user,
  onMessage,
}: {
  api: ApiClient
  user: Usuario
  onMessage: (message: string, tone: 'success' | 'error') => void
}) {
  const { width } = useWindowDimensions()
  const isDesktop = width >= 900
  const useGrid = width >= 1200
  const [customers, setCustomers] = useState<Cliente[]>([])
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [modalOpen, setModalOpen] = useState(false)
  const [saving, setSaving] = useState(false)
  const [name, setName] = useState('')
  const [document, setDocument] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const canCreate = user.perfil === 'admin' || user.perfil === 'vendedor'

  const load = useCallback(async () => {
    setError('')
    try {
      setCustomers(await api<Cliente[]>('/clientes'))
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Falha ao carregar clientes.')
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
    return customers.filter((customer) =>
      `${customer.nome} ${customer.documento} ${customer.email}`.toLocaleLowerCase('pt-BR').includes(query),
    )
  }, [customers, search])

  function resetForm() {
    setName('')
    setDocument('')
    setEmail('')
    setPhone('')
    setError('')
  }

  async function createCustomer() {
    if (!name.trim() || !document.trim()) {
      setError('Nome e documento são obrigatórios.')
      return
    }
    setSaving(true)
    setError('')
    try {
      await api<Cliente>('/clientes', {
        method: 'POST',
        body: {
          nome: name.trim(),
          documento: document.trim(),
          email: email.trim(),
          telefone: phone.trim(),
        },
      })
      setModalOpen(false)
      resetForm()
      onMessage('Cliente cadastrado.', 'success')
      await load()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Não foi possível cadastrar o cliente.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); void load() }} tintColor={colors.blue} />}
        showsVerticalScrollIndicator={false}
      >
        <ScreenTitle
          eyebrow="RELACIONAMENTO"
          title="Clientes"
          subtitle={`${filtered.length} cadastros`}
          action={canCreate ? (
            <Pressable
              accessibilityRole="button"
              onPress={() => setModalOpen(true)}
              style={({ pressed }) => [styles.newButton, pressed && styles.pressed]}
            >
              <Ionicons name="add" size={19} color={colors.white} />
              <Text style={styles.newButtonText}>Novo</Text>
            </Pressable>
          ) : undefined}
        />
        <View style={styles.search}>
          <Ionicons name="search" size={17} color="#8290a5" />
          <TextInput
            accessibilityLabel="Buscar cliente"
            onChangeText={setSearch}
            placeholder="Buscar por nome, documento ou e-mail"
            placeholderTextColor="#94a3b8"
            style={styles.searchInput}
            value={search}
          />
        </View>
        {error && !modalOpen ? <Notice text={error} tone="error" /> : null}
        {loading ? (
          <ActivityIndicator color={colors.blue} style={styles.loader} />
        ) : filtered.length === 0 ? (
          <Panel><Text style={styles.empty}>{search ? 'Nenhum cliente encontrado.' : 'Nenhum cliente cadastrado.'}</Text></Panel>
        ) : (
          <View style={[styles.list, useGrid && styles.listGrid]}>
            {filtered.map((customer) => (
              <Panel key={customer.id} style={[styles.customerCard, useGrid && styles.customerCardGrid]}>
                <View style={styles.avatar}>
                  <Text style={styles.avatarText}>{customer.nome.trim().slice(0, 1).toUpperCase()}</Text>
                </View>
                <View style={styles.customerCopy}>
                  <Text numberOfLines={1} style={styles.customerName}>{customer.nome}</Text>
                  <Text style={styles.customerDocument}>{customer.documento}</Text>
                  {customer.email ? <Text numberOfLines={1} style={styles.customerContact}>{customer.email}</Text> : null}
                  {customer.telefone ? <Text style={styles.customerContact}>{customer.telefone}</Text> : null}
                </View>
                <Ionicons name="chevron-forward" size={16} color="#9aa7b9" />
              </Panel>
            ))}
          </View>
        )}
      </ScrollView>

      <Modal animationType="slide" onRequestClose={() => setModalOpen(false)} transparent visible={modalOpen}>
        <View style={[styles.modalBackdrop, isDesktop && styles.modalBackdropDesktop]}>
          <View style={[styles.sheet, isDesktop && styles.sheetDesktop]}>
            <View style={styles.sheetHeading}>
              <View>
                <Text style={styles.sheetEyebrow}>NOVO CADASTRO</Text>
                <Text style={styles.sheetTitle}>Adicionar cliente</Text>
              </View>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Fechar"
                onPress={() => { setModalOpen(false); resetForm() }}
                style={styles.closeButton}
              >
                <Ionicons name="close" size={20} color={colors.text} />
              </Pressable>
            </View>
            {error ? <Notice text={error} tone="error" /> : null}
            <Field label="Nome" value={name} onChangeText={setName} placeholder="Nome do cliente" />
            <Field label="CPF/CNPJ" value={document} onChangeText={setDocument} placeholder="Documento" />
            <Field label="E-mail (opcional)" value={email} onChangeText={setEmail} placeholder="cliente@empresa.com" keyboardType="email-address" />
            <Field label="Telefone (opcional)" value={phone} onChangeText={setPhone} placeholder="(00) 00000-0000" keyboardType="phone-pad" />
            <ActionButton label="Salvar cliente" loading={saving} onPress={() => void createCustomer()} />
          </View>
        </View>
      </Modal>
    </>
  )
}

function Field({
  label,
  value,
  onChangeText,
  placeholder,
  keyboardType = 'default',
}: {
  label: string
  value: string
  onChangeText: (value: string) => void
  placeholder: string
  keyboardType?: 'default' | 'email-address' | 'phone-pad'
}) {
  return (
    <View style={styles.field}>
      <Text style={styles.fieldLabel}>{label}</Text>
      <TextInput
        autoCapitalize={keyboardType === 'email-address' ? 'none' : 'words'}
        keyboardType={keyboardType}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor="#94a3b8"
        style={styles.input}
        value={value}
      />
    </View>
  )
}

const styles = StyleSheet.create({
  content: { gap: 14, paddingBottom: 24 },
  newButton: { alignItems: 'center', backgroundColor: colors.blue, borderRadius: 12, flexDirection: 'row', gap: 4, minHeight: 40, paddingHorizontal: 11 },
  newButtonText: { color: colors.white, fontSize: 12, fontWeight: '800' },
  pressed: { opacity: 0.8 },
  search: { alignItems: 'center', backgroundColor: colors.white, borderColor: colors.border, borderRadius: 14, borderWidth: 1, flexDirection: 'row', gap: 9, minHeight: 48, paddingHorizontal: 13 },
  searchInput: { color: colors.text, flex: 1, fontSize: 13, minHeight: 44 },
  loader: { marginTop: 44 },
  empty: { color: colors.muted, fontSize: 13, padding: 12, textAlign: 'center' },
  list: { gap: 10 },
  listGrid: { flexDirection: 'row', flexWrap: 'wrap' },
  customerCard: { alignItems: 'center', flexDirection: 'row', gap: 12, padding: 14 },
  customerCardGrid: { flexBasis: '48%', flexGrow: 1, maxWidth: 620, minWidth: 300 },
  avatar: { alignItems: 'center', backgroundColor: '#eaf2ff', borderRadius: 15, height: 44, justifyContent: 'center', width: 44 },
  avatarText: { color: colors.blue, fontSize: 17, fontWeight: '800' },
  customerCopy: { flex: 1, gap: 3 },
  customerName: { color: colors.text, fontSize: 14, fontWeight: '800' },
  customerDocument: { color: colors.muted, fontFamily: 'monospace', fontSize: 10 },
  customerContact: { color: '#8190a5', fontSize: 10 },
  modalBackdrop: { backgroundColor: 'rgba(10,20,40,0.48)', flex: 1, justifyContent: 'flex-end' },
  modalBackdropDesktop: { justifyContent: 'center', padding: 24 },
  sheet: { backgroundColor: colors.canvas, borderTopLeftRadius: 26, borderTopRightRadius: 26, gap: 13, paddingBottom: 26, paddingHorizontal: 18, paddingTop: 20 },
  sheetDesktop: { alignSelf: 'center', borderRadius: 24, maxWidth: 560, width: '100%' },
  sheetHeading: { alignItems: 'center', flexDirection: 'row', justifyContent: 'space-between', marginBottom: 3 },
  sheetEyebrow: { color: colors.blue, fontSize: 9, fontWeight: '800', letterSpacing: 1.1 },
  sheetTitle: { color: colors.text, fontSize: 21, fontWeight: '800', marginTop: 3 },
  closeButton: { alignItems: 'center', backgroundColor: '#e9eef5', borderRadius: 20, height: 36, justifyContent: 'center', width: 36 },
  field: { gap: 6 },
  fieldLabel: { color: colors.text, fontSize: 11, fontWeight: '800' },
  input: { backgroundColor: colors.white, borderColor: colors.border, borderRadius: 12, borderWidth: 1, color: colors.text, fontSize: 13, minHeight: 46, paddingHorizontal: 12 },
})
