"""Database-aware helpers shared by the views."""
from collections import defaultdict

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from . import catalog, logic, puzzles, sharing
from .models import LessonProgress, PuzzleProgress, StreakLink, StudyDay


def completed_map(user):
    """{course_slug: {lesson_slug, ...}} for lessons the user has passed."""
    done = defaultdict(set)
    rows = LessonProgress.objects.filter(user=user, completed=True).values_list("course_slug", "lesson_slug")
    for course_slug, lesson_slug in rows:
        done[course_slug].add(lesson_slug)
    return done


def solved_puzzles(user):
    """{course_slug: {puzzle_slug, ...}}: a puzzle counts once it is solved on ANY difficulty."""
    solved = defaultdict(set)
    rows = PuzzleProgress.objects.filter(user=user, solved=True).values_list("puzzle_slug", flat=True).distinct()
    for slug in rows:
        puzzle = catalog.get_puzzle(slug)
        if puzzle:
            solved[puzzle["course"]].add(slug)
    return solved


def total_xp(user):
    rows = LessonProgress.objects.filter(user=user, completed=True).values_list("best_score", flat=True)
    lesson_xp = sum(logic.xp_for_lesson(True, score) for score in rows)
    puzzle_xp = sum(PuzzleProgress.objects.filter(user=user, solved=True).values_list("xp_awarded", flat=True))
    return lesson_xp + puzzle_xp


def _items(course_slug):
    """Everything in a course that counts towards its progress: lessons and puzzles."""
    course = catalog.get_course(course_slug)
    lessons = catalog.lesson_slugs(course) if course else []
    return lessons + ["puzzle:" + p["slug"] for p in catalog.puzzles_for_course(course_slug)]


def _done_items(course_slug, done, solved):
    return set(done[course_slug]) | {"puzzle:" + s for s in solved[course_slug]}


def puzzle_rows(user, course_slug=None):
    """What the puzzle pages need: lock state and per-difficulty status for each puzzle."""
    done = completed_map(user)
    progress = {}
    for row in PuzzleProgress.objects.filter(user=user):
        progress[(row.puzzle_slug, row.mode)] = row
    rows = []
    for puzzle in catalog.all_puzzles():
        if course_slug and puzzle["course"] != course_slug:
            continue
        course = catalog.get_course(puzzle["course"])
        lesson = next((l for l in course["lessons"] if l["slug"] == puzzle["requires"]), None)
        modes = []
        for mode in puzzles.MODES:
            row = progress.get((puzzle["slug"], mode))
            modes.append({"mode": mode, "label": puzzles.MODE_LABELS[mode], "solved": bool(row and row.solved),
                          "xp": row.xp_awarded if row and row.solved else logic.PUZZLE_BASE_XP[mode]})
        rows.append({
            "puzzle": puzzle, "course": course, "lesson": lesson, "modes": modes,
            "unlocked": lesson is None or puzzle["requires"] in done[puzzle["course"]],
            "solved_any": any(m["solved"] for m in modes),
            "solved_all": all(m["solved"] for m in modes),
        })
    return rows


def is_unlocked(user, puzzle):
    if not puzzle.get("requires"):
        return True
    return LessonProgress.objects.filter(
        user=user, course_slug=puzzle["course"], lesson_slug=puzzle["requires"], completed=True).exists()


def build_summary(user):
    done = completed_map(user)
    solved = solved_puzzles(user)
    courses = []
    lessons_done = 0
    sections = []
    for subject in catalog.subjects():
        section = []
        for course in subject["courses"]:
            slugs = catalog.lesson_slugs(course)
            lessons_done += len(done[course["slug"]] & set(slugs))
            count, total, percent = logic.course_progress(_items(course["slug"]), _done_items(course["slug"], done, solved))
            row = {
                "course": course, "done": count, "total": total, "percent": percent,
                "next_slug": logic.next_lesson_slug(slugs, done[course["slug"]]),
                "finished": count == total,
            }
            section.append(row)
            courses.append(row)
        sections.append({"subject": subject, "courses": section})
    xp = total_xp(user)
    level, into, need = logic.level_info(xp)
    days = set(StudyDay.objects.filter(user=user).values_list("date", flat=True))
    streak, studied_today = logic.learning_streak(days, timezone.localdate())
    return {
        "courses": courses, "sections": sections, "xp": xp, "level": level, "level_into": into, "level_need": need,
        "level_percent": round(into * 100 / need), "streak": streak, "studied_today": studied_today,
        "lessons_done": lessons_done, "lessons_total": catalog.total_lessons(),
        "puzzles_solved": sum(len(v) for v in solved.values()), "puzzles_total": catalog.total_puzzles(),
    }


def _counts_for(link, done, solved):
    """(completed, total) for a link: lessons plus puzzles, for one course or all of them."""
    if link.course_slug == "":
        slugs = [c["slug"] for c in catalog.courses()]
    elif catalog.get_course(link.course_slug) is not None:
        slugs = [link.course_slug]
    else:
        return 0, 0
    completed = total = 0
    for slug in slugs:
        items = _items(slug)
        total += len(items)
        completed += len(set(items) & _done_items(slug, done, solved))
    return completed, total


def sync_link(link, done=None, solved=None):
    """Send current progress for one link and record what happened. Never raises."""
    done = done if done is not None else completed_map(link.user)
    solved = solved if solved is not None else solved_puzzles(link.user)
    completed, total = _counts_for(link, done, solved)
    if total == 0:
        ok, message = False, "That course no longer exists."
    else:
        ok, message = sharing.send_progress(
            link.webhook_url, completed, total,
            allow_private=settings.CYBERPATH_ALLOW_PRIVATE_WEBHOOKS,
        )
    link.last_status = ("OK: " if ok else "Failed: ") + message
    link.last_status = link.last_status[:200]
    link.last_synced_at = timezone.now()
    link.save(update_fields=["last_status", "last_synced_at"])
    return ok, message


def sync_after_progress(user, course_slug):
    """Push progress to the links a new lesson or puzzle affects (that course's link and the all-courses link)."""
    done = completed_map(user)
    solved = solved_puzzles(user)
    results = []
    for link in StreakLink.objects.filter(user=user).filter(Q(course_slug="") | Q(course_slug=course_slug)):
        ok, message = sync_link(link, done, solved)
        course = catalog.get_course(link.course_slug) if link.course_slug else None
        label = course["title"] if course else "All courses"
        results.append({"label": label, "ok": ok, "message": message})
    return results
