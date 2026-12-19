import uuid
from typing import ClassVar

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies: ClassVar[list] = [("projects", "0001_initial"), migrations.swappable_dependency(settings.AUTH_USER_MODEL), ("workspaces", "0002_alter_permission_codename")]
    operations: ClassVar[list] = [
        migrations.CreateModel(name="Issue", fields=[("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)), ("fingerprint", models.CharField(max_length=64)), ("fingerprint_version", models.PositiveSmallIntegerField(default=1)), ("title", models.CharField(max_length=500)), ("culprit", models.CharField(blank=True, max_length=500)), ("exception_type", models.CharField(blank=True, max_length=255)), ("status", models.CharField(choices=[("unresolved", "Unresolved"), ("resolved", "Resolved"), ("ignored", "Ignored")], default="unresolved", max_length=16)), ("priority", models.CharField(choices=[("low", "Low"), ("normal", "Normal"), ("high", "High"), ("critical", "Critical")], default="normal", max_length=12)), ("first_seen", models.DateTimeField()), ("last_seen", models.DateTimeField()), ("occurrence_count", models.PositiveBigIntegerField(default=0)), ("affected_user_count", models.PositiveIntegerField(default=0)), ("resolved_at", models.DateTimeField(blank=True, null=True)), ("ignored_at", models.DateTimeField(blank=True, null=True)), ("created_at", models.DateTimeField(auto_now_add=True)), ("updated_at", models.DateTimeField(auto_now=True)), ("assigned_to", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="assigned_issues", to=settings.AUTH_USER_MODEL)), ("environment", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="issues", to="projects.environment")), ("project", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="issues", to="projects.project"))], options={"ordering": ("-last_seen", "-id")}),
        migrations.AddConstraint(model_name="issue", constraint=models.UniqueConstraint(fields=("project", "environment", "fingerprint"), name="issue_scope_fingerprint_uniq")),
        migrations.AddIndex(model_name="issue", index=models.Index(fields=["project", "status", "-last_seen"], name="issue_project_status_idx")),
        migrations.AddIndex(model_name="issue", index=models.Index(fields=["project", "priority", "-last_seen"], name="issue_project_priority_idx")),
        migrations.AddIndex(model_name="issue", index=models.Index(fields=["assigned_to", "status"], name="issue_assignee_status_idx")),
        migrations.CreateModel(name="IssueActivity", fields=[("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)), ("action", models.CharField(choices=[("resolved", "Resolved"), ("reopened", "Reopened"), ("ignored", "Ignored"), ("unignored", "Unignored"), ("assigned", "Assigned"), ("priority_changed", "Priority changed")], max_length=24)), ("previous_value", models.CharField(blank=True, max_length=255)), ("new_value", models.CharField(blank=True, max_length=255)), ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)), ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="issue_activities", to=settings.AUTH_USER_MODEL)), ("issue", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="activities", to="issues.issue"))], options={"ordering": ("-created_at", "-id")}),
        migrations.CreateModel(name="IssueAffectedUser", fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("identity", models.CharField(max_length=255)), ("issue", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="affected_users", to="issues.issue"))]),
        migrations.AddConstraint(model_name="issueaffecteduser", constraint=models.UniqueConstraint(fields=("issue", "identity"), name="issue_affected_user_uniq")),
    ]
