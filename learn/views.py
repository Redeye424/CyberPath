import json
from functools import wraps
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError, transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import catalog, content, content_store, importer, logic, puzzles, terminal
from .forms import ConnectionForm, SignupForm
from .models import LessonProgress, OrderOverride, PuzzleProgress, StreakLink, StudyDay
from .services import (build_summary, is_unlocked, puzzle_rows, sync_after_progress,
                       sync_link)

MAX_JSON_BYTES = 10_000


# --- pages ---------------------------------------------------------------------

def signup(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect("home")
    return render(request, "registration/signup.html", {"form": form})


def home(request):
    if not request.user.is_authenticated:
        return render(request, "landing.html", {"subjects": catalog.subjects(), "courses": catalog.courses(), "lesson_total": catalog.total_lessons(), "puzzle_total": catalog.total_puzzles()})
    return render(request, "home.html", build_summary(request.user))


@login_required
def course_detail(request, course_slug):
    course = catalog.get_course(course_slug)
    if course is None:
        raise Http404
    rows = {r.lesson_slug: r for r in LessonProgress.objects.filter(user=request.user, course_slug=course_slug)}
    lessons = []
    done_slugs = set()
    for item in course["lessons"]:
        row = rows.get(item["slug"])
        completed = bool(row and row.completed)
        if completed:
            done_slugs.add(item["slug"])
        lessons.append({"lesson": item, "completed": completed, "best_score": row.best_score if row else None})
    slugs = catalog.lesson_slugs(course)
    summary = next(r for r in build_summary(request.user)["courses"] if r["course"]["slug"] == course_slug)
    next_slug = logic.next_lesson_slug(slugs, done_slugs)
    return render(request, "course.html", {
        "course": course, "lessons": lessons, "done": summary["done"], "total": summary["total"],
        "percent": summary["percent"], "next_slug": next_slug, "puzzles": puzzle_rows(request.user, course_slug),
    })


@login_required
def lesson_detail(request, course_slug, lesson_slug):
    course, lesson = catalog.get_lesson(course_slug, lesson_slug)
    if course is None or lesson is None:
        raise Http404
    slugs = catalog.lesson_slugs(course)
    position = slugs.index(lesson_slug)
    row = LessonProgress.objects.filter(user=request.user, course_slug=course_slug, lesson_slug=lesson_slug).first()
    # The browser only ever receives prompts and options. Answers stay on the server.
    quiz = {
        "course": course_slug,
        "lesson": lesson_slug,
        "passMark": logic.PASS_MARK,
        "questions": [{"type": q["type"], "prompt": q["prompt"], "options": q["options"]} for q in lesson["questions"]],
        "courseUrl": "/course/%s/" % course_slug,
        "nextUrl": "/course/%s/%s/" % (course_slug, slugs[position + 1]) if position + 1 < len(slugs) else "",
    }
    return render(request, "lesson.html", {
        "course": course, "lesson": lesson, "quiz": quiz, "number": position + 1, "count": len(slugs),
        "previous_slug": slugs[position - 1] if position else None,
        "completed": bool(row and row.completed), "best_score": row.best_score if row else None,
    })


@login_required
def password_tool(request):
    return render(request, "password_tool.html")


# --- terminal puzzles ----------------------------------------------------------

@login_required
def puzzle_list(request):
    return render(request, "puzzles.html", {"rows": puzzle_rows(request.user)})


@login_required
def puzzle_detail(request, puzzle_slug):
    puzzle = catalog.get_puzzle(puzzle_slug)
    if puzzle is None:
        raise Http404
    if not is_unlocked(request.user, puzzle):
        course = catalog.get_course(puzzle["course"])
        lesson = next(l for l in course["lessons"] if l["slug"] == puzzle["requires"])
        messages.info(request, "Finish the lesson \u201c%s\u201d to unlock the puzzle \u201c%s\u201d." % (lesson["title"], puzzle["title"]))
        return redirect("lesson", course_slug=course["slug"], lesson_slug=lesson["slug"])

    rows = {r.mode: r for r in PuzzleProgress.objects.filter(user=request.user, puzzle_slug=puzzle_slug)}
    solved = {mode: bool(rows.get(mode) and rows[mode].solved) for mode in puzzles.MODES}
    mode = request.GET.get("mode")
    if mode not in puzzles.MODES:
        mode = next((m for m in puzzles.MODES if not solved[m]), "hard")
    variant = catalog.get_variant(puzzle_slug, mode)
    row = rows.get(mode)
    hints_used = row.hints_used if row else 0
    base = reverse("puzzle", args=[puzzle_slug])
    later = [m for m in puzzles.MODES[puzzles.MODES.index(mode) + 1:] if not solved[m]]
    tabs = [{"mode": m, "label": puzzles.MODE_LABELS[m], "url": "%s?mode=%s" % (base, m),
             "solved": solved[m], "current": m == mode, "xp": logic.PUZZLE_BASE_XP[m]} for m in puzzles.MODES]
    data = {
        "puzzle": puzzle_slug, "mode": mode, "home": terminal.HOME, "solved": solved[mode],
        "hints": variant["hints"][:hints_used], "hintsUsed": hints_used, "totalHints": len(variant["hints"]),
        "xpNow": logic.puzzle_xp(mode, hints_used), "xpNext": logic.puzzle_xp(mode, hints_used + 1),
        "nextUrl": "%s?mode=%s" % (base, later[0]) if later else "", "listUrl": reverse("puzzles"),
    }
    return render(request, "puzzle.html", {
        "puzzle": puzzle, "course": catalog.get_course(puzzle["course"]), "variant": variant, "tabs": tabs,
        "mode": mode, "mode_label": puzzles.MODE_LABELS[mode], "data": data, "solved": solved[mode],
    })


# --- connections (sharing progress with Streak) -----------------------------------

@login_required
def connections(request):
    form = ConnectionForm()
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "add":
            form = ConnectionForm(request.POST)
            existing = StreakLink.objects.filter(user=request.user)
            if form.is_valid():
                slug = form.cleaned_data["course"]
                is_update = existing.filter(course_slug=slug).exists()
                if not is_update and existing.count() >= settings.CYBERPATH_MAX_CONNECTIONS:
                    messages.error(request, "You've reached the limit of %d connections." % settings.CYBERPATH_MAX_CONNECTIONS)
                else:
                    link, _ = StreakLink.objects.update_or_create(
                        user=request.user, course_slug=slug,
                        defaults={"webhook_url": form.cleaned_data["webhook_url"], "last_status": "", "last_synced_at": None},
                    )
                    ok, message = sync_link(link)
                    (messages.success if ok else messages.warning)(
                        request, ("Connected. " if ok else "Saved, but the first share failed. ") + message)
                    return redirect("connections")
        elif action in {"delete", "sync"}:
            link = get_object_or_404(StreakLink, pk=_int(request.POST.get("id")), user=request.user)
            if action == "delete":
                link.delete()
                messages.success(request, "Connection removed.")
            else:
                ok, message = sync_link(link)
                (messages.success if ok else messages.warning)(request, message)
            return redirect("connections")
    links = []
    for link in StreakLink.objects.filter(user=request.user).order_by("course_slug"):
        course = catalog.get_course(link.course_slug) if link.course_slug else None
        links.append({"link": link, "label": "All courses" if not link.course_slug else (course["title"] if course else "Removed course")})
    return render(request, "connections.html", {
        "form": form, "links": links, "allow_private": settings.CYBERPATH_ALLOW_PRIVATE_WEBHOOKS,
    })


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


# --- JSON API -------------------------------------------------------------------

def api_view(view):
    """POST only, login required (401 JSON instead of a redirect), small JSON body."""
    @wraps(view)
    @require_POST
    def wrapper(request):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "Please log in again."}, status=401)
        if len(request.body) > MAX_JSON_BYTES:
            return JsonResponse({"error": "Request too large."}, status=413)
        try:
            data = json.loads(request.body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({"error": "Bad request."}, status=400)
        if not isinstance(data, dict):
            return JsonResponse({"error": "Bad request."}, status=400)
        return view(request, data)
    return wrapper


def _find_lesson(data):
    course, lesson = catalog.get_lesson(str(data.get("course", "")), str(data.get("lesson", "")))
    return course, lesson


@api_view
def api_check(request, data):
    """Check one answer. Tells the learner if they're right and why, never the answer key."""
    course, lesson = _find_lesson(data)
    index = data.get("index")
    if lesson is None or isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(lesson["questions"]):
        return JsonResponse({"error": "Unknown question."}, status=400)
    question = lesson["questions"][index]
    return JsonResponse({"correct": logic.is_correct(question, data.get("answer")), "explanation": question["explanation"]})


@api_view
def api_finish(request, data):
    """Grade the whole lesson on the server, save progress, then share it if a lesson was newly completed."""
    course, lesson = _find_lesson(data)
    if lesson is None:
        return JsonResponse({"error": "Unknown lesson."}, status=400)
    grade = logic.grade_lesson(lesson["questions"], data.get("answers"))
    did_pass = logic.passed(grade["score"])
    today = timezone.localdate()
    user = request.user

    with transaction.atomic():
        progress, _ = LessonProgress.objects.select_for_update().get_or_create(
            user=user, course_slug=course["slug"], lesson_slug=lesson["slug"])
        xp_before = logic.xp_for_lesson(progress.completed, progress.best_score)
        newly_completed = did_pass and not progress.completed
        progress.attempts += 1
        progress.best_score = max(progress.best_score, grade["score"])
        if newly_completed:
            progress.completed = True
            progress.first_completed_at = timezone.now()
        progress.save()
        xp_gained = logic.xp_for_lesson(progress.completed, progress.best_score) - xp_before
        if did_pass:
            StudyDay.objects.get_or_create(user=user, date=today)

    shared = sync_after_progress(user, course["slug"]) if newly_completed else []

    summary = build_summary(user)
    course_row = next(c for c in summary["courses"] if c["course"]["slug"] == course["slug"])
    return JsonResponse({
        "score": grade["score"], "correct": grade["correct"], "total": grade["total"],
        "results": grade["results"], "passed": did_pass, "newlyCompleted": newly_completed,
        "xpGained": xp_gained, "xp": summary["xp"], "level": summary["level"],
        "streak": summary["streak"], "coursePercent": course_row["percent"],
        "courseFinished": course_row["finished"], "shared": shared,
    })


# --- terminal puzzle API ----------------------------------------------------------

def _puzzle_request(request, data):
    """Return (puzzle, mode, variant, error_response) for a puzzle API call."""
    slug, mode = data.get("puzzle"), data.get("mode")
    if not isinstance(slug, str) or not isinstance(mode, str):
        return None, None, None, JsonResponse({"error": "Unknown puzzle."}, status=400)
    puzzle, variant = catalog.get_puzzle(slug), catalog.get_variant(slug, mode)
    if puzzle is None or variant is None:
        return None, None, None, JsonResponse({"error": "Unknown puzzle."}, status=400)
    if not is_unlocked(request.user, puzzle):
        return None, None, None, JsonResponse({"error": "Finish the matching lesson first."}, status=403)
    return puzzle, mode, variant, None


@api_view
def api_terminal(request, data):
    """Run one command in the simulated shell. Stateless: the browser sends its current folder."""
    puzzle, mode, variant, error = _puzzle_request(request, data)
    if error:
        return error
    command, cwd = data.get("command"), data.get("cwd", terminal.HOME)
    if not isinstance(command, str) or not isinstance(cwd, str):
        return JsonResponse({"error": "Bad request."}, status=400)
    result = terminal.run(variant["fs"], variant["hosts"], cwd[:200], command, variant.get("devices") or {})
    return JsonResponse({"output": result.output, "cwd": result.cwd, "clear": result.clear})


@api_view
def api_puzzle_hint(request, data):
    """Reveal the next hint. Each hint costs a little of the XP the puzzle will pay out."""
    puzzle, mode, variant, error = _puzzle_request(request, data)
    if error:
        return error
    with transaction.atomic():
        row, _ = PuzzleProgress.objects.select_for_update().get_or_create(
            user=request.user, puzzle_slug=puzzle["slug"], mode=mode)
        if row.hints_used >= len(variant["hints"]):
            return JsonResponse({"hint": None, "hintsUsed": row.hints_used, "error": "No more hints."})
        hint = variant["hints"][row.hints_used]
        row.hints_used += 1
        row.save(update_fields=["hints_used", "updated_at"])
    return JsonResponse({
        "hint": hint, "hintsUsed": row.hints_used, "totalHints": len(variant["hints"]),
        "xpNow": logic.puzzle_xp(mode, row.hints_used), "xpNext": logic.puzzle_xp(mode, row.hints_used + 1),
    })


@api_view
def api_puzzle_submit(request, data):
    """Check an answer on the server. XP is paid once per difficulty, minus a little per hint used."""
    puzzle, mode, variant, error = _puzzle_request(request, data)
    if error:
        return error
    answer = data.get("answer")
    if not isinstance(answer, str):
        return JsonResponse({"error": "Type an answer first."}, status=400)
    correct = puzzles.check_answer(variant, answer)
    user, newly_solved, first_for_puzzle, xp_gained = request.user, False, False, 0
    with transaction.atomic():
        row, _ = PuzzleProgress.objects.select_for_update().get_or_create(
            user=user, puzzle_slug=puzzle["slug"], mode=mode)
        row.attempts += 1
        already = row.solved
        if correct and not already:
            first_for_puzzle = not PuzzleProgress.objects.filter(
                user=user, puzzle_slug=puzzle["slug"], solved=True).exists()
            xp_gained = logic.puzzle_xp(mode, row.hints_used)
            row.solved, row.xp_awarded, row.solved_at = True, xp_gained, timezone.now()
            newly_solved = True
            StudyDay.objects.get_or_create(user=user, date=timezone.localdate())
        row.save()
    if not correct:
        return JsonResponse({"correct": False})

    shared = sync_after_progress(user, puzzle["course"]) if first_for_puzzle else []
    summary = build_summary(user)
    course_row = next(c for c in summary["courses"] if c["course"]["slug"] == puzzle["course"])
    solved_modes = set(PuzzleProgress.objects.filter(user=user, puzzle_slug=puzzle["slug"], solved=True)
                       .values_list("mode", flat=True))
    next_mode = next((m for m in puzzles.MODES if m not in solved_modes), None)
    return JsonResponse({
        "correct": True, "alreadySolved": already, "newlySolved": newly_solved, "xpGained": xp_gained,
        "xp": summary["xp"], "level": summary["level"], "streak": summary["streak"],
        "coursePercent": course_row["percent"], "nextMode": next_mode, "shared": shared,
    })


# --- manage area (superusers only) -----------------------------------------------------

def superuser_required(view):
    """Anonymous -> login page; logged in but not a superuser -> 403."""
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


SAMPLES_DIR = Path(__file__).resolve().parent / "samples"
SAMPLE_PATH = SAMPLES_DIR / "python_basics.json"

# Ready-made packs shipped with the site. Only these fixed names can be installed from the button.
STARTER_PACKS = [
    {"key": "terminal_basics", "file": "terminal_basics.json", "title": "Terminal Basics (start here)",
     "blurb": "For complete beginners: what a terminal is, files and folders, reading help, grep, pipes, hashes and base64. "
              "1 course, 7 lessons, 4 puzzles."},
    {"key": "hardware_connectivity", "file": "hardware_connectivity.json", "title": "Hardware & Connectivity",
     "blurb": "Signals, serial, I2C, USB and packets, laptop screens (EDID, DDC/CI), and safely probing simulated devices. "
              "3 courses, 16 lessons, 9 puzzles."},
]


def _read_pack(pack):
    """Validate a starter pack. Returns (clean, errors)."""
    data = importer.parse((SAMPLES_DIR / pack["file"]).read_bytes())
    clean, errors, _warnings, _counts = importer.validate(
        data,
        builtin_course_slugs={c["slug"] for c in content.COURSES},
        builtin_puzzle_slugs={p["slug"] for p in puzzles.PUZZLES},
        builtin_subject_slugs={catalog.BUILTIN_SUBJECT["slug"]},
    )
    return clean, errors


@superuser_required
def manage_home(request):
    return render(request, "manage.html", {
        "groups": content_store.overview(),
        "builtin_courses": [c for c in catalog.courses() if c["source"] == "builtin"],
        "builtin_puzzles": [p for p in catalog.all_puzzles() if p["source"] == "builtin"],
        "user_count": User.objects.count(),
    })


@superuser_required
def manage_order(request):
    """Reorder sections and the courses inside them (built-in ones too). Each click moves one step."""
    if request.method == "POST":
        op = request.POST.get("op", "")
        try:
            OrderOverride.objects.exists()
        except DatabaseError:
            messages.error(request, "Run `python manage.py migrate` first (migration 0004_orderoverride), then try again.")
            return redirect("manage_order")
        if op == "reset":
            OrderOverride.objects.all().delete()
            catalog.invalidate()
            messages.success(request, "Back to the default order.")
            return redirect("manage_order")
        kind = request.POST.get("kind", "")
        slug = request.POST.get("slug", "")
        direction = request.POST.get("direction", "")
        shown = catalog.subjects()
        if kind == "subject":
            current = [s["slug"] for s in shown]
            scope = current
        elif kind == "course":
            owner = next((s for s in shown if any(c["slug"] == slug for c in s["courses"])), None)
            scope = [c["slug"] for c in owner["courses"]] if owner else []
        else:
            scope = []
        if slug in scope and direction in ("up", "down"):
            new_order = catalog.move(scope, slug, direction)
            with transaction.atomic():
                OrderOverride.objects.filter(kind=kind, slug__in=scope).delete()
                OrderOverride.objects.bulk_create(
                    [OrderOverride(kind=kind, slug=s, position=i) for i, s in enumerate(new_order)])
            catalog.invalidate()
        return redirect("manage_order")
    try:
        saved_rows = OrderOverride.objects.count()
        ready = True
    except DatabaseError:
        saved_rows, ready = 0, False
    return render(request, "manage_order.html", {"subjects": catalog.subjects(), "ready": ready, "saved_rows": saved_rows})


@superuser_required
@require_POST
def manage_install_pack(request):
    pack = next((p for p in STARTER_PACKS if p["key"] == request.POST.get("pack")), None)
    if pack is None:
        messages.error(request, "Unknown starter pack.")
        return redirect("manage_import")
    update = bool(request.POST.get("update"))
    try:
        clean, errors = _read_pack(pack)
        if not errors:
            errors, _ = content_store.check_conflicts(clean, update)
    except (importer.BundleError, OSError) as error:
        errors = [str(error)]
    if errors:
        messages.error(request, "Couldn't install %s: %s" % (pack["title"], " ".join(errors[:3])))
        return redirect("manage_import")
    counts = content_store.apply_bundle(clean, update)
    if counts["skipped"] and not update:
        messages.success(request, "%s was already installed, so nothing changed. Use 'Update' to refresh it." % pack["title"])
    else:
        messages.success(request, "Installed %s: %d course(s), %d lesson(s), %d puzzle(s)." % (
            pack["title"], counts["courses"], counts["lessons"], counts["puzzles"]))
    return redirect("manage")


@superuser_required
def manage_import(request):
    context = {"report": None, "packs": STARTER_PACKS}
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "check":
            context["report"] = _check_upload(request)
        elif action == "import":
            pending = request.session.pop("pending_import", None)
            if not pending:
                messages.error(request, "That import expired. Upload the file again.")
                return redirect("manage_import")
            errors, _ = content_store.check_conflicts(pending["clean"], pending["overwrite"])
            if errors:
                messages.error(request, " ".join(errors))
                return redirect("manage_import")
            counts = content_store.apply_bundle(pending["clean"], pending["overwrite"])
            messages.success(request, "Imported: %(subjects)d subject(s), %(courses)d course(s), %(lessons)d lesson(s), "
                                      "%(puzzles)d puzzle(s). %(skipped)d course(s) skipped because they already existed." % counts)
            return redirect("manage")
    return render(request, "manage_import.html", context)


def _check_upload(request):
    """Validate an uploaded bundle without saving it. Returns what the page should show."""
    upload = request.FILES.get("bundle")
    overwrite = bool(request.POST.get("overwrite"))
    if upload is None:
        return {"fatal": "Choose a .json file first."}
    if upload.size > importer.MAX_BYTES:
        return {"fatal": "That file is larger than %d KB." % (importer.MAX_BYTES // 1000)}
    try:
        data = importer.parse(upload.read())
    except importer.BundleError as error:
        return {"fatal": str(error)}
    clean, errors, warnings, counts = importer.validate(
        data,
        builtin_course_slugs={c["slug"] for c in content.COURSES},
        builtin_puzzle_slugs={p["slug"] for p in puzzles.PUZZLES},
        builtin_subject_slugs={catalog.BUILTIN_SUBJECT["slug"]},
    )
    plan = []
    if not errors:
        conflict_errors, plan = content_store.check_conflicts(clean, overwrite)
        errors.extend(conflict_errors)
    report = {"errors": errors, "warnings": warnings, "counts": counts, "plan": plan, "overwrite": overwrite,
              "filename": upload.name}
    if not errors:
        request.session["pending_import"] = {"clean": clean, "overwrite": overwrite}
    else:
        request.session.pop("pending_import", None)
    return report


@superuser_required
def manage_format(request):
    return render(request, "manage_format.html", {"sample": SAMPLE_PATH.read_text(encoding="utf-8")})


@superuser_required
def manage_example(request):
    response = HttpResponse(SAMPLE_PATH.read_bytes(), content_type="application/json")
    response["Content-Disposition"] = 'attachment; filename="example-bundle.json"'
    return response


@superuser_required
def manage_export(request):
    body = json.dumps(content_store.export_bundle(), indent=2, ensure_ascii=False)
    response = HttpResponse(body, content_type="application/json; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="cyberpath-content.json"'
    return response


@superuser_required
@require_POST
def manage_action(request):
    message = content_store.act(request.POST.get("kind", ""), request.POST.get("slug", ""), request.POST.get("op", ""))
    if message:
        messages.success(request, message)
    else:
        messages.error(request, "Couldn't find that item.")
    return redirect("manage")
