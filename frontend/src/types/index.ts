// Account profile, mapped to camelCase by services/api/auth.ts.
export type User = { id: number; email: string; firstName: string; lastName: string; dateJoined: string }

// ---------------------------------------------------------------------------
// Workspace-module DTOs. These mirror the Django REST Framework serializers
// field-for-field (snake_case) so the wire contract stays obvious; see
// backend/apps/<module>/api/serializers.py. UUIDs and timestamps are strings.

export type Paginated<T> = { count: number; next: string | null; previous: string | null; results: T[] }

export type WorkspaceStatus = 'active' | 'suspended' | 'archived'
export type Workspace = {
  id: string; name: string; slug: string; description: string; website: string; logo: string
  timezone: string; created_by: number; status: WorkspaceStatus
  created_at: string; updated_at: string; deleted_at: string | null
}

export type MembershipStatus = 'active' | 'removed' | 'left' | 'suspended'
export type Membership = {
  id: string; user_id: number; email: string; role_id: string; role_name: string
  status: MembershipStatus; is_owner: boolean; joined_at: string; created_at: string
  removed_at: string | null; left_at: string | null; suspended_at: string | null
}

export type Role = {
  id: string; name: string; codename: string; description: string; is_system: boolean
  permissions: string[]; created_at: string; updated_at: string
}

export type InvitationStatus = 'pending' | 'accepted' | 'expired' | 'revoked'
export type Invitation = {
  id: string; email: string; role_id: string; role_name: string; status: InvitationStatus
  delivery_status: 'pending' | 'queued' | 'sending' | 'sent' | 'failed'
  delivery_attempts: number; delivery_error: string; invited_by_id: number
  expires_at: string; created_at: string; accepted_at: string | null; revoked_at: string | null
}

export type AuditLog = {
  id: string; actor_id: number | null; actor_email: string | null; action: string
  target_type: string; target_id: string; metadata: Record<string, unknown>; created_at: string
}

export type EnvironmentName = 'development' | 'staging' | 'production'
export type Environment = {
  id: string; project: string; name: EnvironmentName; has_active_api_key: boolean
  created_at: string; updated_at: string
}

export type Project = {
  id: string; workspace: string; name: string; description: string; website_url: string
  platform: string; status: 'active' | 'archived'; created_by: number
  created_at: string; updated_at: string; deleted_at: string | null; environments: Environment[]
}
/** POST /projects/ returns each environment's ingestion key once, in plaintext. */
export type ProjectCreated = { project: Project; api_keys: { environment: EnvironmentName; key: string }[] }
export type ApiKeyCreated = { id: string; environment: string; key: string; created_at: string }

export type EventLevel = 'fatal' | 'error' | 'warning' | 'info' | 'debug'
export type EventCategory = 'technical' | 'custom'
export type AppEvent = {
  timestamp: any;
  id: string; project: string; environment: string; environment_name: EnvironmentName
  event_type: string; category: EventCategory; level: EventLevel | ''; message: string
  payload: unknown; context: unknown; occurred_at: string; received_at: string
  external_id: string | null; release: string; sdk_name: string; sdk_version: string
}
export type EventCategoryStat = { category: EventCategory; count: number }

export type IssueStatus = 'unresolved' | 'resolved' | 'ignored'
export type IssuePriority = 'low' | 'normal' | 'high' | 'critical'
export type Issue = {
  level: any;
  type: any;
  id: string; project: string; environment: string; fingerprint: string; fingerprint_version: number
  title: string; culprit: string; exception_type: string; status: IssueStatus; priority: IssuePriority
  first_seen: string; last_seen: string; occurrence_count: number; affected_user_count: number
  assigned_to: number | null; resolved_at: string | null; ignored_at: string | null
  created_at: string; updated_at: string
}
export type IssueActivity = {
  id: string; action: string; previous_value: string; new_value: string
  actor: number | null; actor_email: string | null; created_at: string
}

export type AnalyticsInterval = 'hour' | 'day' | 'week' | 'month'
export type AnalyticsOverview = {
  events: { total: number; errors: number; warnings: number; error_rate: number }
  issues: { total: number; unresolved: number; resolved: number; ignored: number; critical: number }
  scope: { project_count: number; environment_count: number }
  range: { start: string | null; end: string | null }
}
export type TimeSeriesPoint = {
  bucket: string; events: number; errors: number; warnings: number
  new_issues: number; resolved_issues: number; error_rate: number
}
export type EventBreakdown = {
  levels: { level: EventLevel | ''; count: number }[]
  categories: { category: EventCategory; count: number }[]
  types: { event_type: string; count: number }[]
}
export type IssueBreakdown = {
  statuses: { status: IssueStatus; count: number }[]
  priorities: { priority: IssuePriority; count: number }[]
  top: { id: string; project_id: string; environment_id: string; title: string; status: IssueStatus; priority: IssuePriority; occurrence_count: number; last_seen: string }[]
  recent: { id: string; project_id: string; title: string; created_at: string }[]
  recently_resolved: { id: string; project_id: string; title: string; resolved_at: string }[]
}
export type ProjectComparison = {
  project_id: string; project_name: string; events: number; errors: number; error_rate: number
  issues: number; unresolved_issues: number; critical_issues: number
}

export type AlertRuleType = 'error_rate' | 'error_count' | 'critical_issue' | 'issue_reopened' | 'issue_occurrences'
export type AlertRuleStatus = 'active' | 'paused' | 'disabled'
export type AlertSeverity = 'info' | 'warning' | 'error' | 'critical'
export type AlertRule = {
  id: string; workspace_id: string; project_id: string | null; environment_id: string | null
  name: string; description: string; rule_type: AlertRuleType; operator: 'gt' | 'gte'
  threshold: string; evaluation_window: number; minimum_sample: number; severity: AlertSeverity
  status: AlertRuleStatus; cooldown_period: number; channel_ids: string[]; created_by_id: number
  last_evaluated_at: string | null; created_at: string; updated_at: string
}
export type AlertInstance = {
  id: string; rule_id: string; rule_name: string; rule_type: AlertRuleType; severity: AlertSeverity
  status: 'firing' | 'resolved'; deduplication_key: string; triggered_at: string
  resolved_at: string | null; last_evaluated_at: string | null; trigger_value: string | null
  context: unknown; created_at: string; updated_at: string
}
export type AlertDelivery = {
  id: string; channel_id: string; channel_name: string; channel_type: 'email' | 'webhook'
  status: 'pending' | 'sent' | 'failed'; attempts: number; last_attempt_at: string | null
  delivered_at: string | null; next_attempt_at: string | null; error_message: string
  created_at: string; updated_at: string
}
export type NotificationChannel = {
  id: string; name: string; channel_type: 'email' | 'webhook'; email: string
  webhook_configured: boolean; active: boolean; created_by_id: number
  created_at: string; updated_at: string
}
