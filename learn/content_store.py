"""Saving, exporting and removing imported content (the Django side of learn.importer)."""
from django.db import transaction
from django.db.models import Count, Max

from . import catalog, importer
from .models import CustomCourse, CustomLesson, CustomPuzzle, CustomSubject


def check_conflicts(clean, overwrite):
    """What an import would do to what's already in the database. Returns (errors, plan)."""
    errors, plan = [], []
    existing_courses = {c.slug: c for c in CustomCourse.objects.all()}
    existing_puzzles = {p.slug: p for p in CustomPuzzle.objects.select_related("course")}
    existing_subjects = set(CustomSubject.objects.values_list("slug", flat=True))
    for subject in clean["subjects"]:
        subject_status = ("adds to built-in section" if subject["attach_builtin"]
                          else ("will update" if overwrite else "kept as is") if subject["slug"] in existing_subjects else "new")
        courses = []
        for course in subject["courses"]:
            exists = course["slug"] in existing_courses
            status = ("will update" if overwrite else "skipped (already imported)") if exists else "new"
            for puzzle in course["puzzles"]:
                other = existing_puzzles.get(puzzle["slug"])
                if other and other.course.slug != course["slug"]:
                    errors.append("Puzzle %r already exists in the course %r. Remove it or choose another slug." % (puzzle["slug"], other.course.slug))
            courses.append({"course": course, "status": status})
        plan.append({"subject": subject, "status": subject_status, "courses": courses})
    return errors, plan


@transaction.atomic
def apply_bundle(clean, overwrite=False):
    """Write a validated bundle. Returns counts of what happened."""
    counts = {"subjects": 0, "courses": 0, "lessons": 0, "puzzles": 0, "skipped": 0}
    for subject in clean["subjects"]:
        if not subject["attach_builtin"]:
            obj = CustomSubject.objects.filter(slug=subject["slug"]).first()
            fields = {"title": subject["title"], "icon": subject["icon"], "blurb": subject["blurb"]}
            if obj is None:
                # order 0 is reserved for subjects that ask to be shown first (above the built-in one)
                order = 0 if subject.get("first") else (CustomSubject.objects.aggregate(m=Max("order"))["m"] or 0) + 1
                CustomSubject.objects.create(slug=subject["slug"], order=order, **fields)
                counts["subjects"] += 1
            elif overwrite:
                for key, value in fields.items():
                    setattr(obj, key, value)
                if subject.get("first"):
                    obj.order = 0
                obj.save()
                counts["subjects"] += 1
        for position, course in enumerate(subject["courses"]):
            obj = CustomCourse.objects.filter(slug=course["slug"]).first()
            fields = {"title": course["title"], "icon": course["icon"], "blurb": course["blurb"], "subject_slug": subject["slug"]}
            if obj is None:
                obj = CustomCourse.objects.create(slug=course["slug"], order=position, **fields)
            elif overwrite:
                for key, value in fields.items():
                    setattr(obj, key, value)
                obj.order = position
                obj.save()
            else:
                counts["skipped"] += 1
                continue
            counts["courses"] += 1
            for number, lesson in enumerate(course["lessons"]):
                CustomLesson.objects.update_or_create(course=obj, slug=lesson["slug"], defaults={
                    "title": lesson["title"], "summary": lesson["summary"], "blocks": lesson["blocks"],
                    "questions": lesson["questions"], "order": number})
                counts["lessons"] += 1
            for number, puzzle in enumerate(course["puzzles"]):
                CustomPuzzle.objects.update_or_create(slug=puzzle["slug"], defaults={
                    "course": obj, "requires": puzzle["requires"], "title": puzzle["title"], "icon": puzzle["icon"],
                    "blurb": puzzle["blurb"], "modes": puzzle["modes"], "order": number})
                counts["puzzles"] += 1
    catalog.invalidate()
    return counts


def export_bundle():
    subjects = list(CustomSubject.objects.values("slug", "title", "icon", "blurb"))
    courses = [dict(c, subject=c.pop("subject_slug")) for c in
               CustomCourse.objects.values("slug", "subject_slug", "title", "icon", "blurb")]
    lessons = [dict(l, course=l.pop("course__slug")) for l in
               CustomLesson.objects.values("course__slug", "slug", "title", "summary", "blocks", "questions")]
    puzzle_records = [dict(p, course=p.pop("course__slug")) for p in
                      CustomPuzzle.objects.values("slug", "course__slug", "requires", "title", "icon", "blurb", "modes")]
    return importer.bundle_from_records(subjects, courses, lessons, puzzle_records)


def overview():
    """Everything the manage dashboard lists: imported subjects > courses > puzzles, with counts."""
    courses = list(CustomCourse.objects.annotate(lesson_count=Count("lessons", distinct=True)).order_by("order", "title"))
    puzzle_by_course = {}
    for puzzle in CustomPuzzle.objects.order_by("order", "id"):
        puzzle_by_course.setdefault(puzzle.course_id, []).append(puzzle)
    for course in courses:
        course.puzzle_list = puzzle_by_course.get(course.id, [])
    groups = []
    subjects = {s.slug: s for s in CustomSubject.objects.all()}
    seen = set()
    for slug, subject in subjects.items():
        groups.append({"slug": slug, "subject": subject, "builtin": False, "courses": [c for c in courses if c.subject_slug == slug]})
        seen.add(slug)
    extra = [c for c in courses if c.subject_slug not in seen]
    if extra:
        groups.append({"slug": catalog.BUILTIN_SUBJECT["slug"], "subject": None, "builtin": True, "courses": extra})
    return groups


def act(kind, slug, op):
    """publish / unpublish / delete one imported subject, course or puzzle. Returns a message, or None if not found."""
    if op not in ("publish", "unpublish", "delete") or kind not in ("subject", "course", "puzzle"):
        return None
    model = {"subject": CustomSubject, "course": CustomCourse, "puzzle": CustomPuzzle}[kind]
    obj = model.objects.filter(slug=slug).first()
    if obj is None:
        return None
    title = obj.title
    with transaction.atomic():
        if op == "delete":
            if kind == "subject":
                CustomCourse.objects.filter(subject_slug=slug).delete()
            obj.delete()
            message = "Deleted %s “%s”. Learners' saved progress is kept." % (kind, title)
        else:
            obj.published = op == "publish"
            obj.save(update_fields=["published", "updated_at"])
            message = "%s “%s” is now %s." % (kind.capitalize(), title, "visible to learners" if obj.published else "hidden from learners")
    catalog.invalidate()
    return message
