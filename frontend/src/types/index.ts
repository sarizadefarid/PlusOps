export type User = { id: string; name: string; email: string; avatarUrl?: string }
export type Workspace = { id: string; name: string; slug: string }
export type Project = { id: string; name: string; platform: string; status: 'healthy' | 'degraded' | 'critical'; events24h: number; errorRate: number; environment: string; dsn: string; createdAt: string }
export type Issue = { id: string; title: string; type: string; level: 'error' | 'warning' | 'info'; status: 'unresolved' | 'resolved' | 'ignored'; project: string; environment: string; events: number; users: number; firstSeen: string; lastSeen: string; release: string; stack: string[] }
export type AppEvent = { id: string; timestamp: string; level: 'error' | 'warning' | 'info'; message: string; project: string; environment: string; issueId?: string }
export type Alert = { id: string; name: string; metric: string; condition: string; channel: string; enabled: boolean; triggered: number }
export type DashboardMetrics = { totalEvents: number; unresolvedIssues: number; errorRate: number; affectedUsers: number }
