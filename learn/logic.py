"""
Pure helpers for CyberPath: grading, XP, levels and the learning streak.

Nothing here imports Django, so it is easy to unit-test
(python -m unittest learn.tests).
"""
from datetime import timedelta

PASS_MARK = 70          # percent needed to complete a lesson
XP_PER_LESSON = 10
XP_PERFECT_BONUS = 5
XP_PER_LEVEL = 50


# ---------------------------------------------------------------------------
# Grading
# ---------------------------------------------------------------------------

def clean_answer(raw, option_count):
    """Turn whatever the browser sent into a sorted list of valid option indexes."""
    if not isinstance(raw, (list, tuple)):
        return []
    picked = set()
    for item in raw:
        if isinstance(item, bool) or not isinstance(item, int):
            continue
        if 0 <= item < option_count:
            picked.add(item)
    return sorted(picked)


def is_correct(question, raw_answer):
    """Is the answer right? Single = exactly the one correct option; multi = exactly the right set."""
    picked = clean_answer(raw_answer, len(question["options"]))
    return picked == sorted(question["correct"])


def grade_lesson(questions, answers):
    """
    Grade a whole quiz.

    answers: list with one entry (a list of picked option indexes) per question.
    Missing answers count as wrong, extra answers are ignored.
    Returns {"score": 0-100, "correct": n, "total": n, "results": [bool, ...]}
    """
    if not isinstance(answers, (list, tuple)):
        answers = []
    results = []
    for index, question in enumerate(questions):
        raw = answers[index] if index < len(answers) else []
        results.append(is_correct(question, raw))
    total = len(questions)
    correct = sum(results)
    score = round(correct * 100 / total) if total else 0
    return {"score": score, "correct": correct, "total": total, "results": results}


def passed(score):
    return score >= PASS_MARK


# ---------------------------------------------------------------------------
# XP and levels
# ---------------------------------------------------------------------------

def xp_for_lesson(completed, best_score):
    """XP a single lesson is worth: 10 for completing it, +5 for a perfect score."""
    if not completed:
        return 0
    return XP_PER_LESSON + (XP_PERFECT_BONUS if best_score >= 100 else 0)


def level_info(xp):
    """Returns (level, xp_into_level, xp_needed_for_next_level)."""
    level = xp // XP_PER_LEVEL + 1
    return level, xp % XP_PER_LEVEL, XP_PER_LEVEL


# ---------------------------------------------------------------------------
# Learning streak (days in a row with a lesson passed)
# ---------------------------------------------------------------------------

def learning_streak(days, today):
    """
    Consecutive days with a passed lesson, ending today or yesterday.
    Returns (current_streak, studied_today).
    """
    days = {d for d in days if d <= today}
    studied_today = today in days
    day = today if studied_today else today - timedelta(days=1)
    count = 0
    while day in days:
        count += 1
        day -= timedelta(days=1)
    return count, studied_today


# ---------------------------------------------------------------------------
# Course progress
# ---------------------------------------------------------------------------

def course_progress(lesson_slugs, completed_slugs):
    """Returns (done, total, percent) for one course."""
    total = len(lesson_slugs)
    done = sum(1 for slug in lesson_slugs if slug in completed_slugs)
    percent = round(done * 100 / total) if total else 0
    return done, total, percent


def next_lesson_slug(lesson_slugs, completed_slugs):
    """First lesson not completed yet, or None when the course is finished."""
    for slug in lesson_slugs:
        if slug not in completed_slugs:
            return slug
    return None


# ---------------------------------------------------------------------------
# Terminal puzzles
# ---------------------------------------------------------------------------

PUZZLE_BASE_XP = {"easy": 10, "normal": 20, "hard": 35}


def puzzle_xp(mode, hints_used):
    """XP for solving a puzzle mode. Each hint costs about a sixth, but never more than half is lost."""
    base = PUZZLE_BASE_XP.get(mode, 0)
    cost = max(1, base // 6)
    return max(base // 2, base - cost * max(0, int(hints_used)))
