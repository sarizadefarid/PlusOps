from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("projects", "0001_initial")]
    operations = [
        migrations.AddIndex(
            model_name="apikey",
            index=models.Index(fields=["key_hash"], name="project_apikey_hash_idx"),
        ),
    ]
