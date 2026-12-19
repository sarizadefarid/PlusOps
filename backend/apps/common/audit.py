from django.apps import apps


def write_audit(*, workspace, actor, action, target=None, metadata=None):
    audit_model = apps.get_model("workspaces", "AuditLog")
    return audit_model.objects.create(
        workspace=workspace,
        actor=actor,
        action=action,
        target_type=target._meta.label_lower if target is not None else "",
        target_id=str(target.pk) if target is not None else "",
        metadata=metadata or {},
    )
