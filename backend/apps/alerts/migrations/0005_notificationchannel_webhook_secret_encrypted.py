from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("alerts", "0004_enforce_workspace_project_environment_scope"),
    ]

    operations = [
        migrations.AddField(
            model_name="notificationchannel",
            name="webhook_secret_encrypted",
            field=models.TextField(blank=True),
        ),
    ]
