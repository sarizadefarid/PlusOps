import type { Alert, AppEvent, DashboardMetrics, Issue, Project } from '@/types'

export const metrics: DashboardMetrics = { totalEvents: 284_921, unresolvedIssues: 12, errorRate: 0.08, affectedUsers: 1_284 }
export const projects: Project[] = [
  { id: 'prj-web', name: 'web-app', platform: 'React', status: 'healthy', events24h: 142_820, errorRate: 0.04, environment: 'production', dsn: 'https://pk_live_8df21a@ingest.plusops.dev/1042', createdAt: '2025-04-12' },
  { id: 'prj-billing', name: 'billing-api', platform: 'Django', status: 'healthy', events24h: 89_231, errorRate: 0.12, environment: 'production', dsn: 'https://pk_live_4ae932@ingest.plusops.dev/1043', createdAt: '2025-03-02' },
  { id: 'prj-search', name: 'search-worker', platform: 'Python', status: 'degraded', events24h: 52_870, errorRate: 0.31, environment: 'production', dsn: 'https://pk_live_72b881@ingest.plusops.dev/1044', createdAt: '2025-06-19' },
]
export const issues: Issue[] = [
  { id: 'iss-8f2a1c', title: 'PaymentIntent confirmation failed', type: 'StripeError', level: 'error', status: 'unresolved', project: 'billing-api', environment: 'production', events: 284, users: 93, firstSeen: 'Dec 8, 09:14', lastSeen: '2 min ago', release: 'billing-api@2.18.0', stack: ['StripeError: PaymentIntent confirmation failed', '  at confirmIntent (src/payments/stripe.py:184:12)', '  at process_payment (src/payments/service.py:92:18)', '  at POST /api/v2/checkout (src/api/checkout.py:67:9)'] },
  { id: 'iss-0c6d2f', title: 'Connection pool exhausted', type: 'OperationalError', level: 'error', status: 'unresolved', project: 'billing-api', environment: 'production', events: 76, users: 31, firstSeen: 'Dec 10, 14:02', lastSeen: '8 min ago', release: 'billing-api@2.18.0', stack: ['OperationalError: connection pool exhausted', '  at acquire (src/db/pool.py:211:15)', '  at get_connection (src/db/session.py:41:7)', '  at GET /api/v2/invoices (src/api/invoices.py:120:11)'] },
  { id: 'iss-9d7b31', title: 'Elevated latency on /v2/search', type: 'TimeoutWarning', level: 'warning', status: 'unresolved', project: 'search-worker', environment: 'production', events: 1_204, users: 862, firstSeen: 'Dec 9, 11:25', lastSeen: '14 min ago', release: 'search-worker@1.42.3', stack: ['TimeoutWarning: request exceeded 2s threshold', '  at search_index (src/search/index.py:308:16)', '  at handle_query (src/workers/search.py:88:5)'] },
  { id: 'iss-117ac0', title: 'Cannot read properties of undefined', type: 'TypeError', level: 'error', status: 'resolved', project: 'web-app', environment: 'production', events: 41, users: 27, firstSeen: 'Dec 4, 16:30', lastSeen: 'Dec 10, 08:12', release: 'web-app@4.7.1', stack: ['TypeError: Cannot read properties of undefined', '  at renderInvoice (src/features/invoices/row.tsx:54:22)', '  at InvoiceTable (src/features/invoices/table.tsx:31:10)'] },
]
export const events: AppEvent[] = [
  { id: 'evt_8f2a1c', timestamp: '14:32:08', level: 'error', message: 'PaymentIntent confirmation failed', project: 'billing-api', environment: 'production', issueId: 'iss-8f2a1c' },
  { id: 'evt_9d7b31', timestamp: '14:31:42', level: 'warning', message: 'Elevated latency on /v2/search', project: 'search-worker', environment: 'production', issueId: 'iss-9d7b31' },
  { id: 'evt_4a1e08', timestamp: '14:30:16', level: 'info', message: 'Deployment completed successfully', project: 'web-app', environment: 'production' },
  { id: 'evt_0c6d2f', timestamp: '14:28:51', level: 'error', message: 'Connection pool exhausted', project: 'billing-api', environment: 'production', issueId: 'iss-0c6d2f' },
]
export const alerts: Alert[] = [
  { id: 'alrt-1', name: 'High error rate · billing-api', metric: 'Error rate > 1%', condition: 'for 5 minutes', channel: 'Slack · #on-call', enabled: true, triggered: 3 },
  { id: 'alrt-2', name: 'Search latency regression', metric: 'p95 latency > 800ms', condition: 'for 10 minutes', channel: 'Email · on-call team', enabled: true, triggered: 1 },
  { id: 'alrt-3', name: 'New critical issue', metric: 'Severity = critical', condition: 'immediately', channel: 'Slack · #engineering', enabled: false, triggered: 0 },
]
