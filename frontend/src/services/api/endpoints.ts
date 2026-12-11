export const endpoints = {
  auth: { login: '/auth/token/', refresh: '/auth/token/refresh/', logout: '/auth/logout/', me: '/auth/me/' },
  dashboard: '/dashboard/', projects: '/projects/', issues: '/issues/', events: '/events/', alerts: '/alerts/',
} as const
