"""
Validation for content bundles that superusers import (courses, lessons, quizzes, puzzles and whole
new subjects). Pure Python: no Django, so it is unit-testable and also used by the manage_content command.

A bundle is JSON:

{
  "format": "cyberpath-bundle", "version": 1,
  "subjects": [{
    "slug": "python-basics", "title": "Python Basics", "icon": "🐍", "blurb": "…",
    "courses": [{
      "slug": "python-first-steps", "title": "…", "icon": "…", "blurb": "…",
      "lessons": [{ "slug": "…", "title": "…", "summary": "…",
                    "blocks": [{"type": "p", "text": "…"}, {"type": "ul", "items": ["…"]},
                               {"type": "code", "text": "…"}, {"type": "tip", "text": "…"}, {"type": "warn", "text": "…"}],
                    "questions": [{"type": "single", "prompt": "…", "options": ["…", "…"], "correct": 0, "explanation": "…"}] }],
      "puzzles": [{ "slug": "…", "title": "…", "icon": "…", "blurb": "…", "requires": "<lesson slug, optional>",
                    "story": "…", "goal": "…", "files": {"a/b.txt": "…"}, "hosts": {"10.0.0.1": [[22, "ssh", "OpenSSH 8.9"]]},
                    "answers": ["…"], "hints": ["…"], "solution": ["cat a/b.txt"],
                    "modes": {"easy": {…overrides…}, "normal": {…}, "hard": {…}} }]
    }]
  }]
}

Everything on a puzzle except slug/title/icon/blurb/requires/modes is the *base*; each of easy/normal/hard
starts from the base and overrides only what differs. ("files", "hosts" and "devices" merge key by key; null deletes a key.)
"""
import json
import re

from . import puzzles, terminal

FORMAT = "cyberpath-bundle"
VERSION = 1
MAX_BYTES = 1_000_000

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
PATH_RE = re.compile(r"^[A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-]+)*$")
BLOCK_TYPES = ("p", "ul", "code", "tip", "warn")
MODE_FIELDS = ("story", "goal", "files", "hosts", "devices", "answers", "hints", "solution")
MAX_ERRORS = 40

LIMITS = {"subjects": 10, "courses": 50, "lessons": 60, "puzzles": 30, "questions": 20, "blocks": 40,
          "options": 8, "files": 60, "file_bytes": 50_000, "total_file_bytes": 400_000, "hosts": 64,
          "answers": 10, "hints": 5, "solution": 12}


class BundleError(Exception):
    """The file couldn't be read as a bundle at all."""


def parse(raw):
    """bytes/str -> python data, or BundleError."""
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    if len(raw) > MAX_BYTES:
        raise BundleError("That file is larger than %d KB." % (MAX_BYTES // 1000))
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise BundleError("That isn't valid JSON. Check for a missing comma, quote or bracket.")
    if not isinstance(data, dict):
        raise BundleError("The top level of the file must be a JSON object { ... }.")
    return data


class _Checker:
    def __init__(self):
        self.errors, self.warnings = [], []

    def error(self, where, message):
        if len(self.errors) < MAX_ERRORS:
            self.errors.append("%s: %s" % (where, message))
        elif len(self.errors) == MAX_ERRORS:
            self.errors.append("…and more problems. Fix these first.")

    def warn(self, where, message):
        if len(self.warnings) < 30:
            self.warnings.append("%s: %s" % (where, message))

    # -- small typed getters -------------------------------------------------------
    def text(self, obj, key, where, max_len, required=True, default=""):
        value = obj.get(key, None)
        if value is None:
            if required:
                self.error(where, "'%s' is required." % key)
            return default
        if not isinstance(value, str) or (required and not value.strip()):
            self.error(where, "'%s' must be %s." % (key, "non-empty text" if required else "text"))
            return default
        if len(value) > max_len:
            self.error(where, "'%s' is too long (max %d characters)." % (key, max_len))
            return default
        return value.strip() if key not in ("text",) else value

    def slug(self, obj, key, where):
        value = obj.get(key)
        if not isinstance(value, str) or not SLUG_RE.match(value) or len(value) > 50:
            self.error(where, "'%s' must be lowercase letters, digits and single hyphens, up to 50 characters (like my-course-1)." % key)
            return ""
        return value

    def items(self, obj, key, where, limit, required=True):
        value = obj.get(key)
        if value is None:
            if required:
                self.error(where, "'%s' is required." % key)
            return []
        if not isinstance(value, list):
            self.error(where, "'%s' must be a list [ ... ]." % key)
            return []
        if required and not value:
            self.error(where, "'%s' can't be empty." % key)
        if len(value) > limit:
            self.error(where, "'%s' has too many entries (max %d)." % (key, limit))
            return value[:limit]
        return value


def _unknown_keys(chk, obj, allowed, where):
    for key in obj:
        if key not in allowed:
            chk.warn(where, "unknown field '%s' was ignored." % key)


def _validate_question(chk, q, where):
    if not isinstance(q, dict):
        chk.error(where, "each question must be an object.")
        return None
    kind = q.get("type", "single")
    if kind not in ("single", "multi"):
        chk.error(where, "'type' must be \"single\" or \"multi\".")
    prompt = chk.text(q, "prompt", where, 500)
    explanation = chk.text(q, "explanation", where, 1000)
    options = chk.items(q, "options", where, LIMITS["options"])
    if len(options) < 2:
        chk.error(where, "needs at least 2 options.")
    if not all(isinstance(o, str) and o.strip() and len(o) <= 200 for o in options):
        chk.error(where, "every option must be non-empty text of at most 200 characters.")
        options = []
    options = [o.strip() for o in options]
    if len(set(options)) != len(options):
        chk.error(where, "options must all be different.")
    correct = q.get("correct")
    if isinstance(correct, int) and not isinstance(correct, bool):
        correct = [correct]
    if (not isinstance(correct, list) or not correct
            or not all(isinstance(i, int) and not isinstance(i, bool) and 0 <= i < len(options) for i in correct)):
        chk.error(where, "'correct' must be the number (starting at 0) of the right option, or a list of them.")
        correct = []
    correct = sorted(set(correct))
    if kind == "single" and len(correct) > 1:
        chk.error(where, "a \"single\" question has exactly one correct option (use \"multi\" for several).")
    if kind == "multi" and options and len(correct) >= len(options):
        chk.error(where, "a \"multi\" question can't have every option correct.")
    return {"type": kind, "prompt": prompt, "options": options, "correct": correct, "explanation": explanation}


def _validate_block(chk, b, where):
    if not isinstance(b, dict) or b.get("type") not in BLOCK_TYPES:
        chk.error(where, "each block needs a 'type' of one of: %s." % ", ".join(BLOCK_TYPES))
        return None
    if b["type"] == "ul":
        items = chk.items(b, "items", where, 20)
        if not all(isinstance(i, str) and i.strip() and len(i) <= 500 for i in items):
            chk.error(where, "every list item must be non-empty text (max 500 characters).")
            items = []
        return {"type": "ul", "items": [i.strip() for i in items]}
    return {"type": b["type"], "text": chk.text(b, "text", where, 3000)}


def _validate_lesson(chk, lesson, where):
    if not isinstance(lesson, dict):
        chk.error(where, "each lesson must be an object.")
        return None
    out = {
        "slug": chk.slug(lesson, "slug", where),
        "title": chk.text(lesson, "title", where, 150),
        "summary": chk.text(lesson, "summary", where, 300),
        "blocks": [], "questions": [],
    }
    for n, block in enumerate(chk.items(lesson, "blocks", where, LIMITS["blocks"])):
        clean = _validate_block(chk, block, "%s.blocks[%d]" % (where, n))
        if clean:
            out["blocks"].append(clean)
    for n, question in enumerate(chk.items(lesson, "questions", where, LIMITS["questions"])):
        clean = _validate_question(chk, question, "%s.questions[%d]" % (where, n))
        if clean:
            out["questions"].append(clean)
    return out


def _merge(base, override):
    merged = {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v) for k, v in base.items()}
    for key, value in (override or {}).items():
        if key in ("files", "hosts", "devices") and isinstance(value, dict):
            current = merged.get(key) if isinstance(merged.get(key), dict) else {}
            for k, v in value.items():
                if v is None:
                    current.pop(k, None)
                else:
                    current[k] = v
            merged[key] = current
        else:
            merged[key] = value
    return merged


BAUDS = (300, 1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200, 230400, 460800, 921600)
DEVICE_NAME_RE = re.compile(r"^[A-Za-z0-9_./-]{1,40}$")
HEX2_RE = re.compile(r"^[0-9A-Fa-f]{2}$")


def _validate_devices(chk, devices, where):
    """Simulated serial devices: {"/dev/ttyUSB0": {label, link, baud, header, checksum, commands, risky}}."""
    if not isinstance(devices, dict) or len(devices) > 5:
        chk.error(where, "'devices' must be an object with at most 5 devices.")
        return {}
    clean = {}
    for name, spec in devices.items():
        here = "%s device %r" % (where, name)
        if not isinstance(name, str) or not DEVICE_NAME_RE.match(name) or not isinstance(spec, dict):
            chk.error(where, "device names use letters, digits and _ . / - (max 40), and each device must be an object.")
            continue
        label = spec.get("label", "serial device")
        header = terminal.parse_hex(spec.get("header", "")) if isinstance(spec.get("header"), str) else None
        commands_in = spec.get("commands")
        risky_in = spec.get("risky") or []
        if not isinstance(label, str) or len(label) > 200:
            chk.error(here, "'label' must be text of at most 200 characters.")
        elif spec.get("link", "uart") != "uart":
            chk.error(here, "only \"link\": \"uart\" is supported.")
        elif isinstance(spec.get("baud"), bool) or spec.get("baud") not in BAUDS:
            chk.error(here, "'baud' must be one of %s." % ", ".join(map(str, BAUDS)))
        elif header is None or not 1 <= len(header) <= 4:
            chk.error(here, "'header' must be 1 to 4 bytes of hex, like \"AA 55\".")
        elif spec.get("checksum") not in ("xor", "sum", "neg"):
            chk.error(here, "'checksum' must be xor, sum or neg.")
        elif not isinstance(commands_in, dict) or not 1 <= len(commands_in) <= 64:
            chk.error(here, "'commands' must be an object with 1 to 64 commands keyed by two hex digits.")
        elif not isinstance(risky_in, list) or len(risky_in) > 20 or not all(isinstance(r, str) and HEX2_RE.match(r) for r in risky_in):
            chk.error(here, "'risky' must be a list of up to 20 two-digit hex command codes.")
        else:
            commands, ok = {}, True
            for code, cmd in commands_in.items():
                reply = terminal.parse_hex(cmd.get("reply", "")) if isinstance(cmd, dict) and isinstance(cmd.get("reply", ""), str) else None
                reply = b"" if isinstance(cmd, dict) and cmd.get("reply", "") == "" else reply
                plen = cmd.get("payload_len", 0) if isinstance(cmd, dict) else None
                if not (isinstance(code, str) and HEX2_RE.match(code) and isinstance(cmd, dict) and reply is not None and len(reply) <= 32
                        and isinstance(plen, int) and not isinstance(plen, bool) and 0 <= plen <= 16
                        and isinstance(cmd.get("name", ""), str) and len(cmd.get("name", "")) <= 40):
                    chk.error(here, "command %r needs a two-digit hex key, payload_len 0-16, a hex reply (max 32 bytes) and a short name." % (code,))
                    ok = False
                    break
                commands[code.upper()] = {"name": cmd.get("name", ""), "payload_len": plen, "reply": terminal.hex_bytes(reply)}
            if ok:
                clean[name] = {"label": label, "link": "uart", "baud": spec["baud"], "header": terminal.hex_bytes(header),
                               "checksum": spec["checksum"], "commands": commands, "risky": sorted(r.upper() for r in risky_in)}
    return clean


def _validate_mode(chk, data, where, title):
    story = chk.text(data, "story", where, 1500)
    goal = chk.text(data, "goal", where, 500)
    files = data.get("files") or {}
    hosts = data.get("hosts") or {}
    devices = data.get("devices") or {}
    answers = chk.items(data, "answers", where, LIMITS["answers"])
    hints = chk.items(data, "hints", where, LIMITS["hints"], required=False)
    solution = chk.items(data, "solution", where, LIMITS["solution"], required=False)

    clean_files, total = {}, 0
    if not isinstance(files, dict) or len(files) > LIMITS["files"]:
        chk.error(where, "'files' must be an object with at most %d files." % LIMITS["files"])
        files = {}
    for path, text in files.items():
        if not isinstance(path, str) or not PATH_RE.match(path) or ".." in path.split("/") or len(path) > 150:
            chk.error(where, "file path %r isn't allowed. Use plain relative paths like logs/app.log." % (path,))
        elif path == "README.txt":
            chk.error(where, "README.txt is generated from the story and goal; use another name.")
        elif not isinstance(text, str) or len(text) > LIMITS["file_bytes"]:
            chk.error(where, "file %s must be text of at most %d characters." % (path, LIMITS["file_bytes"]))
        else:
            total += len(text)
            clean_files[path] = text
    if total > LIMITS["total_file_bytes"]:
        chk.error(where, "all files together are too big (max %d KB)." % (LIMITS["total_file_bytes"] // 1000))
    if not clean_files:
        if not hosts and not devices:
            chk.error(where, "a puzzle needs at least one file to investigate (or hosts to scan, or devices to talk to).")

    clean_hosts = {}
    if not isinstance(hosts, dict) or len(hosts) > LIMITS["hosts"]:
        chk.error(where, "'hosts' must be an object with at most %d hosts." % LIMITS["hosts"])
        hosts = {}
    for host, ports in hosts.items():
        ok = isinstance(host, str) and 0 < len(host) <= 100 and isinstance(ports, list) and len(ports) <= 30
        if ok:
            for entry in ports:
                ok = ok and isinstance(entry, list) and len(entry) == 3 and isinstance(entry[0], int) \
                    and not isinstance(entry[0], bool) and 0 < entry[0] < 65536 \
                    and isinstance(entry[1], str) and len(entry[1]) <= 30 and isinstance(entry[2], str) and len(entry[2]) <= 60
        if not ok:
            chk.error(where, "host %r must map to a list of [port, \"service\", \"version\"] entries." % (host,))
        else:
            clean_hosts[host] = [list(e) for e in ports]

    clean_devices = _validate_devices(chk, devices, where)

    if not all(isinstance(a, str) and a.strip() and len(a) <= 100 for a in answers):
        chk.error(where, "every answer must be non-empty text (max 100 characters).")
        answers = []
    if not all(isinstance(h, str) and h.strip() and len(h) <= 400 for h in hints):
        chk.error(where, "every hint must be non-empty text (max 400 characters).")
        hints = []
    if not all(isinstance(c, str) and c.strip() and len(c) <= terminal.MAX_COMMAND for c in solution):
        chk.error(where, "every solution step must be a command (max %d characters)." % terminal.MAX_COMMAND)
        solution = []

    clean = {"story": story, "goal": goal, "files": clean_files, "hosts": clean_hosts,
             "devices": clean_devices, "answers": [a.strip() for a in answers], "hints": [h.strip() for h in hints],
             "solution": [c.strip() for c in solution]}
    if chk.errors:
        return clean

    lowered = (story + " " + goal).lower()
    for answer in clean["answers"]:
        if len(answer) > 3 and answer.lower() in lowered:
            chk.warn(where, "the answer %r appears in the story/goal text, which learners can read." % answer)
    if not clean["solution"]:
        chk.warn(where, "no 'solution' commands given, so I couldn't check that it can be solved.")
        return clean

    variant = puzzles.variant_from_data(title, clean)
    cwd, outputs = terminal.HOME, []
    for command in clean["solution"]:
        result = terminal.run(variant["fs"], variant["hosts"], cwd, command, variant["devices"])
        cwd = result.cwd
        outputs.append((command, result.output))
        for bad in ("command not found", "no such file", "syntax error", "something went wrong", "usage:"):
            if bad in result.output.lower():
                chk.error(where, "the solution step %r failed in the terminal (%s)." % (command, result.output.strip().splitlines()[0][:80]))
                return clean
    joined = "\n".join(out for _, out in outputs).lower()
    if not any(all(part in joined for part in re.split(r"[ :]", a.lower())) for a in clean["answers"]):
        chk.error(where, "running the 'solution' commands never shows any accepted answer, so the puzzle may be unsolvable.")
    return clean


def _validate_puzzle(chk, puzzle, where, lesson_slugs):
    if not isinstance(puzzle, dict):
        chk.error(where, "each puzzle must be an object.")
        return None
    slug = chk.slug(puzzle, "slug", where)
    title = chk.text(puzzle, "title", where, 100)
    icon = chk.text(puzzle, "icon", where, 8, required=False, default="🧩") or "🧩"
    blurb = chk.text(puzzle, "blurb", where, 300)
    requires = puzzle.get("requires") or ""
    if requires and requires not in lesson_slugs:
        chk.error(where, "'requires' must be the slug of a lesson in the same course (or left out).")
        requires = ""
    base = {k: puzzle[k] for k in MODE_FIELDS if k in puzzle}
    modes_in = puzzle.get("modes") or {}
    if not isinstance(modes_in, dict):
        chk.error(where, "'modes' must be an object with easy/normal/hard.")
        modes_in = {}
    for key in modes_in:
        if key not in puzzles.MODES:
            chk.error(where, "unknown mode %r. Use easy, normal and hard." % key)
    modes = {}
    for mode in puzzles.MODES:
        override = modes_in.get(mode, {})
        if not isinstance(override, dict):
            chk.error("%s.modes.%s" % (where, mode), "must be an object.")
            override = {}
        modes[mode] = _validate_mode(chk, _merge(base, override), "%s [%s]" % (where, mode), title or slug)
    return {"slug": slug, "title": title, "icon": icon, "blurb": blurb, "requires": requires, "modes": modes}


def validate(data, builtin_course_slugs=(), builtin_puzzle_slugs=(), builtin_subject_slugs=()):
    """
    Returns (clean_bundle, errors, warnings, summary). Import only if errors is empty.
    Slugs that clash with built-in content are refused.
    """
    chk = _Checker()
    if data.get("format") != FORMAT:
        chk.error("file", "'format' must be \"%s\"." % FORMAT)
    if data.get("version") != VERSION:
        chk.error("file", "'version' must be %d." % VERSION)
    _unknown_keys(chk, data, {"format", "version", "subjects", "note"}, "file")

    clean = {"format": FORMAT, "version": VERSION, "subjects": []}
    seen_subjects, seen_courses, seen_puzzles = set(), set(), set()
    counts = {"subjects": 0, "courses": 0, "lessons": 0, "questions": 0, "puzzles": 0}

    for si, subject in enumerate(chk.items(data, "subjects", "file", LIMITS["subjects"])):
        swhere = "subjects[%d]" % si
        if not isinstance(subject, dict):
            chk.error(swhere, "each subject must be an object.")
            continue
        slug = chk.slug(subject, "slug", swhere)
        attach = slug in builtin_subject_slugs
        if slug in seen_subjects:
            chk.error(swhere, "subject slug %r appears twice." % slug)
        seen_subjects.add(slug)
        out_subject = {
            "slug": slug, "attach_builtin": attach, "first": subject.get("first") is True and not attach,
            "title": chk.text(subject, "title", swhere, 100, required=not attach, default=""),
            "icon": chk.text(subject, "icon", swhere, 8, required=False, default="📚") or "📚",
            "blurb": chk.text(subject, "blurb", swhere, 300, required=False, default=""),
            "courses": [],
        }
        counts["subjects"] += 0 if attach else 1

        for ci, course in enumerate(chk.items(subject, "courses", swhere, LIMITS["courses"])):
            cwhere = "%s.courses[%d]" % (swhere, ci)
            if not isinstance(course, dict):
                chk.error(cwhere, "each course must be an object.")
                continue
            cslug = chk.slug(course, "slug", cwhere)
            if cslug in builtin_course_slugs:
                chk.error(cwhere, "course slug %r is used by a built-in course. Pick another." % cslug)
            if cslug in seen_courses:
                chk.error(cwhere, "course slug %r appears twice in this file." % cslug)
            seen_courses.add(cslug)
            out_course = {
                "slug": cslug, "title": chk.text(course, "title", cwhere, 100),
                "icon": chk.text(course, "icon", cwhere, 8, required=False, default="📘") or "📘",
                "blurb": chk.text(course, "blurb", cwhere, 300), "lessons": [], "puzzles": [],
            }
            lesson_slugs = set()
            for li, lesson in enumerate(chk.items(course, "lessons", cwhere, LIMITS["lessons"])):
                clean_lesson = _validate_lesson(chk, lesson, "%s.lessons[%d]" % (cwhere, li))
                if clean_lesson:
                    if clean_lesson["slug"] in lesson_slugs:
                        chk.error("%s.lessons[%d]" % (cwhere, li), "lesson slug %r appears twice in this course." % clean_lesson["slug"])
                    lesson_slugs.add(clean_lesson["slug"])
                    out_course["lessons"].append(clean_lesson)
                    counts["lessons"] += 1
                    counts["questions"] += len(clean_lesson["questions"])
            for pi, puzzle in enumerate(chk.items(course, "puzzles", cwhere, LIMITS["puzzles"], required=False)):
                clean_puzzle = _validate_puzzle(chk, puzzle, "%s.puzzles[%d]" % (cwhere, pi), lesson_slugs)
                if clean_puzzle:
                    if clean_puzzle["slug"] in builtin_puzzle_slugs:
                        chk.error("%s.puzzles[%d]" % (cwhere, pi), "puzzle slug %r is used by a built-in puzzle." % clean_puzzle["slug"])
                    if clean_puzzle["slug"] in seen_puzzles:
                        chk.error("%s.puzzles[%d]" % (cwhere, pi), "puzzle slug %r appears twice in this file." % clean_puzzle["slug"])
                    seen_puzzles.add(clean_puzzle["slug"])
                    out_course["puzzles"].append(clean_puzzle)
                    counts["puzzles"] += 1
            out_subject["courses"].append(out_course)
            counts["courses"] += 1
        clean["subjects"].append(out_subject)
    return clean, chk.errors, chk.warnings, counts


# --- helpers for the admin forms and for exporting ---------------------------------------

def check_lesson(slug, title, summary, blocks, questions):
    """Problems with a lesson edited in the Django admin (empty list = fine)."""
    chk = _Checker()
    _validate_lesson(chk, {"slug": slug, "title": title, "summary": summary or "x", "blocks": blocks, "questions": questions}, "lesson")
    return chk.errors


def check_puzzle_modes(title, modes):
    """Problems with a puzzle's three modes edited in the Django admin."""
    chk = _Checker()
    if not isinstance(modes, dict) or set(modes) != set(puzzles.MODES):
        return ["modes must contain exactly easy, normal and hard."]
    for mode in puzzles.MODES:
        if not isinstance(modes[mode], dict):
            return ["%s must be an object." % mode]
        _validate_mode(chk, modes[mode], mode, title or "puzzle")
    return chk.errors


def bundle_from_records(subjects, courses, lessons, puzzle_records):
    """
    Plain records -> an importable bundle. Courses whose subject isn't in `subjects` are grouped under their
    subject slug (this is how courses added to the built-in subject are exported).
      subjects: {slug,title,icon,blurb}   courses: {slug,subject,title,icon,blurb}
      lessons: {course,slug,title,summary,blocks,questions}   puzzle_records: {slug,course,requires,title,icon,blurb,modes}
    """
    by_subject = {s["slug"]: {"slug": s["slug"], "title": s["title"], "icon": s["icon"], "blurb": s["blurb"], "courses": []}
                  for s in subjects}
    for course in courses:
        group = by_subject.setdefault(course["subject"], {"slug": course["subject"], "courses": []})
        group["courses"].append({
            "slug": course["slug"], "title": course["title"], "icon": course["icon"], "blurb": course["blurb"],
            "lessons": [{k: l[k] for k in ("slug", "title", "summary", "blocks", "questions")}
                        for l in lessons if l["course"] == course["slug"]],
            "puzzles": [{"slug": p["slug"], "title": p["title"], "icon": p["icon"], "blurb": p["blurb"],
                         **({"requires": p["requires"]} if p["requires"] else {}), "modes": p["modes"]}
                        for p in puzzle_records if p["course"] == course["slug"]],
        })
    return {"format": FORMAT, "version": VERSION, "subjects": [g for g in by_subject.values() if g["courses"]]}
