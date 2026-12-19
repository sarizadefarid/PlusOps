from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("workspaces", "0003_issue_permissions")]
    operations = [migrations.AlterField(model_name="permission", name="codename", field=models.CharField(choices=[("workspace.read", "workspace.read"), ("workspace.update", "workspace.update"), ("workspace.archive", "workspace.archive"), ("workspace.suspend", "workspace.suspend"), ("project.read", "project.read"), ("project.create", "project.create"), ("issue.read", "issue.read"), ("issue.manage", "issue.manage"), ("analytics.read", "analytics.read"), ("member.read", "member.read"), ("member.invite", "member.invite"), ("member.invite.admin", "member.invite.admin"), ("member.remove", "member.remove"), ("member.change_role", "member.change_role"), ("role.read", "role.read"), ("role.create", "role.create"), ("role.update", "role.update"), ("role.delete", "role.delete"), ("audit_log.read", "audit_log.read")], max_length=64, unique=True))]
