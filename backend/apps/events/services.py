import hashlib
import json
from datetime import datetime

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed, ValidationError

from apps.common.signals import event_ingested
from apps.projects.models import APIKey, Project
from apps.workspaces.models import Workspace

from .redaction import redact_json
from .models import Event

MAX_BATCH_SIZE = 100
MAX_BODY_BYTES = 1024 * 1024
MAX_JSON_DEPTH = 12


def authenticate_ingestion_key(raw_key):
    if not raw_key or len(raw_key) > 256:
        raise AuthenticationFailed("Invalid API key.")
    digest = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
    api_key = (
        APIKey.objects.select_related("environment__project__workspace")
        .filter(key_hash=digest, revoked_at__isnull=True)
        .first()
    )
    if api_key is None:
        raise AuthenticationFailed("Invalid API key.")
    project = api_key.environment.project
    if project.deleted_at is not None or project.status != Project.Status.ACTIVE:
        raise AuthenticationFailed("Invalid API key.")
    # Keys of a deleted, archived or suspended workspace stop working too.
    workspace = project.workspace
    if workspace.deleted_at is not None or workspace.status != Workspace.Status.ACTIVE:
        raise AuthenticationFailed("Invalid API key.")
    return api_key.environment


def _validate_json(value, path):
    if not isinstance(value, dict):
        raise ValidationError({path: "Must be a JSON object."})
    try:
        encoded = json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        raise ValidationError({path: "Must contain valid JSON values."})
    if len(encoded.encode("utf-8")) > 256 * 1024:
        raise ValidationError({path: "Must not exceed 256 KiB."})

    def depth(item, level=1):
        if level > MAX_JSON_DEPTH:
            return True
        return (
            any(depth(v, level + 1) for v in item.values())
            if isinstance(item, dict)
            else any(depth(v, level + 1) for v in item)
            if isinstance(item, list)
            else False
        )

    if depth(value):
        raise ValidationError({path: f"Maximum nesting depth is {MAX_JSON_DEPTH}."})
    return value


# Only these client-supplied keys ever reach Event.objects.create(). Anything
# else (project_id, environment_id, issue_id, received_at, id, ...) is rejected:
# tenant-scoping fields are always taken from the authenticated API key.
INGEST_FIELDS = frozenset(
    {
        "event_type",
        "category",
        "level",
        "message",
        "payload",
        "context",
        "occurred_at",
        "external_id",
        "release",
        "sdk_name",
        "sdk_version",
    }
)
_OPTIONAL_STRINGS = (
    ("release", 120),
    ("sdk_name", 100),
    ("sdk_version", 64),
)


def _parse_occurred_at(occurred):
    if occurred is None:
        return timezone.now()
    if isinstance(occurred, datetime):
        parsed = occurred
    elif isinstance(occurred, str):
        try:
            parsed = datetime.fromisoformat(occurred.strip().replace("Z", "+00:00"))
        except ValueError:
            raise ValidationError({"occurred_at": "Must be an ISO-8601 timestamp."})
    else:
        raise ValidationError({"occurred_at": "Must be an ISO-8601 timestamp."})
    if timezone.is_naive(parsed):
        raise ValidationError({"occurred_at": "Timestamp must include a timezone."})
    return parsed


def normalize_event(data):
    """Validate one client event and return only the allowlisted model fields.

    Every malformed value raises ValidationError (never TypeError/AttributeError),
    so a bad batch item is rejected on its own instead of failing the request.
    """
    if not isinstance(data, dict):
        raise ValidationError({"event": "Each event must be a JSON object."})
    unknown = sorted(str(key) for key in data if key not in INGEST_FIELDS)
    if unknown:
        raise ValidationError({"event": f"Unknown fields: {', '.join(unknown)}."})

    event_type = data.get("event_type")
    if (
        not isinstance(event_type, str)
        or not event_type.strip()
        or len(event_type.strip()) > 120
    ):
        raise ValidationError(
            {"event_type": "Provide a non-empty value up to 120 characters."}
        )
    category = data.get("category")
    if not isinstance(category, str) or category not in Event.Category.values:
        raise ValidationError({"category": "Must be technical or custom."})
    level = data.get("level") or ""
    if category == Event.Category.TECHNICAL:
        if not isinstance(level, str) or level not in Event.Level.values:
            raise ValidationError(
                {"level": "A valid technical event level is required."}
            )
    else:
        level = ""
    message = data.get("message")
    if message is None:
        message = ""
    if not isinstance(message, str):
        raise ValidationError({"message": "Must be a string."})
    message = message.strip()
    if len(message) > 4000:
        raise ValidationError({"message": "Must not exceed 4000 characters."})

    values = {
        "event_type": event_type.strip(),
        "category": category,
        "level": level,
        "message": message,
        "payload": redact_json(
            _validate_json(data.get("payload", {}), "payload")
        ),
        "context": redact_json(
            _validate_json(data.get("context", {}), "context")
        ),
        "occurred_at": _parse_occurred_at(data.get("occurred_at")),
    }
    external_id = data.get("external_id")
    if external_id is not None:
        if (
            not isinstance(external_id, str)
            or not external_id.strip()
            or len(external_id) > 200
        ):
            raise ValidationError(
                {"external_id": "Must be a non-empty string up to 200 characters."}
            )
        values["external_id"] = external_id
    for field, limit in _OPTIONAL_STRINGS:
        value = data.get(field)
        if value is None:
            value = ""
        if not isinstance(value, str) or len(value) > limit:
            raise ValidationError(
                {field: f"Must be a string up to {limit} characters."}
            )
        values[field] = value
    return values


def ingest_one(*, environment, data):
    return _store_event(environment=environment, values=normalize_event(data))


def _store_event(*, environment, values):
    if environment.project_id != environment.project.pk:
        raise ValidationError({"environment": "Environment and project do not match."})
    project = environment.project
    external_id = values.get("external_id")
    if external_id:
        existing = Event.objects.filter(
            environment=environment, external_id=external_id
        ).first()
        if existing:
            return existing, False
    try:
        with transaction.atomic():
            event = Event.objects.create(
                project=project, environment=environment, **values
            )
            event_ingested.send(sender=Event, event=event)
        return event, True
    except IntegrityError:
        if external_id:
            existing = Event.objects.filter(
                environment=environment, external_id=external_id
            ).first()
            if existing:
                return existing, False
        raise


def ingest_batch(*, environment, events):
    if not isinstance(events, list) or not events or len(events) > MAX_BATCH_SIZE:
        raise ValidationError({"events": f"Provide 1 to {MAX_BATCH_SIZE} events."})
    # Validate every item before writing any, so a malformed item can never
    # interrupt the batch half-way and leave the client unsure what was stored.
    prepared = []
    for index, data in enumerate(events):
        try:
            prepared.append((index, normalize_event(data), None))
        except ValidationError as exc:
            prepared.append((index, None, exc.detail))
    results = []
    for index, values, errors in prepared:
        if errors is not None:
            results.append({"index": index, "status": "rejected", "errors": errors})
            continue
        event, created = _store_event(environment=environment, values=values)
        results.append(
            {
                "index": index,
                "status": "accepted" if created else "duplicate",
                "event_id": str(event.pk),
            }
        )
    return results
