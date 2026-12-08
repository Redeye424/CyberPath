from django import forms
from django.contrib import admin

from . import importer

from .models import (CustomCourse, CustomLesson, CustomPuzzle, CustomSubject, LessonProgress, PuzzleProgress,
                     StreakLink, StudyDay)


@admin.register(LessonProgress)
class LessonProgressAdmin(admin.ModelAdmin):
    list_display = ("user", "course_slug", "lesson_slug", "best_score", "attempts", "completed")
    list_filter = ("course_slug", "completed")


@admin.register(StudyDay)
class StudyDayAdmin(admin.ModelAdmin):
    list_display = ("user", "date")


@admin.register(StreakLink)
class StreakLinkAdmin(admin.ModelAdmin):
    list_display = ("user", "course_slug", "masked_url", "last_status", "last_synced_at")
    exclude = ("webhook_url",)            # the link is a secret; keep it out of the admin
    readonly_fields = ("masked_url",)


@admin.register(PuzzleProgress)
class PuzzleProgressAdmin(admin.ModelAdmin):
    list_display = ("user", "puzzle_slug", "mode", "solved", "hints_used", "attempts", "xp_awarded")
    list_filter = ("puzzle_slug", "mode", "solved")


# --- imported content (edit here, or use the Manage > Import page for whole bundles) -------------

@admin.register(CustomSubject)
class CustomSubjectAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "published", "order")
    list_editable = ("published", "order")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(CustomCourse)
class CustomCourseAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "subject_slug", "published", "order")
    list_editable = ("published", "order")
    list_filter = ("subject_slug", "published")
    prepopulated_fields = {"slug": ("title",)}


class LessonForm(forms.ModelForm):
    class Meta:
        model = CustomLesson
        fields = "__all__"

    def clean(self):
        data = super().clean()
        if not self.errors:
            problems = importer.check_lesson(data["slug"], data["title"], data.get("summary", ""), data["blocks"], data["questions"])
            if problems:
                raise forms.ValidationError(problems)
        return data


@admin.register(CustomLesson)
class CustomLessonAdmin(admin.ModelAdmin):
    form = LessonForm
    list_display = ("title", "course", "slug", "order")
    list_filter = ("course",)


class PuzzleForm(forms.ModelForm):
    class Meta:
        model = CustomPuzzle
        fields = "__all__"

    def clean(self):
        data = super().clean()
        if not self.errors:
            problems = importer.check_puzzle_modes(data["title"], data["modes"])
            if problems:
                raise forms.ValidationError(problems)
        return data


@admin.register(CustomPuzzle)
class CustomPuzzleAdmin(admin.ModelAdmin):
    form = PuzzleForm
    list_display = ("title", "slug", "course", "published", "order")
    list_editable = ("published", "order")
    list_filter = ("course", "published")
