"""
Tests that need no database and no Django:

    python -m unittest learn.tests

(Django's own `python manage.py test` finds and runs these too.)
"""
import json
import socket
import threading
import unittest
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

from learn import content, logic, sharing

TODAY = date(2026, 12, 4)


class GradingTests(unittest.TestCase):
    SINGLE = {"type": "single", "options": ["a", "b", "c"], "correct": [1]}
    MULTI = {"type": "multi", "options": ["a", "b", "c", "d"], "correct": [0, 2]}

    def test_single(self):
        self.assertTrue(logic.is_correct(self.SINGLE, [1]))
        self.assertFalse(logic.is_correct(self.SINGLE, [0]))
        self.assertFalse(logic.is_correct(self.SINGLE, [0, 1]))   # can't pick two on a single question
        self.assertFalse(logic.is_correct(self.SINGLE, []))

    def test_multi_needs_exact_set(self):
        self.assertTrue(logic.is_correct(self.MULTI, [2, 0]))
        self.assertFalse(logic.is_correct(self.MULTI, [0]))
        self.assertFalse(logic.is_correct(self.MULTI, [0, 1, 2]))

    def test_garbage_answers_are_wrong_not_errors(self):
        for junk in (None, "1", 1, {"a": 1}, [True], ["1"], [1.0], [-1], [99], [[1]]):
            self.assertFalse(logic.is_correct(self.SINGLE, junk), junk)

    def test_duplicates_collapse(self):
        self.assertTrue(logic.is_correct(self.SINGLE, [1, 1, 1]))

    def test_grade_lesson(self):
        qs = [self.SINGLE, self.MULTI, self.SINGLE]
        result = logic.grade_lesson(qs, [[1], [0, 2], [0]])
        self.assertEqual((result["correct"], result["total"], result["score"]), (2, 3, 67))
        self.assertEqual(result["results"], [True, True, False])

    def test_missing_and_extra_answers(self):
        qs = [self.SINGLE, self.SINGLE]
        self.assertEqual(logic.grade_lesson(qs, [[1]])["results"], [True, False])
        self.assertEqual(logic.grade_lesson(qs, [[1], [1], [1], [1]])["total"], 2)
        self.assertEqual(logic.grade_lesson(qs, "nonsense")["score"], 0)

    def test_pass_mark(self):
        self.assertTrue(logic.passed(70))
        self.assertFalse(logic.passed(67))
        self.assertTrue(logic.passed(100))


class ProgressTests(unittest.TestCase):
    def test_xp(self):
        self.assertEqual(logic.xp_for_lesson(False, 100), 0)
        self.assertEqual(logic.xp_for_lesson(True, 80), 10)
        self.assertEqual(logic.xp_for_lesson(True, 100), 15)

    def test_levels(self):
        self.assertEqual(logic.level_info(0), (1, 0, 50))
        self.assertEqual(logic.level_info(49), (1, 49, 50))
        self.assertEqual(logic.level_info(120), (3, 20, 50))

    def test_learning_streak(self):
        d = lambda n: TODAY - timedelta(days=n)  # noqa: E731
        self.assertEqual(logic.learning_streak(set(), TODAY), (0, False))
        self.assertEqual(logic.learning_streak({TODAY}, TODAY), (1, True))
        self.assertEqual(logic.learning_streak({d(1), d(2)}, TODAY), (2, False))   # alive until the day ends
        self.assertEqual(logic.learning_streak({d(2), d(3)}, TODAY), (0, False))   # broken
        self.assertEqual(logic.learning_streak({TODAY, d(1), d(3)}, TODAY), (2, True))
        self.assertEqual(logic.learning_streak({TODAY + timedelta(days=2)}, TODAY), (0, False))

    def test_course_progress(self):
        self.assertEqual(logic.course_progress(["a", "b", "c", "d"], {"a", "c", "zzz"}), (2, 4, 50))
        self.assertEqual(logic.course_progress([], set()), (0, 0, 0))
        self.assertEqual(logic.next_lesson_slug(["a", "b", "c"], {"a"}), "b")
        self.assertIsNone(logic.next_lesson_slug(["a"], {"a"}))


class ContentTests(unittest.TestCase):
    def test_slugs_unique(self):
        course_slugs = [c["slug"] for c in content.COURSES]
        self.assertEqual(len(course_slugs), len(set(course_slugs)))
        lesson_slugs = [l["slug"] for c in content.COURSES for l in c["lessons"]]
        self.assertEqual(len(lesson_slugs), len(set(lesson_slugs)))

    def test_every_lesson_is_complete(self):
        for course in content.COURSES:
            self.assertTrue(course["title"] and course["blurb"] and course["icon"])
            self.assertGreaterEqual(len(course["lessons"]), 3)
            for lesson in course["lessons"]:
                where = "%s/%s" % (course["slug"], lesson["slug"])
                self.assertTrue(lesson["title"] and lesson["summary"], where)
                self.assertGreaterEqual(len(lesson["blocks"]), 3, where)
                for block in lesson["blocks"]:
                    self.assertIn(block["type"], {"p", "ul", "code", "tip", "warn"}, where)
                    if block["type"] == "ul":
                        self.assertTrue(block["items"], where)
                    else:
                        self.assertTrue(block["text"].strip(), where)
                self.assertGreaterEqual(len(lesson["questions"]), 3, where)

    def test_every_question_is_valid(self):
        for course in content.COURSES:
            for lesson in course["lessons"]:
                for number, q in enumerate(lesson["questions"], 1):
                    where = "%s/%s q%d" % (course["slug"], lesson["slug"], number)
                    self.assertIn(q["type"], {"single", "multi"}, where)
                    self.assertTrue(q["prompt"].strip() and q["explanation"].strip(), where)
                    self.assertGreaterEqual(len(q["options"]), 2, where)
                    self.assertEqual(len(q["options"]), len(set(q["options"])), where + " duplicate options")
                    self.assertTrue(q["correct"], where)
                    self.assertEqual(q["correct"], sorted(set(q["correct"])), where)
                    self.assertTrue(all(0 <= i < len(q["options"]) for i in q["correct"]), where)
                    if q["type"] == "single":
                        self.assertEqual(len(q["correct"]), 1, where)
                    else:
                        self.assertLess(len(q["correct"]), len(q["options"]), where + " multi with every option right")

    def test_correct_answers_are_not_all_in_the_same_place(self):
        positions = [q["correct"][0] for c in content.COURSES for l in c["lessons"]
                     for q in l["questions"] if q["type"] == "single"]
        for index in range(4):
            self.assertGreater(positions.count(index) / len(positions), 0.1,
                               "answer position %d is too rare, so the quiz is guessable" % index)

    def test_lookups(self):
        course, lesson = content.get_lesson("passwords", "strong-passwords")
        self.assertEqual(course["slug"], "passwords")
        self.assertEqual(lesson["slug"], "strong-passwords")
        self.assertEqual(content.get_lesson("nope", "x"), (None, None))
        self.assertEqual(content.get_lesson("passwords", "nope")[1], None)
        self.assertEqual(content.total_lessons(), 24)


# --- sharing -----------------------------------------------------------------

def fake_resolver(mapping):
    """A DNS stand-in: host -> list of IPs."""
    def resolve(host, port, type=0):
        if host not in mapping:
            raise socket.gaierror("unknown host")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in mapping[host]]
    return resolve


GOOD_PATH = "/todos/hook/abcdefghijklmnop/"


class ValidateUrlTests(unittest.TestCase):
    PUBLIC = staticmethod(fake_resolver({"streak.example.com": ["93.184.216.34"], "sneaky.example.com": ["10.0.0.5"],
                                         "mixed.example.com": ["93.184.216.34", "127.0.0.1"]}))

    def check(self, url, allow_private=False):
        return sharing.validate_webhook_url(url, allow_private=allow_private, resolver=self.PUBLIC)

    def test_good_link(self):
        url, ip = self.check("https://streak.example.com" + GOOD_PATH)
        self.assertEqual(ip, "93.184.216.34")

    def test_rejects_non_https(self):
        for url in ("http://streak.example.com" + GOOD_PATH, "ftp://streak.example.com" + GOOD_PATH,
                    "file:///etc/passwd", "javascript:alert(1)"):
            with self.assertRaises(sharing.WebhookError, msg=url):
                self.check(url)

    def test_blocks_private_and_internal_addresses(self):
        for host in ("127.0.0.1", "localhost", "10.1.2.3", "192.168.0.1", "172.16.5.5",
                     "169.254.169.254", "[::1]", "[::ffff:127.0.0.1]", "0.0.0.0", "100.64.0.1"):
            with self.assertRaises(sharing.WebhookError, msg=host):
                sharing.validate_webhook_url("https://%s%s" % (host, GOOD_PATH),
                                             resolver=sharing.socket.getaddrinfo)

    def test_blocks_names_that_resolve_privately(self):
        with self.assertRaises(sharing.WebhookError):
            self.check("https://sneaky.example.com" + GOOD_PATH)
        with self.assertRaises(sharing.WebhookError):      # one bad address is enough
            self.check("https://mixed.example.com" + GOOD_PATH)

    def test_rejects_credentials_wrong_path_and_junk(self):
        bad = ["https://user:pw@streak.example.com" + GOOD_PATH,
               "https://evil.com@streak.example.com" + GOOD_PATH,
               "https://streak.example.com/",
               "https://streak.example.com/admin/",
               "https://streak.example.com/todos/hook/",
               "https://streak.example.com/todos/hook/abc/",
               "https://streak.example.com:notaport" + GOOD_PATH,
               "https://unknown.example.com" + GOOD_PATH,
               "", "   ", None, 42, "https://streak.example.com" + GOOD_PATH + "x" * 600]
        for url in bad:
            with self.assertRaises(sharing.WebhookError, msg=repr(url)[:60]):
                self.check(url)

    def test_allow_private_for_local_development(self):
        url, ip = sharing.validate_webhook_url("http://127.0.0.1:8000" + GOOD_PATH, allow_private=True)
        self.assertEqual(ip, "127.0.0.1")


class _MockStreak(BaseHTTPRequestHandler):
    mode = "ok"
    seen = []

    def log_message(self, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        type(self).seen.append((self.path, self.headers.get("Content-Type"), self.headers.get("Host"), json.loads(body)))
        if type(self).mode == "redirect":
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:1/steal")
            self.end_headers()
            return
        if type(self).mode == "notfound":
            code, payload = 404, {"ok": False, "error": "Unknown link."}
        elif type(self).mode == "complete":
            code, payload = 200, {"ok": True, "percent": 100, "complete": True}
        else:
            code, payload = 200, {"ok": True, "percent": 50, "complete": False}
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class SendProgressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), _MockStreak)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = "http://127.0.0.1:%d%s" % (cls.port, GOOD_PATH)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        _MockStreak.seen = []
        _MockStreak.mode = "ok"

    def test_sends_the_right_payload(self):
        ok, message = sharing.send_progress(self.url, 2, 4, allow_private=True)
        self.assertTrue(ok, message)
        self.assertIn("50%", message)
        path, content_type, host, body = _MockStreak.seen[0]
        self.assertEqual(path, GOOD_PATH)
        self.assertEqual(content_type, "application/json")
        self.assertEqual(body["completed"], 2)
        self.assertEqual(body["total"], 4)
        self.assertEqual(host, "127.0.0.1:%d" % self.port)

    def test_completion_message(self):
        _MockStreak.mode = "complete"
        ok, message = sharing.send_progress(self.url, 4, 4, allow_private=True)
        self.assertTrue(ok)
        self.assertIn("complete", message)

    def test_unknown_link(self):
        _MockStreak.mode = "notfound"
        ok, message = sharing.send_progress(self.url, 1, 4, allow_private=True)
        self.assertFalse(ok)
        self.assertIn("recognise", message)

    def test_redirects_are_not_followed(self):
        _MockStreak.mode = "redirect"
        ok, message = sharing.send_progress(self.url, 1, 4, allow_private=True)
        self.assertFalse(ok)
        self.assertIn("redirect", message)
        self.assertEqual(len(_MockStreak.seen), 1)     # only the first request was ever made

    def test_refused_without_private_permission(self):
        ok, message = sharing.send_progress(self.url, 1, 4)    # default: public https only
        self.assertFalse(ok)
        self.assertEqual(_MockStreak.seen, [])                 # nothing was sent

    def test_connection_failure_never_raises(self):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()                                            # nothing is listening there now
        ok, message = sharing.send_progress("http://127.0.0.1:%d%s" % (port, GOOD_PATH), 1, 4, allow_private=True)
        self.assertFalse(ok)
        self.assertIn("Couldn't reach", message)

    def test_dns_pinning_uses_the_validated_address(self):
        # The name resolves (at validation time) to the mock server's address; the request
        # must go there even though the host name in the URL is not a real DNS name.
        resolver = fake_resolver({"streak.test": ["127.0.0.1"]})
        url = "http://streak.test:%d%s" % (self.port, GOOD_PATH)
        ok, message = sharing.send_progress(url, 3, 4, allow_private=True, resolver=resolver)
        self.assertTrue(ok, message)
        self.assertEqual(_MockStreak.seen[0][2], "streak.test:%d" % self.port)   # real Host header kept


class OutboundProxyTests(unittest.TestCase):
    """Hosts like PythonAnywhere free accounts only allow internet access through a proxy."""

    def test_proxy_is_read_from_the_environment(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {"https_proxy": "http://proxy.server:3128"}, clear=False):
            self.assertEqual(sharing.outbound_proxy(), ("proxy.server", 3128))
        with mock.patch.dict(os.environ, {"https_proxy": "proxy.server"}, clear=False):
            self.assertEqual(sharing.outbound_proxy(), ("proxy.server", 3128))

    def test_connections_go_through_the_proxy_and_a_blocked_host_is_explained(self):
        import os
        import socketserver
        import threading
        from unittest import mock
        seen = []

        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                seen.append(self.rfile.readline().decode())
                self.wfile.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")

        server = socketserver.TCPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            env = {"https_proxy": "http://127.0.0.1:%d" % server.server_address[1]}
            public = lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))]
            with mock.patch.dict(os.environ, env, clear=False):
                ok, message = sharing.send_progress("https://streak.example/todos/hook/abcdefgh12345678/", 1, 2, resolver=public)
        finally:
            server.shutdown()
            server.server_close()
        self.assertFalse(ok)
        self.assertTrue(seen and seen[0].startswith("CONNECT streak.example:443"), seen)
        self.assertIn("allowlist", message)


if __name__ == "__main__":
    unittest.main()
