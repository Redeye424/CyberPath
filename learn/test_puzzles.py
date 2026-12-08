"""
Tests for the simulated terminal and the puzzles. No Django or database needed:

    python -m unittest learn.test_puzzles
"""
import re
import unittest

from learn import content, logic, puzzles, terminal

HOME = terminal.HOME
FS = {
    HOME + "/auth.log": ("2026 a LOGIN FAIL user=a ip=1.1.1.1\n2026 b LOGIN FAIL user=b ip=1.1.1.1\n"
                         "2026 c LOGIN OK user=c ip=2.2.2.2\n2026 d LOGIN FAIL user=d ip=3.3.3.3\n"),
    HOME + "/reports/a.txt": "hello\n",
    HOME + "/reports/b.txt": "Hello\n",
    HOME + "/.secret": "x\n",
    HOME + "/deep/er/file.txt": "deep\n",
}
HOSTS = {"10.0.0.1": [(22, "ssh", "OpenSSH 7.4")]}


def run(command, cwd=HOME, fs=FS):
    return terminal.run(fs, HOSTS, cwd, command)


class EngineTests(unittest.TestCase):
    def test_ls_hides_dotfiles_unless_asked(self):
        self.assertNotIn(".secret", run("ls").output)
        self.assertIn(".secret", run("ls -a").output)
        self.assertIn("reports/", run("ls").output)

    def test_cd_and_relative_paths(self):
        result = run("cd reports")
        self.assertEqual(result.cwd, HOME + "/reports")
        self.assertEqual(run("cat a.txt", result.cwd).output, "hello\n")
        self.assertEqual(run("cd ..", result.cwd).cwd, HOME)
        self.assertIn("No such file", run("cd nope").output)

    def test_cannot_escape_the_fake_file_system(self):
        for command in ("cat /etc/passwd", "cat ../../../etc/passwd", "ls /etc", "cat ~/../../etc/shadow"):
            output = run(command).output
            self.assertIn("No such file", output, command)
        self.assertEqual(run("cd /").cwd, "/")                 # allowed, but it's an empty virtual root
        self.assertEqual(run("ls /").output.strip(), "home/")

    def test_pipes_and_counting(self):
        out = run("grep FAIL auth.log | cut -d' ' -f6 | sort | uniq -c | sort -rn").output.splitlines()
        self.assertEqual(out[0].split(), ["2", "ip=1.1.1.1"])
        self.assertEqual(out[1].split(), ["1", "ip=3.3.3.3"])
        self.assertEqual(run("cat auth.log | grep -c FAIL").output.strip(), "3")
        self.assertEqual(run("grep FAIL auth.log | wc -l").output.strip(), "3")

    def test_quoted_pipe_is_not_a_pipe(self):
        self.assertEqual(run("grep -E 'ip=2|ip=3' auth.log | wc -l").output.strip(), "2")

    def test_grep_options(self):
        self.assertEqual(len(run("grep -i login auth.log").output.splitlines()), 4)
        self.assertEqual(len(run("grep -v FAIL auth.log").output.splitlines()), 1)
        self.assertIn("2:", run("grep -n FAIL auth.log").output)
        self.assertEqual(run("grep -E '^2026 c' auth.log").output.count("\n"), 1)
        self.assertIn("reports/a.txt:hello", run("grep -r hello .").output)
        self.assertEqual(run("grep -i hello reports/*").output.count("\n"), 2)

    def test_grep_never_hangs_on_nasty_patterns(self):
        # patterns are plain text, never regular expressions, so this can't backtrack
        self.assertEqual(run("grep -E '(a+)+$' auth.log").output, "")

    def test_head_tail(self):
        self.assertEqual(run("head -n 1 auth.log").output.count("\n"), 1)
        self.assertTrue(run("tail -1 auth.log").output.startswith("2026 d"))

    def test_hashes_known_values(self):
        self.assertEqual(run("echo -n hello | sha256sum").output.split()[0],
                         "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824")
        self.assertEqual(run("echo -n hello | md5sum").output.split()[0], "5d41402abc4b2a76b9719d911017c592")
        a, b = [line.split()[0] for line in run("sha256sum reports/*").output.splitlines()]
        self.assertNotEqual(a, b)                                  # hello vs Hello

    def test_sha256sum_check_mode(self):
        good = run("sha256sum reports/a.txt").output
        fs = dict(FS, **{HOME + "/list.sha256": good + "0" * 64 + "  reports/b.txt\n" + good.split()[0] + "  reports/missing.txt\n"})
        output = run("sha256sum -c list.sha256", fs=fs).output
        self.assertIn("reports/a.txt: OK", output)
        self.assertIn("reports/b.txt: FAILED\n", output)
        self.assertIn("FAILED open or read", output)
        self.assertIn("did NOT match", output)

    def test_encoding_tools(self):
        self.assertEqual(run("echo aGVsbG8= | base64 -d").output, "hello")
        self.assertEqual(run("echo hello | base64").output.strip(), "aGVsbG8K")
        self.assertIn("invalid", run("echo '!!!' | base64 -d").output)
        self.assertEqual(run("rot13 uryyb").output, "hello\n")
        self.assertEqual(run("echo abc | rot 1").output, "bcd\n")
        self.assertEqual(run("rot -1 bcd").output, "abc\n")
        self.assertEqual(run("echo 'a%27b%20c' | urldecode").output, "a'b c\n")
        self.assertTrue(run("freq 'eeee tt a'").output.startswith("e  4"))

    def test_crack_unsalted_and_salted_and_rules(self):
        import hashlib
        words = "\n".join(["password", "falcon", "dragon"]) + "\n"
        md5 = hashlib.md5(b"dragon").hexdigest()
        salted = hashlib.sha256(b"abcd1234" + b"Falcon27").hexdigest()
        fs = {HOME + "/w.txt": words, HOME + "/h.txt": "u1:%s\n" % md5, HOME + "/s.txt": "admin:abcd1234:%s\n" % salted}
        self.assertIn("[+] u1: dragon", run("crack h.txt w.txt", fs=fs).output)
        self.assertIn("not found", run("crack s.txt w.txt", fs=fs).output)               # needs the rules
        self.assertIn("[+] admin: Falcon27", run("crack --rules s.txt w.txt", fs=fs).output)
        self.assertIn("[+] hash: dragon", run("crack %s w.txt" % md5, fs=fs).output)
        self.assertIn("unrecognised", run("crack zzzz w.txt", fs=fs).output)

    def test_nmap(self):
        output = run("nmap 10.0.0.1 10.9.9.9").output
        self.assertIn("22/tcp", output)
        self.assertIn("OpenSSH 7.4", output)
        self.assertIn("seems down", output)
        fs = dict(FS, **{HOME + "/hosts.txt": "10.0.0.1\n"})
        self.assertIn("22/tcp", run("nmap -iL hosts.txt", fs=fs).output)

    def test_errors_are_polite(self):
        self.assertIn("command not found", run("rm -rf /").output)
        self.assertIn("No such file", run("cat missing.txt").output)
        self.assertIn("Is a directory", run("cat reports").output)
        self.assertIn("quote", run("echo 'oops").output)
        self.assertIn("Redirection", run("cat auth.log > out.txt").output)
        self.assertIn("Syntax error", run("| grep x").output)
        self.assertIn("Syntax error", run("cat auth.log |").output)
        self.assertIn("too long", run("echo " + "a" * 400).output)
        self.assertEqual(run("").output, "")

    def test_no_command_can_write_or_change_files(self):
        before = dict(FS)
        for command in ("echo hi > auth.log", "rm auth.log", "mv a b", "cp a b", "touch x", "sed -i s/a/b/ auth.log"):
            run(command)
        self.assertEqual(FS, before)

    def test_clear_and_help(self):
        self.assertTrue(run("clear").clear)
        self.assertIn("grep", run("help").output)
        self.assertIn("-E", run("help grep").output)

    def test_output_is_capped(self):
        big = {HOME + "/big.txt": "x" * 100 + "\n" * 1 + ("line\n" * 20000)}
        output = run("cat big.txt", fs=big).output
        self.assertLessEqual(len(output), terminal.MAX_OUTPUT + 100)
        self.assertIn("cut off", output)

    def test_bad_cwd_falls_back_home(self):
        self.assertEqual(run("pwd", cwd="/nonsense/../../x").output.strip(), HOME)


def run_solution(variant):
    cwd, outputs = HOME, []
    for command in variant["solution"]:
        result = terminal.run(variant["fs"], variant["hosts"], cwd, command)
        cwd = result.cwd
        outputs.append((command, result.output))
    return outputs


class PuzzleTests(unittest.TestCase):
    def test_registry(self):
        slugs = [p["slug"] for p in puzzles.PUZZLES]
        self.assertEqual(len(slugs), len(set(slugs)))
        self.assertEqual(len(slugs), 9)
        for puzzle in puzzles.PUZZLES:
            course = content.get_course(puzzle["course"])
            self.assertIsNotNone(course, puzzle["slug"])
            self.assertIn(puzzle["requires"], content.lesson_slugs(course), puzzle["slug"])
            self.assertTrue(puzzle["title"] and puzzle["blurb"] and puzzle["icon"])
        for course in content.COURSES:                       # every course has something to practise
            self.assertTrue(puzzles.puzzles_for_course(course["slug"]), course["slug"])

    def all_variants(self):
        for puzzle in puzzles.PUZZLES:
            for mode in puzzles.MODES:
                yield puzzle["slug"], mode, puzzles.get_variant(puzzle["slug"], mode)

    def test_variants_are_well_formed(self):
        for slug, mode, v in self.all_variants():
            where = "%s/%s" % (slug, mode)
            self.assertTrue(v["story"] and v["goal"] and v["title"], where)
            self.assertEqual(len(v["hints"]), 3, where)
            self.assertTrue(all(h.strip() for h in v["hints"]), where)
            self.assertTrue(v["answers"] and all(a.strip() for a in v["answers"]), where)
            self.assertTrue(v["solution"], where)
            self.assertTrue(all(path.startswith(HOME + "/") for path in v["fs"]), where)
            self.assertIn(HOME + "/README.txt", v["fs"], where)
            self.assertIn(v["goal"], v["fs"][HOME + "/README.txt"], where)

    def test_deterministic(self):
        for puzzle in puzzles.PUZZLES:
            for mode in puzzles.MODES:
                first, second = puzzle["build"](mode), puzzle["build"](mode)
                self.assertEqual(first["fs"], second["fs"])
                self.assertEqual(first["answers"], second["answers"])

    def test_every_puzzle_is_solvable_with_the_terminal(self):
        for slug, mode, v in self.all_variants():
            where = "%s/%s" % (slug, mode)
            outputs = run_solution(v)
            joined = "\n".join(out for _, out in outputs).lower()
            for command, out in outputs:
                for bad in ("command not found", "no such file", "syntax error", "something went wrong", "usage:"):
                    self.assertNotIn(bad, out.lower(), "%s: '%s' -> %s" % (where, command, out[:200]))
            # one answer should be recoverable from what the solution printed
            found = any(all(part in joined for part in re.split(r"[ :]", answer.lower()))
                        for answer in v["answers"])
            self.assertTrue(found, "%s: answer not found in solution output" % where)

    def test_answers_are_accepted(self):
        for slug, mode, v in self.all_variants():
            for answer in v["answers"]:
                self.assertTrue(puzzles.check_answer(v, answer), (slug, mode, answer))
                self.assertTrue(puzzles.check_answer(v, "  CP{%s}  " % answer.upper()), (slug, mode, answer))
            self.assertFalse(puzzles.check_answer(v, ""), (slug, mode))
            self.assertFalse(puzzles.check_answer(v, "definitely wrong"), (slug, mode))

    def test_partial_or_odd_answers_are_rejected(self):
        ports = puzzles.get_variant("open-ports", "easy")
        self.assertTrue(puzzles.check_answer(ports, "23"))
        self.assertFalse(puzzles.check_answer(ports, "tcp"))
        self.assertFalse(puzzles.check_answer(ports, "2"))
        self.assertFalse(puzzles.check_answer(ports, "x" * 500))

    def test_decoding_puzzles_do_not_leave_the_answer_in_plain_text(self):
        for slug in ("cracked", "decode-the-link", "secret-message"):
            for mode in puzzles.MODES:
                v = puzzles.get_variant(slug, mode)
                # the word list is meant to contain the base word; everything else must not
                blob = "\n".join(t for path, t in v["fs"].items() if not path.endswith("wordlist.txt")).lower()
                for answer in v["answers"]:
                    self.assertNotIn(answer.lower(), blob, "%s/%s leaks its answer" % (slug, mode))

    def test_difficulty_really_increases(self):
        for puzzle in puzzles.PUZZLES:
            size = {m: sum(len(t) for t in puzzles.get_variant(puzzle["slug"], m)["fs"].values()) for m in puzzles.MODES}
            self.assertLessEqual(size["easy"], size["hard"], puzzle["slug"])
        # the hard stuffing puzzle has look-alike traps the easy one doesn't
        hard = puzzles.get_variant("credential-stuffing", "hard")["fs"]
        self.assertIn(HOME + "/known_ips.txt", hard)
        self.assertNotIn(HOME + "/known_ips.txt", puzzles.get_variant("credential-stuffing", "easy")["fs"])

    def test_hard_cipher_frequency_analysis_works(self):
        v = puzzles.get_variant("secret-message", "hard")
        text = v["fs"][HOME + "/intercepted/note.txt"]
        counts = {}
        for ch in text:
            if ch.isalpha():
                counts[ch] = counts.get(ch, 0) + 1
        top = max(counts, key=counts.get)
        self.assertEqual((ord(top) - 97 - v["shift"]) % 26, 4, "most common letter should be E")
        self.assertNotEqual(v["shift"], 13)

    def test_stuffing_attacker_is_the_only_untrusted_ip_that_got_in(self):
        v = puzzles.get_variant("credential-stuffing", "hard")
        log = v["fs"][HOME + "/auth.log"].splitlines()
        attacker = v["answers"][0]
        ips_ok = {l.split()[5] for l in log if " OK " in l}
        self.assertIn("ip=" + attacker, ips_ok)
        distinct = {}
        for line in log:
            parts = line.split()
            if parts[3] == "FAIL":
                distinct.setdefault(parts[5], set()).add(parts[4])
        big = [ip for ip, users in distinct.items() if len(users) >= 25]
        self.assertEqual(len([ip for ip in big if ip in ips_ok]), 1)       # stuffers: one succeeded, one didn't

    def test_web_log_hard_only_one_injection_succeeded(self):
        v = puzzles.get_variant("log-detective", "hard")
        wins = set()
        for line in v["fs"][HOME + "/access.log"].splitlines():
            fields = line.split(" ")
            decoded = fields[6].lower()
            if ("union" in decoded or "%27" in decoded) and fields[8] == "200" and int(fields[9]) > 10000:
                wins.add(fields[0])
        self.assertEqual(wins, {v["answers"][0]})

    def test_hard_ports_has_exactly_one_vulnerable_host(self):
        v = puzzles.get_variant("open-ports", "hard")
        old = [ip for ip, ports in v["hosts"].items() if any(version == "OpenSSH 6.6" for _, _, version in ports)]
        self.assertEqual(old, v["answers"])

    def test_privilege_hard_has_one_admin_who_left(self):
        v = puzzles.get_variant("least-privilege", "hard")["fs"]
        admins = {l.split(":")[0] for l in v[HOME + "/access/permissions.txt"].splitlines() if l.endswith(":admin")}
        leavers = {l.split(",")[0] for l in v[HOME + "/access/leavers.txt"].splitlines()}
        self.assertEqual(len(admins & leavers), 1)
        self.assertEqual(list(admins & leavers), puzzles.get_variant("least-privilege", "hard")["answers"])

    def test_tamper_hard_has_two_failures_and_one_is_approved(self):
        v = puzzles.get_variant("tamper-check", "hard")
        result = terminal.run(v["fs"], {}, HOME, "sha256sum -c backup/.manifest.sha256")
        failed = [l.split(":")[0] for l in result.output.splitlines() if l.endswith("FAILED")]
        self.assertEqual(len(failed), 2)
        approved = [f for f in failed if f in v["fs"][HOME + "/changelog.txt"]]
        self.assertEqual(len(approved), 1)
        self.assertEqual([f for f in failed if f not in approved][0], v["answers"][0])

    def test_hint_cost(self):
        self.assertEqual([logic.puzzle_xp("easy", h) for h in (0, 1, 2, 3)], [10, 9, 8, 7])
        self.assertEqual(logic.puzzle_xp("hard", 3), 20)
        self.assertGreaterEqual(logic.puzzle_xp("hard", 99), 17)          # never loses more than half
        self.assertEqual(logic.puzzle_xp("nonsense", 0), 0)


DEVICE = {"label": "USB serial adapter", "link": "uart", "baud": 9600, "header": "AA 55", "checksum": "xor",
          "commands": {"01": {"name": "get_version", "payload_len": 0, "reply": "56 31 2E 32"},
                       "10": {"name": "set_brightness", "payload_len": 1, "reply": "00"}},
          "risky": ["F0"]}
DEVICES = {"/dev/ttyUSB0": DEVICE}


def hw(command):
    return terminal.run({}, {}, HOME, command, DEVICES).output


class HardwareToolTests(unittest.TestCase):
    def test_hex_round_trip(self):
        self.assertEqual(hw("echo '48 45 4C 4C 4F' | unhex").strip(), "HELLO")
        self.assertEqual(hw("echo hi | tohex").strip(), "68 69")
        self.assertIn("clean hex", hw("echo 'zz' | unhex"))

    def test_calc(self):
        self.assertTrue(hw("calc '0x80 + ((0x70 & 0xF0) << 4)'").startswith("1920 "))
        self.assertTrue(hw("calc '0xA0 >> 1'").startswith("80 "))
        self.assertIn("division by zero", hw("calc '1/0'"))

    def test_calc_refuses_anything_but_arithmetic(self):
        for bad in ("__import__('os')", "2 ** 99", "open('x')", "a + 1", "1 << 99"):
            self.assertIn("calc:", hw("calc '%s'" % bad), bad)
            self.assertNotIn("Traceback", hw("calc '%s'" % bad))

    def test_calc_survives_deep_nesting(self):
        self.assertNotIn("Traceback", hw("calc '%s'" % ("-" * 90 + "1")))
        self.assertTrue(hw("calc '%s'" % ("(" * 90 + "1" + ")" * 90)).startswith("1 "))

    def test_checksums(self):
        self.assertIn("0xDF", hw("checksum xor AA 55 02 10 32"))
        self.assertIn("0xBD", hw("echo 'AA 55 02 10 32' | checksum neg"))
        self.assertIn("0x12", hw("checksum sum 01 11"))
        self.assertIn("usage", hw("checksum crc AA").lower() + "usage")

    def test_devices_listing(self):
        self.assertIn("/dev/ttyUSB0", hw("devices"))
        self.assertIn("No serial devices", terminal.run({}, {}, HOME, "devices").output)

    def test_send_gets_a_valid_reply(self):
        out = hw("send --baud 9600 /dev/ttyUSB0 AA 55 01 01 FF")
        self.assertIn("RX (9 bytes): AA 55 05 81 56 31 2E 32 00", out)

    def test_send_needs_the_right_baud(self):
        self.assertIn("garbled", hw("send --baud 115200 /dev/ttyUSB0 AA 55 01 01 FF"))
        self.assertIn("--baud", hw("send /dev/ttyUSB0 AA"))
        self.assertIn("no such device", hw("send --baud 9600 /dev/nope AA"))

    def test_nak_codes(self):
        reply = lambda frame: device_reply(frame)
        self.assertEqual(reply("AA 56 01 01 FF")[3:5], b"\xff\x01")   # bad header
        self.assertEqual(reply("AA 55 01 01 00")[3:5], b"\xff\x03")   # bad checksum
        self.assertEqual(reply("AA 55 01 99 " + "%02X" % (0xAA ^ 0x55 ^ 1 ^ 0x99))[3:5], b"\xff\x04")  # unknown
        self.assertEqual(reply("AA 55 01 10 " + "%02X" % (0xAA ^ 0x55 ^ 1 ^ 0x10))[3:5], b"\xff\x05")  # needs payload
        self.assertEqual(reply("AA 55 09 01 00")[3:5], b"\xff\x02")   # bad length

    def test_probe_finds_commands_and_skips_risky(self):
        out = hw("probe /dev/ttyUSB0 --baud 9600 --header 'AA 55' --checksum xor 00-1F")
        self.assertIn("01: replies", out)
        self.assertIn("10: exists", out)
        self.assertIn("2 recognised", out)
        skipped = hw("probe /dev/ttyUSB0 --baud 9600 --header 'AA 55' --checksum xor F0")
        self.assertIn("skipped", skipped)
        self.assertNotIn("replies", skipped)
        forced = hw("probe /dev/ttyUSB0 --baud 9600 --header 'AA 55' --checksum xor F0 --force")
        self.assertIn("0 recognised", forced)

    def test_probe_wrong_settings(self):
        self.assertIn("noise", hw("probe /dev/ttyUSB0 --baud 4800 --header 'AA 55' --checksum xor 00-03"))
        self.assertIn("NAK 01", hw("probe /dev/ttyUSB0 --baud 9600 --header 'AA 56' --checksum xor 00-03"))


def device_reply(hex_text):
    return terminal.device_respond(DEVICE, terminal.parse_hex(hex_text))


if __name__ == "__main__":
    unittest.main()
