# CyberPath

A Django site that teaches cyber security: **6 courses, 24 short lessons, 72 quiz questions**,
**9 hands-on terminal puzzles (each on Easy, Normal and Hard)**, XP and levels, a daily learning streak,
a password-strength playground, and **progress sharing to your Streak site**.

| Course | Lessons |
|---|---|
| Security Foundations | what cyber security is, threats and risk, defence in depth, staying legal and ethical |
| Passwords and Accounts | strong passwords, how sites store them, MFA and passkeys, managers and credential stuffing |
| Phishing and Social Engineering | anatomy of phishing, red flags, social engineering beyond email, what to do if you clicked |
| Networks and Wi-Fi | how networks work, HTTPS/TLS, firewalls and VPNs, Wi-Fi safety |
| Secure Web Development | OWASP Top 10, injection, XSS and CSRF, sessions, secrets and configuration |
| Cryptography Basics | encryption, hashing and integrity, signatures and certificates, common mistakes |

## Run it (local)

```powershell
pip install -r requirements.txt
.\run_dev.ps1            # Windows PowerShell   (macOS/Linux: ./run_dev.sh)
```

Open http://127.0.0.1:8001 and sign up. (Plain `python manage.py runserver` also works locally: with no `DJANGO_SECRET_KEY` set, `manage.py` switches on dev mode itself, but it uses port 8000 unless you add `8001`.) The script sets `DJANGO_DEBUG=1`, runs `migrate`, and
starts the server on port 8001 so it can sit beside Streak on port 8000.
To make an admin: `python manage.py createsuperuser`, then visit `/admin/`.

If `migrate` complains the migration doesn't match the models (the migration was written by hand),
run `python manage.py makemigrations learn` and then `migrate`.

## How lessons work

Read a lesson, take its 3-question quiz (single-choice and "select all that apply"), and pass with
70% or more. Passing earns 10 XP (+5 for a perfect score); every 50 XP is a level. Passing a lesson
on consecutive days builds your learning streak.

Progress lives in the database only. The browser is sent questions **without** the answer key;
each answer is checked on the server (`/api/check/`) and the whole quiz is re-graded on the server
when you finish (`/api/finish/`), so you can't award yourself progress from the browser.

## Terminal puzzles

Open **Puzzles** in the menu. Each puzzle drops you into a *simulated* terminal with a made-up file system and
network. Nothing you type can touch a real machine: commands run on the server against an in-memory dictionary.

| Puzzle | Unlocks after | What you do |
|---|---|---|
| Tamper check | what is cyber security? | find the report edited after backup using `sha256sum -c` |
| Least privilege | defence in depth | find the admin account that shouldn't exist |
| Cracked | how sites store passwords | recover a password from leaked hashes with `crack` (salted + rules on Hard) |
| Credential stuffing | password managers | catch the attacker in a login log with `grep | cut | sort | uniq -c` |
| Suspicious email | anatomy of phishing | inspect headers (SPF/DKIM) and links to find the fake |
| Decode the link | spot the red flags | peel off URL / Base64 layers hiding a phishing destination |
| Open ports | firewalls and VPNs | `nmap` a network and find the dangerous service |
| Log detective | injection | find the SQL-injection attacker (Hard: the one that *succeeded*) |
| Secret message | encryption basics | ROT13, Base64 and frequency analysis to break a Caesar cipher |

Commands: `ls cd pwd cat head tail grep wc sort uniq cut echo base64 sha256sum md5sum rot rot13 freq urldecode crack nmap`
plus the hardware tools `unhex tohex calc checksum devices send probe` (see below), with pipes (`|`) and wildcards (`*`). `help` lists them; `hint` reveals a hint; `submit <answer>` (or the answer box) checks it.

- **XP:** Easy 10, Normal 20, Hard 35, paid once per difficulty. Each hint costs about a sixth (you never lose more
  than half). Solving a puzzle also keeps your learning streak going.
- **Server-side answers:** the browser never receives answers or the puzzle files; it only sends commands. The "decode"
  puzzles are tested to make sure their answer never appears in plain text in the files.
- **Course progress:** a puzzle counts once it's solved on any difficulty, and counts towards the course's progress bar,
  and so towards what's shared to Streak (a course's progress = lessons + puzzles).
- `grep` is deliberately plain-text (with `-E` for `a|b` and `^ $`), never real regular expressions, so a typed
  pattern can't freeze the server.

### Hardware tools and simulated devices

The **Hardware & Connectivity** pack (see below) adds tools for learning to talk to electronics:

- `unhex`, `tohex`: hex bytes <-> text. `calc '<expr>'`: integer maths with `+ - * / // % & | ^ ~ << >>` and `0x`/`0b`
  numbers (no names, no `**`, shifts capped, so it can't hang the server). `checksum xor|sum|neg <hex bytes>`.
- `devices` lists simulated **serial devices**; `send --baud N <device> <hex bytes>` sends a frame and shows the reply
  (wrong baud gives garbled bytes, as on real hardware); `probe <device> --baud N --header '<hex>' --checksum <kind> 00-FF`
  scans the command space, skipping commands the puzzle marks `risky` unless `--force` is given.
- A device speaks `HEADER | LEN | CMD | PAYLOAD | CHECKSUM` (LEN = 1 + payload bytes; replies use CMD | 0x80; errors reply
  with command FF and a code: 1 header, 2 length, 3 checksum, 4 unknown command, 5 wrong payload length).
- Everything is simulated in memory. Nothing talks to real hardware.

A puzzle (in a bundle) defines devices like this:
`"devices": {"/dev/ttyUSB0": {"label": "…", "link": "uart", "baud": 9600, "header": "AA 55", "checksum": "xor",
"commands": {"01": {"name": "get_version", "payload_len": 0, "reply": "56 31 2E 32"}}, "risky": ["F0"]}}`.

## Manage content (superusers): add courses, puzzles and whole new subjects

Make a superuser (`python manage.py createsuperuser`), log in, and a **Manage** link appears in the menu
(`/manage/`). Normal learners never see it, and the pages return 403 to anyone who isn't a superuser.

1. **Download example** (a complete "Python Basics" subject with 2 lessons and a puzzle), edit it, or write your own
   bundle for *any* topic. **Format guide** explains every field. An AI assistant can draft bundles in this format.
2. **Import content** → choose the `.json` file → **Check file**. You get a report: problems to fix (nothing is saved),
   or a preview of what will be created, updated or skipped, plus non-blocking warnings. Then **Import now**.
3. The dashboard lists everything imported, with **Hide/Show** (learners stop seeing it, nothing is lost) and **Delete**
   for each subject, course and puzzle. Learners' saved progress is kept when content is hidden or deleted.
4. **Export imported content** downloads a bundle you can edit and re-import (tick *update existing*). Keep lesson and
   puzzle slugs unchanged, because progress is saved by slug.

What an import can contain: new **subjects** (whole sections that get their own heading on the dashboard), new
**courses** with lessons and quizzes, new **puzzles** (each automatically gets Easy / Normal / Hard, with per-difficulty
overrides), and extra courses added to the built-in Cyber Security section (use the slug `cyber-security`).
Imported puzzles use the same simulated terminal, so any topic can have "investigate these files" puzzles.

**Starter packs:** the import page has an **Install** button for packs shipped in `learn/samples/`. Currently
**Terminal Basics** (a beginner course: 7 lessons on the lab terminal commands and 4 puzzles) and
**Hardware & Connectivity** (3 courses, 16 lessons, 9 puzzles: signals, UART, I2C, USB and packets; laptop screens, EDID
and DDC/CI; sniffing, building packets and probing a simulated device safely). **Update** refreshes an installed pack.

Command line alternative: `python manage.py import_content bundle.json [--dry-run] [--overwrite]`
(e.g. `python manage.py import_content learn/samples/hardware_connectivity.json`).
Individual lessons/puzzles can also be edited in `/admin/` (they're validated on save).

How it stays safe:
- Superuser-only, CSRF-protected, files up to 1 MB, strict limits on counts and text sizes, and slugs that can't clash
  with built-in content.
- Everything in a bundle is plain text and is HTML-escaped when shown, so a bundle can't inject scripts.
  Puzzle files must have plain relative paths, and puzzles only ever run in the in-memory simulated terminal.
- If a puzzle includes a `solution`, the importer runs it in the terminal and rejects the puzzle if it doesn't reveal an
  accepted answer, so unsolvable puzzles are caught before learners see them.
- Imports are atomic (all or nothing). New content appears immediately; other server workers pick it up within
  about 10 seconds.
- Exports include puzzle answers, so treat them like the answer key they are.

## Share progress with Streak

> Hosts that only allow internet access through a proxy (PythonAnywhere free accounts) are supported: CyberPath uses the
> `https_proxy` environment variable automatically. On those hosts Streak must still be on the host's allowlist.

1. Run both sites (Streak on :8000, CyberPath on :8001).
2. In **Streak → Todos** create a todo, choose **A site or course**, and keep it **non-repeating**
   (a repeating todo resets its progress every time it comes round).
3. Open that todo's **Connect** button and copy the private link
   (`http://localhost:8000/todos/hook/<secret>/`).
4. In CyberPath open **Streak sharing**, pick a course (or *All courses together*), paste the link,
   and press **Connect and share now**.

From then on, every time you newly complete a lesson or solve a puzzle for the first time CyberPath sends `{"completed": 3, "total": 4}`
to that link and the todo's progress bar moves. **Sync now** re-sends on demand. When the course
reaches 100% the Streak todo completes and counts towards your Streak.
You can have one connection per course plus one for all courses.

## Security notes (this is a security course, after all)

- Passwords: Django's salted PBKDF2 hashing plus 4 validators (min. 10 characters, not common, not
  all numeric, not similar to the username).
- CSRF protection on every form and API call; session and CSRF cookies are `Secure`/`HttpOnly`/`SameSite`
  in production; HSTS and HTTPS redirect are on when `DJANGO_DEBUG` is off.
- A strict Content-Security-Policy (`script-src 'self'`, no inline scripts) plus `X-Frame-Options: DENY`,
  `nosniff`, `Referrer-Policy` and `Permissions-Policy`. Pages are built with auto-escaped templates,
  and the quiz script writes to the page with `textContent` only.
- **Sharing is an SSRF risk** because the server calls a URL a user typed. `learn/sharing.py` therefore
  allows only `https` links to *public* addresses (not loopback, private, link-local or cloud-metadata
  ranges), requires the path to look like `/todos/hook/<token>`, refuses credentials in the URL, resolves
  the name once and connects to that exact IP (so DNS can't be swapped afterwards), never follows redirects,
  and uses a 5-second timeout and a 4 KB response cap. `CYBERPATH_ALLOW_PRIVATE_WEBHOOKS=1`
  (set by the dev scripts) relaxes this for localhost. **Never set it on a public server.**
- A saved Streak link is a secret: the page and admin only show a masked version.
- Not included, worth adding for a public site: login rate-limiting (e.g. `django-axes`) and email-based
  password reset.

## Production sketch

```bash
export DJANGO_SECRET_KEY='...'  DJANGO_ALLOWED_HOSTS=learn.example.com
export DJANGO_CSRF_TRUSTED_ORIGINS=https://learn.example.com
export DJANGO_BEHIND_PROXY=1     # only if a reverse proxy terminates HTTPS
python manage.py migrate && python manage.py collectstatic --noinput
python manage.py check --deploy
gunicorn cyberpath.wsgi            # (pip install gunicorn)
```
For sharing to work from a hosted CyberPath to a hosted Streak, Streak must be reachable over **https**
on a public address.

## Tests

```
python -m unittest learn.tests learn.test_puzzles learn.test_importer   # no Django needed
python manage.py test                                # same tests, via Django
(`learn.test_importer` covers the import validator, export round-trip and the catalog.)
```
They cover the terminal engine, the solvability of all 27 puzzle variants, grading, XP/levels, streaks, content validity (every question has a valid answer key), URL
validation (127.0.0.1, 10.x, 169.254.169.254, ::1, ::ffff:127.0.0.1, credentials, wrong paths, names that
resolve privately) and a real end-to-end send to a local mock Streak, including that redirects aren't followed.

## Adding puzzles

Add a `build_<name>(mode)` function to `learn/puzzles.py` returning the story, goal, fake files, answers, three hints and a
reference `solution` (a list of commands), then register it in `PUZZLES`. The tests run every solution through the
terminal, so an unsolvable puzzle fails the suite.

## Adding lessons

Edit `learn/content.py`: add a `lesson(...)` to a course (or a new course to `COURSES`). The test-suite
checks slugs are unique and every question's answers are valid. Option order is shuffled once at start-up.

## Reordering courses

Superusers: **Manage → Reorder courses** (`/manage/order/`). Use ↑/↓ to move a section, or a course within its section (built-in content too). "Reset to default order" clears it. New migration `0004_orderoverride` – run `python manage.py migrate`.
