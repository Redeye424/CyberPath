import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("learn", "0002_puzzleprogress"),
    ]

    operations = [
        migrations.CreateModel(
            name="CustomSubject",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("slug", models.SlugField(unique=True)),
                ("title", models.CharField(max_length=100)),
                ("icon", models.CharField(default="📚", max_length=8)),
                ("blurb", models.CharField(blank=True, max_length=300)),
                ("order", models.PositiveIntegerField(default=0)),
                ("published", models.BooleanField(default=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["order", "title"]},
        ),
        migrations.CreateModel(
            name="CustomCourse",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("slug", models.SlugField(unique=True)),
                ("subject_slug", models.CharField(max_length=50)),
                ("title", models.CharField(max_length=100)),
                ("icon", models.CharField(default="📘", max_length=8)),
                ("blurb", models.CharField(blank=True, max_length=300)),
                ("order", models.PositiveIntegerField(default=0)),
                ("published", models.BooleanField(default=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["order", "title"]},
        ),
        migrations.CreateModel(
            name="CustomLesson",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("slug", models.SlugField()),
                ("title", models.CharField(max_length=150)),
                ("summary", models.CharField(blank=True, max_length=300)),
                ("blocks", models.JSONField(default=list)),
                ("questions", models.JSONField(default=list)),
                ("order", models.PositiveIntegerField(default=0)),
                ("course", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="lessons", to="learn.customcourse")),
            ],
            options={"ordering": ["order", "id"]},
        ),
        migrations.CreateModel(
            name="CustomPuzzle",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("slug", models.SlugField(unique=True)),
                ("requires", models.CharField(blank=True, max_length=50)),
                ("title", models.CharField(max_length=100)),
                ("icon", models.CharField(default="🧩", max_length=8)),
                ("blurb", models.CharField(blank=True, max_length=300)),
                ("modes", models.JSONField(default=dict)),
                ("order", models.PositiveIntegerField(default=0)),
                ("published", models.BooleanField(default=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("course", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="puzzles", to="learn.customcourse")),
            ],
            options={"ordering": ["order", "id"]},
        ),
        migrations.AddConstraint(
            model_name="customlesson",
            constraint=models.UniqueConstraint(fields=("course", "slug"), name="one_custom_lesson_slug_per_course"),
        ),
    ]
