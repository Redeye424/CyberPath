import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="LessonProgress",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("course_slug", models.CharField(max_length=50)),
                ("lesson_slug", models.CharField(max_length=50)),
                ("best_score", models.PositiveSmallIntegerField(default=0)),
                ("attempts", models.PositiveIntegerField(default=0)),
                ("completed", models.BooleanField(default=False)),
                ("first_completed_at", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="lesson_progress", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name="StudyDay",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("date", models.DateField()),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="study_days", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name="StreakLink",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("course_slug", models.CharField(blank=True, max_length=50)),
                ("webhook_url", models.CharField(max_length=500)),
                ("last_status", models.CharField(blank=True, max_length=200)),
                ("last_synced_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="streak_links", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.AddConstraint(
            model_name="lessonprogress",
            constraint=models.UniqueConstraint(fields=("user", "course_slug", "lesson_slug"), name="one_progress_row_per_lesson"),
        ),
        migrations.AddConstraint(
            model_name="studyday",
            constraint=models.UniqueConstraint(fields=("user", "date"), name="one_study_day_per_date"),
        ),
        migrations.AddConstraint(
            model_name="streaklink",
            constraint=models.UniqueConstraint(fields=("user", "course_slug"), name="one_link_per_course"),
        ),
    ]
