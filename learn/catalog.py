"""
One place that knows about ALL courses and puzzles: the built-in Cyber Security content (learn.content,
learn.puzzles) plus anything imported through the manage area (stored in the database).

The rest of the app asks the catalog, never content.py/puzzles.py directly.

Imported content is read into an in-memory snapshot that is refreshed every few seconds and whenever this
process changes it, so a new import shows up straight away (other server workers pick it up within TTL seconds).
"""
import threading
import time

from . import content, puzzles

TTL_SECONDS = 10

BUILTIN_SUBJECT = {
    "slug": "cyber-security", "title": "Cyber Security", "icon": "🛡️",
    "blurb": "Learn to defend yourself and your systems.", "source": "builtin",
}


class Snapshot:
    def __init__(self, subjects, courses, puzzle_list):
        self.subjects = subjects
        self.courses = courses
        self.course_by_slug = {c["slug"]: c for c in courses}
        self.puzzles = puzzle_list
        self.puzzle_by_slug = {p["slug"]: p for p in puzzle_list}
        self.variants = {}


def _imported_puzzle(record):
    modes = record["modes"]

    def build(mode):
        return puzzles.variant_from_data(record["title"], modes[mode])
    return {"slug": record["slug"], "course": record["course"], "requires": record["requires"] or None,
            "icon": record["icon"], "title": record["title"], "blurb": record["blurb"],
            "build": build, "source": "imported"}


def ordered(items, wanted, key="slug"):
    """Stable re-order: items named in ``wanted`` come first in that order, the rest keep their place after them."""
    rank = {slug: i for i, slug in enumerate(wanted)}
    decorated = [(rank.get(item[key], len(rank) + i), item) for i, item in enumerate(items)]
    return [item for _, item in sorted(decorated, key=lambda pair: pair[0])]


def move(order, slug, direction):
    """Return a copy of ``order`` with ``slug`` moved one step 'up' or 'down' (unchanged at the ends)."""
    result = list(order)
    if slug not in result or direction not in ("up", "down"):
        return result
    i = result.index(slug)
    j = i - 1 if direction == "up" else i + 1
    if 0 <= j < len(result):
        result[i], result[j] = result[j], result[i]
    return result


def build_snapshot(subject_records=(), course_records=(), lesson_records=(), puzzle_records=(),
                   subject_order=(), course_order=()):
    """
    Pure function: plain dicts in, Snapshot out (so it can be tested without a database).
      subject_records: {slug,title,icon,blurb}   course_records: {slug,subject,title,icon,blurb}
      lesson_records: {course,slug,title,summary,blocks,questions}
      puzzle_records: {slug,course,requires,title,icon,blurb,modes}
    Only published content should be passed in.
    """
    imported = [dict(s, source="imported") for s in subject_records]
    # an imported subject saved with order 0 asked to be shown first, above the built-in one
    first = [s for s in imported if s.get("order") == 0]
    subjects = first + [dict(BUILTIN_SUBJECT)] + [s for s in imported if s.get("order") != 0]
    subjects = ordered(subjects, subject_order)                 # a superuser's saved order wins
    known = {s["slug"] for s in subjects}
    courses = []
    for course in content.COURSES:
        courses.append(dict(course, subject=BUILTIN_SUBJECT["slug"], source="builtin"))
    lessons_by_course = {}
    for lesson in lesson_records:
        lessons_by_course.setdefault(lesson["course"], []).append(
            {"slug": lesson["slug"], "title": lesson["title"], "summary": lesson["summary"],
             "blocks": lesson["blocks"], "questions": lesson["questions"]})
    for record in course_records:
        if record["subject"] not in known or record["slug"] in {c["slug"] for c in courses}:
            continue                                         # orphaned or clashing: ignore rather than crash
        courses.append({"slug": record["slug"], "title": record["title"], "icon": record["icon"], "blurb": record["blurb"],
                        "lessons": lessons_by_course.get(record["slug"], []), "subject": record["subject"], "source": "imported"})
    position = {s["slug"]: i for i, s in enumerate(subjects)}
    course_rank = {slug: i for i, slug in enumerate(course_order)}
    keyed = [(position[c["subject"]], course_rank.get(c["slug"], len(course_rank) + i), c) for i, c in enumerate(courses)]
    courses = [c for _, _, c in sorted(keyed, key=lambda t: (t[0], t[1]))]   # subject first, then saved course order
    # a course with no lessons can't be taken; hide it from learners (and its puzzles with it)
    courses = [c for c in courses if c["lessons"]]
    course_slugs = {c["slug"] for c in courses}
    puzzle_list = [dict(p, source="builtin") for p in puzzles.PUZZLES]
    taken = {p["slug"] for p in puzzle_list}
    for record in puzzle_records:
        if record["course"] in course_slugs and record["slug"] not in taken:
            puzzle_list.append(_imported_puzzle(record))
    return Snapshot(subjects, courses, puzzle_list)


# --- loading from the database -------------------------------------------------------

_lock = threading.Lock()
_snapshot = None
_loaded_at = 0.0


def _load_from_db():
    from django.db import DatabaseError
    from .models import CustomCourse, CustomLesson, CustomPuzzle, CustomSubject

    subjects = list(CustomSubject.objects.filter(published=True).values("slug", "title", "icon", "blurb", "order"))
    visible_subjects = {s["slug"] for s in subjects} | {BUILTIN_SUBJECT["slug"]}
    courses = [c for c in CustomCourse.objects.filter(published=True).values("slug", "subject_slug", "title", "icon", "blurb")
               if c["subject_slug"] in visible_subjects]
    for c in courses:
        c["subject"] = c.pop("subject_slug")
    course_slugs = {c["slug"] for c in courses}
    lessons = [dict(l, course=l.pop("course__slug")) for l in
               CustomLesson.objects.filter(course__slug__in=course_slugs)
               .values("course__slug", "slug", "title", "summary", "blocks", "questions")]
    pz = [dict(p, course=p.pop("course__slug")) for p in
          CustomPuzzle.objects.filter(published=True, course__slug__in=course_slugs)
          .values("slug", "course__slug", "requires", "title", "icon", "blurb", "modes")]
    from .models import OrderOverride
    try:
        saved = list(OrderOverride.objects.order_by("position", "id").values_list("kind", "slug"))
    except DatabaseError:       # migration 0004 not applied yet: show the default order instead of crashing
        saved = []
    return build_snapshot(subjects, courses, lessons, pz,
                          subject_order=[slug for kind, slug in saved if kind == "subject"],
                          course_order=[slug for kind, slug in saved if kind == "course"])


def snapshot():
    global _snapshot, _loaded_at
    if _snapshot is None or time.monotonic() - _loaded_at > TTL_SECONDS:
        with _lock:
            if _snapshot is None or time.monotonic() - _loaded_at > TTL_SECONDS:
                _snapshot, _loaded_at = _load_from_db(), time.monotonic()
    return _snapshot


def invalidate():
    """Call after content changes so this process sees it immediately."""
    global _snapshot
    with _lock:
        _snapshot = None


def use_snapshot_for_tests(snap):
    global _snapshot, _loaded_at
    _snapshot, _loaded_at = snap, time.monotonic() + 10 ** 9


# --- the API the rest of the app uses -------------------------------------------------

def courses():
    return snapshot().courses


def subjects():
    """Subjects that have at least one course, each with its courses attached."""
    snap = snapshot()
    result = []
    for subject in snap.subjects:
        mine = [c for c in snap.courses if c["subject"] == subject["slug"]]
        if mine:
            result.append(dict(subject, courses=mine))
    return result


def get_course(slug):
    return snapshot().course_by_slug.get(slug)


def lesson_slugs(course):
    return [lesson["slug"] for lesson in course["lessons"]]


def get_lesson(course_slug, lesson_slug):
    course = get_course(course_slug)
    if course is None:
        return None, None
    for lesson in course["lessons"]:
        if lesson["slug"] == lesson_slug:
            return course, lesson
    return course, None


def total_lessons():
    return sum(len(c["lessons"]) for c in courses())


def all_puzzles():
    return snapshot().puzzles


def get_puzzle(slug):
    return snapshot().puzzle_by_slug.get(slug)


def puzzles_for_course(course_slug):
    return [p for p in all_puzzles() if p["course"] == course_slug]


def total_puzzles():
    return len(all_puzzles())


def get_variant(slug, mode):
    snap = snapshot()
    puzzle = snap.puzzle_by_slug.get(slug)
    if puzzle is None or mode not in puzzles.MODES:
        return None
    if puzzle["source"] == "builtin":
        return puzzles.get_variant(slug, mode)
    key = (slug, mode)
    if key not in snap.variants:
        snap.variants[key] = puzzle["build"](mode)
    return snap.variants[key]
