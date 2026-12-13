from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("learn", "0003_custom_content"),
    ]

    operations = [
        migrations.CreateModel(
            name="OrderOverride",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(choices=[("subject", "Subject"), ("course", "Course")], max_length=10)),
                ("slug", models.SlugField()),
                ("position", models.PositiveIntegerField(default=0)),
            ],
            options={"ordering": ["position", "id"], "unique_together": {("kind", "slug")}},
        ),
    ]
