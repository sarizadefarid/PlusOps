# Backend module conventions

PlusOps is a layered modular monolith. Keep each app's implementation private
to that app and call its service or selector entry points from other modules.

- **API views** authenticate, validate request serializers, call a service or
  selector, and format a response. They should not own domain transitions or
  build querysets across tenants.
- **Serializers** validate request shape and field/range constraints. Output
  serializers expose safe fields only; token and webhook secrets are never
  response fields.
- **Services** own writes, authorization checks, state transitions, atomic
  boundaries, and audit records. They call selectors for reusable reads.
- **Selectors** own read/query logic, tenant scoping, pagination, and query
  optimizations. Avoid writes and side effects in selectors.
- **Models and migrations** enforce local invariants with constraints. The
  cross-table project/environment/workspace invariants live in PostgreSQL
  triggers where ordinary foreign keys cannot express them.
- **Cross-module events** use `apps.common.signals`; receivers live in the
  consuming app's `handlers.py`. Shared audit writes go through
  `apps.common.audit`. Do not import another app's private handler or mutate
  its models directly.
- **External delivery** is queued after commit. Durable delivery state stays
  in the owning app's database models, and tasks accept record IDs rather than
  secrets or serialized model data.

Add tests for service-level permissions and state transitions, API-level
tenant isolation and input validation, and database constraints for invariants
that must hold even when code bypasses a service.
