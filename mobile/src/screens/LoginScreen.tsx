import { useState } from 'react'
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  useWindowDimensions,
  View,
} from 'react-native'
import { SafeAreaView } from 'react-native-safe-area-context'
import { Ionicons } from '@expo/vector-icons'
import { ApiError, apiRequest } from '../lib/api'
import { colors } from '../components/ui'
import type { Usuario } from '../types'

export function LoginScreen({
  onAuthenticated,
}: {
  onAuthenticated: (token: string, user: Usuario) => Promise<void>
}) {
  const { width } = useWindowDimensions()
  const isDesktop = width >= 900
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function submit() {
    if (!email.trim() || !password) {
      setError('Informe seu e-mail e sua senha.')
      return
    }

    setLoading(true)
    setError('')
    try {
      const tokenResponse = await apiRequest<{ access_token: string }>('/auth/login', {
        method: 'POST',
        body: { email: email.trim(), senha: password },
      })
      const user = await apiRequest<Usuario>('/auth/me', { token: tokenResponse.access_token })
      await onAuthenticated(tokenResponse.access_token, user)
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Não foi possível entrar.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <SafeAreaView style={styles.safeArea}>
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        style={styles.flex}
      >
        <ScrollView
          contentContainerStyle={[styles.content, isDesktop && styles.contentDesktop]}
          keyboardShouldPersistTaps="handled"
        >
          <View style={[styles.brandPanel, isDesktop && styles.brandPanelDesktop]}>
            <View style={styles.logo}>
              <Ionicons name="cart" size={27} color={colors.white} />
            </View>
            <Text style={styles.brandName}>Pedidos<Text style={styles.brandAmp}>&amp;</Text>Estoque</Text>
            <Text style={styles.brandDescription}>
              Sua operação, organizada em qualquer lugar.
            </Text>
            <View style={styles.brandLine} />
            <View style={styles.featureRow}>
              <Ionicons name="shield-checkmark-outline" size={17} color="#b9e8ff" />
              <Text style={styles.featureText}>Acesso seguro por perfil</Text>
            </View>
            <View style={styles.featureRow}>
              <Ionicons name="cube-outline" size={17} color="#b9e8ff" />
              <Text style={styles.featureText}>Estoque por unidade</Text>
            </View>
          </View>

          <View style={[styles.form, isDesktop && styles.formDesktop]}>
            <View style={styles.formHeading}>
              <Text style={styles.eyebrow}>BEM-VINDO DE VOLTA</Text>
              <Text style={styles.title}>Entre na sua conta</Text>
              <Text style={styles.subtitle}>Use seu acesso corporativo para continuar.</Text>
            </View>

            <View style={styles.field}>
              <Text style={styles.label}>E-mail</Text>
              <View style={styles.inputWrap}>
                <Ionicons name="mail-outline" size={18} color="#8290a5" />
                <TextInput
                  accessibilityLabel="E-mail"
                  autoCapitalize="none"
                  autoComplete="email"
                  autoCorrect={false}
                  keyboardType="email-address"
                  onChangeText={setEmail}
                  onSubmitEditing={submit}
                  placeholder="voce@empresa.com"
                  placeholderTextColor="#94a3b8"
                  returnKeyType="next"
                  style={styles.input}
                  value={email}
                />
              </View>
            </View>

            <View style={styles.field}>
              <Text style={styles.label}>Senha</Text>
              <View style={styles.inputWrap}>
                <Ionicons name="lock-closed-outline" size={18} color="#8290a5" />
                <TextInput
                  accessibilityLabel="Senha"
                  autoCapitalize="none"
                  autoComplete="current-password"
                  onChangeText={setPassword}
                  onSubmitEditing={submit}
                  placeholder="Sua senha"
                  placeholderTextColor="#94a3b8"
                  returnKeyType="go"
                  secureTextEntry
                  style={styles.input}
                  value={password}
                />
              </View>
            </View>

            {error ? (
              <View accessibilityRole="alert" style={styles.error}>
                <Ionicons name="alert-circle-outline" size={17} color={colors.red} />
                <Text style={styles.errorText}>{error}</Text>
              </View>
            ) : null}

            <Pressable
              accessibilityRole="button"
              disabled={loading}
              onPress={submit}
              style={({ pressed }) => [styles.submit, pressed && styles.pressed, loading && styles.disabled]}
            >
              {loading ? (
                <ActivityIndicator color={colors.white} />
              ) : (
                <>
                  <Text style={styles.submitText}>Entrar no sistema</Text>
                  <Ionicons name="arrow-forward" size={18} color={colors.white} />
                </>
              )}
            </Pressable>
            <Text style={styles.footer}>Pedidos &amp; Estoque · Plataforma operacional</Text>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  )
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  safeArea: { backgroundColor: colors.canvas, flex: 1 },
  content: { flexGrow: 1, justifyContent: 'center', padding: 20 },
  contentDesktop: { alignSelf: 'center', flexDirection: 'row', gap: 24, maxWidth: 1050, padding: 36, width: '100%' },
  brandPanel: {
    backgroundColor: colors.navy,
    borderRadius: 26,
    marginBottom: 20,
    overflow: 'hidden',
    padding: 24,
  },
  brandPanelDesktop: { flex: 1, justifyContent: 'center', marginBottom: 0, minHeight: 490, padding: 38 },
  logo: {
    alignItems: 'center',
    backgroundColor: 'rgba(255,255,255,0.12)',
    borderColor: 'rgba(255,255,255,0.2)',
    borderRadius: 15,
    borderWidth: 1,
    height: 52,
    justifyContent: 'center',
    marginBottom: 17,
    width: 52,
  },
  brandName: { color: colors.white, fontSize: 24, fontWeight: '800', letterSpacing: -0.6 },
  brandAmp: { color: '#67e8f9' },
  brandDescription: { color: '#dbeafe', fontSize: 14, lineHeight: 21, marginTop: 7, maxWidth: 290 },
  brandLine: { backgroundColor: 'rgba(255,255,255,0.14)', height: 1, marginVertical: 19 },
  featureRow: { alignItems: 'center', flexDirection: 'row', gap: 9, marginTop: 7 },
  featureText: { color: '#e0f2fe', fontSize: 12, fontWeight: '600' },
  form: {
    backgroundColor: colors.white,
    borderColor: colors.border,
    borderRadius: 26,
    borderWidth: 1,
    gap: 18,
    padding: 22,
  },
  formDesktop: { flex: 1, justifyContent: 'center', minHeight: 490, padding: 32 },
  formHeading: { gap: 5, marginBottom: 2 },
  eyebrow: { color: colors.blue, fontSize: 10, fontWeight: '800', letterSpacing: 1.2 },
  title: { color: colors.text, fontSize: 23, fontWeight: '800', letterSpacing: -0.5 },
  subtitle: { color: colors.muted, fontSize: 13, lineHeight: 19 },
  field: { gap: 7 },
  label: { color: '#34445c', fontSize: 12, fontWeight: '700' },
  inputWrap: {
    alignItems: 'center',
    backgroundColor: '#fbfdff',
    borderColor: '#dbe3ee',
    borderRadius: 13,
    borderWidth: 1,
    flexDirection: 'row',
    gap: 9,
    minHeight: 49,
    paddingHorizontal: 13,
  },
  input: { color: colors.text, flex: 1, fontSize: 14, minHeight: 46 },
  error: { alignItems: 'flex-start', backgroundColor: '#fff1f2', borderRadius: 12, flexDirection: 'row', gap: 8, padding: 12 },
  errorText: { color: colors.red, flex: 1, fontSize: 12, lineHeight: 17 },
  submit: {
    alignItems: 'center',
    backgroundColor: colors.blue,
    borderRadius: 14,
    flexDirection: 'row',
    justifyContent: 'center',
    gap: 9,
    minHeight: 50,
    marginTop: 2,
  },
  submitText: { color: colors.white, fontSize: 14, fontWeight: '800' },
  pressed: { opacity: 0.84 },
  disabled: { opacity: 0.65 },
  footer: { color: '#94a3b8', fontSize: 10, textAlign: 'center' },
})
