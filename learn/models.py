from django.conf import settings
from django.db import models


class LessonProgress(models.Model):
    """One row per user per lesson. Progress lives only here, never in the browser."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="lesson_progress")
    course_slug = models.CharField(max_length=50)
    lesson_slug = models.CharField(max_length=50)
    best_score = models.PositiveSmallIntegerField(default=0)
    attempts = models.PositiveIntegerField(default=0)
    completed = models.BooleanField(default=False)
    first_completed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "course_slug", "lesson_slug"], name="one_progress_row_per_lesson"),
        ]

    def __str__(self):
        return "%s %s/%s %s%%" % (self.user, self.course_slug, self.lesson_slug, self.best_score)


class StudyDay(models.Model):
    """A day on which the user passed at least one lesson (drives the learning streak)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="study_days")
    date = models.DateField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "date"], name="one_study_day_per_date")]

    def __str__(self):
        return "%s %s" % (self.user, self.date)


class StreakLink(models.Model):
    """
    A private Streak webhook link. course_slug blank means "all courses together".
    The link is a secret: it is never shown in full after it is saved.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="streak_links")
    course_slug = models.CharField(max_length=50, blank=True)
    webhook_url = models.CharField(max_length=500)
    last_status = models.CharField(max_length=200, blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "course_slug"], name="one_link_per_course")]

    def __str__(self):
        return "%s -> %s" % (self.user, self.course_slug or "all courses")

    @property
    def masked_url(self):
        """https://host/todos/hook/…abcd, enough to recognise but not to use."""
        from urllib.parse import urlsplit

        parts = urlsplit(self.webhook_url)
        return "%s://%s/todos/hook/…%s" % (parts.scheme, parts.netloc, parts.path.rstrip("/")[-4:])


class PuzzleProgress(models.Model):
    """One row per user per puzzle per difficulty. Answers are checked on the server only."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="puzzle_progress")
    puzzle_slug = models.CharField(max_length=50)
    mode = models.CharField(max_length=10)                     # easy / normal / hard
    hints_used = models.PositiveSmallIntegerField(default=0)
    attempts = models.PositiveIntegerField(default=0)
    solved = models.BooleanField(default=False)
    xp_awarded = models.PositiveSmallIntegerField(default=0)
    solved_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "puzzle_slug", "mode"], name="one_row_per_puzzle_mode"),
        ]

    def __str__(self):
        return "%s %s/%s %s" % (self.user, self.puzzle_slug, self.mode, "solved" if self.solved else "open")


# --- Content added through the manage area (the built-in Cyber Security content lives in code) -----

class CustomSubject(models.Model):
    """A whole section such as "Python Basics". Built-in "Cyber Security" is not stored here."""

    slug = models.SlugField(max_length=50, unique=True)
    title = models.CharField(max_length=100)
    icon = models.CharField(max_length=8, default="📚")
    blurb = models.CharField(max_length=300, blank=True)
    order = models.PositiveIntegerField(default=0)
    published = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "title"]

    def __str__(self):
        return self.title


class CustomCourse(models.Model):
    slug = models.SlugField(max_length=50, unique=True)
    # a plain slug, not a foreign key, so courses can also be added to the built-in Cyber Security subject
    subject_slug = models.CharField(max_length=50)
    title = models.CharField(max_length=100)
    icon = models.CharField(max_length=8, default="📘")
    blurb = models.CharField(max_length=300, blank=True)
    order = models.PositiveIntegerField(default=0)
    published = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "title"]

    def __str__(self):
        return self.title


class CustomLesson(models.Model):
    course = models.ForeignKey(CustomCourse, on_delete=models.CASCADE, related_name="lessons")
    slug = models.SlugField(max_length=50)
    title = models.CharField(max_length=150)
    summary = models.CharField(max_length=300, blank=True)
    blocks = models.JSONField(default=list)          # [{"type": "p", "text": "..."}, ...]
    questions = models.JSONField(default=list)       # [{"type": "single", "prompt": ..., "options": [...], "correct": [i], "explanation": ...}]
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        constraints = [models.UniqueConstraint(fields=["course", "slug"], name="one_custom_lesson_slug_per_course")]

    def __str__(self):
        return "%s / %s" % (self.course.slug, self.slug)


class CustomPuzzle(models.Model):
    slug = models.SlugField(max_length=50, unique=True)
    course = models.ForeignKey(CustomCourse, on_delete=models.CASCADE, related_name="puzzles")
    requires = models.CharField(max_length=50, blank=True)      # lesson slug that unlocks it (blank = always open)
    title = models.CharField(max_length=100)
    icon = models.CharField(max_length=8, default="🧩")
    blurb = models.CharField(max_length=300, blank=True)
    modes = models.JSONField(default=dict)                      # {"easy": {...}, "normal": {...}, "hard": {...}}
    order = models.PositiveIntegerField(default=0)
    published = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.title


class OrderOverride(models.Model):
    """A superuser's chosen position for a subject or a course (built-in ones included)."""

    KINDS = [("subject", "Subject"), ("course", "Course")]
    kind = models.CharField(max_length=10, choices=KINDS)
    slug = models.SlugField(max_length=50)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = [("kind", "slug")]
        ordering = ["position", "id"]

    def __str__(self):
        return "%s %s #%d" % (self.kind, self.slug, self.position)
