import { Platform } from 'react-native'
import * as SecureStore from 'expo-secure-store'

const TOKEN_KEY = 'pedidos_estoque_token'
const BRANCH_KEY = 'pedidos_estoque_filial'

function getWebStorage(): Storage | null {
  return Platform.OS === 'web' && typeof localStorage !== 'undefined'
    ? localStorage
    : null
}

export async function readToken(): Promise<string | null> {
  const storage = getWebStorage()
  return storage
    ? storage.getItem(TOKEN_KEY)
    : SecureStore.getItemAsync(TOKEN_KEY)
}

export async function saveToken(token: string): Promise<void> {
  const storage = getWebStorage()
  if (storage) storage.setItem(TOKEN_KEY, token)
  else await SecureStore.setItemAsync(TOKEN_KEY, token)
}

export async function clearToken(): Promise<void> {
  const storage = getWebStorage()
  if (storage) storage.removeItem(TOKEN_KEY)
  else await SecureStore.deleteItemAsync(TOKEN_KEY)
}

export async function readBranchId(): Promise<number | null> {
  const storage = getWebStorage()
  const raw = storage
    ? storage.getItem(BRANCH_KEY)
    : await SecureStore.getItemAsync(BRANCH_KEY)
  const value = Number(raw)
  return raw && Number.isInteger(value) && value > 0 ? value : null
}

export async function saveBranchId(branchId: number): Promise<void> {
  const storage = getWebStorage()
  if (storage) storage.setItem(BRANCH_KEY, String(branchId))
  else await SecureStore.setItemAsync(BRANCH_KEY, String(branchId))
}

export async function clearBranchId(): Promise<void> {
  const storage = getWebStorage()
  if (storage) storage.removeItem(BRANCH_KEY)
  else await SecureStore.deleteItemAsync(BRANCH_KEY)
}
