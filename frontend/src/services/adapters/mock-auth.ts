import type { User } from '@/types'

export type Credentials = { email: string; password: string }
export type Registration = Credentials & { name: string }
export interface AuthService {
  signIn(input: Credentials): Promise<User>
  register(input: Registration): Promise<User>
  signOut(): Promise<void>
  getCurrentUser(): User | null
}

const STORAGE_KEY = 'plusops.preview.user'
const previewUser: User = { id: 'usr_01', name: 'Farid Sarizade', email: 'farid@example.com' }

export const mockAuthService: AuthService = {
  async signIn({ email }) { const user = { ...previewUser, email }; localStorage.setItem(STORAGE_KEY, JSON.stringify(user)); return user },
  async register({ email, name }) { const user = { ...previewUser, name, email }; localStorage.setItem(STORAGE_KEY, JSON.stringify(user)); return user },
  async signOut() { localStorage.removeItem(STORAGE_KEY) },
  getCurrentUser() {
    try { const stored = localStorage.getItem(STORAGE_KEY); return stored ? JSON.parse(stored) as User : null } catch { return null }
  },
}
