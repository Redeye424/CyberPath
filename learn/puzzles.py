"""
Terminal puzzles: 9 puzzles x 3 difficulties (easy / normal / hard).

Each puzzle's ``build(mode)`` returns a *variant*:
    story, goal       text shown to the learner
    fs, hosts         the fake file system / network used by learn.terminal
    answers           accepted answers (normalised). Never sent to the browser.
    hints             three hints, each costs a little XP
    solution          a list of commands that solve it (used only by the tests)

Everything is generated from a fixed seed per puzzle+mode, so a puzzle is the same
on every server restart and for every learner.
"""
import base64
import hashlib
import posixpath
import random
import urllib.parse
from functools import lru_cache

from .terminal import HOME

MODES = ("easy", "normal", "hard")
MODE_LABELS = {"easy": "Easy", "normal": "Normal", "hard": "Hard"}

USERS = ["alice", "bob", "carol", "dave", "erin", "frank", "grace", "heidi", "ivan", "judy", "mallory",
         "niaj", "olivia", "peggy", "rupert", "sybil", "trent", "victor", "wendy", "zoe"]

WORDS = ("password dragon sunshine letmein monkey football shadow master qwerty welcome princess superman "
         "batman trustno iloveyou starwars summer winter flower hello freedom whatever jordan ginger pepper "
         "cookie orange banana purple silver yellow maggie tigger soccer hockey killer george andrew charlie "
         "daniel hunter buster thomas robert michael jessica ashley nicole jennifer joshua amanda matrix cheese "
         "coffee rocket guitar pirate wizard ninja falcon thunder lucky magic mickey snoopy diamond chocolate "
         "cricket badger london paris tiger bubbles peanut hammer internet computer service michelle jasmine "
         "galaxy planet castle dolphin penguin panther phoenix spartan viking knight archer ranger sailor "
         "captain pilot doctor teacher student bridge garden forest island river ocean mountain canyon desert "
         "meadow harbor lantern granite orchid comet").split()


def _rng(slug, mode):
    return random.Random("%s/%s" % (slug, mode))


def _files(mapping, extra_readme):
    """Put relative paths under the home folder and add a README."""
    fs = {HOME + "/" + path: text for path, text in mapping.items()}
    fs[HOME + "/README.txt"] = extra_readme
    return fs


def _sha(algorithm, text):
    return hashlib.new(algorithm, text.encode()).hexdigest()


def _times(rng, count, start_hour=0, end_hour=23):
    """Sorted list of 'HH:MM:SS' strings."""
    seconds = sorted(rng.sample(range(start_hour * 3600, end_hour * 3600), count))
    return ["%02d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60) for s in seconds]


def _readme(title, story, goal):
    return ("=== %s ===\n\n%s\n\nGOAL: %s\n\nType 'help' to see your tools. Everything here is a "
            "simulation: nothing you type touches a real system.\n" % (title, story, goal))


# ---------------------------------------------------------------------------
# 1. Tamper check  (crypto)
# ---------------------------------------------------------------------------

def build_tamper(mode):
    rng = _rng("tamper-check", mode)
    count = {"easy": 4, "normal": 6, "hard": 9}[mode]
    names = rng.sample(["budget", "payroll", "invoices", "vendors", "audit", "forecast", "headcount",
                        "contracts", "expenses", "roadmap", "payments", "taxes"], count)
    folders = ["reports"] if mode != "hard" else ["reports/finance", "reports/hr", "reports/ops"]
    originals, paths = {}, []
    for name in names:
        path = "%s/%s_q3.txt" % (rng.choice(folders), name)
        originals[path] = "Report: %s\nOwner: %s\nTotal: %d\nApproved by: %s\nStatus: final\n" % (
            name.title(), rng.choice(USERS), rng.randint(10000, 99999), rng.choice(USERS))
        paths.append(path)
    paths.sort()
    manifest = "".join("%s  %s\n" % (_sha("sha256", originals[p]), p) for p in paths)

    live = dict(originals)
    if mode == "hard":
        approved, bad = rng.sample(paths, 2)
        live[approved] = originals[approved].replace("Status: final", "Status: final (revised)")
    else:
        bad = rng.choice(paths)
    live[bad] = originals[bad].replace("Total: ", "Total: 1").replace("Total: 1", "Total: 9", 1)

    files = dict(live)
    if mode == "easy":
        files["manifest.sha256"] = manifest
    else:
        files["backup/.manifest.sha256"] = manifest
        files["reports/notes.txt"] = "Remember: the manifest is written before the nightly upload.\n"
    if mode == "hard":
        files["changelog.txt"] = ("Approved edits this quarter\n---------------------------\n"
                                  "%s  revised wording, ticket 4821, approved by the finance manager\n"
                                  "(nothing else was approved)\n" % approved)
    story = ("A backup server keeps finance reports. Every night a manifest of SHA-256 hashes is written "
             "BEFORE the files are uploaded. Since then, someone has edited a report.")
    goal = ("Submit the file name that no longer matches its hash"
            + (" and was NOT an approved change." if mode == "hard" else "."))
    check = "manifest.sha256" if mode == "easy" else "backup/.manifest.sha256"
    return {
        "title": "Tamper check", "story": story, "goal": goal,
        "fs": _files(files, _readme("Tamper check", story, goal)), "hosts": {},
        "answers": [bad, posixpath.basename(bad)],
        "solution": (["ls"] if mode == "easy" else ["ls -a backup"]) + ["sha256sum -c " + check],
        "hints": [
            "The list of known-good hashes is a hidden file (its name starts with a dot). Use ls -a on the folder that holds the backup to see it.",
            "Replace <list> with the real file name (do not type the < >): sha256sum -c backup/NAME. It re-hashes every file in that list and prints OK or FAILED.",
            ("Look for the FAILED line. In hard mode two files fail: read changelog.txt to see which "
             "one was approved." if mode == "hard" else "The file name on the FAILED line is the answer."),
        ],
    }


# ---------------------------------------------------------------------------
# 2. Least privilege  (foundations)
# ---------------------------------------------------------------------------

def build_privilege(mode):
    rng = _rng("least-privilege", mode)
    count = {"easy": 6, "normal": 10, "hard": 14}[mode]
    people = rng.sample(USERS, count)
    other = ["Marketing", "Sales", "Finance", "HR", "Legal"]
    depts = {p: rng.choice(other) for p in people}
    roles = {p: rng.choice(["viewer", "editor", "editor"]) for p in people}
    admin_ok = {"easy": 2, "normal": 3, "hard": 3}[mode]
    ok_people, rest = people[:admin_ok], people[admin_ok:]
    for p in ok_people:
        depts[p], roles[p] = rng.choice(["IT", "Security"]) if mode != "easy" else "IT", "admin"
    target, rest = rest[0], rest[1:]
    depts[target] = rng.choice(other)
    roles[target] = "admin"
    files = {
        "access/permissions.txt": "".join("%s:%s\n" % (p, roles[p]) for p in sorted(people)),
        "access/departments.txt": "".join("%s:%s\n" % (p, depts[p]) for p in sorted(people)),
    }
    if mode == "normal":
        decoy = rest[0]
        depts[decoy] = "Security"
        files["access/departments.txt"] = "".join("%s:%s\n" % (p, depts[p]) for p in sorted(people))
    if mode == "hard":
        # a second non-IT admin who is a current, approved exception; the target has LEFT the company
        exception = rest[0]
        roles[exception], depts[exception] = "admin", "Finance"
        leavers = [target] + rest[1:4]
        files["access/permissions.txt"] = "".join("%s:%s\n" % (p, roles[p]) for p in sorted(people))
        files["access/departments.txt"] = "".join("%s:%s\n" % (p, depts[p]) for p in sorted(people))
        files["access/leavers.txt"] = "".join("%s,left=2026-%02d-%02d\n" % (p, rng.randint(6, 10), rng.randint(1, 28))
                                              for p in sorted(leavers))
        files["access/audit_notes.txt"] = ("Approved exception: %s keeps admin for the year-end close (ticket 5102).\n"
                                           "Accounts of people who left should be disabled within 24 hours.\n" % exception)
    if mode == "hard":
        story = ("An audit found admin accounts that shouldn't exist. Rule: admin rights are only for IT and "
                 "Security staff, plus approved exceptions. Accounts of people who have left must be disabled.")
        goal = "Submit the username of the admin account that belongs to someone who has LEFT the company."
    else:
        story = "A security review found a user with admin rights who doesn't need them. Only IT" + (
            " and Security" if mode == "normal" else "") + " staff should be admins."
        goal = "Submit the username of the admin who is not in " + ("IT or Security." if mode == "normal" else "IT.")
    solution = ["grep admin access/permissions.txt", "cat access/departments.txt"]
    if mode == "hard":
        solution.append("cat access/leavers.txt")
    return {
        "title": "Least privilege", "story": story, "goal": goal,
        "fs": _files(files, _readme("Least privilege", story, goal)), "hosts": {},
        "answers": [target], "solution": solution,
        "hints": [
            "There are two lists: who has which role, and which department each person works in.",
            "grep admin access/permissions.txt shows every admin. Then check those names in departments.txt.",
            ("Hard mode: also read access/leavers.txt. Exactly one admin appears in it." if mode == "hard"
             else "The answer is the admin whose department isn't allowed to have admin rights."),
        ],
    }


# ---------------------------------------------------------------------------
# 3. Cracked  (passwords)
# ---------------------------------------------------------------------------

def _strong(rng):
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789#$%&"
    return "".join(rng.choice(alphabet) for _ in range(12))


def build_cracked(mode):
    rng = _rng("cracked", mode)
    answer_base = {"easy": "sunshine", "normal": "dragon", "hard": "falcon"}[mode]
    pool = [w for w in WORDS if w != answer_base]
    wordlist = rng.sample(pool, min(len(pool), {"easy": 40, "normal": 90, "hard": 130}[mode])) + [answer_base]
    rng.shuffle(wordlist)
    answer = answer_base
    if mode == "hard":
        answer = "%s%d" % (answer_base.capitalize(), rng.randint(10, 99))
    people = ["jsmith"] if mode == "easy" else ["admin"] + rng.sample(["mlee", "pgarcia", "tkhan", "rjones"], 4)
    lines = []
    for person in people:
        pw = answer if person in ("jsmith", "admin") else _strong(rng)
        if mode == "easy":
            lines.append("%s:%s" % (person, _sha("md5", pw)))
        elif mode == "normal":
            lines.append("%s:%s" % (person, _sha("sha1", pw)))
        else:
            salt = "%08x" % rng.getrandbits(32)
            lines.append("%s:%s:%s" % (person, salt, _sha("sha256", salt + pw)))
    files = {"leak/users.txt": "\n".join(lines) + "\n", "tools/wordlist.txt": "\n".join(wordlist) + "\n"}
    story = {
        "easy": "A tiny website leaked its user table. Passwords were stored as unsalted MD5 hashes.",
        "normal": "A company's user table leaked. Passwords are stored as unsalted SHA-1 hashes.",
        "hard": "A leaked table uses salted SHA-256 hashes (user:salt:hash). Salts stop one guess working on every user at once.",
    }[mode]
    goal = ("Recover the password of jsmith." if mode == "easy" else "Recover the password of the admin account.")
    cmd = "crack leak/users.txt tools/wordlist.txt" if mode != "hard" else "crack --rules leak/users.txt tools/wordlist.txt"
    return {
        "title": "Cracked", "story": story + " (This is a safe simulation with a small word list.)", "goal": goal,
        "fs": _files(files, _readme("Cracked", story, goal)), "hosts": {},
        "answers": [answer], "solution": [cmd],
        "hints": [
            "Look in leak/ for the hashes and in tools/ for a word list of common passwords.",
            "crack <hash file> <word list> tries every word. Weak passwords fall instantly; strong ones don't.",
            ("Real users add a capital letter and digits to a word. Try: crack --rules <hash file> <word list>"
             if mode == "hard" else "The answer is the password printed on the [+] line."),
        ],
    }


# ---------------------------------------------------------------------------
# 4. Credential stuffing  (passwords)
# ---------------------------------------------------------------------------

def build_stuffing(mode):
    rng = _rng("credential-stuffing", mode)
    legit_ips = ["203.0.113.%d" % n for n in range(10, 90)]
    attacker, brute, failed_stuffer, office = "198.51.100.77", "198.51.100.23", "198.51.100.140", "192.0.2.50"
    accounts = ["%s%d" % (u, rng.randint(1, 99)) for u in USERS * 4]
    accounts = list(dict.fromkeys(accounts))
    events = []

    def add(kind, user, ip):
        events.append((kind, user, ip))

    sizes = {"easy": (26, 14), "normal": (95, 25), "hard": (190, 40)}[mode]
    for _ in range(sizes[0]):                                     # ordinary traffic
        user, ip = rng.choice(accounts), rng.choice(legit_ips)
        add("FAIL" if rng.random() < 0.08 else "OK", user, ip)
    for user in rng.sample(accounts, sizes[1]):                   # the stuffing run
        add("FAIL", user, attacker)
    solution = ["grep FAIL auth.log | cut -d' ' -f6 | sort | uniq -c | sort -rn | head -n 3"]
    files = {}
    if mode != "easy":
        for _ in range(2):
            add("OK", rng.choice(accounts), attacker)             # it worked on two accounts
        for _ in range(20):
            add("FAIL", "admin", brute)                           # brute force: ONE account, many passwords
        solution.append("grep ip=%s auth.log | cut -d' ' -f5 | sort | uniq -c | sort -rn | head -n 3" % attacker)
    if mode == "hard":
        for user in rng.sample(accounts, 12):
            add("FAIL", user, office)                             # the office NAT: many people, one address
        for user in rng.sample(accounts, 30):
            add("FAIL", user, failed_stuffer)                     # stuffing that never got in
        files["known_ips.txt"] = "# trusted addresses\n%s  head office (NAT)\n" % office
        solution.append("grep OK auth.log | grep ip=%s" % attacker)
    rng.shuffle(events)
    stamps = _times(rng, len(events))
    log = "".join("2026-12-01 %s LOGIN %s user=%s ip=%s\n" % (t, k, u, ip) for t, (k, u, ip) in zip(stamps, events))
    files["auth.log"] = log
    story = {
        "easy": "Login attempts for a small web app are in auth.log. Credential stuffing means one attacker trying many different usernames with leaked passwords.",
        "normal": "auth.log has a day of logins. Two addresses look bad: one hammers a single account (brute force), the other tries MANY different accounts (credential stuffing) and some worked.",
        "hard": "A busy day of logins. Beware of look-alikes: a trusted office address (many people share it), a brute-forcer, and two stuffing runs. Only one of them actually got in.",
    }[mode]
    goal = {"easy": "Submit the IP address behind the credential stuffing.",
            "normal": "Submit the IP address doing credential stuffing that managed to log in.",
            "hard": "Submit the untrusted IP doing credential stuffing that managed to log in."}[mode]
    return {
        "title": "Credential stuffing", "story": story, "goal": goal,
        "fs": _files(files, _readme("Credential stuffing", story, goal)), "hosts": {},
        "answers": [attacker, "ip=" + attacker], "solution": solution,
        "hints": [
            "Each line is: date time LOGIN result user=NAME ip=ADDRESS. grep FAIL auth.log shows failures.",
            "Count failures per address: grep FAIL auth.log | cut -d' ' -f6 | sort | uniq -c | sort -rn",
            ("Stuffing = many DIFFERENT users from one IP. Check who an IP tried: grep ip=<address> auth.log | cut -d' ' -f5 | sort | uniq -c"
             if mode != "easy" else "The address with the most failures, spread over many users, is your answer."),
        ],
    }


# ---------------------------------------------------------------------------
# 5. Suspicious email  (phishing)
# ---------------------------------------------------------------------------

def _eml(sender, address, subject, body, spf="pass", dkim="pass", reply_to=None, to="you@company.example"):
    lines = ['From: "%s" <%s>' % (sender, address), "To: " + to, "Subject: " + subject,
             "Date: Mon, 30 Nov 2026 09:%02d:00 +0000" % (len(subject) % 60)]
    if reply_to:
        lines.append("Reply-To: " + reply_to)
    lines.append("Authentication-Results: mx.company.example; spf=%s; dkim=%s" % (spf, dkim))
    return "\n".join(lines) + "\n\n" + body + "\n"


def build_email(mode):
    rng = _rng("suspicious-email", mode)
    friendly = [
        _eml("Coffee Club", "news@coffeeclub.example", "This week's beans", "Try our new roast. Unsubscribe: https://coffeeclub.example/unsub"),
        _eml("HR Team", "hr@company.example", "Holiday calendar", "The holiday calendar is on the intranet: https://intranet.company.example/holidays"),
        _eml("Facilities", "facilities@company.example", "Fire drill Thursday", "Meet at the car park at 10:00. Details: https://intranet.company.example/safety"),
        _eml("Maya (Finance)", "maya@company.example", "Receipts", "Please send last month's receipts by Friday."),
        _eml("Dev Team", "devs@company.example", "Release notes", "Notes are at https://intranet.company.example/releases"),
        _eml("Library", "hello@citylibrary.example", "Your book is ready", "Collect it by Saturday: https://citylibrary.example/holds"),
        _eml("Travel Desk", "travel@company.example", "Your booking", "Booking details: https://intranet.company.example/travel"),
    ]
    if mode == "easy":
        fake_domain = "brlghtbank.example"
        bad = _eml("BrightBank Security", "alerts@" + fake_domain, "Your account is locked",
                   "Unusual sign-in detected. Confirm your password within 24 hours: https://%s/verify" % fake_domain)
        mails, solution = [friendly[0], friendly[1], bad], ['grep -i "^From:" inbox/*']
        answers = [fake_domain]
    elif mode == "normal":
        fake_domain = "brightbank-secure.example"
        bad = _eml("BrightBank Support", "support@" + fake_domain, "Payment failed: act now",
                   "We could not take your payment. Sign in here: https://%s/login" % fake_domain, spf="fail", dkim="fail")
        decoy = _eml("BrightBank Offers", "offers@mailer-service.example", "Savings week",
                     "New savings rates: https://brightbank.example/rates", spf="pass", dkim="pass")
        mails = rng.sample(friendly, 4) + [decoy, bad]
        solution = ["grep -i fail inbox/*", 'grep -i "^From:" inbox/*']
        answers = [fake_domain]
    else:
        bad = _eml("IT Helpdesk", "helpdesk@company.example", "Password expires in 2 hours",
                   "Reset it now to keep your account: https://company.login.verify-account.example/reset",
                   spf="softfail", dkim="none", reply_to="helpdesk@company-support.example")
        decoy = _eml("Mailing list", "list@company.example", "Forwarded: team lunch",
                     "Forwarded by the list server. Menu: https://intranet.company.example/lunch", spf="softfail", dkim="pass")
        mails = rng.sample(friendly, 6) + [decoy, bad]
        solution = ["grep -i softfail inbox/*", "grep -r http inbox"]
        answers = ["verify-account.example", "company.login.verify-account.example"]
    rng.shuffle(mails)
    files = {"inbox/msg%d.eml" % (i + 1): m for i, m in enumerate(mails)}
    story = {
        "easy": "Three emails landed in your inbox. One is a phishing attempt pretending to be a bank.",
        "normal": "Six emails arrived. One impersonates BrightBank (a made-up bank) and fails email authentication (SPF/DKIM). Another looks odd but is legitimate.",
        "hard": "Eight emails arrived. The attacker spoofed your own IT helpdesk. Two emails have a 'softfail' warning, but only one is malicious.",
    }[mode]
    goal = {"easy": "Submit the domain the phishing email was really sent from.",
            "normal": "Submit the domain the fake email was really sent from.",
            "hard": "Submit the registered domain (the last two parts) that the malicious link really goes to."}[mode]
    return {
        "title": "Suspicious email", "story": story, "goal": goal,
        "fs": _files(files, _readme("Suspicious email", story, goal)), "hosts": {},
        "answers": answers, "solution": solution,
        "hints": [
            "The emails are in inbox/. grep -i \"^From:\" inbox/* prints every sender at once.",
            ("Look closely at spelling: one letter has been swapped for a look-alike." if mode == "easy"
             else "Check the Authentication-Results lines: grep -i fail inbox/*"),
            ("The real domain is the LAST two parts before the first slash. company.login.verify-account.example belongs to verify-account.example."
             if mode == "hard" else "Read the From: line of the suspicious message for the domain after the @."),
        ],
    }


# ---------------------------------------------------------------------------
# 6. Decode the link  (phishing)
# ---------------------------------------------------------------------------

def build_link(mode):
    rng = _rng("decode-the-link", mode)
    hosts = {"easy": "parcel-check.example", "normal": "account-review.example", "hard": "secure-signin.docu-share.example"}
    host = hosts[mode]
    target = "https://%s/login?session=%d" % (host, rng.randint(1000, 9999))
    decoy_target = "https://news.mailer-service.example/unsubscribe?id=%d" % rng.randint(1000, 9999)

    def encode(url):
        if mode == "easy":
            return "".join("%%%02x" % byte for byte in url.encode())       # every character escaped
        if mode == "normal":
            return base64.b64encode(url.encode()).decode()
        return base64.b64encode(urllib.parse.quote(url, safe="").encode()).decode()

    token, decoy_token = encode(target), encode(decoy_target)
    body = ("Hello,\n\nWe tried to deliver your parcel but nobody was home.\n"
            "Reschedule delivery: https://click.mailer-service.example/r?u=%s&t=829\n" % token)
    if mode == "hard":
        body += "Unsubscribe: https://click.mailer-service.example/r?u=%s&t=830\n" % decoy_token
    mail = ("From: Delivery Team <noreply@mailer-service.example>\nTo: you@company.example\n"
            "Subject: Delivery attempt failed\n\n" + body)
    story = {
        "easy": "A 'delivery' email hides where its button goes behind a tracking link. The real destination is URL-encoded in the u= part: every character written as %XX.",
        "normal": "The tracking link now hides the destination as Base64 in the u= part.",
        "hard": "Two tracked links, both hidden: the destination is URL-encoded THEN Base64-encoded. One link is a harmless unsubscribe, the other is the 'Reschedule' button.",
    }[mode]
    goal = "Decode the 'Reschedule delivery' link and submit the host name it really goes to (the part between https:// and the next /)."
    cmd = {"easy": "echo %s | urldecode", "normal": "echo %s | base64 -d", "hard": "echo %s | base64 -d | urldecode"}[mode] % shlex_quote(token)
    return {
        "title": "Decode the link", "story": story, "goal": goal,
        "fs": _files({"inbox/message.eml": mail}, _readme("Decode the link", story, goal)), "hosts": {},
        "answers": [host], "solution": ["cat inbox/message.eml", cmd],
        "hints": [
            "Read inbox/message.eml. The long value after u= is the hidden destination.",
            {"easy": "echo '<the u= value>' | urldecode", "normal": "echo '<the u= value>' | base64 -d",
             "hard": "Undo the layers in reverse order: echo '<value>' | base64 -d | urldecode"}[mode],
            "The host name is the part right after https:// and before the next /.",
        ],
    }


def shlex_quote(text):
    return "'" + text.replace("'", "'\"'\"'") + "'"


# ---------------------------------------------------------------------------
# 7. Open ports  (network)
# ---------------------------------------------------------------------------

def build_ports(mode):
    rng = _rng("open-ports", mode)
    if mode == "easy":
        hosts = {"10.0.0.5": [(22, "ssh", "OpenSSH 8.9"), (23, "telnet", "BusyBox telnetd"), (80, "http", "nginx 1.24")]}
        files = {}
        story = "A new server at 10.0.0.5 should only offer web pages (80) and encrypted remote login (22)."
        goal = "Scan it and submit the port number of the service that sends passwords in clear text."
        answers, solution = ["23", "23/tcp"], ["nmap 10.0.0.5"]
    elif mode == "normal":
        hosts = {
            "10.0.0.10": [(22, "ssh", "OpenSSH 8.9"), (80, "http", "nginx 1.24"), (443, "https", "nginx 1.24")],
            "10.0.0.12": [(22, "ssh", "OpenSSH 8.9"), (3306, "mysql", "MySQL 8.0")],
            "10.0.0.15": [(9100, "jetdirect", "Printer"), (80, "http", "Printer admin")],
            "10.0.0.18": [(445, "smb", "Samba 4.18"), (22, "ssh", "OpenSSH 8.9")],
        }
        files = {"network/hosts.txt": "\n".join(hosts) + "\n"}
        story = "network/hosts.txt lists four machines on the office network. Policy: databases must never be reachable from the office network."
        goal = "Scan them all and submit the host and port of the exposed database, like 10.0.0.1:1234."
        answers, solution = ["10.0.0.12:3306", "10.0.0.12 3306"], ["nmap -iL network/hosts.txt"]
    else:
        base = [(22, "ssh", "OpenSSH 8.9"), (443, "https", "nginx 1.24")]
        octets = rng.sample(range(20, 60), 7)
        ips = ["10.0.1.%d" % o for o in sorted(octets)]
        hosts = {ip: list(base) for ip in ips}
        vulnerable = ips[rng.randrange(len(ips))]
        hosts[vulnerable] = [(22, "ssh", "OpenSSH 6.6"), (443, "https", "nginx 1.24")]
        decoy = [ip for ip in ips if ip != vulnerable][0]
        hosts[decoy] = [(22, "ssh", "OpenSSH 8.9"), (443, "https", "nginx 1.14.0"), (8080, "http-proxy", "Squid 3.5")]
        extra = [ip for ip in ips if ip not in (vulnerable, decoy)][0]
        hosts[extra] = [(22, "ssh", "OpenSSH 7.9"), (443, "https", "nginx 1.24")]
        files = {"network/inventory.txt": "\n".join(ips) + "\n",
                 "network/advisories.txt": ("Security advisories we care about\n---------------------------------\n"
                                            "NET-2026-014  OpenSSH 6.6 and older allow remote takeover. Patch or retire.\n"
                                            "NET-2026-019  Squid 2.x leaks internal addresses (we run 3.5, not affected).\n")}
        story = "Seven servers are listed in network/inventory.txt. network/advisories.txt names software versions that must be patched."
        goal = "Scan the inventory and submit the IP address running software that an advisory says is dangerous."
        answers, solution = [vulnerable], ["nmap -iL network/inventory.txt", "cat network/advisories.txt"]
    return {
        "title": "Open ports", "story": story, "goal": goal,
        "fs": _files(files, _readme("Open ports", story, goal)), "hosts": hosts,
        "answers": answers, "solution": solution,
        "hints": [
            "nmap <host> lists open ports. For many hosts, nmap -iL <file> scans every host in a file.",
            {"easy": "One service here has no encryption at all. Which port number is Telnet?",
             "normal": "Databases listen on well-known ports: MySQL 3306, PostgreSQL 5432.",
             "hard": "Compare the VERSION column with the advisories file. Only one host runs an affected version."}[mode],
            "Submit the port number, host:port, or IP address as the goal says.",
        ],
    }


# ---------------------------------------------------------------------------
# 8. Log detective  (webdev)
# ---------------------------------------------------------------------------

def build_weblog(mode):
    rng = _rng("log-detective", mode)
    legit = ["203.0.113.%d" % n for n in range(5, 60)]
    paths = ["/", "/products?id=%d", "/search?q=%s", "/static/app.css", "/login", "/cart", "/static/logo.png", "/about"]
    words = ["shoes", "laptop", "coffee", "lamp", "book", "chair"]
    events = []

    def normal_line():
        path = rng.choice(paths)
        if "%d" in path:
            path = path % rng.randint(1, 60)
        elif "%s" in path:
            path = path % rng.choice(words)
        return (rng.choice(legit), path, rng.choice([200, 200, 200, 304, 404]), rng.randint(300, 5000))

    counts = {"easy": 30, "normal": 90, "hard": 170}[mode]
    events.extend(normal_line() for _ in range(counts))
    attacker = "198.51.100.200"
    scanner = "198.51.100.66"
    other = "198.51.100.91"
    if mode == "easy":
        for payload in ("5%27", "5%27%20OR%20%271%27%3D%271", "5%27%20OR%201%3D1--"):
            events.append((attacker, "/products?id=" + payload, 500, 1200))
        solution = ["grep %27 access.log"]
    elif mode == "normal":
        for payload in ("5%20UNION%20SELECT%20username%2Cpassword%20FROM%20users--", "5%20UNION%20SELECT%201%2C2%2C3--"):
            events.append((attacker, "/products?id=" + payload, 200, 2600))
        for p in ("/admin", "/.env", "/wp-login.php", "/backup.zip", "/phpmyadmin"):
            events.append((scanner, p, 404, 150))
        solution = ["grep -i union access.log"]
    else:
        for payload in ("5%27%20OR%20%271%27%3D%271", "5%27%3B%20DROP%20TABLE%20users--"):
            events.append((other, "/products?id=" + payload, 403, 190))     # blocked by the firewall
        for p in ("/admin", "/.env", "/backup.zip"):
            events.append((scanner, p, 404, 150))
        events.append((attacker, "/products?id=5%20UnIoN%20SeLeCt%20username%2Cpassword%20FrOm%20users--", 200, 48213))
        events.append((attacker, "/products?id=5%20UnIoN%20SeLeCt%20email%2Cphone%20FrOm%20customers--", 200, 51877))
        solution = ["grep -i -E 'union|%27' access.log", "grep -i union access.log"]
    rng.shuffle(events)
    stamps = _times(rng, len(events), 8, 18)
    lines = []
    for stamp, (ip, path, status, size) in zip(stamps, events):
        lines.append('%s - - [01/Dec/2026:%s +0000] "GET %s HTTP/1.1" %d %d\n' % (ip, stamp, path, status, size))
    story = {
        "easy": "A shop's web server log is in access.log. One visitor is probing the site with SQL injection (a quote character ' in the id= value). In logs a quote appears as %27.",
        "normal": "access.log has a day of traffic. One visitor used a UNION SELECT injection to read other tables. Another only scanned for hidden pages: noisy, but not an injection.",
        "hard": "Two visitors tried injection. A web application firewall blocked one (status 403). The other got a 200 reply with a huge response: stolen data. Case tricks (UnIoN) are used to dodge simple searches.",
    }[mode]
    goal = {"easy": "Submit the attacker's IP address.", "normal": "Submit the IP address that used UNION SELECT.",
            "hard": "Submit the IP address whose injection SUCCEEDED."}[mode]
    return {
        "title": "Log detective", "story": story, "goal": goal,
        "fs": _files({"access.log": "".join(lines)}, _readme("Log detective", story, goal)), "hosts": {},
        "answers": [attacker], "solution": solution,
        "hints": [
            "Fields are separated by spaces: field 1 is the IP, 9 is the status code, 10 is the size. Try grep and cut.",
            ("Search for the encoded quote: grep %27 access.log" if mode == "easy"
             else "grep -i makes a search ignore upper/lower case: grep -i union access.log"),
            ("A blocked attack gets 403 and a tiny reply. A successful one gets 200 and a big one. Compare fields 9 and 10."
             if mode == "hard" else "The IP at the start of the suspicious line is your answer."),
        ],
    }


# ---------------------------------------------------------------------------
# 9. Secret message  (crypto)
# ---------------------------------------------------------------------------

def _rot(text, shift):
    out = []
    for ch in text:
        out.append(chr((ord(ch) - 97 + shift) % 26 + 97) if "a" <= ch <= "z" else ch)
    return "".join(out)


HARD_PASSAGE = ("the engineer needed the secret meeting to be held here at the green reserve where the entrance "
                "is never guarded the vault password is %s remember to delete the message when you have read it "
                "and be sure to change the keys every evening")


def build_cipher(mode):
    rng = _rng("secret-message", mode)
    if mode == "easy":
        word = "lantern"
        plain = "meet me at the old library at midnight the password is %s bring the key" % word
        text = _rot(plain, 13)
        solution = ["cat intercepted/note.txt", "cat intercepted/note.txt | rot13"]
        story = "You intercepted a note. It looks like gibberish but it's a Caesar cipher: every letter shifted by 13 places (ROT13)."
        files = {"intercepted/note.txt": text + "\n"}
        shift = 13
    elif mode == "normal":
        word = "harbor"
        plain = "the shipment arrives at dawn use the east door the password is %s tell no one" % word
        text = base64.b64encode(_rot(plain, 13).encode()).decode()
        solution = ["cat intercepted/note.txt", "cat intercepted/note.txt | base64 -d | rot13"]
        story = "A new note arrives. It looks like Base64 (letters, digits and = at the end). Inside, the message was scrambled with ROT13 first."
        files = {"intercepted/note.txt": text + "\n"}
        shift = 13
    else:
        word = "granite"
        plain = HARD_PASSAGE % word
        shift = rng.choice([3, 5, 7, 9, 11, 17])
        text = _rot(plain, shift)
        solution = ["cat intercepted/note.txt", "freq intercepted/note.txt", "rot %d intercepted/note.txt" % (26 - ((shift) % 26))]
        story = ("A long note is encrypted with a Caesar cipher, but the shift is NOT 13 and nobody told you the key. "
                 "English text has a fingerprint: the letter E is by far the most common.")
        files = {"intercepted/note.txt": text + "\n",
                 "intercepted/notes-from-analyst.txt": "The key is a small number. Try frequency analysis rather than guessing.\n"}
    goal = "Decode the message and submit the password it mentions."
    return {
        "title": "Secret message", "story": story, "goal": goal,
        "fs": _files(files, _readme("Secret message", story, goal)), "hosts": {},
        "answers": [word], "solution": solution, "shift": shift,
        "hints": [
            "Use cat to read the note. rot <number> shifts letters; rot13 shifts by 13.",
            {"easy": "cat intercepted/note.txt | rot13", "normal": "Undo layers in reverse: cat intercepted/note.txt | base64 -d | rot13",
             "hard": "freq intercepted/note.txt shows the most common letters. The commonest should be E, so work out how far it moved."}[mode],
            ("If the commonest letter is X, shift back by (X - E) places. rot <number> shifts forwards, so use rot 26-minus-that."
             if mode == "hard" else "The password is the word after 'the password is'."),
        ],
    }


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

PUZZLES = [
    {"slug": "tamper-check", "course": "crypto", "requires": "hashing-and-integrity", "icon": "🧾",
     "title": "Tamper check", "blurb": "Spot the report that was edited after the backup, using hashes.", "build": build_tamper},
    {"slug": "least-privilege", "course": "foundations", "requires": "defence-in-depth", "icon": "🗝️",
     "title": "Least privilege", "blurb": "Find the admin account that shouldn't exist.", "build": build_privilege},
    {"slug": "cracked", "course": "passwords", "requires": "how-sites-store-passwords", "icon": "🔓",
     "title": "Cracked", "blurb": "Recover a password from a leaked hash, and see why salts and length matter.", "build": build_cracked},
    {"slug": "credential-stuffing", "course": "passwords", "requires": "password-managers", "icon": "🪪",
     "title": "Credential stuffing", "blurb": "Read a login log and catch the attacker.", "build": build_stuffing},
    {"slug": "suspicious-email", "course": "phishing", "requires": "anatomy-of-phishing", "icon": "📧",
     "title": "Suspicious email", "blurb": "Inspect email headers and find the fake.", "build": build_email},
    {"slug": "decode-the-link", "course": "phishing", "requires": "spot-the-red-flags", "icon": "🔗",
     "title": "Decode the link", "blurb": "Peel back the encoding hiding a phishing link's real destination.", "build": build_link},
    {"slug": "open-ports", "course": "network", "requires": "firewalls-and-vpns", "icon": "🚪",
     "title": "Open ports", "blurb": "Scan a network and find the dangerous open door.", "build": build_ports},
    {"slug": "log-detective", "course": "webdev", "requires": "injection", "icon": "🕵️",
     "title": "Log detective", "blurb": "Find the SQL injection attacker in a web server log.", "build": build_weblog},
    {"slug": "secret-message", "course": "crypto", "requires": "encryption-basics", "icon": "✉️",
     "title": "Secret message", "blurb": "Break a Caesar cipher and decode layered messages.", "build": build_cipher},
]


def get_puzzle(slug):
    for puzzle in PUZZLES:
        if puzzle["slug"] == slug:
            return puzzle
    return None


def puzzles_for_course(course_slug):
    return [p for p in PUZZLES if p["course"] == course_slug]


def total_puzzles():
    return len(PUZZLES)


@lru_cache(maxsize=None)
def get_variant(slug, mode):
    puzzle = get_puzzle(slug)
    if puzzle is None or mode not in MODES:
        return None
    return puzzle["build"](mode)


def normalise_answer(text):
    text = str(text).strip().lower().strip("'\"")
    if text.startswith("cp{") and text.endswith("}"):
        text = text[3:-1].strip()
    if text.startswith("./"):
        text = text[2:]
    return text


def check_answer(variant, text):
    given = normalise_answer(text)
    if not given or len(given) > 200:
        return False
    return given in {normalise_answer(answer) for answer in variant["answers"]}


def variant_from_data(title, mode_data):
    """Build a puzzle variant from plain data (used for puzzles imported through the manage area)."""
    files = {path: text if text.endswith("\n") or not text else text + "\n" for path, text in mode_data["files"].items()}
    return {
        "title": title, "story": mode_data["story"], "goal": mode_data["goal"],
        "fs": _files(files, _readme(title, mode_data["story"], mode_data["goal"])),
        "hosts": {ip: [(int(p), str(s), str(v)) for p, s, v in ports] for ip, ports in mode_data.get("hosts", {}).items()},
        "devices": dict(mode_data.get("devices") or {}),
        "answers": list(mode_data["answers"]), "hints": list(mode_data.get("hints", [])),
        "solution": list(mode_data.get("solution", [])),
    }
