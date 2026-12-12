"""
Tests for content bundles and the catalog. No Django or database needed:

    python -m unittest learn.test_importer
"""
import copy
import json
import unittest
from pathlib import Path

from learn import catalog, content, importer, puzzles, terminal

SAMPLE = Path(__file__).resolve().parent / "samples" / "python_basics.json"
BUILTIN_COURSES = {c["slug"] for c in content.COURSES}
BUILTIN_PUZZLES = {p["slug"] for p in puzzles.PUZZLES}
BUILTIN_SUBJECTS = {"cyber-security"}


def sample():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def check(data):
    return importer.validate(data, BUILTIN_COURSES, BUILTIN_PUZZLES, BUILTIN_SUBJECTS)


def course_of(bundle):
    return bundle["subjects"][0]["courses"][0]


class ParseTests(unittest.TestCase):
    def test_bad_files(self):
        for raw, fragment in ((b"{nope", "valid JSON"), (b"[1, 2]", "object"), (b"\xff\xfe\x00", "valid JSON"),
                              (b"x" * (importer.MAX_BYTES + 1), "larger"), (b"[" * 100000, "valid JSON")):
            with self.assertRaises(importer.BundleError, msg=raw[:20]) as ctx:
                importer.parse(raw)
            self.assertIn(fragment, str(ctx.exception))

    def test_bom_is_fine(self):
        self.assertEqual(importer.parse("﻿{}".encode("utf-8")), {})


class ValidateTests(unittest.TestCase):
    def errors(self, data):
        return check(data)[1]

    def assertRejects(self, data, fragment):
        errors = self.errors(data)
        self.assertTrue(any(fragment in e for e in errors), "expected %r in %s" % (fragment, errors))

    def test_sample_is_clean(self):
        clean, errors, warnings, counts = check(sample())
        self.assertEqual((errors, warnings), ([], []))
        self.assertEqual(counts, {"subjects": 1, "courses": 1, "lessons": 2, "questions": 6, "puzzles": 1})
        self.assertEqual(set(course_of(clean)["puzzles"][0]["modes"]), {"easy", "normal", "hard"})

    def test_header(self):
        data = sample(); data["format"] = "other"
        self.assertRejects(data, "'format'")
        data = sample(); data["version"] = 2
        self.assertRejects(data, "'version'")
        self.assertRejects({"format": "cyberpath-bundle", "version": 1}, "'subjects' is required")

    def test_slugs(self):
        for bad in ("Has Caps", "under_score", "-lead", "trail-", "a--b", "", "x" * 51, 7, None):
            data = sample(); course_of(data)["slug"] = bad
            self.assertRejects(data, "'slug'")

    def test_builtin_clashes_are_refused(self):
        data = sample(); course_of(data)["slug"] = "passwords"
        self.assertRejects(data, "built-in course")
        data = sample(); course_of(data)["puzzles"][0]["slug"] = "cracked"
        self.assertRejects(data, "built-in puzzle")

    def test_attach_to_builtin_subject(self):
        data = sample(); data["subjects"][0]["slug"] = "cyber-security"
        del data["subjects"][0]["title"]
        clean, errors, _, counts = check(data)
        self.assertEqual(errors, [])
        self.assertTrue(clean["subjects"][0]["attach_builtin"])
        self.assertEqual(counts["subjects"], 0)

    def test_duplicates(self):
        data = sample(); data["subjects"][0]["courses"].append(copy.deepcopy(course_of(data)))
        self.assertRejects(data, "appears twice")
        data = sample(); course_of(data)["lessons"].append(copy.deepcopy(course_of(data)["lessons"][0]))
        self.assertRejects(data, "lesson slug")
        data = sample(); data["subjects"].append(copy.deepcopy(data["subjects"][0]))
        self.assertRejects(data, "appears twice")

    def question(self, **changes):
        data = sample()
        q = course_of(data)["lessons"][0]["questions"][0]
        q.update(changes)
        return data

    def test_question_rules(self):
        self.assertRejects(self.question(correct=9), "'correct'")
        self.assertRejects(self.question(correct=-1), "'correct'")
        self.assertRejects(self.question(correct=True), "'correct'")
        self.assertRejects(self.question(correct=[]), "'correct'")
        self.assertRejects(self.question(correct=[0, 1]), "exactly one")
        self.assertRejects(self.question(options=["a", "a", "b"], correct=0), "different")
        self.assertRejects(self.question(options=["only"], correct=0), "at least 2")
        self.assertRejects(self.question(options=["a", ""], correct=0), "non-empty")
        self.assertRejects(self.question(options=[str(i) for i in range(9)]), "too many")
        self.assertRejects(self.question(type="essay"), "\"single\"")
        self.assertRejects(self.question(explanation=""), "'explanation'")
        self.assertRejects(self.question(type="multi", correct=[0, 1, 2, 3]), "every option correct")

    def test_question_normalised(self):
        clean = check(self.question(correct=1))[0]
        self.assertEqual(course_of(clean)["lessons"][0]["questions"][0]["correct"], [1])
        data = self.question(type="multi", correct=[2, 0, 2])
        self.assertEqual(course_of(check(data)[0])["lessons"][0]["questions"][0]["correct"], [0, 2])

    def test_blocks(self):
        data = sample(); course_of(data)["lessons"][0]["blocks"][0]["type"] = "script"
        self.assertRejects(data, "'type'")
        data = sample(); course_of(data)["lessons"][0]["blocks"].append({"type": "ul", "items": []})
        self.assertRejects(data, "can't be empty")
        data = sample(); course_of(data)["lessons"][0]["blocks"].append({"type": "p"})
        self.assertRejects(data, "'text'")

    def test_html_is_kept_as_plain_text_not_rejected(self):
        data = sample(); course_of(data)["lessons"][0]["blocks"][0]["text"] = "<script>alert(1)</script>"
        clean = check(data)[0]
        self.assertEqual(course_of(clean)["lessons"][0]["blocks"][0]["text"], "<script>alert(1)</script>")  # templates escape it

    def test_size_limits(self):
        data = sample(); course_of(data)["lessons"][0]["title"] = "x" * 151
        self.assertRejects(data, "too long")
        data = sample(); course_of(data)["lessons"] = [copy.deepcopy(course_of(data)["lessons"][0]) for _ in range(61)]
        self.assertRejects(data, "too many")
        data = sample(); data["subjects"] = [copy.deepcopy(data["subjects"][0]) for _ in range(11)]
        self.assertRejects(data, "too many")

    def test_unknown_fields_only_warn(self):
        data = sample(); data["extra"] = 1
        self.assertEqual(check(data)[1], [])
        self.assertTrue(any("extra" in w for w in check(data)[2]))

    def puzzle(self, **changes):
        data = sample()
        puzzle = course_of(data)["puzzles"][0]
        puzzle.update(changes)
        return data

    def test_puzzle_requires_must_be_a_lesson_in_the_course(self):
        self.assertRejects(self.puzzle(requires="nope"), "'requires'")
        self.assertEqual(self.errors(self.puzzle(requires="")), [])

    def test_puzzle_file_paths(self):
        for bad in ("../etc/passwd", "/etc/passwd", "a/../../b", "a b.txt", "README.txt", "a//b", "x" * 200, "dir/"):
            data = self.puzzle(files={bad: "x"})
            self.assertTrue(self.errors(data), bad)

    def test_puzzle_needs_answers_and_content(self):
        self.assertRejects(self.puzzle(answers=[]), "can't be empty")
        self.assertRejects(self.puzzle(answers=["", "x"]), "answer")
        self.assertRejects(self.puzzle(story=""), "'story'")
        self.assertRejects(self.puzzle(files={}), "at least one file")
        self.assertRejects(self.puzzle(hints=["x"] * 6), "too many")
        self.assertEqual(self.errors(self.puzzle(hints=[])), [])          # hints are optional

    def test_unsolvable_or_broken_solutions_are_caught(self):
        self.assertRejects(self.puzzle(answers=["NotInTheLog"]), "never shows any accepted answer")
        self.assertRejects(self.puzzle(solution=["frobnicate logs"]), "failed in the terminal")
        self.assertRejects(self.puzzle(solution=["cat missing.txt"]), "failed in the terminal")
        self.assertRejects(self.puzzle(solution=["x" * 400]), "solution")

    def test_missing_solution_warns_but_passes(self):
        data = self.puzzle()
        for mode in course_of(data)["puzzles"][0]["modes"].values():
            mode.setdefault("solution", None)
        puzzle = course_of(data)["puzzles"][0]
        del puzzle["solution"]
        for mode in puzzle["modes"].values():
            mode.pop("solution", None)
        _, errors, warnings, _ = check(data)
        self.assertEqual(errors, [])
        self.assertTrue(any("couldn't check" in w for w in warnings))

    def test_answer_in_story_warns(self):
        data = self.puzzle(story="The culprit is TypeError, as everyone knows.")
        self.assertTrue(any("appears in the story" in w for w in check(data)[2]))

    def test_modes_merge_semantics(self):
        data = sample()
        puzzle = course_of(data)["puzzles"][0]
        puzzle["files"]["extra.txt"] = "base only\n"
        puzzle["hosts"] = {"10.0.0.1": [[22, "ssh", "OpenSSH 8.9"]]}
        puzzle["modes"]["hard"]["files"] = {"extra.txt": None, "more.txt": "hard only\n"}
        puzzle["modes"]["hard"]["hosts"] = {"10.0.0.2": [[80, "http", "nginx"]]}
        modes = course_of(check(data)[0])["puzzles"][0]["modes"]
        self.assertIn("extra.txt", modes["easy"]["files"])
        self.assertNotIn("extra.txt", modes["hard"]["files"])
        self.assertIn("more.txt", modes["hard"]["files"])
        self.assertNotIn("more.txt", modes["easy"]["files"])
        self.assertEqual(set(modes["hard"]["hosts"]), {"10.0.0.1", "10.0.0.2"})
        self.assertEqual(set(modes["easy"]["hosts"]), {"10.0.0.1"})

    def test_unknown_mode_and_bad_hosts(self):
        data = sample(); course_of(data)["puzzles"][0]["modes"]["nightmare"] = {}
        self.assertRejects(data, "unknown mode")
        for hosts in ({"h": [[22, "ssh"]]}, {"h": [["22", "ssh", "x"]]}, {"h": [[70000, "ssh", "x"]]}, {"h": "x"}, {"": []}):
            self.assertTrue(self.errors(self.puzzle(hosts=hosts)), hosts)

    def test_hosts_puzzle_without_files_is_allowed(self):
        data = self.puzzle(files={"a.txt": "x"})
        puzzle = course_of(data)["puzzles"][0]
        puzzle["hosts"] = {"10.0.0.9": [[23, "telnet", "x"]]}
        puzzle["answers"] = ["23"]
        puzzle["solution"] = ["nmap 10.0.0.9"]
        for mode in puzzle["modes"].values():
            mode.pop("solution", None); mode.pop("files", None)
        puzzle["modes"] = {}
        self.assertEqual(check(data)[1], [])

    def test_errors_are_capped(self):
        data = sample()
        course_of(data)["lessons"] = [{"slug": "BAD"} for _ in range(60)]
        errors = check(data)[1]
        self.assertLessEqual(len(errors), importer.MAX_ERRORS + 1)


class RoundTripTests(unittest.TestCase):
    def records(self, clean):
        """What the database would hold for a clean bundle."""
        subjects, courses, lessons, puzzle_records = [], [], [], []
        for s in clean["subjects"]:
            subjects.append({k: s[k] for k in ("slug", "title", "icon", "blurb")})
            for c in s["courses"]:
                courses.append({"slug": c["slug"], "subject": s["slug"], "title": c["title"], "icon": c["icon"], "blurb": c["blurb"]})
                lessons += [dict(l, course=c["slug"]) for l in c["lessons"]]
                puzzle_records += [dict(p, course=c["slug"]) for p in c["puzzles"]]
        return subjects, courses, lessons, puzzle_records

    def test_export_can_be_imported_again(self):
        clean = check(sample())[0]
        exported = importer.bundle_from_records(*self.records(clean))
        again, errors, warnings, counts = check(exported)
        self.assertEqual((errors, warnings), ([], []))
        self.assertEqual(counts, {"subjects": 1, "courses": 1, "lessons": 2, "questions": 6, "puzzles": 1})
        self.assertEqual(course_of(again)["lessons"], course_of(clean)["lessons"])
        self.assertEqual(course_of(again)["puzzles"][0]["modes"], course_of(clean)["puzzles"][0]["modes"])

    def test_courses_added_to_builtin_subject_export_under_its_slug(self):
        clean = check(sample())[0]
        subjects, courses, lessons, puzzle_records = self.records(clean)
        courses[0]["subject"] = "cyber-security"
        exported = importer.bundle_from_records([], courses, lessons, puzzle_records)
        self.assertEqual(exported["subjects"][0]["slug"], "cyber-security")
        self.assertEqual(check(exported)[1], [])


class AdminCheckTests(unittest.TestCase):
    def test_check_lesson(self):
        good = course_of(sample())["lessons"][0]
        self.assertEqual(importer.check_lesson(good["slug"], good["title"], good["summary"], good["blocks"], good["questions"]), [])
        bad = importer.check_lesson("x", "t", "s", [{"type": "p", "text": "x"}], [{"type": "single", "prompt": "q", "options": ["a", "b"], "correct": 5, "explanation": "e"}])
        self.assertTrue(bad)

    def test_check_puzzle_modes(self):
        modes = course_of(check(sample())[0])["puzzles"][0]["modes"]
        self.assertEqual(importer.check_puzzle_modes("Crash log", modes), [])
        self.assertTrue(importer.check_puzzle_modes("x", {"easy": modes["easy"]}))
        self.assertTrue(importer.check_puzzle_modes("x", "nope"))


class CatalogTests(unittest.TestCase):
    def tearDown(self):
        catalog.use_snapshot_for_tests(catalog.build_snapshot())

    def snapshot_from_sample(self, **overrides):
        clean = check(sample())[0]
        subjects, courses, lessons, puzzle_records = RoundTripTests().records(clean)
        return catalog.build_snapshot(subjects, courses, lessons, puzzle_records)

    def test_builtin_only(self):
        catalog.use_snapshot_for_tests(catalog.build_snapshot())
        self.assertEqual(len(catalog.courses()), 6)
        self.assertEqual([s["slug"] for s in catalog.subjects()], ["cyber-security"])
        self.assertEqual(catalog.total_lessons(), 24)
        self.assertEqual(catalog.total_puzzles(), 9)
        self.assertEqual(catalog.get_variant("cracked", "easy")["title"], "Cracked")

    def test_imported_subject_appears_after_the_builtin_one(self):
        catalog.use_snapshot_for_tests(self.snapshot_from_sample())
        self.assertEqual([s["slug"] for s in catalog.subjects()], ["cyber-security", "python-basics"])
        course = catalog.get_course("python-first-steps")
        self.assertEqual(course["subject"], "python-basics")
        self.assertEqual(catalog.lesson_slugs(course), ["variables-and-types", "loops-and-lists"])
        self.assertEqual(catalog.total_lessons(), 26)
        self.assertEqual(catalog.total_puzzles(), 10)
        self.assertEqual(catalog.get_lesson("python-first-steps", "loops-and-lists")[1]["title"], "Loops and lists")
        self.assertEqual(catalog.get_lesson("python-first-steps", "nope")[1], None)
        self.assertEqual(catalog.get_lesson("nope", "x"), (None, None))

    def test_imported_puzzles_work_end_to_end(self):
        catalog.use_snapshot_for_tests(self.snapshot_from_sample())
        puzzle = catalog.get_puzzle("crash-log")
        self.assertEqual(puzzle["requires"], "variables-and-types")
        self.assertEqual([p["slug"] for p in catalog.puzzles_for_course("python-first-steps")], ["crash-log"])
        for mode in puzzles.MODES:
            variant = catalog.get_variant("crash-log", mode)
            cwd, out = terminal.HOME, ""
            for command in variant["solution"]:
                result = terminal.run(variant["fs"], variant["hosts"], cwd, command)
                cwd, out = result.cwd, out + result.output
            self.assertIn("typeerror", out.lower(), mode)
            self.assertTrue(puzzles.check_answer(variant, "typeerror"))
            self.assertFalse(puzzles.check_answer(variant, "valueerror"))
            self.assertIn(terminal.HOME + "/README.txt", variant["fs"])
        self.assertIs(catalog.get_variant("crash-log", "easy"), catalog.get_variant("crash-log", "easy"))   # cached
        self.assertIsNone(catalog.get_variant("crash-log", "nightmare"))
        self.assertIsNone(catalog.get_variant("nope", "easy"))

    def test_a_course_with_no_lessons_is_hidden_along_with_its_puzzles(self):
        clean = check(sample())[0]
        subjects, courses, lessons, puzzle_records = RoundTripTests().records(clean)
        snap = catalog.build_snapshot(subjects, courses, [], puzzle_records)
        self.assertIsNone(snap.course_by_slug.get("python-first-steps"))
        self.assertNotIn("crash-log", snap.puzzle_by_slug)
        self.assertEqual([s["slug"] for s in snap.subjects if any(c["subject"] == s["slug"] for c in snap.courses)], ["cyber-security"])

    def test_orphans_and_clashes_are_ignored_not_fatal(self):
        clean = check(sample())[0]
        subjects, courses, lessons, puzzle_records = RoundTripTests().records(clean)
        courses[0]["subject"] = "deleted-subject"
        snap = catalog.build_snapshot(subjects, courses, lessons, puzzle_records)
        self.assertIsNone(snap.course_by_slug.get("python-first-steps"))
        clash = [{"slug": "cracked", "course": "foundations", "requires": "", "title": "x", "icon": "x", "blurb": "x", "modes": {}}]
        snap = catalog.build_snapshot((), (), (), clash)
        self.assertEqual(snap.puzzle_by_slug["cracked"]["source"], "builtin")

    def test_added_to_builtin_subject(self):
        clean = check(sample())[0]
        subjects, courses, lessons, puzzle_records = RoundTripTests().records(clean)
        courses[0]["subject"] = "cyber-security"
        catalog.use_snapshot_for_tests(catalog.build_snapshot([], courses, lessons, puzzle_records))
        self.assertEqual([s["slug"] for s in catalog.subjects()], ["cyber-security"])
        self.assertEqual(len(catalog.subjects()[0]["courses"]), 7)

    def test_builtin_courses_are_not_shared_state(self):
        snap = catalog.build_snapshot()
        snap.courses[0]["title"] = "changed"
        self.assertNotEqual(content.COURSES[0]["title"], "changed")


HARDWARE = Path(__file__).resolve().parent / "samples" / "hardware_connectivity.json"


class HardwarePackTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(HARDWARE.read_text(encoding="utf-8"))
        self.clean, self.errors, self.warnings, self.counts = check(self.data)

    def test_pack_is_valid_and_sized_as_advertised(self):
        self.assertEqual(self.errors, [])
        self.assertEqual(self.warnings, [])
        self.assertEqual((self.counts["courses"], self.counts["lessons"], self.counts["puzzles"]), (3, 16, 9))

    def test_every_puzzle_mode_is_solvable_and_rejects_wrong_answers(self):
        for course in self.clean["subjects"][0]["courses"]:
            for puzzle in course["puzzles"]:
                for mode in puzzles.MODES:
                    variant = puzzles.variant_from_data(puzzle["title"], puzzle["modes"][mode])
                    cwd, out = terminal.HOME, ""
                    for command in variant["solution"]:
                        result = terminal.run(variant["fs"], variant["hosts"], cwd, command, variant["devices"])
                        cwd, out = result.cwd, out + result.output
                    label = "%s/%s" % (puzzle["slug"], mode)
                    self.assertTrue(puzzles.check_answer(variant, variant["answers"][0]), label)
                    self.assertFalse(puzzles.check_answer(variant, "definitely-wrong"), label)
                    self.assertLessEqual(len(variant["hints"]), 5, label)

    def test_answers_are_not_in_the_files_the_learner_starts_with_in_plain_form(self):
        for course in self.clean["subjects"][0]["courses"]:
            for puzzle in course["puzzles"]:
                for mode in puzzles.MODES:
                    data = puzzle["modes"][mode]
                    for answer in data["answers"]:
                        if len(answer) > 6:
                            self.assertNotIn(answer.lower(), (data["story"] + data["goal"]).lower(), puzzle["slug"])

    def test_device_validation(self):
        bundle = copy.deepcopy(self.data)
        puzzle = bundle["subjects"][0]["courses"][2]["puzzles"][1]
        device = puzzle["modes"]["easy"]["devices"]["/dev/ttyUSB0"]
        for field, bad in (("baud", 1234), ("header", "ZZ"), ("checksum", "crc"), ("commands", {}), ("risky", ["xyz"]), ("link", "spi")):
            broken = copy.deepcopy(bundle)
            target = broken["subjects"][0]["courses"][2]["puzzles"][1]["modes"]["easy"]["devices"]["/dev/ttyUSB0"]
            target[field] = bad
            self.assertTrue(check(broken)[1], field)
        self.assertEqual(device["baud"], 9600)

    def test_devices_merge_key_by_key(self):
        merged = importer._merge({"devices": {"a": 1, "b": 2}}, {"devices": {"b": None, "c": 3}})
        self.assertEqual(merged["devices"], {"a": 1, "c": 3})


TERMINAL_BASICS = Path(__file__).resolve().parent / "samples" / "terminal_basics.json"


class TerminalBasicsPackTests(unittest.TestCase):
    def test_pack_is_valid_and_every_puzzle_is_solvable(self):
        clean, errors, warnings, counts = check(json.loads(TERMINAL_BASICS.read_text(encoding="utf-8")))
        self.assertEqual((errors, warnings), ([], []))
        self.assertEqual((counts["courses"], counts["lessons"], counts["puzzles"]), (1, 7, 4))
        for puzzle in clean["subjects"][0]["courses"][0]["puzzles"]:
            for mode in puzzles.MODES:
                variant = puzzles.variant_from_data(puzzle["title"], puzzle["modes"][mode])
                cwd, out = terminal.HOME, ""
                for command in variant["solution"]:
                    result = terminal.run(variant["fs"], variant["hosts"], cwd, command, variant["devices"])
                    cwd, out = result.cwd, out + result.output
                label = "%s/%s" % (puzzle["slug"], mode)
                self.assertTrue(puzzles.check_answer(variant, variant["answers"][0]), label)
                self.assertIn(variant["answers"][0].lower(), out.lower(), label)
                self.assertFalse(puzzles.check_answer(variant, "definitely-wrong"), label)

    def test_does_not_collide_with_builtin_slugs(self):
        slugs = {c["slug"] for c in content.COURSES}
        self.assertNotIn("terminal-basics", slugs)


class SubjectOrderTests(unittest.TestCase):
    def test_first_flag_is_kept_and_puts_the_subject_above_the_builtin_one(self):
        data = json.loads(TERMINAL_BASICS.read_text(encoding="utf-8"))
        clean = check(data)[0]
        self.assertTrue(clean["subjects"][0]["first"])
        subject = {"slug": "terminal-basics", "title": "T", "icon": "x", "blurb": "", "order": 0}
        later = {"slug": "later", "title": "L", "icon": "x", "blurb": "", "order": 3}
        course = lambda slug, sub: {"slug": slug, "subject": sub, "title": slug, "icon": "x", "blurb": ""}
        lesson = lambda c: {"course": c, "slug": "l", "title": "L", "summary": "", "blocks": [], "questions": []}
        snap = catalog.build_snapshot([later, subject], [course("c-later", "later"), course("c-first", "terminal-basics")],
                                      [lesson("c-later"), lesson("c-first")], [])
        self.assertEqual([s["slug"] for s in snap.subjects], ["terminal-basics", "cyber-security", "later"])
        self.assertEqual([c["slug"] for c in snap.courses][0], "c-first")
        self.assertEqual([c["slug"] for c in snap.courses][-1], "c-later")

    def test_first_must_be_true_not_just_truthy(self):
        data = json.loads(TERMINAL_BASICS.read_text(encoding="utf-8"))
        data["subjects"][0]["first"] = "yes"
        self.assertFalse(check(data)[0]["subjects"][0]["first"])

class ReorderTests(unittest.TestCase):
    def test_move_swaps_one_step_and_stops_at_the_ends(self):
        self.assertEqual(catalog.move(["a", "b", "c"], "b", "up"), ["b", "a", "c"])
        self.assertEqual(catalog.move(["a", "b", "c"], "b", "down"), ["a", "c", "b"])
        self.assertEqual(catalog.move(["a", "b", "c"], "a", "up"), ["a", "b", "c"])
        self.assertEqual(catalog.move(["a", "b", "c"], "c", "down"), ["a", "b", "c"])
        self.assertEqual(catalog.move(["a", "b"], "zzz", "up"), ["a", "b"])
        self.assertEqual(catalog.move(["a", "b"], "a", "sideways"), ["a", "b"])

    def test_ordered_puts_listed_first_and_keeps_the_rest_in_place(self):
        items = [{"slug": s} for s in "abcd"]
        self.assertEqual([i["slug"] for i in catalog.ordered(items, ["c", "a"])], ["c", "a", "b", "d"])
        self.assertEqual([i["slug"] for i in catalog.ordered(items, [])], list("abcd"))
        self.assertEqual([i["slug"] for i in catalog.ordered(items, ["gone", "d"])], ["d", "a", "b", "c"])

    def test_saved_order_changes_subjects_and_courses(self):
        subject = {"slug": "mine", "title": "M", "icon": "x", "blurb": "", "order": 1}
        course = lambda slug: {"slug": slug, "subject": "mine", "title": slug, "icon": "x", "blurb": ""}
        lesson = lambda c: {"course": c, "slug": "l", "title": "L", "summary": "", "blocks": [], "questions": []}
        recs = ([subject], [course("one"), course("two")], [lesson("one"), lesson("two")], [])
        default = catalog.build_snapshot(*recs)
        self.assertEqual([s["slug"] for s in default.subjects], ["cyber-security", "mine"])
        snap = catalog.build_snapshot(*recs, subject_order=["mine", "cyber-security"], course_order=["two", "one"])
        self.assertEqual([s["slug"] for s in snap.subjects], ["mine", "cyber-security"])
        self.assertEqual([c["slug"] for c in snap.courses][:2], ["two", "one"])
        builtin = [c["slug"] for c in default.courses if c["subject"] == "cyber-security"]
        flipped = catalog.build_snapshot(*recs, course_order=list(reversed(builtin)))
        self.assertEqual([c["slug"] for c in flipped.courses if c["subject"] == "cyber-security"], list(reversed(builtin)))


if __name__ == "__main__":
    unittest.main()
