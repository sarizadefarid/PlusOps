# PlusOps

**A multi-tenant observability platform for event ingestion, error tracking, analytics, and alerting.**

[![CI](https://img.shields.io/badge/CI-GitHub_Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white)](.github/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-6.1-092E20?style=flat-square&logo=django&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-8-DC382D?style=flat-square&logo=redis&logoColor=white)
![Celery](https://img.shields.io/badge/Celery-5.7-37814A?style=flat-square&logo=celery&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.9-3178C6?style=flat-square&logo=typescript&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white)

[Introduction](#1-introduction) ·
[Architecture](#3-architecture) ·
[Workflows](#4-domain-workflows) ·
[Getting Started](#8-getting-started) ·
[API](#7-api-overview) ·
[Operations](#11-operations)

---

## Contents

1. [Introduction](#1-introduction)
2. [Capabilities](#2-capabilities)
3. [Architecture](#3-architecture)
   - 3.1 [Architectural Overview](#31-architectural-overview)
   - 3.2 [System Context](#32-system-context)
   - 3.3 [Container Architecture](#33-container-architecture)
   - 3.4 [Deployment and Network Topology](#34-deployment-and-network-topology)
   - 3.5 [Backend Component Architecture](#35-backend-component-architecture)
   - 3.6 [Request Lifecycle](#36-request-lifecycle)
   - 3.7 [Data Architecture](#37-data-architecture)
   - 3.8 [Asynchronous Processing Architecture](#38-asynchronous-processing-architecture)
   - 3.9 [Frontend Architecture](#39-frontend-architecture)
   - 3.10 [Security Architecture](#310-security-architecture)
   - 3.11 [Architectural Decisions](#311-architectural-decisions)
4. [Domain Workflows](#4-domain-workflows)
5. [Multi-Tenancy and Access Control](#5-multi-tenancy-and-access-control)
6. [Technology Stack](#6-technology-stack)
7. [API Overview](#7-api-overview)
8. [Getting Started](#8-getting-started)
9. [Configuration](#9-configuration)
10. [Quality Assurance](#10-quality-assurance)
11. [Operations](#11-operations)
12. [Repository Layout](#12-repository-layout)
13. [Contributing](#13-contributing)
14. [Further Documentation](#14-further-documentation)

---

## 1. Introduction

Modern software systems produce a constant stream of signals: exceptions, warnings, business events, and diagnostic context. On its own, this stream is noise. Teams need a way to capture it reliably, condense it into a small number of actionable problems, observe how those problems evolve over time, and be notified when something requires attention.

**PlusOps** provides that capability as a self-hosted, multi-tenant platform. Client applications submit events over an authenticated HTTP API. PlusOps validates and sanitizes each event, groups errors into **issues** using deterministic fingerprints, exposes **analytics** across projects and environments, and evaluates **alert rules** that deliver notifications by email or cryptographically signed webhooks.

Every organization operates within an isolated **workspace**. Access is governed by a permission-based role model, and administrative actions are recorded in an append-only audit log. The platform is designed to be deployed as a single, hardened Docker Compose stack.

```mermaid
flowchart LR
    A["Client applications"] -->|"Events"| P["PlusOps"]
    P -->|"Issues and analytics"| T["Engineering teams"]
    P -->|"Alerts"| N["Email and webhooks"]
    N --> T
```

---

## 2. Capabilities

| Domain | Capabilities |
| --- | --- |
| **Event ingestion** | Single and batch submission (up to 100 events per request), per-environment API keys, idempotency through client-supplied identifiers, automatic redaction of sensitive data, strict payload validation |
| **Issue tracking** | Fingerprint-based grouping of `error` and `fatal` events, resolve, reopen, ignore, and unignore transitions, priority and assignment, activity history, affected-user counts, automatic regression detection |
| **Analytics** | Workspace overview, time series, event and issue breakdowns, project and environment comparisons |
| **Alerting** | Threshold rules (error rate, error count, issue occurrences) and event-driven rules (critical issue, issue reopened), email and webhook channels, deduplicated alert instances, retried delivery with full history |
| **Workspaces and teams** | Multiple workspaces per user, email invitations, built-in and custom roles, ownership transfer, archive, suspend, and restore, append-only audit log |
| **Projects** | Projects with `development`, `staging`, and `production` environments, API key issuance, rotation, and revocation, archive and soft delete with restore |
| **Accounts** | Email registration with verification, JWT authentication with rotating refresh tokens, password change and reset |

---

## 3. Architecture

### 3.1 Architectural Overview

PlusOps follows a **layered modular monolith** architecture, complemented by an **asynchronous worker tier** for all outbound communication.

- The **API tier** is a single Django application composed of independent domain modules. Each module owns its models, business rules, and queries, and exposes them only through explicit service and selector interfaces. Modules react to each other through domain signals rather than direct coupling.
- The **worker tier** executes email and webhook delivery outside the request path. Deliveries are persisted in PostgreSQL before they are queued, so no notification depends on the availability of the message broker.
- The **data tier** consists of PostgreSQL, the authoritative system of record, and Redis, which serves as the message broker and shared cache. Both are confined to a private network.
- The **presentation tier** is a React single-page application served from the same origin as the API.

This approach provides the operational simplicity of a single deployable unit while preserving the clear boundaries required for long-term maintainability. Any module could later be extracted into a separate service without redesigning its interfaces.

The sections below describe the system at progressively finer levels of detail, following the structure of the C4 model: system context, containers, and components.

### 3.2 System Context

The system context view shows PlusOps as a single system and identifies the people and external systems that interact with it.

```mermaid
flowchart TB
    DEV(["Workspace member · Owner, Admin, Member, or Viewer"])
    APP(["Instrumented application · Any language or platform"])

    PO["PlusOps · Observability platform"]

    SMTP["SMTP provider · Transactional email"]
    HOOK["Webhook receivers · Chat, incident, and custom systems"]

    APP -->|"Submits events over HTTPS · X-API-Key"| PO
    DEV -->|"Triages issues, views analytics, configures alerts over HTTPS"| PO
    PO -->|"Sends verification, invitation, and alert emails"| SMTP
    PO -->|"Delivers HMAC-signed alerts · over HTTPS"| HOOK
    SMTP -->|"Delivers email"| DEV
```

| Actor or system | Interaction |
| --- | --- |
| **Workspace member** | Uses the web application to manage workspaces, projects, issues, and alerts. Capabilities depend on the member's role. |
| **Instrumented application** | Sends events using an environment-scoped API key. It has no access to any other part of the API. |
| **SMTP provider** | Relays account verification, password reset, invitation, and alert emails. |
| **Webhook receivers** | Receive alert payloads and verify their authenticity with a shared signing secret. |

### 3.3 Container Architecture

The container view decomposes PlusOps into its separately running processes and data stores.

```mermaid
flowchart TB
    USER(["Web browser"])
    APP(["Instrumented application"])

    subgraph PLUSOPS["PlusOps"]
        direction TB
        NGINX["Reverse proxy · Nginx 1.30 · TLS, static assets, rate limiting"]
        SPA["Web application · React 19, TypeScript · Served as static assets"]
        API["API server · Django 6.1, DRF, Gunicorn · REST API and ingestion"]
        WORKER["Background worker · Celery 5.7 · Email and webhook delivery"]
        BEAT["Scheduler · Celery Beat · Periodic evaluation and recovery"]
        DB[("Relational database · PostgreSQL 18 · System of record")]
        REDIS[("Message broker and cache · Redis 8 · Task queue, throttle state")]
    end

    SMTP["SMTP provider"]
    HOOK["Webhook receivers"]

    USER -->|"HTTPS"| NGINX
    APP -->|"HTTPS"| NGINX
    NGINX -->|"Static files"| SPA
    NGINX -->|"HTTP proxy"| API
    API -->|"SQL"| DB
    API -->|"Enqueue tasks, throttle counters"| REDIS
    BEAT -->|"Schedule periodic tasks"| REDIS
    REDIS -->|"Consume tasks"| WORKER
    WORKER -->|"SQL"| DB
    WORKER -->|"SMTP with TLS"| SMTP
    WORKER -->|"HTTPS"| HOOK
```

| Container | Technology | Responsibility |
| --- | --- | --- |
| **Reverse proxy** | Nginx | Terminates TLS, redirects HTTP to HTTPS, serves static and media files, applies per-IP rate limits, and forwards API traffic. |
| **Web application** | React, Vite | Provides the user interface. Communicates exclusively with the API over the same origin. |
| **API server** | Django, DRF, Gunicorn | Authenticates requests, enforces permissions, executes business logic, and accepts event ingestion. |
| **Background worker** | Celery | Delivers email and webhooks with retries. Holds no state of its own. |
| **Scheduler** | Celery Beat | Triggers alert evaluation, delivery recovery, and token cleanup on a fixed schedule. Exactly one instance runs. |
| **Relational database** | PostgreSQL | Stores all application data, including the durable status of every delivery. |
| **Message broker and cache** | Redis | Carries task messages and holds shared throttling state. Persists queued messages with an append-only file. |

The API server, worker, and scheduler are built from **one container image** and differ only in their start command. This guarantees that all processes run identical application code and configuration.

### 3.4 Deployment and Network Topology

The production deployment is defined in [`compose.yaml`](compose.yaml). It separates services into two networks to minimize the attack surface.

```mermaid
flowchart TB
    INTERNET(["Internet"])

    subgraph HOST["Docker host"]
        subgraph EDGE["edge network: bridge with outbound access"]
            NGINX["nginx · ports 80 and 443"]
            BACKEND["backend · Gunicorn on 8000, internal only"]
            WORKER["celery_worker"]
            BEAT["celery_beat"]
        end

        subgraph DATA["data network: internal, no internet route"]
            DB[("db · PostgreSQL 18")]
            REDIS[("redis · Redis 8")]
            BACKUP["backup · optional profile"]
        end

        V1[("postgres_data")]
        V2[("redis_data")]
        V3[("static_data and media_data")]
        V4[("celerybeat_data")]
        BKP[("Backup directory · host bind mount")]
    end

    INTERNET -->|"80 redirect, 443 TLS"| NGINX
    NGINX --> BACKEND
    BACKEND --> DB
    BACKEND --> REDIS
    WORKER --> DB
    WORKER --> REDIS
    BEAT --> REDIS
    BACKUP --> DB

    DB -.- V1
    REDIS -.- V2
    BACKEND -.- V3
    NGINX -.- V3
    BEAT -.- V4
    BACKUP -.- BKP
```

**Network policy**

- Only **Nginx** publishes ports on the host. The API server listens on an internal port that cannot be reached from outside the stack.
- **PostgreSQL** and **Redis** are attached exclusively to the internal `data` network, which has no route to the internet.
- The **worker** and **scheduler** also join the `edge` network because SMTP and webhook delivery require outbound connectivity.

**Service specification**

| Service | Health check | Memory limit | Shutdown behavior |
| --- | --- | --- | --- |
| `nginx` | `GET /nginx-health` | 256 MB | Standard |
| `backend` | `GET /health/` (database reachability) | 1 GB | 40 s grace period |
| `celery_worker` | `celery inspect ping` | 768 MB | Warm shutdown, 120 s grace period to finish running tasks |
| `celery_beat` | Schedule file updated within 10 minutes | 256 MB | 30 s grace period |
| `db` | `pg_isready` | 1 GB | 60 s grace period |
| `redis` | `redis-cli ping` | 512 MB | Standard |
| `backup` | — | 256 MB | Started only with the `backup` profile |

All images are pinned by digest for reproducible deployments. Services start only after their dependencies report healthy, restart automatically on failure, and write rotated JSON logs.

### 3.5 Backend Component Architecture

#### Layering

Within each domain module, responsibilities are divided into strict layers. Dependencies point inward: views depend on services and selectors, which depend on models.

```mermaid
flowchart TB
    VIEW["API views · Authenticate, validate, respond"]
    SER["Serializers · Request validation, safe response shaping"]
    SVC["Services · Writes, authorization, state transitions, transactions, audit records"]
    SEL["Selectors · Reads, tenant scoping, pagination, query optimization"]
    MOD["Models and migrations · Constraints, indexes, database triggers"]
    DB[("PostgreSQL")]
    SIG["Domain signals · apps.common.signals"]
    TASK["Celery tasks · Accept record identifiers only"]

    VIEW --> SER
    VIEW --> SVC
    VIEW --> SEL
    SVC --> SEL
    SVC --> MOD
    SEL --> MOD
    MOD --> DB
    SVC -.->|"publish"| SIG
    SVC -.->|"enqueue after commit"| TASK
```

| Layer | Responsibility | Constraint |
| --- | --- | --- |
| **Views** | Authentication, request validation, invocation of a service or selector, response formatting | Must not implement domain transitions or construct cross-tenant queries |
| **Serializers** | Field types, ranges, and request shape. Response serializers expose only safe fields | Tokens and webhook secrets are never response fields |
| **Services** | All writes, permission checks, state transitions, transaction boundaries, and audit records | The only layer permitted to change domain state |
| **Selectors** | All reads, tenant scoping, pagination, and query optimization | Must not write or cause side effects |
| **Models** | Local invariants enforced through database constraints | Cross-table invariants are enforced by PostgreSQL triggers |

#### Domain modules

```mermaid
flowchart LR
    subgraph CORE["Identity and tenancy"]
        ACC["accounts · Users, verification and reset tokens"]
        WS["workspaces · Workspaces, memberships, roles, permissions, invitations, audit log"]
    end

    subgraph OBS["Observability"]
        PRJ["projects · Projects, environments, API keys"]
        EVT["events · Ingestion, validation, redaction"]
        ISS["issues · Fingerprinting, grouping, lifecycle"]
        ANA["analytics · Aggregations and comparisons"]
    end

    subgraph NOTIFY["Notification"]
        ALR["alerts · Rules, channels, instances, deliveries"]
    end

    COM["common · Signals, audit, encryption, health"]

    WS --> ACC
    PRJ --> WS
    EVT --> PRJ
    EVT -->|"event_ingested"| ISS
    ISS -->|"issue_reopened · issue_priority_changed · issue_status_changed"| ALR
    ANA --> EVT
    ANA --> ISS
    ALR --> PRJ
    COM -.-> EVT
    COM -.-> ISS
    COM -.-> ALR
```

| Module | Purpose |
| --- | --- |
| `accounts` | User model with email as the identifier, registration, verification, JWT issuance, password management |
| `workspaces` | Tenancy boundary, memberships, the permission catalog, system and custom roles, invitations, audit log |
| `projects` | Projects, their three environments, and the hashed API keys used for ingestion |
| `events` | Ingestion endpoints, payload normalization, size and depth limits, sensitive-data redaction |
| `issues` | Fingerprint computation, issue creation and regression, lifecycle transitions, assignment, priority |
| `analytics` | Read-only aggregation queries for dashboards |
| `alerts` | Rule evaluation, alert instances, notification channels, and delivery with retries |
| `common` | Domain signal definitions, shared audit writer, field encryption, health endpoint |

Cross-module communication follows a single rule: **a module never modifies another module's models directly**. Events flow through signals defined in `apps.common.signals`, and receivers live in the consuming module's `handlers.py`. For example, the `events` module does not know that issues exist; it publishes `event_ingested`, and the `issues` module decides how to respond.

### 3.6 Request Lifecycle

The following sequence traces an authenticated management request through every layer of the system.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant N as Nginx
    participant G as Gunicorn and Django
    participant D as DRF pipeline
    participant V as View
    participant S as Service
    participant Q as Selector
    participant P as PostgreSQL
    participant R as Redis

    B->>N: HTTPS request with Bearer token
    N->>N: TLS termination and per-IP rate limit
    N->>G: Proxy to internal port 8000
    G->>D: Middleware chain
    D->>D: JWT authentication
    D->>R: Per-user throttle check
    D->>V: Dispatch
    V->>V: Validate request with serializer
    V->>S: Invoke service
    S->>Q: Resolve membership and permissions
    Q->>P: Tenant-scoped query
    S->>P: Write inside a transaction and record audit entry
    S-->>R: Enqueue delivery after commit, if any
    S-->>V: Domain result
    V-->>B: JSON response
```

Ingestion requests follow the same path, but authenticate with an environment API key instead of a JWT and use a dedicated ingestion throttle.

### 3.7 Data Architecture

#### Tenancy hierarchy

All observability data is organized beneath a workspace. This hierarchy is the foundation of tenant isolation.

```mermaid
flowchart TB
    W["Workspace"]
    W --> M["Memberships and roles"]
    W --> I["Invitations"]
    W --> L["Audit log"]
    W --> AR["Alert rules"]
    W --> NC["Notification channels"]
    W --> P["Projects"]
    P --> E["Environments · development, staging, production"]
    E --> K["API key · one active per environment"]
    E --> EV["Events"]
    E --> IS["Issues"]
    IS --> EV
```

#### Entity relationship model

```mermaid
erDiagram
    USER ||--o{ MEMBERSHIP : "holds"
    WORKSPACE ||--o{ MEMBERSHIP : "has"
    ROLE ||--o{ MEMBERSHIP : "assigned through"
    WORKSPACE ||--o{ ROLE : "defines custom"
    ROLE }o--o{ PERMISSION : "grants"
    WORKSPACE ||--o{ INVITATION : "issues"
    ROLE ||--o{ INVITATION : "offers"
    WORKSPACE ||--o{ AUDIT_LOG : "records"
    USER ||--o{ ACCOUNT_TOKEN : "receives"

    WORKSPACE ||--o{ PROJECT : "owns"
    PROJECT ||--o{ ENVIRONMENT : "contains"
    ENVIRONMENT ||--o{ API_KEY : "authenticated by"

    PROJECT ||--o{ EVENT : "receives"
    ENVIRONMENT ||--o{ EVENT : "receives"
    ISSUE ||--o{ EVENT : "groups"
    ENVIRONMENT ||--o{ ISSUE : "contains"
    USER ||--o{ ISSUE : "is assigned"
    ISSUE ||--o{ ISSUE_ACTIVITY : "records"
    ISSUE ||--o{ ISSUE_AFFECTED_USER : "tracks"

    WORKSPACE ||--o{ ALERT_RULE : "configures"
    WORKSPACE ||--o{ NOTIFICATION_CHANNEL : "configures"
    ALERT_RULE }o--o{ NOTIFICATION_CHANNEL : "notifies through"
    ALERT_RULE ||--o{ ALERT_INSTANCE : "fires"
    ALERT_INSTANCE ||--o{ ALERT_DELIVERY : "dispatches"
    NOTIFICATION_CHANNEL ||--o{ ALERT_DELIVERY : "carries"

    WORKSPACE {
        uuid id PK
        string name
        string slug UK
        string status "active, suspended, archived"
        datetime deleted_at
    }
    PROJECT {
        uuid id PK
        uuid workspace_id FK
        string name
        string platform
        string status "active, archived"
        datetime deleted_at
    }
    ENVIRONMENT {
        uuid id PK
        uuid project_id FK
        string name "development, staging, production"
    }
    API_KEY {
        uuid id PK
        uuid environment_id FK
        string key_hash "SHA-256 digest"
        datetime revoked_at
    }
    EVENT {
        uuid id PK
        uuid environment_id FK
        uuid issue_id FK
        string event_type
        string category "technical, custom"
        string level "fatal, error, warning, info, debug"
        json payload "redacted"
        json context "redacted"
        string external_id "idempotency key"
        datetime occurred_at
        datetime received_at
    }
    ISSUE {
        uuid id PK
        uuid environment_id FK
        string fingerprint "SHA-256 digest"
        string title
        string status "unresolved, resolved, ignored"
        string priority "low, normal, high, critical"
        datetime first_seen
        datetime last_seen
        bigint occurrence_count
        int affected_user_count
    }
    ALERT_RULE {
        uuid id PK
        uuid workspace_id FK
        string rule_type
        string operator "gt, gte"
        decimal threshold
        int evaluation_window "minutes"
        string severity "info, warning, error, critical"
        string status "active, paused, disabled"
    }
    NOTIFICATION_CHANNEL {
        uuid id PK
        uuid workspace_id FK
        string channel_type "email, webhook"
        string webhook_secret_encrypted "Fernet"
    }
```

#### Integrity guarantees

Critical invariants are enforced by the database itself, so they hold even if application code is bypassed.

| Invariant | Mechanism |
| --- | --- |
| At most one active API key per environment | Partial unique constraint |
| Each event is stored once per client identifier | Unique constraint on `(environment, external_id)` |
| One environment of each kind per project | Unique constraint on `(project, name)` |
| Resources reference a project, environment, and workspace that belong together | PostgreSQL trigger `plusops_validate_resource_scope` |
| Audit history cannot be altered | Append-only query set |
| Event type is never empty | Check constraint |

Events are indexed by project, environment, level, type, and time to support the filtering and aggregation patterns used by the issue and analytics views.

### 3.8 Asynchronous Processing Architecture

All outbound communication is performed by the worker tier using a **transactional outbox** pattern. The application never sends email or webhooks inside a request.

```mermaid
flowchart LR
    subgraph REQUEST["Request transaction"]
        S["Service"] -->|"1. Insert delivery record · status: pending"| DB[("PostgreSQL")]
    end
    S -->|"2. After commit: · enqueue record ID"| Q[("Redis queue")]
    Q --> W["Worker"]
    W -->|"3. Load record and send"| X["SMTP or webhook"]
    W -->|"4. Mark delivered, or record · attempt and next retry time"| DB
    B["Scheduler, every 60 s"] -->|"5. Find pending or due records"| DB
    B -->|"Re-enqueue"| Q
```

This design provides the following guarantees:

- **No lost messages.** Because the delivery record is committed before the task is queued, a broker outage or worker restart delays delivery but never discards it. The scheduler recovers any record left pending.
- **No phantom messages.** A task is queued only after its transaction commits, so a rolled-back request never produces a notification.
- **No secrets in the queue.** Tasks carry only record identifiers. Workers load and decrypt the data they need at execution time.
- **Bounded retries.** Each delivery has an attempt limit (five for email) and stores a bounded error summary for diagnosis.

**Scheduled tasks**

| Task | Interval | Purpose |
| --- | --- | --- |
| `evaluate_active_alert_rules` | 60 seconds | Evaluates every active threshold rule against its window |
| `dispatch_due_alert_deliveries` | 60 seconds | Re-queues alert deliveries that are pending or due for retry |
| `dispatch_pending_account_emails` | 60 seconds | Re-queues unsent verification and password reset emails |
| `dispatch_pending_invitations` | 60 seconds | Re-queues unsent invitation emails |
| `purge_expired_auth_tokens` | 6 hours | Removes expired token records and spent account tokens |

The scheduler must run as **exactly one instance** to prevent duplicate scheduling. Its state is kept on a dedicated volume.

### 3.9 Frontend Architecture

The web application is a standalone React and TypeScript project that communicates with the backend exclusively through its public REST API.

```mermaid
flowchart TB
    subgraph SHELL["Application shell"]
        PROV["Providers · Query client, authentication, active workspace, notifications"]
        ROUTER["Router · Public and protected routes, lazy-loaded pages"]
        LAYOUT["Application layout · Navigation, workspace switcher, responsive drawer"]
    end

    subgraph FEATURES["Feature modules"]
        F1["Dashboard"]
        F2["Projects"]
        F3["Issues"]
        F4["Events"]
        F5["Alerts"]
        F6["Settings"]
    end

    subgraph DATA["Data access"]
        QUERY["TanStack Query · Caching and invalidation"]
        SERVICES["API service modules · One per backend domain"]
        CLIENT["HTTP client · Token attachment, refresh, retry, timeout, error mapping"]
        TOKENS["Token store · Access token in memory, refresh token persisted"]
    end

    PROV --> ROUTER --> LAYOUT --> FEATURES
    FEATURES --> QUERY --> SERVICES --> CLIENT
    CLIENT --> TOKENS
    CLIENT -->|"Same-origin /api"| API[("PlusOps API")]
```

**Key characteristics**

- **Same-origin deployment.** The browser calls `/api` on the application's own origin. In development, Vite proxies these requests to the backend. In production, Nginx routes them. No cross-origin configuration is required.
- **Resilient session handling.** Access tokens are refreshed shortly before expiry or after an authorization failure, and the request is retried once. Refreshes are single-flight and coordinated across browser tabs with the Web Locks API, because refresh tokens rotate on every use.
- **Permission-aware interface.** The application reads the caller's effective permissions for the active workspace and shows only the actions the user is entitled to take. This is a usability measure; the backend authorizes every request independently.
- **Responsive design.** Layouts adapt to mobile viewports, which is verified by the end-to-end test suite.

| Area | Routes |
| --- | --- |
| Authentication | `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email` |
| Dashboard | `/dashboard` |
| Projects | `/projects`, `/projects/:projectId` |
| Issues | `/issues`, `/projects/:projectId/issues/:issueId` |
| Events | `/events` |
| Alerts | `/alerts` |
| Settings | `/settings/:section` (members, roles, notifications) |
| Other | `/help`, `/invitations/accept` |

### 3.10 Security Architecture

Security controls are applied at every trust boundary that a request crosses.

```mermaid
flowchart LR
    subgraph Z0["Untrusted zone"]
        C["Clients"]
    end

    subgraph Z1["Edge"]
        NG["Nginx · TLS, HSTS, HTTPS redirect · Rate limits: auth 10/min, API 20/s"]
    end

    subgraph Z2["Application"]
        AU["Authentication · JWT or hashed API key"]
        TH["Throttling · Per user, per IP, per email, ingestion"]
        AZ["Authorization · Membership and permission check"]
        VA["Validation and redaction"]
    end

    subgraph Z3["Data"]
        PG[("PostgreSQL · Private network")]
        EN["Encrypted secrets · Fernet with rotation"]
    end

    C --> NG --> AU --> TH --> AZ --> VA --> PG
    VA --> EN
```

| Concern | Control |
| --- | --- |
| **Transport** | TLS termination at Nginx, automatic HTTPS redirect, configurable HSTS |
| **Rate limiting** | Nginx per-IP limits, plus application throttles: 5 logins per minute, 3,000 requests per user per hour, 600 ingestion requests per minute |
| **Session security** | Access tokens valid for 10 minutes. Refresh tokens valid for 1 day, rotated on use, and blacklisted after rotation. All sessions are revoked when a password changes. |
| **Account privacy** | Login, verification, and password reset responses do not reveal whether an account exists |
| **Credential storage** | Passwords use Django's password hashing. API keys and email tokens are stored only as SHA-256 digests and are shown once. |
| **Secrets at rest** | Webhook secrets and pending email tokens are encrypted with Fernet. Keys can be rotated without downtime. |
| **Sensitive data** | Event payloads and context are redacted before storage. Keys such as `password`, `token`, `secret`, and `authorization`, and inline values such as bearer tokens, are replaced with `[REDACTED]`. |
| **Input limits** | 1 MiB request body, 256 KiB per JSON field, maximum nesting depth of 12, unknown fields rejected |
| **Outbound requests** | Webhook URLs must use HTTPS on port 443 without embedded credentials. Local, internal, private, and reserved addresses are rejected to prevent server-side request forgery. |
| **Message integrity** | Webhooks are signed with HMAC-SHA256 over a timestamp and the raw body, enabling receivers to detect tampering and replay |
| **Tenant isolation** | Every query is scoped to the caller's memberships, and cross-table consistency is enforced by database triggers |
| **Auditability** | Administrative actions are written to an append-only audit log |
| **Container hardening** | Non-root runtime user, read-only application code, no secrets in images, digest-pinned base images |
| **Configuration assurance** | `manage.py check --deploy` runs in CI against production settings |

### 3.11 Architectural Decisions

The following table summarizes the principal design decisions and the reasoning behind them.

| Decision | Rationale | Consequence |
| --- | --- | --- |
| **Modular monolith instead of microservices** | A single deployable unit keeps operations simple while module boundaries keep the code maintainable | Modules must respect service and selector interfaces. Extraction into services remains possible later. |
| **Service and selector layers** | Separating writes from reads centralizes authorization, transactions, and tenant scoping | Views remain thin, and business rules are testable without HTTP |
| **Signals for cross-module events** | Producers stay unaware of consumers, which avoids circular dependencies | New reactions, such as alerting, can be added without modifying the producer |
| **Database-enforced invariants** | Constraints and triggers protect data integrity regardless of the code path | Some rules are expressed in SQL migrations as well as in Python |
| **Transactional outbox for delivery** | Delivery must survive broker and worker failures and must never occur for rolled-back work | Delivery is asynchronous, with a recovery latency of up to 60 seconds |
| **Hash-only API keys** | A database leak must not expose usable credentials | Keys cannot be displayed again after creation and must be rotated if lost |
| **Short-lived JWT with rotating refresh tokens** | Limits the impact of a leaked token while allowing stateless authorization | The client must coordinate refreshes, which the frontend handles across tabs |
| **Same-origin frontend** | Removes cross-origin configuration and its associated risks | The frontend and API must be served behind the same host |
| **Private data network** | The database and broker should be unreachable from outside the stack | Administrative database access is performed through the container runtime |
| **Single container image for all backend roles** | Guarantees code and configuration parity between the API, worker, and scheduler | A single build produces every backend process |

---

## 4. Domain Workflows

### 4.1 Event Ingestion and Issue Grouping

Event ingestion is the primary entry point for data. It is designed to be strict, idempotent, and safe to retry.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client application
    participant API as Ingestion endpoint
    participant EV as Events service
    participant DB as PostgreSQL
    participant IS as Issues service
    participant AL as Alerts service

    C->>API: POST /api/v1/ingest/events/ with X-API-Key
    API->>EV: Authenticate key
    EV->>DB: Find active key by SHA-256 digest
    Note over EV,DB: The project and workspace must also be active
    API->>EV: Normalize event
    Note over EV: Allow-listed fields only, size and depth limits, redaction of sensitive values
    EV->>DB: Return existing event if external_id was seen
    EV->>DB: Begin transaction and insert event
    EV->>IS: Signal event_ingested
    alt Technical event with level error or fatal
        IS->>IS: Compute fingerprint
        IS->>DB: Create issue, or increment count and update last_seen
        opt Issue was resolved
            IS->>DB: Reopen issue and record activity
            IS-->>AL: Signal issue_reopened
        end
    end
    EV->>DB: Commit
    API-->>C: 201 Created, or 200 for a duplicate
```

**Fingerprinting.** An issue fingerprint is the SHA-256 digest of a canonical structure containing the normalized exception type, the normalized message, and the file, function, and line of the last five stack frames. Fingerprints are versioned, so the grouping algorithm can evolve without corrupting existing issues.

**Batch ingestion.** `POST /api/v1/ingest/events/batch/` accepts between 1 and 100 events. Every item is validated before any is written, and the response reports the outcome of each item individually as `accepted`, `duplicate`, or `rejected`.

**Example request**

```bash
curl -X POST https://plusops.example.com/api/v1/ingest/events/ \
  -H "X-API-Key: $PLUSOPS_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "exception",
    "category": "technical",
    "level": "error",
    "message": "Database connection timeout",
    "external_id": "evt-0001",
    "occurred_at": "2026-12-29T10:15:00Z",
    "release": "1.4.2",
    "payload": {
      "exception": {
        "type": "TimeoutError",
        "message": "Database connection timeout",
        "frames": [{ "file": "app/db.py", "function": "connect", "line": 42 }]
      }
    },
    "context": { "user": { "id": "u-123" } }
  }'
```

### 4.2 Issue Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Unresolved: First error or fatal event
    Unresolved --> Resolved: Resolve
    Unresolved --> Ignored: Ignore
    Resolved --> Unresolved: Reopen manually or on recurrence
    Ignored --> Unresolved: Unignore
```

Each transition, assignment, and priority change is recorded in the issue's activity history and published as a domain signal. The alerting module consumes these signals to evaluate event-driven rules.

### 4.3 Alert Evaluation and Delivery

PlusOps supports two families of alert rules.

| Rule type | Family | Condition |
| --- | --- | --- |
| `error_rate` | Threshold | The proportion of error events in the evaluation window exceeds the threshold |
| `error_count` | Threshold | The number of error events in the evaluation window exceeds the threshold |
| `issue_occurrences` | Threshold | An issue's occurrence count exceeds the threshold |
| `critical_issue` | Event-driven | An issue is raised to critical priority |
| `issue_reopened` | Event-driven | A resolved issue is reopened |

Threshold rules are evaluated by the scheduler every 60 seconds. Event-driven rules are evaluated immediately when the corresponding signal is received. Rules can be scoped to a workspace, a project, or a single environment.

```mermaid
flowchart TB
    SCHED["Scheduler · every 60 seconds"] --> EVAL["Evaluate threshold rule · against its window"]
    SIG["Issue signal · critical or reopened"] --> TRIGGER

    EVAL --> COND{"Condition met?"}
    COND -->|"Yes"| TRIGGER["Trigger · Lock or create the firing instance · for the deduplication key"]
    COND -->|"No"| RESOLVE["Resolve the open instance"]

    TRIGGER --> INST[("Alert instance · firing")]
    INST --> DELIV[("One delivery per channel · pending")]
    DELIV -->|"After commit"| TASK["Delivery task"]
    TASK --> TYPE{"Channel type"}
    TYPE -->|"Email"| MAIL["SMTP"]
    TYPE -->|"Webhook"| HOOK["HTTPS POST · X-PlusOps-Signature"]
    MAIL -->|"Failure"| RETRY["Record attempt and · schedule retry with backoff"]
    HOOK -->|"Failure"| RETRY
    RETRY -.->|"Scheduler re-queues"| TASK
```

Deduplication ensures that a condition which persists across many evaluations produces a single firing instance rather than a stream of repeated notifications. Every delivery attempt is recorded and can be inspected through the API.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Active
    Active --> Paused: Pause
    Paused --> Active: Activate
    Active --> Disabled: Disable
    Paused --> Disabled: Disable
```

**Verifying webhook signatures.** Every webhook request carries the header `X-PlusOps-Signature: t=<unix-seconds>,v1=<hex>`, where `v1` is `HMAC-SHA256(secret, "<t>." + raw_body)`. Receivers should verify it as follows:

```python
import hashlib
import hmac
import time

def verify_plusops_signature(secret: str, header: str, body: bytes, tolerance: int = 300) -> bool:
    parts = dict(item.split("=", 1) for item in header.split(","))
    timestamp, signature = int(parts["t"]), parts["v1"]
    if abs(time.time() - timestamp) > tolerance:
        return False  # Reject stale requests to prevent replay.
    expected = hmac.new(
        secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)
```

Webhook secrets can be rotated at any time through the API.

### 4.4 Authentication

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant W as Web application
    participant A as Accounts API
    participant K as Worker
    participant M as Mailbox

    U->>W: Register
    W->>A: POST /api/accounts/register/
    A->>A: Create inactive user and hashed verification token
    A-->>K: Enqueue verification email after commit
    K->>M: Deliver verification link
    U->>W: Open verification link
    W->>A: POST /api/accounts/verify-email/
    A-->>W: Account activated

    U->>W: Sign in
    W->>A: POST /api/accounts/login/
    A-->>W: Access token (10 minutes) and refresh token (1 day)

    loop Each API request
        W->>A: Authorization: Bearer access token
    end

    W->>A: POST /api/accounts/token/refresh/
    A->>A: Blacklist the previous refresh token
    A-->>W: New access token and rotated refresh token
```

### 4.5 Workspace Invitations

```mermaid
sequenceDiagram
    autonumber
    actor AD as Administrator
    participant API as Workspaces API
    participant K as Worker
    actor IN as Invitee

    AD->>API: Invite an email address with a role
    API->>API: Verify member.invite permission, and member.invite.admin for the Admin role
    API->>API: Create pending invitation and audit entry
    API-->>K: Enqueue invitation email after commit
    K->>IN: Deliver invitation link
    IN->>API: POST /api/v1/workspaces/invitations/accept/
    API->>API: Create membership and audit entry
```

---

## 5. Multi-Tenancy and Access Control

### 5.1 Tenant Isolation

The workspace is the unit of isolation. Isolation is enforced at three independent levels:

1. **Routing.** Every tenant resource is addressed beneath `/api/v1/workspaces/{workspace_id}/`.
2. **Application.** Selectors restrict every query to workspaces in which the caller holds an active membership. Requests for resources in other workspaces are rejected with `403` or `404` and never return data.
3. **Database.** Triggers verify that each project, environment, and workspace referenced by a record belong together.

API keys inherit the state of their tenant: a key stops authenticating as soon as its project or workspace is archived, suspended, or deleted.

### 5.2 Authorization Model

Authorization is **permission-based**. Roles are named collections of permissions drawn from a fixed catalog defined in code. Four system roles are provided, and each workspace can define additional custom roles.

```mermaid
flowchart LR
    REQ["Request"] --> T{"Authenticated?"}
    T -->|"No"| R401["401 Unauthorized"]
    T -->|"Yes"| MEM{"Active member · of the workspace?"}
    MEM -->|"No"| R404["403 or 404"]
    MEM -->|"Yes"| PERM{"Role grants the · required permission?"}
    PERM -->|"No"| R403["403 Forbidden"]
    PERM -->|"Yes"| EXEC["Execute service · and record audit entry"]
```

### 5.3 System Roles

| Permission | Owner | Admin | Member | Viewer |
| --- | :---: | :---: | :---: | :---: |
| `workspace.read` | ✓ | ✓ | ✓ | ✓ |
| `workspace.update` | ✓ | ✓ | | |
| `workspace.archive`, `workspace.suspend` | ✓ | | | |
| `project.read` | ✓ | ✓ | ✓ | ✓ |
| `project.create` | ✓ | ✓ | ✓ | |
| `issue.read` | ✓ | ✓ | ✓ | ✓ |
| `issue.manage` | ✓ | ✓ | ✓ | |
| `analytics.read` | ✓ | ✓ | ✓ | ✓ |
| `alert_rule.read` | ✓ | ✓ | ✓ | ✓ |
| `alert_rule.create`, `alert_rule.update`, `alert_rule.disable` | ✓ | ✓ | | |
| `alert_instance.read` | ✓ | ✓ | ✓ | ✓ |
| `notification_channel.manage` | ✓ | ✓ | | |
| `member.read` | ✓ | ✓ | ✓ | ✓ |
| `member.invite`, `member.remove`, `member.change_role` | ✓ | ✓ | | |
| `member.invite.admin` | ✓ | | | |
| `role.read` | ✓ | ✓ | | ✓ |
| `role.create`, `role.update`, `role.delete` | ✓ | | | |
| `audit_log.read` | ✓ | ✓ | | |

The caller's effective permissions for a workspace are available at `GET /api/v1/workspaces/{workspace_id}/access/`.

---

## 6. Technology Stack

| Layer | Technology | Purpose |
| --- | --- | --- |
| Language and framework | Python 3.13, Django 6.1 | Application runtime and ORM |
| API | Django REST Framework 3.18, drf-spectacular | REST endpoints and OpenAPI documentation |
| Authentication | Simple JWT | Access and refresh tokens with rotation and blacklisting |
| Database | PostgreSQL 18 | System of record, constraints, and triggers |
| Broker and cache | Redis 8 | Task queue, result backend, shared throttle cache |
| Background processing | Celery 5.7, Celery Beat | Delivery and scheduled tasks |
| Cryptography | `cryptography` (Fernet, MultiFernet), HMAC-SHA256 | Secret encryption and webhook signing |
| Application server | Gunicorn | WSGI process management |
| Reverse proxy | Nginx 1.30 | TLS, static assets, rate limiting |
| Frontend | React 19, TypeScript 5.9, Vite 7 | Single-page application |
| UI and state | Tailwind CSS 4, TanStack Query 5, React Router 7 | Styling, server state, routing |
| Forms and charts | React Hook Form, Zod, Recharts | Validation and data visualization |
| Testing | Django test framework, Playwright | Unit, integration, and end-to-end tests |
| Monitoring | Sentry | Error reporting for the API and workers |
| Delivery | Docker Compose, GitHub Actions | Deployment and continuous integration |

---

## 7. API Overview

The complete, interactive API reference is generated from the code and served at **`/api/docs/`** (Swagger UI), with the OpenAPI schema at **`/api/schema/`**. In production, the documentation is private unless `API_DOCS_PUBLIC=True`.

| Credential | Header | Scope |
| --- | --- | --- |
| User access token | `Authorization: Bearer <token>` | All management endpoints |
| Environment API key | `X-API-Key: <key>` | Ingestion endpoints only |

#### Accounts · `/api/accounts/`

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/register/` | Create an account, inactive until verified |
| `POST` | `/verify-email/` | Verify an email address |
| `POST` | `/resend-verification/` | Resend the verification email |
| `POST` | `/login/` | Obtain access and refresh tokens |
| `POST` | `/token/refresh/` | Rotate the refresh token and obtain a new access token |
| `POST` | `/logout/` | Revoke a refresh token |
| `GET`, `PATCH` | `/me/` | Read or update the current user's profile |
| `POST` | `/change-password/` | Change the current password |
| `POST` | `/password-reset/request/` | Request a password reset email |
| `POST` | `/password-reset/confirm/` | Set a new password with a reset token |

#### Workspaces · `/api/v1/workspaces/`

| Path | Description |
| --- | --- |
| `/`, `/archived/` | List and create workspaces, list archived workspaces |
| `/{ws}/` | Retrieve, update, or delete a workspace |
| `/{ws}/access/` | Effective permissions of the caller |
| `/{ws}/archive/`, `/restore/`, `/suspend/`, `/activate/` | Lifecycle transitions |
| `/{ws}/transfer-ownership/` | Transfer ownership to another member |
| `/{ws}/members/`, `/{m}/`, `/{m}/role/`, `/leave/` | Membership management |
| `/{ws}/invitations/`, `/{i}/revoke/`, `/{i}/resend/`, `/{i}/role/` | Invitation management |
| `/invitations/accept/` | Accept an invitation |
| `/{ws}/roles/`, `/{r}/`, `/{r}/permissions/` | Role and permission management |
| `/{ws}/audit-logs/` | Audit history |

#### Projects and environments · `/api/v1/workspaces/{ws}/projects/`

| Path | Description |
| --- | --- |
| `/`, `/deleted/` | List and create projects, list deleted projects |
| `/{p}/` | Retrieve, update, or delete a project |
| `/{p}/archive/`, `/restore/`, `/restore-deleted/` | Lifecycle transitions |
| `/{p}/environments/`, `/{e}/` | Environments |
| `/{p}/environments/{e}/api-keys/`, `/rotate/`, `/revoke/` | Issue, rotate, and revoke API keys |

#### Events · `/api/v1/`

| Path | Description |
| --- | --- |
| `ingest/events/` | Submit a single event |
| `ingest/events/batch/` | Submit up to 100 events |
| `workspaces/{ws}/events/` | Workspace-wide event list |
| `workspaces/{ws}/projects/{p}/events/`, `/stats/`, `/{id}/` | Project events, statistics, and event details |

#### Issues · `/api/v1/workspaces/{ws}/`

| Path | Description |
| --- | --- |
| `issues/` | Workspace-wide issue list |
| `projects/{p}/issues/`, `/{i}/` | Project issues and issue details |
| `projects/{p}/issues/{i}/events/`, `/activity/` | Events and activity history of an issue |
| `projects/{p}/issues/{i}/resolve/`, `/reopen/`, `/ignore/`, `/unignore/` | Status transitions |
| `projects/{p}/issues/{i}/assignment/`, `/priority/` | Assignment and priority |

#### Analytics · `/api/v1/workspaces/{ws}/analytics/`

| Path | Description |
| --- | --- |
| `overview/` | Summary metrics |
| `timeseries/` | Metrics over time |
| `events/`, `issues/` | Breakdowns |
| `projects/`, `environments/` | Comparisons |

#### Alerts · `/api/v1/workspaces/{ws}/alerts/`

| Path | Description |
| --- | --- |
| `rules/`, `rules/{r}/` | List, create, update, and delete rules |
| `rules/{r}/pause/`, `/activate/`, `/disable/` | Rule status transitions |
| `instances/`, `instances/{id}/`, `instances/{id}/deliveries/` | Alert instances and delivery history |
| `channels/`, `channels/{c}/`, `channels/{c}/rotate-secret/` | Notification channels and secret rotation |

#### System

| Path | Description |
| --- | --- |
| `GET /health/` | Returns `200` when the database is reachable, otherwise `503` |

---

## 8. Getting Started

### 8.1 Docker Deployment (Recommended)

**Requirements:** Docker Engine 24 or later with Docker Compose v2, and available host ports 80 and 443.

```bash
# 1. Create the environment file and replace every placeholder value
cp .env.docker.example .env

# 2. Generate a self-signed certificate for local or staging use (PowerShell)
powershell -File nginx/generate-dev-cert.ps1

# 3. Build and start the stack
docker compose up -d --build

# 4. Create an administrative user
docker compose exec backend python manage.py createsuperuser

# 5. Confirm that every service is healthy
docker compose ps
```

The application is then available at `https://localhost`.

To enable scheduled database backups:

```bash
docker compose --profile backup up -d backup
```

> [!WARNING]
> Do not run `docker compose down -v` in an environment that holds real data. The `-v` flag permanently deletes the database, Redis, media, and scheduler volumes.

Certificates for public domains, migrations, backup and restore procedures, and troubleshooting are covered in [DOCKER.md](DOCKER.md).

### 8.2 Local Development

**Requirements:** Python 3.13, Node.js 22, PostgreSQL 18, and Redis 8.

**Backend**

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env             # Configure the database and APP_ENCRYPTION_KEYS
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver       # http://localhost:8000
```

Run the worker and scheduler in separate terminals:

```bash
celery -A config worker --loglevel=INFO --events
celery -A config beat --loglevel=INFO
```

Generate a value for `APP_ENCRYPTION_KEYS`:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

**Frontend**

```bash
cd frontend
npm install
cp .env.example .env
npm run dev                      # http://localhost:5173
```

The development server proxies `/api` requests to `DEV_API_PROXY_TARGET`, which defaults to `http://localhost:8000`.

```mermaid
flowchart LR
    BR["Browser · localhost:5173"] --> VITE["Vite dev server"]
    VITE -->|"Proxy /api"| DJ["Django · localhost:8000"]
    DJ --> PG[("PostgreSQL")]
    DJ --> RD[("Redis")]
    RD --> WK["Celery worker"]
    BT["Celery Beat"] --> RD
```

---

## 9. Configuration

PlusOps is configured entirely through environment variables. Documented templates are provided in [`.env.docker.example`](.env.docker.example), [`backend/.env.example`](backend/.env.example), and [`frontend/.env.example`](frontend/.env.example). Environment files containing real values must never be committed.

#### Application

| Variable | Description | Default |
| --- | --- | --- |
| `SECRET_KEY` | Django and JWT signing key. Must be secret and identical across all instances. | Required |
| `DEBUG` | Enables development mode. Never enable in production. | `False` |
| `ALLOWED_HOSTS` | Host names the application serves | Required in production |
| `CSRF_TRUSTED_ORIGINS` | Trusted origins for CSRF validation | — |
| `FRONTEND_URL` | Base URL used in email links | Required in production |
| `APP_ENCRYPTION_KEYS` | Comma-separated Fernet keys, newest first | Required |
| `ADMIN_URL` | Path of the Django administration site | `admin/` |
| `API_DOCS_PUBLIC` | Publishes the API documentation | `False` |
| `RUN_MIGRATIONS` | Applies migrations when the API container starts | `1` |

#### Database, broker, and cache

| Variable | Description | Default |
| --- | --- | --- |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | PostgreSQL credentials | Required |
| `DB_HOST`, `DB_PORT` | PostgreSQL address (fixed by Compose in Docker) | `localhost`, `5432` |
| `DB_CONN_MAX_AGE` | Persistent connection lifetime in seconds | `60` |
| `REDIS_PASSWORD` | Redis password for the Docker stack | Required in Docker |
| `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` | Celery connection URLs | Required |
| `CACHE_URL` | Shared cache used for throttling | Process-local cache |

#### Email

| Variable | Description | Default |
| --- | --- | --- |
| `EMAIL_BACKEND` | Django email backend | Console backend in development |
| `EMAIL_HOST`, `EMAIL_PORT` | SMTP server | —, `587` |
| `EMAIL_USE_TLS`, `EMAIL_USE_SSL` | Transport security | `True`, `False` |
| `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | SMTP credentials | — |
| `EMAIL_TIMEOUT` | SMTP timeout in seconds | `30` |
| `DEFAULT_FROM_EMAIL` | Sender address | — |

#### Web tier and security

| Variable | Description | Default |
| --- | --- | --- |
| `NGINX_SERVER_NAME` | Public host name | `localhost` |
| `NGINX_HTTP_PORT`, `NGINX_HTTPS_PORT` | Published ports | `80`, `443` |
| `SECURE_SSL_REDIRECT` | Redirects HTTP to HTTPS | `True` |
| `SECURE_HSTS_SECONDS` | HSTS duration in seconds | `0` |
| `SECURE_HSTS_INCLUDE_SUBDOMAINS`, `SECURE_HSTS_PRELOAD` | HSTS options | `True`, `False` |
| `TRUST_PROXY_SSL_HEADER`, `TRUSTED_PROXY_COUNT` | Reverse proxy trust settings | `true`, `1` |
| `GUNICORN_WORKERS`, `GUNICORN_TIMEOUT` | Application server tuning | `3`, `60` |
| `USER_THROTTLE_RATE` | Requests per authenticated user | `3000/hour` |
| `INGESTION_THROTTLE_RATE` | Ingestion request rate | `600/minute` |

#### Monitoring and backups

| Variable | Description | Default |
| --- | --- | --- |
| `SENTRY_DSN`, `SENTRY_ENVIRONMENT` | Error reporting | —, `production` |
| `DJANGO_LOG_LEVEL` | Log verbosity | `INFO` |
| `BACKUP_DIR` | Host directory for database dumps | `./backups` |
| `BACKUP_INTERVAL_SECONDS` | Interval between backups | `86400` |
| `BACKUP_RETENTION_DAYS` | Retention period for backups | `14` |

#### Frontend

| Variable | Description | Default |
| --- | --- | --- |
| `VITE_API_BASE_URL` | API root used by the browser. Must remain same-origin. | `/api` |
| `DEV_API_PROXY_TARGET` | Backend address used by the development proxy | `http://localhost:8000` |

---

## 10. Quality Assurance

### 10.1 Backend Tests

```bash
cd backend
python manage.py test --noinput
```

The backend test suite verifies:

- service-level permission checks and state transitions,
- tenant isolation and input validation at the API level,
- database constraints and triggers for invariants,
- alert evaluation, deduplication, delivery, and retries,
- payload redaction, throttling, and token security.

### 10.2 End-to-End Tests

End-to-end tests drive a real Chromium browser against the complete stack. Each run uses a dedicated database that is reset and seeded beforehand, and outgoing email is captured to files so that verification and reset links can be followed.

```mermaid
flowchart LR
    PW["Playwright · Chromium"] --> FE["Vite · port 5174"]
    FE --> BE["Django · port 8001, e2e settings"]
    BE --> DB[("plusops_e2e · reset and seeded")]
    BE -.->|"Captured email"| MAIL["e2e/.mail"]
    PW -.->|"Reads links"| MAIL
```

```bash
cd frontend
npm run test:e2e           # Full suite, desktop and mobile
npm run test:e2e:ui        # Interactive mode
npm run test:e2e:report    # Open the most recent report
```

| Suite | Scope |
| --- | --- |
| `auth.spec.ts` | Sign-in, invalid credentials, registration with email verification, password reset |
| `workspace-rbac.spec.ts` | Membership, invitations, viewer restrictions, tenant isolation |
| `modules.spec.ts` | Projects, events, issues, dashboard analytics, alerts, help |
| `mobile.spec.ts` | Mobile navigation and absence of horizontal overflow |

### 10.3 Continuous Integration

Every pull request and every push to `main` runs the pipeline defined in [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

```mermaid
flowchart LR
    TRIG(["Pull request or push to main"]) --> BE & FE & DK

    subgraph BE["Backend job"]
        direction TB
        B1["PostgreSQL 18 and Redis 8 services"] --> B2["Verify migrations are current"]
        B2 --> B3["Run test suite"]
        B3 --> B4["Run deployment checks · with production settings"]
    end

    subgraph FE["Frontend job"]
        direction TB
        F1["Install dependencies"] --> F2["Type check"] --> F3["Production build"]
    end

    subgraph DK["Docker job"]
        direction TB
        D1["Build backend image"]
    end

    BE --> E2E
    FE --> E2E

    subgraph E2E["End-to-end job"]
        direction TB
        E1["PostgreSQL 18 service"] --> E2["Install Chromium"] --> E3["Run Playwright suite"] --> E4["Publish report artifact"]
    end
```

| Job | Assurance |
| --- | --- |
| **Backend** | Migrations match the models, all tests pass against PostgreSQL 18 and Redis 8, and production settings pass `check --deploy` |
| **Frontend** | The code type-checks and produces a production build |
| **Docker** | The production backend image builds successfully |
| **End-to-end** | Critical user journeys succeed in a real browser |

---

## 11. Operations

### 11.1 Health and Monitoring

- `GET /health/` reports database availability and is used by container health checks and load balancers.
- Every service in the Compose stack defines a health check, and dependent services start only when their dependencies are healthy.
- Sentry captures unhandled exceptions from both the API and the workers when `SENTRY_DSN` is set.
- All processes log to standard output. Docker rotates logs at 10 MB with five retained files per service.

### 11.2 Backup and Recovery

The optional `backup` service creates `pg_dump` archives at a configurable interval and removes archives older than the retention period. Backups should be stored outside synchronized folders and copied to off-site storage. Procedures for testing a backup in isolation and for restoring into the live database are documented in [DOCKER.md](DOCKER.md).

### 11.3 Encryption Key Rotation

Encrypted fields can be re-keyed without downtime:

```bash
# 1. Prepend the new key:         APP_ENCRYPTION_KEYS=<new-key>,<old-key>
# 2. Deploy the configuration to every API and worker process.
# 3. Re-encrypt stored secrets with the new key:
python manage.py rotate_app_encryption_keys
# 4. Remove the old key only after every environment has completed rotation.
```

### 11.4 Management Commands

| Command | Purpose |
| --- | --- |
| `evaluate_alerts` | Evaluates alert rules on demand |
| `retry_failed_deliveries` | Retries failed alert deliveries |
| `rotate_app_encryption_keys` | Re-encrypts stored secrets with the newest key |
| `seed_e2e` | Seeds the end-to-end test database |

---

## 12. Repository Layout

```text
PlusOps/
├── backend/                          Django API, worker, and scheduler
│   ├── apps/
│   │   ├── accounts/                 Users, authentication, email tokens
│   │   ├── workspaces/               Tenancy, memberships, roles, invitations, audit log
│   │   │   ├── api/                  Views, serializers, permissions, throttles
│   │   │   ├── models/               Domain models
│   │   │   ├── services/             Write operations
│   │   │   └── selectors/            Read operations
│   │   ├── projects/                 Projects, environments, API keys
│   │   ├── events/                   Ingestion and redaction
│   │   ├── issues/                   Fingerprinting and issue lifecycle
│   │   ├── analytics/                Aggregation queries
│   │   ├── alerts/                   Rules, channels, instances, deliveries
│   │   └── common/                   Signals, audit, encryption, health
│   ├── config/
│   │   ├── settings/                 base, development, production, e2e
│   │   ├── celery.py                 Celery application
│   │   └── urls.py                   URL routing
│   ├── scripts/                      Container start and health check scripts
│   ├── Dockerfile                    Production image
│   ├── gunicorn.conf.py              Application server configuration
│   └── requirements.txt              Python dependencies
├── frontend/                         React single-page application
│   ├── src/
│   │   ├── app/                      Providers, layouts, router
│   │   ├── components/               Shared UI components
│   │   ├── features/                 Feature modules
│   │   ├── services/api/             API client and domain services
│   │   └── hooks/, lib/, styles/, types/
│   ├── e2e/                          Playwright end-to-end tests
│   └── vite.config.ts                Build and development server configuration
├── nginx/                            Reverse proxy template and certificate tooling
├── ops/                              Database backup script
├── .github/workflows/ci.yml          Continuous integration pipeline
├── compose.yaml                      Production Docker Compose stack
└── .env.docker.example               Environment template for Docker
```

---

## 13. Contributing

Contributions should preserve the architectural boundaries described in this document.

1. **Respect the layers.** Place writes, authorization, and state transitions in services, and place queries in selectors. Keep views thin.
2. **Respect module boundaries.** Do not import another module's private handlers or modify its models directly. Publish a signal from `apps.common.signals` and handle it in the consuming module's `handlers.py`.
3. **Queue external work after commit.** Persist delivery state in the owning module and pass only record identifiers to tasks.
4. **Enforce invariants in the database** when they must hold regardless of the code path.
5. **Test what matters.** Add tests for service-level permissions and transitions, API-level tenant isolation and validation, and database constraints.
6. **Keep the pipeline green.** Before opening a pull request, run the backend tests, the frontend type check and build, and the relevant end-to-end suites. Include a migration for every model change.

---

## 14. Further Documentation

| Document | Subject |
| --- | --- |
| [DOCKER.md](DOCKER.md) | Docker deployment, TLS certificates, backup and restore, troubleshooting |
| [EMAIL.md](EMAIL.md) | SMTP provider configuration and email verification |
| [backend/ARCHITECTURE.md](backend/ARCHITECTURE.md) | Backend module conventions |
| [backend/ASYNC_OPERATIONS.md](backend/ASYNC_OPERATIONS.md) | Background processing and encryption key rotation |
| [backend/apps/accounts/API.md](backend/apps/accounts/API.md) | Accounts API and token security model |
| [frontend/README.md](frontend/README.md) | Frontend development and session handling |
| [frontend/e2e/README.md](frontend/e2e/README.md) | End-to-end testing |
