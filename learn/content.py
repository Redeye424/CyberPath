"""
All CyberPath courses, lessons and quiz questions.

Content lives in code (not the database) so it is versioned with the site and
there is nothing to import. Only each learner's *progress* is stored in the DB.

Everything here is defensive: how attacks work at a concept level and, mostly,
how to stop them. Nothing is a how-to for attacking systems you don't own.
"""


# --- tiny builders so the content below stays readable -----------------------

def p(text):
    return {"type": "p", "text": text}


def ul(*items):
    return {"type": "ul", "items": list(items)}


def code(text):
    return {"type": "code", "text": text}


def tip(text):
    return {"type": "tip", "text": text}


def warn(text):
    return {"type": "warn", "text": text}


def single(prompt, options, correct, explanation):
    """One right answer. ``correct`` is the index of the right option."""
    return {"type": "single", "prompt": prompt, "options": options,
            "correct": [correct], "explanation": explanation}


def multi(prompt, options, correct, explanation):
    """Select all that apply. ``correct`` is a list of right option indexes."""
    return {"type": "multi", "prompt": prompt, "options": options,
            "correct": sorted(correct), "explanation": explanation}


def lesson(slug, title, summary, blocks, questions):
    return {"slug": slug, "title": title, "summary": summary, "blocks": blocks, "questions": questions}


# --- the courses --------------------------------------------------------------

COURSES = [

    # ------------------------------------------------------------------ 1
    {
        "slug": "foundations",
        "title": "Security Foundations",
        "icon": "🛡️",
        "blurb": "The big ideas behind every defence: CIA, risk, layers and ethics.",
        "lessons": [
            lesson(
                "what-is-cybersecurity", "What is cyber security?",
                "The CIA triad: the three things security protects.",
                [
                    p("Cyber security is the practice of protecting computers, networks and data from being stolen, damaged or misused. Almost every control you will meet in this course exists to protect one or more of three goals, known as the CIA triad."),
                    ul("Confidentiality: only the right people can see the data.",
                       "Integrity: data can't be changed without permission, and you can tell if it was.",
                       "Availability: systems and data work when you need them."),
                    p("A leaked customer list breaks confidentiality. A secretly edited bank balance breaks integrity. Ransomware that locks every file, or a flood of traffic that knocks a website offline, breaks availability."),
                    tip("When you look at any security feature, ask: which of C, I or A is this protecting?"),
                ],
                [
                    single("Ransomware locks a hospital's files so staff can't open patient records. Which goal is mainly broken?",
                           ["Confidentiality", "Integrity", "Availability", "Anonymity"], 2,
                           "The data still exists but people can't get to it, which is an availability problem."),
                    single("Someone secretly changes the grades stored in a school database. Which goal is broken?",
                           ["Confidentiality", "Integrity", "Availability", "Anonymity"], 1,
                           "Data was altered without permission, which breaks integrity."),
                    multi("Which of these are breaches of confidentiality?",
                          ["A stranger reads your private messages",
                           "A database of customer emails is leaked online",
                           "A website goes offline during a traffic flood",
                           "A photo is edited by someone else without permission"], [0, 1],
                          "Confidentiality is about who can see data. The outage is availability and the edited photo is integrity."),
                ],
            ),
            lesson(
                "threats-vulnerabilities-risk", "Threats, vulnerabilities and risk",
                "Three words people mix up, and how to tell them apart.",
                [
                    p("These terms sound alike but mean different things:"),
                    ul("Threat: something that could cause harm, such as a criminal, malware or a flood.",
                       "Vulnerability: a weakness that a threat could use, such as unpatched software or a weak password.",
                       "Risk: how likely it is that a threat uses a vulnerability, combined with how bad the damage would be."),
                    p("Think of a house. A burglar is the threat, a broken lock is the vulnerability, and the risk is how likely a break-in is multiplied by how much you'd lose."),
                    p("You can never remove all risk. Organisations choose a response: mitigate it (fix or reduce it), transfer it (for example insurance), avoid it (stop doing the risky thing) or accept it."),
                    tip("Fixing a vulnerability is usually cheaper than recovering from the incident it allows."),
                ],
                [
                    single("A server is running software with a known, unfixed flaw. The flaw is a...",
                           ["Threat", "Vulnerability", "Risk response", "Firewall"], 1,
                           "A weakness that could be used against you is a vulnerability."),
                    single("Which sentence best describes risk?",
                           ["Any weakness in a system",
                            "The likelihood a threat uses a vulnerability, combined with the damage it would cause",
                            "A person who attacks systems",
                            "A type of malware"], 1,
                           "Risk combines likelihood and impact."),
                    single("A company buys cyber insurance to cover the cost of a breach. Which risk response is that?",
                           ["Avoid", "Accept", "Transfer", "Mitigate"], 2,
                           "Insurance moves some of the financial impact to someone else: risk transfer."),
                ],
            ),
            lesson(
                "defence-in-depth", "Defence in depth and least privilege",
                "Why one lock is never enough.",
                [
                    p("No single protection is perfect, so good security uses layers. If an attacker gets past one layer, the next one still stands in the way. Typical layers are physical security, the network, each device, the application, the data itself, and the people and processes around it."),
                    p("Least privilege means every person and program gets only the access it needs to do its job, and nothing more. A receptionist doesn't need database admin rights, and a web app's database account shouldn't be able to drop tables."),
                    ul("Deny by default: block everything, then allow only what is needed.",
                       "Separation of duties: important actions need more than one person.",
                       "Keep it simple: complicated systems hide mistakes."),
                    tip("Least privilege limits the damage when an account is compromised, because the attacker inherits only that account's small set of powers."),
                ],
                [
                    single("Why do security teams use several layers of protection?",
                           ["It looks more professional",
                            "If one layer fails, the others still protect you",
                            "Layers make systems faster",
                            "One strong layer is always enough"], 1,
                           "Layers mean a single failure isn't a total failure."),
                    single("What does least privilege mean?",
                           ["Give people only the access they need for their job",
                            "Give everyone admin rights so work isn't slowed down",
                            "Never let anyone log in",
                            "Use the cheapest security tools"], 0,
                           "Minimum access needed, nothing extra."),
                    multi("Which are examples of least privilege?",
                          ["Interns get read-only access to the shared folder",
                           "Everyone in the company is a database administrator",
                           "A web app's database account can only read and write its own tables",
                           "One admin password is shared across every server"], [0, 2],
                          "Limiting access to what is needed is least privilege. The other two give far more power than necessary."),
                ],
            ),
            lesson(
                "legal-and-ethical", "Staying legal and ethical",
                "Skills for defending can be misused. Here are the rules.",
                [
                    p("Accessing or testing a system you don't own, without permission, is illegal in most countries (for example under the Computer Fraud and Abuse Act in the US and the Computer Misuse Act in the UK). 'I was only curious' and 'I didn't break anything' are not defences."),
                    p("Ethical hackers, also called white hats, work with written permission and a defined scope. Many companies publish a vulnerability disclosure policy or run a bug bounty programme that says exactly what you may test and how to report findings."),
                    ul("Practise on your own devices and virtual machines.",
                       "Use intentionally vulnerable practice labs built for learning.",
                       "Join capture-the-flag (CTF) competitions.",
                       "Read a programme's rules before testing and stay inside them."),
                    warn("If you stumble on exposed data by accident, stop. Don't download, share or keep digging. Report it to the owner."),
                ],
                [
                    single("A friend says you can scan their company's website 'for fun'. What do you need first?",
                           ["Nothing, scanning is always legal",
                            "Written permission from the owner of the system",
                            "A VPN",
                            "A faster computer"], 1,
                           "Permission from whoever owns the system is the dividing line between testing and an attack."),
                    single("Which is a legal place to practise security skills?",
                           ["A random shop's website",
                            "Your school's network, without asking",
                            "Your own virtual machine or a lab built for learning",
                            "Your neighbour's Wi-Fi"], 2,
                           "Systems you own or that are made for practice are fair game."),
                    single("You accidentally find a company's customer list exposed online. What's the best action?",
                           ["Download it to prove it's real",
                            "Post about it on social media",
                            "Report it to the company and don't copy or share the data",
                            "Ignore it forever"], 2,
                           "Responsible disclosure protects the people in the data."),
                ],
            ),
        ],
    },

    # ------------------------------------------------------------------ 2
    {
        "slug": "passwords",
        "title": "Passwords and Accounts",
        "icon": "🔑",
        "blurb": "Strong passwords, hashing, MFA, passkeys and password managers.",
        "lessons": [
            lesson(
                "strong-passwords", "What makes a password strong",
                "Length and randomness beat clever tricks.",
                [
                    p("Attackers don't guess by hand. Software can try billions of guesses per second against stolen password hashes, starting with the most common passwords, then names, dates and patterns. What slows it down is length and true randomness."),
                    p("Strength is measured in bits of entropy: each extra bit doubles the guesses needed. One random character from the 94 typeable symbols adds about 6.5 bits. One random word from a list of 7,776 words adds about 12.9 bits, so a five-word random passphrase is roughly 65 bits."),
                    ul("Good: long (14+ characters), random, and different on every site.",
                       "Bad: a name plus a birth year, 'Password1!', keyboard patterns like qwerty, and reusing one password everywhere."),
                    tip("Swapping letters for symbols (p@ssw0rd) fools nobody. Cracking tools try those swaps first."),
                    p("There's a password strength tool in the Tools menu that runs entirely in your browser, so you can see this for yourself. Never type a real password into any site that sends it away."),
                ],
                [
                    single("Which password is generally the strongest?",
                           ["P@ssw0rd!", "Summer2024!", "purple-train-lamp-ocean-moss", "qwerty123"], 2,
                           "Five random, unrelated words give length and unpredictability. The others follow patterns attackers try first."),
                    multi("Which habits make passwords weaker?",
                          ["Reusing the same password on many sites",
                           "Using your pet's name and birth year",
                           "Making it long and randomly generated",
                           "Replacing 'a' with '@' in a common word"], [0, 1, 3],
                          "Reuse, personal details and predictable substitutions are all things attackers exploit."),
                    single("What matters most for resisting guessing attacks?",
                           ["Length and randomness", "Including one symbol", "Changing it every week", "Starting with a capital letter"], 0,
                           "Long random passwords have far more possible values to search."),
                ],
            ),
            lesson(
                "how-sites-store-passwords", "How websites store passwords",
                "Hashes, salts and why speed is the enemy.",
                [
                    p("A well-built site never stores your actual password. It stores a hash: a one-way fingerprint. At login it hashes what you typed and compares fingerprints."),
                    p("A salt is a random value mixed in before hashing, unique for each user. Two people with the same password then get different hashes, and precomputed 'rainbow tables' become useless."),
                    p("Password hashes should be deliberately slow and memory-hungry: Argon2, bcrypt, scrypt or PBKDF2. Fast hashes like MD5 or plain SHA-256 let an attacker test billions of guesses a second."),
                    code("pbkdf2_sha256$<iterations>$<salt>$<hash>\n# This is the shape of a Django password entry.\n# Django hashes with PBKDF2 by default and can use Argon2."),
                    warn("If a site can email you your old password, it stored it in plain text or in a reversible form. Don't reuse that password anywhere."),
                ],
                [
                    single("What should a site store instead of your password?",
                           ["The password in plain text", "A salted hash made with a slow password-hashing function",
                            "The password encoded in Base64", "Nothing at all"], 1,
                           "A salted, slow hash lets the site check your password without keeping it."),
                    single("Why does each user get their own salt?",
                           ["So passwords can be emailed back",
                            "So the same password produces different hashes and precomputed tables don't work",
                            "To make logins faster",
                            "To shorten the stored value"], 1,
                           "Salts make every hash unique, which breaks bulk precomputed attacks."),
                    multi("Which are suitable for storing passwords?",
                          ["bcrypt", "Argon2", "A single round of MD5", "Base64 encoding"], [0, 1],
                          "bcrypt and Argon2 are made for passwords. MD5 is fast and broken for this, and Base64 is just encoding, not protection."),
                ],
            ),
            lesson(
                "mfa-and-passkeys", "MFA and passkeys",
                "Why a password alone is no longer enough.",
                [
                    p("Multi-factor authentication (MFA) asks for two or more different kinds of proof: something you know (a password), something you have (a phone or security key), or something you are (a fingerprint)."),
                    ul("SMS codes: better than nothing, but a phone number can be hijacked (SIM swapping).",
                       "Authenticator app codes: stronger, and they work offline.",
                       "Push approvals: convenient, but watch out for prompt bombing.",
                       "Security keys and passkeys: the strongest, and resistant to phishing."),
                    p("A passkey replaces the password with a cryptographic key pair. The private key never leaves your device, and the site only keeps the public key. Because the key only works for the real website it was created for, a fake login page can't capture anything useful."),
                    warn("MFA fatigue: attackers who already have your password may spam you with approval prompts hoping you tap 'Approve' to make it stop. Never approve a prompt you didn't start."),
                ],
                [
                    single("A login needs your password and a code from an authenticator app. What is that?",
                           ["Two factors: something you know and something you have", "One factor used twice",
                            "A captcha", "Encryption"], 0,
                           "The password is knowledge and the app on your phone is possession."),
                    single("At 3am your phone shows a login approval you didn't start. What do you do?",
                           ["Approve it so it stops", "Ignore it forever",
                            "Deny it and change your password", "Share the code with a friend"], 2,
                           "An unexpected prompt means someone else has your password."),
                    single("Why are passkeys resistant to phishing?",
                           ["They are longer than passwords",
                            "They only work for the genuine website they were created for",
                            "They are sent by email",
                            "They never expire"], 1,
                           "A fake site can't use a key that is bound to the real domain."),
                ],
            ),
            lesson(
                "password-managers", "Password managers and credential stuffing",
                "One strong secret to remember, everything else generated.",
                [
                    p("A password manager creates and stores a different long random password for every account. You only remember one strong master passphrase, protected with MFA."),
                    p("Credential stuffing is what happens when you reuse passwords. Attackers take email and password pairs leaked from one breach and automatically try them on banks, shops and social sites. One breach turns into many."),
                    ul("Check whether your email appears in known breaches at haveibeenpwned.com. It never needs your password.",
                       "Start with the accounts that matter most: email, banking and the password manager itself.",
                       "Turn on MFA for those first."),
                    tip("Your email account is the key to resetting every other password. Protect it best."),
                ],
                [
                    single("Credential stuffing works mainly because people...",
                           ["Reuse the same password on many sites", "Use long passwords",
                            "Turn on MFA", "Update their software"], 0,
                           "Leaked passwords are tried everywhere. Reuse makes that pay off."),
                    multi("Which are good password-manager habits?",
                          ["Use a long, unique master passphrase", "Turn on MFA for the manager itself",
                           "Reuse your master password on social media",
                           "Keep the master password in a desktop note called 'passwords'"], [0, 1],
                          "The master secret must be strong, unique and protected by MFA."),
                    single("A site you use announces a breach. What's the best first step?",
                           ["Do nothing", "Change that password (and anywhere you reused it) and turn on MFA",
                            "Delete your email account", "Wait a month"], 1,
                           "Act quickly and fix every place the password was used."),
                ],
            ),
        ],
    },

    # ------------------------------------------------------------------ 3
    {
        "slug": "phishing",
        "title": "Phishing and Social Engineering",
        "icon": "🎣",
        "blurb": "Spot the tricks that fool people, and what to do when it happens to you.",
        "lessons": [
            lesson(
                "anatomy-of-phishing", "The anatomy of phishing",
                "Why most breaches start with a person, not a clever exploit.",
                [
                    p("Phishing is a fraudulent message designed to trick you into giving up information, clicking a malicious link or opening a harmful attachment. It works because it targets people, and people are easier to fool than well-patched software."),
                    p("The usual recipe: pretend to be someone you trust (a bank, your boss, a delivery company), add pressure (urgency, fear or a tempting prize), and ask for an action (click, log in, pay, open)."),
                    ul("Phishing: mass emails pretending to be well-known organisations.",
                       "Spear phishing: aimed at one person, using details about them.",
                       "Whaling: aimed at executives.",
                       "Smishing (text messages) and vishing (phone calls).",
                       "Business email compromise (BEC): a fake invoice or a 'boss' asking for an urgent transfer or gift cards."),
                ],
                [
                    single("An email that appears to be from the CEO tells accounting to urgently wire money to a new account. This is most likely...",
                           ["A spam filter test", "Business email compromise", "A software update", "A port scan"], 1,
                           "Impersonating an executive to move money is classic BEC."),
                    single("What is phishing by text message called?",
                           ["Vishing", "Smishing", "Whaling", "Pharming"], 1,
                           "SMS plus phishing gives smishing."),
                    single("Why is spear phishing more convincing than bulk phishing?",
                           ["It is sent by more people", "It uses personal details about the target",
                            "It always has attachments", "It avoids email"], 1,
                           "Details like your name, boss or recent purchase make it believable."),
                ],
            ),
            lesson(
                "spot-the-red-flags", "Spot the red flags",
                "Read this fake message the way a defender would.",
                [
                    p("Here is a made-up phishing email. 'ExampleBank' is a fictional company, and the sender's domain uses a capital I in place of a lowercase L."),
                    code("From: \"ExampIeBank Support\" <security@examplebank-alerts.test>\nSubject: URGENT: your account will be closed in 24 hours\n\nDear Customer,\nWe noticed unusual activity. Verify now or your account will be closed:\nhttp://examplebank-alerts.test/verify"),
                    ul("The sender's domain doesn't match the real company, or looks almost like it.",
                       "A generic greeting such as 'Dear Customer'.",
                       "Urgency and threats that push you to act before you think.",
                       "A link whose real destination differs from what it claims. Hover over links to check.",
                       "Unexpected attachments, or requests for passwords, codes or payments."),
                    p("To read a web address, find the real domain by looking just before the first single slash and working right to left. In 'examplebank.com.secure-login.test/account' the real domain is secure-login.test, and 'examplebank.com' is only a decoy at the start."),
                    tip("Perfect spelling doesn't prove a message is safe. Modern phishing is often well written."),
                ],
                [
                    multi("Which are red flags in the example email?",
                          ["The sender's domain isn't the bank's real domain",
                           "A threat that the account closes in 24 hours",
                           "It greets you as 'Dear Customer'",
                           "It has a subject line"], [0, 1, 2],
                          "Look-alike domains, urgency and generic greetings are classic signs."),
                    single("What's the safest way to find out if your bank really needs you to act?",
                           ["Click the link and check", "Reply and ask",
                            "Open the bank's app or type its address yourself and look there", "Forward it to a friend"], 2,
                           "Go to the real site yourself, not through the message."),
                    single("A link reads 'examplebank.com' but its real address is 'examplebank.com.secure-login.test'. Where does it go?",
                           ["examplebank.com", "A different site: secure-login.test",
                            "Your bank's login page", "Nowhere"], 1,
                           "The registered domain is the part just before the final ending, so the link goes to secure-login.test."),
                ],
            ),
            lesson(
                "social-engineering", "Social engineering beyond email",
                "Hacking people with phones, doors and USB sticks.",
                [
                    p("Social engineering means manipulating people rather than machines. It exploits trust, helpfulness, authority, fear and urgency."),
                    ul("Pretexting: an invented story, such as a 'helpdesk' call about a problem with your account.",
                       "Vishing: scams by phone call.",
                       "Tailgating: following someone through a badge-controlled door.",
                       "Baiting: leaving tempting USB drives where people will find them.",
                       "Quid pro quo: 'I'll fix your computer if you give me your login.'"),
                    p("The defence is the same each time: slow down, verify through a separate trusted channel (hang up and call the number on the official website), and never read out passwords or one-time codes."),
                    warn("Real IT teams and banks never need your password or your MFA code."),
                ],
                [
                    single("A stranger in a delivery uniform follows you through a badge-only door. This is...",
                           ["Tailgating", "Smishing", "Salting", "Sandboxing"], 0,
                           "Slipping in behind an authorised person is tailgating."),
                    single("A caller says they're IT support and asks for the 6-digit code just texted to you. You should...",
                           ["Read it out so they can help", "Refuse: that code is a secret and real support never needs it",
                            "Send it by email instead", "Give half of it"], 1,
                           "One-time codes exist to prove it's you, so you never share them."),
                    single("You find a USB drive labelled 'Payroll' in the car park. What's the best action?",
                           ["Plug it in to find the owner", "Hand it to IT or security without plugging it in",
                            "Take it home", "Format it and keep it"], 1,
                           "Unknown USB drives can carry malware. Let security handle it."),
                ],
            ),
            lesson(
                "if-you-clicked", "What to do if you clicked",
                "Everyone gets fooled eventually. Speed matters more than shame.",
                [
                    p("Even careful people click. What you do next decides whether it is a small problem or a big one."),
                    ul("Stop: don't enter anything more.",
                       "If you typed a password: change it right away on the real site (from a clean device) and anywhere you reused it, and turn on MFA.",
                       "If you opened an attachment: tell IT or security straight away, and run a malware scan.",
                       "If you gave card or bank details: contact your bank.",
                       "Report the message so others are protected: use your email's report-phishing button or forward it to your security team."),
                    tip("Organisations with a no-blame reporting culture discover incidents sooner, because people aren't afraid to speak up."),
                ],
                [
                    single("You typed your password into a fake login page. What do you do first?",
                           ["Nothing, it probably didn't work",
                            "Change the password on the real site (and anywhere you reused it) and turn on MFA",
                            "Restart the computer", "Delete the email and move on"], 1,
                           "Assume the attacker has it and make it useless immediately."),
                    single("Why should you report a phishing email even if you didn't click it?",
                           ["It's a legal requirement everywhere", "It lets security block it for everyone else",
                            "It makes your inbox faster", "No reason"], 1,
                           "One report can protect the whole organisation."),
                    multi("After opening a suspicious attachment, which actions are sensible?",
                          ["Tell your IT or security team straight away", "Keep quiet so you don't get in trouble",
                           "Run a malware scan", "Forward it to all your colleagues to warn them"], [0, 2],
                          "Report it and scan. Forwarding it around spreads the danger."),
                ],
            ),
        ],
    },

    # ------------------------------------------------------------------ 4
    {
        "slug": "network",
        "title": "Networks and Wi-Fi",
        "icon": "🌐",
        "blurb": "How data travels, what HTTPS really promises and how to secure Wi-Fi.",
        "lessons": [
            lesson(
                "how-networks-work", "How networks work",
                "IP addresses, ports and DNS in plain language.",
                [
                    p("Every device on a network has an IP address, and data travels in small chunks called packets. A port number picks out which service on a device should get the traffic: 80 for plain web pages (HTTP), 443 for secure web pages (HTTPS), 22 for SSH remote logins."),
                    p("DNS is the internet's phone book. It turns names like example.com into IP addresses. If DNS is tampered with, you can be sent to the wrong place even though you typed the right name."),
                    ul("A router connects your home network to the internet.",
                       "Switches and access points connect the devices inside.",
                       "Every open port is a door someone can knock on, so close the ones you don't need."),
                ],
                [
                    single("What does DNS do?",
                           ["Encrypts web traffic", "Translates website names into IP addresses",
                            "Blocks viruses", "Stores your passwords"], 1,
                           "DNS maps names to addresses."),
                    single("Which port does HTTPS normally use?",
                           ["21", "80", "443", "3389"], 2,
                           "HTTPS uses port 443 by default."),
                    single("An 'open port' means...",
                           ["The computer is broken", "A service on that device is listening for connections",
                            "The firewall is turned off everywhere", "The device is on Wi-Fi"], 1,
                           "Open means something is listening, which is attack surface."),
                ],
            ),
            lesson(
                "https-and-tls", "HTTPS and TLS",
                "What the padlock does and doesn't mean.",
                [
                    p("Plain HTTP sends everything as readable text. Anyone along the path, such as the owner of a café's Wi-Fi, could read or change it. HTTPS wraps HTTP inside TLS, which encrypts the traffic, proves the server's identity with a certificate, and detects tampering."),
                    p("A certificate is issued by a Certificate Authority your device already trusts, and says 'this key belongs to example.com'. If your browser warns about an expired certificate, a wrong name or an untrusted issuer, something is wrong. Don't click through."),
                    warn("The padlock only means your connection to that site is encrypted. It does not mean the site is honest. Phishing sites can have HTTPS too."),
                ],
                [
                    single("What does the browser padlock guarantee?",
                           ["The website is trustworthy", "Your connection to that site is encrypted",
                            "The site has no malware", "You are anonymous"], 1,
                           "It describes the connection, not the site's intentions."),
                    single("Your browser shows a certificate warning on your bank's login page. What should you do?",
                           ["Click through, it's probably fine",
                            "Stop, enter nothing, and check the address or try another network",
                            "Enter your password quickly", "Disable the warning"], 1,
                           "A warning can mean someone is interfering with the connection."),
                    single("On plain HTTP over café Wi-Fi, who might be able to read your form data?",
                           ["Nobody", "Anyone who can see the traffic on the network path",
                            "Only the website owner", "Only you"], 1,
                           "Unencrypted traffic is readable by anyone in a position to observe it."),
                ],
            ),
            lesson(
                "firewalls-and-vpns", "Firewalls and VPNs",
                "What they protect against, and what they don't.",
                [
                    p("A firewall decides which network traffic is allowed in or out. The safest approach is default deny: block everything and allow only what is needed. Your router and your operating system both have one."),
                    p("A VPN encrypts the traffic between your device and the VPN server. That protects you from people snooping on the local network and hides your home IP address from the sites you visit. It does not make you anonymous, and it does nothing about phishing or malware. You are also trusting the VPN company with your traffic."),
                    p("Network segmentation means splitting a network into parts. Put smart-home gadgets and guests on their own network so one compromised device can't easily reach your computers."),
                ],
                [
                    single("A default-deny firewall policy means...",
                           ["Allow everything except known bad traffic", "Block all traffic except what is explicitly allowed",
                            "Turn the firewall off", "Only block email"], 1,
                           "Default deny starts closed and opens only what's needed."),
                    multi("A VPN can...",
                          ["Encrypt traffic between you and the VPN server", "Stop you falling for a phishing email",
                           "Hide your home IP address from websites you visit", "Remove malware already on your device"], [0, 2],
                          "A VPN changes who can see your traffic. It doesn't fix human error or infected devices."),
                    single("Why put smart-home gadgets on a separate network?",
                           ["They need more speed", "If one is compromised it can't easily reach your computers",
                            "It saves electricity", "Routers require it"], 1,
                           "Segmentation limits how far an attacker can move."),
                ],
            ),
            lesson(
                "wifi-safety", "Wi-Fi safety at home and away",
                "Lock down your router and stay safe on public networks.",
                [
                    p("At home: change the router's default admin password, use WPA3 (or WPA2 with AES), set a long Wi-Fi passphrase, keep the router firmware updated, turn off WPS, and use the guest network for visitors. The old WEP and original WPA standards are broken and should never be used."),
                    p("In public: assume other people on the network can see what isn't encrypted. Stick to HTTPS sites, avoid sensitive tasks or use mobile data or a VPN, and turn off auto-connect so your phone doesn't join networks by name."),
                    warn("An evil twin is a fake hotspot using the same name as a real one, such as 'Airport Free WiFi', to lure devices into connecting."),
                ],
                [
                    single("Which Wi-Fi security setting is best today?",
                           ["Open (no password)", "WEP", "WPA3 (or WPA2 with AES)", "Hiding the network name only"], 2,
                           "WPA3 and WPA2-AES are the modern options. Hiding the name is not security."),
                    single("What is an 'evil twin' hotspot?",
                           ["A router with two antennas", "A fake hotspot using a real network's name to trick devices into connecting",
                            "A faster Wi-Fi standard", "A firewall rule"], 1,
                           "It imitates a trusted network so victims connect to the attacker."),
                    multi("Which are good home-router habits?",
                          ["Change the default admin password", "Keep the firmware updated",
                           "Leave WPS switched on", "Share the Wi-Fi password publicly"], [0, 1],
                          "WPS has known weaknesses, and a publicly shared password isn't private."),
                ],
            ),
        ],
    },

    # ------------------------------------------------------------------ 5
    {
        "slug": "webdev",
        "title": "Secure Web Development",
        "icon": "🧑‍💻",
        "blurb": "The classic web flaws and how frameworks like Django help you avoid them.",
        "lessons": [
            lesson(
                "owasp-top-10", "The OWASP Top 10",
                "A shortlist of the most important web application risks.",
                [
                    p("OWASP is a non-profit community that publishes free security guidance. Its Top 10 lists the most critical web application risks, and the names shift a little between editions. Recent lists include broken access control, cryptographic failures, injection, insecure design, security misconfiguration, vulnerable and outdated components, authentication failures, integrity failures, logging and monitoring failures, and server-side request forgery (SSRF)."),
                    p("Broken access control tops the 2021 list. It means users can act outside their permissions. For example, changing /invoice/101 to /invoice/102 in the address bar and seeing someone else's invoice is called an insecure direct object reference (IDOR)."),
                    tip("Hiding a link isn't access control. Always check on the server that the logged-in user is allowed to touch that specific object."),
                ],
                [
                    single("What is OWASP?",
                           ["A company that sells firewalls", "A non-profit community that publishes free web security guidance",
                            "A government agency", "A programming language"], 1,
                           "OWASP is an open community known for the Top 10 and many free resources."),
                    single("Changing /invoice/101 to /invoice/102 shows another customer's invoice. This is...",
                           ["Broken access control", "A firewall rule", "Strong encryption", "Normal behaviour"], 0,
                           "The server didn't check that the invoice belongs to the logged-in user."),
                    single("Where must permission checks happen?",
                           ["Only in the browser", "On the server, for every request", "In the page's CSS", "Only at login"], 1,
                           "Anything in the browser can be changed by the user, so the server must decide."),
                ],
            ),
            lesson(
                "injection", "Injection and parameterised queries",
                "Why data and commands must never be mixed.",
                [
                    p("Injection happens when untrusted input is glued into a command that is then interpreted, such as SQL, a shell command or an LDAP query. The interpreter can't tell where the programmer's command ends and the user's data begins, so crafted input can change what the command does."),
                    code("# DANGEROUS: user input is joined into the SQL text\nquery = \"SELECT * FROM users WHERE name = '\" + name + \"'\"\ncursor.execute(query)"),
                    p("The fix is to keep data and SQL separate with parameterised queries. The database receives the command and the values on different channels, so a value can never become part of the command."),
                    code("# SAFE: the value travels separately from the SQL\ncursor.execute(\"SELECT * FROM users WHERE name = %s\", [name])\n\n# Django's ORM does this for you\nUser.objects.filter(username=name)"),
                    ul("Avoid building SQL, shell or file-path strings from user input.",
                       "If you must use raw SQL in Django, pass parameters, never format strings.",
                       "Give the database account only the permissions the app needs."),
                ],
                [
                    single("What is the best defence against SQL injection?",
                           ["Hiding error messages only", "Parameterised queries that keep data separate from SQL",
                            "Longer passwords", "Using HTTPS"], 1,
                           "HTTPS protects the connection but not the query. Parameters fix the root cause."),
                    single("Which line is safe?",
                           ["cursor.execute(\"SELECT * FROM t WHERE id = \" + user_id)",
                            "cursor.execute(\"SELECT * FROM t WHERE id = %s\", [user_id])",
                            "cursor.execute(f\"SELECT * FROM t WHERE id = {user_id}\")",
                            "cursor.execute(\"SELECT * FROM t WHERE id = {}\".format(user_id))"], 1,
                           "Only the parameterised version keeps the value out of the SQL text."),
                    single("Why give the app's database account only the permissions it needs?",
                           ["It makes queries faster", "If injection happens, the damage is limited",
                            "Databases require it", "It removes the need for passwords"], 1,
                           "Least privilege reduces what a successful attack can reach."),
                ],
            ),
            lesson(
                "xss-and-csrf", "Cross-site scripting and CSRF",
                "Two attacks that abuse the browser's trust.",
                [
                    p("Cross-site scripting (XSS) happens when a site shows user-supplied text without escaping it, so an attacker's script ends up in a page other people load. That script runs in the victim's browser with the site's privileges. Defences: escape output for where it is placed, avoid marking user content as safe, set a Content-Security-Policy, and use HttpOnly cookies. Django templates escape variables automatically."),
                    p("Cross-site request forgery (CSRF) tricks a logged-in user's browser into sending a request to a site, because browsers attach cookies automatically. The defence is a secret, per-session CSRF token in every form that changes data, which a forged request from another site can't know."),
                    code("<form method=\"post\">\n  {% csrf_token %}\n  ...\n</form>"),
                    warn("Using |safe or mark_safe on text a user can influence switches Django's escaping off and can reintroduce XSS."),
                ],
                [
                    single("Django templates help prevent XSS by...",
                           ["Hiding the page source", "Escaping special characters in variables automatically",
                            "Blocking all JavaScript", "Encrypting cookies"], 1,
                           "Auto-escaping turns characters like < and > into harmless text."),
                    single("What does a valid CSRF token show?",
                           ["The user is an administrator", "The request came from a form your own site generated for this session",
                            "The password is strong", "The connection is encrypted"], 1,
                           "A forged request from another site can't include your secret token."),
                    multi("Which reduce XSS risk?",
                          ["Escaping output", "Using mark_safe on user comments",
                           "A strict Content-Security-Policy", "Hiding the page's HTML source"], [0, 2],
                          "Escaping and CSP help. mark_safe on user text is dangerous, and hiding source is not a defence."),
                ],
            ),
            lesson(
                "sessions-secrets-config", "Sessions, secrets and configuration",
                "Small settings, big consequences.",
                [
                    p("After you log in, the site gives your browser a session cookie, and whoever holds it is treated as you. Protect it: mark it Secure (HTTPS only), HttpOnly (hidden from scripts) and SameSite, rotate it at login, and end it on the server when you log out."),
                    p("Secrets such as API keys, Django's SECRET_KEY and database passwords must never be committed to Git. Load them from environment variables or a secret manager, and rotate any that leak."),
                    p("Misconfiguration is one of the most common problems. DEBUG = True in production shows settings and code in error pages. Other examples: default admin accounts, open cloud storage and overly detailed error messages. Django's check command helps: python manage.py check --deploy."),
                    ul("Content-Security-Policy: limits where scripts and styles can load from.",
                       "Strict-Transport-Security: tells browsers to always use HTTPS.",
                       "X-Content-Type-Options: nosniff and frame protections reduce other tricks."),
                ],
                [
                    single("Why must DEBUG be off in production?",
                           ["It makes the site slower for no reason", "Debug pages reveal settings and code details to attackers",
                            "Django won't start with it on", "It deletes the database"], 1,
                           "Detailed error pages hand attackers useful information."),
                    single("Where should an API secret key live?",
                           ["In the source code, committed to Git", "In an environment variable or a secret manager",
                            "In a public README", "In the page's JavaScript"], 1,
                           "Secrets stay out of code and version control."),
                    multi("Which cookie flags help protect a session cookie?",
                          ["HttpOnly", "Secure", "Public", "Unlimited"], [0, 1],
                          "HttpOnly hides it from scripts and Secure keeps it on HTTPS. The others aren't real protections."),
                ],
            ),
        ],
    },

    # ------------------------------------------------------------------ 6
    {
        "slug": "crypto",
        "title": "Cryptography Basics",
        "icon": "🔐",
        "blurb": "Encryption, hashing and signatures, and the mistakes that break them.",
        "lessons": [
            lesson(
                "encryption-basics", "Encryption basics",
                "Keys, ciphers and why public algorithms win.",
                [
                    p("Encryption turns readable data (plaintext) into unreadable data (ciphertext) using an algorithm and a key. Security should depend on keeping the key secret, not on hiding the algorithm. That is why we use public, heavily reviewed algorithms rather than secret home-made ones."),
                    ul("Symmetric encryption uses the same key to lock and unlock (AES). It's fast, but both sides need the key.",
                       "Asymmetric encryption uses a key pair: anyone can lock with the public key, and only the holder of the private key can unlock (RSA, elliptic curves). It's slower but solves key sharing."),
                    p("Real systems such as HTTPS combine them: asymmetric cryptography to agree on a key, then fast symmetric encryption for the data."),
                ],
                [
                    single("AES is an example of...",
                           ["Symmetric encryption", "Asymmetric encryption", "A hash function", "A firewall"], 0,
                           "AES uses one shared key."),
                    single("In asymmetric encryption, which key must you keep secret?",
                           ["The public key", "The private key", "Both", "Neither"], 1,
                           "The public key can be shared. The private key can't."),
                    single("Why does HTTPS use both kinds of encryption?",
                           ["It's cheaper", "Asymmetric to agree on a key, then fast symmetric encryption for the data",
                            "Browsers require two", "To confuse attackers"], 1,
                           "Each type does the job it is best at."),
                ],
            ),
            lesson(
                "hashing-and-integrity", "Hashing and integrity",
                "Fingerprints for data.",
                [
                    p("A hash function turns any input into a fixed-size fingerprint. It is one-way: you can't turn the fingerprint back into the input, and a tiny change in the input gives a completely different result."),
                    code("sha256(\"hello\") = 2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824\nsha256(\"Hello\") = 185f8db32271fe25f561a6fc938b2e264306ec304eda518007d1764826381969"),
                    p("Hashes check integrity. If a download page lists the SHA-256 of a file, you can hash your copy and compare: a mismatch means it is corrupted or has been tampered with."),
                    p("Servers often keep a manifest: a list with one line per file, holding the file's name and the hash it had when it was known to be good. To find tampering you hash every file again and compare with the manifest; a file whose hash changed was edited. In the lab terminal, sha256sum -c manifest-file does that whole comparison and prints OK or FAILED for each file. Manifests are sometimes kept as hidden files, whose names start with a dot (ls -a shows them)."),
                    p("Hashing isn't encryption. Nothing is meant to be recovered from a hash. MD5 and SHA-1 are broken for security uses, so use SHA-256 or better. To prove a message came from someone holding a secret, use an HMAC, which mixes a secret key into the hash."),
                ],
                [
                    single("What's the key difference between hashing and encryption?",
                           ["Hashes are one-way, encryption can be reversed with the key", "Hashing needs two keys",
                            "Encryption is always weaker", "There is none"], 0,
                           "You can decrypt ciphertext with the key. You can't un-hash a hash."),
                    single("A download page lists a SHA-256 value. Why compare it with your file's hash?",
                           ["To speed up the download", "To check the file wasn't corrupted or tampered with",
                            "To encrypt the file", "To find the author"], 1,
                           "Matching hashes mean the file is identical to the original."),
                    single("If you change one letter of a message, its hash changes...",
                           ["Slightly", "Not at all", "Completely and unpredictably", "Only the last character"], 2,
                           "That's the avalanche effect, which makes hashes useful as fingerprints."),
                ],
            ),
            lesson(
                "signatures-and-certificates", "Digital signatures and certificates",
                "How we know who really sent something.",
                [
                    p("A digital signature is made by signing a message's hash with a private key. Anyone can verify it with the matching public key. A valid signature shows who signed it (authenticity) and that it hasn't changed since (integrity)."),
                    p("That leaves a question: how do you know a public key really belongs to example.com? Certificate Authorities (CAs) sign certificates that bind a name to a key. Your device ships with a list of trusted CAs, which creates a chain of trust from the site's certificate up to a root you already trust."),
                    p("Signatures also protect software updates and packages, so you don't install tampered code."),
                ],
                [
                    single("A digital signature is created with the...",
                           ["Receiver's public key", "Sender's private key", "A shared password", "Web server's IP"], 1,
                           "Only the private key holder can sign, and anyone can check with the public key."),
                    single("What does a Certificate Authority do?",
                           ["Stores your passwords", "Vouches that a public key belongs to a named site or organisation",
                            "Blocks malware", "Speeds up DNS"], 1,
                           "CAs bind identities to keys by signing certificates."),
                    multi("A valid signature proves...",
                          ["The message hasn't been changed", "Who signed it (the private key holder)",
                           "The message is true", "The message was encrypted"], [0, 1],
                          "Signatures show origin and integrity. They say nothing about whether the content is true or secret."),
                ],
            ),
            lesson(
                "crypto-mistakes", "Common cryptography mistakes",
                "Strong maths, weak usage.",
                [
                    p("Most real-world failures come from using cryptography badly, not from breaking the maths."),
                    ul("Inventing your own algorithm. Use well-reviewed libraries and standard algorithms.",
                       "Hard-coding keys in source code.",
                       "Old algorithms: DES, RC4, MD5 and SHA-1.",
                       "Reusing nonces or IVs, or using ECB mode.",
                       "Using predictable random numbers where secrets are needed.",
                       "Turning off certificate checks to make an error go away."),
                    code("import secrets\n\ntoken = secrets.token_urlsafe(32)   # good for reset links and API tokens\n\n# Not this: random.random() is predictable and must never make secrets."),
                    warn("requests.get(url, verify=False) silences certificate errors by turning the check off, which lets anyone in the middle impersonate the site."),
                ],
                [
                    single("What's the best advice about inventing your own encryption algorithm?",
                           ["Do it, secrecy makes it stronger", "Don't: use standard, well-reviewed algorithms and libraries",
                            "Only if it's complicated", "Only for passwords"], 1,
                           "Public scrutiny is what makes an algorithm trustworthy."),
                    single("Which Python module is meant for generating security tokens?",
                           ["random", "secrets", "math", "time"], 1,
                           "secrets uses a cryptographically secure source of randomness."),
                    single("Setting verify=False on an HTTPS request...",
                           ["Makes it faster and safe", "Turns off certificate checking so an attacker in the middle could impersonate the site",
                            "Encrypts twice", "Has no effect"], 1,
                           "Without verification you can't know who you're talking to."),
                ],
            ),
        ],
    },
]


# --- option order ----------------------------------------------------------------
# Answers are written with the right one first or second; shuffle them once, with a
# fixed seed per question, so the correct position is spread out but stays the same
# on every restart (grading and display both use this shuffled order).

def _shuffle_options():
    import random
    for course in COURSES:
        for item in course["lessons"]:
            for q in item["questions"]:
                order = list(range(len(q["options"])))
                random.Random(q["prompt"]).shuffle(order)
                q["options"] = [q["options"][old] for old in order]
                q["correct"] = sorted(order.index(old) for old in q["correct"])


_shuffle_options()


# --- lookups -------------------------------------------------------------------

def get_course(slug):
    for course in COURSES:
        if course["slug"] == slug:
            return course
    return None


def get_lesson(course_slug, lesson_slug):
    course = get_course(course_slug)
    if course is None:
        return None, None
    for item in course["lessons"]:
        if item["slug"] == lesson_slug:
            return course, item
    return course, None


def lesson_slugs(course):
    return [item["slug"] for item in course["lessons"]]


def total_lessons():
    return sum(len(course["lessons"]) for course in COURSES)
