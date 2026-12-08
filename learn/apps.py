from django.apps import AppConfig


class LearnConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "learn"

    def ready(self):
        # Whenever imported content changes (import, admin edit, delete), refresh this process's catalog.
        from django.db.models.signals import post_delete, post_save

        from . import catalog
        from .models import CustomCourse, CustomLesson, CustomPuzzle, CustomSubject

        def refresh(**kwargs):
            catalog.invalidate()

        for model in (CustomSubject, CustomCourse, CustomLesson, CustomPuzzle):
            post_save.connect(refresh, sender=model, weak=False, dispatch_uid="refresh-%s-save" % model.__name__)
            post_delete.connect(refresh, sender=model, weak=False, dispatch_uid="refresh-%s-delete" % model.__name__)
