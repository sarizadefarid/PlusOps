import uuid
from typing import ClassVar

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies: ClassVar[list] = [("projects", "0001_initial")]
    operations: ClassVar[list] = [
        migrations.CreateModel(
            name="Event",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("event_type", models.CharField(max_length=120)),
                (
                    "category",
                    models.CharField(
                        choices=[("technical", "Technical"), ("custom", "Custom")],
                        max_length=16,
                    ),
                ),
                (
                    "level",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("fatal", "Fatal"),
                            ("error", "Error"),
                            ("warning", "Warning"),
                            ("info", "Info"),
                            ("debug", "Debug"),
                        ],
                        max_length=12,
                    ),
                ),
                ("message", models.CharField(blank=True, max_length=4000)),
                ("payload", models.JSONField(default=dict)),
                ("context", models.JSONField(default=dict)),
                ("occurred_at", models.DateTimeField()),
                ("received_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                (
                    "external_id",
                    models.CharField(blank=True, max_length=200, null=True),
                ),
                ("release", models.CharField(blank=True, max_length=120)),
                ("sdk_name", models.CharField(blank=True, max_length=100)),
                ("sdk_version", models.CharField(blank=True, max_length=64)),
                (
                    "environment",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="events",
                        to="projects.environment",
                    ),
                ),
                (
                    "project",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="events",
                        to="projects.project",
                    ),
                ),
            ],
            options={"ordering": ("-received_at", "-id")},
        ),
        migrations.AddIndex(
            model_name="event",
            index=models.Index(
                fields=["project", "-received_at"], name="event_project_received_idx"
            ),
        ),
        migrations.AddIndex(
            model_name="event",
            index=models.Index(
                fields=["environment", "-received_at"], name="event_env_received_idx"
            ),
        ),
        migrations.AddIndex(
            model_name="event",
            index=models.Index(
                fields=["project", "-occurred_at"], name="event_project_occurred_idx"
            ),
        ),
        migrations.AddIndex(
            model_name="event",
            index=models.Index(
                fields=["project", "level", "-received_at"],
                name="event_project_level_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="event",
            index=models.Index(
                fields=["project", "event_type", "-received_at"],
                name="event_project_type_idx",
            ),
        ),
        migrations.AddConstraint(
            model_name="event",
            constraint=models.UniqueConstraint(
                condition=models.Q(("external_id__isnull", False)),
                fields=("environment", "external_id"),
                name="event_env_external_id_uniq",
            ),
        ),
        migrations.AddConstraint(
            model_name="event",
            constraint=models.CheckConstraint(
                condition=models.Q(("event_type", ""), _negated=True),
                name="event_type_not_empty",
            ),
        ),
    ]
