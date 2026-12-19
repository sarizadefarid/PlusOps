import hashlib
import json
from datetime import datetime

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed, ValidationError

from apps.common.signals import event_ingested
from apps.projects.models import APIKey, Project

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
        APIKey.objects.select_related("environment__project")
        .filter(key_hash=digest, revoked_at__isnull=True)
        .first()
    )
    if api_key is None:
        raise AuthenticationFailed("Invalid API key.")
    project = api_key.environment.project
    if project.deleted_at is not None or project.status != Project.Status.ACTIVE:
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


def normalize_event(data):
    if not isinstance(data, dict):
        raise ValidationError({"event": "Each event must be a JSON object."})
    data = dict(data)
    event_type = data.get("event_type")
    if (
        not isinstance(event_type, str)
        or not event_type.strip()
        or len(event_type) > 120
    ):
        raise ValidationError(
            {"event_type": "Provide a non-empty value up to 120 characters."}
        )
    data["event_type"] = event_type.strip()
    category = data.get("category")
    if category not in Event.Category.values:
        raise ValidationError({"category": "Must be technical or custom."})
    level = data.get("level", "")
    if category == Event.Category.TECHNICAL and level not in Event.Level.values:
        raise ValidationError({"level": "A valid technical event level is required."})
    if category == Event.Category.CUSTOM:
        level = ""
    data["level"] = level
    data["message"] = data.get("message", "").strip()
    if len(data["message"]) > 4000:
        raise ValidationError({"message": "Must not exceed 4000 characters."})
    data["payload"] = redact_json(_validate_json(data.get("payload", {}), "payload"))
    data["context"] = redact_json(_validate_json(data.get("context", {}), "context"))
    occurred = data.get("occurred_at")
    if occurred is None:
        data["occurred_at"] = timezone.now()
    elif isinstance(occurred, str):
        try:
            data["occurred_at"] = datetime.fromisoformat(
                occurred.replace("Z", "+00:00")
            )
        except ValueError:
            raise ValidationError({"occurred_at": "Must be an ISO-8601 timestamp."})
    if timezone.is_naive(data["occurred_at"]):
        raise ValidationError({"occurred_at": "Timestamp must include a timezone."})
    for field, limit in (
        ("external_id", 200),
        ("release", 120),
        ("sdk_name", 100),
        ("sdk_version", 64),
    ):
        value = data.get(field)
        if value is not None and (not isinstance(value, str) or len(value) > limit):
            raise ValidationError(
                {field: f"Must be a string up to {limit} characters."}
            )
    return data


def ingest_one(*, environment, data):
    values = normalize_event(data)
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
    results = []
    for index, data in enumerate(events):
        try:
            event, created = ingest_one(environment=environment, data=data)
            results.append(
                {
                    "index": index,
                    "status": "accepted" if created else "duplicate",
                    "event_id": str(event.pk),
                }
            )
        except ValidationError as exc:
            results.append({"index": index, "status": "rejected", "errors": exc.detail})
    return results
