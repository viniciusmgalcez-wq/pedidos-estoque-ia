import type { PropsWithChildren, ReactNode } from 'react'
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native'

export const colors = {
  navy: '#12366f',
  blue: '#2477d4',
  cyan: '#0891b2',
  text: '#17243a',
  muted: '#64748b',
  canvas: '#f3f6fb',
  border: '#e1e8f2',
  white: '#ffffff',
  green: '#0f9f6e',
  amber: '#b7790a',
  red: '#d6455d',
}

export function Panel({ children, style }: PropsWithChildren<{ style?: object }>) {
  return <View style={[styles.panel, style]}>{children}</View>
}

export function ScreenTitle({
  eyebrow,
  title,
  subtitle,
  action,
}: {
  eyebrow?: string
  title: string
  subtitle?: string
  action?: ReactNode
}) {
  return (
    <View style={styles.titleRow}>
      <View style={styles.titleText}>
        {eyebrow ? <Text style={styles.eyebrow}>{eyebrow}</Text> : null}
        <Text style={styles.title}>{title}</Text>
        {subtitle ? <Text style={styles.subtitle}>{subtitle}</Text> : null}
      </View>
      {action}
    </View>
  )
}

export function ActionButton({
  label,
  onPress,
  loading = false,
  disabled = false,
  secondary = false,
  compact = false,
}: {
  label: string
  onPress: () => void
  loading?: boolean
  disabled?: boolean
  secondary?: boolean
  compact?: boolean
}) {
  return (
    <Pressable
      accessibilityRole="button"
      disabled={disabled || loading}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        compact && styles.buttonCompact,
        secondary && styles.buttonSecondary,
        pressed && styles.buttonPressed,
        (disabled || loading) && styles.buttonDisabled,
      ]}
    >
      {loading ? (
        <ActivityIndicator color={secondary ? colors.navy : colors.white} size="small" />
      ) : (
        <Text style={[styles.buttonLabel, secondary && styles.buttonSecondaryLabel]}>
          {label}
        </Text>
      )}
    </Pressable>
  )
}

export function Notice({
  text,
  tone = 'muted',
}: {
  text: string
  tone?: 'muted' | 'error' | 'success'
}) {
  return (
    <View
      accessibilityRole={tone === 'error' ? 'alert' : undefined}
      style={[
        styles.notice,
        tone === 'error' && styles.noticeError,
        tone === 'success' && styles.noticeSuccess,
      ]}
    >
      <Text
        style={[
          styles.noticeText,
          tone === 'error' && styles.noticeErrorText,
          tone === 'success' && styles.noticeSuccessText,
        ]}
      >
        {text}
      </Text>
    </View>
  )
}

export const uiStyles = StyleSheet.create({
  panel: {
    backgroundColor: colors.white,
    borderColor: colors.border,
    borderRadius: 20,
    borderWidth: 1,
    padding: 18,
    shadowColor: '#1e293b',
    shadowOffset: { width: 0, height: 5 },
    shadowOpacity: 0.045,
    shadowRadius: 15,
    elevation: 2,
  },
  section: { gap: 12 },
  row: { alignItems: 'center', flexDirection: 'row', gap: 10 },
  text: { color: colors.text, fontSize: 15 },
  muted: { color: colors.muted, fontSize: 13 },
  title: { color: colors.text, fontSize: 24, fontWeight: '800', letterSpacing: -0.5 },
  eyebrow: {
    color: colors.blue,
    fontSize: 10,
    fontWeight: '800',
    letterSpacing: 1.2,
    marginBottom: 5,
    textTransform: 'uppercase',
  },
})

const styles = StyleSheet.create({
  panel: uiStyles.panel,
  titleRow: { alignItems: 'center', flexDirection: 'row', gap: 12, justifyContent: 'space-between' },
  titleText: { flex: 1, gap: 3 },
  eyebrow: uiStyles.eyebrow,
  title: uiStyles.title,
  subtitle: { color: colors.muted, fontSize: 13, lineHeight: 19 },
  button: {
    alignItems: 'center',
    backgroundColor: colors.blue,
    borderRadius: 13,
    justifyContent: 'center',
    minHeight: 48,
    paddingHorizontal: 18,
  },
  buttonCompact: { borderRadius: 11, minHeight: 38, paddingHorizontal: 13 },
  buttonSecondary: { backgroundColor: '#edf4ff', borderColor: '#d5e5fb', borderWidth: 1 },
  buttonPressed: { opacity: 0.82, transform: [{ scale: 0.99 }] },
  buttonDisabled: { opacity: 0.55 },
  buttonLabel: { color: colors.white, fontSize: 14, fontWeight: '700' },
  buttonSecondaryLabel: { color: colors.navy },
  notice: { backgroundColor: '#f1f5f9', borderRadius: 12, padding: 12 },
  noticeError: { backgroundColor: '#fff1f2' },
  noticeSuccess: { backgroundColor: '#ecfdf5' },
  noticeText: { color: colors.muted, fontSize: 13, lineHeight: 18 },
  noticeErrorText: { color: colors.red },
  noticeSuccessText: { color: colors.green },
})
