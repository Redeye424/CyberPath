"""
A tiny *simulated* shell for the CyberPath puzzles.

Nothing here touches the real machine: a "file system" is just a dict of
{"/absolute/path": "file contents"} and a "network" is a dict of fake hosts.
Supports pipes (cmd | cmd), globs (*, ?), and a handful of commands useful for
security puzzles. No Django imports, so it is unit-testable.

    result = run(fs, hosts, cwd, "cat log.txt | grep FAIL | wc -l")
    result.output, result.cwd, result.clear
"""
import base64
import fnmatch
import hashlib
import posixpath
import re
import shlex
import urllib.parse
from collections import namedtuple

HOME = "/home/agent"
MAX_COMMAND = 300
MAX_OUTPUT = 20000
MAX_WORDS = 300          # wordlist size the cracker will read
MAX_CANDIDATES = 100000

Result = namedtuple("Result", "output cwd clear")

USAGE = {
    "help": "help [command]        show the commands you can use",
    "ls": "ls [-a] [-l] [path]    list files (-a shows hidden files)",
    "cd": "cd <dir>              change directory (cd alone goes home)",
    "pwd": "pwd                   show where you are",
    "cat": "cat <file...>         print files",
    "head": "head [-n N] [file]    first N lines (default 10)",
    "tail": "tail [-n N] [file]    last N lines (default 10)",
    "grep": "grep [-i -v -c -n -r -E] <text> [files]   search. Plain text only; with -E you can use "
            "a|b alternatives and ^ $ anchors. Works on pipes too.",
    "wc": "wc [-l -w -c] [file]  count lines, words, characters",
    "sort": "sort [-r -n -u] [file]   sort lines (-n = numeric, -r = reverse)",
    "uniq": "uniq [-c] [file]      collapse repeated lines (sort first!). -c counts them",
    "cut": "cut -d<char> -f<n,n-m> [file]   keep chosen fields. Example: cut -d' ' -f6",
    "echo": "echo [-n] <text>      print text",
    "base64": "base64 [-d] [file]    encode, or decode with -d (also reads pipes)",
    "sha256sum": "sha256sum [-c list] [files]   SHA-256 hashes. -c checks a list of 'hash  file' lines",
    "sha1sum": "sha1sum [-c list] [files]",
    "md5sum": "md5sum [-c list] [files]",
    "rot": "rot <n> [file|text]   shift letters by n (a Caesar cipher). rot13 is rot 13",
    "rot13": "rot13 [file|text]",
    "freq": "freq [file|text]      count letters, most common first (handy for breaking ciphers)",
    "urldecode": "urldecode [file|text]   turn %27 style escapes back into characters",
    "crack": "crack [--rules] <hashes> <wordlist>   simulated password cracker. <hashes> is a file of "
             "'user:hash' or 'user:salt:hash' lines, or one hash. --rules also tries Capitalised words "
             "and 0-99 on the end.",
    "nmap": "nmap <host...>  |  nmap -iL <file>   scan the lab network for open ports",
    "unhex": "unhex [file|text]    turn hex bytes (like 48 45 4C 4C 4F) into text",
    "tohex": "tohex [file|text]    turn text into hex bytes",
    "calc": "calc '<expression>'   integer maths: + - * / // % & | ^ ~ << >> and hex (0x1F) or binary (0b101). "
            "Put the expression in quotes.",
    "checksum": "checksum xor|sum|neg <hex bytes>   checksum byte of a frame. xor = XOR of all bytes, sum = total mod 256, "
                "neg = (256 - sum) mod 256. Also reads a pipe.",
    "devices": "devices               list serial devices plugged into this lab",
    "send": "send --baud <n> <device> <hex bytes>   send bytes to a serial device and show what comes back",
    "probe": "probe <device> --baud <n> --header '<hex>' --checksum xor|sum|neg <range>   try each command byte in a range "
             "(like 00-1F) with an empty payload and report which ones the device recognises. Risky commands are skipped "
             "unless you add --force.",
    "whoami": "whoami                who you are in this lab",
    "clear": "clear                 clear the screen",
}


# ---------------------------------------------------------------------------
# Virtual file system helpers
# ---------------------------------------------------------------------------

class Ctx:
    def __init__(self, fs, hosts, cwd, devices=None):
        self.fs = fs
        self.hosts = hosts
        self.cwd = cwd
        self.devices = devices or {}

    def resolve(self, path):
        if path == "~" or path.startswith("~/"):
            path = HOME + path[1:]
        if not path.startswith("/"):
            path = self.cwd.rstrip("/") + "/" + path
        path = posixpath.normpath(path)
        return "/" + path.lstrip("/") if path.startswith("//") else path

    def is_file(self, path):
        return path in self.fs

    def is_dir(self, path):
        if path == "/":
            return True
        prefix = path + "/"
        return any(key.startswith(prefix) for key in self.fs)

    def listdir(self, path):
        prefix = path.rstrip("/") + "/"
        names = {}
        for key in self.fs:
            if key.startswith(prefix):
                rest = key[len(prefix):]
                name, _, tail = rest.partition("/")
                names[name] = bool(tail) or names.get(name, False)
        return names                       # {name: is_dir}

    def walk_files(self, path):
        prefix = path.rstrip("/") + "/"
        return sorted(key for key in self.fs if key.startswith(prefix))

    def display(self, absolute, typed):
        """Show a path the way the user typed it (relative stays relative)."""
        if typed.startswith("/") or typed.startswith("~"):
            return absolute
        return posixpath.relpath(absolute, self.cwd)

    def expand(self, arg):
        """Expand * and ? against the virtual file system. Returns a list of typed-style paths."""
        if "*" not in arg and "?" not in arg:
            return [arg]
        pattern = self.resolve(arg).split("/")
        candidates = set(self.fs)
        for key in self.fs:                          # directories too
            parts = key.split("/")
            for n in range(2, len(parts)):
                candidates.add("/".join(parts[:n]))
        found = []
        for candidate in sorted(candidates):
            parts = candidate.split("/")
            if len(parts) == len(pattern) and all(fnmatch.fnmatchcase(p, q) for p, q in zip(parts, pattern)):
                found.append(self.display(candidate, arg))
        return found or [arg]

    def read(self, typed, cmd):
        """Return (text, error)."""
        path = self.resolve(typed)
        if path in self.fs:
            return self.fs[path], None
        if self.is_dir(path):
            return None, "%s: %s: Is a directory" % (cmd, typed)
        return None, "%s: %s: No such file or directory" % (cmd, typed)


def _flags(args, with_value=()):
    """Split ['-rn', 'x', 'y'] into ({'r','n'}, ['x','y']). Options in with_value take the next arg."""
    flags, values, rest = set(), {}, []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--":
            rest.extend(args[i + 1:])
            break
        if arg.startswith("-") and len(arg) > 1 and not arg[1:].isdigit():
            if arg.startswith("--"):
                flags.add(arg)
            else:
                letters = arg[1:]
                for pos, letter in enumerate(letters):
                    if letter in with_value:
                        value = letters[pos + 1:]
                        if not value:
                            i += 1
                            value = args[i] if i < len(args) else ""
                        values[letter] = value
                        break
                    flags.add(letter)
        else:
            rest.append(arg)
        i += 1
    return flags, values, rest


def _inputs(ctx, cmd, files, stdin):
    """Yield (name, text) for each file, or stdin. Errors come back as (None, message)."""
    if not files:
        yield "-", stdin if stdin is not None else ""
        return
    for typed in files:
        for item in ctx.expand(typed):
            text, error = ctx.read(item, cmd)
            yield (item, text) if error is None else (None, error)


def _lines(text):
    return text.splitlines()


def _join(lines):
    return "\n".join(lines) + "\n" if lines else ""


# ---------------------------------------------------------------------------
# Commands: fn(ctx, args, stdin) -> output text (errors included in the text)
# ---------------------------------------------------------------------------

def cmd_help(ctx, args, stdin):
    if args and args[0] in USAGE:
        return USAGE[args[0]] + "\n"
    names = sorted(USAGE)
    return ("Commands you can use (pipes like  cat file | grep word | wc -l  work):\n\n"
            + "\n".join("  " + USAGE[name].split("  ")[0].strip() for name in names)
            + "\n\nType 'help <command>' for details. In this window you can also use:\n"
              "  hint            reveal the next hint (costs a little XP)\n"
              "  submit <answer> check your answer\n")


def cmd_pwd(ctx, args, stdin):
    return ctx.cwd + "\n"


def cmd_whoami(ctx, args, stdin):
    return "agent\n"


def cmd_ls(ctx, args, stdin):
    flags, _, paths = _flags(args)
    out = []
    targets = []
    for typed in (paths or ["."]):
        targets.extend(ctx.expand(typed))
    for typed in targets:
        path = ctx.resolve(typed)
        if path in ctx.fs:
            entries = [(typed, False)]
            header = None
        elif ctx.is_dir(path):
            entries = sorted(ctx.listdir(path).items())
            header = typed if len(targets) > 1 else None
        else:
            out.append("ls: cannot access '%s': No such file or directory" % typed)
            continue
        if header:
            out.append(header + ":")
        shown = [(n, d) for n, d in entries if "a" in flags or not n.startswith(".") or typed == n]
        if "l" in flags:
            for name, is_dir in shown:
                size = len(ctx.fs.get(path if header is None and path in ctx.fs else path + "/" + name, "")) if not is_dir else 4096
                out.append("%s agent %6d %s" % ("drwxr-xr-x" if is_dir else "-rw-r--r--", size, name + ("/" if is_dir else "")))
        else:
            out.append("  ".join(n + ("/" if d else "") for n, d in shown))
    return _join(out)


def cmd_cd(ctx, args, stdin):
    return ""          # handled in run() because it changes the working directory


def cmd_cat(ctx, args, stdin):
    out = []
    for name, text in _inputs(ctx, "cat", args, stdin):
        out.append(text + "\n" if name is None else text if text.endswith("\n") or not text else text + "\n")
    return "".join(out)


def _head_tail(ctx, args, stdin, cmd):
    count, rest, i = 10, [], 0
    while i < len(args):
        arg = args[i]
        if arg == "-n" and i + 1 < len(args):
            i += 1
            count = args[i]
        elif arg.startswith("-n") and arg[2:].lstrip("+").isdigit():
            count = arg[2:]
        elif arg.startswith("-") and arg[1:].isdigit():
            count = arg[1:]
        else:
            rest.append(arg)
        i += 1
    try:
        count = max(0, int(count))
    except ValueError:
        return "%s: invalid number of lines\n" % cmd
    out = []
    for name, text in _inputs(ctx, cmd, rest, stdin):
        if name is None:
            out.append(text + "\n")
            continue
        lines = _lines(text)
        picked = lines[:count] if cmd == "head" else (lines[-count:] if count else [])
        out.append(_join(picked))
    return "".join(out)


def cmd_head(ctx, args, stdin):
    return _head_tail(ctx, args, stdin, "head")


def cmd_tail(ctx, args, stdin):
    return _head_tail(ctx, args, stdin, "tail")


def _matcher(pattern, extended, ignore_case):
    alternatives = pattern.split("|") if extended else [pattern]
    compiled = []
    for alt in alternatives:
        start, end = alt.startswith("^"), alt.endswith("$") and len(alt) > 1
        core = alt[1 if start else 0: len(alt) - 1 if end else len(alt)]
        compiled.append((start, end, core.lower() if ignore_case else core))

    def match(line):
        text = line.lower() if ignore_case else line
        for start, end, core in compiled:
            if start and end:
                ok = text == core
            elif start:
                ok = text.startswith(core)
            elif end:
                ok = text.endswith(core)
            else:
                ok = core in text
            if ok:
                return True
        return False
    return match


def cmd_grep(ctx, args, stdin):
    flags, _, rest = _flags(args)
    if not rest:
        return "usage: grep [-i -v -c -n -r -E] <text> [files]\n"
    pattern, files = rest[0], rest[1:]
    if len(pattern) > 200:
        return "grep: pattern too long\n"
    match = _matcher(pattern, "E" in flags, "i" in flags)
    invert, count_only, numbers, recursive = "v" in flags, "c" in flags, "n" in flags, "r" in flags

    sources = []
    if recursive:
        for typed in (files or ["."]):
            for item in ctx.expand(typed):
                path = ctx.resolve(item)
                if path in ctx.fs:
                    sources.append((item, ctx.fs[path]))
                elif ctx.is_dir(path):
                    for key in ctx.walk_files(path):
                        sources.append((ctx.display(key, item if item.startswith(("/", "~")) else item), ctx.fs[key]))
                else:
                    sources.append((None, "grep: %s: No such file or directory" % item))
        show_names = True
    else:
        sources = list(_inputs(ctx, "grep", files, stdin))
        show_names = len(sources) > 1

    out = []
    for name, text in sources:
        if name is None:
            out.append(text)
            continue
        hits = 0
        for number, line in enumerate(_lines(text), 1):
            if match(line) != invert:
                hits += 1
                if not count_only:
                    prefix = (name + ":" if show_names and name != "-" else "") + (str(number) + ":" if numbers else "")
                    out.append(prefix + line)
        if count_only:
            out.append((name + ":" if show_names and name != "-" else "") + str(hits))
    return _join(out)


def cmd_wc(ctx, args, stdin):
    flags, _, files = _flags(args)
    out = []
    for name, text in _inputs(ctx, "wc", files, stdin):
        if name is None:
            out.append(text)
            continue
        numbers = []
        if not flags or "l" in flags:
            numbers.append(len(_lines(text)))
        if not flags or "w" in flags:
            numbers.append(len(text.split()))
        if not flags or "c" in flags:
            numbers.append(len(text.encode()))
        out.append(" ".join(str(n) for n in numbers) + ("" if name == "-" else " " + name))
    return _join(out)


_NUM = re.compile(r"\s*(-?\d+(?:\.\d+)?)")


def cmd_sort(ctx, args, stdin):
    flags, _, files = _flags(args)
    lines = []
    for name, text in _inputs(ctx, "sort", files, stdin):
        if name is None:
            return text + "\n"
        lines.extend(_lines(text))
    if "n" in flags:
        def key(line):
            m = _NUM.match(line)
            return (float(m.group(1)) if m else float("-inf"), line)
        lines.sort(key=key)
    else:
        lines.sort()
    if "r" in flags:
        lines.reverse()
    if "u" in flags:
        seen, unique = set(), []
        for line in lines:
            if line not in seen:
                seen.add(line)
                unique.append(line)
        lines = unique
    return _join(lines)


def cmd_uniq(ctx, args, stdin):
    flags, _, files = _flags(args)
    out, previous, count = [], None, 0
    lines = []
    for name, text in _inputs(ctx, "uniq", files, stdin):
        if name is None:
            return text + "\n"
        lines.extend(_lines(text))
    for line in lines + [None]:
        if line == previous and line is not None:
            count += 1
            continue
        if previous is not None:
            out.append(("%7d %s" % (count, previous)) if "c" in flags else previous)
        previous, count = line, 1
    return _join(out)


def _field_list(spec):
    wanted = []
    for part in spec.split(","):
        if "-" in part:
            low, _, high = part.partition("-")
            if low.isdigit() and high == "":
                wanted.extend(range(int(low), 201))               # "43-" means from field 43 onwards
            elif low.isdigit() and high.isdigit():
                wanted.extend(range(int(low), int(high) + 1))
        elif part.isdigit():
            wanted.append(int(part))
    return wanted[:200]


def cmd_cut(ctx, args, stdin):
    _, values, files = _flags(args, with_value=("d", "f"))
    delimiter, spec = values.get("d", "\t"), values.get("f", "")
    wanted = _field_list(spec)
    if not wanted or len(delimiter) != 1:
        return "usage: cut -d<one character> -f<fields>   e.g. cut -d' ' -f6\n"
    out = []
    for name, text in _inputs(ctx, "cut", files, stdin):
        if name is None:
            out.append(text)
            continue
        for line in _lines(text):
            if delimiter not in line:
                out.append(line)
                continue
            parts = line.split(delimiter)
            out.append(delimiter.join(parts[i - 1] for i in wanted if 1 <= i <= len(parts)))
    return _join(out)


def cmd_echo(ctx, args, stdin):
    newline = True
    if args and args[0] == "-n":
        newline, args = False, args[1:]
    return " ".join(args) + ("\n" if newline else "")


def cmd_base64(ctx, args, stdin):
    flags, _, files = _flags(args)
    out = []
    for name, text in _inputs(ctx, "base64", files, stdin):
        if name is None:
            out.append(text + "\n")
            continue
        if "d" in flags or "--decode" in flags:
            cleaned = "".join(text.split())
            try:
                raw = base64.b64decode(cleaned + "=" * (-len(cleaned) % 4), validate=True)
            except ValueError:
                out.append("base64: invalid input\n")
                continue
            out.append(raw.decode("utf-8", "replace"))
        else:
            out.append(base64.b64encode(text.encode()).decode() + "\n")
    return "".join(out)


def _hash_cmd(algorithm):
    def run_hash(ctx, args, stdin):
        flags, values, files = _flags(args, with_value=("c",))
        if "c" in values:
            return _check_sums(ctx, algorithm, values["c"])
        out = []
        for name, text in _inputs(ctx, algorithm + "sum", files, stdin):
            if name is None:
                out.append(text + "\n")
            else:
                out.append("%s  %s\n" % (hashlib.new(algorithm, text.encode()).hexdigest(), name))
        return "".join(out)
    return run_hash


def _check_sums(ctx, algorithm, listfile):
    text, error = ctx.read(listfile, algorithm + "sum")
    if error:
        return error + "\n"
    out, failed, missing = [], 0, 0
    for line in _lines(text):
        parts = line.strip().split(None, 1)
        if len(parts) != 2:
            continue
        expected, target = parts[0].lower(), parts[1].lstrip("*")
        content, err = ctx.read(target, algorithm + "sum")
        if err:
            out.append("%s: FAILED open or read" % target)
            missing += 1
        elif hashlib.new(algorithm, content.encode()).hexdigest() == expected:
            out.append("%s: OK" % target)
        else:
            out.append("%s: FAILED" % target)
            failed += 1
    if failed:
        out.append("%ssum: WARNING: %d computed checksum%s did NOT match" % (algorithm, failed, "" if failed == 1 else "s"))
    if missing:
        out.append("%ssum: WARNING: %d listed file%s could not be read" % (algorithm, missing, "" if missing == 1 else "s"))
    return _join(out)


def _rotate(text, shift):
    result = []
    for ch in text:
        if "a" <= ch <= "z":
            result.append(chr((ord(ch) - 97 + shift) % 26 + 97))
        elif "A" <= ch <= "Z":
            result.append(chr((ord(ch) - 65 + shift) % 26 + 65))
        else:
            result.append(ch)
    return "".join(result)


def _text_input(ctx, args, stdin, cmd):
    """File if the argument names one, else the words typed, else the pipe."""
    if args:
        joined = " ".join(args)
        text, error = ctx.read(args[0], cmd) if len(args) == 1 else (None, "x")
        return (text if error is None else joined), None
    return (stdin if stdin is not None else ""), None


def cmd_rot(ctx, args, stdin):
    if not args:
        return "usage: rot <number> [file|text]\n"
    try:
        shift = int(args[0])
    except ValueError:
        return "rot: first argument must be a number, e.g. rot 3\n"
    text, _ = _text_input(ctx, args[1:], stdin, "rot")
    return _rotate(text, shift % 26) + ("" if text.endswith("\n") else "\n")


def cmd_rot13(ctx, args, stdin):
    text, _ = _text_input(ctx, args, stdin, "rot13")
    return _rotate(text, 13) + ("" if text.endswith("\n") else "\n")


def cmd_freq(ctx, args, stdin):
    text, _ = _text_input(ctx, args, stdin, "freq")
    counts = {}
    for ch in text.lower():
        if "a" <= ch <= "z":
            counts[ch] = counts.get(ch, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:8]
    return _join(["%s  %d" % (letter, n) for letter, n in ranked]) or "no letters found\n"


def cmd_urldecode(ctx, args, stdin):
    text, _ = _text_input(ctx, args, stdin, "urldecode")
    return urllib.parse.unquote(text) + ("" if text.endswith("\n") else "\n")


_ALGOS = {32: "md5", 40: "sha1", 64: "sha256"}


def _candidates(words, rules):
    for word in words:
        yield word
    if rules:
        for base in words:
            for form in {base, base.capitalize()}:
                if form != base:
                    yield form
                for n in range(100):
                    yield form + str(n)


def cmd_crack(ctx, args, stdin):
    flags, _, rest = _flags(args)
    if len(rest) != 2:
        return USAGE["crack"] + "\n"
    target, wordlist = rest
    words_text, error = ctx.read(wordlist, "crack")
    if error:
        return error + "\n"
    words = [w.strip() for w in _lines(words_text) if w.strip()][:MAX_WORDS]

    source, error = ctx.read(target, "crack")
    entries = []
    for line in (_lines(source) if error is None else [target]):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(":")
        if len(parts) == 1:
            entries.append(("hash", "", parts[0].lower()))
        elif len(parts) == 2:
            entries.append((parts[0], "", parts[1].lower()))
        elif len(parts) == 3:
            entries.append((parts[0], parts[1], parts[2].lower()))
    if not entries:
        return "crack: no hashes found\n"

    out = ["[*] %d hash%s, %d words%s" % (len(entries), "" if len(entries) == 1 else "es", len(words),
                                         ", rules on" if "--rules" in flags else "")]
    cracked = 0
    for user, salt, digest in entries:
        algorithm = _ALGOS.get(len(digest))
        if algorithm is None or any(c not in "0123456789abcdef" for c in digest):
            out.append("[-] %s: unrecognised hash format" % user)
            continue
        found = None
        for tried, word in enumerate(_candidates(words, "--rules" in flags)):
            if tried >= MAX_CANDIDATES:
                break
            if hashlib.new(algorithm, (salt + word).encode()).hexdigest() == digest:
                found = word
                break
        if found is None:
            out.append("[-] %s: not found" % user)
        else:
            cracked += 1
            out.append("[+] %s: %s" % (user, found))
    out.append("[*] cracked %d of %d" % (cracked, len(entries)))
    return _join(out)


def cmd_nmap(ctx, args, stdin):
    targets, i = [], 0
    while i < len(args):
        arg = args[i]
        if arg == "-iL" and i + 1 < len(args):
            i += 1
            text, error = ctx.read(args[i], "nmap")
            if error:
                return error + "\n"
            targets.extend(line.strip() for line in _lines(text) if line.strip() and not line.startswith("#"))
        elif not arg.startswith("-"):
            targets.append(arg)
        i += 1
    if not targets:
        return "usage: nmap <host...>  or  nmap -iL <file>\n"
    out = ["Starting scan of %d host%s" % (len(targets[:64]), "" if len(targets) == 1 else "s"), ""]
    for host in targets[:64]:
        out.append("Scan report for %s" % host)
        ports = ctx.hosts.get(host)
        if ports is None:
            out.extend(["Host seems down or doesn't exist.", ""])
            continue
        out.append("PORT      STATE SERVICE   VERSION")
        for port, service, version in ports:
            out.append("%s%s%s%s" % (("%d/tcp" % port).ljust(10), "open".ljust(6), service.ljust(10), version))
        out.append("")
    return _join(out)


# ---------------------------------------------------------------------------
# Hardware helpers: hex, arithmetic, checksums and simulated serial devices
# ---------------------------------------------------------------------------

import ast  # noqa: E402
import operator  # noqa: E402

_HEX_CLEAN = re.compile(r"0x|[\s,:-]", re.IGNORECASE)


def parse_hex(text):
    """'AA 55 0x01,ff' -> b'\xaa\x55\x01\xff', or None if it isn't clean hex."""
    cleaned = _HEX_CLEAN.sub("", text)
    if not cleaned or len(cleaned) % 2 or any(c not in "0123456789abcdefABCDEF" for c in cleaned):
        return None
    return bytes.fromhex(cleaned)


def hex_bytes(data):
    return " ".join("%02X" % b for b in data)


def cmd_unhex(ctx, args, stdin):
    text, _ = _text_input(ctx, args, stdin, "unhex")
    data = parse_hex(text)
    if data is None:
        return "unhex: that isn't clean hex. Use pairs of digits like 48 45 4C 4C 4F\n"
    shown = "".join(chr(b) if 32 <= b < 127 else "." for b in data)
    return shown + "\n"


def cmd_tohex(ctx, args, stdin):
    text, _ = _text_input(ctx, args, stdin, "tohex")
    return hex_bytes(text.rstrip("\n").encode("utf-8")) + "\n"


_BIN_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod, ast.BitAnd: operator.and_, ast.BitOr: operator.or_, ast.BitXor: operator.xor,
    ast.LShift: operator.lshift, ast.RShift: operator.rshift, ast.Div: operator.truediv,
}
_UNARY_OPS = {ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Invert: operator.invert}


def _eval_node(node, depth=0):
    if depth > 30:
        raise ValueError("expression too deep")
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, depth + 1)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        if isinstance(node.value, int) and abs(node.value) > 10 ** 18:
            raise ValueError("number too large")
        return node.value
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_node(node.operand, depth + 1))
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left, right = _eval_node(node.left, depth + 1), _eval_node(node.right, depth + 1)
        if isinstance(node.op, (ast.LShift, ast.RShift)) and not (0 <= right <= 64):
            raise ValueError("shift must be between 0 and 64")
        return _BIN_OPS[type(node.op)](left, right)
    raise ValueError("only numbers and + - * / // % & | ^ ~ << >> are allowed")


def cmd_calc(ctx, args, stdin):
    expression = " ".join(args) if args else (stdin or "").strip()
    if not expression or len(expression) > 200:
        return "usage: calc '<expression>'   e.g. calc '0x80 + ((0x70 & 0xF0) << 4)'\n"
    try:
        value = _eval_node(ast.parse(expression, mode="eval"))
    except ZeroDivisionError:
        return "calc: division by zero\n"
    except (ValueError, SyntaxError, TypeError, OverflowError, RecursionError, MemoryError) as error:
        return "calc: %s\n" % (error if isinstance(error, ValueError) else "that isn't a valid expression")
    if isinstance(value, float):
        value = int(value) if value == int(value) else round(value, 4)
    if isinstance(value, int) and value >= 0:
        return "%d  (0x%X, 0b%s)\n" % (value, value, bin(value)[2:])
    return "%s\n" % value


def _checksum(kind, data):
    total = sum(data) & 0xFF
    if kind == "xor":
        result = 0
        for byte in data:
            result ^= byte
        return result
    if kind == "sum":
        return total
    if kind == "neg":
        return (-total) & 0xFF
    raise ValueError(kind)


def cmd_checksum(ctx, args, stdin):
    if not args or args[0] not in ("xor", "sum", "neg"):
        return USAGE["checksum"] + "\n"
    data = parse_hex(" ".join(args[1:])) if len(args) > 1 else parse_hex(stdin or "")
    if data is None:
        return "checksum: give the frame as hex bytes, e.g. checksum xor AA 55 02 10 32\n"
    value = _checksum(args[0], data)
    return "%s of %s = 0x%02X (%d)\n" % (args[0], hex_bytes(data), value, value)


# --- simulated serial devices ---------------------------------------------------------

NAK_CODES = {1: "bad header", 2: "bad length", 3: "bad checksum", 4: "unknown command", 5: "wrong payload length"}


def _frame(header, body, kind):
    data = header + body
    return data + bytes([_checksum(kind, data)])


def device_respond(device, request):
    """
    A tiny protocol: HEADER | LEN | CMD | PAYLOAD | CHK, where LEN = 1 + payload bytes and CHK covers everything
    before it. Replies use CMD|0x80. Errors reply with command 0xFF and a code (1 header, 2 length, 3 checksum,
    4 unknown command, 5 wrong payload length).
    """
    header = parse_hex(device["header"]) or b""
    kind = device["checksum"]

    def nak(code):
        return _frame(header, bytes([2, 0xFF, code]), kind)

    if request[:len(header)] != header:
        return nak(1)
    if len(request) < len(header) + 3:
        return nak(2)
    length = request[len(header)]
    if length < 1 or len(request) != len(header) + 1 + length + 1:
        return nak(2)
    if request[-1] != _checksum(kind, request[:-1]):
        return nak(3)
    command = request[len(header) + 1]
    payload = request[len(header) + 2:-1]
    spec = device["commands"].get("%02X" % command)
    if spec is None:
        return nak(4)
    if len(payload) != spec.get("payload_len", 0):
        return nak(5)
    reply = parse_hex(spec.get("reply", "")) or b""
    return _frame(header, bytes([1 + len(reply), command | 0x80]) + reply, kind)


def _garble(request, device):
    """What the receiver 'hears' at the wrong baud rate: stable noise that depends on the request."""
    seed = hashlib.sha256(bytes(request) + str(device.get("baud", 0)).encode()).digest()
    return bytes(b | 0x01 if i % 2 else b & 0xFE for i, b in enumerate(seed[:5]))


def _options(args, names, flags=()):
    """Pull --name value / --name=value options out of args. Returns (values, found_flags, rest)."""
    values, found, rest, i = {}, set(), [], 0
    while i < len(args):
        arg = args[i]
        key, eq, inline = arg.partition("=")
        if key in names:
            if eq:
                values[key] = inline
            elif i + 1 < len(args):
                i += 1
                values[key] = args[i]
            else:
                values[key] = ""
        elif arg in flags:
            found.add(arg)
        else:
            rest.append(arg)
        i += 1
    return values, found, rest


def cmd_devices(ctx, args, stdin):
    if not ctx.devices:
        return "No serial devices detected.\n"
    return _join(["%-16s %s" % (name, spec.get("label", "serial device")) for name, spec in sorted(ctx.devices.items())])


def _device_or_error(ctx, name, cmd):
    device = ctx.devices.get(name)
    if device is None:
        return None, "%s: no such device '%s'. Type 'devices' to list them.\n" % (cmd, name)
    return device, None


def cmd_send(ctx, args, stdin):
    values, _, rest = _options(args, ("--baud",))
    if len(rest) < 2:
        return USAGE["send"] + "\n"
    device, error = _device_or_error(ctx, rest[0], "send")
    if error:
        return error
    request = parse_hex(" ".join(rest[1:]))
    if request is None or len(request) > 64:
        return "send: give 1 to 64 bytes as hex, e.g. send --baud 9600 %s AA 55 01 01 FF\n" % rest[0]
    if "--baud" not in values or not values["--baud"].isdigit():
        return "send: this is a serial device, so tell me the speed: add --baud <number>\n"
    out = ["TX (%d bytes): %s" % (len(request), hex_bytes(request))]
    if int(values["--baud"]) != device.get("baud"):
        noise = _garble(request, dict(device, baud=int(values["--baud"])))
        out.append("RX (%d bytes): %s   <- garbled: line noise, the baud rate is probably wrong" % (len(noise), hex_bytes(noise)))
        return _join(out)
    reply = device_respond(device, request)
    out.append("RX (%d bytes): %s" % (len(reply), hex_bytes(reply)))
    return _join(out)


_RANGE = re.compile(r"^([0-9A-Fa-f]{1,2})(?:-([0-9A-Fa-f]{1,2}))?$")


def cmd_probe(ctx, args, stdin):
    values, found, rest = _options(args, ("--baud", "--header", "--checksum"), flags=("--force",))
    if len(rest) != 2 or "--baud" not in values or "--header" not in values or "--checksum" not in values:
        return USAGE["probe"] + "\n"
    device, error = _device_or_error(ctx, rest[0], "probe")
    if error:
        return error
    header = parse_hex(values["--header"])
    kind = values["--checksum"]
    match = _RANGE.match(rest[1])
    if header is None or len(header) > 4 or kind not in ("xor", "sum", "neg") or not match or not values["--baud"].isdigit():
        return USAGE["probe"] + "\n"
    low = int(match.group(1), 16)
    high = int(match.group(2), 16) if match.group(2) else low
    if high < low or high - low > 255:
        return "probe: the range must go upwards, like 00-1F\n"
    if int(values["--baud"]) != device.get("baud"):
        return "probe: nothing but line noise came back. The baud rate is probably wrong.\n"

    risky = {int(x, 16) for x in device.get("risky", [])}
    out, exists, scanned, skipped = [], 0, 0, 0
    for command in range(low, high + 1):
        if command in risky and "--force" not in found:
            out.append("%02X: skipped (this command is marked risky in your notes; --force overrides)" % command)
            skipped += 1
            continue
        scanned += 1
        reply = device_respond(device, _frame(header, bytes([1, command]), kind))
        reply_header = len(parse_hex(device["header"]) or b"")
        if reply[reply_header + 1] == 0xFF:
            code = reply[reply_header + 2]
            if code == 4:
                continue                                      # unknown command: stay quiet
            if code == 5:
                out.append("%02X: exists, but not with an empty payload (NAK 05 wrong payload length)" % command)
                exists += 1
                continue
            out.append("device rejected our frame: NAK %02X (%s). Check --header and --checksum." % (code, NAK_CODES.get(code, "?")))
            return _join(out)
        out.append("%02X: replies %s" % (command, hex_bytes(reply)))
        exists += 1
    out.append("scanned %d command%s, %d recognised%s" % (scanned, "" if scanned == 1 else "s", exists,
                                                         ", %d skipped" % skipped if skipped else ""))
    return _join(out)


COMMANDS = {
    "help": cmd_help, "pwd": cmd_pwd, "whoami": cmd_whoami, "ls": cmd_ls, "cd": cmd_cd, "cat": cmd_cat,
    "head": cmd_head, "tail": cmd_tail, "grep": cmd_grep, "wc": cmd_wc, "sort": cmd_sort, "uniq": cmd_uniq,
    "cut": cmd_cut, "echo": cmd_echo, "base64": cmd_base64, "sha256sum": _hash_cmd("sha256"),
    "sha1sum": _hash_cmd("sha1"), "md5sum": _hash_cmd("md5"), "rot": cmd_rot, "rot13": cmd_rot13,
    "freq": cmd_freq, "urldecode": cmd_urldecode, "crack": cmd_crack, "nmap": cmd_nmap,
    "unhex": cmd_unhex, "tohex": cmd_tohex, "calc": cmd_calc, "checksum": cmd_checksum,
    "devices": cmd_devices, "send": cmd_send, "probe": cmd_probe,
}


# ---------------------------------------------------------------------------
# Running a command line
# ---------------------------------------------------------------------------

def _tokenise(line):
    lexer = shlex.shlex(line, posix=True, punctuation_chars="|")
    lexer.whitespace_split = True
    return list(lexer)


def run(fs, hosts, cwd, line, devices=None):
    """Run one command line. Never raises."""
    ctx = Ctx(fs, hosts, cwd if cwd and ctx_is_dir(fs, cwd) else HOME, devices)
    line = (line or "").strip()
    if not line:
        return Result("", ctx.cwd, False)
    if len(line) > MAX_COMMAND:
        return Result("Command too long.\n", ctx.cwd, False)
    try:
        tokens = _tokenise(line)
    except ValueError:
        return Result("Syntax error: a quote was opened but never closed.\n", ctx.cwd, False)

    commands, current = [], []
    for token in tokens:
        if set(token) == {"|"}:
            if token != "|" or not current:
                return Result("Syntax error near '|'.\n", ctx.cwd, False)
            commands.append(current)
            current = []
        elif token in {">", ">>", "<", "&&", ";", "&"}:
            return Result("Redirection, ; and && aren't available in this lab. Use pipes (|).\n", ctx.cwd, False)
        else:
            current.append(token)
    if not current:
        return Result("Syntax error near '|'.\n", ctx.cwd, False)
    commands.append(current)

    if len(commands) == 1 and commands[0][0] == "clear":
        return Result("", ctx.cwd, True)

    stdin, new_cwd = None, ctx.cwd
    for parts in commands:
        name, args = parts[0], parts[1:]
        if name == "cd":
            target = ctx.resolve(args[0]) if args else HOME
            if ctx.is_dir(target):
                if len(commands) == 1:
                    new_cwd = target
                output = ""
            else:
                output = "cd: %s: %s\n" % (args[0] if args else "", "Not a directory" if target in fs else "No such file or directory")
        elif name in COMMANDS:
            try:
                output = COMMANDS[name](ctx, args, stdin)
            except Exception:                                      # a bug must not break the lab
                output = "%s: something went wrong running that.\n" % name
        else:
            output = "%s: command not found. Type 'help' to see what's available.\n" % name
        stdin = output

    output = stdin or ""
    if len(output) > MAX_OUTPUT:
        output = output[:MAX_OUTPUT] + "\n... (output cut off; try grep, head or tail)\n"
    return Result(output, new_cwd, False)


def ctx_is_dir(fs, path):
    return Ctx(fs, {}, HOME).is_dir(posixpath.normpath(path)) if path.startswith("/") else False
