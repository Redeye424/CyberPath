import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("learn", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="PuzzleProgress",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("puzzle_slug", models.CharField(max_length=50)),
                ("mode", models.CharField(max_length=10)),
                ("hints_used", models.PositiveSmallIntegerField(default=0)),
                ("attempts", models.PositiveIntegerField(default=0)),
                ("solved", models.BooleanField(default=False)),
                ("xp_awarded", models.PositiveSmallIntegerField(default=0)),
                ("solved_at", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="puzzle_progress", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.AddConstraint(
            model_name="puzzleprogress",
            constraint=models.UniqueConstraint(fields=("user", "puzzle_slug", "mode"), name="one_row_per_puzzle_mode"),
        ),
    ]
