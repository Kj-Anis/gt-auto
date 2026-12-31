#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GitHub account setup automation (Opera + temp-mail + mail.thc.org).

What this program does (one new account per run):
    1. Before starting: closes running Opera, clears saved session tabs, opens
       Opera fresh. Opens 3 fresh tabs:
         - https://mail.thc.org/console
         - https://temp-mail.org/en/
         - https://github.com/ (home page; Sign up link click kore signup form-e jai)
    3. Forwarding alias (mail.thc.org + temp-mail):
         - Reads the temporary email address from temp-mail.org (#mail).
         - On mail.thc.org/console fills Handle with generate_username()
           (USERNAME_ADJECTIVES + USERNAME_NOUNS + random number), always
           selects domain "revil.org", and puts the temp-mail address in
           "Destination email address".
         - Clicks Create Alias, reads the 6-digit confirmation code from the
           temp-mail inbox and confirms it on the console.
         - Resulting alias handle@revil.org is used as the GitHub signup email.
         - If mail.thc.org shows a rate-limit warning, the current temp-mail
           email is deleted (temp-mail Delete) to get a new address, the new
           address is used as Destination email and the alias creation is
           retried.
    4. Signup: fills Email (handle@revil.org), Password, unique Username and
       leaves Country/Region as GitHub's IP-based auto-selected value (only
       selects COUNTRY=Bangladesh manually if the country field is empty),
       clicks "Create account", pauses a bit like a human, then checks whether
       verification appeared or it went straight to the code screen. If a
       drag-side (right-slide) verification appears it is solved with a slow
       human-like drag; Arkose puzzles are solved manually in the visible Opera
       window. If verification clears
       the form, all fields are filled/verified again and submitted again.
       The GitHub launch code mail arrives in temp-mail (forwarded by the
       alias) and is entered on GitHub.
    5. Login: after signup GitHub usually lands on github.com/login. Logs in
       with the account username + password (switches account via logout if
       another user is logged in).
    6. Profile setup + Dashboard/Repository/File (order random):
       - After login spends 6-14 minutes naturally browsing GitHub (dashboard
         feed scroll, Explore, Notifications, own profile/repositories,
         settings page, occasional idle/away pauses — no star/follow/comment).
       - Then profile setup, repo+file, codespace, token ? sob koyta task
         protiti account-e random.shuffle diye random order-e chole (kono
         fixed order nei). Profile setup picks a random name from PROFILE_NAMES
         and a random bio from PROFILE_BIOS with random.choice(), updates
         display name and bio on settings/profile; location stays default
         (PROFILE_LOCATION="").
       - Dashboard visit: after profile (or before repo) visits
         github.com/dashboard via avatar menu, scroll/pauses, then goes to
         github.com/new via header "+" menu, fills only Repository name
         (random from REPO_NAMES), and clicks "Create repository" directly
         (no description / visibility / README changes). Polls the repo URL
         after submit; on first 404/error refreshes the page like a human.
    8. Program file: on the repo page clicks "Create a new file" (class
       prc-Link-Link-9ZwDx), fills a random file name (PROGRAM_FILENAMES, e.g.
       python.py / hello.py / demo.py / practice.py — not always the same),
       writes a randomly generated mini program in the code section
       (varied each run, sometimes with a small human-like spelling mistake in
       a comment), clicks "Commit changes..." (class prc-Button-Label-FWkx3),
       waits a few seconds for the dialog, clicks the same-class button again
       to commit. No local file is uploaded.
    9. Jupyter Notebook codespace: opens https://github.com/codespaces, clicks
       "Use this template" on the Jupyter Notebook template, waits until the
       codespace is running, closes that tab, goes back to codespaces and stops
       that codespace (verifies it is no longer Active).
   10. Classic personal access token: opens https://github.com/settings/tokens
       -> Generate new token (classic), sets a note, Expiration = No expiration,
       selects only the "codespace" scope, captures the ghp_... value once,
       saves it to codespace_tokens.txt, and double-checks via API + list page.
   11. Progress is saved per generated alias email in account_state.json
       (accounts[alias_email], with alias_handle, temp_email, username, profile,
       repo, codespace, token note). Token value stays only in
       codespace_tokens.txt.

The Opera window is left open when the program finishes.

   12. After a successful cycle: closes Opera and wipes the entire Opera profile
       data (cookies, cache, history, sessions, temp-mail data, saved logins) so
       the next run starts with a completely fresh Opera profile. On failure
       Opera is left open for debugging and data is not wiped.

Double-check / verification:
    Every input is verified right after typing (input field value re-read and
    compared), re-checked again before submitting, and important results are
    verified afterwards (temp-mail address, alias confirmation code, login
    user, profile values after reload + public profile page, repository page,
    README, committed file content, codespace stopped, token API scopes).
    Mismatches are retried automatically and logged with [verify].
"""

import base64
import json
import math
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import urllib.parse
import html
from pathlib import Path

import psutil
from playwright.sync_api import sync_playwright

try:
    from flow import network as flow_network
except Exception:
    flow_network = None

# Last error text from run_one_cycle (network-resume logic uses this).
LAST_CYCLE_ERROR = ""

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass


# ---------------------------------------------------------------------------
# CONFIG -- edit these values if needed
# ---------------------------------------------------------------------------
# Secrets (password / Gmail base) public repo-e nei. github_signup.py-er pashe
# gitignored config_local.py rakho (PASSWORD, PROTON_PASSWORD, GMAIL_VERIFY_BASE)
# othoba environment variable (GITHUB_PASSWORD, PROTON_PASSWORD, GMAIL_VERIFY_BASE).
try:
    from config_local import (  # type: ignore
        PASSWORD as _LOCAL_PASSWORD,
        PROTON_PASSWORD as _LOCAL_PROTON_PASSWORD,
        GMAIL_VERIFY_BASE as _LOCAL_GMAIL_VERIFY_BASE,
    )
except Exception:
    _LOCAL_PASSWORD = ""
    _LOCAL_PROTON_PASSWORD = ""
    _LOCAL_GMAIL_VERIFY_BASE = ""

PASSWORD = _LOCAL_PASSWORD or os.environ.get("GITHUB_PASSWORD", "")   # GitHub account password
COUNTRY = "Bangladesh"            # Country/Region field empty thakle manual fallback (IP theke auto country thakle change hoy na)
AUTO_SUBMIT_CODE = True           # code boshanor por verify/submit click korbe ki na

GMAIL_URL = "https://mail.google.com/mail/u/0/"
GMAIL_VERIFY_BASE = _LOCAL_GMAIL_VERIFY_BASE or os.environ.get("GMAIL_VERIFY_BASE", "")
GMAIL_COUNTER_FILE = None  # BASE_DIR define howar pore set hobe (niche Path)
GITHUB_HOME_URL = "https://github.com/"
GITHUB_LOGIN_URL = "https://github.com/login"
GITHUB_SIGNUP_URL = "https://github.com/signup"
PROTON_SIGNUP_URL = "https://account.proton.me/mail/signup"
PROTON_PASSWORD = _LOCAL_PROTON_PASSWORD or os.environ.get("PROTON_PASSWORD", "")      # Proton signup password (user instruction)
PROTON_VERIFY_METHOD = "captcha"     # "captcha" = drag puzzle solve; "email" = Gmail alias code
THC_CONSOLE_URL = "https://mail.thc.org/console"   # purono flow (ekhon use hoy na)
TEMP_MAIL_URL = "https://temp-mail.org/en/"
ALIAS_DOMAIN = "revil.org"        # mail.thc.org e sob somoy ei domain use hobe

# --- Human-like speed (robot-er moto fast na lage) ---
HUMAN_LIKE_SPEED = True            # False = purano fast typing
HUMAN_TYPE_MIN_DELAY_MS = 45       # protiti character-er minimum typing delay (ms)
HUMAN_TYPE_JITTER_MS = 50          # protiti character-e random extra delay (0..50 ms)
HUMAN_CHAR_PAUSE_PROB = 0.06       # majhe majhe choto pause (probability)
HUMAN_FIELD_PAUSE_RANGE = (0.30, 0.75)   # field fill-er por choto pause (sec)
HUMAN_ACTION_PAUSE_RANGE = (0.8, 1.7)    # boro click/action-er age-pore pause (sec) — human-er moto slow

# --- Extra slow, thoughtful pacing for profile setup + repo setup ---
SLOW_SETUP = True                          # False = profile/repo setup-e extra "vaba" pause nei
THINK_PAUSE_RANGE = (3.0, 7.0)             # field-er majhe "vabchi" pause (sec) — human thinking 3-7s
THINK_LONG_PAUSE_RANGE = (4.5, 7.0)        # boro step-er age "vabchi" pause (sec)
THINK_TYPE_MIN_DELAY_MS = 65               # profile/repo field-e minimum typing delay (ms)

# --- Extra natural human touches ---
HUMAN_LONG_BREAK_RANGE = (8.0, 18.0)       # majhe majhe lomba rest (scroll/feed dekha) (sec)
HUMAN_TYPO_FIX_PROB = 0.07                 # bhul type kore backspace diye thik korar probability
HUMAN_LOOK_RANGE = (1.2, 2.8)              # notun page khola-r por "dekhe neowa" pause (sec)
# Login-er por GitHub-e natural browsing session (feed/explore/notifications/profile...)
# (min_sec, max_sec); (0, 0) dile bondho
HUMAN_SESSION_RANGE = (6 * 60, 14 * 60)

# --- Post-login setup order ---
# Profile setup, repo+file, codespace, token ? protiti account-e random.shuffle
# diye completely random order-e cholbe (kono fixed order nei).

MANUAL_CAPTCHA_TIMEOUT = 900      # seconds to wait for manual captcha solving
DATADOME_MAX_ATTEMPTS = 4         # ek call-e DataDome drag koto-bar chesta korbe (manual chara auto)
CYCLE_REST_RANGE = (20, 25)       # protiti sompurno cycle-er por random rest (minute, 20-25)
PROTON_BLOCK_REST_MINUTES = 60    # Proton IP block hole ei cycle abort kore koto minute rest (endless loop continue)
GMAIL_LOGIN_TIMEOUT = 300         # seconds to wait for Gmail inbox
GMAIL_CODE_TIMEOUT = 300          # seconds to wait for the GitHub code email
LOGIN_TIMEOUT = 120               # seconds to wait for GitHub login
CODESPACE_START_TIMEOUT = 420     # seconds to wait for Jupyter template codespace to start
CODESPACE_STOP_TIMEOUT = 120      # seconds to wait for stop verification
CODESPACE_TEMPLATE_REPO_URL = "https://github.com/github/codespaces-jupyter"

# --- Classic personal access token (scope: codespace, No expiration) ---
TOKEN_FILE = Path(__file__).resolve().parent / "codespace_tokens.txt"
TOKEN_NOTE_PREFIX = "codespace-token"
TOKEN_SCOPE = "codespace"
TOKEN_EXPIRATION_LABEL = "No expiration"
TOKEN_GENERATE_TIMEOUT = 90       # seconds to wait for the new token to appear
# False = ei email-er token already codespace_tokens.txt te thakle notun token
# generate korbe na (API diye verify kore reuse korbe). True = protibaar notun token.
ALWAYS_GENERATE_NEW_TOKEN = False
# Token generation-er age-pore human-like variable wait buckets:
# (probability weight, min_sec, max_sec) — fixed somoy na, protiti run-e alada.
TOKEN_PRE_BREAK_BUCKETS = (
    (0.40, 8.0, 16.0),
    (0.35, 16.0, 28.0),
    (0.20, 28.0, 45.0),
    (0.05, 45.0, 70.0),
)
TOKEN_FORM_SHORT_BUCKETS = (
    (0.45, 1.2, 2.8),
    (0.35, 2.8, 5.5),
    (0.20, 5.5, 9.5),
)
TOKEN_SCOPES_SHORT_BUCKETS = (
    (0.50, 1.5, 3.2),
    (0.35, 3.2, 6.0),
    (0.15, 6.0, 10.0),
)
TOKEN_SUBMIT_REVIEW_BUCKETS = (
    (0.35, 3.0, 6.0),
    (0.35, 6.0, 11.0),
    (0.22, 11.0, 18.0),
    (0.08, 18.0, 28.0),
)
TOKEN_POST_SPEND_BUCKETS = (
    (0.30, 15.0, 28.0),
    (0.35, 28.0, 45.0),
    (0.25, 45.0, 70.0),
    (0.10, 70.0, 105.0),
)

# --- Part 2: login + profile setup + repo + code (written in GitHub editor) ---
# Profile name o bio protiti account-er jonno ei list theke random.choice() diye
# choose kora hoy.
PROFILE_NAMES = [
    "Arif Hossain", "Nusrat Jahan", "Tanvir Ahmed", "Sadia Islam", "Rakib Hasan",
    "Mehedi Hasan", "Farhan Rahman", "Sumaiya Akter", "Anika Tabassum", "Imran Kabir",
    "Shakib Chowdhury", "Mahmudul Karim", "Fahim Shahriar", "Nafisa Anjum", "Tasmia Rahman",
    "Rafiul Islam", "Sajid Hossain", "Mim Akter", "Jannatul Ferdous", "Ashraful Alam",
    "Rashed Khan", "Sohana Yesmin", "Rezaul Karim", "Tahmid Hasan", "Ayesha Siddika",
    "Foysal Ahmed", "Naimur Rahman", "Sadman Sakib", "Lamia Sultana", "Raisa Mahjabin",
    "Habibur Rahman", "Sajib Das", "Pranto Roy", "Shovon Dey", "Anik Saha",
    "Ruponti Nath", "Moumita Ghosh", "Sourav Paul", "Aritra Sen", "Debasish Mondal",
    "Arnab Chakraborty", "Priyanka Barua", "Samia Afrin", "Eshita Bhowmik", "Tahmina Khatun",
    "Moshiur Rahman", "Ashiqur Rahman", "Nazmul Islam", "Shafiqul Alam", "Towhidul Islam",
    "Mahin Rahman", "Nazia Sultana", "Rumana Islam", "Farzana Yasmin", "Sanjida Parvin",
    "Rifat Jahan", "Jubayer Ahmed", "Sohel Rana", "Arman Hossain", "Imtiaz Uddin",
    "Nayeem Hasan", "Rezwanul Haque", "Maruf Billah", "Tasnim Ahmed", "Mitu Rani",
    "Puja Das", "Tania Akter", "Rina Begum", "Sharmin Sultana", "Nasrin Akter",
    "Selina Parvin", "Jui Barua", "Riad Mahmud", "Sabbir Ahmed", "Sujon Mia",
    "Rakibul Islam", "Saifullah Al Mamun", "Abdullah Al Noman", "Zubayer Rahman", "Hasibul Hasan",
    "Tariqul Islam", "Monirul Islam", "Shahin Alam", "Alamgir Hossain", "Ruhul Amin",
    "Kamrul Hasan", "Mizanur Rahman", "Mostafizur Rahman", "Nurul Absar", "Aminul Islam",
    "Azizul Haque", "Delwar Hossain", "Enamul Haque", "Golam Rabbani", "Hamidul Islam",
    "Iftekhar Alam", "Jahangir Alam", "Kawsar Ahmed", "Lutfur Rahman", "Masud Rana",
    "Nazrul Islam", "Obaidul Karim", "Parvez Mosharraf", "Quamrul Islam", "Rafiqul Islam",
    "Saiful Islam", "Taijul Islam", "Uzzal Hossain", "Waliullah Bhuiyan", "Yasin Arafat",
    "Zaman Uddin", "Sadia Rahman", "Afsana Mimi", "Bushra Rahman", "Dilara Jahan",
    "Esha Chowdhury", "Fariha Tasnim", "Hridoy Ahmed", "Ishrat Jahan", "Jubaidul Haque",
    "Kaniz Fatema", "Lubna Yeasmin", "Mahfuzur Rahman", "Nahid Hasan", "Ovijit Das",
]
PROFILE_BIOS = [
    "Aspiring Python developer, learning something new every day.",
    "New developer exploring the world of web development.",
    "Learning to code and building small projects one step at a time.",
    "Passionate about programming and open source. Always learning.",
    "Self-taught developer. Currently learning Python and JavaScript.",
    "Junior developer on a journey to master software development.",
    "I build simple projects and share my learning journey here.",
    "Python enthusiast and beginner developer. Coding is my new passion.",
    "Curious learner writing clean code and building useful things.",
    "Web development learner. HTML, CSS, JavaScript and more.",
    "Future full-stack developer in the making.",
    "Love solving problems with code and learning new technologies.",
    "New to GitHub, excited to learn and contribute to open source.",
    "Beginner programmer learning web development and automation.",
    "Turning ideas into code, one project at a time.",
    "Always curious, always coding, always improving.",
    "Aspiring software engineer learning by building projects.",
    "Learning Python, automation, and GitHub workflows.",
    "Write code, break things, learn fast, repeat.",
    "Passionate learner exploring software development.",
    "Beginner developer interested in web apps and open source.",
    "Code newbie building a strong foundation in programming.",
    "Front-end development learner. I enjoy creating clean interfaces.",
    "Backend curious. Learning Python and API development.",
    "Programming is my hobby and I am learning it step by step.",
    "I like building small tools that solve everyday problems.",
    "Exploring Python, Git, and the art of clean code.",
    "Junior web developer. Learning every single day.",
    "Helping myself grow by writing code and sharing projects.",
    "A new developer who believes in learning through practice.",
    "Open-source enthusiast in the making.",
    "Building my coding skills with consistent practice and projects.",
    "Computer science student learning software development.",
    "Tech learner here to build, share, and improve.",
    "Data science beginner with a passion for Python and statistics.",
    "Machine learning explorer. Currently learning the fundamentals.",
    "Automation lover. I enjoy making repetitive tasks easier with code.",
    "Scripting enthusiast learning Python and Bash.",
    "Game development beginner exploring Python and Unity.",
    "Mobile app learner. Flutter and Kotlin are on my list.",
    "A curious mind learning how the web really works.",
    "Writing my first repositories and learning from every bug.",
    "Simple person with big coding dreams.",
    "Developer in progress. Coffee, code, and curiosity.",
    "Learning to turn imagination into working software.",
    "Self-motivated learner diving into programming.",
    "Every day I try to write a little better code than yesterday.",
    "Aspiring open-source contributor from Bangladesh.",
    "New programmer focused on Python and problem solving.",
    "I enjoy learning algorithms and improving my coding logic.",
    "Web designer turned front-end developer in training.",
    "Beginner coder building projects for my portfolio.",
    "Learning version control and collaborative development.",
    "Coding enthusiast sharing my practice projects.",
    "On a mission to become a full-time developer.",
    "Enjoys building web pages and experimenting with new tools.",
    "Fresh graduate learning software engineering in public.",
    "Exploring the basics of computer science and programming.",
    "Self-learning web developer with a love for minimal design.",
    "Writing code and documenting my progress on GitHub.",
    "A newbie developer who never stops asking questions.",
    "Problem solver by day, learner by night.",
    "Learning Python through mini projects and challenges.",
    "Open to collaboration on beginner-friendly projects.",
    "I turn coffee into small, useful programs.",
    "Passionate about coding, learning, and personal growth.",
    "Aspiring backend developer learning databases and APIs.",
    "Interested in DevOps and cloud technologies.",
    "Learning Linux, Git, and scripting step by step.",
    "Cybersecurity student practicing Python and network basics.",
    "Android development beginner exploring Kotlin.",
    "Learning JavaScript to build interactive websites.",
    "React and Node.js explorer in the learning phase.",
    "Django learner. Building my first web apps with Python.",
    "Software development trainee with a growth mindset.",
    "I believe consistency beats talent when learning to code.",
    "Beginner at everything, enthusiastic about all of it.",
    "Creating projects, making mistakes, and getting better.",
    "Coding my way through college and beyond.",
    "Young developer with a lot to learn and build.",
    "Passionate learner looking for my first developer role.",
    "Learning by doing, one commit at a time.",
    "Code, learn, share, repeat.",
    "A developer's journey starts with a single line of code.",
    "Building useful tools with Python and curiosity.",
    "I love automating boring stuff with code.",
    "Beginner developer. Currently exploring open-source projects.",
    "Focused on fundamentals: data structures and algorithms.",
    "Web tinkerer and lifelong learner.",
    "Always excited to try new frameworks and libraries.",
    "A new coder with old-school persistence.",
    "Learning to design and build software that helps people.",
    "Exploring cloud computing and modern web technologies.",
    "Aspiring indie hacker learning to ship projects.",
    "Writing code for fun and future opportunities.",
    "Student developer passionate about clean and simple code.",
    "Learning the craft of software development one project at a time.",
    "I enjoy debugging almost as much as building.",
    "Curious about AI and learning Python for it.",
    "Tech enthusiast starting my coding journey on GitHub.",
    "Beginner programmer with big ambitions.",
    "Learning to code to build a better career.",
    "Just another developer learning in public.",
    "I make small apps and share them here.",
    "Code learner. Book reader. Problem solver.",
    "Exploring programming through hands-on projects.",
    "A self-learner building a portfolio of Python projects.",
    "Passionate about learning new things and writing clean code.",
    "New developer, old habit of never giving up.",
    "Trying to make the web a little better with code.",
    "Learning web development from scratch, one day at a time.",
    "Wanna-be full stack developer with real curiosity.",
    "Building skills today for opportunities tomorrow.",
    "Enjoys turning ideas into simple working prototypes.",
    "Beginner in Python, serious about improving every day.",
    "I share my learning projects and experiments here.",
    "A coder in the morning, a learner all day.",
    "Aiming to contribute to open source this year.",
    "Junior Python developer interested in automation and web.",
    "Let's build, learn, and grow together.",
]
PROFILE_LOCATION = ""             # khali = default (GitHub profile-e location set korbe na)
PROFILE_COMPANY = ""              # optional, empty = set korbe na
PROFILE_WEBSITE = ""              # optional, empty = set korbe na
PROFILE_PUBLIC_EMAIL = ""         # optional, empty = public email dekhabe na

REPO_NAMES = [
    "python-mini-projects", "python-practice-lab", "my-python-journey", "hello-python-world",
    "python-learning-notes", "python-scripts-collection", "daily-python-practice", "python-beginner-projects",
    "python-tools-and-utils", "python-automation-scripts", "python-playground", "python-coding-challenges",
    "python-notes-and-demos", "python-examples-hub", "python-starter-kit", "my-coding-journey",
    "first-python-repo", "python-pet-projects", "python-fun-projects", "learn-python-together",
    "python-basics-practice", "python-utility-belt", "python-project-archive", "python-experiments",
    "python-sandbox", "python-code-snippets", "python-micro-projects", "python-weekend-builds",
    "python-learning-log", "python-practice-ground", "python-first-steps", "python-workbench",
    "python-handbook", "python-demo-collection", "python-simple-apps", "python-cli-tools",
    "python-beginner-lab", "python-dev-journal", "python-greeting-app", "python-tiny-projects",
    "python-daily-drills", "python-code-lab", "python-projects-2026", "python-fresh-start",
    "python-explorer", "python-tinkering", "python-builds", "python-basics-hub",
    "python-small-wins", "python-learning-space", "python-creative-coding", "python-algorithm-practice",
    "python-data-structures", "python-problem-solving", "python-beginner-friendly", "python-step-by-step",
    "python-from-scratch", "python-zero-to-hero", "python-revision-notes", "python-cheatsheets",
    "python-tips-and-tricks", "python-best-practices", "python-clean-code", "python-logic-building",
    "python-hands-on", "python-real-world-practice", "python-challenge-zone", "python-diaries",
    "python-adventures", "python-discovery", "python-motivation", "python-consistency",
    "python-growth", "python-milestones", "python-progress", "python-portfolio",
    "python-showcase", "python-starter-projects", "python-easy-projects", "python-medium-projects",
    "python-mini-apps", "python-toolshed", "python-snippet-box", "python-notebook",
    "python-journal", "python-logbook", "python-codebook", "python-playbook",
    "python-learning-hub", "python-dev-space", "python-workspace", "python-hobby-projects",
    "python-evening-code", "python-coffee-and-code", "python-build-in-public", "python-open-source-practice",
    "python-git-practice", "python-github-practice", "python-first-contributions", "python-ideas-lab",
    "python-prototype-lab", "python-weekend-hacks", "python-cool-stuff", "python-random-projects",
    "python-small-experiments", "python-learning-by-doing", "python-at-my-pace", "python-steady-progress",
    "python-daily-commits", "python-commit-a-day", "python-grind", "python-beginner-diaries",
    "python-newbie-projects", "python-junior-dev", "python-early-days", "python-coding-basics",
    "python-core-concepts", "python-fundamentals",
]
REPO_DESCRIPTIONS = [
    "A collection of small Python projects built while learning the language.",
    "My Python practice repository with beginner-friendly programs and notes.",
    "Simple Python scripts and mini projects for daily coding practice.",
    "A personal collection of Python experiments and learning exercises.",
    "Beginner Python projects created step by step while learning to code.",
    "Python fundamentals, coding exercises, and small practice programs.",
    "A place where I share my Python learning journey and projects.",
    "Small, useful Python programs built to solve everyday problems.",
    "Practice repository for Python basics, logic building, and problem solving.",
    "Python examples and mini apps created for learning and experimentation.",
    "Hands-on Python exercises covering variables, loops, functions, and more.",
    "A growing collection of Python projects for beginners and new developers.",
    "Learning Python by writing code and building small real projects.",
    "Practical Python snippets and mini tools collected in one repository.",
    "My coding practice space for Python assignments and experiments.",
    "Python projects that helped me understand programming fundamentals.",
    "A beginner-friendly Python repository with clean and simple examples.",
    "Daily Python practice and small challenges to improve coding skills.",
    "Collection of Python command-line tools and utility scripts.",
    "Simple automation scripts written in Python for everyday tasks.",
    "Python learning notes, code samples, and mini projects.",
    "Exploring Python through small, fun, and practical programs.",
    "A starter repository for my Python development journey.",
    "Python programs written while completing online courses and tutorials.",
    "My first steps into Python programming and problem solving.",
    "A curated set of Python examples for new developers.",
    "Python code snippets, exercises, and project ideas.",
    "Building strong Python fundamentals one project at a time.",
    "A workspace for Python experiments, prototypes, and practice code.",
    "Python mini projects covering the basics of software development.",
    "Learning version control and Python by building and sharing projects.",
    "Python scripts that make daily computer tasks easier.",
    "A simple toolkit of Python utilities and helpers.",
    "Collection of Python coding exercises with clear solutions.",
    "Python data structures and algorithms practice for beginners.",
    "Problem-solving practice implemented in Python.",
    "Python coding challenges solved step by step.",
    "My personal Python handbook with examples and explanations.",
    "A collection of Python assignments and practice problems.",
    "Python examples showing clean, readable, beginner-friendly code.",
    "Small Python apps built to practice programming concepts.",
    "Beginner Python scripts for text processing and calculations.",
    "A repository for learning Python syntax and core concepts.",
    "Building logic and coding confidence with Python.",
    "Python projects created during my free time and weekends.",
    "A fresh Python repository for learning in public.",
    "Simple Python programs to practice functions, lists, and dictionaries.",
    "Python experiments with strings, numbers, files, and loops.",
    "A collection of tiny Python projects and coding notes.",
    "My Python workbench for trying new ideas and libraries.",
    "Python practice code focused on clean structure and readability.",
    "Learning Python through mini apps and command-line programs.",
    "A beginner's collection of Python scripts and exercises.",
    "Python snippets and examples for quick revision.",
    "Notes and code from my Python learning sessions.",
    "Practical Python examples for new programmers.",
    "A small library of Python programs built for practice.",
    "Python code collection covering basic to intermediate topics.",
    "My journey from Python beginner to confident developer.",
    "Simple Python solutions for common programming problems.",
    "Python mini challenges and coding drills.",
    "Hands-on Python projects for skill building.",
    "Python automation, scripts, and small experiments.",
    "A repository to track my progress in learning Python.",
    "Python programs written with simplicity and clarity in mind.",
    "Beginner-friendly Python code examples and exercises.",
    "My collection of Python practice files and projects.",
    "Exploring programming concepts using Python.",
    "Python projects built to practice Git and GitHub workflows.",
    "A personal Python sandbox for testing ideas and code.",
    "Small Python utilities for learning and productivity.",
    "Python coding practice for building a strong foundation.",
    "Simple Python scripts with explanations for new learners.",
    "A collection of Python projects for my portfolio.",
    "Learning Python and sharing projects as I grow.",
    "Python exercises for daily coding consistency.",
    "My first Python project collection with simple examples.",
    "Python programs for practice, learning, and fun.",
    "A beginner Python repository focused on real practice.",
    "Python fundamentals explained through small code examples.",
    "Collection of Python scripts built during tutorials and practice.",
    "Mini Python projects to practice core programming skills.",
    "Python examples that demonstrate good coding habits.",
    "My Python playground with experiments and small builds.",
    "Python learning projects covering CLI, files, and automation.",
    "A simple Python repository for everyday coding practice.",
    "Python snippets and small projects for self-study.",
    "Building Python skills with hands-on mini projects.",
    "Python coding notes and practice programs.",
    "A personal archive of Python exercises and demos.",
    "Python starter projects for new developers.",
    "Learning programming by writing Python every day.",
    "Small Python programs exploring logic and creativity.",
    "Python practice repository for beginners and hobbyists.",
    "A collection of Python demos and learning scripts.",
    "Python projects that make learning fun and practical.",
    "My Python coding notebook in repository form.",
    "Python code, notes, and mini projects in one place.",
    "Simple Python code examples for new developers.",
    "A Python repository built for practice and experimentation.",
    "Learning Python through real examples and small tasks.",
    "Python utilities, exercises, and learning resources.",
    "A growing Python project collection maintained for practice.",
]
REPO_IS_PUBLIC = True             # True = Public, False = Private
REPO_ADD_README = False           # ekhon repo create-r somoy README add kora hoy na

PROGRAM_FILENAME = "python.py"    # fallback / default file name
# Protiti account-e random file name (python.py always same na)
PROGRAM_FILENAMES = [
    "python.py",
    "main.py",
    "app.py",
    "hello.py",
    "script.py",
    "practice.py",
    "my_program.py",
    "first_project.py",
    "demo.py",
    "run.py",
    "example.py",
    "learn.py",
    "program.py",
    "hello_world.py",
    "my_script.py",
    "mini_project.py",
    "python_basics.py",
    "greetings.py",
    "first_steps.py",
    "simple_app.py",
]
# Protita run-e alada/varied code toiri hoy (human-like). Commit message-o
# randomly select hoy; majhe majhe comment-e choto spelling mistake thake.
PROGRAM_COMMIT_MESSAGES = [
    "Create {filename}",
    "Add {filename}",
    "add {filename}",
    "Create {filename} file",
    "Initial commit",
    "Add initial Python script",
    "start with {filename}",
    "Add {filename} with example code",
    "Create {filename} script",
    "first commit: {filename}",
]
HUMAN_TYPO_PROB = 0.65
HUMAN_TYPO_MAP = {
    "calculate": "calcluate",
    "default": "defualt",
    "simple": "simpe",
    "welcome": "wellcome",
    "separate": "seperate",
    "receive": "recieve",
    "length": "lenght",
    "success": "sucess",
    "function": "fucntion",
    "message": "mesage",
    "number": "nubmer",
    "program": "progam",
    "because": "becuase",
    "generate": "genrate",
    "challenge": "chalenge",
    "result": "reslt",
    "example": "exmaple",
    "practice": "practise",
    "greeting": "greting",
    "average": "avrage",
}


def _humanize_comment_typo(code):
    """Majan majhe ekta comment line-e choto spelling mistake add kore (human-like)."""
    if random.random() >= HUMAN_TYPO_PROB:
        return code
    lines = code.split("\n")
    comment_idx = [
        i
        for i, ln in enumerate(lines)
        if ln.lstrip().startswith("#")
        and any(re.search(rf"\b{re.escape(w)}\b", ln, re.I) for w in HUMAN_TYPO_MAP)
    ]
    if not comment_idx:
        return code
    i = random.choice(comment_idx)
    line = lines[i]
    words = [w for w in HUMAN_TYPO_MAP if re.search(rf"\b{re.escape(w)}\b", line, re.I)]
    if not words:
        return code
    w = random.choice(words)
    lines[i] = re.sub(rf"\b{re.escape(w)}\b", HUMAN_TYPO_MAP[w], line, count=1, flags=re.I)
    return "\n".join(lines)


def _program_greeting():
    who = random.choice(["GitHub", "world", "friend", "everyone"])
    return f'''#!/usr/bin/env python3
"""A simple greeting program."""


def greet(name: str = "{who}") -> str:
    # build a welcome message
    return f"Hello, {{name}}! Welcome to my first repository."


def main() -> None:
    # simple greeting example
    print(greet())


if __name__ == "__main__":
    main()
'''


def _program_calculator():
    a, b = random.choice([(12, 5), (10, 3), (24, 6), (15, 4), (18, 7)])
    return f'''#!/usr/bin/env python3
"""Tiny calculator with basic operations."""


def add(a, b):
    # simple addition
    return a + b


def subtract(a, b):
    return a - b


def multiply(a, b):
    return a * b


def divide(a, b):
    # default: raise a clear message
    if b == 0:
        raise ValueError("Cannot divide by zero")
    return a / b


def main():
    # example calculation
    print("Add:", add({a}, {b}))
    print("Subtract:", subtract({a}, {b}))
    print("Multiply:", multiply({a}, {b}))
    print("Divide:", round(divide({a}, {b}), 2))


if __name__ == "__main__":
    main()
'''


def _program_dice():
    sides = random.choice([6, 8, 10, 12, 20])
    rolls = random.choice([3, 4, 5, 6])
    return f'''#!/usr/bin/env python3
"""Roll a dice a few times."""

import random


def roll_dice(sides={sides}, rolls={rolls}):
    # generate random results
    results = []
    for _ in range(rolls):
        results.append(random.randint(1, sides))
    return results


def main():
    # simple dice roll example
    values = roll_dice()
    print("Dice rolls:", values)
    print("Total:", sum(values))


if __name__ == "__main__":
    main()
'''


def _program_temperature():
    c = random.choice([0, 10, 25, 37, 100])
    return f'''#!/usr/bin/env python3
"""Temperature converter: Celsius to Fahrenheit."""


def celsius_to_fahrenheit(celsius):
    # simple formula
    return (celsius * 9 / 5) + 32


def main():
    # example conversion
    c = {c}
    f = celsius_to_fahrenheit(c)
    print(f"{{c}} C = {{f:.1f}} F")


if __name__ == "__main__":
    main()
'''


def _program_word_counter():
    return '''#!/usr/bin/env python3
"""Count words in a short sentence."""


def count_words(text):
    # split by spaces and count
    words = text.split()
    return len(words)


def main():
    # example message
    sentence = "Python is fun to learn"
    total = count_words(sentence)
    print("Sentence:", sentence)
    print("Word count:", total)
    # simple length check
    print("Characters:", len(sentence))


if __name__ == "__main__":
    main()
'''


def _program_todo():
    return '''#!/usr/bin/env python3
"""A tiny in-memory todo list."""


def show_tasks(tasks):
    if not tasks:
        print("No tasks yet.")
        return
    for index, task in enumerate(tasks, start=1):
        print(f"{index}. {task}")


def main():
    # default tasks
    tasks = ["Learn Python", "Practice coding", "Build a project"]
    show_tasks(tasks)
    # add a new task
    tasks.append("Push code to GitHub")
    print("After adding a task:")
    show_tasks(tasks)


if __name__ == "__main__":
    main()
'''


def _program_guess_game():
    secret = random.randint(1, 20)
    guess = random.randint(1, 20)
    return f'''#!/usr/bin/env python3
"""Number guessing game (simple practice)."""

import random


def check_guess(secret, guess):
    # return a helpful message
    if guess == secret:
        return "success! You guessed it."
    if guess < secret:
        return "Too low, try a bigger number."
    return "Too high, try a smaller number."


def main():
    # example guess
    secret = {secret}
    guess = {guess}
    print("Secret number:", secret)
    print(check_guess(secret, guess))


if __name__ == "__main__":
    main()
'''


def _program_palindrome():
    word = random.choice(["level", "radar", "python", "madam", "hello", "civic"])
    return f'''#!/usr/bin/env python3
"""Check whether a word is a palindrome."""


def is_palindrome(text):
    # simple cleanup
    cleaned = text.lower().replace(" ", "")
    return cleaned == cleaned[::-1]


def main():
    # example word
    word = "{word}"
    result = is_palindrome(word)
    print(f"{{word}} -> palindrome: {{result}}")


if __name__ == "__main__":
    main()
'''


def _program_bmi():
    weight = random.choice([55, 62, 70, 78, 85])
    height = random.choice([1.6, 1.65, 1.7, 1.75, 1.8])
    return f'''#!/usr/bin/env python3
"""Simple BMI calculator."""


def calculate_bmi(weight_kg, height_m):
    # simple body mass index formula
    return weight_kg / (height_m ** 2)


def main():
    weight = {weight}
    height = {height}
    bmi = calculate_bmi(weight, height)
    print("Weight:", weight, "kg")
    print("Height:", height, "m")
    print("BMI:", round(bmi, 1))


if __name__ == "__main__":
    main()
'''


def _program_list_stats():
    return '''#!/usr/bin/env python3
"""Basic statistics for a list of numbers."""


def average(numbers):
    # calculate average value
    return sum(numbers) / len(numbers)


def main():
    # example numbers
    data = [4, 8, 15, 16, 23, 42]
    print("Numbers:", data)
    print("Minimum:", min(data))
    print("Maximum:", max(data))
    print("Average:", round(average(data), 2))


if __name__ == "__main__":
    main()
'''


def _program_password_gen():
    length = random.choice([8, 10, 12, 14])
    return f'''#!/usr/bin/env python3
"""Generate a simple random password."""

import random
import string


def make_password(length={length}):
    # choose characters for the password
    chars = string.ascii_letters + string.digits
    return "".join(random.choice(chars) for _ in range(length))


def main():
    # example output
    password = make_password()
    print("Generated password:", password)
    print("Length:", len(password))


if __name__ == "__main__":
    main()
'''


def _program_table():
    n = random.choice([3, 4, 5, 6, 7, 8, 9])
    return f'''#!/usr/bin/env python3
"""Print a multiplication table."""


def table(number):
    # simple loop example
    for i in range(1, 11):
        print(f"{{number}} x {{i}} = {{number * i}}")


def main():
    # default number
    table({n})


if __name__ == "__main__":
    main()
'''


def _program_vowel_counter():
    return '''#!/usr/bin/env python3
"""Count vowels in a text."""


def count_vowels(text):
    # simple vowel check
    vowels = "aeiouAEIOU"
    count = 0
    for char in text:
        if char in vowels:
            count += 1
    return count


def main():
    # example sentence
    text = "Learning Python step by step"
    print("Text:", text)
    print("Vowels:", count_vowels(text))


if __name__ == "__main__":
    main()
'''


def _program_rock_paper():
    return '''#!/usr/bin/env python3
"""Rock, paper, scissors against the computer."""

import random


def winner(player, computer):
    # decide the result
    if player == computer:
        return "Draw"
    rules = [("rock", "scissors"), ("paper", "rock"), ("scissors", "paper")]
    for win, lose in rules:
        if player == win and computer == lose:
            return "You win"
    return "Computer wins"


def main():
    # simple example round
    options = ["rock", "paper", "scissors"]
    player = random.choice(options)
    computer = random.choice(options)
    print("You:", player)
    print("Computer:", computer)
    print("Result:", winner(player, computer))


if __name__ == "__main__":
    main()
'''


PROGRAM_BUILDERS = [
    _program_greeting,
    _program_calculator,
    _program_dice,
    _program_temperature,
    _program_word_counter,
    _program_todo,
    _program_guess_game,
    _program_palindrome,
    _program_bmi,
    _program_list_stats,
    _program_password_gen,
    _program_table,
    _program_vowel_counter,
    _program_rock_paper,
]


def build_random_program(filename=None):
    """Return (code, commit_message) with a random mini program each run.

    Sometimes a small human-like spelling mistake is added inside a comment.
    """
    code = random.choice(PROGRAM_BUILDERS)()
    code = _humanize_comment_typo(code)
    template = random.choice(PROGRAM_COMMIT_MESSAGES)
    commit_message = template.format(filename=filename or PROGRAM_FILENAME)
    return code, commit_message

BASE_DIR = Path(__file__).resolve().parent
GMAIL_COUNTER_FILE = BASE_DIR / "gmail_counter.txt"
# Gmail alias fallback method-er counter file gulo (plus na cholle dot/
# dot+plus/googlemail method use hobe)
GMAIL_DOT_COUNTER_FILE = BASE_DIR / "gmail_dot_counter.txt"
GMAIL_DOTTAG_COUNTER_FILE = BASE_DIR / "gmail_dottag_counter.txt"
GMAIL_DOTPLUS_COUNTER_FILE = BASE_DIR / "gmail_dotplus_counter.txt"
GMAIL_GOOGLEMAIL_COUNTER_FILE = BASE_DIR / "gmail_googlemail_counter.txt"
# Je alias method age kaj koreche (plus/dot/dot_plus/googlemail) seta ekhane
# save thake — porer account-e oi method-tai prothome try kora hoy.
GMAIL_ALIAS_METHOD_FILE = BASE_DIR / "gmail_alias_method.txt"
STATE_FILE = BASE_DIR / "account_state.json"
DEBUG_DIR = BASE_DIR / "debug"

# ---------------------------------------------------------------------------
# Selectors
# ---------------------------------------------------------------------------
EMAIL_SELECTOR = 'input#email, input[name="user[email]"], input[type="email"]'
PASSWORD_SELECTOR = 'input#password, input[name="user[password]"], input[type="password"]'
USERNAME_SELECTOR = 'input#login, input[name="user[login]"]'
EMAIL_REGEX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

GMAIL_SEARCH_SELECTOR = (
    'input[name="q"], input[aria-label*="Search mail" i], '
    'input[placeholder*="Search mail" i]'
)
GMAIL_ROW_SELECTOR = "tr.zA"
GMAIL_BODY_SELECTOR = "div.a3s"

CODE_INPUT_SELECTORS = [
    'input[name="otp"]',
    'input[autocomplete="one-time-code"]',
    'input[inputmode="numeric"]',
    "input#otp",
    'input[name*="launch" i]',
    'input[name*="verification_code" i]',
    'input[name*="code" i]',
]

USERNAME_ADJECTIVES = [
    "bright", "calm", "clever", "cosmic", "crimson", "daring", "eager", "fancy",
    "gentle", "golden", "happy", "humble", "jolly", "keen", "lively", "lucky",
    "mellow", "mighty", "noble", "peppy", "quick", "quiet", "rapid", "royal",
    "silent", "smart", "swift", "vivid", "witty", "zesty", "blue", "green",
    "silver", "sunny", "frosty", "misty", "pixel", "neon", "lunar", "solar",
    "agile", "amber", "ancient", "aqua", "atomic", "azure", "brave", "breezy",
    "brisk", "bubbly", "candid", "cheerful", "chilly", "chirpy", "classic", "cloudy",
    "cobalt", "cool", "coral", "cozy", "crafty", "crisp", "crystal", "curious",
    "dainty", "dapper", "dreamy", "dusty", "electric", "elegant", "emerald", "epic",
    "faithful", "fearless", "fiery", "floral", "fluffy", "focused", "foggy", "fresh",
    "friendly", "funky", "fuzzy", "gallant", "giddy", "gleaming", "glossy", "graceful",
    "grand", "grateful", "groovy", "hardy", "hazel", "heroic", "honest", "hopeful",
    "icy", "indigo", "jade", "jazzy", "joyful", "kind", "luminous", "magical",
    "moonlit", "peaceful", "playful", "proud", "pure", "radiant", "regal", "rosy",
    "sapphire", "serene", "silky", "soft", "sparkling", "spicy", "steady", "stellar",
    "strong", "stylish", "super", "sweet", "tender", "thoughtful", "tidy", "tiny",
    "tranquil", "trusty", "upbeat", "velvety", "vibrant", "warm", "wild", "windy",
    "wise", "yellow", "youthful", "zealous",
]
USERNAME_NOUNS = [
    "panda", "tiger", "falcon", "otter", "dolphin", "sparrow", "cobra", "koala",
    "penguin", "fox", "wolf", "eagle", "hawk", "owl", "raven", "swan",
    "orca", "badger", "beaver", "bison", "camel", "comet", "delta", "ember",
    "flame", "forest", "garden", "harbor", "island", "jungle", "kite", "lotus",
    "meadow", "meteor", "nebula", "ocean", "orchid", "planet", "river", "rocket",
    "shadow", "spark", "storm", "tundra", "valley", "willow", "zenith", "cactus",
    "maple", "phoenix", "dragon", "griffin", "pegasus", "unicorn", "turtle", "rabbit",
    "bunny", "squirrel", "hedgehog", "raccoon", "llama", "alpaca", "zebra", "giraffe",
    "leopard", "cheetah", "jaguar", "panther", "lynx", "bobcat", "coyote", "husky",
    "shiba", "corgi", "robin", "finch", "canary", "cardinal", "bluebird", "magpie",
    "heron", "crane", "stork", "pelican", "puffin", "toucan", "parrot", "macaw",
    "flamingo", "ostrich", "walrus", "seal", "manatee", "narwhal", "whale", "shark",
    "octopus", "squid", "jellyfish", "starfish", "seahorse", "reef", "lagoon", "bay",
    "cove", "creek", "brook", "stream", "lake", "pond", "spring", "cascade",
    "waterfall", "rainbow", "sunrise", "sunset", "twilight", "moonlight", "starlight", "stardust",
    "galaxy", "cosmos", "asteroid", "satellite", "eclipse", "orbit", "quasar", "pulsar",
    "photon", "proton", "neutron", "electron", "quartz", "prism", "beacon", "compass",
    "anchor", "voyage", "journey", "blossom",
]


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def safe_body_text(page, timeout=2000):
    try:
        return page.locator("body").inner_text(timeout=timeout) or ""
    except Exception:
        return ""


def safe_title(page):
    try:
        return page.title() or ""
    except Exception:
        return ""


def human_pause(min_s=None, max_s=None):
    """Small randomized pause so actions look human (not robot-fast)."""
    if not HUMAN_LIKE_SPEED:
        return
    if min_s is None or max_s is None:
        min_s, max_s = HUMAN_ACTION_PAUSE_RANGE
    try:
        time.sleep(random.uniform(float(min_s), float(max_s)))
    except Exception:
        time.sleep(max(0.0, float(min_s or 0)))


def human_rest(page, min_s=3.0, max_s=7.0):
    """Login-er por sathe sathe profile setup na kore ektu human-er moto rest:
    choto choto scroll, mouse move ebong random pause."""
    if not HUMAN_LIKE_SPEED:
        time.sleep(1.5)
        return
    total = random.uniform(min_s, max_s)
    log(f"[human] ektu rest nicchi (~{total:.1f}s)...")
    t0 = time.time()
    try:
        page.mouse.move(random.randint(300, 750), random.randint(180, 520))
    except Exception:
        pass
    while time.time() - t0 < total:
        rest = total - (time.time() - t0)
        if rest <= 0:
            break
        time.sleep(min(random.uniform(0.6, 1.4), rest))
        try:
            r = random.random()
            if r < 0.55:
                page.mouse.wheel(0, random.randint(180, 520))
            elif r < 0.85:
                page.mouse.wheel(0, -random.randint(120, 380))
        except Exception:
            pass
    try:
        page.mouse.wheel(0, -2500)
    except Exception:
        pass


def human_think(page=None, min_s=None, max_s=None, reason=""):
    """Profile/repo setup-e 'vabchi' pause — human-er moto theme theme kaj kore.

    Human thinking时间是 3-7 second; explicit choto range (jemon 0.8-2.0) dile o
    seta 3-7 second-er range-e scale kore nilam.
    """
    if not (SLOW_SETUP and HUMAN_LIKE_SPEED):
        return
    if min_s is None or max_s is None:
        min_s, max_s = THINK_PAUSE_RANGE
    else:
        lo, hi = float(min_s), float(max_s)
        base_lo, base_hi = THINK_PAUSE_RANGE
        if hi <= 0:
            lo, hi = base_lo, base_hi
        elif hi <= base_hi:
            # choto range ke 3-7s-er moddhe scale kori (relative ratio rekhe)
            frac = max(0.0, min(1.0, lo / hi))
            lo_new = base_lo + (base_hi - base_lo) * 0.15 * frac
            hi_new = base_hi - (base_hi - base_lo) * 0.15 * (1.0 - frac)
            if hi_new <= lo_new:
                lo_new, hi_new = base_lo, base_hi
            lo, hi = lo_new, hi_new
        min_s, max_s = lo, hi
    total = random.uniform(float(min_s), float(max_s))
    if reason:
        log(f"[human] {reason} (~{total:.1f}s vabchi...)")
    else:
        log(f"[human] ektu vabchi (~{total:.1f}s)...")
    t0 = time.time()
    while time.time() - t0 < total:
        rest = total - (time.time() - t0)
        if rest <= 0:
            break
        time.sleep(min(random.uniform(0.5, 1.1), rest))
        if page is not None and random.random() < 0.45:
            try:
                page.mouse.move(random.randint(280, 820), random.randint(160, 600), steps=random.randint(4, 12))
            except Exception:
                pass


def human_look_around(page, min_s=None, max_s=None, reason="page-ta dekhe nicchi"):
    """Notun page khola-r por choto scroll + mouse move diye page-ta 'porar'
    moto pause ney (sorasori click/type na kore)."""
    if not HUMAN_LIKE_SPEED:
        return
    if min_s is None or max_s is None:
        min_s, max_s = HUMAN_LOOK_RANGE
    total = random.uniform(float(min_s), float(max_s))
    if reason:
        log(f"[human] {reason} (~{total:.1f}s)...")
    t0 = time.time()
    try:
        page.mouse.move(random.randint(250, 800), random.randint(160, 560))
    except Exception:
        pass
    while time.time() - t0 < total:
        rest = total - (time.time() - t0)
        if rest <= 0:
            break
        time.sleep(min(random.uniform(0.45, 0.95), rest))
        try:
            r = random.random()
            if r < 0.55:
                page.mouse.wheel(0, random.randint(90, 280))
            elif r < 0.8:
                page.mouse.wheel(0, -random.randint(70, 200))
            else:
                page.mouse.move(
                    random.randint(250, 850),
                    random.randint(160, 580),
                    steps=random.randint(5, 12),
                )
        except Exception:
            pass
    try:
        page.mouse.wheel(0, -1200)
    except Exception:
        pass


def human_long_break(page, min_s=None, max_s=None, reason="ektu lomba rest nicchi"):
    """Majhe majhe 8-18s (config) lomba rest — dashboard/feed scroll, mouse move."""
    if not (SLOW_SETUP and HUMAN_LIKE_SPEED):
        return
    if min_s is None or max_s is None:
        min_s, max_s = HUMAN_LONG_BREAK_RANGE
    total = random.uniform(float(min_s), float(max_s))
    log(f"[human] {reason} (~{total:.1f}s)...")
    t0 = time.time()
    try:
        page.mouse.move(random.randint(250, 750), random.randint(160, 520))
    except Exception:
        pass
    while time.time() - t0 < total:
        rest = total - (time.time() - t0)
        if rest <= 0:
            break
        time.sleep(min(random.uniform(0.8, 1.6), rest))
        try:
            r = random.random()
            if r < 0.55:
                page.mouse.wheel(0, random.randint(220, 620))
            elif r < 0.80:
                page.mouse.wheel(0, -random.randint(160, 420))
            else:
                page.mouse.move(
                    random.randint(260, 850),
                    random.randint(160, 600),
                    steps=random.randint(6, 14),
                )
        except Exception:
            pass


def human_varied_break(
    page, buckets, reason="ektu somoy katacchi", hover_selectors=None
):
    """Non-fixed human-like break: bucket onujayi random duration select kore
    majhe majhe scroll/mouse move/hover kore. Ek-i fixed somoy bar bar repeat
    hoy na — bucket weight + uniform pick-e protiti run-e alada pattern hoy."""
    if not (SLOW_SETUP and HUMAN_LIKE_SPEED):
        return 0.0
    ranges = [(float(lo), float(hi)) for _, lo, hi in buckets]
    weights = [float(w) for w, _, _ in buckets]
    lo, hi = random.choices(ranges, weights=weights, k=1)[0]
    total = random.uniform(lo, hi)
    log(f"[human] {reason} (~{total:.1f}s)...")
    t0 = time.time()
    try:
        page.mouse.move(
            random.randint(250, 820),
            random.randint(160, 560),
            steps=random.randint(4, 10),
        )
    except Exception:
        pass
    hover_list = list(hover_selectors or ())
    while time.time() - t0 < total:
        remaining = total - (time.time() - t0)
        if remaining <= 0:
            break
        time.sleep(min(random.uniform(0.55, 1.55), remaining))
        if time.time() - t0 >= total:
            break
        try:
            r = random.random()
            if r < 0.30:
                page.mouse.wheel(0, random.randint(140, 520))
            elif r < 0.50:
                page.mouse.wheel(0, -random.randint(100, 380))
            elif r < 0.68:
                page.mouse.move(
                    random.randint(240, 860),
                    random.randint(150, 620),
                    steps=random.randint(6, 15),
                )
            elif r < 0.84 and hover_list:
                sel = random.choice(hover_list)
                loc = page.locator(sel)
                if loc.count():
                    idx = random.randrange(min(loc.count(), 5))
                    box = loc.nth(idx).bounding_box()
                    if box:
                        page.mouse.move(
                            box["x"] + box["width"] * random.uniform(0.2, 0.8),
                            box["y"] + box["height"] * random.uniform(0.2, 0.8),
                            steps=random.randint(5, 12),
                        )
            elif r < 0.93:
                time.sleep(min(random.uniform(0.8, 2.6), max(0.0, remaining)))
        except Exception:
            pass
    if random.random() < 0.5:
        try:
            page.mouse.wheel(0, -random.randint(300, 1200))
        except Exception:
            pass
    return total


def goto_dashboard_like_human(page):
    """Avatar menu theke Dashboard link click kore dashboard-e jay (fallback direct URL)."""
    log("[dashboard] avatar menu diye Dashboard e jabo...")
    try:
        opener = None
        for sel in (
            'button[aria-label*="user" i]:visible',
            'summary[aria-label*="user" i]:visible',
            'summary[aria-label*="profile" i]:visible',
            ".AppHeader-user:visible",
            "header img.avatar:visible",
        ):
            try:
                loc = page.locator(sel)
                if loc.count() and loc.first.is_visible():
                    opener = loc.first
                    break
            except Exception:
                continue
        if opener is not None:
            human_pause(0.4, 0.9)
            human_mouse_click(page, opener, reason="avatar menu open korchi")
            time.sleep(random.uniform(0.8, 1.6))
            dash = None
            try:
                cand = page.locator('a[href="/dashboard"]:visible')
                if not cand.count():
                    cand = page.get_by_role("link", name=re.compile(r"^\s*Dashboard\s*$", re.I))
                for i in range(min(cand.count(), 6)):
                    el = cand.nth(i)
                    if el.is_visible():
                        dash = el
                        break
            except Exception:
                pass
            if dash is not None:
                human_mouse_click(page, dash, reason="'Dashboard' link click korchi")
                t0 = time.time()
                while time.time() - t0 < 15:
                    if "/dashboard" in (page.url or ""):
                        break
                    time.sleep(0.5)
                if "/dashboard" in (page.url or ""):
                    log(f"[dashboard] avatar menu diye poushalam: {page.url}")
                    return True
                log(f"[dashboard] avatar menu click-er por dashboard e poushachhi na ({page.url}); fallback korchi...")
    except Exception as e:
        log(f"[dashboard] avatar menu navigation warning: {e}")
    try:
        page.keyboard.press("Escape")
    except Exception:
        pass
    log("[dashboard] fallback: direct https://github.com/dashboard open korchi...")
    page.goto("https://github.com/dashboard", wait_until="domcontentloaded", timeout=60000)
    return True


def _browse_scroll_page(page, seconds, label="", session_username=None):
    """Ekta page-e manus-er moto slow scroll/read kore nirdisto somoy katiye dey.
    session_username dile protiti step-e GitHub session logged-in ache kina check kore."""
    seconds = max(0.0, float(seconds))
    if seconds <= 0:
        return
    if label:
        log(f"[browse] {label} (~{seconds:.0f}s)...")
    t_end = time.time() + seconds
    try:
        page.mouse.move(random.randint(280, 800), random.randint(180, 560))
    except Exception:
        pass
    while time.time() < t_end:
        rest = t_end - time.time()
        if rest <= 0:
            break
        time.sleep(min(random.uniform(1.2, 4.0), rest))
        if session_username:
            ensure_github_session(page, session_username, f"browse scroll ({label or 'page'})")
        if time.time() >= t_end:
            break
        try:
            r = random.random()
            if r < 0.58:
                page.mouse.wheel(0, random.randint(120, 480))
            elif r < 0.78:
                page.mouse.wheel(0, -random.randint(100, 320))
            elif r < 0.92:
                page.mouse.move(
                    random.randint(260, 860),
                    random.randint(160, 600),
                    steps=random.randint(6, 14),
                )
            else:
                time.sleep(min(random.uniform(1.5, 3.5), max(0.0, t_end - time.time())))
        except Exception:
            pass


def _browse_goto(page, selectors, url, label, expect_substr=None):
    """UI link click kore page-e jay; na paile direct URL fallback."""
    log(f"[browse] {label} e jabo...")
    for sel in selectors:
        try:
            loc = page.locator(sel)
            for i in range(min(loc.count(), 6)):
                el = loc.nth(i)
                try:
                    if not el.is_visible():
                        continue
                except Exception:
                    continue
                human_pause(0.3, 0.8)
                human_mouse_click(page, el, reason=f"{label} link click korchi")
                time.sleep(random.uniform(0.8, 1.6))
                if not expect_substr or expect_substr in (page.url or ""):
                    return True
                break
        except Exception:
            continue
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        time.sleep(random.uniform(0.8, 1.5))
    except Exception as e:
        log(f"[browse] {label} goto warning: {e}")
    return False


def _browse_profile_via_avatar(page, username):
    """Avatar menu theke 'Your profile' click kore nijer profile page-e jay."""
    log("[browse] avatar menu theke nijer profile e jabo...")
    try:
        opener = None
        for sel in (
            'button[aria-label*="user" i]:visible',
            'summary[aria-label*="user" i]:visible',
            'summary[aria-label*="profile" i]:visible',
            ".AppHeader-user:visible",
            "header img.avatar:visible",
        ):
            try:
                loc = page.locator(sel)
                if loc.count() and loc.first.is_visible():
                    opener = loc.first
                    break
            except Exception:
                continue
        if opener is not None:
            human_pause(0.4, 0.9)
            human_mouse_click(page, opener, reason="avatar menu open korchi")
            time.sleep(random.uniform(0.8, 1.6))
            link = None
            for sel in (
                f'a[href="/{username}"]:visible',
                'a[href^="/"]:has-text("Your profile")',
            ):
                try:
                    loc = page.locator(sel)
                    for i in range(min(loc.count(), 6)):
                        el = loc.nth(i)
                        if el.is_visible():
                            link = el
                            break
                    if link is not None:
                        break
                except Exception:
                    continue
            if link is not None:
                human_mouse_click(page, link, reason="'Your profile' link click korchi")
                t0 = time.time()
                while time.time() - t0 < 12:
                    if f"/{username.lower()}" in (page.url or "").lower() and "/settings" not in (page.url or "").lower():
                        log(f"[browse] profile page-e poushalam: {page.url}")
                        return True
                    time.sleep(0.5)
    except Exception as e:
        log(f"[browse] avatar profile navigation warning: {e}")
    try:
        page.keyboard.press("Escape")
    except Exception:
        pass
    try:
        page.goto(f"https://github.com/{username}", wait_until="domcontentloaded", timeout=60000)
        time.sleep(random.uniform(0.8, 1.5))
    except Exception as e:
        log(f"[browse] profile goto warning: {e}")
    return False


def human_browse_session(page, username=None):
    """Login-er por 6-14 min (config) GitHub-e natural browsing:
    dashboard feed scroll, Explore, Notifications, nijer profile/repositories,
    settings page dekha, majhe majhe idle/away pause. Kono star/follow/comment
    moto action kore na — shudhu safe page dekha/scroll."""
    if not HUMAN_LIKE_SPEED:
        return
    lo, hi = HUMAN_SESSION_RANGE
    if hi <= 0:
        return
    total = random.uniform(float(lo), float(hi))
    log(
        f"[browse] login-er por GitHub-e natural somoy katabo (~{total / 60:.1f} min "
        f"| {total:.0f}s) — feed/explore/notifications/profile dekhe..."
    )
    t_end = time.time() + total
    # Login-er por sathe sathe kono navigation/click na ? prothome landing page-ta
    # natural vabe scroll/kore dekhi (human login-er por er moto).
    landing_dur = min(max(0.0, t_end - time.time()), random.uniform(18.0, 42.0))
    if landing_dur > 2.0:
        log(f"[browse] login-er por prothome landing page dekhe nicchi (~{landing_dur:.0f}s)...")
        try:
            _browse_scroll_page(page, landing_dur, "landing page scroll korchi", session_username=username)
        except Exception:
            time.sleep(landing_dur)
    actions_done = 0
    pool = [
        "feed", "feed", "feed",
        "explore", "explore",
        "notifications",
        "profile", "profile",
        "repositories",
        "settings",
        "idle",
    ]
    last = None
    first = True
    while time.time() < t_end:
        if username:
            ensure_github_session(page, username, "browse session")
        remaining = t_end - time.time()
        if remaining < 5:
            time.sleep(remaining)
            break
        choices = [
            a
            for a in pool
            if a != last and not (a == "settings" and actions_done < 2)
        ] or [a for a in pool if a != last] or pool
        act = random.choice(choices)
        last = act
        try:
            if act == "feed":
                if first and "/dashboard" in (page.url or ""):
                    first = False
                else:
                    try:
                        goto_dashboard_like_human(page)
                    except Exception:
                        pass
                    first = False
                dur = min(t_end - time.time(), random.uniform(35, 110))
                _browse_scroll_page(page, dur, "dashboard feed scroll korchi", session_username=username)
            elif act == "explore":
                _browse_goto(
                    page,
                    ['a[href="/explore"]:visible', 'nav a[href="/explore"]:visible'],
                    "https://github.com/explore",
                    "Explore",
                    expect_substr="/explore",
                )
                dur = min(t_end - time.time(), random.uniform(20, 65))
                _browse_scroll_page(page, dur, "Explore page dekhe nicchi", session_username=username)
            elif act == "notifications":
                _browse_goto(
                    page,
                    [
                        'a[href="/notifications"]:visible',
                        'a[aria-label*="Notifications" i]:visible',
                    ],
                    "https://github.com/notifications",
                    "Notifications",
                    expect_substr="/notifications",
                )
                dur = min(t_end - time.time(), random.uniform(12, 40))
                _browse_scroll_page(page, dur, "Notifications dekhe nicchi", session_username=username)
            elif act == "profile" and username:
                _browse_profile_via_avatar(page, username)
                dur = min(t_end - time.time(), random.uniform(18, 50))
                _browse_scroll_page(page, dur, "nijer profile dekhe nicchi", session_username=username)
            elif act == "repositories" and username:
                url = f"https://github.com/{username}?tab=repositories"
                if f"/{username}" not in (page.url or ""):
                    _browse_profile_via_avatar(page, username)
                _browse_goto(
                    page,
                    ['a[href*="tab=repositories"]:visible'],
                    url,
                    "Repositories tab",
                    expect_substr="tab=repositories",
                )
                dur = min(t_end - time.time(), random.uniform(15, 40))
                _browse_scroll_page(page, dur, "repositories list dekhe nicchi", session_username=username)
            elif act == "settings":
                _goto_settings_via_ui(
                    page,
                    "https://github.com/settings/appearance",
                    "/settings/appearance",
                    sidebar_selectors=(
                        'a[href="/settings/appearance"]:visible',
                        'a:has-text("Appearance")',
                    ),
                    log_label="Settings appearance page",
                )
                dur = min(t_end - time.time(), random.uniform(12, 30))
                _browse_scroll_page(page, dur, "settings page dekhe nicchi", session_username=username)
            else:
                dur = min(t_end - time.time(), random.uniform(20, 60))
                log(f"[browse] ektu idle/away (~{dur:.0f}s)...")
                t_i = time.time() + dur
                while time.time() < t_i:
                    time.sleep(min(random.uniform(2.0, 4.5), max(0.0, t_i - time.time())))
                    if username:
                        ensure_github_session(page, username, "browse idle")
                    if random.random() < 0.4:
                        try:
                            page.mouse.move(
                                random.randint(250, 850),
                                random.randint(150, 600),
                                steps=random.randint(5, 12),
                            )
                        except Exception:
                            pass
        except Exception as e:
            if isinstance(e, RuntimeError) and "GitHub session lost" in str(e):
                raise
            log(f"[browse] activity '{act}' warning: {e}")
            time.sleep(random.uniform(1.0, 2.5))
        if username:
            ensure_github_session(page, username, f"browse activity '{act}'")
        actions_done += 1
        time.sleep(random.uniform(0.8, 2.0))
    log("[browse] login-er por er natural browsing shesh: OK")


def goto_new_repo_like_human(page):
    """Header '+' (Create new) menu theke 'New repository' click kore /new e jay
    (fallback direct URL)."""
    log("[repo] header '+' menu theke 'New repository' e jabo...")
    try:
        plus = None
        for sel in (
            'button[aria-label*="Create new" i]:visible',
            'summary[aria-label*="Create new" i]:visible',
            "#create-new-button:visible",
            'button[aria-label*="New" i][aria-haspopup]:visible',
        ):
            try:
                loc = page.locator(sel)
                if loc.count() and loc.first.is_visible():
                    plus = loc.first
                    break
            except Exception:
                continue
        if plus is not None:
            human_pause(0.4, 0.9)
            human_mouse_click(page, plus, reason="'+' create new menu open korchi")
            time.sleep(random.uniform(0.7, 1.5))
            item = None
            for sel in (
                'a[href="/new"]:visible',
                '[role="menuitem"]:has-text("New repository")',
            ):
                try:
                    loc = page.locator(sel)
                    for i in range(min(loc.count(), 6)):
                        el = loc.nth(i)
                        if el.is_visible():
                            item = el
                            break
                    if item is not None:
                        break
                except Exception:
                    continue
            if item is not None:
                human_mouse_click(page, item, reason="'New repository' click korchi")
                t0 = time.time()
                while time.time() - t0 < 15:
                    if "/new" in (page.url or ""):
                        break
                    time.sleep(0.5)
                if "/new" in (page.url or ""):
                    log(f"[repo] UI menu diye new repo page-e poushalam: {page.url}")
                    return True
    except Exception as e:
        log(f"[repo] UI navigation warning: {e}")
    try:
        page.keyboard.press("Escape")
    except Exception:
        pass
    log("[repo] fallback: direct https://github.com/new open korchi...")
    page.goto("https://github.com/new", wait_until="domcontentloaded", timeout=60000)
    return True


def _click_first_visible(page, selectors):
    """Selectors list theke prothom visible locator return kore (na thakle None)."""
    for sel in selectors:
        try:
            loc = page.locator(sel)
            for i in range(min(loc.count(), 6)):
                el = loc.nth(i)
                try:
                    if el.is_visible():
                        return el
                except Exception:
                    continue
        except Exception:
            continue
    return None


def _goto_settings_via_ui(
    page,
    target_url,
    target_substr,
    sidebar_selectors=(),
    log_label="settings",
):
    """Avatar menu -> Settings -> sidebar link click kore target page-e jay.
    UI path fail korle direct URL fallback (kintu age human-like click chesta)."""
    log(f"[human] avatar menu theke {log_label} e jabo...")
    try:
        opener = _click_first_visible(
            page,
            (
                'button[aria-label*="user" i]:visible',
                'summary[aria-label*="user" i]:visible',
                'summary[aria-label*="profile" i]:visible',
                ".AppHeader-user:visible",
                "header img.avatar:visible",
            ),
        )
        if opener is not None:
            human_pause(0.4, 0.9)
            human_mouse_click(page, opener, reason="avatar menu open korchi")
            time.sleep(random.uniform(0.8, 1.6))
            settings_link = _click_first_visible(
                page,
                (
                    'a[href="/settings/profile"]:visible',
                    'a[href="/settings"]:visible',
                    '[role="menuitem"]:has-text("Settings")',
                    'a:has-text("Settings")',
                ),
            )
            if settings_link is not None:
                human_mouse_click(page, settings_link, reason="'Settings' link click korchi")
                t0 = time.time()
                while time.time() - t0 < 15:
                    if "/settings" in (page.url or ""):
                        break
                    time.sleep(0.5)
            if "/settings" in (page.url or ""):
                log(f"[human] Settings page-e poushalam: {page.url}")
                time.sleep(random.uniform(0.8, 1.5))
                if target_substr and target_substr in (page.url or ""):
                    return True
                if sidebar_selectors:
                    side = _click_first_visible(page, sidebar_selectors)
                    if side is not None:
                        human_mouse_click(page, side, reason=f"{log_label} link click korchi")
                        t0 = time.time()
                        while time.time() - t0 < 12:
                            if target_substr in (page.url or ""):
                                break
                            time.sleep(0.5)
                        if target_substr in (page.url or ""):
                            log(f"[human] {log_label} page-e poushalam: {page.url}")
                            return True
    except Exception as e:
        log(f"[human] {log_label} UI navigation warning: {e}")
    try:
        page.keyboard.press("Escape")
    except Exception:
        pass
    log(f"[human] fallback: direct {target_url} open korchi...")
    page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
    return True


def goto_token_settings_like_human(page):
    """Avatar menu -> Settings -> Developer settings -> Personal access
    tokens -> Tokens (classic) -> Generate new token (classic); kono step
    fail korle direct /settings/tokens/new fallback."""
    target_url = "https://github.com/settings/tokens/new"
    log("[token] avatar menu theke Settings -> Developer settings -> token page e jabo...")
    try:
        opener = _click_first_visible(
            page,
            (
                'button[aria-label*="user" i]:visible',
                'summary[aria-label*="user" i]:visible',
                'summary[aria-label*="profile" i]:visible',
                ".AppHeader-user:visible",
                "header img.avatar:visible",
            ),
        )
        if opener is not None:
            human_pause(0.4, 0.9)
            human_mouse_click(page, opener, reason="avatar menu open korchi")
            time.sleep(random.uniform(0.8, 1.6))
            settings_link = _click_first_visible(
                page,
                (
                    'a[href="/settings/profile"]:visible',
                    'a[href="/settings"]:visible',
                    '[role="menuitem"]:has-text("Settings")',
                ),
            )
            if settings_link is not None:
                human_mouse_click(page, settings_link, reason="'Settings' link click korchi")
                t0 = time.time()
                while time.time() - t0 < 15:
                    if "/settings" in (page.url or ""):
                        break
                    time.sleep(0.5)
            if "/settings" in (page.url or ""):
                time.sleep(random.uniform(0.8, 1.5))
                dev = _click_first_visible(
                    page,
                    (
                        'a[href="/settings/developers"]:visible',
                        'a[href="/settings/apps"]:visible',
                        'a:has-text("Developer settings")',
                    ),
                )
                if dev is not None:
                    human_mouse_click(page, dev, reason="'Developer settings' link click korchi")
                    time.sleep(random.uniform(1.2, 2.0))
                    pat = _click_first_visible(
                        page,
                        (
                            'a:has-text("Personal access tokens")',
                            'summary:has-text("Personal access tokens")',
                        ),
                    )
                    if pat is not None:
                        human_mouse_click(page, pat, reason="'Personal access tokens' click korchi")
                        time.sleep(random.uniform(0.9, 1.6))
                        classic = _click_first_visible(
                            page,
                            (
                                'a:has-text("Tokens (classic)")',
                                'a[href="/settings/tokens"]:visible',
                            ),
                        )
                        if classic is not None:
                            human_mouse_click(page, classic, reason="'Tokens (classic)' click korchi")
                            t0 = time.time()
                            while time.time() - t0 < 12:
                                u = page.url or ""
                                if "/settings/tokens" in u and "/new" not in u:
                                    break
                                time.sleep(0.5)
                            time.sleep(random.uniform(0.8, 1.5))
                            gen = _click_first_visible(
                                page,
                                (
                                    'a:has-text("Generate new token")',
                                    'summary:has-text("Generate new token")',
                                    'button:has-text("Generate new token")',
                                ),
                            )
                            if gen is not None:
                                human_mouse_click(page, gen, reason="'Generate new token' click korchi")
                                time.sleep(random.uniform(0.8, 1.5))
                                gen2 = _click_first_visible(
                                    page,
                                    (
                                        'a:has-text("Generate new token (classic)")',
                                        'a[href="/settings/tokens/new"]:visible',
                                    ),
                                )
                                if gen2 is not None:
                                    human_mouse_click(
                                        page,
                                        gen2,
                                        reason="'Generate new token (classic)' click korchi",
                                    )
                                    t0 = time.time()
                                    while time.time() - t0 < 12:
                                        if "/settings/tokens/new" in (page.url or ""):
                                            break
                                        time.sleep(0.5)
    except Exception as e:
        log(f"[token] UI navigation warning: {e}")
    if "/settings/tokens/new" in (page.url or ""):
        log(f"[token] UI click diye token page-e poushalam: {page.url}")
        return True
    try:
        page.keyboard.press("Escape")
    except Exception:
        pass
    log(f"[token] fallback: direct {target_url} open korchi...")
    page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
    return True


def human_mouse_click(page, locator, reason=""):
    """Button-er upor curved/irregular mouse path diye giye hover pause diye
    real mouse click kore (manual mouse click-er moto, instant locator.click na)."""
    if not HUMAN_LIKE_SPEED:
        locator.click(timeout=8000)
        return
    try:
        locator.scroll_into_view_if_needed(timeout=3000)
    except Exception:
        pass
    try:
        box = locator.bounding_box(timeout=4000)
    except Exception:
        box = None
    if not box:
        locator.click(timeout=8000)
        return
    tx = box["x"] + box["width"] * random.uniform(0.35, 0.65)
    ty = box["y"] + box["height"] * random.uniform(0.35, 0.65)
    sx = tx + random.uniform(-220, 220)
    sy = ty + random.uniform(-160, 160)
    cx1 = sx + (tx - sx) * random.uniform(0.20, 0.40) + random.uniform(-45, 45)
    cy1 = sy + (ty - sy) * random.uniform(0.15, 0.35) + random.uniform(-55, 55)
    cx2 = sx + (tx - sx) * random.uniform(0.60, 0.85) + random.uniform(-35, 35)
    cy2 = sy + (ty - sy) * random.uniform(0.65, 0.90) + random.uniform(-45, 45)
    try:
        page.mouse.move(sx, sy)
        time.sleep(random.uniform(0.15, 0.35))
        steps = random.randint(22, 38)
        for i in range(1, steps + 1):
            t = i / steps
            u = 1 - t
            x = (u ** 3) * sx + 3 * (u ** 2) * t * cx1 + 3 * u * (t ** 2) * cx2 + (t ** 3) * tx
            y = (u ** 3) * sy + 3 * (u ** 2) * t * cy1 + 3 * u * (t ** 2) * cy2 + (t ** 3) * ty
            jitter = 0.6 if t < 0.9 else 0.2
            page.mouse.move(x + random.uniform(-jitter, jitter), y + random.uniform(-jitter, jitter))
            time.sleep(random.uniform(0.008, 0.028))
        page.mouse.move(tx, ty)
        time.sleep(random.uniform(0.30, 0.70))  # hover pause
        page.mouse.down()
        time.sleep(random.uniform(0.06, 0.15))
        page.mouse.up()
        time.sleep(random.uniform(0.15, 0.35))
        if reason:
            log(f"[human] {reason} (mouse click)")
    except Exception as e:
        log(f"[human] mouse click fallback: {e}")
        locator.click(timeout=8000)


def type_text(page, locator, text, delay=50, clear=True, allow_typo_fix=False):
    """Click a field, optionally clear it, then type slowly like a human."""
    locator.click(timeout=8000)
    human_pause(0.12, 0.35)
    if clear:
        page.keyboard.press("Control+A")
        human_pause(0.08, 0.18)
        page.keyboard.press("Backspace")
        human_pause(0.08, 0.18)
    text = "" if text is None else str(text)
    if not HUMAN_LIKE_SPEED:
        locator.press_sequentially(text, delay=delay)
        return
    base_delay = max(int(delay), HUMAN_TYPE_MIN_DELAY_MS)
    typo_done = False
    for ch in text:
        if (
            allow_typo_fix
            and not typo_done
            and len(text) >= 16
            and ch.isalpha()
            and random.random() < HUMAN_TYPO_FIX_PROB
        ):
            # Human-like choto bhul: kache-r onno ekta letter type kore backspace diye thik kora
            typo_done = True
            wrong = random.choice([c for c in "abcdefghijklmnopqrstuvwxyz" if c != ch.lower()])
            page.keyboard.type(wrong, delay=random.randint(65, 130))
            human_pause(0.10, 0.26)
            page.keyboard.press("Backspace")
            human_pause(0.07, 0.18)
        char_delay = base_delay + random.randint(0, HUMAN_TYPE_JITTER_MS)
        if random.random() < 0.04:
            char_delay += random.randint(60, 160)  # majhe majhe slow
        page.keyboard.type(ch, delay=char_delay)
        if ch == " ":
            if random.random() < 0.35:
                human_pause(0.06, 0.20)
        elif ch in ".,!?;:-_@":
            if random.random() < 0.25:
                human_pause(0.10, 0.28)
        if random.random() < HUMAN_CHAR_PAUSE_PROB:
            human_pause(0.08, 0.22)
    human_pause(*HUMAN_FIELD_PAUSE_RANGE)


def safe_input_value(locator):
    """Return the current value of an input/textarea, or None on error."""
    try:
        return locator.input_value(timeout=2500)
    except Exception:
        return None


def verify_input_value(
    page, locator, expected, label, secret=False, delay=35, attempts=3, allow_typo_fix=False, fast=False
):
    """Type a value into a field and double-check that the field really holds it.

    Retries with press_sequentially (and a fill() fallback) before giving up.
    fast=True hole human-like slow typing na kore direct fill() + verify kore
    (verification-er por form abar fill korar somoy time bachate).
    Raises RuntimeError if the field cannot be verified.
    """
    expected = "" if expected is None else str(expected)
    for attempt in range(1, attempts + 1):
        try:
            if fast:
                locator.click(timeout=8000)
                locator.fill(expected, timeout=5000)
            else:
                type_text(page, locator, expected, delay=delay, allow_typo_fix=allow_typo_fix)
        except Exception as e:
            log(f"[verify] {label}: typing attempt {attempt} failed: {e}")
            time.sleep(0.2 if fast else 0.3)
            continue
        time.sleep(0.12 if fast else 0.25)
        got = safe_input_value(locator)
        if got == expected:
            if secret:
                log(f"[verify] {label}: OK (hidden, {len(expected)} chars)")
            else:
                log(f"[verify] {label}: OK -> {expected}")
            if not fast:
                human_pause(*HUMAN_FIELD_PAUSE_RANGE)
            return True

        got_len = None if got is None else len(got)
        log(
            f"[verify] {label}: MISMATCH on attempt {attempt} "
            f"(expected {len(expected)} chars, got {got_len} chars). Abar try korchi..."
        )
        # Fallback: direct fill (still fires input events for React inputs)
        try:
            locator.click(timeout=8000)
            locator.fill(expected, timeout=5000)
            time.sleep(0.12 if fast else 0.25)
            got2 = safe_input_value(locator)
            if got2 == expected:
                if secret:
                    log(f"[verify] {label}: OK (hidden, {len(expected)} chars) [fill fallback]")
                else:
                    log(f"[verify] {label}: OK -> {expected} [fill fallback]")
                if not fast:
                    human_pause(*HUMAN_FIELD_PAUSE_RANGE)
                return True
            log(f"[verify] {label}: fill fallback o mismatch (attempt {attempt}).")
        except Exception as e:
            log(f"[verify] {label}: fill fallback error: {e}")
        time.sleep(0.2 if fast else 0.4)
    raise RuntimeError(f"{label} field-e sothik value boshe ni / verify kora jayni.")


def verify_field_equals(page, locator, expected, label, secret=False):
    """Read-only double-check: does the field currently contain the expected value?"""
    expected = "" if expected is None else str(expected)
    got = safe_input_value(locator)
    if got == expected:
        if secret:
            log(f"[verify] {label}: OK (hidden)")
        else:
            log(f"[verify] {label}: OK -> {expected}")
        return True
    if secret:
        log(f"[verify] {label}: MISMATCH (hidden)")
    else:
        log(f"[verify] {label}: MISMATCH -> got {got!r}, expected {expected!r}")
    return False


def normalize_text_block(text):
    """Normalize line endings/trailing spaces for code content comparison."""
    s = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln.rstrip() for ln in s.split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    while lines and lines[0] == "":
        lines.pop(0)
    return "\n".join(lines)


def dump_debug(page, name):
    """Save a screenshot + visible text for troubleshooting."""
    try:
        DEBUG_DIR.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        png = DEBUG_DIR / f"{name}_{stamp}.png"
        txt = DEBUG_DIR / f"{name}_{stamp}.txt"
        page.screenshot(path=str(png), timeout=8000)
        txt.write_text(
            f"URL: {page.url}\nTITLE: {safe_title(page)}\n\n{safe_body_text(page, 3000)}",
            encoding="utf-8",
        )
        log(f"[debug] saved debug/{png.name} and debug/{txt.name}")
    except Exception as e:
        log(f"[debug] dump failed: {e}")


# ---------------------------------------------------------------------------
# Opera discovery / launch
# ---------------------------------------------------------------------------
def find_opera():
    """Return the Opera opera.exe path, or launcher.exe as fallback."""
    candidates = []

    # 1) Registry
    try:
        import winreg

        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for name in ("OperaStable", "OperaGXStable"):
                try:
                    key = winreg.OpenKey(
                        root, rf"Software\Clients\StartMenuInternet\{name}\shell\open\command"
                    )
                    val, _ = winreg.QueryValueEx(key, "")
                    cmd = str(val or "")
                    m = re.search(r'"([^"]+\.exe)"', cmd)
                    if m:
                        candidates.append(m.group(1))
                    else:
                        parts = cmd.split()
                        if parts:
                            candidates.append(parts[0])
                except Exception:
                    pass
    except Exception:
        pass

    # 2) Common install folders
    local = os.environ.get("LOCALAPPDATA", "")
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    bases = [
        Path(local) / "Programs" / "Opera",
        Path(local) / "Programs" / "Opera GX",
        Path(pf) / "Opera",
        Path(pf86) / "Opera",
        Path(pf) / "Opera GX",
        Path(pf86) / "Opera GX",
    ]
    for base in bases:
        candidates.append(base / "opera.exe")
        candidates.append(base / "launcher.exe")
        try:
            if base.is_dir():
                for d in sorted(base.iterdir(), key=lambda x: x.name, reverse=True):
                    if d.is_dir():
                        candidates.append(d / "opera.exe")
        except Exception:
            pass

    # 3) PATH
    try:
        import shutil

        for exe_name in ("opera", "opera.exe"):
            found = shutil.which(exe_name)
            if found:
                candidates.append(found)
    except Exception:
        pass

    # Expand env vars, dedupe
    resolved = []
    seen = set()
    for c in candidates:
        try:
            p = Path(os.path.expandvars(str(c)))
        except Exception:
            continue
        key = str(p).lower()
        if key in seen:
            continue
        seen.add(key)
        resolved.append(p)

    # Prefer the real opera.exe over launcher.exe
    for p in resolved:
        if p.is_file() and p.name.lower() == "opera.exe":
            return p
    for p in resolved:
        if p.is_file() and p.name.lower() == "launcher.exe":
            return p
    return None


def find_opera_profile(opera_exe):
    """Return Opera's user-data directory (the one that contains 'Default')."""
    appdata = Path(os.environ.get("APPDATA", ""))
    base = appdata / "Opera Software"
    exe_lower = str(opera_exe or "").lower()
    if "gx" in exe_lower:
        names = ["Opera GX Stable", "Opera Stable"]
    else:
        names = ["Opera Stable", "Opera GX Stable"]

    for name in names:
        p = base / name
        if (p / "Default").is_dir() or (p / "Local State").is_file():
            return p
    # Profile data clear kora thakle folder empty hote pare; tokhono path dorkar
    for name in names:
        p = base / name
        if p.is_dir():
            return p

    try:
        if base.is_dir():
            for d in base.iterdir():
                if d.is_dir() and (d / "Default").is_dir():
                    return d
            for d in base.iterdir():
                if d.is_dir():
                    return d
    except Exception:
        pass
    return None


GMAIL_KEEP_COOKIE_DOMAINS = (
    "google.com",
    "googleapis.com",
    "gstatic.com",
    "googleusercontent.com",
    "ggpht.com",
)


def _cookie_host_kept_for_gmail(host_key):
    """Gmail/Google login-er cookie host gulo rakhbo; baki sob bad."""
    h = (host_key or "").strip().lower().lstrip(".")
    if not h:
        return False
    for d in GMAIL_KEEP_COOKIE_DOMAINS:
        if h == d or h.endswith("." + d):
            return True
    return False


def _remove_path_force(p):
    """File/folder force remove (read-only holeo). Success hole True."""
    try:
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p, ignore_errors=True)
            if p.exists():
                for sub in list(p.rglob("*")):
                    try:
                        os.chmod(sub, 0o700)
                    except Exception:
                        pass
                shutil.rmtree(p, ignore_errors=True)
            return not p.exists()
        p.unlink()
        return True
    except Exception:
        return False


def _clean_cookie_db_keep_gmail(db_path):
    """Opera bondho thaka obosthay SQLite cookie DB theke Gmail/Google
    domain chara sob cookie row muche dao. Return dict:
    {ok, kept_cookies, kept_hosts, removed_hosts}."""
    import sqlite3

    db_path = Path(db_path)
    out = {"ok": False, "kept_cookies": 0, "kept_hosts": [], "removed_hosts": []}
    if not db_path.is_file():
        return out
    con = None
    try:
        con = sqlite3.connect(str(db_path), timeout=20)
        cur = con.cursor()
        try:
            cur.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except Exception:
            pass
        hosts = [
            r[0]
            for r in cur.execute("SELECT DISTINCT host_key FROM cookies").fetchall()
        ]
        kept_hosts, removed_hosts = [], []
        for h in hosts:
            if _cookie_host_kept_for_gmail(h):
                kept_hosts.append(h)
                continue
            try:
                cur.execute("DELETE FROM cookies WHERE host_key=?", (h,))
                removed_hosts.append(h)
            except Exception:
                pass
        con.commit()
        try:
            cur.execute("VACUUM")
        except Exception:
            pass
        con.commit()
        kept_cookies = cur.execute("SELECT COUNT(*) FROM cookies").fetchone()[0]
        out.update(
            ok=True,
            kept_cookies=int(kept_cookies or 0),
            kept_hosts=sorted(kept_hosts),
            removed_hosts=sorted(removed_hosts),
        )
        return out
    except Exception as e:
        log(f"[cleanup] cookie DB clean warning: {type(e).__name__}: {e}")
        return out
    finally:
        if con is not None:
            try:
                con.close()
            except Exception:
                pass


def clear_opera_profile_data(profile_dir):
    """Cycle shesh e Opera bondho kore Gmail/Google login CHARA baki sob
    browser data (cookies, cache, history, sessions, local/IndexedDB storage,
    saved logins, temp-mail data etc.) muche dao — jate porer cycle fresh
    Opera-e shuru hoy kintu Gmail login thik thake.

    Gmail login-er jonno rakha hoy:
      - profile root-er `Local State` (cookie encryption key)
      - `Default/Network/Cookies` SQLite DB-r sudhu Google/Gmail host-er rows
    Baki sob file/folder remove kora hoy. (Ei function age puro profile
    muchhe dit, te Gmail-o logout hoye jeto.)"""
    profile_dir = Path(profile_dir)
    log("[cleanup] Opera bondho kore Gmail/Google chara sob browser data clear korchi...")
    closed = close_running_opera()
    if not closed:
        log("[cleanup] WARNING: kichu Opera process bondho kora gelo na; kichu file locked thakte pare.")

    removed = 0
    failed = 0
    notes = []
    # Root-e shudhu ei duita thakbe
    keep_root = {"local state", "default"}

    if profile_dir.is_dir():
        default_dir = profile_dir / "Default"
        # 1) Cookie DB (Network/Cookies, ba purono Default/Cookies) clean kori
        cookie_dbs = [default_dir / "Network" / "Cookies", default_dir / "Cookies"]
        for dbp in cookie_dbs:
            if not dbp.is_file():
                continue
            st = _clean_cookie_db_keep_gmail(dbp)
            if st["ok"]:
                notes.append(
                    f"{dbp.name} kept={st['kept_cookies']} cookies "
                    f"({len(st['kept_hosts'])} Google/Gmail host), "
                    f"removed_hosts={len(st['removed_hosts'])}"
                )
                # DB-er sidecar file gulo bad (clean commit-er por dorkar nei)
                for sfx in ("-wal", "-shm", "-journal"):
                    sp = Path(str(dbp) + sfx)
                    try:
                        if sp.exists():
                            sp.unlink()
                    except Exception:
                        pass
            else:
                notes.append(f"{dbp.name}: clean fail — DB ta delete korchi na")

        # 2) Default-er vitore shudhu cookie DB (Network/Cookies) rakhi
        if default_dir.is_dir():
            keep_names = set()
            if (default_dir / "Network" / "Cookies").is_file():
                keep_names.add("network")
            if (default_dir / "Cookies").is_file():
                keep_names.add("cookies")
            for item in list(default_dir.iterdir()):
                if item.name.lower() in keep_names:
                    continue
                if _remove_path_force(item):
                    removed += 1
                else:
                    failed += 1
                    log(f"[cleanup] remove failed: Default/{item.name}")
            net_dir = default_dir / "Network"
            if net_dir.is_dir():
                for item in list(net_dir.iterdir()):
                    if item.name == "Cookies":
                        continue
                    if _remove_path_force(item):
                        removed += 1
                    else:
                        failed += 1
                        log(f"[cleanup] remove failed: Default/Network/{item.name}")

        # 3) Profile root-e shudhu Local State + Default rakhi
        for item in list(profile_dir.iterdir()):
            if item.name.lower() in keep_root:
                continue
            if _remove_path_force(item):
                removed += 1
            else:
                failed += 1
                log(f"[cleanup] remove failed: {item.name}")
    else:
        log(f"[cleanup] profile folder nei: {profile_dir}")

    # Locked thaka non-kept file gulo (jemon assistant.log) ektu pore abar try
    if profile_dir.is_dir():
        for retry in range(1, 4):
            leftovers = [
                it for it in profile_dir.iterdir() if it.name.lower() not in keep_root
            ]
            if not leftovers:
                break
            time.sleep(1.0)
            for item in leftovers:
                if _remove_path_force(item):
                    removed += 1
                    failed = max(0, failed - 1)

    leftover_names = (
        sorted(p.name for p in profile_dir.iterdir()) if profile_dir.is_dir() else []
    )
    # Opera-er harmless log/pref file kono process lock kore rakhle wipe fail
    # dhora hobe na (baki sob data already clear).
    non_critical = keep_root | {"assistant.log", "assistant_prefs.json"}
    critical_left = [n for n in leftover_names if n.lower() not in non_critical]
    log("[cleanup] " + ("; ".join(notes) if notes else "kono cookie DB pawa jayni"))
    if leftover_names:
        log(f"[cleanup] leftover (kept): {leftover_names}")
    log(
        f"[cleanup] Browser data cleared (Gmail login kept): {removed} items removed, "
        f"{failed} failed, leftover={len(leftover_names)} -> {profile_dir}"
    )
    return len(critical_left) == 0


def opera_pids():
    pids = []
    for p in psutil.process_iter(["pid", "name"]):
        try:
            if (p.info.get("name") or "").lower() == "opera.exe":
                pids.append(p.info["pid"])
        except Exception:
            pass
    return pids


def close_running_opera():
    """Close all running Opera processes (gracefully first, then forcefully)."""
    if not opera_pids():
        return True

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        subprocess.run(
            ["taskkill", "/IM", "opera.exe", "/T"],
            capture_output=True,
            creationflags=creationflags,
            timeout=20,
        )
    except Exception:
        pass

    t0 = time.time()
    while time.time() - t0 < 10:
        if not opera_pids():
            return True
        time.sleep(0.5)

    log("[opera] forcing remaining Opera processes to close...")
    try:
        subprocess.run(
            ["taskkill", "/F", "/IM", "opera.exe", "/T"],
            capture_output=True,
            creationflags=creationflags,
            timeout=20,
        )
    except Exception:
        pass

    t0 = time.time()
    while time.time() - t0 < 8:
        if not opera_pids():
            return True
        time.sleep(0.5)

    # Last resort
    for pid in opera_pids():
        try:
            psutil.Process(pid).kill()
        except Exception:
            pass
    time.sleep(1)
    return not opera_pids()


def pick_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def cdp_alive(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1.5) as r:
            data = json.load(r)
        return bool(data.get("Browser") or data.get("webSocketDebuggerUrl"))
    except Exception:
        return False


def wait_for_cdp(port, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if cdp_alive(port):
            return True
        time.sleep(0.5)
    return False


def launch_opera(opera_exe, profile_dir, port):
    args = [
        str(opera_exe),
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile_dir}",
        "--start-maximized",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-session-crashed-bubble",
        "--hide-crash-restore-bubble",
        "about:blank",
    ]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(
        args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )


def maximize_opera_windows():
    """Opera-r visible main window maximize kore (choto/non-fullscreen window-e
    drag verification offscreen hoye fail kora theke bachay). Returns count."""
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        pids = set(opera_pids())
        if not pids:
            return 0
        changed = 0
        EnumWindowsProc = ctypes.WINFUNCTYPE(
            wintypes.BOOL, wintypes.HWND, wintypes.LPARAM
        )

        def _cb(hwnd, _lparam):
            nonlocal changed
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value not in pids:
                    return True
                rect = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                if (rect.right - rect.left) > 300 and (rect.bottom - rect.top) > 200:
                    if not user32.IsZoomed(hwnd):
                        user32.ShowWindow(hwnd, 3)  # SW_MAXIMIZE
                        changed += 1
            except Exception:
                pass
            return True

        user32.EnumWindows(EnumWindowsProc(_cb), 0)
        return changed
    except Exception:
        return 0


def _browser_ws_url(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=3) as r:
            return json.load(r).get("webSocketDebuggerUrl")
    except Exception:
        return None


def enforce_single_maximized_opera(port, keep_substr="account.proton.me/mail/signup"):
    """Opera-te jodi ekadhik window khula thake (restore/extra window), main
    window (Proton signup tab jeta te) rekhe baki extra window-er tab gulo
    bondho kore dei (last tab close hole window o bondho hoy). Tarpor main
    window-ke CDP diye maximized kore. Return (window_count, maximized_ok)."""
    try:
        tabs = _cdp_http_json(port, "/json/list") or []
    except Exception:
        return (0, False)
    pages = [t for t in tabs if t.get("type") == "page" and t.get("id")]
    if not pages:
        return (0, False)
    win_of = {}
    browser = None
    ws = _browser_ws_url(port)
    if ws:
        try:
            browser = RawCDP(ws)
        except Exception:
            browser = None
    if browser is not None:
        for t in pages:
            try:
                w = browser.send("Browser.getWindowForTarget", {"targetId": t["id"]})
                win_of[t["id"]] = w.get("windowId")
            except Exception:
                pass
    win_ids = []
    for v in win_of.values():
        if v is not None and v not in win_ids:
            win_ids.append(v)
    n_wins = len(win_ids)
    keep_win = None
    for t in pages:
        if keep_substr in (t.get("url") or "") and t["id"] in win_of:
            keep_win = win_of[t["id"]]
            break
    if keep_win is None and win_ids:
        keep_win = win_ids[0]
    flow_subs = (keep_substr, "github.com/signup")
    closed_extra = 0
    if keep_win is not None and n_wins > 1:
        for t in pages:
            wid = win_of.get(t["id"])
            if wid is None or wid == keep_win:
                continue
            url = t.get("url") or ""
            if any(s in url for s in flow_subs):
                continue  # amader dorkari flow tab — bondho korbo na
            try:
                _cdp_http_json(port, f"/json/close/{t['id']}")
                closed_extra += 1
            except Exception:
                pass
        if closed_extra:
            time.sleep(0.8)
    ok_max = False
    if browser is not None and keep_win is not None:
        try:
            browser.send(
                "Browser.setWindowBounds",
                {"windowId": keep_win, "bounds": {"windowState": "maximized"}},
            )
            time.sleep(0.5)
            bnd = browser.send("Browser.getWindowBounds", {"windowId": keep_win}) or {}
            ok_max = (bnd.get("bounds", {}).get("windowState") == "maximized")
        except Exception:
            ok_max = False
    if browser is not None:
        try:
            browser.close()
        except Exception:
            pass
    try:
        maximize_opera_windows()
    except Exception:
        pass
    if n_wins > 1 or closed_extra or not ok_max:
        log(
            f"[opera] window enforce: windows={n_wins}, extra closed={closed_extra}, "
            f"maximized={ok_max}"
        )
    return (n_wins, ok_max)


def launch_fresh_opera_window(opera_exe, profile_dir):
    """Open a clean/fresh Opera window (no remote debugging) after data wipe."""
    args = [
        str(opera_exe),
        f"--user-data-dir={profile_dir}",
        "--start-maximized",
        "--no-first-run",
        "--no-default-browser-check",
        "about:blank",
    ]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(
        args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )


def find_gmail_page(context):
    pages = list(context.pages)
    # Prefer the exact /mail/u/0/ tab
    for pg in pages:
        try:
            u = pg.url or ""
        except Exception:
            continue
        if "mail.google.com/mail/u/0" in u:
            return pg
    for pg in pages:
        try:
            u = pg.url or ""
        except Exception:
            continue
        if "mail.google.com" in u:
            return pg
    return None


def clear_opera_saved_tabs(profile_dir):
    """Delete Opera's saved session/tab files (called while Opera is closed)."""
    profile_dir = Path(profile_dir)
    removed = 0
    candidates = [
        profile_dir / "Default" / "Sessions",
        profile_dir / "Default" / "Sessions_Encrypted",
        profile_dir / "Sessions",
        profile_dir / "Sessions_Encrypted",
    ]
    for folder in candidates:
        try:
            if folder.is_dir():
                for f in folder.iterdir():
                    if f.is_file():
                        try:
                            f.unlink()
                            removed += 1
                        except Exception:
                            pass
        except Exception:
            pass
    for name in ("Current Session", "Current Tabs", "Last Session", "Last Tabs"):
        for folder in (profile_dir / "Default", profile_dir):
            f = folder / name
            try:
                if f.is_file():
                    f.unlink()
                    removed += 1
            except Exception:
                pass
    log(f"[opera] saved session tabs cleared ({removed} files) -> purano tab restore hobe na.")


def _proton_find_username_frame(page, timeout=30):
    """Proton er username/email challenge iframe + #username input khuje dey.
    (Proton username field ta account-api.proton.me/challenge/... Name=email
    iframe-er bhitore thake.)"""
    t0 = time.time()
    while time.time() - t0 < timeout:
        for fr in page.frames:
            try:
                u = (fr.url or "").lower()
            except Exception:
                continue
            if "challenge" not in u and "proton" not in u:
                continue
            if "name=email" not in u and "challenge/v4" not in u:
                continue
            try:
                inp = fr.locator("#username").first
                if inp.count() and inp.is_visible():
                    return fr, inp
            except Exception:
                continue
        time.sleep(0.5)
    return None, None


PROTON_ORIGINS = (
    "https://account.proton.me",
    "https://account-api.proton.me",
    "https://mail.proton.me",
    "https://mail-api.proton.me",
    "https://proton.me",
    "https://www.proton.me",
    "https://api.proton.me",
)


def _clear_proton_state_cdp(cdp):
    """Proton-er sob domain-er cookie + storage (mail/account sob origin)
    puropuri clear kore. Gmail/GitHub session-e hath dei na. Eta na korle
    purono Proton account (multi-account/switcher) mail.proton.me tab-e
    theke jay ar notun account-er inbox-er bodole purono account dekhay."""
    # 1) proton.me domain-er sob cookie delete (mail.proton.me soho)
    try:
        res = cdp.send("Network.getAllCookies") or {}
        for ck in res.get("cookies", []) or []:
            dom = (ck.get("domain") or "").lower().lstrip(".")
            if dom == "proton.me" or dom.endswith(".proton.me"):
                try:
                    cdp.send(
                        "Network.deleteCookies",
                        {
                            "name": ck.get("name"),
                            "domain": ck.get("domain"),
                            "path": ck.get("path", "/"),
                        },
                    )
                except Exception:
                    pass
    except Exception:
        pass
    # 2) sob Proton origin-er localStorage/IndexedDB/service worker/cookie clear
    for origin in PROTON_ORIGINS:
        try:
            cdp.send(
                "Storage.clearDataForOrigin",
                {"origin": origin, "storageTypes": "all"},
            )
        except Exception:
            pass


def _reset_proton_browser_state(context, page):
    """Protiti cycle-e Proton-er purono cookie/storage clear kore fresh session
    banay — jate agekar failed attempt-er flagged session cookie block na kore."""
    try:
        cdp = context.new_cdp_session(page)
        try:
            _clear_proton_state_cdp(cdp)
            log("[proton] Proton-er purono cookie + mail/account storage clear kora holo (Gmail session rakha hoyeche).")
        finally:
            try:
                cdp.detach()
            except Exception:
                pass
    except Exception as e:
        log(f"[proton] proton state clear warning: {e}")


def start_proton_signup(proton_page):
    """Proton Mail signup-er prothom step:
      - https://account.proton.me/mail/signup open (tab already open)
      - Free plan select -> 'Start using Proton Mail now' click
      - Username field-e unique username; class 'icon-size-4 color-success'
        visible hole username unique dhora hoy (na hole notun username try)
      - Password field-e PROTON_PASSWORD (config_local.py/env theke ashe); tarpor
        confirm password field-e same password.
    Returns dict with username/email/password."""
    page = proton_page
    page.bring_to_front()
    log("[proton] Proton Mail signup page ready korchi...")
    if "account.proton.me" not in (page.url or ""):
        page.goto(PROTON_SIGNUP_URL, wait_until="domcontentloaded", timeout=60000)

    # Page load + plan card wait (SPA, 5-10s lagte pare). Age manus-er moto
    # ektu page dekhe/scroll kore nei (bot-er moto sathe sathe click na).
    human_look_around(page, 2.5, 5.0, reason="Proton signup page dekhe nicchi")
    free_plan = None
    t0 = time.time()
    while time.time() - t0 < 40:
        try:
            # Proton locale onujayi plan text bodlay ("Free" / "Gratis" / "Gratuit"...);
            # Free plan card sobsomoy first card-plan. Tai text-er bodle first
            # visible card-plan (ba free/gratis text wala) select kori.
            cards = page.locator("button.card-plan")
            for ci in range(min(cards.count(), 6)):
                el = cards.nth(ci)
                try:
                    if not el.is_visible():
                        continue
                    ct = (el.inner_text() or "").lower()
                    if ci == 0 or any(
                        k in ct for k in ("free", "gratis", "kostenlos", "gratuit", "gratuito")
                    ):
                        free_plan = el
                        break
                except Exception:
                    continue
            if free_plan is not None:
                break
        except Exception:
            pass
        # form already visible hole plan step skip
        fr0, inp0 = _proton_find_username_frame(page, timeout=1)
        if inp0 is not None:
            break
        time.sleep(0.8)

    # 1) Free plan select
    try:
        if free_plan is not None:
            log("[proton] Free plan select korchi...")
            human_pause(0.5, 1.0)
            human_mouse_click(page, free_plan, reason="Proton 'Free' plan select korchi")
            time.sleep(random.uniform(1.0, 1.8))
            txt = safe_body_text(page, 2000).lower()
            if any(k in txt for k in ("free", "gratis", "gratis", "gratuit", "kostenlos")):
                log("[verify] Proton Free plan select: OK")
        else:
            log("[proton] Free plan card dekhacche na (maybe already selected) — skip korchi.")
    except Exception as e:
        log(f"[proton] Free plan select warning: {e}")

    # 2) 'Start using Proton Mail now' click (form kholbe)
    start_btn = page.get_by_role(
        "button", name="Start using Proton Mail now", exact=False
    )
    try:
        t0 = time.time()
        while time.time() - t0 < 20:
            if start_btn.count() and start_btn.first.is_visible():
                break
            fr_chk, inp_chk = _proton_find_username_frame(page, timeout=1)
            if inp_chk is not None:
                break
            time.sleep(0.6)
        if start_btn.count() and start_btn.first.is_visible():
            human_pause(0.4, 0.9)
            human_mouse_click(
                page,
                start_btn.first,
                reason="'Start using Proton Mail now' click korchi",
            )
            log("[proton] 'Start using Proton Mail now' click kora holo; form load-er wait korchi...")
            time.sleep(random.uniform(1.5, 2.5))
    except Exception as e:
        log(f"[proton] Start button click warning: {e}")

    # 3) Username field (iframe-er bhitore) + uniqueness check
    fr, username_in = _proton_find_username_frame(page, timeout=35)
    if username_in is None:
        raise RuntimeError(
            "Proton username field (challenge iframe-er #username) pawa jayni."
        )
    log("[verify] Proton username field pawa gyeche (iframe challenge): OK")

    chosen = None
    for attempt in range(1, 9):
        cand = generate_username()
        log(f"[proton] username try {attempt}/8: {cand}")
        human_pause(0.4, 0.9)
        try:
            verify_input_value(
                page,
                username_in,
                cand,
                "Proton username",
                delay=max(THINK_TYPE_MIN_DELAY_MS, 60),
                attempts=3,
            )
        except Exception as e:
            log(f"[proton] username type/verify warning: {e}")
            fr, username_in = _proton_find_username_frame(page, timeout=10)
            if username_in is None:
                raise RuntimeError("Proton username field harie gyeche.")
            continue

        # success icon class: icon-size-4 color-success
        ok = False
        t0 = time.time()
        while time.time() - t0 < 18:
            try:
                cur_val = safe_input_value(username_in)
                succ = fr.locator(".icon-size-4.color-success")
                if (
                    (cur_val or "").strip().lower() == cand.lower()
                    and succ.count() > 0
                    and succ.first.is_visible()
                ):
                    ok = True
                    break
                # error/taken message ashle druto retry
                body_txt = (fr.locator("body").inner_text(timeout=800) or "").lower()
                if any(
                    k in body_txt
                    for k in (
                        "already",
                        "not available",
                        "unavailable",
                        "taken",
                        "try another",
                        "not allowed",
                        "invalid",
                    )
                ):
                    log(f"[proton] username {cand!r} available na: {body_txt.strip()[:120]!r}")
                    break
            except Exception:
                pass
            time.sleep(0.5)

        if ok:
            chosen = cand
            log(
                f"[verify] Proton username unique: OK -> {cand} "
                "(class 'icon-size-4 color-success' visible)"
            )
            break
        log(f"[proton] username {cand!r} unique hoyni (success icon asheni); abar try korchi...")
        human_pause(0.6, 1.4)

    if not chosen:
        raise RuntimeError("Proton-e unique username pawa jayni (8 attempt-er poreo).")

    # 4) Password (first field) + confirm password (second field)
    pw_in = page.locator("#password").first
    try:
        pw_in.wait_for(state="visible", timeout=20000)
    except Exception:
        raise RuntimeError("Proton password field (#password) pawa jayni.")
    human_think(page, 1.0, 2.2, reason="Proton password likhchi")
    verify_input_value(
        page,
        pw_in,
        PROTON_PASSWORD,
        "Proton password",
        secret=True,
        delay=max(THINK_TYPE_MIN_DELAY_MS, 65),
        attempts=3,
    )

    confirm_in = page.locator("#password-confirm").first
    try:
        confirm_in.wait_for(state="visible", timeout=15000)
    except Exception:
        raise RuntimeError("Proton confirm password field (#password-confirm) pawa jayni.")
    human_think(page, 0.8, 1.8, reason="Proton confirm password likhchi")
    verify_input_value(
        page,
        confirm_in,
        PROTON_PASSWORD,
        "Proton confirm password",
        secret=True,
        delay=max(THINK_TYPE_MIN_DELAY_MS, 65),
        attempts=3,
    )

    # Double-check both password values
    got_pw = safe_input_value(pw_in)
    got_cf = safe_input_value(confirm_in)
    if got_pw != PROTON_PASSWORD or got_cf != PROTON_PASSWORD:
        raise RuntimeError("Proton password/confirm password verify kora jayni.")
    log("[verify] Proton password + confirm password: OK (same, hidden)")

    # 5) "Start using Proton Mail now" button click (class: button button-pill
    #    button-large button-solid-norm block mx-auto)
    log("[proton] 'Start using Proton Mail now' button click korchi...")
    human_pause(0.5, 1.2)
    submit_btn = None
    try:
        cand = page.locator(
            "button.button.button-pill.button-large.button-solid-norm.block.mx-auto"
        )
        for i in range(min(cand.count(), 10)):
            el = cand.nth(i)
            try:
                if el.is_visible():
                    txt = (el.inner_text() or "").strip().lower()
                    if "start using proton" in txt:
                        submit_btn = el
                        break
                    if submit_btn is None:
                        submit_btn = el
            except Exception:
                continue
    except Exception:
        pass
    if submit_btn is None:
        try:
            alt = page.get_by_role(
                "button", name=re.compile(r"Start\s+using\s+Proton", re.I)
            )
            for i in range(min(alt.count(), 8)):
                el = alt.nth(i)
                if el.is_visible():
                    submit_btn = el
                    break
        except Exception:
            pass
    if submit_btn is None:
        raise RuntimeError(
            "Proton 'Start using Proton Mail now' button "
            "(class: button button-pill button-large button-solid-norm block mx-auto) pawa jayni."
        )
    human_mouse_click(
        page, submit_btn, reason="Proton 'Start using Proton Mail now' click korchi"
    )
    time.sleep(random.uniform(1.5, 2.5))

    # 6) Dialog -> "No, thanks" / "Nee, bedankt" click
    #    (class: button w-full button-large button-ghost-norm)
    log("[proton] dialog-er 'No, thanks' / 'Nee, bedankt' button-er jonno wait korchi...")
    no_thanks = None
    t0 = time.time()
    while time.time() - t0 < 25:
        try:
            cand = page.locator(
                "button.button.w-full.button-large.button-ghost-norm"
            )
            vis = []
            for i in range(min(cand.count(), 12)):
                el = cand.nth(i)
                try:
                    if el.is_visible():
                        vis.append(el)
                except Exception:
                    continue
            for el in vis:
                try:
                    txt = (el.inner_text() or "").strip().lower()
                    no_word = any(
                        k in txt for k in ("no", "nee", "nein", "non", "não", "nao", "nie")
                    )
                    thanks_word = any(
                        k in txt
                        for k in ("thank", "bedankt", "danke", "merci", "gracias", "grazie", "dzięki")
                    )
                    if no_word and thanks_word:
                        no_thanks = el
                        break
                except Exception:
                    continue
            if no_thanks is None and vis:
                # locale jai hok, dialog-er decline button-er class-i eta
                no_thanks = vis[0]
            if no_thanks is not None:
                break
        except Exception:
            pass
        time.sleep(0.5)
    if no_thanks is not None:
        human_pause(0.4, 0.9)
        try:
            log(f"[proton] decline button text: {(no_thanks.inner_text() or '').strip()!r}")
        except Exception:
            pass
        # Dialog animation settle howar por fresh bounding box niye click kori
        # (age animation-er somoy click kore dialog close hoye jete parto).
        time.sleep(random.uniform(1.2, 1.8))
        try:
            no_thanks.scroll_into_view_if_needed(timeout=2000)
        except Exception:
            pass
        human_mouse_click(page, no_thanks, reason="dialog-er 'No, thanks'/'Nee, bedankt' click korchi")
        log("[verify] dialog-er 'No, thanks'/'Nee, bedankt' click: OK")
        time.sleep(random.uniform(1.5, 2.4))
    else:
        log("[proton] 'No, thanks' dialog/button dekhacche na — skip korchi.")

    # 7) Human Verification dialog -> Email option click
    #    English: <span class="" data-title="Email">Email</span>
    #    Dutch:   <span ... data-title="E-mailadres">E-mailadres</span>
    log("[proton] Human Verification dialog-er Email option-er jonno wait korchi...")
    email_pg = None
    email_opt = None
    t0 = time.time()
    while time.time() - t0 < 45:
        # dialog ta main page-e ba onno tab/frame-e thakte pare — sob page/frame khuji
        try:
            pages = list(page.context.pages)
        except Exception:
            pages = [page]
        if page not in pages:
            pages.insert(0, page)
        for pg in pages:
            try:
                frames = list(pg.frames)
            except Exception:
                continue
            for fr in frames:
                try:
                    # data-title locale onujayi bodlay ("Email", "E-mailadres",
                    # "Correo", "E-mail"...). Tai data-title/text-e mail match khuji.
                    cand = fr.locator("[data-title]")
                    for i in range(min(cand.count(), 120)):
                        el = cand.nth(i)
                        try:
                            if not el.is_visible():
                                continue
                            dt = (el.get_attribute("data-title") or "").strip().lower()
                            tx = (el.inner_text() or "").strip().lower()
                            blob = dt + " " + tx
                            if (
                                "mail" in blob
                                or "correo" in blob
                                or "courriel" in blob
                            ) and tx:
                                email_pg = pg
                                email_opt = el
                                break
                        except Exception:
                            continue
                    if email_opt is not None:
                        break
                except Exception:
                    continue
            if email_opt is not None:
                break
        if email_opt is not None:
            break
        time.sleep(0.5)
    if email_opt is None:
        try:
            log(f"[proton] debug: pages={[x.url[:100] for x in page.context.pages]}")
            log(f"[proton] debug body: {' '.join((safe_body_text(page, 1200) or '').split())[:400]!r}")
        except Exception:
            pass
        raise RuntimeError(
            'Human Verification dialog-e Email option (span[data-title="Email" / "E-mailadres"]) pawa jayni.'
        )
    human_pause(0.4, 0.9)
    try:
        log(f"[proton] Email option text: {(email_opt.inner_text() or '').strip()!r}")
    except Exception:
        pass
    try:
        human_mouse_click(email_pg, email_opt, reason="Human Verification dialog-e Email option click korchi")
    except Exception:
        email_opt.click(timeout=8000)
    time.sleep(random.uniform(1.0, 2.0))
    log("[verify] Human Verification dialog-e Email option click kora holo: OK")

    email = f"{chosen}@proton.me"
    log(f"[proton] first step complete: username={chosen} -> {email}")
    return {
        "username": chosen,
        "email": email,
        "password": PROTON_PASSWORD,
        "email_verification_clicked": True,
    }


def prepare_fresh_tabs(context):
    """Close ALL currently open Opera tabs and open 3 fresh tabs:
    https://account.proton.me/mail/signup, https://temp-mail.org/en/, github.com/signup.

    A fresh tab is created first so that Opera doesn't quit while the old tabs
    (including the last one) are being closed.
    """
    fresh = context.new_page()
    closed = 0
    for pg in list(context.pages):
        if pg is fresh:
            continue
        try:
            pg.close()
            closed += 1
        except Exception:
            pass
    log(f"[opera] {closed} ta khola tab bondho kora holo (sob purano tab close).")

    # Tab 1: Proton Mail signup (Free plan -> username -> password)
    proton_page = fresh
    proton_page.bring_to_front()
    # Agekar flagged session/cookie jate block na kore — fresh state kori
    _reset_proton_browser_state(context, proton_page)
    log("[proton] notun tab-e account.proton.me/mail/signup open korchi...")
    try:
        proton_page.goto(PROTON_SIGNUP_URL, wait_until="domcontentloaded", timeout=60000)
    except Exception as e:
        log(f"[proton] signup goto warning: {e}")

    # Tab 2: temp-mail.org/en/ (temporary destination inbox)
    tm_page = context.new_page()
    tm_page.bring_to_front()
    log("[temp-mail] notun tab-e temp-mail.org/en/ open korchi...")
    try:
        tm_page.goto(TEMP_MAIL_URL, wait_until="domcontentloaded", timeout=60000)
    except Exception as e:
        log(f"[temp-mail] goto warning: {e}")

    # Tab 3: GitHub home (signup page-e direct jabo na; home theke Sign up click korbo)
    gh_page = context.new_page()
    gh_page.bring_to_front()
    log("[github] notun tab-e github.com home open korchi...")
    try:
        gh_page.goto(GITHUB_HOME_URL, wait_until="domcontentloaded", timeout=60000)
    except Exception as e:
        log(f"[github] goto warning: {e}")

    proton_page.bring_to_front()
    log(
        "[opera] 3 ta notun tab ready: account.proton.me/mail/signup + temp-mail.org/en/ + "
        f"github.com home (total tabs: {len(context.pages)})"
    )
    return proton_page, tm_page, gh_page


# ---------------------------------------------------------------------------
# Temp-mail + mail.thc.org forwarding alias
# ---------------------------------------------------------------------------
def temp_mail_current_email(tm_page, timeout=60):
    """Wait for temp-mail.org to load and return its current email address."""
    tm_page.bring_to_front()
    try:
        url = tm_page.url or ""
    except Exception:
        url = ""
    if "/view/" in url or not url.startswith(TEMP_MAIL_URL.rstrip("/")):
        try:
            tm_page.goto(TEMP_MAIL_URL, wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            log(f"[temp-mail] goto warning: {e}")
    t0 = time.time()
    last_val = ""
    while time.time() - t0 < timeout:
        try:
            loc = tm_page.locator("#mail")
            if loc.count():
                val = (loc.first.input_value(timeout=1500) or "").strip()
                last_val = val
                if EMAIL_REGEX.fullmatch(val):
                    log(f"[verify] temp-mail address: OK -> {val}")
                    return val
        except Exception:
            pass
        time.sleep(1)
    raise RuntimeError(f"Temp-mail address load hoyni (last value: {last_val!r}).")


def temp_mail_wait_inbox_ready(tm_page, timeout=45):
    """Wait until temp-mail address + inbox row list are fully loaded/settled."""
    addr = temp_mail_current_email(tm_page, timeout=timeout)
    waited = 0.0
    last_ids = None
    stable = 0
    while waited < 15.0:
        try:
            has_list = tm_page.locator(".inbox-dataList").count() > 0
        except Exception:
            has_list = False
        ids = sorted(temp_mail_inbox_ids(tm_page)) if has_list else None
        if has_list and waited >= 2.5 and ids == last_ids:
            stable += 1
            if stable >= 2:
                log(f"[temp-mail] inbox ready (rows={len(ids or [])})")
                return addr
        else:
            stable = 0
        last_ids = ids
        time.sleep(1.0)
        waited += 1.0
    return addr


def temp_mail_rows(tm_page):
    """Return visible inbox rows from temp-mail.org (newest first)."""
    try:
        return tm_page.evaluate(
            """() => {
                const list = document.querySelector('.inbox-dataList');
                if (!list) return [];
                return Array.from(list.querySelectorAll('li'))
                    .filter(li => !li.classList.contains('hide'))
                    .map(li => {
                        const a = li.querySelector('a.viewLink[data-mail-id]');
                        const senderEl = li.querySelector('.inboxSenderEmail');
                        const subjectEl = li.querySelector('.title-subject');
                        return {
                            id: a ? a.getAttribute('data-mail-id') : '',
                            sender: senderEl ? (senderEl.innerText || '').trim() : '',
                            subject: subjectEl ? (subjectEl.innerText || '').trim() : '',
                            text: (li.innerText || '').replace(/\\s+/g, ' ').trim()
                        };
                    })
                    .filter(r => r.id);
            }"""
        ) or []
    except Exception:
        return []


def temp_mail_inbox_ids(tm_page):
    return {r["id"] for r in temp_mail_rows(tm_page) if r.get("id")}


def temp_mail_refresh(tm_page):
    """Click temp-mail's Refresh link only when the address is fully loaded."""
    try:
        loc = tm_page.locator("#mail")
        if not loc.count():
            return False
        addr = (loc.first.input_value(timeout=1500) or "").strip()
        if not EMAIL_REGEX.fullmatch(addr):
            return False
        btn = tm_page.locator("a.click-to-refresh, button.click-to-refresh").first
        if btn.count() and btn.is_visible():
            btn.click(timeout=4000)
            return True
    except Exception:
        pass
    return False


def temp_mail_delete_and_wait_new(tm_page, old_email=None, timeout=60):
    """Delete the current temp-mail address (temp-mail Delete button) and wait
    until a NEW temp-mail email address appears. Used when mail.thc.org shows a
    rate-limit warning so the console can be retried with the new address."""
    tm_page.bring_to_front()
    if "/view/" in (tm_page.url or ""):
        try:
            tm_page.goto(TEMP_MAIL_URL, wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            log(f"[temp-mail] inbox goto warning: {e}")
    if old_email is None:
        try:
            old_email = temp_mail_current_email(tm_page, timeout=30)
        except Exception:
            old_email = None
    log(f"[temp-mail] current temp email delete korchi: {old_email!r}")

    clicked = False
    try:
        btn = tm_page.locator(
            "#click-to-delete, button.click-to-delete, a.click-to-delete"
        ).first
        if btn.count():
            try:
                btn.click(timeout=6000)
                clicked = True
            except Exception:
                try:
                    btn.evaluate("el => el.click()")
                    clicked = True
                except Exception as e:
                    log(f"[temp-mail] delete JS click warning: {e}")
    except Exception as e:
        log(f"[temp-mail] delete click warning: {e}")
    if not clicked:
        raise RuntimeError("Temp-mail Delete button click kora jayni.")

    time.sleep(1.0)
    t0 = time.time()
    last_val = ""
    while time.time() - t0 < timeout:
        try:
            loc = tm_page.locator("#mail")
            val = (loc.first.input_value(timeout=1500) or "").strip() if loc.count() else ""
            last_val = val
            if EMAIL_REGEX.fullmatch(val) and (
                not old_email or val.lower() != old_email.lower()
            ):
                log(f"[verify] new temp-mail address: OK -> {val} (old: {old_email})")
                time.sleep(1.5)
                return val
        except Exception:
            pass
        time.sleep(1)
    raise RuntimeError(
        f"Temp-mail Delete-er por notun email address asheni (last value: {last_val!r})."
    )


def temp_mail_wait_for_alias_confirmation(tm_page, alias_email, checked_ids, timeout=150):
    """Wait for the mail.thc.org confirmation mail of *this* alias.

    New messages always appear at the BOTTOM of the temp-mail list, so rows are
    scanned bottom-to-top (newest first). Old/unrelated confirmation mails are
    skipped by checking the alias email inside the opened mail body. Once the
    right mail is visible the inbox is no longer refreshed.
    """
    t0 = time.time()
    last_refresh = 0.0
    last_log = -999

    def is_conf_row(r):
        txt = f"{r.get('sender', '')} {r.get('subject', '')} {r.get('text', '')}".lower()
        return (
            "confirmation token" in txt
            or "mail.thc.org" in txt
            or "reads.phrack.org" in txt
            or ("confirm" in txt and "forward" in txt)
        )

    while time.time() - t0 < timeout:
        if "/view/" in (tm_page.url or ""):
            try:
                tm_page.goto(TEMP_MAIL_URL, wait_until="domcontentloaded", timeout=60000)
            except Exception as e:
                log(f"[temp-mail] inbox goto warning: {e}")
            time.sleep(1.0)

        rows = temp_mail_rows(tm_page)
        # Newest is at the BOTTOM -> reversed(rows) checks bottom first.
        candidates = [
            r
            for r in reversed(rows)
            if r.get("id") and r.get("id") not in checked_ids and is_conf_row(r)
        ]
        if candidates:
            row = candidates[0]
            checked_ids.add(row["id"])
            log(
                f"[temp-mail] confirmation mail candidate (newest bottom mail first): "
                f"sender={row.get('sender')!r} | subject={row.get('subject')!r}"
            )
            try:
                conf_body = temp_mail_open_and_read(tm_page, row["id"])
            except Exception as e:
                log(f"[alias] confirmation mail open error: {e}; next mail khujchi...")
                continue
            flat_body = re.sub(r"\s+", " ", conf_body)
            log(f"[alias] confirmation mail body load holo ({len(flat_body)} chars)")

            if alias_email.lower() not in flat_body.lower():
                log(
                    f"[temp-mail] ei confirmation mail {alias_email} er na "
                    "(purano/onno alias-er mail); skip kore next mail khujchi..."
                )
                continue

            log(f"[verify] confirmation mail belongs to {alias_email}: OK")
            m = re.search(r"CONFIRMATION\s+TOKEN\s+(\d{6})", flat_body, re.I)
            if not m:
                m = re.search(r"token=(\d{6})", flat_body, re.I)
            if not m:
                m = re.search(r"(?<!\d)(\d{6})(?!\d)", flat_body)
            if m:
                code = m.group(1)
                log(f"[verify] alias confirmation code: OK -> {code}")
                return code, flat_body
            log("[temp-mail] confirmation mail-e 6-digit code pawa jayni; next mail khujchi...")
            continue

        elapsed = int(time.time() - t0)
        if elapsed - last_log >= 12:
            remaining = max(0, int(timeout - elapsed))
            unseen = len([r for r in rows if r.get("id") not in checked_ids])
            log(
                f"[temp-mail] alias confirmation mail-er jonno wait korchi... "
                f"({elapsed}s, rows={len(rows)}, unseen={unseen}, {remaining}s baki)"
            )
            last_log = elapsed

        now = time.time()
        if now - last_refresh > 8.0:
            clicked = temp_mail_refresh(tm_page)
            last_refresh = now
            if clicked:
                time.sleep(2.5)
                continue
            if elapsed > 20:
                try:
                    tm_page.goto(TEMP_MAIL_URL, wait_until="domcontentloaded", timeout=60000)
                except Exception:
                    pass
        time.sleep(2)
    return None, ""


def temp_mail_wait_for_mail(tm_page, baseline_ids, matcher, timeout=180, label="mail", refresh_every=8.0):
    """Poll temp-mail inbox for a NEW mail (id not in baseline_ids) matching matcher."""
    tm_page.bring_to_front()
    if "/view/" in (tm_page.url or ""):
        try:
            tm_page.goto(TEMP_MAIL_URL, wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            log(f"[temp-mail] inbox goto warning: {e}")
    t0 = time.time()
    last_refresh = 0.0
    last_log = -999
    while time.time() - t0 < timeout:
        rows = temp_mail_rows(tm_page)
        matches = [r for r in rows if r.get("id") not in baseline_ids and matcher(r)]
        if matches:
            # temp-mail always puts new messages at the BOTTOM of the list,
            # so the bottom-most match is the newest one.
            row = matches[-1]
            log(
                f"[temp-mail] new mail found ({label}): sender={row.get('sender')!r} | "
                f"subject={row.get('subject')!r}"
            )
            return row

        elapsed = int(time.time() - t0)
        if elapsed - last_log >= 12:
            log(f"[temp-mail] {label} mail-er jonno wait korchi... ({elapsed}s, rows={len(rows)})")
            last_log = elapsed

        now = time.time()
        if now - last_refresh > refresh_every:
            clicked = temp_mail_refresh(tm_page)
            last_refresh = now
            if clicked:
                time.sleep(2.5)
                continue
            # Address may still be Loading; reload inbox occasionally as fallback
            if elapsed > 20:
                try:
                    tm_page.goto(TEMP_MAIL_URL, wait_until="domcontentloaded", timeout=60000)
                except Exception:
                    pass
        time.sleep(2)
    return None


def temp_mail_go_inbox(tm_page, timeout=60):
    """Make sure temp-mail tab is on the inbox list with its address/rows loaded."""
    return temp_mail_wait_inbox_ready(tm_page, timeout=timeout)


def temp_mail_open_and_read(tm_page, mail_id, timeout=30):
    """Open a temp-mail row (data-mail-id) and return the visible mail body text."""
    tm_page.bring_to_front()
    try:
        link = tm_page.locator(f'a.title-subject.viewLink[data-mail-id="{mail_id}"]').first
        if not link.count():
            link = tm_page.locator(f'a.viewLink[data-mail-id="{mail_id}"]').first
        link.click(timeout=8000)
    except Exception as e:
        log(f"[temp-mail] mail link click warning: {e}; direct view URL try korchi...")
        try:
            tm_page.goto(
                f"https://temp-mail.org/en/view/{mail_id}",
                wait_until="domcontentloaded",
                timeout=60000,
            )
        except Exception as e2:
            raise RuntimeError(f"Temp-mail mail open kora jayni: {e2}")

    t0 = time.time()
    last_txt = ""
    while time.time() - t0 < timeout:
        time.sleep(0.5)
        try:
            if "/view/" not in (tm_page.url or ""):
                continue
            # The view page shell (header/footer) loads first; the actual mail
            # body is rendered inside .inbox-data-content-intro. Wait for that
            # content instead of returning the page shell too early.
            intro = tm_page.locator(".inbox-data-content-intro").first
            if intro.count() and intro.is_visible():
                intro_txt = (intro.inner_text(timeout=2000) or "").strip()
                if len(intro_txt) > 20:
                    content = tm_page.locator(".inbox-data-content").first
                    if content.count():
                        full = (content.inner_text(timeout=3000) or "").strip()
                    else:
                        full = safe_body_text(tm_page, 5000)
                    log(f"[temp-mail] mail body content loaded ({len(full)} chars)")
                    return full
            # Fallback for a different layout: content container itself became long
            content = tm_page.locator(".inbox-data-content").first
            if content.count() and content.is_visible():
                last_txt = (content.inner_text(timeout=1500) or "").strip()
                if len(last_txt) > 200:
                    log(f"[temp-mail] mail body content loaded via fallback ({len(last_txt)} chars)")
                    return last_txt
        except Exception:
            pass
    raise RuntimeError(
        f"Temp-mail mail body content load hoyni (last content: {last_txt[:80]!r})."
    )


def _thc_domain_button(thc_page):
    """Locate the domain selector button (showing '@something') on mail.thc.org."""
    candidates = [
        thc_page.locator('button[aria-haspopup="dialog"]').filter(has_text="@"),
        thc_page.locator('button[role="combobox"]').filter(has_text="@"),
        thc_page.locator("button").filter(
            has_text=re.compile(r"^@?[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
        ),
    ]
    for loc in candidates:
        try:
            for i in range(loc.count()):
                el = loc.nth(i)
                try:
                    if el.is_visible():
                        return el
                except Exception:
                    continue
        except Exception:
            continue
    return None


def thc_toast_text(thc_page):
    """Read visible toast/alert messages on mail.thc.org (e.g., rate limit errors)."""
    try:
        return (
            thc_page.evaluate(
                """() => Array.from(document.querySelectorAll(
                        '[role="alert"], [role="status"], [data-sonner-toast], .toast, [aria-live]'
                    ))
                    .map(e => (e.innerText || '').trim())
                    .filter(Boolean)
                    .join(' | ')"""
            )
            or ""
        )
    except Exception:
        return ""


def thc_select_domain(thc_page, domain=ALIAS_DOMAIN):
    """Select the exact alias domain (always revil.org) and verify the button text."""
    thc_page.bring_to_front()
    for attempt in range(1, 4):
        try:
            btn = _thc_domain_button(thc_page)
            if btn is None:
                raise RuntimeError("domain selector button pawa jayni")
            btn.click(timeout=5000)
            time.sleep(0.6)
            opt = thc_page.locator(f'[role="option"][data-value="{domain}"]')
            if not opt.count():
                opt = thc_page.get_by_role(
                    "option", name=re.compile(rf"^{re.escape(domain)}$", re.I)
                )
            target = None
            for i in range(opt.count()):
                if opt.nth(i).is_visible():
                    target = opt.nth(i)
                    break
            if target is None:
                raise RuntimeError(f"domain option '{domain}' visible na")
            target.click(timeout=5000)
            time.sleep(0.7)
            btn = _thc_domain_button(thc_page)
            text = (btn.inner_text() or "").strip() if btn is not None else ""
            if text == f"@{domain}":
                log(f"[verify] alias domain: OK -> @{domain}")
                return True
            log(f"[verify] alias domain attempt {attempt}: got {text!r}, expected '@{domain}'")
        except Exception as e:
            log(f"[alias] domain select attempt {attempt} warning: {e}")
            try:
                thc_page.keyboard.press("Escape")
            except Exception:
                pass
        time.sleep(0.6)
    raise RuntimeError(f"Alias domain '@{domain}' select/verify kora jayni.")


def create_forwarding_alias(thc_page, tm_page):
    """Create a forwarding alias <handle>@revil.org -> temp-mail address.

    1. Read the temp-mail address from temp-mail.org
    2. On mail.thc.org/console: fill Handle with
       USERNAME_ADJECTIVES + USERNAME_NOUNS + random number (generate_username),
       always select domain revil.org, fill Destination with the temp-mail address
    3. Click Create Alias, read the 6-digit confirmation token from the
       temp-mail inbox, enter it in the console and confirm.
    Returns dict: email/alias = handle@revil.org, handle, domain, temp_email.
    """
    thc_page.bring_to_front()
    log("[alias] mail.thc.org/console open korchi...")
    try:
        thc_page.goto(THC_CONSOLE_URL, wait_until="domcontentloaded", timeout=60000)
    except Exception as e:
        log(f"[alias] console goto warning: {e}")
    try:
        thc_page.locator("#name").first.wait_for(state="visible", timeout=20000)
    except Exception:
        raise RuntimeError("mail.thc.org console form load hoyni.")

    temp_email = temp_mail_go_inbox(tm_page, timeout=60)
    baseline_ids = temp_mail_inbox_ids(tm_page)
    log(f"[temp-mail] inbox baseline ready (existing mails: {len(baseline_ids)})")
    thc_select_domain(thc_page, ALIAS_DOMAIN)

    last_err = ""
    checked_mail_ids = set()
    for alias_attempt in range(1, 6):
        handle = generate_username()  # USERNAME_ADJECTIVES + USERNAME_NOUNS + random number
        signup_email = f"{handle}@{ALIAS_DOMAIN}"
        log(f"[alias] try {alias_attempt}: {signup_email} -> {temp_email}")

        thc_page.bring_to_front()
        try:
            name_in = thc_page.locator("#name").first
            to_in = thc_page.locator("#to").first
            verify_input_value(thc_page, name_in, handle, "alias handle", delay=25, attempts=3)
            verify_input_value(
                thc_page, to_in, temp_email, "alias destination email", delay=10, attempts=3
            )
            # Always confirm domain is still revil.org before submit
            btn = _thc_domain_button(thc_page)
            dom_text = (btn.inner_text() or "").strip() if btn is not None else ""
            if dom_text != f"@{ALIAS_DOMAIN}":
                thc_select_domain(thc_page, ALIAS_DOMAIN)
            if not (
                verify_field_equals(thc_page, name_in, handle, "alias handle re-check")
                and verify_field_equals(
                    thc_page, to_in, temp_email, "alias destination re-check"
                )
            ):
                raise RuntimeError("alias form re-check failed")
            log(
                f"[verify] alias form before submit: OK -> {handle}@ {ALIAS_DOMAIN} "
                f"-> {temp_email}"
            )
            create_btn = thc_page.get_by_role("button", name="Create Alias", exact=True)
            if not create_btn.count() or not create_btn.first.is_enabled():
                raise RuntimeError("'Create Alias' button ready na")
            human_pause(0.4, 0.9)
            create_btn.first.click(timeout=8000)
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"
            log(f"[alias] attempt {alias_attempt} submit error: {last_err}; abar try korbo...")
            time.sleep(1.5)
            try:
                thc_page.goto(THC_CONSOLE_URL, wait_until="domcontentloaded", timeout=60000)
                thc_page.locator("#name").first.wait_for(state="visible", timeout=15000)
                thc_select_domain(thc_page, ALIAS_DOMAIN)
            except Exception:
                pass
            continue

        log("[alias] Create Alias clicked; confirmation code form-er jonno wait korchi...")
        confirm_ready = False
        rate_limited_msg = ""
        t0 = time.time()
        while time.time() - t0 < 25:
            time.sleep(1)
            try:
                form = thc_page.locator("#confirm-otp-form")
                if form.count() and form.first.is_visible():
                    confirm_ready = True
                    break
                toast = thc_toast_text(thc_page)
                if toast and any(
                    k in toast.lower()
                    for k in ("rate limit", "too_many_forwarding", "too many", "429")
                ):
                    rate_limited_msg = re.sub(r"\s+", " ", toast)[:200]
                    break
            except Exception:
                continue
        if rate_limited_msg:
            log(
                f"[alias] mail.thc.org rate limited: {rate_limited_msg}; temp-mail-er "
                "bortoman email delete kore notun email niye abar try korbo..."
            )
            try:
                temp_email = temp_mail_delete_and_wait_new(tm_page, temp_email)
                temp_mail_go_inbox(tm_page, timeout=45)
                baseline_ids = temp_mail_inbox_ids(tm_page)
                log(
                    f"[temp-mail] notun destination email ready: {temp_email} "
                    f"(inbox baseline: {len(baseline_ids)})"
                )
            except Exception as e:
                raise RuntimeError(
                    f"mail.thc.org rate limited ({rate_limited_msg}) ebong temp-mail "
                    f"delete kore notun email ana jayni: {e}"
                )
            last_err = f"rate limited: {rate_limited_msg}"
            try:
                thc_page.keyboard.press("Escape")
            except Exception:
                pass
            time.sleep(1)
            try:
                thc_page.goto(THC_CONSOLE_URL, wait_until="domcontentloaded", timeout=60000)
                thc_page.locator("#name").first.wait_for(state="visible", timeout=15000)
                thc_select_domain(thc_page, ALIAS_DOMAIN)
            except Exception:
                pass
            continue
        if not confirm_ready:
            last_err = "confirmation code form asheni (handle taken/error hote pare)"
            try:
                excerpt = re.sub(r"\s+", " ", safe_body_text(thc_page, 1500))[:300]
            except Exception:
                excerpt = ""
            log(
                f"[alias] attempt {alias_attempt} failed: {last_err}; "
                f"page excerpt: {excerpt!r}; notun handle diye abar chesta..."
            )
            try:
                thc_page.keyboard.press("Escape")
            except Exception:
                pass
            time.sleep(1)
            try:
                thc_page.goto(THC_CONSOLE_URL, wait_until="domcontentloaded", timeout=60000)
                thc_page.locator("#name").first.wait_for(state="visible", timeout=15000)
                thc_select_domain(thc_page, ALIAS_DOMAIN)
            except Exception:
                pass
            continue

        log("[alias] confirmation form ready; temp-mail inbox-e confirmation code khujchi...")
        code, flat_body = temp_mail_wait_for_alias_confirmation(
            tm_page, signup_email, checked_mail_ids, timeout=150
        )
        if code:
            if temp_email.lower() in flat_body.lower():
                log(f"[verify] confirmation mail destination ({temp_email}): OK")

        if not code:
            last_err = "confirmation email/code temp-mail-e pawa jayni"
            log(f"[alias] attempt {alias_attempt} failed: {last_err}; notun handle diye abar chesta...")
            thc_page.bring_to_front()
            try:
                thc_page.keyboard.press("Escape")
            except Exception:
                pass
            time.sleep(1)
            try:
                thc_page.goto(THC_CONSOLE_URL, wait_until="domcontentloaded", timeout=60000)
                thc_page.locator("#name").first.wait_for(state="visible", timeout=15000)
                thc_select_domain(thc_page, ALIAS_DOMAIN)
            except Exception:
                pass
            continue

        # Enter the code on mail.thc.org and confirm
        thc_page.bring_to_front()
        form = thc_page.locator("#confirm-otp-form")
        if not form.count() or not form.first.is_visible():
            last_err = "confirm code form visible na"
            log(f"[alias] {last_err}; abar chesta...")
            continue
        otp_input = form.first.locator("input").first
        typed_ok = False
        for attempt in range(1, 4):
            try:
                otp_input.click(timeout=5000)
                time.sleep(0.2)
                thc_page.keyboard.press("Control+A")
                thc_page.keyboard.press("Backspace")
                thc_page.keyboard.type(code, delay=120)
                time.sleep(0.4)
                got = "".join(ch for ch in (otp_input.input_value(timeout=2000) or "") if ch.isdigit())
                if got == code:
                    log(f"[verify] alias code field: OK -> {code}")
                    typed_ok = True
                    break
                log(f"[verify] alias code field mismatch: got {got!r}; abar type korchi...")
            except Exception as e:
                log(f"[alias] code typing attempt {attempt} error: {e}")
            time.sleep(0.5)
        if not typed_ok:
            last_err = "confirmation code field-e code boshano jayni"
            continue

        confirm_btn = thc_page.get_by_role("button", name="Confirm code", exact=True)
        if not confirm_btn.count():
            confirm_btn = thc_page.locator('button[form="confirm-otp-form"]')
        if not confirm_btn.count() or not confirm_btn.first.is_enabled():
            last_err = "'Confirm code' button ready na"
            log(f"[alias] {last_err}; abar chesta...")
            continue
        human_pause(0.4, 0.9)
        confirm_btn.first.click(timeout=8000)
        log("[alias] Confirm code clicked; alias creation verify korchi...")

        t0 = time.time()
        success = False
        err_seen = ""
        while time.time() - t0 < 30:
            time.sleep(1)
            body_now = safe_body_text(thc_page, 2500)
            low = body_now.lower()
            if "alias created successfully" in low and signup_email.lower() in low:
                success = True
                break
            toast = thc_toast_text(thc_page).lower()
            low_all = low + " " + toast
            for k in (
                "invalid code",
                "incorrect code",
                "code expired",
                "verification failed",
                "confirmation code is invalid",
                "invalid token",
                "rate limit",
                "too_many_forwarding",
            ):
                if k in low_all:
                    err_seen = k
                    break
            if err_seen:
                break
        if success:
            log(
                f"[verify] forwarding alias created: {signup_email} -> {temp_email} -> OK"
            )
            return {
                "email": signup_email,
                "alias": signup_email,
                "handle": handle,
                "domain": ALIAS_DOMAIN,
                "temp_email": temp_email,
            }

        last_err = err_seen or "alias created confirmation pawa jayni"
        log(f"[alias] attempt {alias_attempt} confirm failed: {last_err}; abar try korchi...")
        if any(k in last_err.lower() for k in ("rate limit", "too_many_forwarding")):
            log(
                "[alias] rate limit confirm-er somoy dekhacche; temp-mail-er email delete "
                "kore notun email niye abar try korbo..."
            )
            try:
                temp_email = temp_mail_delete_and_wait_new(tm_page, temp_email)
                temp_mail_go_inbox(tm_page, timeout=45)
                baseline_ids = temp_mail_inbox_ids(tm_page)
                log(
                    f"[temp-mail] notun destination email ready: {temp_email} "
                    f"(inbox baseline: {len(baseline_ids)})"
                )
            except Exception as e:
                raise RuntimeError(
                    f"Alias confirm rate limited ({last_err}) ebong temp-mail delete kore "
                    f"notun email ana jayni: {e}"
                )
        try:
            thc_page.keyboard.press("Escape")
        except Exception:
            pass
        time.sleep(1)
        try:
            thc_page.goto(THC_CONSOLE_URL, wait_until="domcontentloaded", timeout=60000)
            thc_page.locator("#name").first.wait_for(state="visible", timeout=15000)
            thc_select_domain(thc_page, ALIAS_DOMAIN)
        except Exception:
            pass

    raise RuntimeError(f"Forwarding alias create kora jayni (5 attempt). Last error: {last_err}")


# ---------------------------------------------------------------------------
# GitHub challenge detection / handling
# ---------------------------------------------------------------------------
def form_ready(page):
    try:
        loc = page.locator(EMAIL_SELECTOR)
        return loc.count() > 0 and loc.first.is_visible()
    except Exception:
        return False


def detect_restricted(page):
    """GitHub 'Access is temporarily restricted' / rate-limit block page kina check kore.
    Eta DataDome drag verification na — ei page-e slider thake na, tai drag retry
    kora mane bekar loop. Block page-ta majhe majhe main document-e na thake,
    DataDome-er captcha-delivery iframe-er bhitore thake (main body khali) —
    tai main page + sob frame-er text-i check kori."""
    # NOTE: shudhu block-page-er heading-type phrase gulo — "detected unusual
    # activity" / "rapid taps or clicks" / "automated (bot) activity" ityadi
    # text DataDome-er normal "Verification Required / Slide right to secure
    # your access" drag challenge page-eo thake. Oigulo marker hisebe dile
    # drag challenge-ke vul kore 'restricted' dhore drag na kore abort kore dey.
    markers = (
        "access is temporarily restricted",
        "temporarily restricted",
        "secondary rate limit",
        "too many requests",
        "please wait a few minutes before you try again",
        "you have exceeded a secondary rate limit",
    )
    texts = []
    try:
        texts.append((safe_title(page) or "") + " " + (safe_body_text(page, 2500) or ""))
    except Exception:
        pass
    try:
        for fr in list(page.frames):
            try:
                t = fr.locator("body").inner_text(timeout=700) or ""
            except Exception:
                t = ""
            if t.strip():
                texts.append(t[:2500])
    except Exception:
        pass
    blob = " ".join(texts).lower()
    return any(m in blob for m in markers)


def detect_challenge(page):
    """Return 'datadome', 'arkose', 'restricted', or None.

    Note: the normal GitHub signup page always contains a hidden helper frame
    at octocaptcha.com/datadome?... (DataDome fingerprinting). That frame has no
    visible slider/container, so it must NOT be treated as a live challenge.
    """
    # 0) 'Access is temporarily restricted' block page — drag/slider nei
    try:
        if detect_restricted(page):
            return "restricted"
    except Exception:
        pass
    try:
        frames = list(page.frames)
    except Exception:
        return None

    # 1) A real DataDome challenge document / Arkose game frame
    for fr in frames:
        try:
            u = (fr.url or "").lower()
        except Exception:
            continue
        if "captcha-delivery.com" in u:
            # geo.captcha-delivery.com/captcha/... = real DataDome challenge.
            # Only count it while the challenge frame is actually visible, so a
            # leftover hidden iframe doesn't block the post-solve form refill.
            try:
                if fr.frame_element().is_visible():
                    return "datadome"
            except Exception:
                pass
            continue
        if (
            "arkoselabs.com" in u
            or "funcaptcha.com" in u
            or "arkose" in u
        ):
            return "arkose"

    # 2) Visible DataDome slider / challenge containers in any frame
    for fr in frames:
        try:
            if fr.locator(
                ".slider:visible, .sliderTarget:visible, #captcha__frame:visible, "
                "#ddv1-captcha-container:visible, [data-dd-captcha-container]:visible, "
                "[data-dd-ddv1-captcha-container]:visible, [role=\"slider\"]:visible, "
                ".sliderHandle:visible, .slider-handle:visible"
            ).count() > 0:
                return "datadome"
        except Exception:
            pass

    # 3) Visible challenge text in any frame
    for fr in frames:
        try:
            t = (fr.locator("body").inner_text(timeout=600) or "").lower()
        except Exception:
            continue
        if not t.strip():
            continue
        if (
            "slide right to secure" in t
            or "slide to secure your access" in t
            or "slide to protect your access" in t
            or "slide the slider" in t
            or "drag the slider" in t
            or "hold and drag" in t
            or "drag to verify" in t
            or "slide to verify" in t
            or "drag right" in t
            or "slide right" in t
        ):
            return "datadome"
        if (
            "visual puzzle" in t
            or "audio puzzle" in t
            or "verify your account" in t
            or "verify you're human" in t
            or "verify you are human" in t
            or "arkose labs" in t
        ):
            return "arkose"
    return None


def _find_drag_slider(page):
    """Drag-side verification-er button (arrow handle, button.png-er moto) +
    target locate kore. Returns (frame, slider_locator, target_locator) or None."""
    frames = list(page.frames)

    def _rank(fr):
        try:
            u = (fr.url or "").lower()
        except Exception:
            u = ""
        if any(k in u for k in ("captcha-delivery", "datadome", "ddv1", "arkose", "funcaptcha")):
            return 0
        return 1

    frames.sort(key=_rank)

    handle_selectors = (
        ".slider",
        '[role="slider"]',
        ".sliderHandle",
        ".slider-handle",
        '[class*="slider" i] button',
        'button[class*="slider" i]',
        'button[class*="arrow" i]',
        '[class*="slider" i] [role="button"]',
        '[class*="handle" i]',
    )
    target_selectors = (
        ".sliderTarget",
        '[class*="sliderTarget" i]',
        '[class*="target" i]',
    )

    for fr in frames:
        for h_sel in handle_selectors:
            try:
                loc = fr.locator(h_sel)
                for i in range(min(loc.count(), 5)):
                    el = loc.nth(i)
                    try:
                        if not el.is_visible():
                            continue
                    except Exception:
                        continue
                    target = None
                    for t_sel in target_selectors:
                        try:
                            tl = fr.locator(t_sel).first
                            if tl.count() and tl.is_visible():
                                target = tl
                                break
                        except Exception:
                            continue
                    return fr, el, target
            except Exception:
                continue

    # Fallback: captcha frame-er visible arrow button / img (button.png-er moto)
    for fr in frames:
        try:
            loc = fr.locator('button:visible, [role="button"]:visible, img:visible')
            for i in range(min(loc.count(), 10)):
                el = loc.nth(i)
                try:
                    bb = el.bounding_box(timeout=1200)
                except Exception:
                    bb = None
                if not bb:
                    continue
                w, h = bb["width"], bb["height"]
                if 25 <= w <= 150 and 20 <= h <= 110:
                    target = None
                    try:
                        tl = fr.locator('.sliderTarget, [class*="target" i]').first
                        if tl.count() and tl.is_visible():
                            target = tl
                    except Exception:
                        pass
                    return fr, el, target
        except Exception:
            continue
    return None


_DRAG_PATTERN_HISTORY = []
_DRAG_PROFILES = (
    "smooth_arc",
    "wave",
    "tempopause",
    "fast_start",
    "slow_start",
    "double_sway",
    "jittery",
    "short_flick",
    "curved_pull",
)


def _make_human_drag_plan(attempt=1):
    """Protiti drag-er jonno alada human pattern plan banay. Recent history-r
    sathe same/almost-same pattern na newar jonno signature check kore, jate
    duibar ekrokom drag na hoy."""
    plan = {}
    sig = None
    for _ in range(16):
        profile = random.choice(_DRAG_PROFILES)
        plan = {
            "profile": profile,
            "start_frac_x": random.uniform(0.32, 0.68),
            "start_frac_y": random.uniform(0.32, 0.68),
            "approach_dist": random.uniform(70.0, 250.0),
            "approach_angle": random.uniform(-1.15, 1.15),
            "hover_pause": random.uniform(0.08, 0.42),
            "settle_pause": random.uniform(0.07, 0.28),
            "hold": random.uniform(0.07, 0.30),
            "ease_pow": random.uniform(0.78, 1.38),
            "x_jitter": random.uniform(0.35, 1.25),
            "y_jitter": random.uniform(0.25, 1.15),
            "direction": random.choice([-1.0, 1.0]),
            "wave_amp": random.uniform(3.5, 13.0),
            "wave_cycles": random.uniform(0.75, 2.5),
            "wave_phase": random.uniform(0.0, 2.2),
            "drift_y": random.uniform(-6.0, 6.0),
            "overshoot": random.uniform(1.0, 11.0),
            "target_extra": random.uniform(10.0, 34.0)
            + max(0, attempt - 1) * random.uniform(8.0, 20.0),
            "fallback_dist": random.uniform(270.0, 420.0)
            + max(0, attempt - 1) * random.uniform(30.0, 60.0),
            "push_extra": random.uniform(4.0, 16.0)
            + max(0, attempt - 1) * random.uniform(6.0, 14.0),
            "push_steps": random.randint(4, 9),
            "mid_pause_prob": random.uniform(0.01, 0.08),
            "mid_pause_done": False,
            "initial_back": random.uniform(0.0, 2.8) if random.random() < 0.35 else 0.0,
            "release_pause": random.uniform(0.08, 0.32),
            "event_delay_lo": random.uniform(0.004, 0.010),
            "event_delay_hi": random.uniform(0.011, 0.026),
        }
        # Profile-specific natural variations
        if profile == "short_flick":
            plan["duration"] = random.uniform(0.55, 0.95)
            plan["wave_amp"] = random.uniform(2.5, 7.0)
        elif profile == "slow_start":
            plan["duration"] = random.uniform(1.25, 2.10)
            plan["ease_pow"] = random.uniform(1.15, 1.55)
        elif profile == "fast_start":
            plan["duration"] = random.uniform(0.70, 1.25)
            plan["ease_pow"] = random.uniform(0.65, 0.95)
        else:
            plan["duration"] = random.uniform(0.80, 1.75)
        if profile == "double_sway":
            plan["wave_cycles"] = random.uniform(1.8, 3.0)
            plan["wave_amp"] = random.uniform(6.0, 14.0)
        elif profile == "smooth_arc":
            plan["wave_cycles"] = random.uniform(0.55, 1.0)
            plan["wave_amp"] = random.uniform(4.0, 11.0)
        elif profile == "jittery":
            plan["x_jitter"] = random.uniform(0.8, 1.7)
            plan["y_jitter"] = random.uniform(0.7, 1.5)
            plan["event_delay_lo"] = random.uniform(0.006, 0.014)
        elif profile == "tempopause":
            plan["mid_pause_prob"] = random.uniform(0.12, 0.24)
        elif profile == "curved_pull":
            plan["drift_y"] = random.choice([-1.0, 1.0]) * random.uniform(3.0, 9.0)
            plan["wave_cycles"] = random.uniform(0.8, 1.5)
        plan["duration"] += max(0, attempt - 1) * random.uniform(0.08, 0.22)

        sig = (
            profile,
            round(plan["duration"], 1),
            round(plan["wave_cycles"], 1),
            round(plan["wave_amp"] / 3.0),
            round(plan["start_frac_x"], 1),
            round(plan["start_frac_y"], 1),
            plan["direction"],
            round(plan["drift_y"]),
            round(plan["overshoot"] / 2.0),
            round(plan["hold"], 2),
        )
        if sig not in _DRAG_PATTERN_HISTORY[-10:]:
            _DRAG_PATTERN_HISTORY.append(sig)
            if len(_DRAG_PATTERN_HISTORY) > 25:
                del _DRAG_PATTERN_HISTORY[:-25]
            plan["signature"] = sig
            return plan

    # Fallback: history-r sathe milleo ektu alada kore nei
    _DRAG_PATTERN_HISTORY.append(sig)
    plan["signature"] = sig
    return plan


def _human_slide_drag(page, sb, tb, attempt=1):
    """button.png-er moto arrow button handle-er center/ek-tu ase-pashe cursor
    niye hold kore dan dike drag kore. Protiti drag-e human pattern alada hoy
    (profile, speed, wave, hold, distance sob random + recent history-r sathe
    same pattern avoid kore). Drag-er somoy mouse sorol rekha-e na giye
    human-er moto upore-niche move kore."""
    plan = _make_human_drag_plan(attempt=attempt)
    log(
        f"[datadome] drag pattern: {plan['profile']} | dur={plan['duration']:.2f}s | "
        f"wave={plan['wave_amp']:.1f}px x {plan['wave_cycles']:.1f} | "
        f"hold={plan['hold']:.2f}s"
    )

    # handle-er center ba tar ektu ase-pashe start point (protibar alada)
    sx = sb["x"] + sb["width"] * plan["start_frac_x"]
    sy = sb["y"] + sb["height"] * plan["start_frac_y"]
    if tb is not None:
        base_x = tb["x"] + tb["width"]
        ex = base_x + plan["target_extra"]
        ey = tb["y"] + tb["height"] * random.uniform(0.42, 0.58)
    else:
        ex = sx + plan["fallback_dist"]
        ey = sy

    # 1) Cursor ke button-er center/ase-pashe niye jai, hover pause
    ang = plan["approach_angle"]
    dist = plan["approach_dist"]
    start_x = sx - math.cos(ang) * dist
    start_y = sy + math.sin(ang) * dist
    page.mouse.move(start_x, start_y)
    time.sleep(plan["hover_pause"])
    page.mouse.move(
        sx + random.uniform(-2.0, 2.0),
        sy + random.uniform(-2.0, 2.0),
        steps=random.randint(12, 26),
    )
    time.sleep(plan["settle_pause"])
    page.mouse.move(
        sx + random.uniform(-1.5, 1.5),
        sy + random.uniform(-1.5, 1.5),
        steps=random.randint(3, 8),
    )
    time.sleep(random.uniform(0.06, 0.22))

    # 2) Hold (mouse down) + choto pause
    page.mouse.down()
    time.sleep(plan["hold"])

    # Optionally ektu pechone choto pull (human er moto)
    if plan["initial_back"] > 0:
        for i in range(1, 4):
            page.mouse.move(
                sx - plan["initial_back"] * i / 3.0,
                sy + random.uniform(-1.0, 1.0),
            )
            time.sleep(random.uniform(0.012, 0.03))
        time.sleep(random.uniform(0.02, 0.07))

    # 3) Right drag: sorol horizontal line na — profile onujayi upore-niche wave
    overshoot = plan["overshoot"]
    end_x = ex + overshoot
    end_y = ey + random.uniform(-2.5, 2.5)
    direction = plan["direction"]
    wave_amp = plan["wave_amp"]
    wave_cycles = plan["wave_cycles"]
    wave_phase = plan["wave_phase"]
    drift_y = plan["drift_y"]
    ease_pow = plan["ease_pow"]
    t_start = time.time()
    last_x, last_y = sx, sy
    while True:
        elapsed = time.time() - t_start
        prog = min(1.0, elapsed / plan["duration"])
        base_ease = prog * prog * prog * (prog * (prog * 6 - 15) + 10)
        eased = base_ease ** ease_pow if base_ease > 0 else 0.0
        x = sx + (end_x - sx) * eased + random.uniform(-plan["x_jitter"], plan["x_jitter"])
        wave_env = math.sin(prog * math.pi)
        wave = (
            math.sin(prog * math.pi * 2.0 * wave_cycles + wave_phase)
            * wave_amp
            * (0.35 + 0.65 * wave_env)
        )
        y = (
            sy
            + (end_y - sy) * eased
            + direction * wave
            + drift_y * prog
            + random.uniform(-plan["y_jitter"], plan["y_jitter"])
        )
        y = max(sb["y"] - 20.0, min(sb["y"] + sb["height"] + 20.0, y))
        page.mouse.move(x, y)
        last_x, last_y = x, y
        if prog >= 1.0:
            break
        if (
            not plan["mid_pause_done"]
            and 0.22 <= prog <= 0.82
            and random.random() < plan["mid_pause_prob"]
        ):
            plan["mid_pause_done"] = True
            time.sleep(random.uniform(0.04, 0.12))
        else:
            time.sleep(random.uniform(plan["event_delay_lo"], plan["event_delay_hi"]))
    time.sleep(plan["release_pause"])

    # 4) Seshe ektu dan dike push (up-down shake soho) + release
    push_extra = plan["push_extra"]
    steps_push = plan["push_steps"]
    for i in range(1, steps_push + 1):
        page.mouse.move(
            last_x + push_extra * i / steps_push,
            last_y + direction * random.uniform(1.0, 4.5) * (1 if i % 2 else -1),
        )
        time.sleep(random.uniform(0.010, 0.028))
    time.sleep(random.uniform(0.08, 0.22))

    # 5) Release
    page.mouse.up()


def drag_datadome(page, attempts=DATADOME_MAX_ATTEMPTS):
    """DataDome 'slide right' (drag-side) challenge ke human-er moto slow drag
    diye bar bar chesta kore (attempt barle aro dan dike drag kore)."""
    # Window choto/non-fullscreen thakle slider offscreen hoye fail kore; tai
    # age Opera window maximize kore slider-ke viewport-er majhe ani.
    try:
        n_max = maximize_opera_windows()
        if n_max:
            log(f"[datadome] Opera window maximize kora holo ({n_max} window) — fullscreen-er moto.")
            time.sleep(0.7)
    except Exception:
        pass
    if _find_drag_slider(page) is None:
        # Slider nei — page-ta 'Access is temporarily restricted' block page
        # hole seta alada kore report kori (bekar drag retry na hoy).
        return "restricted" if detect_restricted(page) else "no_slider"

    for attempt in range(1, attempts + 1):
        found = _find_drag_slider(page)
        if found is None:
            if detect_restricted(page):
                return "restricted"
            return "passed" if detect_challenge(page) != "datadome" else "no_slider"
        _fr, slider, target = found
        try:
            # Iframe + slider-ke viewport-er majhe scroll kore ani (jate choto
            # window-e o mouse coordinates thik jayga-e pore)
            try:
                _fr.frame_element().scroll_into_view_if_needed(timeout=2000)
            except Exception:
                pass
            try:
                slider.scroll_into_view_if_needed(timeout=2000)
            except Exception:
                pass
            try:
                slider.evaluate(
                    "el => el.scrollIntoView({block: 'center', inline: 'center'})"
                )
            except Exception:
                pass
            time.sleep(random.uniform(0.8, 1.6))
            sb = slider.bounding_box(timeout=3000)
            if not sb:
                continue
            tb = target.bounding_box(timeout=3000) if target is not None else None
            if target is not None and not tb:
                continue
            log(
                f"[datadome] human-like drag attempt {attempt}/{attempts}: "
                "button-er center/ashe-pashe cursor -> hold -> right drag (up-down wave) -> release..."
            )
            _human_slide_drag(page, sb, tb, attempt=attempt)
        except Exception as e:
            log(f"[datadome] slider drag error (attempt {attempt}): {e}")
            try:
                page.mouse.up()
            except Exception:
                pass
            continue

        time.sleep(random.uniform(1.8, 3.0))
        kind_now = detect_challenge(page)
        if kind_now == "restricted" or detect_restricted(page):
            log("[datadome] drag-er por 'Access is temporarily restricted' esheche; retry bondho.")
            return "restricted"
        if kind_now != "datadome":
            log(f"[datadome] human-like drag passed (attempt {attempt})")
            return "passed"
        # Pass hoyni — ektu dekhe abar check kori (double-check) tarpor retry
        time.sleep(random.uniform(1.2, 2.0))
        if detect_restricted(page):
            log("[datadome] abar check-e restricted page dhora porlo; retry bondho.")
            return "restricted"
        log(f"[datadome] attempt {attempt} pass hoyni; abar human-like drag chesta korchi...")
        time.sleep(random.uniform(2.5, 4.5))
    return "failed"


# ---------------------------------------------------------------------------
# GitHub signup page
# ---------------------------------------------------------------------------
def _click_signup_from_github_home(page, timeout=90):
    """github.com home page kholo, natural 'Sign up' link click koro, tarpor
    signup page-e land koro. Direct /signup URL goto kori na — direct link-e
    DataDome 'Access is temporarily restricted' trigger hoy."""
    t0 = time.time()
    attempt = 0
    while time.time() - t0 < timeout:
        attempt += 1
        log(
            "[github] GitHub home page open korchi (home theke 'Sign up' click "
            f"korbo; attempt {attempt})..."
        )
        try:
            page.goto(GITHUB_HOME_URL, wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            log(f"[github] home goto warning: {e}")
            time.sleep(2.5)
            continue

        link = None
        wait_t0 = time.time()
        restricted_home = False
        while time.time() - wait_t0 < 25:
            try:
                if detect_restricted(page):
                    restricted_home = True
                    break
            except Exception:
                pass
            selectors = (
                'a[href*="/signup"][href*="ref_loc=header+logged+out"]',
                'header a[href*="/signup"]',
                'a[href*="/signup"]',
            )
            for sel in selectors:
                loc = page.locator(sel)
                try:
                    n = loc.count()
                except Exception:
                    n = 0
                for i in range(min(n, 4)):
                    el = loc.nth(i)
                    try:
                        if el.is_visible() and el.is_enabled():
                            link = el
                            break
                    except Exception:
                        pass
                if link is not None:
                    break
            if link is not None:
                break
            time.sleep(0.8)
        if restricted_home:
            log(
                "[github] home page-e temporary restricted dekha jacche; ektu pore "
                "abar home theke chesta korchi..."
            )
            time.sleep(4.0)
            continue
        if link is None:
            try:
                loc = page.get_by_role(
                    "link", name=re.compile(r"^\s*sign\s*up\s*$", re.I)
                )
                for i in range(min(loc.count(), 4)):
                    el = loc.nth(i)
                    try:
                        if el.is_visible() and el.is_enabled():
                            link = el
                            break
                    except Exception:
                        pass
            except Exception:
                pass
        if link is None:
            log(
                "[github] home page-e visible 'Sign up' link pawa jayni; abar "
                "home page theke chesta korchi..."
            )
            time.sleep(2.0)
            continue

        # Home page-e natural pause + human-like mouse click
        time.sleep(random.uniform(1.2, 2.6))
        log("[github] home page-e 'Sign up' link pawa gese; click korchi...")
        try:
            human_mouse_click(
                page, link, reason="'Sign up' click korchi (GitHub home page theke)"
            )
        except Exception as e:
            log(f"[github] Sign up human click warning: {e}; locator click chesta...")
            try:
                link.click(timeout=6000)
            except Exception as ce:
                log(f"[github] Sign up click fail: {ce}")
                continue

        tclick = time.time()
        while time.time() - tclick < 35:
            try:
                u = page.url or ""
            except Exception:
                u = ""
            try:
                if detect_restricted(page):
                    log(
                        "[github] Sign up click-er por temporary restricted esheche; "
                        "home page theke abar chesta korbo..."
                    )
                    break
            except Exception:
                pass
            try:
                if form_ready(page):
                    log(
                        "[github] home page theke Sign up click -> signup form ready: "
                        f"{u[:110]}"
                    )
                    return True
            except Exception:
                pass
            if "github.com/signup" in u:
                log(
                    "[github] home page theke Sign up click -> signup page URL: "
                    f"{u[:110]}"
                )
                return True
            try:
                if detect_challenge(page) == "datadome":
                    log(
                        "[github] Sign up click-er por DataDome drag verification "
                        "esheche; outer handler solve korbe..."
                    )
                    return True
            except Exception:
                pass
            time.sleep(0.7)
        log(
            "[github] Sign up click-er por signup page ready hoyni; abar home theke "
            "chesta korchi..."
        )
        time.sleep(2.0)
    return False


def open_github_signup(page, timeout=180):
    if not _click_signup_from_github_home(page, timeout=min(100, timeout)):
        log("[github] GitHub home page theke signup page-e pouchano jayni.")
        return False

    t0 = time.time()
    prompted = set()
    slider_rounds = 0
    while time.time() - t0 < timeout:
        if form_ready(page):
            return True

        kind = detect_challenge(page)
        if kind == "restricted":
            log(
                "[github] GitHub 'Access is temporarily restricted' dekhacche — "
                "eta drag verification na (slider nei). Abar try na kore bondho korchi."
            )
            return False
        if kind == "datadome":
            slider_rounds += 1
            log(
                f"[github] DataDome drag verification detected; auto human-like drag "
                f"try korchi (round {slider_rounds})..."
            )
            res = drag_datadome(page)
            log(f"[github] auto drag result: {res} | ekhon abar check korchi...")
            if res == "restricted" or detect_restricted(page):
                log(
                    "[github] GitHub 'Access is temporarily restricted' esheche — "
                    "drag retry bondho korchi."
                )
                return False
            time.sleep(random.uniform(2.0, 3.5))
            continue
        if kind == "arkose":
            if "arkose" not in prompted:
                prompted.add("arkose")
                log(
                    "[github] Signup-er age ekta verification dekhacche. Opera window-e "
                    "manually solve korun. Program wait korche..."
                )
        else:
            if (time.time() - t0) > 12 and "generic" not in prompted:
                prompted.add("generic")
                log(
                    "[github] Signup form er jonno wait korchi. Opera window-e kono "
                    "verification dekhale manually solve korun..."
                )
        time.sleep(1.5)
    return form_ready(page)


def _normalize(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def _select_country_try(page, country):
    """One attempt to select Country/Region (native select or custom dialog)."""
    if not country:
        return True
    wanted = _normalize(country)

    # --- 1) Native <select> ---
    try:
        selects = page.locator("select")
        for i in range(selects.count()):
            sel = selects.nth(i)
            try:
                if not sel.is_visible():
                    continue
            except Exception:
                continue
            opts = sel.locator("option")
            target_value = None
            for j in range(opts.count()):
                try:
                    opt = opts.nth(j)
                    label = (opt.inner_text() or "").strip()
                    value = opt.get_attribute("value")
                except Exception:
                    continue
                if _normalize(label) == wanted or _normalize(value) == wanted:
                    target_value = value
                    break
            if target_value is not None:
                try:
                    sel.select_option(value=target_value, timeout=4000)
                    log(f"[country] selected via <select>: {country}")
                    time.sleep(0.5)
                    return True
                except Exception as e:
                    log(f"[country] native select_option failed: {e}")
    except Exception as e:
        log(f"[country] native select scan failed: {e}")

    # --- 2) Custom dropdown / dialog (current GitHub signup UI) ---
    try:
        opener = None
        opener_selectors = [
            "button.country-select-button:visible",
            'button[aria-haspopup="dialog"][aria-controls*="country" i]:visible',
            'button[aria-haspopup="listbox"][aria-controls*="country" i]:visible',
            'button:has-text("Country/Region"):visible',
            'button:has-text("Country"):visible',
            '[aria-label*="Country/Region" i]:visible',
            '[aria-label*="Country" i]:visible',
        ]
        for s in opener_selectors:
            try:
                loc = page.locator(s)
                if loc.count() and loc.first.is_visible():
                    opener = loc.first
                    break
            except Exception:
                continue
        if opener is None:
            try:
                cb = page.get_by_role("combobox")
                if cb.count() and cb.first.is_visible():
                    opener = cb.first
            except Exception:
                pass
        if opener is None:
            log("[country] country dropdown pawa jayni")
            return False

        opener.click(timeout=5000)
        time.sleep(0.8)

        filter_selectors = [
            "input#country-dropdown-panel-filter:visible",
            'input[name="filter"]:visible',
            'input[placeholder*="Filter" i]:visible',
            'input[aria-label*="Filter" i]:visible',
            'dialog[open] input[type="text"]:visible',
        ]
        for s in filter_selectors:
            try:
                filt = page.locator(s)
                if loc.count() and loc.first.is_visible():
                    filt.first.click(timeout=4000)
                    filt.first.fill(country[:24])
                    time.sleep(0.3)
                    if safe_input_value(filt.first) != country[:24]:
                        log("[verify] country filter box mismatch; abar type korchi...")
                        type_text(page, filt.first, country[:24], delay=20)
                        time.sleep(0.3)
                        if safe_input_value(filt.first) == country[:24]:
                            log(f"[verify] country filter box: OK -> {country[:24]}")
                    break
            except Exception:
                continue

        item = None
        try:
            dialog = page.locator("dialog[open], [role='dialog'][open]").last
            if dialog.count():
                opt = dialog.get_by_role("option", name=country, exact=True)
                if opt.count():
                    item = opt.first
        except Exception:
            pass
        if item is None:
            try:
                loc = page.locator(f'button:has-text("{country}"):visible')
                for i in range(loc.count()):
                    b = loc.nth(i)
                    if _normalize(b.inner_text()) == wanted:
                        item = b
                        break
            except Exception:
                pass
        if item is None:
            log(f"[country] option pawa jayni: {country}")
            try:
                page.keyboard.press("Escape")
            except Exception:
                pass
            return False

        item.click(timeout=5000)
        time.sleep(0.5)

        # Close the dialog if it is still open
        try:
            close_btn = page.locator(
                'dialog[open] [aria-label="Close"], dialog[open] [data-close-dialog-id]'
            )
            if close_btn.count() and close_btn.first.is_visible():
                close_btn.first.click(timeout=2000)
        except Exception:
            pass

        log(f"[country] selected via dropdown: {country}")
        time.sleep(0.5)
        return True
    except Exception as e:
        log(f"[country] dropdown select error: {e}")
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass
        return False


COUNTRY_PLACEHOLDERS = {
    "select",
    "choose",
    "country",
    "country region",
    "your country region",
    "select country",
    "select country region",
    "select your country",
    "select your country region",
    "choose country",
    "choose country region",
    "choose your country",
    "choose your country region",
    "region",
}


def _is_country_placeholder(text_norm):
    if not text_norm:
        return True
    if text_norm in COUNTRY_PLACEHOLDERS:
        return True
    if text_norm.startswith(("select ", "choose ")) and "country" in text_norm:
        return True
    return False


def _find_country_button(page):
    """Locate the Country/Region dropdown button on the signup form."""
    openers = page.locator(
        "button#country-dropdown-panel-button:visible, "
        "button.country-select-button:visible, "
        'button[aria-haspopup="dialog"][aria-controls*="country" i]:visible, '
        'button[aria-haspopup="listbox"][aria-controls*="country" i]:visible, '
        'button[aria-controls*="country" i]:visible'
    )
    try:
        for i in range(openers.count()):
            el = openers.nth(i)
            try:
                if el.is_visible():
                    return el
            except Exception:
                continue
    except Exception:
        pass
    try:
        cand = page.locator("button:visible")
        for i in range(min(cand.count(), 40)):
            el = cand.nth(i)
            try:
                t = _normalize(el.inner_text())
            except Exception:
                continue
            if t in COUNTRY_PLACEHOLDERS or (
                ("country" in t or "region" in t) and len(t) <= 40
            ):
                return el
    except Exception:
        pass
    return None


def current_selected_country(page):
    """Return the currently selected Country/Region text, or '' if empty/placeholder."""
    # 1) Native <select>
    try:
        selects = page.locator("select")
        for i in range(selects.count()):
            sel = selects.nth(i)
            try:
                if not sel.is_visible():
                    continue
                info = sel.evaluate(
                    """el => ({
                        id: el.id || '',
                        name: el.name || '',
                        selectedText: el.options[el.selectedIndex] ? el.options[el.selectedIndex].text : '',
                        optionCount: el.options.length
                    })"""
                )
            except Exception:
                continue
            if not info:
                continue
            text_blob = f"{info.get('id', '')} {info.get('name', '')}".lower()
            likely_country = (
                "country" in text_blob
                or "region" in text_blob
                or info.get("optionCount", 0) >= 50
                or selects.count() == 1
            )
            if not likely_country:
                continue
            chosen = (info.get("selectedText") or "").strip()
            if not _is_country_placeholder(_normalize(chosen)):
                return chosen
    except Exception:
        pass

    # 2) Custom GitHub dropdown button (current signup UI)
    try:
        btn = _find_country_button(page)
        if btn is not None:
            text = (btn.inner_text() or "").strip()
            if not _is_country_placeholder(_normalize(text)):
                return text
    except Exception:
        pass
    return ""


def country_is_selected(page, country):
    """Double-check whether the signup form currently has 'country' selected."""
    wanted = _normalize(country)
    if not wanted:
        return True
    current = _normalize(current_selected_country(page))
    return bool(current) and current == wanted


def select_country(page, country):
    """Select Country/Region and double-check the selected value (with retries)."""
    if not country:
        return True
    for attempt in range(1, 4):
        if country_is_selected(page, country):
            log(f"[verify] country: OK -> {country}")
            return True
        try:
            _select_country_try(page, country)
        except Exception as e:
            log(f"[country] attempt {attempt} error: {e}")
        deadline = time.time() + 4
        while time.time() < deadline:
            if country_is_selected(page, country):
                log(f"[verify] country: OK -> {country}")
                return True
            time.sleep(0.3)
        log(f"[country] attempt {attempt}: '{country}' select verify hoyni; abar try korchi...")
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass
        time.sleep(0.5)
    log(f"[verify] country: FAILED -> {country}")
    return False


def ensure_signup_country(page, fallback_country=COUNTRY):
    """Keep the country GitHub auto-selected from IP (do not change it).

    Only when the Country/Region field is empty/placeholder, manually select
    fallback_country (default 'Bangladesh').
    Returns (ok, selected_country_text).
    """
    current = current_selected_country(page)
    if current:
        log(f"[verify] country auto-selected (IP theke): OK -> {current} (change korchi na)")
        return True, current
    if not fallback_country:
        log("[country] country field empty ebong fallback COUNTRY config-o khali.")
        return False, ""
    log(f"[country] country field empty; manually select korchi: {fallback_country}")
    ok = select_country(page, fallback_country)
    if ok:
        selected = current_selected_country(page) or fallback_country
        log(f"[verify] country manual selection: OK -> {selected}")
        return True, selected
    return False, ""


# Human-like email username-er jonno common name pool ? group onujayi mix kori
# (Bangladeshi Muslim / Bangladeshi Hindu / Indian / Western) jate first+last
# combination natural manush-er moto lage. Random "adjective+noun+6 digit"
# (heroicstarfish316860) er bodole normal manush je format-e email banay
# (first.last, firstlast+year, first_last, first-last ityadi) sei dhoroner.
HUMAN_NAME_GROUPS = (
    # Bangladeshi Muslim names
    (
        (
            "arif", "asif", "sabbir", "sakib", "shakib", "tanvir", "tahmid",
            "tamim", "rafi", "rakib", "rasel", "rubel", "sumon", "sohel",
            "sajib", "shanto", "shuvo", "emon", "imran", "jisan", "riyad",
            "shafin", "nayeem", "nazmul", "mehedi", "masud", "mahin", "raihan",
            "sagor", "akash", "anik", "arnab", "farhan", "faysal", "habib",
            "hasib", "jahid", "jubayer", "kamrul", "mahfuz", "maruf", "mithun",
            "mujahid", "nadim", "nayan", "nishat", "omar", "parvez", "raju",
            "rashed", "ridoy", "ripon", "robin", "sahin", "salman", "samiul",
            "sazzad", "shahin", "shakil", "shamim", "shaon", "shimul", "shohag",
            "siam", "sojib", "sufian", "sujon", "nusrat", "jannat", "sumaiya",
            "tasnim", "farzana", "fahmida", "ishrat", "jarin", "laboni",
            "lamiya", "mim", "monira", "nahida", "nasrin", "rima", "rupa",
            "sadia", "sajida", "samira", "sharmin", "shirin", "sonia", "sumona",
            "tahmina", "tania", "tanzila", "taslima", "tisha", "trisha", "urmi",
            "yesmin",
        ),
        (
            "hasan", "hossain", "ahmed", "rahman", "islam", "akter", "khan",
            "chowdhury", "sarker", "mia", "miah", "uddin", "karim", "rahim",
            "mahmud", "talukder", "khatun", "begum", "sultana", "jahan", "ara",
            "akhter", "khanam", "parvin", "banu", "ali", "syed", "malik",
            "qureshi", "sheikh", "ansari",
        ),
    ),
    # Bangladeshi Hindu names
    (
        (
            "suman", "biplob", "dipu", "ranjan", "pradip", "sandip", "sujit",
            "bijoy", "uttam", "tapan", "gopal", "krishna", "milon", "montu",
            "pintu", "bappy", "babu", "sourav", "srabon", "arup", "ashim",
            "bimal", "chanchal", "debashish", "dipankar", "goutam", "prodip",
            "rajib", "tuhin", "anup", "bappa", "madhab", "mridul", "palash",
            "papon", "munni", "moushumi", "shampa", "jhuma", "seema", "rekha",
            "anita", "kabita", "mili", "bithi", "sathi", "shipra", "sumi",
            "jaya", "maya", "lata", "gita", "sita", "mina", "rani", "sabita",
            "kajol", "poly", "tumpa", "priyanka",
        ),
        (
            "das", "roy", "deb", "nath", "barua", "dutta", "sen", "biswas",
            "saha", "shaha", "bhowmik", "chakraborty", "ghosh", "bose",
            "majumder", "mallick", "mondal", "paul", "poddar", "sarkar",
        ),
    ),
    # Indian names
    (
        (
            "arjun", "rohan", "vikram", "rahul", "aditya", "karan", "deepak",
            "manish", "nitin", "sachin", "sanjay", "vijay", "ajay", "amit",
            "ankit", "gaurav", "harsh", "mohit", "nikhil", "pradeep", "rajesh",
            "ritesh", "sumit", "tarun", "varun", "priya", "ananya", "neha",
            "pooja", "riya", "kavita", "divya", "sneha", "shreya", "anjali",
            "meera", "kavya", "isha", "kriti", "nisha", "payal", "sapna",
            "swati",
        ),
        (
            "sharma", "singh", "patel", "verma", "reddy", "nair", "iyer",
            "gupta", "mehta", "shah", "joshi", "kulkarni", "desai", "rao",
            "naidu", "menon", "pillai", "chauhan", "yadav", "mishra", "pandey",
            "tiwari", "dubey", "bhatt", "kapoor", "malhotra", "chopra",
        ),
    ),
    # Western names
    (
        (
            "james", "john", "michael", "david", "daniel", "andrew", "joshua",
            "matthew", "ryan", "ethan", "noah", "liam", "lucas", "henry",
            "jack", "oliver", "harry", "sam", "ben", "alex", "chris", "mark",
            "paul", "peter", "steven", "kevin", "brian", "jason", "eric",
            "adam", "scott", "emily", "sarah", "jessica", "ashley", "amanda",
            "sophia", "olivia", "emma", "ava", "mia", "chloe", "grace", "lily",
            "hannah", "rachel", "laura", "anna", "kate", "lucy", "victoria",
            "natalie", "samantha",
        ),
        (
            "smith", "johnson", "williams", "brown", "jones", "miller", "davis",
            "wilson", "anderson", "thomas", "taylor", "moore", "jackson",
            "martin", "lee", "thompson", "white", "harris", "clark", "lewis",
            "robinson", "walker", "young", "allen", "king", "wright", "scott",
            "nguyen", "hill", "green", "adams", "nelson", "baker", "hall",
            "rivera", "campbell", "mitchell", "carter", "roberts", "turner",
            "phillips", "parker", "evans", "edwards", "collins", "stewart",
            "morris", "murphy", "cook", "rogers", "morgan", "cooper",
            "peterson", "bailey", "reed", "kelly", "howard", "ramos", "cox",
            "ward", "richardson", "watson", "brooks", "wood", "bennett",
            "gray", "price", "bell", "hughes", "foster", "sanders", "ross",
            "powell", "sullivan", "long", "patterson",
        ),
    ),
)


def _human_name_pair():
    firsts, lasts = random.choices(HUMAN_NAME_GROUPS, weights=[40, 16, 14, 30])[0]
    return random.choice(firsts), random.choice(lasts)


def _human_number():
    """Manush je dhoroner choto number/year email-e dey (6-digit random na)."""
    if random.random() < 0.6:
        return str(random.randint(1980, 2005))
    return str(random.randint(1, 99))


def generate_username():
    """Proton Mail-er jonno human-like email username (first.last,
    first.last<year>, firstlast<num>, first_last, first-last, first+initial+num).
    Random 'adjective+noun+6 digit' (heroicstarfish316860) er bodole normal
    manush je format-e email username dey sei dhoroner."""
    first, last = _human_name_pair()
    style = random.choices(
        ["dot", "dot_num", "concat_num", "underscore", "dash", "initial"],
        weights=[10, 36, 24, 12, 8, 10],
    )[0]
    if style == "dot":
        cand = f"{first}.{last}"
    elif style == "dot_num":
        num = _human_number()
        sep = "." if (len(num) <= 2 and random.random() < 0.35) else ""
        cand = f"{first}.{last}{sep}{num}"
    elif style == "concat_num":
        cand = f"{first}{last}{_human_number()}"
    elif style == "underscore":
        suf = _human_number() if random.random() < 0.45 else ""
        cand = f"{first}_{last}{suf}"
    elif style == "dash":
        cand = f"{first}-{last}"
    else:
        cand = f"{first}{last[0]}{random.randint(10, 99)}"
    cand = re.sub(r"[^a-z0-9._-]", "", cand.lower())
    if len(cand) > 30:
        cand = cand[:30].rstrip("._-")
    return cand


def generate_github_username():
    """GitHub username-er jonno human-like candidate. GitHub-e dot/underscore
    allowed na — shudhu letter, digit ar single hyphen; tai firstlast,
    firstlast<year>, first-last, first+last-initial+num dhoroner hoy."""
    first, last = _human_name_pair()
    style = random.choices(
        ["concat_num", "concat", "dash_num", "dash", "initial_num", "short"],
        weights=[38, 16, 18, 8, 12, 8],
    )[0]
    if style == "concat_num":
        cand = f"{first}{last}{_human_number()}"
    elif style == "concat":
        cand = f"{first}{last}"
    elif style == "dash_num":
        cand = f"{first}-{last}{_human_number()}"
    elif style == "dash":
        cand = f"{first}-{last}"
    elif style == "initial_num":
        cand = f"{first}{last[0]}{random.randint(10, 99)}"
    else:
        cand = f"{first}{last[:3]}{_human_number()}"
    cand = re.sub(r"[^a-z0-9-]", "", cand.lower())
    cand = re.sub(r"-{2,}", "-", cand).strip("-")
    if len(cand) > 39:
        cand = cand[:39].rstrip("-")
    return cand


def username_feedback_text(page):
    """Read the text rendered by GitHub's <auto-check> for the username field.
    GitHub-er notun UI-te unique username-e kono green tick/feedback dekhay na
    (shudhu taken/invalid hole error dekhay) — tai form-er visible error/alert
    text o include kori."""
    try:
        return page.evaluate(
            """() => {
                let out = '';
                const ac = document.querySelector('auto-check[src*="username"]');
                if (ac) {
                    ac.querySelectorAll('[id^="input-check"], .error, .success').forEach(el => {
                        out += ' ' + (el.innerText || '');
                    });
                }
                document.querySelectorAll(
                    '[role="alert"], .error, [class*="inlineValidation"], [class*="color-fg-danger"]'
                ).forEach(el => {
                    try {
                        const st = getComputedStyle(el);
                        if (st.display === 'none' || st.visibility === 'hidden') return;
                        const t = (el.innerText || '').trim();
                        if (t && t.length < 200) out += ' ' + t;
                    } catch (e) {}
                });
                return out.trim();
            }"""
        ) or ""
    except Exception:
        return ""


def github_username_status(page, candidate=None):
    """Return 'available', 'taken', or 'unknown' from GitHub's live feedback."""
    text = re.sub(r"\s+", " ", username_feedback_text(page).lower()).strip()
    if not text:
        return "unknown"
    negatives = (
        "not available",
        "unavailable",
        "already been taken",
        "already taken",
        "is invalid",
        "not allowed",
        "too long",
        "too short",
        "must be",
        "may only contain",
    )
    has_neg = any(neg in text for neg in negatives)
    if candidate and candidate.lower() not in text:
        # New GitHub UI-r error message-e candidate name na-o thakte pare —
        # visible negative error thakle seta taken dhore ni
        if has_neg:
            return "taken"
        return "unknown"
    if has_neg:
        return "taken"
    if "available" in text:
        return "available"
    return "unknown"


def username_unavailable_error(page, timeout=0.0):
    """GitHub signup page-e 'Username is not available.' / taken error visible
    kina check kore. Ekhon unique username-e green tick dekhay na, tai Create
    account click-er por ei error dhore notun username diye retry kori."""
    # NOTE: "username may only contain" / "username is too long" ityadi GitHub-er
    # static hint text-eo thake (field-er niche shob somoy dekhay) — oigulo marker
    # hisebe dile always false-positive hoy. Tai shudhu asol error message gulo.
    markers = (
        "username is not available",
        "username is unavailable",
        "username is already taken",
        "username has already been taken",
        "username is not allowed",
        "username is invalid",
    )
    deadline = time.time() + max(0.0, float(timeout))
    while True:
        try:
            t = (safe_body_text(page, 2500) or "").lower()
        except Exception:
            t = ""
        if any(m in t for m in markers):
            return True
        if time.time() >= deadline:
            return False
        time.sleep(0.3)


def fill_username_field(page, fast=False):
    user_in = page.locator(USERNAME_SELECTOR).first
    for attempt in range(1, 16):
        candidate = generate_github_username()
        log(f"[username] try {attempt}: {candidate}")

        # Fill + double-check the field value first
        try:
            verify_input_value(
                page, user_in, candidate, "username", delay=45, attempts=2, fast=fast
            )
        except Exception as e:
            log(f"[username] field verify fail: {e}; notun username try korchi...")
            continue

        # NOTE: GitHub ekhon unique username-e green tick/feedback dekhay na —
        # taken username hole "Username is not available." error dekhay
        # Create account click-er por. Tai ekhane feedback wait kori na;
        # field value thik moto boshlei accept kori.
        try:
            user_in = page.locator(USERNAME_SELECTOR).first
            if not verify_field_equals(page, user_in, candidate, "username (filled)"):
                continue
        except Exception:
            continue
        log(f"[verify] username field: OK -> '{candidate}' (feedback wait chara)")
        return candidate
    raise RuntimeError("Unique username pawa jayni (15 try-er poreo).")


def find_create_button(page):
    """Find the signup submit button (exact 'Create account', newest last)."""
    try:
        exact = page.get_by_role("button", name="Create account", exact=True)
        for i in range(exact.count() - 1, -1, -1):
            b = exact.nth(i)
            if b.is_visible():
                return b
    except Exception:
        pass
    try:
        buttons = page.locator(
            'button[type="submit"]:visible, input[type="submit"]:visible'
        )
        for i in range(buttons.count() - 1, -1, -1):
            b = buttons.nth(i)
            txt = (b.inner_text() or "").strip().lower()
            if "google" in txt or "apple" in txt:
                continue
            return b
    except Exception:
        pass
    return None


def wait_create_button(page, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        b = find_create_button(page)
        if b is not None:
            try:
                if (
                    b.is_enabled()
                    and b.get_attribute("disabled") is None
                    and b.get_attribute("aria-disabled") != "true"
                ):
                    return b
            except Exception:
                pass
        time.sleep(0.5)
    return None


def verify_signup_fields(page, username=None, email=None, password=None):
    """Double-check email, password, username and country on the signup form."""
    ok = True
    if email is not None:
        if not verify_field_equals(page, page.locator(EMAIL_SELECTOR).first, email, "email re-check"):
            ok = False
    if password is not None:
        if not verify_field_equals(
            page, page.locator(PASSWORD_SELECTOR).first, password, "password re-check", secret=True
        ):
            ok = False
    if username is not None:
        if not verify_field_equals(
            page, page.locator(USERNAME_SELECTOR).first, username, "username re-check"
        ):
            ok = False
    selected_country = current_selected_country(page)
    if selected_country:
        log(f"[verify] country re-check: OK -> {selected_country}")
    else:
        log("[verify] country re-check: MISMATCH -> kono country select kora nei")
        ok = False
    return ok


def dismiss_github_cookie_banner(page):
    """GitHub-er cookie consent banner (Accept/Reject) visible thakle click kore
    sare dei — banner overlay Create account button-er upor click atkate pare."""
    try:
        for name in ("Reject", "Accept"):
            try:
                btn = page.get_by_role("button", name=name, exact=True)
                if btn.count() > 0 and btn.first.is_visible():
                    btn.first.click(timeout=4000)
                    log(f"[github] cookie banner '{name}' click kora holo.")
                    time.sleep(0.6)
                    return True
            except Exception:
                continue
        for sel in ('button:has-text("Reject")', 'button:has-text("Accept")'):
            try:
                loc = page.locator(sel)
                for i in range(min(loc.count(), 3)):
                    el = loc.nth(i)
                    if el.is_visible():
                        el.click(timeout=4000)
                        log(f"[github] cookie banner ({sel}) click kora holo.")
                        time.sleep(0.6)
                        return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def fill_signup_form(page, email, password, fast=False):
    page.bring_to_front()
    # Cookie consent banner-thakle age sare dei (overlay click atkate pare)
    dismiss_github_cookie_banner(page)

    log(f"[signup] email filling + verifying... ({email})")
    verify_input_value(
        page, page.locator(EMAIL_SELECTOR).first, email, "email", delay=35, attempts=3, fast=fast
    )
    time.sleep(0.1 if fast else 0.3)

    log("[signup] password filling + verifying...")
    verify_input_value(
        page, page.locator(PASSWORD_SELECTOR).first, password, "password", secret=True,
        delay=35, attempts=3, fast=fast,
    )
    time.sleep(0.1 if fast else 0.3)

    country_ok, selected_country = ensure_signup_country(page, COUNTRY)
    if not country_ok:
        raise RuntimeError(
            "Country/Region field empty chilo ebong manual Bangladesh select/verify kora jayni."
        )
    time.sleep(0.12 if fast else 0.4)

    for round_no in range(1, 5):
        username = fill_username_field(page, fast=fast)

        # Double-check every field again before checking/submitting the form
        # (fast refill mode-e only final check — time bachate)
        if not fast and not verify_signup_fields(page, username, email, password):
            log(f"[signup] round {round_no}: field re-check failed; abar verify/refill korchi...")
            if not verify_field_equals(page, page.locator(EMAIL_SELECTOR).first, email, "email re-fill check"):
                verify_input_value(page, page.locator(EMAIL_SELECTOR).first, email, "email", delay=35)
            if not verify_field_equals(
                page, page.locator(PASSWORD_SELECTOR).first, password, "password re-fill check", secret=True
            ):
                verify_input_value(
                    page, page.locator(PASSWORD_SELECTOR).first, password, "password", secret=True, delay=35
                )
            if not current_selected_country(page):
                ok_c, _ = ensure_signup_country(page, COUNTRY)
                if not ok_c:
                    continue
            if not verify_field_equals(
                page, page.locator(USERNAME_SELECTOR).first, username, "username re-fill check"
            ):
                continue

        btn = wait_create_button(page, timeout=8 if fast else 18)
        if btn is not None:
            # Final double-check right before we consider the form ready
            if not verify_signup_fields(page, username, email, password):
                log(f"[signup] round {round_no}: final re-check failed just before submit; abar try korchi...")
                continue
            log(f"[signup] form ready (all fields verified). username = {username}")
            return username
        log(
            f"[signup] Create account button ekhono disabled (username={username}). "
            "Notun username diye abar try korchi..."
        )
        if not current_selected_country(page):
            ensure_signup_country(page, COUNTRY)
    raise RuntimeError(
        "Create account button enable hoyni. Form-er field validation fail koreche."
    )


def click_create_account(page, username=None, email=None, password=None):
    # Cookie banner thakle age sare dei — overlay Create account click atkate pare
    dismiss_github_cookie_banner(page)
    # Double-check all form fields one last time before clicking submit
    if not verify_signup_fields(page, username, email, password):
        log("[verify] Create account click-er age field re-check FAILED.")
        return False
    btn = wait_create_button(page, timeout=20)
    if btn is None:
        log("[verify] Create account button enabled/visible na.")
        return False
    try:
        btn.scroll_into_view_if_needed(timeout=3000)
    except Exception:
        pass
    human_pause(0.25, 0.55)
    try:
        human_mouse_click(page, btn, reason="'Create account' click korchi")
    except Exception as e:
        log(f"[signup] normal click failed ({e}); JS click try korchi...")
        try:
            btn.evaluate("el => el.click()")
        except Exception as e2:
            log(f"[signup] JS click failed: {e2}")
            return False
    log("[signup] 'Create account' clicked")
    # Click-er kaj hoyeche kina druto 2 bar check (react korlei return)
    for look_i in (1, 2):
        time.sleep(random.uniform(0.9, 1.3) if look_i == 1 else random.uniform(0.7, 1.0))
        try:
            reacted = bool(
                find_code_input(page) is not None
                or detect_challenge(page) is not None
                or detect_restricted(page)
                or not form_ready(page)
            )
        except Exception:
            reacted = False
        if reacted:
            log(f"[verify] Create account click-er por page react koreche (check {look_i}/2): OK")
            return True
        log(f"[verify] Create account click-er por ekhono kono change nei (check {look_i}/2)...")
    return True


def signup_fields_changed(page, email=None, password=None, username=None):
    """Return True if the signup form is visible but email/password/username
    were cleared or changed (e.g., after verification the form was reset)."""
    if not form_ready(page):
        return False
    try:
        got_email = safe_input_value(page.locator(EMAIL_SELECTOR).first)
        got_pass = safe_input_value(page.locator(PASSWORD_SELECTOR).first)
        got_user = safe_input_value(page.locator(USERNAME_SELECTOR).first)
    except Exception:
        return False
    email_bad = email is not None and got_email != email
    pass_bad = password is not None and got_pass != password
    user_bad = username is not None and got_user != username
    if email_bad or pass_bad or user_bad:
        log(
            "[verify] form field state: "
            f"email={'OK' if not email_bad else repr(got_email)}, "
            f"password={'OK' if not pass_bad else str(len(got_pass or '')) + ' chars'}, "
            f"username={'OK' if not user_bad else repr(got_user)}"
        )
        return True
    return False


def wait_after_create(page, email, password, username, timeout=MANUAL_CAPTCHA_TIMEOUT):
    """Wait after clicking 'Create account'.

    Returns:
      ("code", locator)    -> launch code screen is ready
      ("form_reset", None) -> verification passed but the signup form came back
                              with input fields cleared/changed; caller must
                              refill the fields and submit again
      ("timeout", None)    -> nothing conclusive within timeout
    """
    t0 = time.time()
    last_click = t0
    clicks = 1
    slider_rounds = 0
    prompted = set()
    saw_challenge = False
    challenge_cleared_at = None

    while time.time() - t0 < timeout:
        # 1) Launch-code screen is ready?
        inp = find_code_input(page)
        if inp is not None:
            return "code", inp

        # 1b) 'Username is not available.' error (Create account click-er por)
        if username_unavailable_error(page, timeout=0.0):
            return "username_taken", None

        kind = detect_challenge(page)

        # 2) A verification/captcha is currently visible
        if kind == "restricted":
            log(
                "[verify] GitHub 'Access is temporarily restricted' dekhacche — "
                "ei page-e kono drag slider/verification option nei. Eta temporary "
                "anti-bot block; drag retry bondho korchi."
            )
            # Ekbar dekhe nicchi (double-check) — muhurto-er glitch na holei abort
            time.sleep(random.uniform(3.0, 5.0))
            if detect_challenge(page) != "restricted":
                log("[verify] abar check korle restricted page nei; continue korchi...")
                continue
            raise RuntimeError(
                "GitHub 'Access is temporarily restricted' dekhacche (DataDome/anti-bot "
                "temporary block). Ekhon drag verification nei; kichukkhon pore abar run korun."
            )
        if kind:
            # Challenge dhora porlo — age ektu dekhe abar confirm kori (2 bar check)
            time.sleep(random.uniform(1.2, 2.2))
            kind2 = detect_challenge(page)
            if kind2 == "restricted":
                log("[verify] 'Access is temporarily restricted' dhora porlo; drag retry bondho.")
                raise RuntimeError(
                    "GitHub 'Access is temporarily restricted' dekhacche (DataDome/anti-bot "
                    "temporary block). Ekhon drag verification nei; kichukkhon pore abar run korun."
                )
            if not kind2:
                time.sleep(random.uniform(1.2, 2.0))
                continue
            kind = kind2
            if not saw_challenge:
                log(f"[verify] {kind} verification detected after Create account.")
            saw_challenge = True
            challenge_cleared_at = None
            if kind == "datadome":
                slider_rounds += 1
                if slider_rounds > 5:
                    raise RuntimeError(
                        "DataDome drag verification 5 round-er poro pass hoyni; "
                        "bekar retry bondho korchi."
                    )
                log(
                    f"[verify] DataDome right-slide verification detected; auto human-like "
                    f"drag try korchi (round {slider_rounds}/5)..."
                )
                res = drag_datadome(page)
                log(f"[verify] auto drag result: {res}")
                if res == "passed":
                    time.sleep(random.uniform(0.8, 1.4))
                    continue
                if res == "restricted":
                    log(
                        "[verify] GitHub 'Access is temporarily restricted' esheche — "
                        "drag retry bondho korchi."
                    )
                    raise RuntimeError(
                        "GitHub 'Access is temporarily restricted' dekhacche (DataDome/anti-bot "
                        "temporary block). Ekhon drag verification nei; kichukkhon pore abar run korun."
                    )
                if res == "no_slider":
                    # Slider na thaka mane block page/iframe state — bar bar try na kore
                    # ektu dekhe abar check kori, tarpor long pause diye retry/abort
                    time.sleep(random.uniform(2.5, 4.0))
                    if detect_restricted(page):
                        log("[verify] restricted page dhora porlo (no_slider-er por); retry bondho.")
                        raise RuntimeError(
                            "GitHub 'Access is temporarily restricted' dekhacche (DataDome/anti-bot "
                            "temporary block). Ekhon drag verification nei; kichukkhon pore abar run korun."
                        )
                    log("[verify] slider ekhono asheni; ektu dekhe abar check korbo...")
                    time.sleep(random.uniform(6.0, 10.0))
                    continue
                log("[verify] drag ekhono pass hoyni; abar human-like drag chesta korchi...")
                time.sleep(random.uniform(3.0, 5.5))
                continue
            elif kind == "arkose":
                if "arkose" not in prompted:
                    prompted.add("arkose")
                    log(
                        "[verify] GitHub 'Verify your account' puzzle (Arkose) dekhacche. "
                        "Opera window-e manually solve korun (Visual/Audio puzzle). "
                        "Program wait korche..."
                    )
            time.sleep(1.5)
            continue

        # 3) No challenge visible right now
        if saw_challenge:
            if challenge_cleared_at is None:
                challenge_cleared_at = time.time()

            # Verification passed and the form is back with cleared/changed fields
            if signup_fields_changed(page, email, password, username):
                log(
                    "[verify] verification pass hoyeche, kintu signup form-er input field gulo "
                    "khali/change hoye gyeche."
                )
                return "form_reset", None

            # Fields are still filled: give the page a few seconds to settle,
            # then click Create account again if the button is enabled.
            if form_ready(page) and (time.time() - challenge_cleared_at) > 1.5:
                b = find_create_button(page)
                if b is not None:
                    try:
                        if b.is_enabled():
                            b.click(timeout=8000)
                            clicks += 1
                            last_click = time.time()
                            saw_challenge = False
                            prompted.discard("arkose")
                            challenge_cleared_at = None
                            log(
                                "[verify] verification pass; fields still filled ache; "
                                f"'Create account' abar click korchi (click {clicks})"
                            )
                            post_pause = random.uniform(2.2, 4.0) if HUMAN_LIKE_SPEED else 1.2
                            log(
                                f"[github] click-er por ektu pause ({post_pause:.1f}s) niye "
                                "abar check korchi..."
                            )
                            time.sleep(post_pause)
                            continue
                    except Exception:
                        pass
        else:
            # No challenge seen yet. GitHub sometimes needs a second click on
            # 'Create account' to actually trigger the verification step.
            if form_ready(page) and (time.time() - last_click) > 22 and clicks < 3:
                if signup_fields_changed(page, email, password, username):
                    log("[verify] form-er field gulo khali hoye gyeche; abar fill korte hobe.")
                    return "form_reset", None
                b = find_create_button(page)
                if b is not None:
                    try:
                        if b.is_enabled():
                            b.click(timeout=8000)
                            clicks += 1
                            last_click = time.time()
                            log(
                                f"[verify] form ekhono open; 'Create account' abar click "
                                f"korchi ({clicks}/3)"
                            )
                            post_pause = random.uniform(2.2, 4.0) if HUMAN_LIKE_SPEED else 1.2
                            log(
                                f"[github] click-er por ektu pause ({post_pause:.1f}s) niye "
                                "check korchi..."
                            )
                            time.sleep(post_pause)
                            continue
                    except Exception:
                        pass
            if (time.time() - t0) > 12 and "generic" not in prompted:
                prompted.add("generic")
                log(
                    "[verify] Code screen-er jonno wait korchi. Opera window-e kono "
                    "verification/captcha dekhle manually solve korun..."
                )
        time.sleep(1.5)
    return "timeout", None


def resolve_challenge_blocking(page, timeout=MANUAL_CAPTCHA_TIMEOUT):
    """Wait for a visible verification/captcha to be solved.

    DataDome right-slide ke manual chara human-like drag diye bar bar chesta
    kore (timeout porjonto). Arkose puzzle hole Opera window-e manual solve
    korar jonno wait kore. Returns True when the challenge is gone (or the
    launch-code screen appeared), False on timeout.
    """
    t0 = time.time()
    prompted = set()
    slider_rounds = 0
    while time.time() - t0 < timeout:
        if find_code_input(page) is not None:
            return True
        kind = detect_challenge(page)
        if not kind:
            time.sleep(1.5)
            if detect_challenge(page) is None:
                return True
            continue
        if kind == "restricted":
            log(
                "[verify] GitHub 'Access is temporarily restricted' dekhacche — "
                "eta drag verification na (slider nei). Retry bondho korchi."
            )
            return False
        if kind == "datadome":
            slider_rounds += 1
            log(
                f"[verify] DataDome right-slide verification detected; auto human-like "
                f"drag try korchi (round {slider_rounds})..."
            )
            res = drag_datadome(page)
            log(f"[verify] auto drag result: {res}")
            if res == "restricted" or detect_restricted(page):
                log(
                    "[verify] GitHub 'Access is temporarily restricted' esheche — "
                    "drag retry bondho korchi."
                )
                return False
            time.sleep(random.uniform(2.5, 4.0))
            continue
        if kind == "arkose":
            if "arkose" not in prompted:
                prompted.add("arkose")
                log(
                    "[verify] GitHub 'Verify your account' puzzle (Arkose) dekhacche. "
                    "Opera window-e manually solve korun. Program wait korche..."
                )
        time.sleep(1.5)
    return False


def submit_signup_until_code(page, email, password, timeout=MANUAL_CAPTCHA_TIMEOUT, max_rounds=6):
    """Fill the signup form, click Create account and handle verification.

    Handles verification both BEFORE the click (e.g., right-slide appears after
    filling the fields) and AFTER the click. If verification reloads the signup
    form and clears all input fields, every field is filled and verified again
    and 'Create account' is clicked again (up to max_rounds).
    Returns (code_input_locator, username).
    """
    last_error = ""
    for round_no in range(1, max_rounds + 1):
        # 0) A verification may already be visible (e.g., after the previous
        #    submit/fill); solve it first, then refill from a clean form.
        kind = detect_challenge(page)
        if kind:
            log(
                f"[github] form fill/submit-er age {kind} verification dekhacche; "
                "solve korar por sob input field abar fill korbo..."
            )
            if not resolve_challenge_blocking(page, timeout=timeout):
                raise RuntimeError("Verification solve hoyni (form fill-er age).")
            time.sleep(1.5)

        if not form_ready(page):
            t_wait = time.time()
            while time.time() - t_wait < 30:
                if form_ready(page):
                    break
                kind = detect_challenge(page)
                if kind:
                    log(f"[github] form load-er somoy {kind} verification dekhacche; solve korchi...")
                    if not resolve_challenge_blocking(page, timeout=timeout):
                        raise RuntimeError("Verification solve hoyni (form load-er somoy).")
                    time.sleep(1.0)
                    continue
                time.sleep(1)
        if not form_ready(page):
            raise RuntimeError("Signup form pawa jayni; input field fill kora jayni.")

        # 1) Fill + verify every field (email, password, country, username).
        #    Verification-er por form reset hole (round > 1) fast refill kori —
        #    abar slow type kore somoy nash korbo na.
        try:
            username = fill_signup_form(page, email, password, fast=(round_no > 1))
        except Exception as e:
            kind = detect_challenge(page)
            if kind:
                log(
                    f"[github] form fill-er somoy {kind} verification eshechhe; solve kore "
                    f"abar fill korbo... ({type(e).__name__}: {e})"
                )
                if not resolve_challenge_blocking(page, timeout=timeout):
                    raise
                time.sleep(1.0)
                continue
            if form_ready(page) and round_no < max_rounds:
                if not verify_signup_fields(page, None, email, password):
                    log(
                        "[github] form fill-er somoy field reset/khali hoyeche mone hocche; "
                        f"abar fill korbo... ({type(e).__name__}: {e})"
                    )
                    time.sleep(1.0)
                    continue
            raise
        log(
            f"[github] form filled & verified for {email}; username = {username} "
            f"(submit round {round_no}/{max_rounds})"
        )

        # 2) Arkose enforcement init-er jonno ektu dekhe nicchi (beshi wait na —
        #    verification ele wait_after_create-o dhore felbe). Refill round-e
        #    aro kom wait.
        settle_s = random.uniform(1.8, 2.6) if round_no == 1 else random.uniform(0.9, 1.4)
        log(f"[github] form fill-er por {settle_s:.1f}s dekhe nicchi (verification esheche naki)...")
        t_settle = time.time()
        challenge_seen = None
        while time.time() - t_settle < settle_s:
            kind = detect_challenge(page)
            if kind:
                challenge_seen = kind
                break
            time.sleep(0.4)
        if challenge_seen:
            log(
                f"[github] form fill-er por {challenge_seen} verification eshechhe; "
                "solve korle input field khali hoye jete pare, tai solve kore abar fill korbo..."
            )
            if not resolve_challenge_blocking(page, timeout=timeout):
                raise RuntimeError("Verification solve hoyni (form fill-er por).")
            time.sleep(1.5)
            continue

        # 3) Click Create account (double-checks every field before clicking)
        if not click_create_account(page, username, email, password):
            kind = detect_challenge(page)
            if kind:
                log(
                    f"[github] 'Create account' click-er somoy {kind} verification dekhacche; "
                    "solve kore abar fill+submit korbo..."
                )
                if not resolve_challenge_blocking(page, timeout=timeout):
                    raise RuntimeError("Verification solve hoyni (click-er somoy).")
                time.sleep(1.5)
                continue
            if signup_fields_changed(page, email, password, username):
                log("[github] click-er age form field khali hoye gyeche; abar fill korbo...")
                continue
            dump_debug(page, f"create_button_disabled_round{round_no}")
            raise RuntimeError(
                "'Create account' click/verify kora jayni (field mismatch ba button disabled)."
            )

        # 4) Create account click-er por ektu human pause, tarpor check:
        #    verification options (drag-side / puzzle) esheche naki sorasori
        #    code section e chole gyeche.
        post_pause = random.uniform(1.6, 2.4) if HUMAN_LIKE_SPEED else 1.0
        log(
            f"[github] Create account click holo; ektu pause ({post_pause:.1f}s) niye "
            "check korbo verification esheche naki code section e gyeche..."
        )
        time.sleep(post_pause)
        post_code = find_code_input(page)
        if post_code is not None:
            log("[verify] Create account-er por sorasori code section e chole gyeche: OK")
            return post_code, username
        post_kind = detect_challenge(page)
        if not post_kind and username_unavailable_error(page, timeout=1.2):
            last_error = "username not available"
            log(
                "[signup] GitHub: 'Username is not available.' — username taken; "
                "notun username diye abar fill+submit korchi..."
            )
            time.sleep(0.3)
            continue
        if post_kind == "datadome":
            log(
                "[verify] Create account-er por drag-side (right-slide) verification esheche; "
                "human-er moto drag kore solve korbo..."
            )
        elif post_kind == "arkose":
            log(
                "[verify] Create account-er por Arkose verification options (Visual/Audio puzzle) "
                "esheche; Opera window-e solve korun..."
            )
        elif post_kind:
            log(f"[verify] Create account-er por verification esheche: {post_kind}")
        else:
            log(
                "[verify] Create account-er por ekhono verification/code section asheni; "
                "wait korchi..."
            )

        log("[github] code screen / verification-er jonno wait korchi...")
        status, value = wait_after_create(page, email, password, username, timeout=timeout)

        if status == "code":
            return value, username

        if status == "username_taken":
            last_error = "username not available"
            log(
                "[signup] GitHub: 'Username is not available.' — username taken; "
                "notun username diye abar fill+submit korchi..."
            )
            time.sleep(0.3)
            continue

        if status == "form_reset":
            log(
                f"[github] verification pass kore signup form khali hoye gyeche "
                f"(round {round_no}); email, password, country, username sob abar fill "
                "kore abar 'Create account' click korbo..."
            )
            last_error = "verification-er por form reset hoyeche"
            time.sleep(0.3)
            # Next round fills + verifies every field again (with a fresh unique
            # username, fast refill) and clicks Create account again.
            continue

        dump_debug(page, f"no_code_screen_round{round_no}")
        raise RuntimeError("Code screen asheni (captcha solve hoyni ba onno problem).")

    raise RuntimeError(
        f"Verification-er por form bar bar reset hocche; {max_rounds} round-er poreo "
        f"code screen asheni. Last: {last_error}"
    )


def find_code_input(page):
    """Return the visible launch-code input locator on GitHub, or None."""
    try:
        for sel in CODE_INPUT_SELECTORS:
            loc = page.locator(sel)
            try:
                n = loc.count()
            except Exception:
                continue
            for i in range(min(n, 3)):
                el = loc.nth(i)
                try:
                    if el.is_visible() and el.is_enabled():
                        return el
                except Exception:
                    continue

        # Fallback: a page that talks about the launch code with a visible text box
        if form_ready(page):
            return None
        text = safe_body_text(page, 1000).lower()
        if any(
            marker in text
            for marker in (
                "launch code",
                "verify your email",
                "enter the code",
                "verification code",
                "check your email",
            )
        ):
            cand = page.locator(
                'input:not([type="hidden"]):not([type="checkbox"]):not([type="radio"]):visible'
            )
            for i in range(cand.count()):
                el = cand.nth(i)
                t = (el.get_attribute("type") or "text").lower()
                if t in ("text", "number", "tel", ""):
                    return el
    except Exception:
        return None
    return None


def find_code_submit_button(page):
    for name in ("Verify", "Verify email", "Continue", "Submit", "Confirm", "Done"):
        try:
            loc = page.get_by_role("button", name=name, exact=True)
            for i in range(loc.count()):
                b = loc.nth(i)
                if b.is_visible() and b.is_enabled():
                    return b
        except Exception:
            pass
    try:
        loc = page.locator(
            'button[type="submit"]:visible, input[type="submit"]:visible'
        )
        for i in range(loc.count() - 1, -1, -1):
            b = loc.nth(i)
            if b.is_enabled():
                return b
    except Exception:
        pass
    return None


def enter_launch_code(page, code):
    """Type the launch code, double-check the field value, then submit it."""
    page.bring_to_front()
    code_norm = re.sub(r"[^A-Za-z0-9]", "", str(code or "")).upper()
    if not code_norm:
        log("[code] empty code.")
        return False

    verified = False
    for attempt in range(1, 4):
        inp = find_code_input(page)
        if inp is None:
            log("[verify] launch code: input field pawa jayni.")
            return False
        try:
            boxes = page.locator('input[maxlength="1"]:visible')
            if boxes.count() >= len(code_norm):
                boxes.first.click(timeout=5000)
                try:
                    page.keyboard.press("Control+A")
                    page.keyboard.press("Backspace")
                except Exception:
                    pass
                boxes.first.click(timeout=5000)
                for ch in code_norm:
                    page.keyboard.type(ch, delay=90)
                time.sleep(0.5)
                cur = find_code_input(page)
                if cur is None:
                    log("[verify] launch code: field auto-submit hoye gyeche (submit dhora holo).")
                    verified = True
                    break
                got = "".join(
                    (
                        safe_input_value(page.locator('input[maxlength="1"]:visible').nth(i))
                        or ""
                    )
                    for i in range(len(code_norm))
                )
                got_norm = re.sub(r"[^A-Za-z0-9]", "", got).upper()
                if got_norm == code_norm:
                    log(f"[verify] launch code: OK -> {code_norm} (split OTP boxes)")
                    verified = True
                    break
                log(
                    f"[verify] launch code: MISMATCH on attempt {attempt} "
                    f"(expected {len(code_norm)} chars, got {len(got_norm)}). Abar type korchi..."
                )
            else:
                type_text(page, inp, code_norm, delay=120)
                time.sleep(0.5)
                cur = find_code_input(page)
                if cur is None:
                    log("[verify] launch code: field auto-submit hoye gyeche (submit dhora holo).")
                    verified = True
                    break
                got = safe_input_value(cur) or ""
                got_norm = re.sub(r"[^A-Za-z0-9]", "", got).upper()
                if got_norm == code_norm:
                    log(f"[verify] launch code: OK -> {code_norm}")
                    verified = True
                    break
                log(
                    f"[verify] launch code: MISMATCH on attempt {attempt} "
                    f"(expected {len(code_norm)} chars, got {len(got_norm)}). Abar type korchi..."
                )
                # Direct fill fallback
                try:
                    cur.click(timeout=5000)
                    cur.fill(code_norm)
                    time.sleep(0.4)
                    cur2 = find_code_input(page)
                    if cur2 is None or (
                        re.sub(r"[^A-Za-z0-9]", "", safe_input_value(cur2) or "").upper()
                        == code_norm
                    ):
                        log(f"[verify] launch code: OK -> {code_norm} [fill fallback]")
                        verified = True
                        break
                except Exception as e:
                    log(f"[code] fill fallback error: {e}")
        except Exception as e:
            log(f"[code] typing attempt {attempt} error: {e}")
        time.sleep(0.6)

    if not verified:
        log("[verify] launch code: 3 attempt-er pore o sothik code verify kora jayni.")
        return False

    time.sleep(1.5)  # allow auto-submit (if any) to react

    if not AUTO_SUBMIT_CODE:
        log("[code] AUTO_SUBMIT_CODE=False, tai submit korchi na.")
        return True

    # Some OTP fields auto-submit; if not, press Enter then click the submit button.
    for _ in range(2):
        if find_code_input(page) is None:
            break
        try:
            page.keyboard.press("Enter")
        except Exception:
            pass
        time.sleep(2)

    if find_code_input(page) is not None:
        btn = find_code_submit_button(page)
        if btn is not None:
            try:
                btn.click(timeout=6000)
                log("[code] verify/submit button click kora holo")
            except Exception as e:
                log(f"[code] verify button click error: {e}")
        else:
            log("[code] kono verify button pawa jayni; Enter press kora hoyeche")

    # Double-check submission result: the code screen should disappear after success
    deadline = time.time() + 15
    while time.time() < deadline:
        cur = find_code_input(page)
        if cur is None:
            log("[verify] launch code accepted: code screen chole gyeche.")
            return True
        body_low = safe_body_text(page, 1200).lower()
        if any(
            k in body_low
            for k in (
                "invalid launch code",
                "launch code is invalid",
                "launch code has expired",
                "code is incorrect",
                "code is invalid",
            )
        ):
            log("[verify] launch code submit FAILED: page-e invalid/expired message dekhacche.")
            return False
        time.sleep(0.7)

    log("[verify] launch code submit-er por o code screen dekhacche (verify hoyni).")
    return False


# ---------------------------------------------------------------------------
# Gmail
# ---------------------------------------------------------------------------
def ensure_gmail_ready(gmail, timeout=GMAIL_LOGIN_TIMEOUT):
    t0 = time.time()
    prompted = False
    while time.time() - t0 < timeout:
        try:
            url = gmail.url or ""
        except Exception:
            url = ""

        if "accounts.google.com" in url or "ServiceLogin" in url:
            if not prompted:
                prompted = True
                log(
                    "[gmail] Gmail-e login kora nei mone hocche. Opera window-e "
                    "manually login korun (bsobuj844@gmail.com). Program wait korche..."
                )
            time.sleep(2)
            continue

        try:
            box = gmail.locator(GMAIL_SEARCH_SELECTOR)
            if box.count() and box.first.is_visible():
                return True
        except Exception:
            pass

        text = safe_body_text(gmail, 800).lower()
        if not prompted and ("sign in" in text or "choose an account" in text) and "mail.google.com" not in url:
            prompted = True
            log(
                "[gmail] Gmail login page dekhacche. Opera window-e manually login "
                "korun. Program wait korche..."
            )
        time.sleep(2)
    return False


def log_gmail_account(gmail):
    try:
        acc = gmail.locator('a[aria-label*="Google Account"], a[aria-label*="@gmail.com"]')
        if acc.count():
            label = acc.first.get_attribute("aria-label", timeout=2000)
            if label:
                log(f"[gmail] account: {label}")
    except Exception:
        pass


def gmail_rows(gmail):
    for sel in (
        'div[role="main"] tr.zA',
        "tr.zA",
        'div[role="main"] tr:has(span[data-thread-id])',
        "tr:has(span[data-thread-id])",
    ):
        try:
            loc = gmail.locator(sel)
            if loc.count() > 0:
                return loc
        except Exception:
            pass
    return gmail.locator(GMAIL_ROW_SELECTOR)


def gmail_run_search(gmail, query):
    box = gmail.locator(GMAIL_SEARCH_SELECTOR).first
    typed_ok = False
    for attempt in range(1, 4):
        try:
            type_text(gmail, box, query, delay=12)
            time.sleep(0.25)
            got = safe_input_value(box)
            if got == query:
                log(f"[verify] Gmail search box: OK -> {query}")
                typed_ok = True
                break
            log(
                f"[verify] Gmail search box: MISMATCH on attempt {attempt} "
                f"(got {got!r}); abar type korchi..."
            )
        except Exception as e:
            log(f"[gmail] search typing attempt {attempt} error: {e}")
        # Fallback: direct fill
        try:
            box.click(timeout=8000)
            box.fill(query)
            time.sleep(0.25)
            if safe_input_value(box) == query:
                log(f"[verify] Gmail search box: OK -> {query} [fill fallback]")
                typed_ok = True
                break
        except Exception as e:
            log(f"[gmail] search fill fallback error: {e}")
        time.sleep(0.4)
    if not typed_ok:
        raise RuntimeError("Gmail search box-e query sothik vabe boshe ni / verify kora jayni.")
    gmail.keyboard.press("Enter")
    time.sleep(3.5)


def extract_launch_code(text):
    if not text:
        return None
    flat = re.sub(r"\s+", " ", text)

    # 1) Code near the words "launch code" / "verification code" / "code"
    kw = (
        r"(?:launch\s*code|verification\s*code|security\s*code|"
        r"one[-\s]?time\s*code|code)"
    )
    for m in re.finditer(
        kw + r"[^A-Za-z0-9]{0,30}([A-Za-z0-9]{4,9}(?:[-\s][A-Za-z0-9]{2,5})?)",
        flat,
        re.I,
    ):
        cand = re.sub(r"[^A-Za-z0-9]", "", m.group(1))
        if 6 <= len(cand) <= 8 and re.search(r"\d", cand):
            if not re.fullmatch(r"20\d\d", cand):
                return cand.upper()

    # 2) 6-8 digit number anywhere in the mail
    for m in re.finditer(r"(?<![\dA-Za-z])(\d{6,8})(?![\dA-Za-z])", flat):
        cand = m.group(1)
        if not re.fullmatch(r"20\d\d", cand):
            return cand

    # 3) 4+4 digits separated by '-' or space (e.g. 1234-5678)
    for m in re.finditer(r"(?<![\dA-Za-z])(\d{4})[-\s](\d{4})(?![\dA-Za-z])", flat):
        return m.group(1) + m.group(2)

    return None


def gmail_wait_for_code(gmail, timeout=GMAIL_CODE_TIMEOUT, to_email=None):
    deadline = time.time() + timeout
    attempt = 0
    specific_base = 'in:anywhere from:github.com "launch code"'
    broad_base = "in:anywhere from:github.com newer_than:1d"

    while time.time() < deadline:
        attempt += 1
        elapsed = timeout - (deadline - time.time())

        # For multi-account runs: first search mails addressed to this email,
        # then broaden the search if nothing is found.
        if to_email:
            if elapsed < 60:
                query = f'{specific_base} to:{to_email}'
                is_broad = False
            elif elapsed < 120:
                query = f'{broad_base} to:{to_email}'
                is_broad = True
            else:
                query = broad_base
                is_broad = True
        else:
            query = specific_base if elapsed < 75 else broad_base
            is_broad = query == broad_base

        try:
            gmail_run_search(gmail, query)
        except Exception as e:
            log(f"[gmail] search error: {e}")
            time.sleep(4)
            continue

        rows = gmail_rows(gmail)
        for _ in range(16):
            try:
                if rows.count() > 0:
                    break
            except Exception:
                pass
            time.sleep(0.5)

        try:
            row_count = rows.count()
        except Exception:
            row_count = 0

        if row_count == 0:
            remaining = max(0, int(deadline - time.time()))
            log(f"[gmail] launch code mail ekhono asheni ({remaining}s baki)...")
            time.sleep(4)
            continue

        # Pick the first row. For the broad fallback query, prefer a row that
        # actually mentions "launch code".
        row = None
        try:
            if is_broad:
                limit = min(row_count, 12)
                for i in range(limit):
                    txt = (rows.nth(i).inner_text(timeout=1500) or "").lower()
                    if "launch code" in txt or "launch_code" in txt:
                        row = rows.nth(i)
                        break
            if row is None:
                row = rows.first
            row_text = re.sub(r"\s+", " ", row.inner_text(timeout=2000) or "")
        except Exception as e:
            log(f"[gmail] row read error: {e}")
            row_text = ""

        log(f"[gmail] newest matching mail: {row_text[:130]}")
        try:
            click_target = row
            try:
                thread_span = row.locator("span[data-thread-id]").first
                if thread_span.count() and thread_span.is_visible():
                    click_target = thread_span
            except Exception:
                pass
            click_target.click(timeout=8000)
        except Exception as e:
            log(f"[gmail] mail row click error: {e}")
            time.sleep(4)
            continue

        try:
            body = gmail.locator(GMAIL_BODY_SELECTOR).last
            body.wait_for(state="visible", timeout=15000)
            body_text = body.inner_text(timeout=5000)
        except Exception as e:
            log(f"[gmail] mail body load error: {e}")
            time.sleep(4)
            continue

        code = extract_launch_code(body_text)
        if code and re.fullmatch(r"[A-Za-z0-9]{6,8}", code) and re.search(r"\d", code):
            log(f"[gmail] launch code found: {code}")
            log(f"[verify] launch code format: OK -> {code} ({len(code)} chars, contains digit)")
            return code

        log("[gmail] mail-er body-te code pawa jayni, abar try korchi...")
        excerpt = re.sub(r"\s+", " ", body_text)[:250]
        log(f"[gmail] mail excerpt: {excerpt}")
        time.sleep(4)

    return None


# ---------------------------------------------------------------------------
# State file
# ---------------------------------------------------------------------------
def load_state():
    """Load state. New format: {'accounts': {email: {...}}}. Old flat state migrates."""
    try:
        if STATE_FILE.is_file():
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                if isinstance(data.get("accounts"), dict):
                    return {"accounts": data["accounts"]}
                # Old single-account flat format -> migrate under accounts[email]
                email = (data.get("email") or "").strip()
                if email:
                    acct = {k: v for k, v in data.items() if k != "accounts"}
                    return {"accounts": {email: acct}}
                return {"accounts": {}}
    except Exception as e:
        log(f"[state] load warning: {e}")
    return {"accounts": {}}


def get_account_state(email):
    """Return the saved state dict for one email (case-insensitive lookup)."""
    accounts = load_state().get("accounts", {})
    if email in accounts:
        return dict(accounts[email])
    for key, value in accounts.items():
        if key.lower() == str(email).lower():
            return dict(value)
    return {}


def save_state(email, username=None, code=None, **extra):
    data = load_state()
    accounts = data.setdefault("accounts", {})
    key = email
    for existing in accounts:
        if existing.lower() == str(email).lower():
            key = existing
            break
    acct = dict(accounts.get(key, {}))
    acct["email"] = key
    acct.setdefault("password", PASSWORD)
    acct["country"] = COUNTRY
    acct["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    if username:
        acct["username"] = username
    if code:
        acct["launch_code"] = code
    for k, v in extra.items():
        if v is not None:
            acct[k] = v
    accounts[key] = acct
    payload = {
        "accounts": accounts,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    try:
        STATE_FILE.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        log(f"[state] saved -> {STATE_FILE.name} ({key})")
    except Exception as e:
        log(f"[state] save failed: {e}")
    return acct


# ---------------------------------------------------------------------------
# Part 2: login -> profile setup -> repository -> code in GitHub web editor
# ---------------------------------------------------------------------------
def get_logged_in_user(page):
    """Return the logged-in GitHub username (from <meta name="user-login">)."""
    try:
        meta = page.locator('meta[name="user-login"]')
        if meta.count():
            return (meta.first.get_attribute("content", timeout=2000) or "").strip()
    except Exception:
        pass
    return ""


def _github_session_lost_reason(page, username=""):
    """GitHub session logged-out hoye login page-e redirect korle reason return kore."""
    try:
        url = (page.url or "").strip()
    except Exception:
        url = ""
    low = url.lower()
    if "github.com/login" in low or ("/login" in low and "return_to=" in low):
        return f"login page URL: {url[:140]}"
    try:
        cur = get_logged_in_user(page) or ""
    except Exception:
        cur = ""
    if username and cur and cur.lower() != str(username).lower():
        return f"logged-in user mismatch: {cur!r} != {username!r}"
    if not cur:
        try:
            title = (safe_title(page) or "").lower()
        except Exception:
            title = ""
        try:
            body = (safe_body_text(page, 1200) or "").lower()
        except Exception:
            body = ""
        if (
            "sign in to github" in title
            or "sign in to github" in body
            or "username or email address" in body
        ):
            return f"GitHub login form visible (url={url[:120]!r}, title={title[:60]!r})"
    return ""


def ensure_github_session(page, username, context=""):
    """Session lost hole RuntimeError raise kori ? tahole GITHUB_SETUP handler
    account_partial=true kore baki sob skip + cleanup kore."""
    reason = _github_session_lost_reason(page, username)
    if reason:
        raise RuntimeError(
            f"GitHub session lost ({context}): {reason} ? baki sob step skip kora hobe."
        )
    return True


def is_logged_in_as(page, username=None):
    current = get_logged_in_user(page)
    if not current:
        return False
    if username and current.lower() != username.lower():
        return False
    return True


def login_flash_error(page):
    try:
        loc = page.locator(".flash-error, .flash.flash-error")
        if loc.count():
            return re.sub(r"\s+", " ", loc.first.inner_text(timeout=1000) or "").strip()
    except Exception:
        pass
    return ""


def github_logout(page, timeout=60):
    """Sign out of GitHub using the logout page and verify it."""
    page.bring_to_front()
    log("[logout] GitHub logout page open korchi...")
    try:
        page.goto("https://github.com/logout", wait_until="domcontentloaded", timeout=60000)
        time.sleep(1.0)
    except Exception as e:
        log(f"[logout] logout page warning: {e}")

    if not get_logged_in_user(page):
        log("[verify] GitHub logout: OK (already logged out)")
        return True

    clicked = False
    for sel in (
        'input[type="submit"][value="Sign out"]',
        'button[type="submit"][value="Sign out"]',
        'button:has-text("Sign out")',
        'input[type="submit"][value="Sign out from all accounts"]',
    ):
        try:
            loc = page.locator(sel)
            for i in range(loc.count()):
                b = loc.nth(i)
                if b.is_visible() and b.is_enabled():
                    b.click(timeout=8000)
                    clicked = True
                    break
            if clicked:
                break
        except Exception:
            continue

    if not clicked:
        if not get_logged_in_user(page):
            log("[verify] GitHub logout: OK")
            return True
        raise RuntimeError("GitHub logout page-e 'Sign out' button pawa jayni.")

    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(1)
        if not get_logged_in_user(page):
            log("[verify] GitHub logout: OK -> logged out")
            return True
    raise RuntimeError("GitHub logout verify kora jayni.")


def ensure_github_logged_out(page):
    """Before a fresh signup, make sure no GitHub account is logged in."""
    try:
        if "github.com" not in (page.url or ""):
            page.goto("https://github.com/", wait_until="domcontentloaded", timeout=60000)
            time.sleep(1.2)
    except Exception as e:
        log(f"[logout] github.com open warning: {e}")
    current = get_logged_in_user(page)
    if current:
        log(f"[logout] currently logged in as {current}; notun signup-er age logout korchi...")
        github_logout(page)
    else:
        log("[verify] GitHub logged out state: OK (kono account logged in nei)")
    return True


def _github_login_form_ready(page):
    """Login page-e #login_field visible ache kina."""
    try:
        if "github.com/login" not in (page.url or ""):
            return False
        loc = page.locator("#login_field")
        if not loc.count():
            return False
        return bool(loc.first.is_visible())
    except Exception:
        return False


def open_github_login_like_human(page, timeout=60):
    """Signup-er por normally GitHub automatic login page-e redirect kore.
    Already login page-e thakle setai reuse kori. Na thakle signup-er moto
    GitHub home page theke visible 'Sign in' link click kore login page khuli;
    shesh upay direct /login fallback."""
    page.bring_to_front()
    # 1) Normal case: already login page-e achi (signup redirect)
    try:
        if "github.com/login" in (page.url or ""):
            try:
                page.locator("#login_field").first.wait_for(state="visible", timeout=8000)
                log(f"[login] already login page-e achi: {(page.url or '')[:100]}")
                return True
            except Exception:
                pass
    except Exception:
        pass

    # 2) Home page -> visible 'Sign in' link click (signup-er moto)
    t_start = time.time()
    for attempt in range(1, 3):
        if timeout - (time.time() - t_start) <= 3:
            break
        try:
            log(
                f"[login] GitHub home page open kore 'Sign in' click korbo "
                f"(attempt {attempt})..."
            )
            page.goto(GITHUB_HOME_URL, wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            log(f"[login] home goto warning: {e}")
            time.sleep(2.0)
            continue
        link = None
        t0 = time.time()
        while time.time() - t0 < 18:
            link = _click_first_visible(
                page,
                (
                    'a[href*="/login"][href*="ref_cta=Sign+in"]:visible',
                    'header a[href="/login"]:visible',
                    'header a[href*="/login"]:visible',
                    'a[href="/login"]:visible',
                ),
            )
            if link is not None:
                break
            time.sleep(0.6)
        if link is None:
            try:
                cand = page.get_by_role(
                    "link", name=re.compile(r"^\s*sign\s*in\s*$", re.I)
                )
                for i in range(min(cand.count(), 6)):
                    el = cand.nth(i)
                    if el.is_visible():
                        link = el
                        break
            except Exception:
                pass
        if link is None:
            log("[login] home page-e visible 'Sign in' link pawa jayni; abar chesta...")
            time.sleep(1.5)
            continue
        time.sleep(random.uniform(1.0, 2.4))
        log("[login] home page-e 'Sign in' link pawa gese; click korchi...")
        try:
            human_mouse_click(
                page, link, reason="'Sign in' click korchi (GitHub home page theke)"
            )
        except Exception as e:
            log(f"[login] Sign in human click warning: {e}; locator click chesta...")
            try:
                link.click(timeout=6000)
            except Exception as ce:
                log(f"[login] Sign in click fail: {ce}")
                continue
        tclick = time.time()
        wait_budget = max(8.0, min(25.0, timeout - (time.time() - t_start)))
        while time.time() - tclick < wait_budget:
            if _github_login_form_ready(page):
                log(
                    "[login] home page theke Sign in click -> login page ready: "
                    f"{(page.url or '')[:100]}"
                )
                return True
            kind = None
            try:
                kind = detect_challenge(page)
            except Exception:
                pass
            if kind == "datadome":
                log(
                    "[login] Sign in click-er por DataDome drag verification esheche; "
                    "auto drag chesta korchi..."
                )
                try:
                    res = drag_datadome(page)
                    log(f"[login] auto drag result: {res}")
                except Exception as de:
                    log(f"[login] auto drag warning: {de}")
                tclick = time.time()
                continue
            time.sleep(0.6)
        log("[login] Sign in click-er por login form ready hoyni; abar chesta...")
        time.sleep(1.5)

    # 3) Fallback: direct login URL
    try:
        log("[login] fallback: direct https://github.com/login open korchi...")
        page.goto(GITHUB_LOGIN_URL, wait_until="domcontentloaded", timeout=60000)
        time.sleep(1.5)
        if _github_login_form_ready(page) or get_logged_in_user(page):
            log(f"[login] fallback login page ready: {(page.url or '')[:100]}")
            return True
    except Exception as e:
        log(f"[login] fallback goto warning: {e}")
    return _github_login_form_ready(page)


def github_login(page, login_id, password, username=None, timeout=LOGIN_TIMEOUT):
    """Log in to GitHub. Skipped automatically if already logged in."""
    page.bring_to_front()
    log("[login] GitHub login page open korchi...")
    open_github_login_like_human(page)
    time.sleep(1.5)

    current = get_logged_in_user(page)
    if current and username and current.lower() != username.lower():
        log(
            f"[login] currently logged in as {current}, but expected {username}; "
            "logout kore abar login korbo."
        )
        github_logout(page)
        open_github_login_like_human(page, timeout=45)
        time.sleep(1.5)
        current = get_logged_in_user(page)
    if current:
        if username and current.lower() != username.lower():
            raise RuntimeError(
                f"Opera already logged in as '{current}', but expected '{username}'. "
                "Logout kora jayni."
            )
        log(f"[login] already logged in as {current}; login skip korchi.")
        return True

    login_field = page.locator("#login_field")
    try:
        login_field.wait_for(state="visible", timeout=15000)
    except Exception:
        if get_logged_in_user(page):
            log(f"[login] already logged in as {get_logged_in_user(page)}.")
            return True
        raise RuntimeError("GitHub login form pawa jayni.")

    log(f"[login] logging in as {login_id} ...")
    pw_field = page.locator("#password").first
    verify_input_value(page, login_field, login_id, "login username/email", delay=25, attempts=3)
    verify_input_value(page, pw_field, password, "login password", secret=True, delay=25, attempts=3)
    time.sleep(0.3)

    # Final double-check before submitting the login form
    ok_user = verify_field_equals(page, login_field, login_id, "login username/email re-check")
    ok_pw = verify_field_equals(page, pw_field, password, "login password re-check", secret=True)
    if not (ok_user and ok_pw):
        raise RuntimeError("Login form field verification failed; submit korchi na.")

    submit = page.locator('input[name="commit"], button[name="commit"]').first
    if not submit.count():
        submit = page.get_by_role("button", name="Sign in", exact=True).first
    human_pause(0.45, 0.95)
    human_mouse_click(page, submit, reason="'Sign in' click korchi")
    log("[login] Sign in clicked; login confirmation-er jonno wait korchi...")

    t0 = time.time()
    deadline = t0 + timeout
    prompted = False
    while time.time() < deadline:
        time.sleep(1)
        current = get_logged_in_user(page)
        if current and (not username or current.lower() == username.lower()):
            log(f"[login] login successful as {current}.")
            return True

        err = login_flash_error(page)
        if err and any(
            k in err.lower()
            for k in ("incorrect", "invalid", "too many", "blocked", "suspended", "error")
        ):
            raise RuntimeError(f"GitHub login failed: {err[:200]}")

        kind = detect_challenge(page)
        body_low = safe_body_text(page, 1000).lower()
        needs_manual = bool(kind) or (
            "verify your device" in body_low
            or "device verification" in body_low
            or "we just sent" in body_low and "code" in body_low
        )
        if needs_manual and not prompted:
            prompted = True
            deadline = max(deadline, time.time() + MANUAL_CAPTCHA_TIMEOUT)
            log(
                "[login] Login-e verification dekhacche (captcha / device code). "
                "Opera window-e manually complete korun (code Gmail theke paben). "
                "Program wait korche..."
            )
        elif (time.time() - t0) > 10 and not prompted:
            prompted = True
            log(
                "[login] Login response-er jonno wait korchi. Opera window-e kono "
                "verification dekhle manually solve korun..."
            )
    raise RuntimeError("GitHub login timeout.")


def read_profile_fields(page):
    """Read all profile settings fields so they can be double-checked."""
    values = {}
    for key, sel in (
        ("name", "#user_display_name"),
        ("bio", "#user_profile_bio"),
        ("company", "#user_profile_company"),
        ("website", "#user_profile_blog"),
        ("location", "#user_profile_location"),
    ):
        try:
            loc = page.locator(sel)
            values[key] = safe_input_value(loc.first) if loc.count() else None
        except Exception:
            values[key] = None
    try:
        sel = page.locator("#user_profile_email")
        if sel.count():
            values["public_email"] = sel.first.evaluate(
                "el => el.options[el.selectedIndex] ? el.options[el.selectedIndex].text : ''"
            )
    except Exception:
        values["public_email"] = None
    return values


def setup_profile(page, username, display_name=None, bio=None):
    """Set profile fields (random name/bio), double-check each field, re-check after reload."""
    if not display_name:
        display_name = random.choice(PROFILE_NAMES)
    if not bio:
        bio = random.choice(PROFILE_BIOS)
    log(f"[profile] selected random profile -> name: {display_name!r} | bio: {bio!r}")

    expected = {}
    if display_name:
        expected["name"] = display_name
    if bio:
        expected["bio"] = bio
    if PROFILE_COMPANY:
        expected["company"] = PROFILE_COMPANY
    if PROFILE_WEBSITE:
        expected["website"] = PROFILE_WEBSITE
    if PROFILE_LOCATION:
        expected["location"] = PROFILE_LOCATION
    if PROFILE_PUBLIC_EMAIL:
        expected["public_email"] = PROFILE_PUBLIC_EMAIL

    selectors = {
        "name": "#user_display_name",
        "bio": "#user_profile_bio",
        "company": "#user_profile_company",
        "website": "#user_profile_blog",
        "location": "#user_profile_location",
    }
    labels = {
        "name": "profile name",
        "bio": "profile bio",
        "company": "profile company",
        "website": "profile website",
        "location": "profile location",
    }
    last_err = ""
    for round_no in range(1, 4):
        human_think(page, *THINK_LONG_PAUSE_RANGE, reason="profile settings e jabo")
        log(f"[profile] profile settings open korchi... (round {round_no})")
        _goto_settings_via_ui(
            page,
            "https://github.com/settings/profile",
            "/settings/profile",
            sidebar_selectors=(
                'a[href="/settings/profile"]:visible',
                'a:has-text("Public profile")',
            ),
            log_label="profile settings",
        )
        try:
            page.locator("#user_display_name").first.wait_for(state="visible", timeout=20000)
        except Exception:
            raise RuntimeError("Profile settings page load hoyni (login session check korun).")
        time.sleep(0.7)
        human_look_around(page, 1.4, 3.2, reason="profile form-ta dekhe nicchi")

        # Fill + verify each configured field individually (slowly, with pauses)
        for key, value in expected.items():
            try:
                if key == "public_email":
                    human_think(page, 1.0, 2.4, reason="public email select korbo")
                    sel = page.locator("#user_profile_email").first
                    chosen = ""
                    for attempt in range(1, 4):
                        sel.select_option(label=value, timeout=4000)
                        time.sleep(0.3)
                        chosen = sel.evaluate(
                            "el => el.options[el.selectedIndex] ? el.options[el.selectedIndex].text : ''"
                        )
                        if chosen == value:
                            log(f"[verify] profile public email: OK -> {value}")
                            break
                    else:
                        raise RuntimeError(f"public email select verify failed (got {chosen!r})")
                else:
                    human_think(
                        page,
                        1.0,
                        2.8,
                        reason=f"{labels[key]} lekhar age chinta korchi",
                    )
                    loc = page.locator(selectors[key]).first
                    slow_delay = max(
                        THINK_TYPE_MIN_DELAY_MS, 95 if key == "name" else 78
                    )
                    verify_input_value(
                        page,
                        loc,
                        value,
                        labels[key],
                        delay=slow_delay,
                        attempts=3,
                        allow_typo_fix=(key == "bio"),
                    )
                    human_think(
                        page, 0.9, 2.2, reason=f"{labels[key]} thik holo kina dekhchi"
                    )
            except Exception as e:
                last_err = f"{key}: {e}"
                log(f"[profile] field fill/verify problem: {last_err}")

        # Final pre-submit re-check of all expected fields
        vals = read_profile_fields(page)
        mismatches = [k for k, v in expected.items() if vals.get(k) != v]
        if mismatches:
            last_err = f"pre-submit re-check mismatch: {mismatches}"
            log(f"[verify] profile pre-submit: FAILED -> {mismatches}; abar fill korchi...")
            time.sleep(0.6)
            continue
        log("[verify] profile all fields before submit: OK")

        btn = page.get_by_role("button", name="Update profile", exact=True)
        if not btn.count():
            raise RuntimeError("'Update profile' button pawa jayni.")
        human_think(page, 2.0, 4.5, reason="Update profile click korar age abar dekhe nicchi")
        human_pause(0.45, 0.95)
        human_mouse_click(page, btn.first, reason="'Update profile' click korchi")
        log("[profile] Update profile clicked; confirmation-er jonno wait korchi...")

        t0 = time.time()
        ok = False
        while time.time() - t0 < 25:
            time.sleep(0.7)
            body_low = safe_body_text(page, 1500).lower()
            if "profile updated successfully" in body_low or "updated successfully" in body_low:
                ok = True
                break
            err = login_flash_error(page)
            if err:
                last_err = f"Profile update failed: {err[:200]}"
                break
        if not ok:
            last_err = last_err or "profile update confirmation pawa jayni"
            log(f"[profile] round {round_no}: {last_err}; abar try korchi...")
            time.sleep(1)
            continue

        # Double-check #1: reload settings page and read persisted values back
        human_think(page, 1.0, 2.5, reason="reload kore check korbo")
        log("[verify] update confirmation found; reload kore persisted values re-check korchi...")
        page.reload(wait_until="domcontentloaded", timeout=60000)
        time.sleep(1.5)
        try:
            page.locator("#user_display_name").first.wait_for(state="visible", timeout=20000)
        except Exception:
            pass
        vals2 = read_profile_fields(page)
        mismatches2 = [k for k, v in expected.items() if vals2.get(k) != v]
        if mismatches2:
            last_err = f"reload-er pore value mismatch: {mismatches2}"
            log(f"[verify] profile reload check: FAILED -> {mismatches2}; abar update korchi...")
            time.sleep(1)
            continue
        log(f"[verify] profile persisted values after reload: OK -> {sorted(expected.keys())}")

        # Double-check #2: public profile page shows name, bio and location
        try:
            human_think(page, 1.0, 2.6, reason="public profile dekhte jabo")
            page.goto(f"https://github.com/{username}", wait_until="domcontentloaded", timeout=60000)
            time.sleep(1.5)
            pub = re.sub(r"\s+", " ", safe_body_text(page, 3000))
            missing = []
            if display_name and display_name not in pub:
                missing.append("name")
            if bio and bio not in pub:
                missing.append("bio")
            if PROFILE_LOCATION and PROFILE_LOCATION not in pub:
                missing.append("location")
            if missing:
                last_err = f"public profile re-check mismatch: {missing}"
                log(f"[verify] public profile check: FAILED -> {missing}; abar update korchi...")
                time.sleep(1)
                continue
            log("[verify] public profile page shows name/bio/location: OK")
        except Exception as e:
            last_err = f"public profile check error: {e}"
            log(f"[profile] {last_err}; abar try korchi...")
            time.sleep(1)
            continue

        log(f"[profile] profile update successful and verified (name: {display_name}).")
        return True

    raise RuntimeError(f"Profile update verify kora jayni. {last_err}".strip())


def repo_exists(page, username, repo_name):
    repo_url = f"https://github.com/{username}/{repo_name}"
    try:
        resp = page.goto(repo_url, wait_until="domcontentloaded", timeout=60000)
        time.sleep(1.5)
        status = resp.status if resp is not None else 0
        title = safe_title(page).lower()
        body_low = safe_body_text(page, 1500).lower()
        if status == 404 or "page not found" in title:
            return False, repo_url
        if "page not found" in body_low[:500] and repo_name.lower() not in title:
            return False, repo_url
        if "can\u2019t perform that action" in body_low or "can't perform that action" in body_low:
            return False, repo_url
        return True, repo_url
    except Exception as e:
        log(f"[repo] existence check error: {e}")
        return False, repo_url


def wait_for_repo_exists(page, username, repo_name, timeout=50, interval=3):
    """Poll the repository URL until it exists (GitHub may show 404 for a while
    right after creating the repo, or redirect to an error page)."""
    t0 = time.time()
    repo_url = f"https://github.com/{username}/{repo_name}"
    while True:
        exists, repo_url = repo_exists(page, username, repo_name)
        if exists:
            log(f"[verify] repository exists check: OK -> {repo_url}")
            return True, repo_url
        remaining = timeout - (time.time() - t0)
        if remaining <= 0:
            return False, repo_url
        log(f"[repo] repo page ekhono pawa jayni; {int(remaining)}s baki - abar check korchi...")
        time.sleep(interval)


def create_repository(page, username, repo_name=None, repo_description=None):
    """Create a repository with verified fields and retries.

    GitHub sometimes redirects to a 404 / shows "You can't perform that action
    at this time." right after clicking Create repository even though the repo
    was actually created. So after every attempt the repo URL is polled for a
    while before deciding to retry.
    """
    if not repo_name:
        repo_name = random.choice(REPO_NAMES)
    if repo_description is None:
        repo_description = random.choice(REPO_DESCRIPTIONS)
    repo_url = f"https://github.com/{username}/{repo_name}"
    page.bring_to_front()
    log(f"[repo] target repository: {repo_name!r}")
    log("[repo] github.com/new e shudhu Repository name boshabo; description/visibility/README kichui change korbo na.")
    log("[repo] tarpor sorasori 'Create repository' click korbo.")

    last_err = ""
    for create_attempt in range(1, 4):
        if create_attempt > 1:
            log(
                f"[repo] create attempt {create_attempt}/3; age repo ta toiri hoyeche "
                "kina abar check korchi..."
            )
            exists, repo_url = wait_for_repo_exists(
                page, username, repo_name, timeout=25, interval=3
            )
            if exists:
                log(f"[repo] repository ready (verified on re-check): {repo_url}")
                return repo_url

        human_think(page, *THINK_LONG_PAUSE_RANGE, reason="new repository page e jabo")
        log(
            f"[repo] '{repo_name}' create korchi (github.com/new) "
            f"[attempt {create_attempt}/3]..."
        )
        try:
            if create_attempt == 1 and "github.com" in (page.url or ""):
                goto_new_repo_like_human(page)
            else:
                page.goto("https://github.com/new", wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            last_err = f"github.com/new goto error: {e}"
            log(f"[repo] {last_err}; abar try korbo...")
            time.sleep(3)
            continue

        name_in = page.locator("#repository-name-input")
        try:
            name_in.wait_for(state="visible", timeout=20000)
        except Exception:
            last_err = "New repository form load hoyni"
            log(f"[repo] {last_err}; abar try korbo...")
            time.sleep(3)
            continue

        try:
            # 1) Repository name: fill + verify (slowly, human-like)
            human_look_around(page, 1.4, 3.2, reason="repository form-ta dekhe nicchi")
            human_think(page, 1.0, 2.6, reason="repository name bhabchi")
            verify_input_value(
                page,
                name_in,
                repo_name,
                "repository name",
                delay=max(THINK_TYPE_MIN_DELAY_MS, 90),
                attempts=3,
            )
            time.sleep(0.5)
            human_think(page, 0.8, 2.0, reason="repository name thik ache kina dekhchi")
            body_low = safe_body_text(page, 1800).lower()
            if "name already exists" in body_low or "already exists on this account" in body_low:
                last_err = "repository name already exists"
                log(f"[repo] {last_err}; repo URL check kore dekhchi...")
                exists, repo_url = wait_for_repo_exists(
                    page, username, repo_name, timeout=20, interval=3
                )
                if exists:
                    log(f"[repo] repository ready (verified): {repo_url}")
                    return repo_url
                raise RuntimeError(f"Repository name '{repo_name}' already exists / available na.")

            # Ar kichu touch korbo na (description / visibility / README off-e thakbe).
            # 2) Final pre-submit re-check: shudhu Repository name
            human_think(page, 1.0, 2.5, reason="repository name-ta abar ekbar dekhe nicchi")
            ok_name = verify_field_equals(page, name_in, repo_name, "repository name re-check")
            if not ok_name:
                raise RuntimeError(
                    "Repository name pre-submit verification failed; create korchi na."
                )

            create_btn = page.get_by_role("button", name="Create repository", exact=True)
            if not create_btn.count():
                raise RuntimeError("'Create repository' button pawa jayni.")
            if not create_btn.first.is_enabled():
                deadline = time.time() + 15
                while time.time() < deadline and not create_btn.first.is_enabled():
                    time.sleep(0.5)
            if not create_btn.first.is_enabled():
                raise RuntimeError("'Create repository' button enable hoyni.")
            human_think(page, 2.0, 4.5, reason="Create repository click korar age ekbar dekhe nicchi")
            human_pause(0.45, 0.95)
            human_mouse_click(page, create_btn.first, reason="'Create repository' click korchi")
            log(
                "[repo] Create repository clicked; page load hote ektu somoy dicchi "
                "(human-like settle wait)..."
            )
            time.sleep(random.uniform(3.0, 5.0) if HUMAN_LIKE_SPEED else 1.5)
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"
            log(f"[repo] attempt {create_attempt} form/submit error: {last_err}")
            exists, repo_url = wait_for_repo_exists(
                page, username, repo_name, timeout=20, interval=3
            )
            if exists:
                log(f"[repo] repository ready (verified): {repo_url}")
                return repo_url
            time.sleep(2)
            continue

        # After click GitHub may keep URL as /new for a moment, show a 404, or
        # show "You can't perform that action at this time." even though the
        # repository is created. Watch the page for up to 30s, then ALWAYS poll
        # the repo URL before deciding to retry.
        t0 = time.time()
        click_error = ""
        created_detected = False
        while time.time() - t0 < 30:
            time.sleep(1.5)
            try:
                title = safe_title(page).lower()
                body_low = safe_body_text(page, 1800).lower()
                url_now = (page.url or "").lower()
            except Exception:
                continue
            if (
                "initial commit" in body_low
                or "repository files navigation" in body_low
                or (repo_name.lower() in title and "new repository" not in title)
            ):
                created_detected = True
                log("[repo] creation page/content dekhacche.")
                break
            if (
                "already exists on this account" in body_low
                or "name already exists" in body_low
            ):
                click_error = "repository name already exists"
                break
            if (
                "page not found" in body_low[:800]
                or title.strip() == "404"
                or "chrome-error" in url_now
                or "can\u2019t perform that action" in body_low
                or "can't perform that action" in body_low
            ):
                click_error = click_error or "GitHub 404 / error page after submit"
                break
            err = login_flash_error(page)
            if err:
                click_error = err[:200]
                break

        log(
            f"[repo] after submit inspect: created_detected={created_detected}, "
            f"error={click_error!r}"
        )

        # Prothome 404 / "You can't perform that action" ashle page refresh
        # kore dekhi — manual-e refresh korlei thik hoy, tai same eta kori.
        if click_error and not created_detected:
            log(
                f"[repo] page-e '{click_error}' dekhacche; page refresh kore dekchi "
                "(prothom 404/error refresh-e fix hoy)..."
            )
            human_pause(0.8, 1.8)
            try:
                now_url = page.url or ""
                if repo_name.lower() in now_url.lower() and "/new" not in now_url.lower():
                    page.reload(wait_until="domcontentloaded", timeout=60000)
                else:
                    page.goto(repo_url, wait_until="domcontentloaded", timeout=60000)
                log(f"[repo] refresh kora holo -> {page.url}")
            except Exception as e:
                log(f"[repo] refresh warning: {e}")
            time.sleep(1.5)
            # Refresh-er por o 404/error thakle arekbar reload
            if "404" in (click_error or "") or "error" in (click_error or "").lower() or "action" in (click_error or "").lower():
                try:
                    body_now = safe_body_text(page, 1200).lower()
                    title_now = safe_title(page).lower()
                    if (
                        "page not found" in body_now[:600]
                        or title_now.strip() == "404"
                        or "can't perform that action" in body_now
                        or "can\u2019t perform that action" in body_now
                    ):
                        human_pause(0.8, 1.6)
                        page.reload(wait_until="domcontentloaded", timeout=60000)
                        time.sleep(1.5)
                        log(f"[repo] 2nd refresh kora holo -> {page.url}")
                except Exception as e:
                    log(f"[repo] 2nd refresh warning: {e}")

        exists, repo_url = wait_for_repo_exists(
            page, username, repo_name, timeout=50, interval=3
        )
        if exists:
            if click_error and not created_detected:
                log(
                    f"[repo] NOTE: page-e '{click_error}' dekhacchilo, kintu repo URL "
                    "check kore repo created verify kora holo."
                )
            elif click_error:
                log(
                    f"[repo] NOTE: page-e '{click_error}' dekhacchilo, kintu repo exists verified."
                )
            log(f"[repo] repository created and verified: {repo_url}")
            return repo_url

        last_err = click_error or "repo URL check failed"
        log(
            f"[repo] attempt {create_attempt}/3 failed: {last_err}; abar try korbo..."
        )
        time.sleep(2)

    raise RuntimeError(
        f"Repository create hoyni (3 attempt-er poreo). Last error: {last_err}"
    )


def file_exists_in_repo(page, username, repo_name, filename):
    blob_url = f"https://github.com/{username}/{repo_name}/blob/main/{filename}"
    try:
        resp = page.goto(blob_url, wait_until="domcontentloaded", timeout=60000)
        time.sleep(1.2)
        status = resp.status if resp is not None else 0
        title = safe_title(page).lower()
        body_low = safe_body_text(page, 1500).lower()
        if status == 404 or "page not found" in title:
            return False
        if "page not found" in body_low[:500] and filename.lower() not in title:
            return False
        return status == 200 and filename.lower() in (title + " " + body_low[:2000])
    except Exception as e:
        log(f"[file] existence check error: {e}")
        return False


def read_editor_code(page):
    """Read the exact text currently inside GitHub's CodeMirror editor."""
    try:
        lines = page.evaluate(
            """() => {
                const lines = Array.from(document.querySelectorAll('.cm-content .cm-line'));
                return lines.map(el => (el.textContent || '')
                    .replace(/\\u200b/g, '')
                    .replace(/\\u00a0/g, ' '));
            }"""
        )
        if isinstance(lines, list) and lines:
            return "\n".join(lines)
    except Exception:
        pass
    try:
        return page.locator(".cm-content").first.inner_text()
    except Exception:
        return ""


def read_repo_file_raw(page, username, repo_name, filename, branch="main"):
    """Read the committed file content from GitHub (raw). Returns text or None."""
    repo_url = f"https://github.com/{username}/{repo_name}"
    raw_url = f"{repo_url}/raw/refs/heads/{branch}/{filename}"
    try:
        resp = page.request.get(raw_url, timeout=30000)
        if resp.ok:
            return resp.text()
        log(f"[file] raw content request status: {resp.status}")
    except Exception as e:
        log(f"[file] raw content request warning: {e}")
    # Fallback: open the raw URL in the page and read body text
    try:
        r = page.goto(raw_url, wait_until="domcontentloaded", timeout=60000)
        time.sleep(0.6)
        if r is not None and r.status == 200:
            return page.locator("body").inner_text(timeout=5000)
    except Exception as e:
        log(f"[file] raw content navigation warning: {e}")
    return None


def verify_repo_file_content(page, username, repo_name, filename, expected_code):
    """Double-check that the committed file in the repo matches expected_code."""
    raw = read_repo_file_raw(page, username, repo_name, filename)
    if raw is None:
        log(f"[verify] repo file content ({filename}): raw content pawa jayni.")
        return False
    if normalize_text_block(raw) == normalize_text_block(expected_code):
        log(
            f"[verify] repo file content ({filename}): OK -> "
            f"{len(expected_code.splitlines())} lines match"
        )
        return True
    log(
        f"[verify] repo file content ({filename}): MISMATCH "
        "(repo content expected code-er sathe milche na)."
    )
    raw_lines = normalize_text_block(raw).split("\n")
    exp_lines = normalize_text_block(expected_code).split("\n")
    for i in range(max(len(raw_lines), len(exp_lines))):
        a = raw_lines[i] if i < len(raw_lines) else "<missing>"
        b = exp_lines[i] if i < len(exp_lines) else "<missing>"
        if a != b:
            log(f"[verify] first diff at line {i + 1}: repo={a!r} expected={b!r}")
            break
    return False


PRC_BUTTON_LABEL_CLASS = "prc-Button-Label-FWkx3"
CREATE_NEW_FILE_LINK_CLASS = "prc-Link-Link-9ZwDx"


def _find_create_new_file_link(page, timeout=25):
    """Repo page-e 'Create a new file' link khuje ber kore (class prc-Link-Link-9ZwDx)."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        for sel in (
            f'a.{CREATE_NEW_FILE_LINK_CLASS}[href*="/new/"]',
            f'a.{CREATE_NEW_FILE_LINK_CLASS}:has-text("new file")',
            f'a.{CREATE_NEW_FILE_LINK_CLASS}:has-text("New file")',
            'a[href$="/new/main"]',
            'a[href*="/new/"]:has-text("new file")',
        ):
            try:
                loc = page.locator(sel)
                for i in range(min(loc.count(), 8)):
                    el = loc.nth(i)
                    try:
                        if el.is_visible():
                            return el
                    except Exception:
                        continue
            except Exception:
                continue
        try:
            loc = page.get_by_role(
                "link", name=re.compile(r"creat(e|ing)\s+a\s+new\s+file", re.I)
            )
            for i in range(min(loc.count(), 6)):
                try:
                    if loc.nth(i).is_visible():
                        return loc.nth(i)
                except Exception:
                    continue
        except Exception:
            pass
        time.sleep(1)
    return None


def _find_prc_button(page, text_regex, root=None):
    """`prc-Button-Label-FWkx3` class (ba fallback role button) diye button khuje dey."""
    scope = root if root is not None else page
    try:
        labels = scope.locator(f".{PRC_BUTTON_LABEL_CLASS}")
        for i in range(min(labels.count(), 15)):
            el = labels.nth(i)
            try:
                if not el.is_visible():
                    continue
                txt = (el.inner_text() or "").strip()
                if not re.search(text_regex, txt, re.I):
                    continue
                btn = el.locator("xpath=ancestor-or-self::button[1]")
                if btn.count():
                    try:
                        if btn.first.is_visible():
                            return btn.first
                    except Exception:
                        pass
                return el
            except Exception:
                continue
    except Exception:
        pass
    try:
        cand = scope.get_by_role("button", name=re.compile(text_regex, re.I))
        for i in range(min(cand.count(), 10)):
            el = cand.nth(i)
            try:
                if el.is_visible():
                    return el
            except Exception:
                continue
    except Exception:
        pass
    return None


def create_file_via_editor(page, username, repo_name, filename, code, commit_message):
    """Create a file by writing code in GitHub's web editor (no file upload).

    Flow:
      1. Repo page -> click "Create a new file" (class prc-Link-Link-9ZwDx)
      2. Filename field-e name likhi (e.g. python.py)
      3. Code section-e code likhi
      4. "Commit changes..." button (class prc-Button-Label-FWkx3) click
      5. Kichu second wait -> dialog box -> abar same class-er button click
      6. Committed file content raw check kore verify kori.
    """
    repo_url = f"https://github.com/{username}/{repo_name}"
    new_file_url = f"{repo_url}/new/main"
    expected_norm = normalize_text_block(code)

    # 1) Repo page-e giye "Create a new file" link click korbo
    human_think(page, 1.2, 2.8, reason="repository page e giye 'Create a new file' click korbo")
    try:
        cur_url = (page.url or "").rstrip("/")
        if not cur_url.endswith(f"/{username}/{repo_name}"):
            log(f"[file] repository page open korchi ({repo_url})...")
            page.goto(repo_url, wait_until="domcontentloaded", timeout=60000)
            time.sleep(1.5)
    except Exception as e:
        log(f"[file] repo page goto warning: {e}")

    log("[file] repo page-e 'Create a new file' link khujchi...")
    new_file_link = _find_create_new_file_link(page, timeout=25)
    if new_file_link is not None:
        human_think(page, 0.8, 2.0, reason="'Create a new file' link click korbo")
        human_pause(0.45, 0.9)
        human_mouse_click(page, new_file_link, reason="'Create a new file' link click korchi")
        log("[file] 'Create a new file' link click kora holo; notun page load-er wait korchi...")
        t0 = time.time()
        while time.time() - t0 < 30:
            try:
                if "/new/" in (page.url or ""):
                    break
            except Exception:
                pass
            time.sleep(1)
    else:
        log("[file] 'Create a new file' link pawa jayni; direct new-file URL e jacchi...")
        page.goto(new_file_url, wait_until="domcontentloaded", timeout=60000)
    time.sleep(random.uniform(1.5, 2.5))

    name_in = page.locator(
        'input[aria-label="File name"], input[placeholder="Name your file..."], '
        'input[placeholder*="file name" i], input[aria-label*="file name" i]'
    ).first
    try:
        name_in.wait_for(state="visible", timeout=25000)
    except Exception:
        raise RuntimeError("GitHub new-file editor load hoyni.")
    human_look_around(page, 1.2, 2.8, reason="new file editor dekhe nicchi")

    # 1) File name: fill + verify (slowly)
    human_think(page, 0.8, 2.0, reason="file name bhabchi")
    verify_input_value(
        page,
        name_in,
        filename,
        "file name",
        delay=max(THINK_TYPE_MIN_DELAY_MS, 85),
        attempts=3,
    )
    time.sleep(0.3)
    human_think(page, 0.8, 2.0, reason="file name thik holo kina dekhchi")

    editor = page.locator(".cm-content").first
    try:
        editor.wait_for(state="visible", timeout=15000)
    except Exception:
        raise RuntimeError("Code editor (.cm-content) pawa jayni.")

    text_to_insert = code if code.endswith("\n") else code + "\n"
    human_think(page, 1.4, 3.2, reason="code lekha shuru korar age chinta korchi")

    def insert_code():
        editor.click(timeout=8000)
        time.sleep(0.3)
        page.keyboard.press("Control+A")
        page.keyboard.press("Backspace")
        page.keyboard.insert_text(text_to_insert)
        time.sleep(1.0)

    # 2) Code: insert + verify exact editor content (retry if mismatch)
    code_ok = False
    for attempt in range(1, 4):
        insert_code()
        typed = read_editor_code(page)
        if normalize_text_block(typed) == expected_norm:
            log(
                f"[verify] editor code content: OK -> {filename} "
                f"({len(expected_norm.splitlines())} lines match)"
            )
            code_ok = True
            break
        log(
            f"[verify] editor code content: MISMATCH on attempt {attempt} "
            f"(expected {len(expected_norm.splitlines())} lines, "
            f"got {len(normalize_text_block(typed).splitlines())} lines). Abar insert korchi..."
        )
        time.sleep(0.5)
    if not code_ok:
        raise RuntimeError("Code editor-e sothik code insert/verify kora jayni.")
    log(f"[file] editor-e {filename} lekha shesh ({len(code.splitlines())} lines).")
    human_think(page, 1.0, 2.4, reason="lekha code-ta ekbar pore dekhchi")

    # Re-check filename still correct after editing
    if not verify_field_equals(page, name_in, filename, "file name re-check"):
        verify_input_value(page, name_in, filename, "file name", delay=70, attempts=2)

    # 3) "Commit changes..." button (class prc-Button-Label-FWkx3) click
    human_think(page, 1.2, 2.8, reason="commit korar age code abar dekhe nicchi")
    open_btn = None
    t0 = time.time()
    while time.time() - t0 < 20:
        open_btn = _find_prc_button(page, r"Commit\s+changes")
        if open_btn is not None:
            try:
                if open_btn.is_enabled():
                    break
            except Exception:
                pass
        open_btn = None
        time.sleep(0.5)
    if open_btn is None:
        raise RuntimeError(
            f"'Commit changes...' button (class {PRC_BUTTON_LABEL_CLASS}) pawa/ready hoyni."
        )
    human_pause(0.45, 0.9)
    human_mouse_click(page, open_btn, reason="'Commit changes...' click korchi")
    log("[file] 'Commit changes...' click kora holo; dialog box-er jonno wait korchi...")

    # 4) Kichu second wait kore dialog box -> abar same class-er button click
    dlg_wait = random.uniform(2.0, 3.5) if HUMAN_LIKE_SPEED else 1.0
    log(f"[file] dialog ashar jonno ektu wait korchi (~{dlg_wait:.1f}s)...")
    time.sleep(dlg_wait)
    dialog = page.locator('[role="dialog"]').last
    try:
        dialog.wait_for(state="visible", timeout=15000)
    except Exception:
        raise RuntimeError("Commit dialog box open hoyni.")
    log("[verify] commit dialog box visible: OK")
    human_think(page, 1.0, 2.2, reason="dialog box dekhe nicchi; abar Commit changes click korbo")

    commit_btn = _find_prc_button(page, r"Commit\s+changes", root=dialog)
    if commit_btn is None:
        # Last fallback: dialog-er moddhe visible class label
        try:
            labels = dialog.locator(f".{PRC_BUTTON_LABEL_CLASS}")
            if labels.count() and labels.last.is_visible():
                commit_btn = labels.last
        except Exception:
            pass
    if commit_btn is None:
        raise RuntimeError(
            f"Commit dialog-er button (class {PRC_BUTTON_LABEL_CLASS}) pawa jayni."
        )
    human_pause(0.45, 0.9)
    human_mouse_click(page, commit_btn, reason="dialog-er 'Commit changes' click korchi")
    log("[file] dialog-er 'Commit changes' click kora holo; commit confirmation-er jonno wait korchi...")

    t0 = time.time()
    committed = False
    while time.time() - t0 < 45:
        time.sleep(1)
        try:
            url = page.url or ""
            title = safe_title(page).lower()
        except Exception:
            continue
        if "chrome-error" in url:
            raise RuntimeError("File commit-er somoy browser error page esheche.")
        if "/new/" not in url and "github.com" in url:
            if (
                filename.lower() in title
                or "tree/main" in url
                or url.rstrip("/") == repo_url.rstrip("/")
            ):
                committed = True
                break
        body_low = safe_body_text(page, 1200).lower()
        if (
            "a file with this name already exists" in body_low
            or "commit failed" in body_low
        ):
            raise RuntimeError("File commit fail koreche (already exists / validation error).")

    blob_url = f"{repo_url}/blob/main/{filename}"
    if not committed and not file_exists_in_repo(page, username, repo_name, filename):
        raise RuntimeError("File commit confirmation pawa jayni.")

    # 4) Final double-check: file visible in repo AND content exactly matches
    time.sleep(1)
    if not file_exists_in_repo(page, username, repo_name, filename):
        raise RuntimeError(f"{filename} commit-er por repo-te visible hocche na.")
    if not verify_repo_file_content(page, username, repo_name, filename, code):
        raise RuntimeError(
            f"{filename} commit-er por repo file content expected code-er sathe milche na."
        )

    # Leave the browser on the committed file page
    try:
        page.goto(blob_url, wait_until="domcontentloaded", timeout=60000)
        time.sleep(1.0)
        log(f"[verify] committed file page loaded: {page.url}")
    except Exception as e:
        log(f"[file] blob page open warning: {e}")
    log(f"[file] {filename} GitHub web editor-e likhe commit kora hoyeche: {blob_url}")
    return blob_url


def start_jupyter_codespace(page, context):
    """Open github.com/codespaces, click 'Use this template' on Jupyter Notebook,
    wait for the new codespace template to be running. Returns (full_name, cs_page)."""
    page.bring_to_front()
    log("[codespace] https://github.com/codespaces open korchi...")
    page.goto("https://github.com/codespaces", wait_until="domcontentloaded", timeout=60000)
    human_look_around(page, 1.2, 2.6, reason="codespaces page dekhe nicchi")

    template_link_sel = f'a[href="{CODESPACE_TEMPLATE_REPO_URL}"]'
    card = page.locator("li", has=page.locator(template_link_sel))
    t0 = time.time()
    while time.time() - t0 < 30:
        try:
            if (
                card.count() > 0
                and card.first.get_by_role("button", name="Use this template", exact=True).count() > 0
            ):
                break
        except Exception:
            pass
        time.sleep(1)
    if card.count() == 0:
        raise RuntimeError("Codespaces page-e 'Jupyter Notebook' template card pawa jayni.")

    card_text = re.sub(r"\s+", " ", card.first.inner_text(timeout=3000) or "")
    if "jupyter notebook" not in card_text.lower():
        raise RuntimeError("Jupyter Notebook template card verify kora jayni.")
    log("[verify] Jupyter Notebook template card: OK")

    btn = card.first.get_by_role("button", name="Use this template", exact=True)
    if not btn.count() or not btn.first.is_visible() or not btn.first.is_enabled():
        raise RuntimeError("Jupyter Notebook template-er 'Use this template' button ready na.")

    log("[codespace] Jupyter Notebook template-er 'Use this template' click korchi...")
    human_pause(0.45, 0.9)
    with context.expect_page(timeout=45000) as new_info:
        human_mouse_click(page, btn.first, reason="Jupyter template 'Use this template' click korchi")
    cs_page = new_info.value
    try:
        log(f"[codespace] notun tab khulche: {cs_page.url or '(loading)'}")
    except Exception:
        pass

    full_name = None
    started = False
    stopped_early = False
    last_log = -999
    t0 = time.time()
    while time.time() - t0 < CODESPACE_START_TIMEOUT:
        time.sleep(2)
        try:
            if cs_page.is_closed():
                raise RuntimeError(
                    "Codespace tab bondho hoye gyeche; codespace create/start fail hote pare."
                )
        except AttributeError:
            pass
        try:
            url = cs_page.url or ""
            title = cs_page.title() or ""
        except Exception:
            url, title = "", ""
        elapsed = int(time.time() - t0)
        m = re.match(r"https://([a-z0-9-]+)\.github\.dev(?:/|$)", url, re.I)
        if m:
            full_name = m.group(1)
        body = safe_body_text(cs_page, 1000)
        low = (title + " " + body).lower()

        if elapsed - last_log >= 10:
            log(f"[codespace] template starting... {elapsed}s | {url[:100]} | {title[:70]}")
            last_log = elapsed

        if (
            any(
                k in low
                for k in (
                    "failed to create",
                    "unable to create",
                    "codespace creation failed",
                    "error creating codespace",
                    "codespace limit",
                    "reached your codespace",
                    "can't perform that action",
                    "can\u2019t perform that action",
                    "you can\u2019t perform that action",
                    "you can't perform that action",
                )
            )
        ):
            raise RuntimeError(
                f"Codespace create/start failed: {(title + ' ' + body[:220]).strip()[:240]}"
            )

        # New tab stuck on github.com/codespaces without navigating to github.dev
        if not m and elapsed >= 20 and "github.com/codespaces" in url:
            excerpt = re.sub(r"\s+", " ", body)[:220]
            raise RuntimeError(
                "Codespace template tab github.dev e navigate koreni "
                f"(create blocked/failed hote pare). Page: {excerpt!r}"
            )

        if m:
            # Codespace tab says stopped/error (?autoStart=false): don't hang.
            if (
                "autostart=false" in url.lower()
                or "codespace is stopped" in low
                or "something unexpected went wrong" in low
                or "restart codespace" in low
            ):
                stopped_early = True
                log(
                    "[codespace] template tab-e codespace stopped/error dekhacche; "
                    "restart na kore ekhoni https://github.com/codespaces e giye "
                    "status verify/stop korbo."
                )
                break

            # As soon as the Jupyter/VS Code web UI has loaded, the template is
            # started enough -> stop waiting and go to https://github.com/codespaces
            # to stop the codespace from there.
            if (
                "visual studio code" in title.lower()
                or "codespaces-jupyter" in title.lower()
                or re.search(r"\[codespaces:\s*[^\]]+\]", title, re.I)
                or "explorer" in low
            ):
                started = True
                log(f"[verify] Jupyter template started (VS Code web UI loaded): {full_name}")
                break

    if stopped_early and full_name:
        log(
            f"[codespace] template VS Code ready na hoyei stopped hoye gyeche ({full_name}); "
            "https://github.com/codespaces page theke status verify/stop kore continue korbo."
        )
        return full_name, cs_page

    if not started or not full_name:
        try:
            log(f"[codespace] last url: {cs_page.url} | title: {safe_title(cs_page)}")
            log(
                "[codespace] last body: "
                + re.sub(r"\s+", " ", safe_body_text(cs_page, 2000))[:400]
            )
        except Exception:
            pass
        raise RuntimeError("Jupyter Notebook codespace run/ready hoyni (timeout).")

    # Give the started template 3 seconds, then go stop it via /codespaces
    time.sleep(3)
    started_url = ""
    try:
        started_url = cs_page.url
    except Exception:
        pass
    log(
        f"[codespace] Jupyter Notebook template started: {full_name} | tab: {started_url} | "
        "ekhon https://github.com/codespaces e giye stop korbo."
    )
    return full_name, cs_page


def stop_codespace(page, full_name, cs_page=None):
    """Go back to https://github.com/codespaces and stop the given codespace."""
    page.bring_to_front()
    log(f"[codespace] abar https://github.com/codespaces e giye '{full_name}' stop korchi...")

    link_sel = f'a[href="/codespaces/{full_name}"]'
    row_xpath = (
        "xpath=ancestor::div[contains(concat(' ', normalize-space(@class), ' '), "
        "' Box-row ')][1]"
    )
    row = None
    found_at = time.time()
    while time.time() - found_at < 45:
        try:
            page.goto("https://github.com/codespaces", wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            log(f"[codespace] list page warning: {e}")
        time.sleep(2)
        link = page.locator(link_sel)
        if link.count() > 0:
            try:
                candidate = link.first.locator(row_xpath)
                if candidate.count() > 0:
                    row = candidate.first
                    break
            except Exception:
                pass
        time.sleep(2)

    if row is None:
        raise RuntimeError(f"Codespaces list-e '{full_name}' row pawa jayni.")

    row_text = re.sub(r"\s+", " ", row.inner_text(timeout=3000) or "")
    log(f"[codespace] row found: {row_text[:170]}")
    if "codespaces-jupyter" in row_text.lower():
        log("[verify] row belongs to Jupyter Notebook template (github/codespaces-jupyter): OK")
    else:
        log(
            "[verify] row-e 'codespaces-jupyter' label dhora porlo na; "
            "codespace name diye continue korchi."
        )

    form = row.locator(f'form[action="/codespaces/{full_name}/suspend"]')
    if not form.count():
        form = page.locator(f'form[action="/codespaces/{full_name}/suspend"]')
    if not form.count():
        low0 = row_text.lower()
        running_words = (
            "active",
            "starting",
            "provisioning",
            "queued",
            "rebuilding",
            "creating",
            "available",
        )
        if any(w in low0 for w in running_words):
            raise RuntimeError(
                f"'{full_name}' er jonno 'Stop codespace' (suspend) form pawa jayni "
                f"(status: {row_text[:120]})."
            )
        log(f"[verify] codespace already stopped (row-e Active/Starting nei): {full_name}")
        if cs_page is not None:
            try:
                cs_page.close()
            except Exception:
                pass
        return True

    log("[codespace] 'Stop codespace' action trigger korchi...")
    human_pause(0.4, 0.9)
    try:
        form.first.evaluate("f => f.requestSubmit()")
    except Exception as e:
        log(f"[codespace] requestSubmit failed ({e}); submit button click try korchi...")
        sub = form.first.locator('button[type="submit"]')
        if not sub.count():
            raise
        sub.first.evaluate("b => b.click()")

    # Close the codespace dev tab so it cannot try to reconnect and wake it up
    if cs_page is not None:
        try:
            cs_page.close()
            log("[codespace] template-er github.dev tab bondho kora holo.")
        except Exception:
            pass

    # Double-check after reload: row must still exist but must NOT be active
    t0 = time.time()
    stopped = False
    last_row_text = ""
    while time.time() - t0 < CODESPACE_STOP_TIMEOUT:
        time.sleep(3)
        try:
            page.goto("https://github.com/codespaces", wait_until="domcontentloaded", timeout=60000)
            time.sleep(2)
            link = page.locator(link_sel)
            if not link.count():
                last_row_text = "(row nei)"
                continue
            r = link.first.locator(row_xpath)
            if not r.count():
                last_row_text = "(row container nei)"
                continue
            last_row_text = re.sub(r"\s+", " ", r.first.inner_text(timeout=3000) or "")
            low = last_row_text.lower()
            running = (
                "active",
                "starting",
                "stopping",
                "provisioning",
                "queued",
                "rebuilding",
                "creating",
            )
            stopped_marker = (
                "last used" in low or "stopped" in low or "start codespace" in low
            )
            if not any(w in low for w in running) and stopped_marker:
                stopped = True
                break
            log(f"[codespace] ekhono active/starting dekhacche; abar check korchi... ({last_row_text[:100]})")
        except Exception as e:
            log(f"[codespace] stop check warning: {e}")

    if not stopped:
        raise RuntimeError(
            f"Codespace '{full_name}' stop verify kora jayni (row: {last_row_text[:160]})"
        )
    log(f"[verify] Jupyter codespace stopped: OK -> {full_name} (row: {last_row_text[:140]})")
    return True


def read_token_records(path=None):
    """Read saved token lines: email | username | token | note | created_at."""
    p = Path(path or TOKEN_FILE)
    records = []
    try:
        if not p.is_file():
            return records
        for raw in p.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = [x.strip() for x in line.split("|")]
            if len(parts) >= 3 and parts[2].startswith("ghp_"):
                records.append(
                    {
                        "email": parts[0],
                        "username": parts[1],
                        "token": parts[2],
                        "note": parts[3] if len(parts) > 3 else "",
                        "created_at": parts[4] if len(parts) > 4 else "",
                    }
                )
    except Exception as e:
        log(f"[token] token file read warning: {e}")
    return records


def find_saved_token(email, username=None):
    matches = [
        r for r in read_token_records() if r["email"].lower() == str(email).lower()
    ]
    if username:
        same_user = [
            r for r in matches if r["username"].lower() == str(username).lower()
        ]
        if same_user:
            matches = same_user
    return matches[-1] if matches else None


def append_token_record(email, username, token, note, created_at=None):
    p = Path(TOKEN_FILE)
    created_at = created_at or time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        if not p.is_file() or p.stat().st_size == 0:
            p.write_text(
                "# GitHub classic personal access tokens (scope: codespace, expiration: No expiration)\n"
                "# email | username | token | note | created_at\n",
                encoding="utf-8",
            )
        with p.open("a", encoding="utf-8") as f:
            f.write(f"{email} | {username} | {token} | {note} | {created_at}\n")
        log(f"[token] token saved -> {p} ({email}) [token value hidden]")
    except Exception as e:
        raise RuntimeError(f"Token file-e save kora jayni: {e}")


def verify_github_token(token, username=None):
    """Double-check a token via GitHub API: valid, login matches, codespace scope."""
    try:
        req = urllib.request.Request(
            "https://api.github.com/user",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "codespace-token-check",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            status = resp.status
            scopes = (resp.headers.get("x-oauth-scopes") or "").lower()
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        login = str(data.get("login") or "")
        scope_set = {s.strip() for s in scopes.split(",") if s.strip()}
        ok_login = (not username) or login.lower() == str(username).lower()
        ok_scope = (TOKEN_SCOPE in scope_set) or (
            (TOKEN_SCOPE + ":secrets") in scope_set
        )
        if status == 200 and ok_login and ok_scope:
            log(
                f"[verify] token API check: OK -> login={login}, "
                f"scopes={sorted(scope_set)}"
            )
            return True, f"login={login}, scopes={sorted(scope_set)}"
        detail = f"status={status}, login={login}, scopes={sorted(scope_set)}"
        log(f"[verify] token API check: FAILED -> {detail}")
        return False, detail
    except Exception as e:
        log(f"[verify] token API check error: {e}")
        return False, str(e)


def generate_codespace_token(page, email, username):
    """After stopping codespace: generate a classic token with only 'codespace'
    scope and 'No expiration', save it to TOKEN_FILE and double-check it."""
    existing = find_saved_token(email, username)
    if existing and not ALWAYS_GENERATE_NEW_TOKEN:
        ok, detail = verify_github_token(existing["token"], username)
        if ok:
            log(
                f"[token] saved token already ache ({TOKEN_FILE.name}) ebong API check pass; "
                "notun token generate korchi na."
            )
            return existing
        log(f"[token] saved token API check fail ({detail}); notun token generate korchi...")

    page.bring_to_front()
    human_think(page, 1.2, 2.8, reason="token settings page e jaoar age ektu rest nicchi")
    log("[token] avatar menu diye token settings page open korchi...")
    goto_token_settings_like_human(page)
    note_in = page.locator("#oauth_access_description")
    try:
        note_in.wait_for(state="visible", timeout=20000)
    except Exception:
        raise RuntimeError("Classic token form load hoyni (login session check korun).")
    human_look_around(page, 1.2, 2.6, reason="token form-ta dekhe nicchi")

    note = f"{TOKEN_NOTE_PREFIX}-{username[:13]}-{time.strftime('%m%d%H%M%S')}"[:40]
    # 1) Note: fill + verify (slower human-like typing; pore ektu dekhe neowa)
    verify_input_value(
        page, note_in, note, "token note", delay=random.randint(22, 46), attempts=3
    )
    human_varied_break(
        page,
        TOKEN_FORM_SHORT_BUCKETS,
        reason="token note lekha shesh; form-ta ektu dekhe nicchi",
        hover_selectors=("#oauth_access_description",),
    )

    # 2) Expiration: No expiration (select from menu + verify)
    exp_ok = False
    for attempt in range(1, 4):
        try:
            b_no = page.get_by_role("button", name=TOKEN_EXPIRATION_LABEL, exact=True)
            if b_no.count() and b_no.first.is_visible():
                exp_ok = True
                break
            exp_btn = None
            btns = page.locator("#token-expiration button, #expiration-label + dd button")
            for i in range(btns.count()):
                el = btns.nth(i)
                if el.is_visible():
                    exp_btn = el
                    break
            if exp_btn is None:
                cand = page.get_by_role(
                    "button", name=re.compile(r"days|No expiration|Custom", re.I)
                )
                for i in range(cand.count()):
                    if cand.nth(i).is_visible():
                        exp_btn = cand.nth(i)
                        break
            if exp_btn is None:
                raise RuntimeError("Expiration button pawa jayni.")
            exp_btn.click(timeout=5000)
            time.sleep(0.6)
            item = page.get_by_role("menuitemradio", name=TOKEN_EXPIRATION_LABEL, exact=True)
            if item.count() == 0:
                item = page.get_by_text(TOKEN_EXPIRATION_LABEL, exact=True)
            target = None
            for i in range(item.count()):
                if item.nth(i).is_visible():
                    target = item.nth(i)
                    break
            if target is None:
                raise RuntimeError("'No expiration' option pawa jayni.")
            target.click(timeout=5000)
            time.sleep(0.8)
        except Exception as e:
            log(f"[token] expiration set attempt {attempt} problem: {e}")
            time.sleep(0.5)
    if not exp_ok:
        b_no = page.get_by_role("button", name=TOKEN_EXPIRATION_LABEL, exact=True)
        exp_ok = b_no.count() > 0 and b_no.first.is_visible()
    if not exp_ok:
        raise RuntimeError("Expiration 'No expiration' set/verify kora jayni.")
    log(f"[verify] token expiration: OK -> {TOKEN_EXPIRATION_LABEL}")
    human_pause(0.8, 1.9)

    # 3) Scopes: only 'codespace'. GitHub may auto-check & disable 'codespace:secrets'.
    boxes = page.locator('input[name="oauth_access[scopes][]"]')
    scope_ok = False
    checked_values = []
    for attempt in range(1, 4):
        try:
            for i in range(boxes.count()):
                cb = boxes.nth(i)
                try:
                    val = cb.get_attribute("value")
                    if val == TOKEN_SCOPE:
                        if not cb.is_checked():
                            cb.check(timeout=5000)
                    elif val == TOKEN_SCOPE + ":secrets":
                        continue  # auto-selected/disabled by codespace scope
                    else:
                        if cb.is_checked() and cb.is_enabled():
                            cb.uncheck(timeout=5000)
                except Exception:
                    continue
            checked = page.evaluate(
                """() => Array.from(document.querySelectorAll('input[name="oauth_access[scopes][]"]'))
                    .filter(c => c.checked)
                    .map(c => c.value)"""
            )
            checked_values = list(checked)
            allowed = {TOKEN_SCOPE, TOKEN_SCOPE + ":secrets"}
            if TOKEN_SCOPE in checked_values and set(checked_values).issubset(allowed):
                extras = [v for v in checked_values if v != TOKEN_SCOPE]
                log(
                    f"[verify] token scopes: OK -> {TOKEN_SCOPE}"
                    + (f" (+ auto: {', '.join(extras)})" if extras else "")
                )
                scope_ok = True
                break
            log(f"[verify] token scopes mismatch: {checked_values}; abar set korchi...")
        except Exception as e:
            log(f"[token] scope set attempt {attempt} error: {e}")
        time.sleep(0.5)
    if not scope_ok:
        raise RuntimeError(
            f"Token scope '{TOKEN_SCOPE}' set/verify kora jayni (checked: {checked_values})."
        )
    human_varied_break(
        page,
        TOKEN_SCOPES_SHORT_BUCKETS,
        reason="scopes set kora shesh; form-ta ekbar dekhe nicchi",
        hover_selectors=(
            'input[name="oauth_access[scopes][]"]',
            "#oauth_access_description",
        ),
    )

    # 4) Final pre-submit verification (note + No expiration + codespace only)
    ok_note = verify_field_equals(page, note_in, note, "token note re-check")
    b_no = page.get_by_role("button", name=TOKEN_EXPIRATION_LABEL, exact=True)
    ok_exp = b_no.count() > 0 and b_no.first.is_visible()
    codespace_cb = page.locator(
        f'input[name="oauth_access[scopes][]"][value="{TOKEN_SCOPE}"]'
    )
    ok_scope = codespace_cb.count() > 0 and codespace_cb.first.is_checked()
    if not (ok_note and ok_exp and ok_scope):
        raise RuntimeError(
            "Token form pre-submit verification failed "
            f"(note={ok_note}, expiration={ok_exp}, scope={ok_scope})."
        )
    log("[verify] token form before submit: OK (note + No expiration + codespace scope)")

    gen = page.get_by_role("button", name="Generate token", exact=True)
    if not gen.count() or not gen.first.is_visible() or not gen.first.is_enabled():
        raise RuntimeError("'Generate token' button ready na.")
    human_varied_break(
        page,
        TOKEN_SUBMIT_REVIEW_BUCKETS,
        reason="Generate token click korar age form-ta abar dekhe nicchi",
        hover_selectors=("#oauth_access_description", "#token-expiration"),
    )
    human_pause(0.45, 0.95)
    human_mouse_click(page, gen.first, reason="'Generate token' click korchi")
    log("[token] Generate token clicked; token capture-er jonno wait korchi...")

    # 5) Capture the token value (shown only once)
    token = None
    t0 = time.time()
    while time.time() - t0 < TOKEN_GENERATE_TIMEOUT:
        time.sleep(1)
        try:
            code_el = page.locator("#new-oauth-token")
            if code_el.count():
                cand = (code_el.first.inner_text(timeout=1500) or "").strip()
                if re.fullmatch(r"ghp_[A-Za-z0-9]{20,}", cand):
                    token = cand
                    break
            content = page.content()
            m = re.search(r"ghp_[A-Za-z0-9]{20,}", content)
            if m:
                token = m.group(0)
                break
            err = login_flash_error(page)
            if err and ("error" in err.lower() or "fail" in err.lower()):
                raise RuntimeError(f"Token generate error: {err[:200]}")
        except RuntimeError:
            raise
        except Exception:
            continue
    if not token:
        raise RuntimeError("Token value capture kora jayni (Generate token fail ba page change).")
    log(f"[verify] token captured: OK -> {token[:4]}... ({len(token)} chars, value hidden)")

    created_at = time.strftime("%Y-%m-%d %H:%M:%S")
    append_token_record(email, username, token, note, created_at)

    # 6) Double-check via GitHub API (valid, correct login, codespace scope)
    ok_api, detail = verify_github_token(token, username)
    if not ok_api:
        raise RuntimeError(f"Generated token API verification failed: {detail}")

    # 7) Double-check tokens list page shows note + codespace scope + no expiration
    try:
        page.goto("https://github.com/settings/tokens", wait_until="domcontentloaded", timeout=60000)
        time.sleep(2)
        listing = safe_body_text(page, 4000)
        ok_note_list = note in listing
        ok_scope_list = TOKEN_SCOPE in listing.lower()
        ok_noexp_list = "no expiration" in listing.lower()
        if ok_note_list and ok_scope_list and ok_noexp_list:
            log("[verify] token list page: OK -> note + codespace scope + No expiration visible")
        else:
            log(
                "[verify] token list page check warning: "
                f"note={ok_note_list}, scope={ok_scope_list}, no_expiration={ok_noexp_list}"
            )
    except Exception as e:
        log(f"[verify] token list page check warning: {e}")

    return {
        "email": email,
        "username": username,
        "token": token,
        "note": note,
        "created_at": created_at,
    }


def _do_profile_setup(page, email, username, password, display_name, bio):
    """Profile setup step (random name/bio; location default rakhe)."""
    human_think(page, *THINK_LONG_PAUSE_RANGE, reason="profile setup shuru korar age chinta korchi")
    setup_profile(page, username, display_name, bio)
    save_state(
        email,
        username=username,
        password=password,
        profile_done=True,
        display_name=display_name,
        bio=bio,
        location=PROFILE_LOCATION,
        profile_url=f"https://github.com/{username}",
    )
    log(f"[profile] {email}: profile setup done & saved.")
    return True


def _do_repo_and_file_setup(page, username, email, password):
    """Dashboard visit -> repository create -> file create in web editor."""
    # Dashboard e giye ektu somoy spend kori
    human_think(page, 1.2, 2.8, reason="ekhon dashboard e jabo")
    log("[dashboard] avatar menu theke Dashboard e jacchi...")
    try:
        goto_dashboard_like_human(page)
        time.sleep(1.5)
    except Exception as e:
        log(f"[dashboard] navigation warning: {e}")
    human_look_around(page, 1.2, 2.6, reason="dashboard-ta dekhe nicchi")
    human_long_break(page, *HUMAN_LONG_BREAK_RANGE, reason="dashboard/feed e ektu somoy katacchi")
    log("[verify] dashboard visit complete: OK; ekhon github.com/new e jabo")

    # Repository: random name + random description (saved thakle reuse)
    acct_state = get_account_state(email)
    saved_repo_name = (acct_state.get("repo_name") or "").strip()
    saved_repo_desc = (acct_state.get("repo_description") or "").strip()
    if saved_repo_name:
        repo_name = saved_repo_name
        repo_description = saved_repo_desc or random.choice(REPO_DESCRIPTIONS)
        log(f"[repo] state theke saved repo name reuse korchi: {repo_name!r}")
    else:
        repo_name = random.choice(REPO_NAMES)
        repo_description = random.choice(REPO_DESCRIPTIONS)
        log(
            f"[repo] random repo selection -> name={repo_name!r} | "
            f"description={repo_description!r}"
        )
    repo_url = create_repository(page, username, repo_name, repo_description)
    human_think(page, 1.5, 3.2, reason="repository create holo; ekhon repo page dekhe nicchi")
    exists, repo_url = repo_exists(page, username, repo_name)
    if not exists:
        raise RuntimeError(f"Repository accessible/verified na: {repo_url}")
    log(f"[verify] repository accessible: OK -> {repo_url}")
    save_state(
        email,
        password=password,
        repo_done=True,
        repo_name=repo_name,
        repo_description=repo_description,
        repo_url=repo_url,
    )

    # Program file -- written in GitHub web editor, NOT uploaded.
    # Protiti run-e random file name + random/varied code + random commit message.
    acct_state = get_account_state(email)
    saved_program_file = (acct_state.get("program_file") or "").strip()
    if saved_program_file:
        filename = saved_program_file
        log(f"[file] state-e saved file name reuse korchi: {filename!r}")
    else:
        filename = random.choice(PROGRAM_FILENAMES)
        log(f"[file] random file name select kora holo: {filename!r}")
    blob_url = f"{repo_url}/blob/main/{filename}"
    program_code = (acct_state.get("program_code") or "").strip("\n")
    if program_code:
        program_code += "\n"
    program_commit_message = (acct_state.get("program_commit_message") or "").strip()
    if file_exists_in_repo(page, username, repo_name, filename):
        log(f"[file] {filename} already exists in repo: {blob_url}")
        if program_code and verify_repo_file_content(
            page, username, repo_name, filename, program_code
        ):
            log(f"[verify] existing {filename} content matches saved program_code: OK")
        elif program_code:
            log(
                f"[verify] existing {filename} content saved code-er sathe milche na; "
                "file-ta edit kora hoyni (notun file name diye notun file toiri hobe)."
            )
        else:
            log(
                f"[verify] existing {filename}: state-e saved code nei; "
                "content check skip kora holo."
            )
        try:
            page.goto(blob_url, wait_until="domcontentloaded", timeout=60000)
            time.sleep(1.0)
        except Exception:
            pass
    else:
        program_code, program_commit_message = build_random_program(filename)
        log(
            f"[file] random {filename} code select kora holo "
            f"({len(program_code.splitlines())} lines) | commit message={program_commit_message!r}"
        )
        human_think(page, 1.5, 3.2, reason=f"ekhon {filename} likhbo")
        blob_url = create_file_via_editor(
            page,
            username,
            repo_name,
            filename,
            program_code,
            program_commit_message,
        )
    save_state(
        email,
        password=password,
        file_done=True,
        program_file=filename,
        file_url=blob_url,
        program_code=program_code,
        program_commit_message=program_commit_message,
    )
    return repo_url, blob_url


def _do_codespace_setup(page, context, username, email, password):
    """Jupyter Notebook codespace: use template -> start -> stop (best-effort)."""
    human_think(
        page,
        *THINK_LONG_PAUSE_RANGE,
        reason="Jupyter Notebook codespace run korar age ektu chinta korchi",
    )
    ensure_github_session(page, username, "codespace shuru korar age")
    log(f"[codespace] {email}: Jupyter Notebook template use -> run -> stop cycle shuru...")
    cs_page = None
    cs_full = None
    cs_label = "SKIPPED (codespace open hoyni)"
    try:
        cs_full, cs_page = start_jupyter_codespace(page, context)
        save_state(
            email,
            password=password,
            codespace_name=cs_full,
            codespace_started=True,
            codespace_stopped=False,
            codespace_skipped=False,
            codespace_error="",
        )
        stop_codespace(page, cs_full, cs_page)
        cs_page = None
        save_state(
            email,
            password=password,
            codespace_name=cs_full,
            codespace_started=True,
            codespace_stopped=True,
            codespace_skipped=False,
            codespace_stopped_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        )
        cs_label = cs_full
    except Exception as e:
        if cs_page is not None:
            try:
                cs_page.close()
            except Exception:
                pass
        cs_err = f"{type(e).__name__}: {e}"
        log(
            f"[codespace] SKIP: codespace part complete kora gelo na ({cs_err[:240]}). "
            "Quota ses / open na hole eta skip kore porer task e jacchi..."
        )
        try:
            extra = {
                "codespace_skipped": True,
                "codespace_error": cs_err,
                "codespace_skipped_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            if cs_full:
                extra["codespace_name"] = cs_full
                extra["codespace_started"] = True
            save_state(email, password=password, **extra)
        except Exception:
            pass
        cs_label = f"SKIPPED ({'codespace ' + cs_full if cs_full else 'codespace open hoyni'}; {type(e).__name__})"
    return cs_label


def _do_token_setup(page, email, username, password):
    """Classic personal access token (codespace scope, No expiration) -> txt file."""
    human_varied_break(
        page,
        TOKEN_PRE_BREAK_BUCKETS,
        reason="token bananor age ektu rest nicchi",
        hover_selectors=('a[href*="/codespaces"]',),
    )
    ensure_github_session(page, username, "token shuru korar age")
    log(
        f"[token] {email}: classic token generate korchi "
        f"(scope={TOKEN_SCOPE}, expiration={TOKEN_EXPIRATION_LABEL})..."
    )
    token_rec = generate_codespace_token(page, email, username)
    token_note = token_rec.get("note") or ""
    save_state(
        email,
        password=password,
        token_done=True,
        token_note=token_note,
        token_created_at=token_rec.get("created_at") or "",
        token_file=str(TOKEN_FILE),
    )
    log(f"[token] {email}: token ready (note={token_note!r}) -> {TOKEN_FILE.name} [value hidden]")

    human_look_around(
        page,
        *sorted((random.uniform(1.4, 2.6), random.uniform(2.8, 4.2))),
        reason="token sothik vabe create hoyeche; token page-ta dekhe nicchi",
    )
    human_varied_break(
        page,
        TOKEN_POST_SPEND_BUCKETS,
        reason="token shesh; ektu somoy katiye tarpor cycle shesh korbo",
        hover_selectors=(
            'a[href*="/settings/tokens/"]',
            'button[aria-label*="token" i]',
            'div[role="row"]',
        ),
    )
    log("[verify] token-er por extra somoy spend complete: OK")
    return token_note


def run_account_setup(page, context, username, email, password, display_name=None, bio=None):
    """Login (if needed) -> natural browse -> random order e profile setup /
    repository + file -> Jupyter Notebook codespace use/run/stop -> classic token."""
    page.bring_to_front()
    if not display_name:
        display_name = random.choice(PROFILE_NAMES)
    if not bio:
        bio = random.choice(PROFILE_BIOS)
    log(f"[profile] random selection for {email}: name={display_name!r} | bio={bio!r}")

    # 1) Login
    current = get_logged_in_user(page)
    if current and current.lower() == username.lower():
        log(f"[login] already logged in as {current}; login skip korchi.")
    else:
        github_login(page, username, password, username=username)
    current = get_logged_in_user(page)
    if not current or current.lower() != username.lower():
        raise RuntimeError(
            f"Login verify kora jayni: page-e logged in user {current!r}, expected {username!r}."
        )
    log(f"[verify] logged in user: OK -> {current}")
    save_state(email, username=username, password=password, logged_in=True)

    # Login-er por 5-15 second kono click/navigation na ? chupchap idle
    idle_after_login = random.uniform(5.0, 15.0)
    log(
        f"[human] login-er por {idle_after_login:.1f}s kono kichu na kore idle bose thakchi..."
    )
    time.sleep(idle_after_login)
    ensure_github_session(page, username, "login-er por idle")

    # Login-er por sathe sathe kaj na kore GitHub-e natural browse
    human_browse_session(page, username)
    ensure_github_session(page, username, "natural browse shesh")

    # 2) Post-login setup tasks: profile, repo+file, codespace, token ?
    #    protiti account-e completely random order (kono fixed order nei).
    tasks = ["profile", "repo", "codespace", "token"]
    random.shuffle(tasks)
    order_str = " -> ".join(tasks)
    log(
        f"[order] {email}: post-login flow random order -> {order_str} "
        "(profile / repo+file / codespace / token)"
    )
    save_state(
        email,
        password=password,
        setup_order_used=order_str,
        post_login_order=order_str,
    )
    repo_url = ""
    blob_url = ""
    cs_label = "SKIPPED (codespace open hoyni)"
    token_note = ""
    for task_idx, task in enumerate(tasks, 1):
        log(f"[order] {email}: task {task_idx}/{len(tasks)} -> {task}")
        ensure_github_session(page, username, f"task '{task}' shuru korar age")
        if task == "profile":
            _do_profile_setup(page, email, username, password, display_name, bio)
        elif task == "repo":
            repo_url, blob_url = _do_repo_and_file_setup(page, username, email, password)
        elif task == "codespace":
            cs_label = _do_codespace_setup(page, context, username, email, password)
        elif task == "token":
            token_note = _do_token_setup(page, email, username, password)
    ensure_github_session(page, username, "sob post-login task shesh")
    save_state(
        email,
        password=password,
        setup_order_used=order_str,
        post_login_order=order_str,
    )
    log(f"[order] {email}: post-login flow complete -> {order_str}")
    return repo_url, blob_url, display_name, bio, cs_label, token_note


# ---------------------------------------------------------------------------
# Part 1: signup + temp-mail (forwarded alias) GitHub launch code
# ---------------------------------------------------------------------------
def run_signup(gh_page, tm_page, email, password):
    # Make sure temp-mail inbox is open and remember old mail ids so only the
    # new GitHub launch-code mail is picked.
    temp_mail_go_inbox(tm_page)
    baseline_ids = temp_mail_inbox_ids(tm_page)

    log(f"[github] {email}: github.com/signup open korchi...")
    if not open_github_signup(gh_page):
        dump_debug(gh_page, "signup_not_loaded")
        raise RuntimeError(
            "GitHub signup form load hoyni (verification solve hoyni ba page block)."
        )
    log("[github] signup form ready")

    log("[github] signup form fill + submit + verification handling shuru...")
    code_input, username = submit_signup_until_code(
        gh_page, email, password, timeout=MANUAL_CAPTCHA_TIMEOUT
    )
    log(f"[github] code screen ready; username = {username}")

    # Read the GitHub launch code from temp-mail (forwarded from handle@revil.org)
    log(f"[temp-mail] GitHub launch code mail khujchi (for {email})...")

    def is_github_launch_code_mail(r):
        txt = f"{r.get('sender', '')} {r.get('subject', '')} {r.get('text', '')}".lower()
        return "github" in txt and (
            "launch code" in txt or "verify" in txt or "code" in txt
        )

    code = None
    for round_no in range(1, 3):
        wait_secs = 180 if round_no == 1 else 120
        row = temp_mail_wait_for_mail(
            tm_page,
            baseline_ids,
            is_github_launch_code_mail,
            timeout=wait_secs,
            label="GitHub launch code",
        )
        if row is None:
            break
        baseline_ids.add(row["id"])
        body_text = temp_mail_open_and_read(tm_page, row["id"])
        flat_body = re.sub(r"\s+", " ", body_text)
        log(f"[temp-mail] GitHub mail body load holo ({len(flat_body)} chars)")
        if email.lower() in flat_body.lower():
            log(f"[verify] GitHub launch code mail belongs to {email}: OK")
        else:
            log(
                f"[verify] WARNING: GitHub mail-e {email} string dhora porlo na; "
                "newest GitHub mail theke code nicchi."
            )
        cand = extract_launch_code(body_text)
        if cand and re.fullmatch(r"[A-Za-z0-9]{6,8}", cand) and re.search(r"\d", cand):
            log(f"[temp-mail] GitHub launch code found: {cand}")
            log(
                f"[verify] launch code format: OK -> {cand} "
                f"({len(cand)} chars, contains digit)"
            )
            code = cand
            break
        log("[temp-mail] GitHub mail-e launch code pawa jayni; abar wait korchi...")

    if not code:
        dump_debug(tm_page, "temp_mail_no_code")
        raise RuntimeError(
            f"Temp-mail-e {email} er GitHub launch code mail/code pawa jayni."
        )

    # Back to GitHub tab, type the code
    log("[github] code niye GitHub tab-e ferot jachi...")
    gh_page.bring_to_front()
    if not enter_launch_code(gh_page, code):
        dump_debug(gh_page, "code_not_entered")
        raise RuntimeError("GitHub code field-e code boshano jayni.")

    save_state(email, username=username, password=password, code=code, signup_done=True)
    time.sleep(2)  # GitHub usually redirects to /login after verification
    try:
        log(f"[verify] signup completed; current page: {gh_page.url} | {safe_title(gh_page)}")
    except Exception:
        pass
    return username, code


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def ask_loop_count():
    """User-er kach theke loop count ney (0 = endless)."""
    while True:
        try:
            raw = input(
                "Ei sompurno cycle koto bar loop korate chan? (0 = endless): "
            ).strip()
        except EOFError:
            log("[loop] input nei; default 1 bar loop korbo.")
            return 1
        if raw == "":
            log("[loop] kono number dei ni; default 1 bar loop korbo.")
            return 1
        try:
            count = int(raw)
        except ValueError:
            print("Sothik sonkhya din (0 = endless, 1, 2, 3 ...).", flush=True)
            continue
        if count < 0:
            print("0 ba tar cheye boro sonkhya din (0 = endless).", flush=True)
            continue
        return count


def pick_cycle_rest_minutes():
    """Cycle shesh-er por random rest minute (config CYCLE_REST_RANGE, 20-25)."""
    lo, hi = CYCLE_REST_RANGE
    return round(random.uniform(float(lo), float(hi)), 1)


def rest_between_cycles(minutes=None):
    """Cycle shesh e rest ney (default: random 20-25 minute), tarpor abar loop."""
    if minutes is None:
        minutes = pick_cycle_rest_minutes()
    total = max(0.0, float(minutes) * 60.0)
    log(f"[rest] {minutes} minute ({int(total)}s) rest shuru hocche; tarpor abar loop colbe...")
    t0 = time.time()
    last_log = t0
    while True:
        elapsed = time.time() - t0
        remaining = total - elapsed
        if remaining <= 0:
            break
        time.sleep(min(30.0, remaining))
        if time.time() - last_log >= 300:
            rem_min = max(0.0, (total - (time.time() - t0)) / 60.0)
            log(f"[rest] rest baki ~{rem_min:.1f} minute...")
            last_log = time.time()
    log(f"[rest] {minutes} minute rest shesh; abar loop shuru hocche...")


class RawCDP:
    """Minimal raw Chrome DevTools Protocol client (websocket) — Playwright
    connect na kore Proton signup drive korar jonno. Playwright Runtime.enable
    type CDP side-effect Proton detect kore block kore, tai Proton phase-e eta
    use kori (manual browser-er moto indistinguishable)."""

    def __init__(self, ws_url):
        import warnings
        from websockets.sync.client import connect as _ws_connect

        warnings.filterwarnings(
            "ignore",
            message=r"connect\(\) must be used as a context manager",
            category=DeprecationWarning,
        )
        self.ws = _ws_connect(ws_url, max_size=30_000_000, open_timeout=15)
        self._id = 0

    def send(self, method, params=None):
        self._id += 1
        mid = self._id
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self.ws.recv(timeout=30))
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    def eval(self, js, context_id=None):
        p = {"expression": js, "returnByValue": True, "awaitPromise": True}
        if context_id is not None:
            p["contextId"] = context_id
        res = self.send("Runtime.evaluate", p)
        if "exceptionDetails" in res:
            raise RuntimeError("JS error: " + str(res["exceptionDetails"])[:300])
        return res.get("result", {}).get("value")

    def frame_id(self, substr):
        ft = self.send("Page.getFrameTree")

        def walk(n):
            f = n.get("frame", {})
            if substr.lower() in (f.get("url") or "").lower():
                return f.get("id")
            for c in n.get("childFrames", []) or []:
                r = walk(c)
                if r:
                    return r
            return None

        return walk(ft.get("frameTree", {}))

    def isolated_world(self, frame_id):
        res = self.send(
            "Page.createIsolatedWorld",
            {"frameId": frame_id, "worldName": "proton_probe"},
        )
        return res["executionContextId"]

    def fire_mouse_event(self, typ, x, y, buttons=None):
        """Mouse event pathai kintu response-er jonno wait kori na — background-e
        o fast human-like multi-step drag pathate pare."""
        p = {"type": typ, "x": float(x), "y": float(y)}
        if typ == "mousePressed":
            p.update({"button": "left", "clickCount": 1, "buttons": 1})
        elif typ == "mouseReleased":
            p.update({"button": "left", "clickCount": 1, "buttons": 0})
        elif buttons is not None:
            p["buttons"] = buttons
        self._id += 1
        self.ws.send(
            json.dumps(
                {"id": self._id, "method": "Input.dispatchMouseEvent", "params": p}
            )
        )

    def mouse_event(self, typ, x, y, buttons=None):
        p = {"type": typ, "x": float(x), "y": float(y)}
        if typ == "mousePressed":
            p.update({"button": "left", "clickCount": 1, "buttons": 1})
        elif typ == "mouseReleased":
            p.update({"button": "left", "clickCount": 1, "buttons": 0})
        elif buttons is not None:
            p["buttons"] = buttons
        self.send("Input.dispatchMouseEvent", p)

    def click(self, x, y, human=True):
        if human:
            sx = x + random.uniform(-40, 40)
            sy = y + random.uniform(-30, 30)
            for i in range(1, 7):
                q = i / 6.0
                self.fire_mouse_event("mouseMoved", sx + (x - sx) * q, sy + (y - sy) * q)
                time.sleep(random.uniform(0.006, 0.015))
            time.sleep(random.uniform(0.08, 0.22))
        else:
            self.fire_mouse_event("mouseMoved", x, y)
        self.mouse_event("mousePressed", x, y)
        time.sleep(random.uniform(0.04, 0.10))
        self.mouse_event("mouseReleased", x, y)
        time.sleep(random.uniform(0.10, 0.25))

    def fire_key_event(self, params):
        self._id += 1
        self.ws.send(
            json.dumps({"id": self._id, "method": "Input.dispatchKeyEvent", "params": params})
        )

    def type_text(self, text, delay_ms=55):
        for ch in text:
            self.fire_key_event(
                {
                    "type": "keyDown",
                    "text": ch,
                    "unmodifiedText": ch,
                    "key": ch,
                }
            )
            self.fire_key_event({"type": "keyUp", "key": ch})
            time.sleep(
                max(0.01, delay_ms / 1000.0 + random.uniform(0.0, 0.035))
            )
        # Barrier: agekar sob key event process howar por barrier reply ashe
        try:
            self.eval("1")
        except Exception:
            pass

    def press_backspace(self, count=1):
        for _ in range(count):
            self.send(
                "Input.dispatchKeyEvent",
                {
                    "type": "rawKeyDown",
                    "key": "Backspace",
                    "code": "Backspace",
                    "windowsVirtualKeyCode": 8,
                    "nativeVirtualKeyCode": 8,
                },
            )
            self.send(
                "Input.dispatchKeyEvent",
                {
                    "type": "keyUp",
                    "key": "Backspace",
                    "code": "Backspace",
                    "windowsVirtualKeyCode": 8,
                    "nativeVirtualKeyCode": 8,
                },
            )
            time.sleep(0.03)

    def clear_focused_with_ctrl_a(self):
        self.send(
            "Input.dispatchKeyEvent",
            {
                "type": "rawKeyDown",
                "key": "a",
                "code": "KeyA",
                "windowsVirtualKeyCode": 65,
                "modifiers": 2,
            },
        )
        self.send(
            "Input.dispatchKeyEvent",
            {
                "type": "keyUp",
                "key": "a",
                "code": "KeyA",
                "windowsVirtualKeyCode": 65,
                "modifiers": 2,
            },
        )
        time.sleep(0.08)
        self.press_backspace(1)

    def screenshot(self, path):
        import base64

        res = self.send("Page.captureScreenshot", {"format": "png"})
        data = res.get("data") or ""
        with open(path, "wb") as f:
            f.write(base64.b64decode(data))

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


def _cdp_http_json(port, path, method="GET"):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method)
    with urllib.request.urlopen(req, timeout=10) as r:
        raw = r.read().decode("utf-8", "replace")
    try:
        return json.loads(raw)
    except Exception:
        return raw


def prepare_fresh_tabs_raw(port):
    """Raw CDP diye purano tab bondho kore shudhu Proton signup tab khole
    (Playwright connect chara). temp-mail ar GitHub signup tab ekhane open hoy
    na — Proton recovery email successfully add howar por GitHub signup tab
    alada kore khola hoy."""
    log("[opera] purano tab bondho kore Proton signup tab khulchi (raw CDP)...")
    proton_target = _cdp_http_json(
        port,
        f"/json/new?{urllib.parse.quote(PROTON_SIGNUP_URL, safe='')}",
        method="PUT",
    )
    time.sleep(0.8)
    # Close all other page targets
    closed = 0
    try:
        targets = _cdp_http_json(port, "/json/list")
        for t in targets:
            if t.get("type") == "page" and t.get("id") != proton_target.get("id"):
                try:
                    _cdp_http_json(port, f"/json/close/{t['id']}")
                    closed += 1
                except Exception:
                    pass
    except Exception as e:
        log(f"[opera] purano tab close warning: {e}")
    log(f"[opera] {closed} ta purano tab bondho kora holo.")

    # temp-mail + GitHub signup tab ekhane open hoy na (comment out):
    # Proton recovery email successfully add/verify howar por GitHub tab khola hoy.
    # try:
    #     _cdp_http_json(
    #         port, f"/json/new?{urllib.parse.quote(TEMP_MAIL_URL, safe='')}", method="PUT"
    #     )
    #     _cdp_http_json(
    #         port,
    #         f"/json/new?{urllib.parse.quote(GITHUB_SIGNUP_URL, safe='')}",
    #         method="PUT",
    #     )
    # except Exception as e:
    #     log(f"[tab] notun tab open warning: {e}")
    try:
        _cdp_http_json(port, f"/json/activate/{proton_target['id']}")
    except Exception:
        pass

    ws_url = proton_target.get("webSocketDebuggerUrl")
    if not ws_url:
        targets = _cdp_http_json(port, "/json/list")
        for t in targets:
            if "account.proton.me/mail/signup" in (t.get("url") or ""):
                ws_url = t.get("webSocketDebuggerUrl")
                break
    if not ws_url:
        raise RuntimeError("Proton tab-er CDP websocket URL pawa jayni.")

    proton = RawCDP(ws_url)
    # Fresh Proton session — shudhu Proton-er cookie + mail/account storage
    # clear kori (Gmail/GitHub login session jate nose — tai
    # Network.clearBrowserCookies use kori na). mail.proton.me storage clear na
    # korle purono account multi-account switcher-e theke jay ar Back to inbox
    # purono account-er inbox khule fele.
    try:
        _clear_proton_state_cdp(proton)
        log("[proton] Proton-er purono cookie + mail/account storage clear kora holo (onno site-er session rakha hoyeche).")
    except Exception as e:
        log(f"[proton] cookie/storage clear warning: {e}")
    time.sleep(2.0)
    log("[opera] Proton signup tab ready (GitHub signup tab recovery-er por khulbe).")
    try:
        enforce_single_maximized_opera(port)
    except Exception:
        pass
    return proton


def _focus_opera_windows():
    """Opera window-ke foreground-e ani (pyautogui real-mouse drag-er jonno).
    Sudhu Opera process-er window match kori (File Explorer/Brave er 'github'
    title jate vul kore focus na hoy)."""
    try:
        import win32con
        import win32gui
        import win32process

        pids = set(opera_pids())
        if not pids:
            return False
        targets = []

        def _cb(hwnd, _extra):
            try:
                if not win32gui.IsWindowVisible(hwnd):
                    return True
                _tid, pid = win32process.GetWindowThreadProcessId(hwnd)
                if pid not in pids:
                    return True
                r = win32gui.GetWindowRect(hwnd)
                if (r[2] - r[0]) > 300 and (r[3] - r[1]) > 200:
                    targets.append(hwnd)
            except Exception:
                pass
            return True

        win32gui.EnumWindows(_cb, None)
        if not targets:
            return False
        hwnd = targets[0]
        try:
            if win32gui.IsIconic(hwnd) or win32gui.GetWindowPlacement(hwnd)[1] != win32con.SW_SHOWMAXIMIZED:
                win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
        except Exception:
            try:
                win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
            except Exception:
                pass
        title = win32gui.GetWindowText(hwnd) or ""
        try:
            import win32api

            # Windows foreground lock bypass: Alt key tap kore SetForegroundWindow
            win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
            win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
        except Exception:
            pass
        try:
            win32gui.SetForegroundWindow(hwnd)
            win32gui.BringWindowToTop(hwnd)
        except Exception:
            pass
        time.sleep(0.35)
        if win32gui.GetForegroundWindow() != hwnd:
            try:
                import win32com.client

                win32com.client.Dispatch("WScript.Shell").AppActivate(title)
            except Exception:
                pass
            time.sleep(0.35)
        return win32gui.GetForegroundWindow() == hwnd
    except Exception:
        return False


def _pyautogui_screen_offset(page, cv2, np):
    """CDP viewport (x,y) -> screen pixel (x,y) offset. JS window geometry
    (screenX/screenY/outer-inner) theke exact offset; template match fallback."""
    try:
        info = page.eval(
            "({sx:screenX, sy:screenY, ow:outerWidth, oh:outerHeight,"
            " iw:innerWidth, ih:innerHeight, dpr:devicePixelRatio,"
            " ax:screen.availLeft, ay:screen.availTop})"
        )
        if info and info.get("dpr") == 1 and info.get("ow", 0) >= info.get("iw", 0):
            ox = int(info.get("sx", 0) + (info.get("ow", 0) - info.get("iw", 0)))
            oy = int(info.get("sy", 0) + (info.get("oh", 0) - info.get("ih", 0)))
            log(f"[captcha] JS geometry offset: {ox},{oy}")
            return ox, oy
    except Exception:
        pass
    import pyautogui

    shot = pyautogui.screenshot()
    scr = cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)
    res = page.send("Page.captureScreenshot", {"format": "png"})
    page_img = cv2.imdecode(
        np.frombuffer(base64.b64decode(res["data"]), np.uint8), cv2.IMREAD_COLOR
    )
    if page_img is None or scr is None:
        return None
    ph, pw = page_img.shape[:2]
    # central distinctive patch
    x0 = max(0, pw // 2 - 150)
    y0 = max(0, ph // 2 - 100)
    x1 = min(pw, x0 + 300)
    y1 = min(ph, y0 + 200)
    tpl = page_img[y0:y1, x0:x1]
    if tpl.size == 0 or tpl.shape[0] > scr.shape[0] or tpl.shape[1] > scr.shape[1]:
        return None
    matched = cv2.matchTemplate(scr, tpl, cv2.TM_CCOEFF_NORMED)
    _minv, maxv, _minl, maxloc = cv2.minMaxLoc(matched)
    if maxv < 0.70:
        return None
    ox = maxloc[0] - x0
    oy = maxloc[1] - y0
    return int(ox), int(oy)


def _proton_puzzle_drag_plan(sx, sy, ex, ey):
    """Proton CAPTCHA puzzle-er jonno human-like drag trajectory:
    list of (x, y, sleep_after). Protibar random style — natural / slow_start /
    slow_end / two_phase / undershoot_fix / overshoot_back / wave / arc /
    jittery; random duration, variable dt, random micro-pause, hater kapa
    (tremor) ar halka arc/wave soho. Sesh-e piece-ta thik hole-er upor e
    thame (target ±1px)."""
    dx, dy = ex - sx, ey - sy
    dist = max(1.0, math.hypot(dx, dy))
    ux, uy = dx / dist, dy / dist
    pxn, pyn = -uy, ux  # perpendicular unit vector

    style = random.choices(
        [
            "natural",
            "slow_start",
            "slow_end",
            "two_phase",
            "undershoot_fix",
            "overshoot_back",
            "wave",
            "arc",
            "jittery",
        ],
        weights=[18, 13, 13, 11, 10, 10, 9, 8, 8],
    )[0]
    duration = random.uniform(1.15, 2.15)
    if style in ("slow_start", "two_phase", "undershoot_fix"):
        duration *= random.uniform(1.05, 1.25)
    arc_amp = random.uniform(5.0, 14.0) * random.choice([-1, 1])
    wave_amp = random.uniform(4.5, 11.0)
    wave_cycles = random.uniform(0.9, 1.9)
    wave_phase = random.uniform(0.0, math.tau)
    jitter_amp = random.uniform(0.5, 2.2) * (1.6 if style == "jittery" else 1.0)
    f1 = random.uniform(2.5, 4.5)
    f2 = random.uniform(5.0, 8.0)
    ph1 = random.uniform(0.0, math.tau)
    ph2 = random.uniform(0.0, math.tau)
    pow_a = random.uniform(1.7, 2.3)
    pause_ps = sorted(
        random.uniform(0.15, 0.85) for _ in range(random.randint(1, 3))
    )
    pause_durs = [random.uniform(0.04, 0.11) for _ in pause_ps]
    mid_pause_at = random.uniform(0.38, 0.5) if style == "two_phase" else None

    def smooth(p):
        return p * p * (3.0 - 2.0 * p)

    def prog_fn(p):
        if style == "slow_start":
            return 0.3 * smooth(p) + 0.7 * (p ** pow_a)
        if style == "slow_end":
            return 0.3 * smooth(p) + 0.7 * (1.0 - (1.0 - p) ** pow_a)
        if style == "two_phase":
            if p < 0.45:
                return 0.42 * smooth(p / 0.45)
            return 0.42 + 0.58 * smooth((p - 0.45) / 0.55)
        if style == "undershoot_fix":
            if p < 0.82:
                return 0.94 * smooth(p / 0.82)
            return 0.94 + 0.06 * smooth((p - 0.82) / 0.18)
        if style == "overshoot_back":
            if p < 0.80:
                return 1.05 * smooth(p / 0.80)
            return 1.05 - 0.05 * smooth((p - 0.80) / 0.20)
        return smooth(p)

    points = []
    p = 0.0
    pause_done = set()
    back_count = 0
    guard = 0
    while p < 1.0 and guard < 900:
        guard += 1
        dt = random.uniform(0.012, 0.030)
        if random.random() < 0.045:
            dt += random.uniform(0.03, 0.08)
        for i, pp in enumerate(pause_ps):
            if i not in pause_done and p >= pp:
                pause_done.add(i)
                dt += pause_durs[i]
        if (
            mid_pause_at is not None
            and "mid" not in pause_done
            and p >= mid_pause_at
        ):
            pause_done.add("mid")
            dt += random.uniform(0.12, 0.28)
        # majhe majhe halka backward correction (manush er moto adjust)
        if back_count < 2 and 0.15 < p < 0.85 and random.random() < 0.03:
            back_count += 1
            p = max(0.0, p - random.uniform(0.004, 0.012))
        p = min(1.0, p + dt / duration)
        pr = prog_fn(p)
        bx = sx + dx * pr
        by = sy + dy * pr
        env = math.sin(math.pi * min(1.0, max(0.0, p)))
        ox_off = oy_off = 0.0
        if style == "arc":
            off = arc_amp * env
            ox_off += pxn * off
            oy_off += pyn * off
        elif style == "wave":
            off = (
                wave_amp
                * env
                * math.sin(2.0 * math.pi * wave_cycles * p + wave_phase)
            )
            ox_off += pxn * off
            oy_off += pyn * off
        else:
            off = arc_amp * 0.35 * env
            ox_off += pxn * off
            oy_off += pyn * off
        trem = jitter_amp * (1.0 - 0.85 * pr)
        nx = (
            math.sin(p * math.tau * f1 + ph1) * 0.6
            + math.sin(p * math.tau * f2 + ph2) * 0.4
        )
        ny = (
            math.cos(p * math.tau * f1 * 0.9 + ph2) * 0.6
            + math.sin(p * math.tau * f2 * 1.1 + ph1) * 0.4
        )
        x = bx + ox_off + nx * trem
        y = by + oy_off + ny * trem
        points.append((x, y, dt))
    # Sesh-e thik hole-er upor settle (target ±1px)
    fx = ex + random.uniform(-1.0, 1.0)
    fy = ey + random.uniform(-1.0, 1.0)
    points.append((fx, fy, random.uniform(0.03, 0.07)))
    points.append(
        (
            fx + random.uniform(-0.5, 0.5),
            fy + random.uniform(-0.5, 0.5),
            random.uniform(0.04, 0.09),
        )
    )
    log(
        f"[captcha] drag motion plan: style={style}, duration~{duration:.2f}s, "
        f"points={len(points)}, arc_amp={arc_amp:.1f}, jitter={jitter_amp:.1f}"
    )
    return points


def _pyautogui_move_human(tx, ty, speed="normal"):
    """Real OS mouse-ke curved, variable-speed path diye target-er kache niye
    jay (straight linear move na)."""
    import pyautogui

    pyautogui.FAILSAFE = False
    try:
        sw, sh = pyautogui.size()
    except Exception:
        sw, sh = 1920, 1080
    tx = max(4.0, min(sw - 4.0, float(tx)))
    ty = max(4.0, min(sh - 4.0, float(ty)))
    cx, cy = pyautogui.position()
    dist = math.hypot(tx - cx, ty - cy)
    if dist < 3:
        return
    pxn = -(ty - cy) / max(dist, 1.0)
    pyn = (tx - cx) / max(dist, 1.0)
    bend = random.uniform(-0.12, 0.12) * dist
    mx = (cx + tx) / 2.0 + pxn * bend + random.uniform(-18, 18)
    my = (cy + ty) / 2.0 + pyn * bend + random.uniform(-14, 14)
    mx = max(4.0, min(sw - 4.0, mx))
    my = max(4.0, min(sh - 4.0, my))
    base = random.uniform(0.35, 0.75) if speed == "normal" else random.uniform(0.20, 0.42)
    dur = max(0.18, min(1.20, base * (0.45 + min(dist, 900.0) / 900.0)))
    t0 = time.time()
    while True:
        p = min(1.0, (time.time() - t0) / dur)
        if p >= 1.0:
            break
        e = p * p * (3.0 - 2.0 * p)
        u = 1.0 - e
        x = u * u * cx + 2.0 * u * e * mx + e * e * tx
        y = u * u * cy + 2.0 * u * e * my + e * e * ty
        x += random.uniform(-0.6, 0.6) * (1.0 - p * 0.8)
        y += random.uniform(-0.5, 0.5) * (1.0 - p * 0.8)
        pyautogui.moveTo(x, y, _pause=False)
        dt = random.uniform(0.010, 0.026)
        if random.random() < 0.05:
            dt += random.uniform(0.02, 0.05)
        time.sleep(dt)
    pyautogui.moveTo(tx, ty, _pause=False)


def _cdp_human_captcha_drag(page, sx, sy, ex, ey):
    """CDP synthetic mouse diye human-like hold + drag (physical mouse na
    thakleo fallback) — same natural drag plan use kore."""
    # Cursor piece-er kache approach + hover (micro movement)
    page.fire_mouse_event(
        "mouseMoved", sx + random.uniform(-55, 55), sy + random.uniform(-35, 35)
    )
    time.sleep(random.uniform(0.18, 0.35))
    page.fire_mouse_event(
        "mouseMoved", sx + random.uniform(-8, 8), sy + random.uniform(-8, 8)
    )
    time.sleep(random.uniform(0.12, 0.25))
    page.fire_mouse_event(
        "mouseMoved", sx + random.uniform(-2, 2), sy + random.uniform(-2, 2)
    )
    time.sleep(random.uniform(0.12, 0.24))
    page.mouse_event("mousePressed", sx, sy)
    time.sleep(random.uniform(0.18, 0.34))
    plan = _proton_puzzle_drag_plan(sx, sy, ex, ey)
    n = 0
    for (x, y, dt) in plan:
        page.fire_mouse_event("mouseMoved", x, y, buttons=1)
        n += 1
        time.sleep(dt)
    time.sleep(random.uniform(0.20, 0.42))
    page.mouse_event(
        "mouseReleased", ex + random.uniform(-1.0, 1.0), ey + random.uniform(-1.0, 1.0)
    )
    time.sleep(random.uniform(0.12, 0.22))
    return n


def _pyautogui_human_drag(sx, sy, ex, ey):
    """Real OS mouse diye Proton puzzle piece human-er moto drag kore:
    1) puzzle dekhe cursor ke piece-er kache niye asha (curved approach + pause)
    2) piece-er upor hover/aim (micro jitter)
    3) press + hold (tiny pressure jitter)
    4) natural drag trajectory (random style: arc/wave/slow start/undershoot
       fix/two-phase pause/overshoot back/hand tremor)
    5) drop point-e settle + hold -> release -> hand relax kore cursor sore jai"""
    import pyautogui

    pyautogui.FAILSAFE = False
    pyautogui.PAUSE = 0.01
    try:
        sw, sh = pyautogui.size()
    except Exception:
        sw, sh = 1920, 1080

    def _clamp(x, y):
        return (
            max(4.0, min(sw - 4.0, float(x))),
            max(4.0, min(sh - 4.0, float(y))),
        )

    # 1) Approach — puzzle-ta dekhe cursor ke kache niye asi
    ax, ay = _clamp(sx + random.uniform(-90, 90), sy + random.uniform(-55, 55))
    _pyautogui_move_human(ax, ay, speed="normal")
    time.sleep(random.uniform(0.30, 0.65))  # puzzle dekhe bujhe nicchi
    tx, ty = _clamp(sx + random.uniform(-6, 6), sy + random.uniform(-6, 6))
    _pyautogui_move_human(tx, ty, speed="slow")
    time.sleep(random.uniform(0.10, 0.22))
    tx, ty = _clamp(sx + random.uniform(-1.5, 1.5), sy + random.uniform(-1.5, 1.5))
    _pyautogui_move_human(tx, ty, speed="slow")
    # hover / aim micro jitter
    for _ in range(random.randint(2, 4)):
        hx, hy = _clamp(sx + random.uniform(-1.2, 1.2), sy + random.uniform(-1.2, 1.2))
        pyautogui.moveTo(hx, hy, _pause=False)
        time.sleep(random.uniform(0.05, 0.14))

    # 2) Mouse down + hold (with tiny pressure jitter)
    px, py = _clamp(sx + random.uniform(-1.0, 1.0), sy + random.uniform(-1.0, 1.0))
    pyautogui.moveTo(px, py, _pause=False)
    time.sleep(random.uniform(0.06, 0.14))
    pyautogui.mouseDown(button="left")
    t_hold = time.time()
    hold_s = random.uniform(0.16, 0.36)
    while time.time() - t_hold < hold_s:
        jx, jy = _clamp(px + random.uniform(-0.6, 0.6), py + random.uniform(-0.6, 0.6))
        pyautogui.moveTo(jx, jy, _pause=False)
        time.sleep(random.uniform(0.04, 0.09))

    # 3) Natural drag trajectory
    plan = _proton_puzzle_drag_plan(sx, sy, ex, ey)
    n = 0
    for (x, y, dt) in plan:
        cx2, cy2 = _clamp(x, y)
        pyautogui.moveTo(cx2, cy2, _pause=False)
        n += 1
        time.sleep(dt)

    # 4) Drop point-e hold + release + hand relax
    time.sleep(random.uniform(0.20, 0.42))
    rx, ry = _clamp(ex + random.uniform(-1.0, 1.0), ey + random.uniform(-1.0, 1.0))
    pyautogui.moveTo(rx, ry, _pause=False)
    time.sleep(random.uniform(0.05, 0.13))
    pyautogui.mouseUp(button="left")
    time.sleep(random.uniform(0.10, 0.22))
    lx, ly = _clamp(ex + random.uniform(-16, 24), ey + random.uniform(8, 30))
    _pyautogui_move_human(lx, ly, speed="slow")
    time.sleep(random.uniform(0.08, 0.16))
    return n


def _raw_page_target(port, substr):
    targets = _cdp_http_json(port, "/json/list")
    for t in targets:
        if t.get("type") == "page" and substr in (t.get("url") or ""):
            return t
    return None


def _raw_activate_page(port, substr):
    """URL-e substr thaka page target-ke active (foreground) kore — raw CDP
    click/type events active tab-e thik moto kaj kore."""
    try:
        targets = _cdp_http_json(port, "/json/list") or []
        for t in targets:
            if (
                t.get("type") == "page"
                and substr in (t.get("url") or "")
                and t.get("id")
            ):
                _cdp_http_json(port, f"/json/activate/{t['id']}")
                return True
    except Exception:
        pass
    return False


def _raw_temp_mail_connect(port):
    t = _raw_page_target(port, "temp-mail")
    if t is None:
        log("[temp-mail] tab pawa jayni; notun tab khulchi...")
        t = _cdp_http_json(
            port,
            f"/json/new?{urllib.parse.quote(TEMP_MAIL_URL, safe='')}",
            method="PUT",
        )
        time.sleep(2.0)
    ws_url = t.get("webSocketDebuggerUrl")
    if not ws_url:
        raise RuntimeError("temp-mail tab-er CDP websocket URL pawa jayni.")
    tm = RawCDP(ws_url)
    try:
        _cdp_http_json(port, f"/json/activate/{t['id']}")
    except Exception:
        pass
    return tm


def _raw_temp_mail_address(tm, timeout=45):
    t0 = time.time()
    last = ""
    while time.time() - t0 < timeout:
        try:
            val = (tm.eval("(document.querySelector('#mail')||{}).value || ''") or "").strip()
            last = val
            if EMAIL_REGEX.fullmatch(val):
                log(f"[verify] temp-mail address: OK -> {val}")
                return val
        except Exception:
            pass
        time.sleep(0.6)
    raise RuntimeError(f"temp-mail address pawa jayni (last value: {last!r}).")


def _raw_temp_mail_new_address(tm, old_email, timeout=60):
    """Temp-mail-er Delete click kore notun address niye ashe (jate recovery
    email protiti Proton account-e unique hoy)."""
    try:
        clicked = tm.eval(
            "(()=>{const b=document.querySelector('#click-to-delete, button.click-to-delete, a.click-to-delete');"
            " if(!b) return false; b.click(); return true;})()"
        )
    except Exception:
        clicked = False
    if not clicked:
        log("[temp-mail] Delete button pawa jayni; purono address-i use korbo.")
        return old_email
    log(f"[temp-mail] Delete click kora holo; notun address-er wait korchi (old: {old_email})...")
    t0 = time.time()
    last = ""
    while time.time() - t0 < timeout:
        try:
            val = (tm.eval("(document.querySelector('#mail')||{}).value || ''") or "").strip()
            last = val
            if EMAIL_REGEX.fullmatch(val) and val.lower() != old_email.lower():
                log(f"[verify] new temp-mail address: OK -> {val}")
                time.sleep(2.0)
                return val
        except Exception:
            pass
        time.sleep(1.0)
    log(f"[temp-mail] notun address asheni (last={last!r}); purono address use korchi.")
    return old_email


def _raw_temp_mail_recovery_address(tm, old_email, avoid_domains=(), timeout=110):
    """Proton recovery email-er jonno temp-mail address ana. Delete click kore
    notun address niye ashe; Proton je domain reject kore (indoroot.com dekha
    gyeche) ba avoid_domains-e ache, seta bad diye abar Delete kore. Prefer
    getslabel.com (Proton recovery email hisebe accepted)."""
    avoid = {d.lower() for d in avoid_domains if d}
    avoid.add("indoroot.com")
    cur = old_email
    t0 = time.time()
    for _ in range(10):
        if time.time() - t0 > timeout:
            break
        cur = _raw_temp_mail_new_address(tm, cur, timeout=45)
        dom = cur.split("@")[-1].lower() if "@" in cur else ""
        if dom == "getslabel.com":
            log(f"[temp-mail] recovery domain selected (preferred): {dom} -> {cur}")
            return cur
        if dom and dom not in avoid:
            log(f"[temp-mail] recovery domain selected: {dom} -> {cur}")
            return cur
        log(f"[temp-mail] domain {dom!r} avoid list-e; abar Delete korchi...")
        time.sleep(1.0)
    return cur


def _raw_temp_mail_rows(tm):
    try:
        return tm.eval(
            "(()=>{const list=document.querySelector('.inbox-dataList'); if(!list) return [];"
            " return [...list.querySelectorAll('li:not(.hide)')].map(li=>{"
            "  const a=li.querySelector('a.viewLink');"
            "  return {id:a?a.getAttribute('data-mail-id'):null, txt:(li.innerText||'').replace(/\\s+/g,' ').slice(0,400)};"
            " }).filter(r=>r.id);})()"
        ) or []
    except Exception:
        return []


def _raw_temp_mail_open_verify_link(tm, mail_id):
    """Temp-mail-er oi mail-ta khule tar bhitore Proton 'Verify email' link ber kore."""
    try:
        tm.eval(
            "(()=>{const a=document.querySelector('.inbox-dataList a.viewLink[data-mail-id=\""
            + str(mail_id).replace('"', "")
            + "\"]'); if(a) a.click();})()"
        )
    except Exception as e:
        log(f"[temp-mail] mail open click warning: {e}")
    t0 = time.time()
    while time.time() - t0 < 20:
        time.sleep(1.0)
        try:
            links = tm.eval(
                "(()=>{const c=document.querySelector('.inbox-data-content-intro')||document.querySelector('.inbox-data-content');"
                " if(!c) return []; return [...c.querySelectorAll('a')].map(a=>({txt:(a.innerText||'').trim(), href:a.href}));})()"
            ) or []
        except Exception:
            links = []
        for l in links:
            href = l.get("href") or ""
            txt = (l.get("txt") or "").lower()
            if "verify-email" in href.lower() or "verify email" in txt:
                return href
    # fallback: any verify-email href anywhere in mail body
    try:
        links = tm.eval(
            "(()=>[...document.querySelectorAll('.inbox-data-content a')].map(a=>a.href))()"
        ) or []
        for href in links:
            if "verify-email" in (href or "").lower():
                return href
    except Exception:
        pass
    return None


def _raw_fill_input(page, selector, value, tries=3):
    """Raw CDP: React-controled input-e native setter diye value bosiye
    input/change event fire kore, tarpor value verify kore."""
    js = (
        "(()=>{const e=document.querySelector(" + json.dumps(selector) + "); if(!e) return false;"
        " const proto=(e.tagName==='TEXTAREA')?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;"
        " const setter=Object.getOwnPropertyDescriptor(proto,'value').set;"
        " e.focus(); setter.call(e," + json.dumps(str(value)) + ");"
        " e.dispatchEvent(new Event('input',{bubbles:true}));"
        " e.dispatchEvent(new Event('change',{bubbles:true})); e.blur();"
        " return (e.value||'')===" + json.dumps(str(value)) + ";})()"
    )
    for _ in range(max(1, tries)):
        try:
            if page.eval(js):
                return True
        except Exception:
            pass
        time.sleep(0.4)
    return False


def _raw_thc_domain(page):
    """mail.thc.org console-e currently selected alias domain (@xxx) pore."""
    try:
        d = page.eval(
            "(()=>{const bs=[...document.querySelectorAll('button[role=\"combobox\"],button[aria-haspopup=\"dialog\"]')].filter(x=>x.offsetWidth>0);"
            " for(const b of bs){const m=(b.innerText||'').match(/@([a-z0-9.-]+\\.[a-z]{2,})/i); if(m) return m[1].toLowerCase();}"
            " return null;})()"
        )
        return d or ""
    except Exception:
        return ""


def _raw_thc_select_domain(page, domain=ALIAS_DOMAIN, timeout=20):
    """mail.thc.org console-er domain combobox theke exact domain (revil.org)
    select kore verify kore. Combobox Radix popover + cmdk list; search input-e
    domain likhe matching option-e click kora hoy."""
    want = (domain or "").strip().lower()
    if not want:
        return False
    if _raw_thc_domain(page).lower() == want:
        return True
    want_js = json.dumps(want)
    for attempt in range(1, 4):
        try:
            page.eval(
                "(()=>{const b=[...document.querySelectorAll('button[role=\"combobox\"]')]"
                ".find(x=>x.offsetWidth>0); if(!b) return false; b.click(); return true;})()"
            )
        except Exception:
            pass
        opened = False
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                opened = bool(
                    page.eval(
                        "(()=>{const i=[...document.querySelectorAll('input')]"
                        ".find(x=>x.offsetWidth>0 && ((x.getAttribute('placeholder')||'').toLowerCase().includes('search domain')"
                        " || (x.getAttribute('cmdk-input')!==null)));"
                        " if(!i) return false; return true;})()"
                    )
                )
            except Exception:
                opened = False
            if opened:
                break
            time.sleep(0.4)
        if not opened:
            log(f"[alias] domain dropdown open hoyni (attempt {attempt}); abar chesta...")
            time.sleep(0.8)
            continue
        # search input-e domain bosiye cmdk filter kori (blur na kore)
        try:
            page.eval(
                "(()=>{const i=[...document.querySelectorAll('input')]"
                ".find(x=>x.offsetWidth>0 && (x.getAttribute('cmdk-input')!==null"
                " || (x.getAttribute('placeholder')||'').toLowerCase().includes('search domain')));"
                " if(!i) return false; i.focus();"
                " const proto=(i.tagName==='TEXTAREA')?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;"
                " const setter=Object.getOwnPropertyDescriptor(proto,'value').set;"
                " setter.call(i," + want_js + ");"
                " i.dispatchEvent(new Event('input',{bubbles:true}));"
                " i.dispatchEvent(new Event('change',{bubbles:true})); return true;})()"
            )
        except Exception:
            pass
        time.sleep(0.7)
        # matching option khuje ber kori (data-value exact ba text-er first token)
        opt_js = (
            "(()=>{const want=" + want_js + ";"
            " const opts=[...document.querySelectorAll('[role=\"option\"],[cmdk-item]')].filter(o=>o.offsetWidth>0);"
            " let o=opts.find(x=>(x.getAttribute('data-value')||'').trim().toLowerCase()===want);"
            " if(!o) o=opts.find(x=>((x.innerText||'').trim().toLowerCase().split(/\\s+/)[0]||'')===want);"
            " if(!o) return null; const r=o.getBoundingClientRect();"
            " return {x:Math.round(r.left+r.width/2), y:Math.round(r.top+r.height/2),"
            " txt:(o.innerText||'').trim().slice(0,60)};})()"
        )
        opt = None
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                opt = page.eval(opt_js)
            except Exception:
                opt = None
            if opt:
                break
            time.sleep(0.4)
        if not opt:
            try:
                tail = " ".join(
                    (page.eval("(document.body&&document.body.innerText)||''") or "").split()
                )[-160:]
            except Exception:
                tail = ""
            log(
                f"[alias] domain option '{want}' dropdown-e pawa jayni "
                f"(attempt {attempt}); page tail: {tail!r}"
            )
            try:
                page.send("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
                page.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
            except Exception:
                pass
            time.sleep(0.8)
            continue
        try:
            page.click(int(opt.get("x", 0)), int(opt.get("y", 0)), human=True)
        except Exception:
            try:
                page.eval(
                    "(()=>{const want=" + want_js + ";"
                    " const opts=[...document.querySelectorAll('[role=\"option\"],[cmdk-item]')].filter(o=>o.offsetWidth>0);"
                    " let o=opts.find(x=>(x.getAttribute('data-value')||'').trim().toLowerCase()===want);"
                    " if(!o) o=opts.find(x=>((x.innerText||'').trim().toLowerCase().split(/\\s+/)[0]||'')===want);"
                    " if(o){o.click(); return true;} return false;})()"
                )
            except Exception:
                pass
        # selection verify (human click fail korle JS click fallback)
        t0 = time.time()
        js_click_tried = False
        while time.time() - t0 < 8:
            cur = _raw_thc_domain(page)
            if cur.lower() == want:
                log(f"[verify] alias domain selected: OK -> @{want}")
                return True
            if not js_click_tried and time.time() - t0 > 1.5:
                js_click_tried = True
                try:
                    page.eval(
                        "(()=>{const want=" + want_js + ";"
                        " const opts=[...document.querySelectorAll('[role=\"option\"],[cmdk-item]')].filter(o=>o.offsetWidth>0);"
                        " let o=opts.find(x=>(x.getAttribute('data-value')||'').trim().toLowerCase()===want);"
                        " if(!o) o=opts.find(x=>((x.innerText||'').trim().toLowerCase().split(/\\s+/)[0]||'')===want);"
                        " if(o){o.click(); return true;} return false;})()"
                    )
                except Exception:
                    pass
            time.sleep(0.4)
        log(f"[alias] domain '{want}' select hoyni (attempt {attempt}); current={_raw_thc_domain(page)!r}")
        time.sleep(0.8)
    return _raw_thc_domain(page).lower() == want


def _raw_thc_toast(page):
    try:
        return page.eval(
            "(()=>[...document.querySelectorAll('[role=\"alert\"],[role=\"status\"],[data-sonner-toast],.toast,[aria-live]')]"
            ".map(e=>(e.innerText||'').trim()).filter(Boolean).join(' | '))()"
        ) or ""
    except Exception:
        return ""


def _raw_thc_wait_form(page, timeout=25):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            ok = page.eval(
                "(()=>{const n=document.querySelector('#name'), t=document.querySelector('#to');"
                " return !!(n&&t&&n.offsetWidth>0&&t.offsetWidth>0);})()"
            )
        except Exception:
            ok = False
        if ok:
            return True
        time.sleep(0.6)
    return False


def _raw_thc_click_text_btn(page, labels):
    labels_js = json.dumps([str(l).lower() for l in labels])
    try:
        return bool(
            page.eval(
                "(()=>{const labels=" + labels_js + ";"
                " const bs=[...document.querySelectorAll('button,[role=\"button\"]')].filter(b=>b.offsetWidth>0&&!b.disabled);"
                " const b=bs.find(x=>labels.includes((x.innerText||'').trim().toLowerCase()));"
                " if(!b) return false; b.click(); return true;})()"
            )
        )
    except Exception:
        return False


def _raw_temp_mail_go_inbox(tm, timeout=30):
    """Temp-mail tab-ke inbox list view-te ani (#mail valid, /view/ na)."""
    try:
        u = tm.eval("location.href || ''") or ""
    except Exception:
        u = ""
    if "/view/" in u or not u.startswith(TEMP_MAIL_URL.rstrip("/")):
        try:
            tm.send("Page.navigate", {"url": TEMP_MAIL_URL})
        except Exception:
            pass
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            ok = tm.eval(
                "(()=>{const m=document.querySelector('#mail');"
                " return !!(m && /@/.test(m.value||'') && !location.pathname.includes('/view/'));})()"
            )
        except Exception:
            ok = False
        if ok:
            time.sleep(0.8)
            return True
        time.sleep(0.7)
    return False


def _raw_temp_mail_open_and_read(tm, mail_id, timeout=30):
    """Temp-mail-er row khule mail body text return kore (view page)."""
    mid = json.dumps(str(mail_id))
    opened = False
    try:
        opened = bool(
            tm.eval(
                "(()=>{const a=document.querySelector('.inbox-dataList a.viewLink[data-mail-id=' + "
                + mid
                + " + ']'); if(a){a.click(); return true;}"
                " const b=[...document.querySelectorAll('a.viewLink')].find(x=>x.getAttribute('data-mail-id')=="
                + mid
                + "); if(b){b.click(); return true;} return false;})()"
            )
        )
    except Exception:
        opened = False
    if not opened:
        try:
            tm.send("Page.navigate", {"url": f"https://temp-mail.org/en/view/{mail_id}"})
        except Exception:
            return ""
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(0.8)
        try:
            u = tm.eval("location.href || ''") or ""
            if "/view/" not in u:
                continue
            txt = tm.eval(
                "(()=>{const i=document.querySelector('.inbox-data-content-intro'); if(!i) return '';"
                " if(((i.innerText||'').trim()).length<=15) return '';"
                " const c=document.querySelector('.inbox-data-content');"
                " return ((c&&c.innerText)||document.body.innerText||'').trim();})()"
            ) or ""
            if len(txt) > 30:
                return txt
        except Exception:
            pass
    return ""


def _raw_temp_mail_alias_token(tm, alias_email, baseline_ids, timeout=150):
    """mail.thc.org alias confirmation mail temp-mail-e ashle tar 6-digit token
    pore. baseline_ids-e na thaka notun mail-e khuje; checked id gulo baseline-e
    add kore rakhe jate abar na khule."""
    deadline = time.time() + timeout
    last_refresh = 0.0
    while time.time() < deadline:
        pause = _net_pause_if_offline("alias confirmation mail wait")
        if pause:
            deadline += pause
        _raw_temp_mail_go_inbox(tm, timeout=20)
        rows = _raw_temp_mail_rows(tm)
        cands = [
            r
            for r in reversed(rows)
            if r.get("id") and r["id"] not in baseline_ids
        ]
        for r in cands:
            rt = (r.get("txt") or "").lower()
            if not any(
                k in rt
                for k in ("confirmation", "mail.thc", "phrack", "confirm", "forward", "token", "alias")
            ):
                continue
            baseline_ids.add(r["id"])
            body = _raw_temp_mail_open_and_read(tm, r["id"])
            flat = re.sub(r"\s+", " ", body or "")
            if alias_email.lower() not in flat.lower():
                log(f"[temp-mail] confirmation mail {alias_email} er na; skip...")
                _raw_temp_mail_go_inbox(tm, timeout=20)
                continue
            log(f"[verify] confirmation mail belongs to {alias_email}: OK")
            m = re.search(r"CONFIRMATION\s+TOKEN\s+(\d{6})", flat, re.I)
            if not m:
                m = re.search(r"token=(\d{6})", flat, re.I)
            if not m:
                m = re.search(r"(?<!\d)(\d{6})(?!\d)", flat)
            if m:
                return m.group(1)
            log("[temp-mail] confirmation mail-e 6-digit code pawa jayni; next mail khujchi...")
            _raw_temp_mail_go_inbox(tm, timeout=20)
        now = time.time()
        if now - last_refresh > 8.0:
            last_refresh = now
            clicked = False
            try:
                clicked = bool(
                    tm.eval(
                        "(()=>{const b=document.querySelector('a.click-to-refresh,button.click-to-refresh');"
                        " if(!b) return false; b.click(); return true;})()"
                    )
                )
            except Exception:
                clicked = False
            if not clicked:
                try:
                    tm.send("Page.reload", {})
                except Exception:
                    pass
        time.sleep(2.0)
    return None


def _raw_create_forwarding_alias(port):
    """temp-mail -> mail.thc.org forwarding alias toiri kore Proton recovery
    email hisebe use korar jonno. Raw CDP only (Playwright chara).
    Return dict: email/alias (handle@domain), handle, domain, temp_email."""
    log("[alias] Proton recovery-er jonno mail.thc.org forwarding alias banachi (temp-mail -> mail.thc.org)...")
    tm = _raw_temp_mail_connect(port)
    thc = None
    try:
        _raw_activate_page(port, "temp-mail")
        time.sleep(0.4)
        _raw_temp_mail_go_inbox(tm, timeout=40)
        temp_email = _raw_temp_mail_address(tm, timeout=45)
        baseline = {r.get("id") for r in _raw_temp_mail_rows(tm) if r.get("id")}
        log(f"[temp-mail] forwarding destination ready: {temp_email} (inbox ids={len(baseline)})")

        t = _raw_page_target(port, "mail.thc.org/console")
        if t is None:
            _cdp_http_json(
                port, f"/json/new?{urllib.parse.quote(THC_CONSOLE_URL, safe='')}", method="PUT"
            )
            time.sleep(2.0)
            t = _raw_page_target(port, "mail.thc.org")
        ws_url = (t or {}).get("webSocketDebuggerUrl")
        if not ws_url:
            raise RuntimeError("mail.thc.org console tab-er CDP URL pawa jayni.")
        thc = RawCDP(ws_url)
        _raw_activate_page(port, "mail.thc.org")
        time.sleep(0.4)
        try:
            thc.send("Page.navigate", {"url": THC_CONSOLE_URL})
        except Exception:
            pass
        if not _raw_thc_wait_form(thc, timeout=30):
            raise RuntimeError("mail.thc.org console form load hoyni.")
        # Domain sob somoy revil.org (currently selected domain na — dropdown theke
        # explicitly revil.org select kore verify kora hoy).
        domain = ALIAS_DOMAIN
        current_domain = ""
        for _ in range(15):
            current_domain = _raw_thc_domain(thc)
            if current_domain:
                break
            time.sleep(0.8)
        if not current_domain:
            raise RuntimeError("mail.thc.org console-e domain combobox pawa jayni.")
        log(f"[alias] mail.thc.org current domain: @{current_domain}; target: @{domain}")
        if not _raw_thc_select_domain(thc, domain):
            raise RuntimeError(
                f"mail.thc.org console-e alias domain '@{domain}' select/verify kora jayni "
                f"(current: @{_raw_thc_domain(thc) or '?'})."
            )

        last_err = ""
        for alias_attempt in range(1, 6):
            if _raw_thc_domain(thc).lower() != domain.lower():
                if not _raw_thc_select_domain(thc, domain):
                    last_err = f"alias domain '@{domain}' select fail"
                    log(f"[alias] attempt {alias_attempt} submit error: {last_err}; page reload kore abar try...")
                    try:
                        thc.send("Page.navigate", {"url": THC_CONSOLE_URL})
                        time.sleep(2.0)
                        _raw_thc_wait_form(thc, 20)
                        _raw_thc_select_domain(thc, domain)
                    except Exception:
                        pass
                    continue
            handle = re.sub(r"[^a-z0-9]", "", generate_github_username())[:20].strip("-")
            if len(handle) < 4:
                handle = f"user{random.randint(1000, 99999)}"
            signup_email = f"{handle}@{domain}"
            log(f"[alias] try {alias_attempt}: {signup_email} -> {temp_email}")

            ok1 = _raw_fill_input(thc, "#name", handle)
            ok2 = _raw_fill_input(thc, "#to", temp_email)
            time.sleep(0.4)
            if not (ok1 and ok2):
                last_err = "alias form field fill/verify fail"
                log(f"[alias] attempt {alias_attempt} submit error: {last_err}; abar try korbo...")
                try:
                    thc.send("Page.navigate", {"url": THC_CONSOLE_URL})
                    time.sleep(2.0)
                    _raw_thc_wait_form(thc, 20)
                except Exception:
                    pass
                continue

            # Submit-er age domain abar verify (revil.org na hole select kore
            # handle/destination abar boshai).
            if _raw_thc_domain(thc).lower() != domain.lower():
                if not _raw_thc_select_domain(thc, domain):
                    last_err = f"alias domain '@{domain}' submit-er age select fail"
                    log(f"[alias] attempt {alias_attempt} submit error: {last_err}; abar try korbo...")
                    try:
                        thc.send("Page.navigate", {"url": THC_CONSOLE_URL})
                        time.sleep(2.0)
                        _raw_thc_wait_form(thc, 20)
                    except Exception:
                        pass
                    continue
                _raw_fill_input(thc, "#name", handle)
                _raw_fill_input(thc, "#to", temp_email)
                time.sleep(0.4)
            log(f"[verify] alias form before submit: OK -> {handle}@{domain} -> {temp_email}")

            clicked = _raw_thc_click_text_btn(thc, ["create alias"])
            log(
                "[alias] Create Alias click kora holo; confirmation code form-er wait korchi..."
                if clicked
                else "[alias] Create Alias button click kora jayni; abar try korbo..."
            )
            if not clicked:
                last_err = "Create Alias button click fail"
                continue

            confirm_ready = False
            rate_msg = ""
            t0 = time.time()
            while time.time() - t0 < 25:
                time.sleep(1.0)
                try:
                    st = thc.eval(
                        "(()=>{const f=document.querySelector('#confirm-otp-form');"
                        " if(!f) return ''; const r=f.getBoundingClientRect();"
                        " return (r.width>0&&r.height>0)?'form':'';})()"
                    ) or ""
                except Exception:
                    st = ""
                if st == "form":
                    confirm_ready = True
                    break
                toast = _raw_thc_toast(thc)
                if toast and any(
                    k in toast.lower()
                    for k in ("rate limit", "too_many_forwarding", "too many", "429")
                ):
                    rate_msg = re.sub(r"\s+", " ", toast)[:200]
                    break

            if rate_msg:
                log(
                    f"[alias] mail.thc.org rate limited: {rate_msg}; temp-mail-er "
                    "bortoman email delete kore notun email niye abar try korbo..."
                )
                try:
                    temp_email = _raw_temp_mail_new_address(tm, temp_email)
                    _raw_temp_mail_go_inbox(tm, timeout=30)
                    baseline = {r.get("id") for r in _raw_temp_mail_rows(tm) if r.get("id")}
                    log(f"[temp-mail] notun destination email ready: {temp_email}")
                except Exception as e:
                    raise RuntimeError(
                        f"mail.thc.org rate limited ebong temp-mail delete kore notun email ana jayni: {e}"
                    )
                last_err = f"rate limited: {rate_msg}"
                try:
                    thc.send("Page.navigate", {"url": THC_CONSOLE_URL})
                    time.sleep(2.0)
                    _raw_thc_wait_form(thc, 20)
                except Exception:
                    pass
                continue

            if not confirm_ready:
                last_err = "confirmation code form asheni (handle taken/error hote pare)"
                try:
                    excerpt = " ".join(
                        (thc.eval("(document.body&&document.body.innerText)||''") or "").split()
                    )[-220:]
                except Exception:
                    excerpt = ""
                log(
                    f"[alias] attempt {alias_attempt} failed: {last_err}; "
                    f"page tail: {excerpt!r}; notun handle diye abar chesta..."
                )
                try:
                    thc.send("Page.navigate", {"url": THC_CONSOLE_URL})
                    time.sleep(2.0)
                    _raw_thc_wait_form(thc, 20)
                except Exception:
                    pass
                continue

            log("[alias] confirmation form ready; temp-mail inbox-e confirmation code khujchi...")
            code = _raw_temp_mail_alias_token(tm, signup_email, baseline, timeout=150)
            if not code:
                last_err = "confirmation email/code temp-mail-e pawa jayni"
                log(f"[alias] attempt {alias_attempt} failed: {last_err}; notun handle diye abar chesta...")
                try:
                    thc.send("Page.navigate", {"url": THC_CONSOLE_URL})
                    time.sleep(2.0)
                    _raw_thc_wait_form(thc, 20)
                except Exception:
                    pass
                continue
            log(f"[verify] alias confirmation code: OK -> {code}")

            code_ok = _raw_fill_input(thc, "#confirm-otp-form input", code)
            if not code_ok:
                log("[alias] confirmation code field-e code boshano jayni (tobu o confirm click korchi)...")
            time.sleep(0.3)
            conf_clicked = _raw_thc_click_text_btn(thc, ["confirm code"])
            if not conf_clicked:
                try:
                    conf_clicked = bool(
                        thc.eval(
                            "(()=>{const b=document.querySelector('button[form=\"confirm-otp-form\"]');"
                            " if(!b) return false; b.click(); return true;})()"
                        )
                    )
                except Exception:
                    conf_clicked = False
            log("[alias] Confirm code clicked; alias creation verify korchi...")
            success = False
            err_seen = ""
            t0 = time.time()
            while time.time() - t0 < 30:
                time.sleep(1.0)
                try:
                    body = thc.eval("(document.body&&document.body.innerText)||''") or ""
                except Exception:
                    body = ""
                low = body.lower()
                toast = (_raw_thc_toast(thc) or "").lower()
                low_all = low + " " + toast
                if "alias created successfully" in low and signup_email.lower() in low:
                    success = True
                    break
                for k in (
                    "invalid code",
                    "incorrect code",
                    "code expired",
                    "verification failed",
                    "confirmation code is invalid",
                    "invalid token",
                    "rate limit",
                    "too_many_forwarding",
                ):
                    if k in low_all:
                        err_seen = k
                        break
                if err_seen:
                    break
            if success:
                log(f"[verify] forwarding alias created: {signup_email} -> {temp_email} -> OK")
                return {
                    "email": signup_email,
                    "alias": signup_email,
                    "handle": handle,
                    "domain": domain,
                    "temp_email": temp_email,
                }
            last_err = err_seen or "alias created confirmation pawa jayni"
            log(f"[alias] attempt {alias_attempt} confirm failed: {last_err}; abar try korchi...")
            if any(k in last_err.lower() for k in ("rate limit", "too_many_forwarding")):
                try:
                    temp_email = _raw_temp_mail_new_address(tm, temp_email)
                    _raw_temp_mail_go_inbox(tm, timeout=30)
                    baseline = {r.get("id") for r in _raw_temp_mail_rows(tm) if r.get("id")}
                except Exception as e:
                    raise RuntimeError(
                        f"Alias confirm rate limited ebong temp-mail notun email ana jayni: {e}"
                    )
            try:
                thc.send("Page.navigate", {"url": THC_CONSOLE_URL})
                time.sleep(2.0)
                _raw_thc_wait_form(thc, 20)
            except Exception:
                pass
        raise RuntimeError(f"Forwarding alias create kora jayni (5 attempt). Last error: {last_err}")
    finally:
        try:
            tm.close()
        except Exception:
            pass
        if thc is not None:
            try:
                thc.close()
            except Exception:
                pass


def _raw_rotate_temp_mail_and_create_alias(port, old_temp_email=""):
    """Verify mail na ele: current temp-mail Delete kore notun address niye,
    sei notun destination diye mail.thc.org-e notun forwarding alias (notun
    handle/email) toiri kore return kore."""
    old_low = (old_temp_email or "").strip().lower()
    tm = _raw_temp_mail_connect(port)
    new_temp = ""
    try:
        _raw_activate_page(port, "temp-mail")
        time.sleep(0.4)
        _raw_temp_mail_go_inbox(tm, timeout=35)
        cur = ""
        try:
            cur = _raw_temp_mail_address(tm, timeout=30)
        except Exception:
            cur = old_temp_email or ""
        if old_low and cur and cur.lower() != old_low:
            new_temp = cur
            log(f"[rotate] temp-mail already notun address-e ache: {new_temp} (old: {old_temp_email})")
        else:
            log(f"[rotate] temp-mail current address Delete kore notun address nichchi (old: {cur or old_temp_email})...")
            for attempt in range(1, 4):
                try:
                    new_temp = _raw_temp_mail_new_address(tm, cur, timeout=60)
                except Exception as e:
                    log(f"[rotate] temp-mail delete/new address attempt {attempt} warning: {e}")
                    new_temp = cur
                if new_temp and new_temp.lower() != (cur or "").lower():
                    break
                log(f"[rotate] notun temp-mail address asheni (attempt {attempt}); abar chesta...")
                time.sleep(2.0)
        if not new_temp or (cur and new_temp.lower() == cur.lower()):
            raise RuntimeError(
                f"Temp-mail delete kore notun address ana jayni (cur={cur!r}, new={new_temp!r})."
            )
        log(f"[rotate] notun temp-mail address ready: {new_temp} (old: {old_temp_email or cur})")
    finally:
        try:
            tm.close()
        except Exception:
            pass
    info = _raw_create_forwarding_alias(port)
    if not info or not info.get("email"):
        raise RuntimeError("Notun forwarding alias toiri kora jayni.")
    log(
        f"[rotate] notun forwarding alias ready: {info.get('email')} -> "
        f"{info.get('temp_email')} (new temp-mail: {new_temp})"
    )
    return info


def _raw_temp_mail_verify_link(
    tm,
    alias_email="",
    expected_proton_email="",
    baseline_ids=None,
    timeout=180,
    exclude=None,
):
    """Temp-mail inbox-e mail.thc.org forwarding-er maddhome asha Proton
    recovery verification mail khule 'Verify email' link ber kore. Link-er
    email= param expected Proton account-er sathe na mille accept kori na."""
    exclude = set(exclude or ())
    baseline = set(baseline_ids or ())
    expected_low = (expected_proton_email or "").strip().lower()
    deadline = time.time() + timeout
    last_refresh = 0.0
    last_log = 0.0
    while time.time() < deadline:
        pause = _net_pause_if_offline("recovery verify mail wait")
        if pause:
            deadline += pause
        _raw_temp_mail_go_inbox(tm, timeout=25)
        try:
            rows = _raw_temp_mail_rows(tm)
        except Exception:
            rows = []
        cands = [
            r for r in reversed(rows) if r.get("id") and r["id"] not in baseline
        ]
        for r in cands:
            rt = (r.get("txt") or "").lower()
            if not any(
                k in rt
                for k in ("verify your recovery email", "verify.proton.me", "proton")
            ):
                continue
            baseline.add(r["id"])
            body = _raw_temp_mail_open_and_read(tm, r["id"])
            flat = re.sub(r"\s+", " ", body or "")
            links = []
            try:
                raw_links = tm.eval(
                    "(()=>[...document.querySelectorAll('.inbox-data-content a, .inbox-data-content-intro a')]"
                    ".map(a=>a.href||''))()"
                ) or []
            except Exception:
                raw_links = []
            for href in raw_links:
                if "verify-email" in (href or "").lower():
                    links.append(href)
            for m in re.finditer(r"https?://account\.proton\.me/verify-email\S+", flat):
                links.append(m.group(0))
            log(
                f"[temp-mail] forwarded mail open holo ({len(flat)} chars, links={len(links)})"
            )
            for raw_href in links:
                try:
                    href = html.unescape(raw_href)
                except Exception:
                    href = raw_href
                em = _gmail_verify_link_email(href)
                if expected_low and em != expected_low:
                    log(
                        f"[temp-mail] verify link onno account-er ({em or '?'}); expected "
                        f"{expected_low} — accept korchi na"
                    )
                    continue
                if href in exclude:
                    continue
                log(
                    f"[temp-mail] forwarded Proton recovery verify link pawa gyeche "
                    f"({len(href)} chars, email={em or '-'})"
                )
                return href
            _raw_temp_mail_go_inbox(tm, timeout=25)
        now = time.time()
        if now - last_refresh > 8.0:
            last_refresh = now
            clicked = False
            try:
                clicked = bool(
                    tm.eval(
                        "(()=>{const b=document.querySelector('a.click-to-refresh,button.click-to-refresh');"
                        " if(!b) return false; b.click(); return true;})()"
                    )
                )
            except Exception:
                clicked = False
            if not clicked:
                try:
                    tm.send("Page.reload", {})
                except Exception:
                    pass
            if now - last_log > 12:
                last_log = now
                rem = max(0, int(deadline - now))
                unseen = len([x for x in rows if x.get("id") not in baseline])
                log(
                    f"[temp-mail] forwarded Proton recovery mail-er wait... "
                    f"(rows={len(rows)}, unseen={unseen}, {rem}s baki)"
                )
        time.sleep(2.0)
    raise RuntimeError(
        f"Temp-mail-e forwarded Proton recovery verify mail/link pawa jayni "
        f"(alias={alias_email or '-'}, expected={expected_proton_email or '-'}, {timeout}s)."
    )


def _net_pause_if_offline(label="wait"):
    """Internet connection nei hole connection asha porjonto wait kore kotokhon
    wait kora holo (seconds) return kore — deadline-based loop-e deadline barate
    use hoy."""
    if flow_network is None:
        return 0.0
    try:
        if flow_network.is_online():
            return 0.0
        t0 = time.time()
        log(
            f"[net] Internet connection nei ({label}) — connection asha porjonto "
            "wait korchi (auto stop korbe na)..."
        )
        flow_network.wait_for_online(log_fn=log, label=label)
        return max(0.0, time.time() - t0)
    except Exception as e:
        log(f"[net] offline wait warning: {e}")
        return 0.0


def _raw_eval_truthy(page, js_expr, context_id=None):
    try:
        if context_id is not None:
            return bool(page.eval(js_expr, context_id=context_id))
        return bool(page.eval(js_expr))
    except Exception:
        return False


def _raw_wait_js(page, js_expr, timeout=2.0, interval=0.4):
    end = time.time() + max(0.0, float(timeout))
    last_net_check = 0.0
    while True:
        if _raw_eval_truthy(page, js_expr):
            return True
        now = time.time()
        # Internet connection chole gele auto-fail na kore connection wait kori
        # ebong page load complete howa porjonto wait barai.
        if flow_network is not None and (now - last_net_check) >= 2.0:
            last_net_check = now
            if not flow_network.is_online():
                log(
                    "[net] Wait-er somoy internet connection nei — connection asha "
                    "porjonto wait kore abar check korchi..."
                )
                try:
                    flow_network.wait_for_online(log_fn=log, label="page wait")
                except Exception:
                    pass
                end = time.time() + max(float(timeout), 8.0)
                last_net_check = time.time()
                continue
        if time.time() >= end:
            if flow_network is not None and not flow_network.is_online():
                try:
                    flow_network.wait_for_online(log_fn=log, label="page wait")
                except Exception:
                    pass
                end = time.time() + max(float(timeout), 8.0)
                last_net_check = time.time()
                continue
            return False
        time.sleep(interval)


def _raw_click_hybrid(
    page,
    js_find_expr,
    label,
    verify_js=None,
    wait=1.5,
    attempts=3,
    verify_timeout=None,
    allow_dom=True,
    required=True,
    log_prefix="[click]",
):
    """Hybrid click (raw-CDP page): trusted CDP mouse click primary ->
    verify_js diye expected state check -> fail hole DOM element.click()
    fallback + verify -> abar fail hole retry.

    verify_js na dile CDP click kore wait kore return kore (purono
    _raw_click_element-er moto)."""
    if verify_timeout is None:
        verify_timeout = max(1.0, float(wait))
    found_any = False
    for attempt in range(1, int(attempts) + 1):
        try:
            page.eval(
                "(()=>{const e=(" + js_find_expr + "); if(e) e.scrollIntoView({block:'center'});})()"
            )
        except Exception:
            pass
        time.sleep(0.5)
        try:
            r = page.eval(
                "(()=>{const e=(" + js_find_expr + "); if(!e) return null;"
                " const b=e.getBoundingClientRect(); if(b.width<=0||b.height<=0) return null;"
                " return {x:b.x+b.width/2, y:b.y+b.height/2};})()"
            )
        except Exception:
            r = None
        if not r:
            log(f"{log_prefix} {label}: element ekhono pawa jayni (try {attempt}/{attempts})...")
            time.sleep(0.7)
            continue
        found_any = True
        try:
            page.click(r["x"], r["y"], human=False)
        except Exception as e:
            log(f"{log_prefix} {label}: CDP click warning (try {attempt}): {e}")
        if not verify_js:
            time.sleep(wait)
            return True
        if _raw_wait_js(page, verify_js, verify_timeout):
            log(f"{log_prefix} {label}: CDP click verified (try {attempt}).")
            return True
        log(
            f"{log_prefix} {label}: CDP click-er por verify hoyni "
            f"(try {attempt}/{attempts}); DOM fallback..."
        )
        if allow_dom:
            try:
                clicked = page.eval(
                    "(()=>{const e=(" + js_find_expr + "); if(!e) return false;"
                    " if(e.disabled) return false; e.click(); return true;})()"
                )
            except Exception as e:
                clicked = False
                log(f"{log_prefix} {label}: DOM click warning: {e}")
            if clicked and _raw_wait_js(page, verify_js, verify_timeout):
                log(f"{log_prefix} {label}: DOM fallback click verified (try {attempt}).")
                return True
        time.sleep(0.7)
    if required:
        if not found_any:
            raise RuntimeError(f"{label} pawa jayni / visible na.")
        raise RuntimeError(f"{label} click verify kora jayni (CDP + DOM fallback fail).")
    return False


def _raw_click_element(
    page,
    js_find_expr,
    label,
    wait=1.5,
    verify_js=None,
    verify_timeout=None,
    allow_dom=True,
    attempts=3,
    required=True,
):
    return _raw_click_hybrid(
        page,
        js_find_expr,
        label,
        verify_js=verify_js,
        wait=wait,
        attempts=attempts,
        verify_timeout=verify_timeout,
        allow_dom=allow_dom,
        required=required,
        log_prefix="[click]",
    )


GMAIL_RECOVERY_SEARCH_QUERY = 'from:verify.proton.me "Verify your recovery email"'


def _gmail_recovery_search_url(alias=""):
    q = GMAIL_RECOVERY_SEARCH_QUERY
    if alias:
        q = f"to:{alias} {q}"
    return "https://mail.google.com/mail/u/0/#search/" + urllib.parse.quote(q, safe="")


def _gmail_nav(gm, url):
    """Gmail SPA-te hash-only Page.navigate ignore hote pare (thread view ba
    onno hash theke search-e ferot na jete pare). Tai mail.google.com-e thakle
    about:blank diye full reload kori, tarpor search URL khuli."""
    try:
        cur = gm.eval("location.href || ''") or ""
    except Exception:
        cur = ""
    if cur.startswith("https://mail.google.com/"):
        try:
            gm.send("Page.navigate", {"url": "about:blank"})
            time.sleep(0.6)
        except Exception:
            pass
    gm.send("Page.navigate", {"url": url})


def _gmail_verify_link_email(href):
    try:
        pu = urllib.parse.urlparse(href)
        qs = urllib.parse.parse_qs(pu.query)
        return ((qs.get("email") or [""])[0] or "").strip().lower()
    except Exception:
        return ""


def _gmail_recovery_rows(gm):
    try:
        return (
            gm.eval(
                "(()=>[...document.querySelectorAll('tr.zA')].filter(r=>r.offsetWidth>0)"
                ".map(r=>{const q=r.getBoundingClientRect(); return {"
                " id: r.getAttribute('data-legacy-thread-id') || r.getAttribute('data-thread-id') || '',"
                " txt: (r.innerText||'').replace(/\\s+/g,' ').slice(0,300),"
                " x: q.x + Math.min(q.width/2, 160), y: q.y + q.height/2};}))()"
            )
            or []
        )
    except Exception:
        return []


def _gmail_wait_rows(gm, timeout=20):
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(1.5)
        try:
            u = gm.eval("location.href || ''") or ""
        except Exception:
            u = ""
        if "accounts.google.com" in u or "ServiceLogin" in u:
            log("[gmail] Gmail login page ? Opera te manually login korun; wait korchi...")
            time.sleep(6)
            continue
        rows = _gmail_recovery_rows(gm)
        if rows:
            return rows
    return []


def gmail_recovery_baseline(port, alias=""):
    """Verify with email click-er age Gmail search-e je recovery mail row
    gulo already ache segulo baseline hisebe record kori (purono mail click
    na korte). alias dile oi alias-e asha mail-er row gulo record hoy."""
    gm = _gmail_raw_tab(port)
    try:
        _gmail_nav(gm, _gmail_recovery_search_url(alias))
        rows = _gmail_wait_rows(gm, timeout=28)
        base = {(r.get("id") or r.get("txt") or "") for r in rows}
        log(f"[gmail] recovery search baseline rows: {len(base)} (alias={alias or '-'})")
        return base
    finally:
        try:
            gm.close()
        except Exception:
            pass


def _gmail_row_fp(r):
    return r.get("id") or r.get("txt") or ""


def gmail_recovery_verify_link(
    port,
    baseline=None,
    timeout=180,
    alias="",
    expected_proton_email="",
    exclude=None,
):
    """Gmail raw-CDP: `to:<alias> from:verify.proton.me "Verify your recovery
    email"` search kore sure kori mail ti thik oi alias-e esheche, tarpor sei
    mail-er body theke 'Verify email' link ber kori. Link-er `email=` param
    expected Proton account-er sathe na mille accept kori na (onno account
    verify hoye jabar bug theke bachte). `exclude`-e age try kora link thake,
    segulo bad diye notun mail-er link-i newa hoy."""
    exclude = set(exclude or ())
    baseline = baseline or set()
    expected_low = (expected_proton_email or "").strip().lower()
    gm = _gmail_raw_tab(port)
    try:
        t_start = time.time()
        alias_search_url = _gmail_recovery_search_url(alias)
        generic_search_url = _gmail_recovery_search_url("")
        search_url = alias_search_url
        used_generic = False
        log(
            f"[gmail] Proton recovery mail khujchi ? "
            f"{('to:' + alias) if alias else 'all aliases'} "
            f"(expected={expected_proton_email or '-'}, baseline {len(baseline)})..."
        )
        deadline = time.time() + timeout
        attempt = 0
        last_log = 0.0
        last_reject_log = 0.0
        while time.time() < deadline:
            attempt += 1
            # dot/googlemail alias-e Gmail-er `to:` search majhe majhe match na
            # korte pare — tokhon generic Proton recovery search-e switch kori.
            # Link extraction-e `email=` param expected account-er sathe milie
            # newa hoy, tai generic search-o safe.
            if (
                alias
                and not used_generic
                and (time.time() - t_start) > min(45.0, max(15.0, timeout * 0.4))
            ):
                used_generic = True
                search_url = generic_search_url
                log(
                    "[gmail] to:<alias> search-e mail asheni; generic Proton recovery "
                    "search-e switch korchi..."
                )
            try:
                _gmail_nav(gm, search_url)
            except Exception as e:
                log(f"[gmail] recovery search navigate warning: {e}")
            rows = _gmail_wait_rows(gm, timeout=25)
            target = None
            for r in rows:
                txt = (r.get("txt") or "").lower()
                if "verify your recovery email" not in txt:
                    continue
                # alias-specific search-e row ti oi alias-er mail-er thread;
                # alias chara/generic search hole baseline diye notun row khuji,
                # generic search-e body link filter expected email diye hoy.
                if (
                    (alias and not used_generic)
                    or _gmail_row_fp(r) not in baseline
                    or used_generic
                ):
                    target = r
                    break
            if target:
                log(
                    f"[gmail] recovery mail paoa gyeche ({('to:' + alias) if alias else 'any'}): "
                    f"{target.get('txt', '')[:150]!r}"
                )
                rr = None
                for _ in range(4):
                    try:
                        rr = gm.eval(
                            "(()=>{const rows=[...document.querySelectorAll('tr.zA')].filter(r=>r.offsetWidth>0);"
                            " const r=rows.find(x=>{const t=(x.innerText||'').toLowerCase();"
                            " return t.includes('verify your recovery email')});"
                            " if(!r) return null; r.scrollIntoView({block:'center'});"
                            " const q=r.getBoundingClientRect();"
                            " return {x:q.x+Math.min(q.width/2,160), y:q.y+q.height/2};})()"
                        )
                    except Exception:
                        rr = None
                    if rr:
                        break
                    time.sleep(1.0)
                if rr:
                    try:
                        gm.click(rr["x"], rr["y"], human=False)
                    except Exception as e:
                        log(f"[gmail] recovery mail click warning: {e}")
                    link = None
                    t0 = time.time()
                    while time.time() - t0 < 20:
                        time.sleep(1.2)
                        try:
                            bodies = gm.eval(
                                "(()=>[...document.querySelectorAll('div.a3s')].map((b,bi)=>({"
                                " bi, links:[...b.querySelectorAll('a')].map(a=>a.href||'')"
                                " .filter(h=>/account\\.proton\\.me\\/verify-email/i.test(h))}"
                                ")).filter(x=>x.links.length))()"
                            ) or []
                        except Exception:
                            bodies = []
                        # newest message body age (DOM-e oldest->newest)
                        for body in reversed(bodies):
                            for raw_href in reversed(body.get("links") or []):
                                try:
                                    href = html.unescape(raw_href)
                                except Exception:
                                    href = raw_href
                                em = _gmail_verify_link_email(href)
                                if expected_low and em != expected_low:
                                    if time.time() - last_reject_log > 8:
                                        last_reject_log = time.time()
                                        log(
                                            f"[gmail] verify link onno account-er ({em or '?'}); "
                                            f"expected {expected_low} ? accept korchi na"
                                        )
                                    continue
                                if href in exclude:
                                    continue
                                link = href
                                break
                            if link:
                                break
                        if link:
                            break
                    if link:
                        log(
                            f"[gmail] recovery verify link found ({len(link)} chars) "
                            f"for to:{alias or '-'} / email={expected_low or '-'}"
                        )
                        return link
                    log("[gmail] recovery mail open hoise kintu thik verify link pawa jayni; abar chesta...")
            if time.time() - last_log > 12:
                last_log = time.time()
                rem = max(0, int(deadline - time.time()))
                log(
                    f"[gmail] {('to:' + alias) if alias else 'recovery'} verification mail "
                    f"ekhono asheni (attempt {attempt}, {rem}s baki)..."
                )
            time.sleep(2.0)
        raise RuntimeError(
            f"Gmail-e Proton recovery verification mail/link pawa jayni "
            f"(alias={alias or '-'}, expected={expected_proton_email or '-'}, {timeout}s)."
        )
    finally:
        try:
            gm.close()
        except Exception:
            pass


def finish_proton_recovery_raw(page, port, password, proton_email=""):
    """Security center -> Account recovery -> Email verification -> forwarding
    alias (temp-mail -> mail.thc.org, domain revil.org; Gmail fallback) diye
    recovery email add -> (password re-auth hole Authenticate) -> Verify with
    email -> forwarded 'Verify email' link -> Proton page-e navigate kore
    recovery email verified kore, status page-e Verified confirm kore tarpor
    Back to inbox.

    Recovery email page (#recovery-email-input) already open thakle step 1-3
    skip kore direct email add/verify theke shuru kore (resume mode)."""
    log("[proton] security center -> Account recovery -> Email verification shuru...")
    # Resume mode: recovery email page already open hole step 1-3 skip kori
    recovery_email_url = ""
    resume_open = False
    try:
        resume_open = bool(
            page.eval(
                "(()=>{const e=document.querySelector('#recovery-email-input');"
                " if(!e) return false; const r=e.getBoundingClientRect();"
                " return r.width>0&&r.height>0;})()"
            )
        )
    except Exception:
        resume_open = False
    if resume_open:
        try:
            recovery_email_url = page.eval("location.href || ''") or ""
        except Exception:
            recovery_email_url = ""
        log(
            "[proton] Recovery email page already open — step 1-3 skip korchi "
            f"(url: {recovery_email_url.split('#', 1)[0][:110]!r})"
        )
        if proton_email:
            acct_ok = False
            t0 = time.time()
            while time.time() - t0 < 15:
                try:
                    hdr = (
                        page.eval("(document.body&&document.body.innerText)||''") or ""
                    ).lower()
                except Exception:
                    hdr = ""
                if proton_email.lower() in hdr:
                    acct_ok = True
                    break
                time.sleep(0.7)
            if not acct_ok:
                raise RuntimeError(
                    f"Recovery page-e expected account ({proton_email}) nei — onno account khula ache."
                )
            log(f"[verify] Recovery page account match: OK -> {proton_email}")
    else:
        # 1) Security center drawer button — hybrid click (trusted CDP primary,
        # verify fail hole DOM click fallback + retry).
        sec_js = (
            "document.querySelector('[data-testid=\"security-center-drawer-app-button:security-center-icon\"]')"
        )
        drawer_js = "(()=>{const b=(document.body.innerText||'').toLowerCase(); return b.includes('account recovery');})()"
        drawer_open = _raw_eval_truthy(page, drawer_js)
        if not drawer_open:
            try:
                _raw_click_element(
                    page,
                    sec_js,
                    "Security center",
                    wait=0.8,
                    verify_js=drawer_js,
                    verify_timeout=4.0,
                    attempts=4,
                )
                drawer_open = True
            except Exception as e:
                log(f"[proton] security center open warning: {e}")
        if not drawer_open:
            drawer_open = _raw_wait_js(page, drawer_js, 8.0)

        # 2) Account recovery click
        ar_js = (
            "[...document.querySelectorAll('button,a,[role=\"button\"],span,div')]"
            ".filter(e=>{const r=e.getBoundingClientRect(); return r.width>0&&r.height>0&&/^account recovery$/i.test((e.innerText||'').trim());})"
            ".pop()"
        )
        recovery_landed_js = (
            "(()=>{const u=location.href||''; const t=(document.body&&document.body.innerText)||'';"
            " return u.includes('/recovery')"
            " || /password reset options/i.test(t) || /add an email address/i.test(t)"
            " || (/email verification/i.test(t) && /recovery phrase/i.test(t));})()"
        )
        _raw_click_element(
            page,
            ar_js,
            "Account recovery",
            wait=1.0,
            verify_js=recovery_landed_js,
            verify_timeout=10.0,
            attempts=3,
        )
        # wait recovery page + tar content (skeleton loading) load howa porjonto
        t0 = time.time()
        url_ok = False
        while time.time() - t0 < 30:
            try:
                u = page.eval("location.href || ''") or ""
            except Exception:
                u = ""
            if "account.proton.me" in u and "/recovery" in u:
                url_ok = True
                break
            time.sleep(0.5)
        t0 = time.time()
        while time.time() - t0 < 30:
            try:
                loaded = bool(
                    page.eval(
                        "(()=>{const t=(document.body&&document.body.innerText)||'';"
                        " return /password reset options/i.test(t) || /add an email address/i.test(t)"
                        " || (/email verification/i.test(t) && /recovery phrase/i.test(t));})()"
                    )
                )
            except Exception:
                loaded = False
            if loaded:
                break
            time.sleep(0.7)
        if not url_ok:
            log("[proton] recovery URL check warning; tab-er content dekhe proceed korchi...")
        if proton_email:
            acct_ok = False
            t0 = time.time()
            while time.time() - t0 < 15:
                try:
                    hdr = (page.eval("(document.body&&document.body.innerText)||''") or "").lower()
                except Exception:
                    hdr = ""
                if proton_email.lower() in hdr:
                    acct_ok = True
                    break
                time.sleep(0.7)
            if not acct_ok:
                raise RuntimeError(
                    f"Recovery page-e expected account ({proton_email}) nei — onno account khula ache."
                )
            log(f"[verify] Recovery page account match: OK -> {proton_email}")

        # 3) Email verification click (row/button — "Add an email address" o support)
        ev_find_js = (
            "(()=>{const vis=e=>{try{const r=e.getBoundingClientRect(); const cs=getComputedStyle(e);"
            " return r.width>0&&r.height>0&&cs.visibility!=='hidden'&&cs.display!=='none'&&cs.opacity!=='0';}catch(x){return false;}};"
            " let els=[...document.querySelectorAll('button,[role=\"button\"],a,li,div,span,h3,h4,p')].filter(e=>{"
            "  const t=(e.innerText||'').trim(); return vis(e) && t.length<200 && /email verification/i.test(t) && !/sms/i.test(t);});"
            " els.sort((a,b)=>((a.innerText||'').length-(b.innerText||'').length));"
            " let e=els.find(x=>/^email verification$/i.test((x.innerText||'').trim())) || els[0];"
            " if(!e){ els=[...document.querySelectorAll('button,[role=\"button\"],a,div,span')].filter(e=>{"
            "  const t=(e.innerText||'').trim(); return vis(e) && t.length<120 && /add an email address/i.test(t);});"
            "  e=els[0]; }"
            " if(!e) return null; const c=e.closest('button,[role=\"button\"],a,li') || e;"
            " const r=c.getBoundingClientRect(); if(r.width<=0||r.height<=0) return null;"
            " return c;})()"
        )
        ev_input_js = "!!document.querySelector('#recovery-email-input')"
        ev_clicked = False
        for ev_try in range(1, 11):
            time.sleep(1.0)
            try:
                exists = bool(page.eval("!!(" + ev_find_js + ")"))
            except Exception as e:
                exists = False
                log(f"[proton] Email verification row check warning: {e}")
            if not exists:
                log(f"[proton] Email verification row ekhono asheni (try {ev_try}/10); wait korchi...")
                try:
                    page.eval("window.scrollTo(0,0)")
                except Exception:
                    pass
                continue
            log(f"[proton] Email verification hybrid click korchi (try {ev_try})...")
            try:
                _raw_click_element(
                    page,
                    ev_find_js,
                    "Email verification row",
                    wait=0.8,
                    verify_js=ev_input_js,
                    verify_timeout=7.0,
                    attempts=2,
                )
                ev_clicked = True
                break
            except Exception as e:
                log(f"[proton] click-er por email input asheni (try {ev_try}); abar try korchi... ({e})")
            try:
                page.eval("window.scrollTo(0,0)")
            except Exception:
                pass
        if not ev_clicked:
            raise RuntimeError("Email verification row/input open kora jayni.")
        # Email verification page-er URL (`/u/N/mail/recovery/email`) dhore rakhi —
        # verify link click-er por ei page-e giyei actual 'Verified' status check
        # korte hobe. (`/mail/recovery` checklist page-e 'Verified' text thake na.)
        recovery_email_url = ""
        try:
            recovery_email_url = page.eval("location.href || ''") or ""
        except Exception:
            recovery_email_url = ""
        log(
            f"[verify] Email verification page URL: "
            f"{recovery_email_url.split('#', 1)[0][:110]!r}"
        )

    # 4) Recovery email = Gmail alias. Method order:
    # plus -> dot -> dot_plus -> googlemail. Ekta method-e Proton reject
    # korle (ba 'Verify with email' na ele) porer method diye abar try hobe.
    temp_email = ""

    vwe_js = (
        "[...document.querySelectorAll('button')].filter(b=>b.offsetWidth>0)"
        ".find(b=>/^verify with email$/i.test((b.innerText||'').trim()))"
    )
    add_js = (
        "[...document.querySelectorAll('button')].filter(b=>b.offsetWidth>0)"
        ".find(b=>/^add and verify$/i.test((b.innerText||'').trim()))"
    )
    verify_row_js = (
        "[...document.querySelectorAll('button')].filter(b=>b.offsetWidth>0)"
        ".find(b=>/^verify$/i.test((b.innerText||'').trim()))"
    )
    auth_js = (
        "[...document.querySelectorAll('button')].filter(b=>b.offsetWidth>0)"
        ".find(b=>/^authenticate$/i.test((b.innerText||'').trim()))"
    )

    def _btn_state(js):
        try:
            return page.eval(
                "(()=>{const e=(" + js + "); if(!e) return null;"
                " const r=e.getBoundingClientRect(); if(r.width<=0||r.height<=0) return null;"
                " return {disabled:!!e.disabled};})()"
            )
        except Exception:
            return None

    def _pw_visible():
        try:
            return bool(
                page.eval(
                    "(()=>{const e=document.querySelector('#password'); if(!e) return false;"
                    " const r=e.getBoundingClientRect(); return r.width>0&&r.height>0;})()"
                )
            )
        except Exception:
            return False

    def _page_tail():
        try:
            return " ".join((page.eval("(document.body && document.body.innerText) || ''") or "").split())[-450:]
        except Exception:
            return ""

    def _field_value():
        try:
            return (
                page.eval("(document.querySelector('#recovery-email-input')||{}).value || ''") or ""
            ).strip()
        except Exception:
            return ""

    def _fill_recovery_email(addr):
        # temp-mail/thc tab theke ferot asar por Proton tab ke sothik vabe
        # foreground-e ani (hidden/background tab-e keyboard focus miss hote pare).
        try:
            _raw_activate_page(port, "account.proton.me")
            page.send("Page.bringToFront", {})
        except Exception:
            pass
        time.sleep(0.9)

        def _focus_input(tag):
            er = page.eval(
                "(()=>{const e=document.querySelector('#recovery-email-input'); if(!e) return null;"
                " e.scrollIntoView({block:'center'}); const r=e.getBoundingClientRect();"
                " if(r.width<=0||r.height<=0) return null;"
                " return {x:r.x+r.width/2,y:r.y+r.height/2};})()"
            )
            if not er:
                return False
            # scrollIntoView smooth hole rect change hote pare — ektu pore fresh rect ni
            time.sleep(0.25)
            er2 = page.eval(
                "(()=>{const e=document.querySelector('#recovery-email-input'); if(!e) return null;"
                " const r=e.getBoundingClientRect();"
                " if(r.width<=0||r.height<=0) return null;"
                " return {x:r.x+r.width/2,y:r.y+r.height/2};})()"
            )
            if er2:
                er = er2
            page.click(er["x"], er["y"], human=False)
            time.sleep(0.4)
            focused = bool(
                page.eval(
                    "(()=>{const e=document.querySelector('#recovery-email-input');"
                    " return !!(e && (document.activeElement===e || (document.activeElement&&document.activeElement.id==='recovery-email-input')));})()"
                )
            )
            if not focused:
                log(
                    f"[proton] Recovery email input click-e focus hoyni ({tag}); "
                    "JS focus fallback..."
                )
                try:
                    page.eval(
                        "(()=>{const e=document.querySelector('#recovery-email-input'); if(!e) return false;"
                        " e.scrollIntoView({block:'center'}); e.focus(); return true;})()"
                    )
                except Exception:
                    pass
                time.sleep(0.25)
                # JS focus-er por real click ekbar abar chesta (trusted focus)
                try:
                    page.click(er["x"], er["y"], human=False)
                    time.sleep(0.3)
                except Exception:
                    pass
            return True

        def _clear_and_type(addr, delay_ms):
            try:
                page.clear_focused_with_ctrl_a()
            except Exception:
                pass
            time.sleep(0.15)
            page.type_text(addr, delay_ms=delay_ms)
            time.sleep(0.6)

        # Raw typing 2 bar chesta — focus/tab activation race hole porer try-te
        # thik hoye jay. DOM fallback shudhu sesh upay (React state stale hoy).
        for fill_try in range(1, 3):
            try:
                _raw_activate_page(port, "account.proton.me")
                page.send("Page.bringToFront", {})
            except Exception:
                pass
            if not _focus_input(f"try {fill_try}"):
                time.sleep(0.8)
                continue
            _clear_and_type(addr, delay_ms=55 if fill_try == 1 else 70)
            got = _field_value()
            if got.lower() == addr.lower():
                return True
            log(
                f"[proton] Recovery email field mismatch (typing try {fill_try}, "
                f"got {got!r}); abar likhchi..."
            )

        # Trusted CDP insertText (beforeinput/input event thik moto fire kore,
        # tai React-controlled form-er state update hoy).
        try:
            if _focus_input("insertText"):
                try:
                    page.clear_focused_with_ctrl_a()
                except Exception:
                    pass
                time.sleep(0.15)
                page.send("Input.insertText", {"text": addr})
                time.sleep(0.6)
                got_ins = _field_value()
                if got_ins.lower() == addr.lower():
                    log(
                        "[proton] Recovery email field: Input.insertText fallback OK "
                        f"-> {addr}"
                    )
                    return True
                log(
                    f"[proton] Recovery email Input.insertText mismatch (got {got_ins!r}); "
                    "DOM fallback chesta..."
                )
        except Exception as ie:
            log(f"[proton] Recovery email Input.insertText warning: {ie}")

        # Sesh upay: native value setter + input/change/blur event (React state
        # update korar jonno blur-o dispatch kori).
        try:
            dom_ok = page.eval(
                "(()=>{const e=document.querySelector('#recovery-email-input'); if(!e) return false;"
                " const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;"
                " set.call(e, " + json.dumps(addr) + ");"
                " e.dispatchEvent(new Event('input',{bubbles:true}));"
                " e.dispatchEvent(new Event('change',{bubbles:true}));"
                " e.focus();"
                " e.dispatchEvent(new Event('blur',{bubbles:true})); return true;})()"
            )
            time.sleep(0.5)
            got_dom = _field_value()
            if dom_ok and got_dom.lower() == addr.lower():
                log(
                    "[proton] Recovery email field: DOM input-event fallback OK "
                    f"-> {addr}"
                )
                return True
        except Exception as de:
            log(f"[proton] Recovery email DOM fallback warning: {de}")
        return False

    def _add_effect_js(addr):
        """'Add and verify' click-er effect dhora: password modal, 'Verify with
        email'/'Verify' button, read-only email row, ba Unverified row."""
        addr_low = json.dumps((addr or "").strip().lower())
        return (
            "(()=>{"
            "const vis=e=>{try{const r=e.getBoundingClientRect(); return r.width>0&&r.height>0;}catch(x){return false;}};"
            "const pw=document.querySelector('#password');"
            "const inp=document.querySelector('#recovery-email-input');"
            "const btns=[...document.querySelectorAll('button,[role=\"button\"]')].filter(vis)"
            " .map(b=>((b.innerText||'').trim()).toLowerCase());"
            "const body=((document.body&&document.body.innerText)||'').toLowerCase();"
            "return !!((pw&&vis(pw)) || btns.includes('verify with email') || btns.includes('verify')"
            " || (inp && inp.readOnly)"
            " || (body.includes(" + addr_low + ") && /unverified|not verified/.test(body)));})()"
        )

    def _click_add_and_verify(addr, label="Add and verify"):
        """Add and verify click robust: input value + button enabled check,
        tarpor hybrid click (CDP -> DOM fallback) + state change verify."""
        if _field_value().lower() != addr.lower():
            log(f"[proton] {label}: email field empty/mismatch; abar fill korchi...")
            if not _fill_recovery_email(addr):
                return False
        # DOM fallback-er por Proton validation debounce hote pare — button
        # enabled howa porjonto wait kori, disabled thakle field abar fill kori.
        st = None
        for ready_try in range(1, 3):
            t_wait = time.time()
            while time.time() - t_wait < 8.0:
                st = _btn_state(add_js)
                if st and not st.get("disabled"):
                    break
                time.sleep(0.4)
            if st and not st.get("disabled"):
                break
            log(
                f"[proton] {label} button disabled/nei (ready try {ready_try}); "
                "email field abar fill korchi..."
            )
            if not _fill_recovery_email(addr):
                return False
        if not st or st.get("disabled"):
            log(f"[proton] {label} button ekhono disabled; click kora jacche na.")
            return False
        try:
            _raw_click_element(
                page,
                add_js,
                label,
                wait=1.0,
                verify_js=_add_effect_js(addr),
                verify_timeout=4.5,
                attempts=3,
                allow_dom=True,
            )
            log(f"[proton] {label}: click verified (modal/verify/row state).")
            return True
        except Exception as e:
            log(f"[proton] {label} click verify hoyni: {e}")
            return False

    def _pw_value():
        try:
            return page.eval("(document.querySelector('#password')||{}).value || ''") or ""
        except Exception:
            return ""

    def _fill_reauth_password(password):
        """Password re-auth modal-er #password field e password boshai.
        Hidden/background tab e raw CDP key event miss hole trusted
        Input.insertText, tarpor DOM native setter fallback use kori."""
        try:
            _raw_activate_page(port, "account.proton.me")
            page.send("Page.bringToFront", {})
        except Exception:
            pass
        time.sleep(0.5)
        for pw_try in range(1, 3):
            pr = page.eval(
                "(()=>{const e=document.querySelector('#password'); if(!e) return null;"
                " e.scrollIntoView({block:'center'}); const r=e.getBoundingClientRect();"
                " if(r.width<=0||r.height<=0) return null;"
                " return {x:r.x+r.width/2,y:r.y+r.height/2};})()"
            )
            if not pr:
                time.sleep(0.5)
                continue
            try:
                page.click(pr["x"], pr["y"], human=False)
            except Exception:
                pass
            time.sleep(0.3)
            focused = bool(
                page.eval(
                    "(()=>{const e=document.querySelector('#password');"
                    " return !!(e && document.activeElement===e);})()"
                )
            )
            if not focused:
                log(
                    f"[proton] password input click-e focus hoyni (try {pw_try}); "
                    "JS focus fallback..."
                )
                try:
                    page.eval(
                        "(()=>{const e=document.querySelector('#password'); if(!e) return false;"
                        " e.scrollIntoView({block:'center'}); e.focus(); return true;})()"
                    )
                except Exception:
                    pass
                time.sleep(0.25)
            try:
                page.clear_focused_with_ctrl_a()
            except Exception:
                pass
            time.sleep(0.15)
            try:
                page.type_text(password, delay_ms=55 if pw_try == 1 else 75)
            except Exception:
                pass
            time.sleep(0.5)
            got_pw = _pw_value()
            if got_pw == password:
                log("[verify] Proton password field: OK (hidden)")
                return True
            log(
                f"[proton] password field mismatch (typing try {pw_try}, "
                f"len={len(got_pw)}); insertText fallback chesta..."
            )
            # Hidden/background tab e raw key event miss hole trusted CDP
            # Input.insertText diye boshai (beforeinput/input event fire hoy).
            try:
                page.eval(
                    "(()=>{const e=document.querySelector('#password');"
                    " if(e){ e.focus(); } return true;})()"
                )
                time.sleep(0.15)
                try:
                    page.clear_focused_with_ctrl_a()
                except Exception:
                    pass
                time.sleep(0.15)
                page.send("Input.insertText", {"text": password})
                time.sleep(0.5)
                got_ins = _pw_value()
                if got_ins == password:
                    log("[verify] Proton password field: Input.insertText fallback OK (hidden)")
                    return True
                log(
                    f"[proton] password field insertText mismatch "
                    f"(len={len(got_ins)}); abar type korchi..."
                )
            except Exception as ie:
                log(f"[proton] password Input.insertText warning: {ie}")
        # Last resort: React-controlled input e native value setter + events.
        try:
            dom_ok = page.eval(
                "(()=>{const e=document.querySelector('#password'); if(!e) return false;"
                " const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;"
                " set.call(e, " + json.dumps(password) + ");"
                " e.dispatchEvent(new Event('input',{bubbles:true}));"
                " e.dispatchEvent(new Event('change',{bubbles:true}));"
                " e.focus(); return true;})()"
            )
            time.sleep(0.4)
            if dom_ok and _pw_value() == password:
                log("[verify] Proton password field: DOM input-event fallback OK (hidden)")
                return True
        except Exception as de:
            log(f"[proton] password DOM fallback warning: {de}")
        return False

    def _click_authenticate(where=""):
        """Authenticate button click + password modal close verify (CDP -> DOM)."""
        pw_gone_js = (
            "(()=>{const e=document.querySelector('#password'); if(!e) return true;"
            " const r=e.getBoundingClientRect();"
            " return !(r.width>0&&r.height>0);})()"
        )
        try:
            _raw_click_element(
                page,
                auth_js,
                "Authenticate",
                wait=1.0,
                verify_js=pw_gone_js,
                verify_timeout=5.0,
                attempts=3,
                allow_dom=True,
            )
            return True
        except Exception as e:
            log(f"[proton] Authenticate click verify hoyni ({where}): {e}")
            return False

    def _auth_if_pw_modal(where=""):
        """Password re-auth modal khula thakle password diye Authenticate kori."""
        if not _pw_visible():
            return False
        log(f"[proton] password re-auth modal esheche ({where}); Authenticate korchi...")
        if _fill_reauth_password(password):
            _click_authenticate(where)
            t0 = time.time()
            while time.time() - t0 < 10 and _pw_visible():
                time.sleep(0.5)
            time.sleep(0.8)
            return True
        return False

    def _trigger_verify_with_email(addr, label_suffix=""):
        """Recovery email unverified row theke Verify -> 'Verify with email'
        click kore Proton verification mail pathay. Existing-unverified resume
        path-e age ei click na korai temp-mail-e mail wait kora bhul chilo."""
        try:
            _raw_activate_page(port, "account.proton.me")
            page.send("Page.bringToFront", {})
        except Exception:
            pass
        time.sleep(0.5)
        # 1) 'Verify with email' prompt already khula ache kina
        v = _btn_state(vwe_js)
        if not (v and not v.get("disabled")):
            vr = _btn_state(verify_row_js)
            if vr and not vr.get("disabled"):
                log(
                    f"[proton] recovery email row-er 'Verify' button click korchi"
                    f"{label_suffix}..."
                )
                try:
                    _raw_click_element(
                        page,
                        verify_row_js,
                        "Verify",
                        wait=1.5,
                        verify_js="((" + vwe_js + ")) || !!document.querySelector('#password')",
                        verify_timeout=5.0,
                        attempts=2,
                    )
                except Exception as e:
                    log(f"[proton] Verify row click warning: {e}")
                time.sleep(0.8)
            if _auth_if_pw_modal("Verify row-er por"):
                t0 = time.time()
                while time.time() - t0 < 5:
                    if _btn_state(vwe_js):
                        break
                    time.sleep(0.4)
        # 2) 'Verify with email' button asha porjonto wait (majhe pw modal ele auth)
        t0 = time.time()
        while time.time() - t0 < 8:
            v = _btn_state(vwe_js)
            if v and not v.get("disabled"):
                break
            if _pw_visible():
                _auth_if_pw_modal("Verify with email-er age")
                t0 = time.time()
            time.sleep(0.4)
        v = _btn_state(vwe_js)
        if not (v and not v.get("disabled")):
            log(
                f"[proton] 'Verify with email' button pawa jayni{label_suffix}; "
                f"page tail: {_page_tail()!r}"
            )
            return False
        # 3) Click Verify with email; Proton request complete howa (prompt close)
        # porjonto wait kori. "Verify with email Loading" state-e atke thakle
        # (Proton API hang) fail dhore porer attempt-e reload kore retry kori.
        log(f"[proton] 'Verify with email' button click korchi{label_suffix}...")
        r = None
        try:
            r = page.eval(
                "(()=>{const e=(" + vwe_js + "); if(!e) return null;"
                " e.scrollIntoView({block:'center'}); const b=e.getBoundingClientRect();"
                " if(b.width<=0||b.height<=0) return null;"
                " return {x:b.x+b.width/2,y:b.y+b.height/2};})()"
            )
        except Exception:
            r = None
        if r:
            try:
                page.click(r["x"], r["y"], human=False)
            except Exception as e:
                log(f"[proton] Verify with email CDP click warning: {e}")

        def _vwe_state():
            try:
                return page.eval(
                    "(()=>{const bs=[...document.querySelectorAll('button')].filter(b=>{"
                    " const r=b.getBoundingClientRect(); return r.width>0&&r.height>0;});"
                    " const b=bs.find(x=>/^verify with email/i.test((x.innerText||'').trim()));"
                    " if(!b) return {present:false,disabled:false,loading:false,txt:''};"
                    " const t=(b.innerText||'').trim();"
                    " return {present:true,disabled:!!b.disabled,loading:/loading/i.test(t),"
                    " txt:t.slice(0,80)};})()"
                ) or {"present": False}
            except Exception:
                return {"present": False}

        click_t0 = time.time()
        dom_retry_done = False
        while time.time() - click_t0 < 22.0:
            st = _vwe_state()
            if not st.get("present"):
                _auth_if_pw_modal("Verify with email-er por")
                log(f"[proton] Verify with email request pathano holo{label_suffix}.")
                return True
            if _pw_visible():
                _auth_if_pw_modal("Verify with email-er por")
                click_t0 = time.time()
                continue
            if st.get("loading") or st.get("disabled"):
                time.sleep(0.6)
                continue
            # Button ekhono active mane click lageni -> DOM click fallback ekbar
            if not dom_retry_done:
                log(
                    "[proton] 'Verify with email' CDP click-er por button ekhono active; "
                    "DOM click fallback..."
                )
                try:
                    page.eval(
                        "(()=>{const e=(" + vwe_js + "); if(e&&!e.disabled){e.click(); return true;} return false;})()"
                    )
                except Exception as e:
                    log(f"[proton] Verify with email DOM click warning: {e}")
                dom_retry_done = True
                click_t0 = time.time()
            time.sleep(0.5)
        st = _vwe_state()
        log(
            f"[proton] 'Verify with email' request 22s-er moddhe complete hoyni{label_suffix} "
            f"(state={st}); page reload kore abar chesta kora hobe."
        )
        return False

    def _save_and_verify_new_recovery_email(new_email, label="recovery email update"):
        """Unverified row theke Edit click -> #recovery-email-input-e new_email
        fill -> Save and verify click (password re-auth modal handle) -> saved
        state verify. Temp-mail rotate korar por notun alias set korar jonno."""
        try:
            _raw_activate_page(port, "account.proton.me")
            page.send("Page.bringToFront", {})
        except Exception:
            pass
        time.sleep(0.6)
        edit_js = (
            "[...document.querySelectorAll('button,[role=\"button\"]')].filter(b=>b.offsetWidth>0)"
            ".find(b=>/^edit$/i.test((b.innerText||'').trim()))"
        )
        save_js = (
            "[...document.querySelectorAll('button')].filter(b=>b.offsetWidth>0)"
            ".find(b=>/^save and verify$/i.test((b.innerText||'').trim()))"
        )
        inp_state = None
        try:
            inp_state = page.eval(
                "(()=>{const e=document.querySelector('#recovery-email-input'); if(!e) return null;"
                " const r=e.getBoundingClientRect(); if(r.width<=0||r.height<=0) return null;"
                " return {val:(e.value||'').trim(), ro:!!e.readOnly};})()"
            )
        except Exception:
            inp_state = None
        if not inp_state:
            log(f"[rotate] recovery email input pawa jayni ({label}); page tail: {_page_tail()!r}")
            return False
        if inp_state.get("ro"):
            log(f"[rotate] recovery email row theke 'Edit' click korchi ({label})...")
            try:
                _raw_click_element(
                    page,
                    edit_js,
                    "Edit",
                    wait=1.0,
                    verify_js=(
                        "(()=>{const e=document.querySelector('#recovery-email-input');"
                        " if(!e) return false; const r=e.getBoundingClientRect();"
                        " return r.width>0&&r.height>0&&!e.readOnly;})()"
                    ),
                    verify_timeout=5.0,
                    attempts=3,
                    allow_dom=True,
                )
            except Exception as e:
                log(f"[rotate] Edit click verify hoyni: {e}")
                return False
            time.sleep(0.6)
        if not _fill_recovery_email(new_email):
            log(f"[rotate] notun recovery email field-e boshano jayni: {new_email}")
            return False
        log(f"[verify] recovery email field (update): OK -> {new_email}")
        save_effect_js = (
            "(()=>{const e=document.querySelector('#recovery-email-input');"
            " const pw=document.querySelector('#password');"
            " const pwv=!!(pw && (()=>{const r=pw.getBoundingClientRect();"
            " return r.width>0&&r.height>0;})());"
            " const vwe=[...document.querySelectorAll('button')].some(b=>b.offsetWidth>0"
            " && /^verify with email$/i.test((b.innerText||'').trim()));"
            " const vr=[...document.querySelectorAll('button')].some(b=>b.offsetWidth>0"
            " && /^verify$/i.test((b.innerText||'').trim()));"
            " return !!(pwv || vwe || vr || (e && e.readOnly));})()"
        )
        saved = False
        for save_try in range(1, 3):
            st = _btn_state(save_js)
            if not (st and not st.get("disabled")):
                if saved or save_try > 1:
                    saved = True
                break
            try:
                _raw_click_element(
                    page,
                    save_js,
                    "Save and verify",
                    wait=1.0,
                    verify_js=save_effect_js,
                    verify_timeout=5.0,
                    attempts=2,
                    allow_dom=True,
                )
                saved = True
            except Exception as e:
                log(f"[rotate] Save and verify click verify hoyni (try {save_try}): {e}")
            time.sleep(0.8)
            if _pw_visible():
                _auth_if_pw_modal("recovery email update")
                time.sleep(0.8)
                continue
            if saved:
                break
        if _pw_visible():
            _auth_if_pw_modal("recovery email update (end)")
        if not _btn_state(save_js):
            saved = True
        if not saved:
            log("[rotate] Save and verify click kora jayni.")
            return False
        t0 = time.time()
        ok_saved = False
        while time.time() - t0 < 18:
            time.sleep(0.6)
            try:
                st2 = page.eval(
                    "(()=>{const e=document.querySelector('#recovery-email-input');"
                    " const val=e?(e.value||'').trim():''; const ro=e?!!e.readOnly:false;"
                    " const body=((document.body&&document.body.innerText)||'').toLowerCase();"
                    " const pw=document.querySelector('#password');"
                    " const pwv=!!(pw && (()=>{const r=pw.getBoundingClientRect();"
                    " return r.width>0&&r.height>0;})());"
                    " return {val,ro,pwv,hasNew:body.includes(" + json.dumps(new_email.lower()) + "),"
                    "  verifyBtn:[...document.querySelectorAll('button')].some(b=>b.offsetWidth>0"
                    "   && /^verify$/i.test((b.innerText||'').trim()))};})()"
                ) or {}
            except Exception:
                st2 = {}
            if st2.get("pwv"):
                _auth_if_pw_modal("recovery email update save")
                continue
            if (st2.get("ro") and (st2.get("val") or "").lower() == new_email.lower()) or (
                st2.get("hasNew") and st2.get("verifyBtn")
            ):
                ok_saved = True
                break
        if ok_saved:
            log(f"[verify] recovery email updated & saved -> {new_email}")
            return True
        log(f"[rotate] recovery email update save confirm hoyni; page tail: {_page_tail()!r}")
        return False

    # 5-7) Recovery email fill + Add and verify + password re-auth +
    # 'Verify with email' prompt. Alias method loop: plus -> dot -> dot_plus
    # -> googlemail. Kono method-e Proton reject korle ba 'Verify with email'
    # prompt na ele porer method-er notun alias diye abar chesta kora hoy.
    def _wait_email_input(timeout_s=25):
        t0i = time.time()
        while time.time() - t0i < timeout_s:
            try:
                ready_i = bool(
                    page.eval(
                        "(()=>{const e=document.querySelector('#recovery-email-input');"
                        " if(!e) return false; const r=e.getBoundingClientRect();"
                        " return r.width>0&&r.height>0;})()"
                    )
                )
            except Exception:
                ready_i = False
            if ready_i and not _pw_visible():
                return True
            time.sleep(0.6)
        return False

    def _goto_email_page():
        try:
            page.send(
                "Page.navigate",
                {"url": recovery_email_url or "https://account.proton.me/mail/recovery/email"},
            )
        except Exception:
            pass
        time.sleep(2.0)
        return _wait_email_input(25)

    def _alias_error_text():
        try:
            return " ".join(
                (page.eval("(document.body && document.body.innerText) || ''") or "").split()
            )
        except Exception:
            return ""

    reject_markers = (
        "already used",
        "is already",
        "already in use",
        "already taken",
        "already added",
        "not valid",
        "invalid email",
        "email address is not valid",
        "is invalid",
        "cannot be used",
        "can't be used",
        "not allowed",
        "not supported",
        "disposable",
        "public domain",
        "not accepted",
        "rejected",
        "too many",
        "rate limit",
        "try again later",
        "please try again",
    )

    alias_succeeded = False
    alias_used_info = ""
    alias_source = ""
    forward_source = None
    vwe = None
    # Resume state: agekar failed run theke password re-auth modal khula
    # thakle age seta authenticate kori, tarpor page normal vabe use kori.
    if _pw_visible():
        log(
            "[proton] Password re-auth modal already open (resume) — "
            "password diye Authenticate korchi..."
        )
        try:
            if _fill_reauth_password(password):
                _click_authenticate("resume modal")
                t_pw = time.time()
                while time.time() - t_pw < 10 and _pw_visible():
                    time.sleep(0.5)
                time.sleep(0.6)
        except Exception as e:
            log(f"[proton] resume re-auth modal warning: {e}")
    _wait_email_input(12)
    # Existing unverified recovery email (resume state): e.g. alias already
    # added but verify mail link click/confirm baki. Ekane notun alias na baniye
    # existing email-i verify kori (read-only input-e notun alias likha jay na).
    existing_unverified = False
    existing_email = ""
    try:
        ex = page.eval(
            "(()=>{const e=document.querySelector('#recovery-email-input');"
            " if(!e) return null; const r=e.getBoundingClientRect();"
            " if(r.width<=0||r.height<=0) return null;"
            " const btns=[...document.querySelectorAll('button,[role=\"button\"]')]"
            "  .filter(b=>{const rr=b.getBoundingClientRect(); return rr.width>0&&rr.height>0;})"
            "  .map(b=>((b.innerText||'').trim()).toLowerCase());"
            " const body=((document.body&&document.body.innerText)||'').toLowerCase();"
            " return {val:(e.value||'').trim(), readOnly:!!e.readOnly,"
            "  has_add:btns.includes('add and verify'), has_verify:btns.includes('verify'),"
            "  unverified:/unverified|not verified/.test(body)};})()"
        ) or {}
    except Exception:
        ex = {}
    ex_val = (ex.get("val") or "").strip()
    if (
        ex_val
        and EMAIL_REGEX.fullmatch(ex_val)
        and ex.get("has_verify")
        and not ex.get("has_add")
        and (ex.get("unverified") or ex.get("readOnly"))
    ):
        existing_unverified = True
        existing_email = ex_val
        log(
            "[proton] Existing unverified recovery email detected: "
            f"{existing_email} — notun alias na baniye ei address-i verify korbo..."
        )
    # Gmail alias method order (age je method kaj korechilo seta prothome,
    # tarpor baki gulo default order-e) — forwarding alias fail korle fallback.
    preferred_method = _load_preferred_gmail_alias_method()
    gmail_order = list(GMAIL_ALIAS_METHODS)
    if preferred_method in gmail_order:
        gmail_order.remove(preferred_method)
        gmail_order.insert(0, preferred_method)
        log(
            f"[gmail] preferred alias method (age kaj koreche): '{preferred_method}' "
            f"— Gmail fallback order={gmail_order}"
        )
    else:
        log(f"[gmail] Gmail fallback alias method order: {gmail_order}")
    # Candidate order: forwarding alias (temp-mail -> mail.thc.org) prothome,
    # tarpor Gmail alias method gulo fallback hisebe.
    alias_candidates = [("forward", None)] + [("gmail", m) for m in gmail_order]
    log(
        "[alias] recovery email candidate order: "
        f"{['forward' if k == 'forward' else m for k, m in alias_candidates]}"
    )
    if existing_unverified:
        temp_email = existing_email
        alias_succeeded = True
        alias_source = (
            "forward"
            if temp_email.lower().endswith("@" + str(ALIAS_DOMAIN).lower())
            else "gmail"
        )
        if alias_source == "forward":
            try:
                tm_ex = _raw_temp_mail_connect(port)
                try:
                    dest_email = _raw_temp_mail_address(tm_ex, timeout=20)
                finally:
                    try:
                        tm_ex.close()
                    except Exception:
                        pass
                forward_source = {"email": temp_email, "temp_email": dest_email}
                alias_used_info = (
                    f"existing unverified forwarding alias ({temp_email} -> "
                    f"temp-mail {dest_email})"
                )
            except Exception as fe:
                log(f"[proton] existing alias temp-mail detect warning: {fe}")
                forward_source = {"email": temp_email, "temp_email": ""}
                alias_used_info = f"existing unverified forwarding alias ({temp_email})"
        else:
            forward_source = None
            alias_used_info = f"existing unverified recovery email ({temp_email})"
        vwe = {"disabled": False, "existing": True}
        log(
            f"[verify] Existing unverified recovery email use korchi: {temp_email} "
            f"({alias_source})"
        )
    for alias_idx, (alias_kind, alias_method) in enumerate(alias_candidates, 1):
        if existing_unverified:
            break
        alias_label = "forward" if alias_kind == "forward" else alias_method
        forward_source = None
        if alias_kind == "forward":
            try:
                forward_source = _raw_create_forwarding_alias(port)
                temp_email = forward_source["email"]
                alias_used_info = (
                    f"forward method (temp-mail {forward_source.get('temp_email')} -> "
                    "mail.thc.org forwarding)"
                )
                # temp-mail/thc tab activate hoyeche — Proton tab abar foreground-e ani
                _raw_activate_page(port, "account.proton.me")
                time.sleep(0.8)
            except Exception as fe:
                log(
                    f"[alias] forwarding alias create fail: {type(fe).__name__}: {fe}; "
                    "Gmail alias method-e fallback korbo..."
                )
                continue
        else:
            temp_email, alias_used_info = next_gmail_recovery_alias(alias_method)
            alias_used_info = f"gmail {alias_used_info}"
        log(
            f"[proton] recovery email try {alias_idx}/{len(alias_candidates)} "
            f"({alias_used_info}): {temp_email}"
        )
        if alias_idx > 1:
            # Purono reject/error state theke ber hote email verification page
            # fresh kore khuli
            if not _goto_email_page():
                if not _wait_email_input(12):
                    raise RuntimeError(
                        "Recovery email page-e input field abar pawa jayni (alias retry)."
                    )
        if not _fill_recovery_email(temp_email):
            raise RuntimeError("Recovery email field-e address boshano jayni.")
        log(f"[verify] Recovery email field: OK -> {temp_email}")
        _click_add_and_verify(temp_email, "Add and verify")

        auth_done = False
        auth_clicks = 0
        readd_done = False
        verify_try_done = False
        vwe = None
        reject_seen_at = 0.0
        for step in range(1, 31):
            vwe = _btn_state(vwe_js)
            if vwe and not vwe.get("disabled"):
                break
            if _pw_visible():
                if auth_clicks < 2:
                    if auth_clicks == 0:
                        log("[proton] password re-auth modal esheche; password diye Authenticate korchi...")
                        if not _fill_reauth_password(password):
                            raise RuntimeError(
                                "Proton password field-e thik moto password boshano jayni."
                            )
                    else:
                        log("[proton] password modal ekhono khula; Authenticate abar click korchi...")
                    t0 = time.time()
                    while time.time() - t0 < 4:
                        ast = _btn_state(auth_js)
                        if ast and not ast.get("disabled"):
                            break
                        time.sleep(0.4)
                    _click_authenticate("main modal")
                    auth_clicks += 1
                    auth_done = True
                    log("[verify] Proton password authenticate click: OK")
                    # modal close / prompt asha porjonto wait
                    t0 = time.time()
                    while time.time() - t0 < 8:
                        time.sleep(0.6)
                        vwe = _btn_state(vwe_js)
                        if vwe and not vwe.get("disabled"):
                            break
                        if not _pw_visible():
                            break
                    time.sleep(0.9)
                    continue
                time.sleep(0.8)
                continue
            add_state = _btn_state(add_js)
            if add_state and not add_state.get("disabled") and auth_done and not readd_done:
                log("[proton] re-auth success; 'Add and verify' abar click korchi...")
                # Password modal-er close animation sesh howa porjonto wait
                # kori; tarpor email field empty hoye geche kina check kori.
                time.sleep(1.4)
                readd_done = True
                if _field_value().lower() != temp_email.lower():
                    log(
                        "[proton] re-auth er por email field empty/mismatch; "
                        "abar fill korchi..."
                    )
                    _fill_recovery_email(temp_email)
                _click_add_and_verify(temp_email, "Add and verify (re-auth er por)")
                time.sleep(1.0)
                continue
            vr = _btn_state(verify_row_js)
            if vr and not vr.get("disabled") and not readd_done and not verify_try_done:
                log("[proton] recovery email row-er 'Verify' button click korchi...")
                _raw_click_element(
                    page,
                    verify_row_js,
                    "Verify",
                    wait=1.2,
                    verify_js="((" + vwe_js + ")) || !!document.querySelector('#password')",
                    verify_timeout=5.0,
                    attempts=2,
                )
                verify_try_done = True
                time.sleep(1.0)
                continue
            # Reject/error text check — alias reject hoyeche kina dekhe druto
            # porer method-e jai (24 step wait na kore)
            if step >= 4 and (time.time() - reject_seen_at) > 2.0:
                reject_seen_at = time.time()
                page_txt = _alias_error_text()
                low_txt = page_txt.lower()
                if any(m in low_txt for m in reject_markers):
                    try:
                        cur_val = (
                            page.eval("(document.querySelector('#recovery-email-input')||{}).value || ''") or ""
                        ).strip()
                    except Exception:
                        cur_val = temp_email
                    if not cur_val or cur_val.lower() == temp_email.lower():
                        log(
                            f"[proton] recovery email reject hoyeche ({temp_email}); "
                            f"page tail: {page_txt[-220:]!r}"
                        )
                        break
            time.sleep(0.8)
        if vwe and not vwe.get("disabled"):
            alias_succeeded = True
            alias_source = "forward" if forward_source is not None else "gmail"
            if alias_source == "gmail":
                _save_preferred_gmail_alias_method(alias_method)
                log(
                    f"[verify] Recovery email accept hoyeche ({alias_used_info}): {temp_email} "
                    f"— method '{alias_method}' preferred hisebe save kora holo."
                )
            else:
                log(
                    f"[verify] Recovery email accept hoyeche (forwarding alias): {temp_email} "
                    f"-> temp-mail {forward_source.get('temp_email')}"
                )
            break
        log(
            f"[proton] recovery email method '{alias_label}' kaj koreni "
            f"({temp_email}); page tail: {_page_tail()!r}"
        )
        if alias_idx < len(alias_candidates):
            nxt_kind, nxt_method = alias_candidates[alias_idx]
            log(
                f"[proton] next alias method try korchi: "
                f"{'forward' if nxt_kind == 'forward' else nxt_method!r}..."
            )
            time.sleep(random.uniform(1.5, 2.5))

    if not alias_succeeded or not vwe:
        raise RuntimeError(
            f"Proton recovery email add/verify kora jayni (sob method fail; last={temp_email}). "
            f"page tail: {_page_tail()!r}"
        )

    recovery_status_url = recovery_email_url.split("#", 1)[0]
    if "/mail/recovery/email" not in recovery_status_url:
        m_idx = re.search(r"/u/(\d+)/", recovery_email_url)
        if m_idx:
            recovery_status_url = (
                f"https://account.proton.me/u/{m_idx.group(1)}/mail/recovery/email"
            )
        else:
            recovery_status_url = "https://account.proton.me/mail/recovery/email"
    log(f"[verify] Recovery email status URL: {recovery_status_url[:110]!r}")

    def _recovery_status_state():
        try:
            st = page.eval(
                "(()=>{const txt=(document.body&&document.body.innerText)||'';"
                " const vis=e=>{try{const r=e.getBoundingClientRect(); return r.width>0&&r.height>0;}catch(x){return false;}};"
                " const btns=[...document.querySelectorAll('button,[role=\"button\"]')]"
                "  .filter(vis).map(b=>((b.innerText||'').trim()).toLowerCase());"
                " const badges=[...document.querySelectorAll('span,button,div,p,a,[role=\"button\"]')]"
                "  .filter(vis).map(b=>((b.innerText||'').trim()).toLowerCase())"
                "  .filter(t=>t==='verified'||t==='unverified'||t==='verify');"
                " return {url:location.href||'', txt:txt, has_verify_btn:btns.includes('verify'),"
                "  badges:badges,"
                "  loading:/loading proton account/i.test(txt),"
                "  ready:/your recovery email/i.test(txt)||/allow recovery by email/i.test(txt)"
                "   ||/password reset options/i.test(txt)||(/email verification/i.test(txt)&&/recovery phrase/i.test(txt))};})()"
            ) or {}
        except Exception:
            st = {}
        return st

    def _recovery_status_check():
        """Email verification status page (`/u/N/mail/recovery/email`) reload
        kore Email row-er real status check kori.
        Return: ('verified'|'unverified'|'unknown', snippet).
        Unverified page-e 'Verify' button/Verify label thake; verified page-e
        'Verified' badge thake."""
        st = {}
        for st_try in range(1, 4):
            try:
                page.send("Page.navigate", {"url": recovery_status_url})
            except Exception:
                pass
            time.sleep(2.0)
            try:
                page.send("Page.reload", {"ignoreCache": True})
            except Exception:
                pass
            st = {}
            t0 = time.time()
            while time.time() - t0 < 25:
                time.sleep(1.0)
                st = _recovery_status_state()
                if st.get("ready") and not st.get("loading"):
                    break
            txt = st.get("txt") or ""
            low = txt.lower()
            has_email = (
                (bool(proton_email) and proton_email.lower() in low)
                or (bool(temp_email) and temp_email.lower() in low)
                or (not proton_email and bool(re.search(r"[a-z0-9._%+-]+@[a-z0-9.-]+", low)))
            )
            if has_email:
                badges = st.get("badges") or []
                has_unverified = (
                    "unverified" in low
                    or "not verified" in low
                    or "verify" in badges
                    or "unverified" in badges
                    or bool(st.get("has_verify_btn"))
                )
                has_verified = (
                    "verified" in badges
                    or bool(re.search(r"\bverified\b", low))
                )
                if has_verified and not has_unverified:
                    return "verified", " ".join(txt.split())[:500]
                if has_unverified:
                    return "unverified", " ".join(txt.split())[:500]
            time.sleep(1.5)
        return "unknown", " ".join((st.get("txt") or "").split())[:500]

    # 8-9) Baseline -> Verify with email -> notun recovery mail -> link
    # -> Proton tab-e navigate -> verify page confirm -> recovery status page-e
    # Verified confirm. Kono step fail korle notun verify mail pathiye retry.
    # Forwarding alias hole temp-mail inbox theke (mail.thc.org forwarding-e asha
    # mail), Gmail fallback hole Gmail theke link khuji.
    verified_ok = False
    last_status = "unknown"
    baseline = set()
    tried_links = set()
    tm_forward = None
    tm_baseline_ids = set()
    existing_mail_ready = False
    if alias_source == "forward" and forward_source:
        try:
            tm_forward = _raw_temp_mail_connect(port)
            _raw_temp_mail_go_inbox(tm_forward, timeout=35)
            tm_baseline_ids = {
                r.get("id") for r in _raw_temp_mail_rows(tm_forward) if r.get("id")
            }
            if existing_unverified:
                rows_now = _raw_temp_mail_rows(tm_forward)
                existing_mail_ready = any(
                    any(
                        k in (r.get("txt") or "").lower()
                        for k in (
                            "verify your recovery email",
                            "verify.proton.me",
                            "proton",
                        )
                    )
                    for r in rows_now
                )
                tm_baseline_ids = {
                    r.get("id")
                    for r in rows_now
                    if r.get("id")
                    and not any(
                        k in (r.get("txt") or "").lower()
                        for k in (
                            "verify your recovery email",
                            "verify.proton.me",
                            "proton",
                        )
                    )
                }
                log(
                    "[temp-mail] existing unverified recovery email ? non-Proton rows "
                    f"baseline ({len(tm_baseline_ids)}); existing Proton verify mail: "
                    f"{'ache' if existing_mail_ready else 'nei'}"
                )
            else:
                log(
                    f"[temp-mail] forwarding verify-inbox baseline ready: "
                    f"{len(tm_baseline_ids)} rows (destination {forward_source.get('temp_email')})"
                )
        except Exception as e:
            log(f"[temp-mail] forward verify setup warning: {e}")
    do_rotate = False
    for v_attempt in range(1, 4):
        # Temp-mail/Gmail tab-e kaj sesh hole Proton tab abar foreground-e ani
        # (raw CDP click/type events active tab-e kaj kore).
        _raw_activate_page(port, "account.proton.me")
        time.sleep(0.5)
        if do_rotate and alias_source == "forward":
            do_rotate = False
            log(
                f"[rotate] verify mail asheni ? temp-mail delete kore notun address, "
                f"notun forwarding alias niye Proton recovery email update korchi "
                f"(attempt {v_attempt}/3)..."
            )
            try:
                old_dest = (forward_source or {}).get("temp_email") or ""
                new_fwd = _raw_rotate_temp_mail_and_create_alias(port, old_dest)
                new_alias = (new_fwd.get("email") or "").strip()
                new_temp = (new_fwd.get("temp_email") or "").strip()
                if not new_alias:
                    raise RuntimeError("notun alias email khali")
                try:
                    tm_forward.close()
                except Exception:
                    pass
                tm_forward = _raw_temp_mail_connect(port)
                _raw_temp_mail_go_inbox(tm_forward, timeout=35)
                rows_now = _raw_temp_mail_rows(tm_forward)
                tm_baseline_ids = {
                    r.get("id")
                    for r in rows_now
                    if r.get("id")
                    and not any(
                        k in (r.get("txt") or "").lower()
                        for k in (
                            "verify your recovery email",
                            "verify.proton.me",
                            "proton",
                        )
                    )
                }
                temp_email = new_alias
                forward_source = new_fwd
                existing_mail_ready = False
                tried_links.clear()
                log(
                    f"[rotate] notun alias Proton recovery email hisebe set korchi: "
                    f"{temp_email} -> {new_temp}"
                )
                _raw_activate_page(port, "account.proton.me")
                time.sleep(0.6)
                if not _save_and_verify_new_recovery_email(
                    temp_email, f"rotate attempt {v_attempt}"
                ):
                    log(
                        "[rotate] Proton recovery email update save hoyni; abar "
                        "rotate chesta korchi..."
                    )
                    do_rotate = True
                    time.sleep(2.0)
                    continue
                trig_ok = _trigger_verify_with_email(
                    temp_email, f" (rotate {v_attempt}/3)"
                )
                if not trig_ok:
                    log(
                        "[rotate] notun alias-e Verify with email request send hoyni; "
                        "page reload kore abar chesta korbo..."
                    )
                    time.sleep(2.0)
                    try:
                        page.send("Page.navigate", {"url": recovery_status_url})
                    except Exception:
                        pass
                    time.sleep(4.0)
                    _trigger_verify_with_email(
                        temp_email, f" (rotate {v_attempt}/3 retry)"
                    )
                log(
                    f"[proton] notun alias-e verify mail pathano holo; "
                    f"temp-mail ({new_temp})-e Proton link-er wait korchi..."
                )
            except Exception as rot_err:
                log(
                    f"[rotate] temp-mail delete/new alias/Proton update fail: "
                    f"{type(rot_err).__name__}: {rot_err}"
                )
                do_rotate = True
                time.sleep(2.0)
                continue
        elif v_attempt == 1:
            if existing_unverified:
                if existing_mail_ready:
                    log(
                        "[temp-mail] existing unverified recovery email ? Proton verify "
                        "mail already inbox-e ache; link collect korchi..."
                    )
                else:
                    log(
                        "[proton] existing unverified recovery email ? Proton-e "
                        "'Verify with email' click kore verification mail trigger korchi..."
                    )
                    if not _trigger_verify_with_email(
                        temp_email, " (existing unverified)"
                    ):
                        log(
                            "[proton] Verify with email request send hoyni; page reload kore "
                            "porer attempt-e abar chesta korbo..."
                        )
                        time.sleep(2.0)
                        if alias_source == "forward":
                            do_rotate = True
                        continue
            else:
                if alias_source != "forward":
                    try:
                        baseline = gmail_recovery_baseline(port, alias=temp_email)
                    except Exception as e:
                        log(f"[gmail] baseline warning: {e}")
                        baseline = set()
                if not _trigger_verify_with_email(temp_email, " (add-er por)"):
                    log(
                        "[proton] Verify with email request send hoyni; page reload kore "
                        "porer attempt-e abar chesta korbo..."
                    )
                    time.sleep(2.0)
                    if alias_source == "forward":
                        do_rotate = True
                    continue
                if alias_source == "forward":
                    log(
                        f"[proton] Verify with email click kora holo; temp-mail inbox-e forwarded "
                        f"recovery mail-er wait korchi (alias {temp_email} -> "
                        f"{forward_source.get('temp_email') if forward_source else '-'})..."
                    )
                else:
                    log(
                        f"[proton] Verify with email click kora holo; Gmail-e "
                        f"to:{temp_email} recovery mail-er wait korchi..."
                    )
        else:
            log(
                f"[proton] recovery email verify confirm hoyni; abar verify mail "
                f"pathanor chesta korchi (attempt {v_attempt}/3)..."
            )
            if existing_unverified and alias_source == "forward" and tm_forward is not None:
                try:
                    _raw_temp_mail_go_inbox(tm_forward, timeout=25)
                    tm_baseline_ids = {
                        r.get("id")
                        for r in _raw_temp_mail_rows(tm_forward)
                        if r.get("id")
                    }
                    log(
                        f"[temp-mail] resend-er age inbox baseline refresh: "
                        f"{len(tm_baseline_ids)} rows"
                    )
                except Exception as be:
                    log(f"[temp-mail] baseline refresh warning: {be}")
            if alias_source != "forward":
                try:
                    baseline = gmail_recovery_baseline(port, alias=temp_email)
                except Exception:
                    baseline = set()
            try:
                page.send("Page.navigate", {"url": recovery_status_url})
                time.sleep(4.0)
            except Exception:
                pass
            if not _trigger_verify_with_email(
                temp_email, f" (retry {v_attempt}/3)"
            ) and v_attempt < 3:
                log(
                    "[proton] retry Verify with email request send hoyni; abar reload "
                    "kore chesta korbo..."
                )
                time.sleep(2.0)
                if alias_source == "forward":
                    do_rotate = True
                continue
            log("[proton] retry verify email pathano holo; notun mail-er wait...")

        # 8) Forwarding alias hole temp-mail theke, nahole Gmail theke
        #    'Verify email' link ber kori. Timeout hole age RuntimeError diye
        #    abort na kore porer attempt-e reload + resend chesta kori.
        try:
            if alias_source == "forward" and tm_forward is not None:
                verify_href = _raw_temp_mail_verify_link(
                    tm_forward,
                    alias_email=temp_email,
                    expected_proton_email=proton_email,
                    baseline_ids=tm_baseline_ids,
                    timeout=180,
                    exclude=tried_links,
                )
            else:
                verify_href = gmail_recovery_verify_link(
                    port,
                    baseline,
                    timeout=180,
                    alias=temp_email,
                    expected_proton_email=proton_email,
                    exclude=tried_links,
                )
        except RuntimeError as e:
            log(
                f"[proton] verification mail/link pawa jayni (attempt {v_attempt}/3): {e}"
            )
            if v_attempt < 3:
                if alias_source == "forward":
                    log(
                        "[rotate] temp-mail-e Proton verify link asheni ? temp-mail delete kore "
                        "notun address + notun alias niye abar chesta korbo..."
                    )
                    do_rotate = True
                else:
                    log("[proton] page reload kore abar verify mail pathanor chesta korbo...")
                time.sleep(2.0)
                continue
            raise
        try:
            verify_href = html.unescape(verify_href)
        except Exception:
            pass
        tried_links.add(verify_href)
        src_tag = "temp-mail-forward" if alias_source == "forward" else "gmail"
        try:
            pu = urllib.parse.urlparse(verify_href)
            link_em = _gmail_verify_link_email(verify_href)
            log(
                f"[{src_tag}] verification link found ({len(verify_href)} chars) -> "
                f"{pu.scheme}://{pu.netloc}{pu.path} "
                f"(email={link_em or '-'}, query={len(pu.query)}, frag={len(pu.fragment)})"
            )
            if pu.netloc.lower() != "account.proton.me" or "verify-email" not in pu.path.lower():
                raise RuntimeError(f"Unexpected verify link host/path: {pu.netloc}{pu.path}")
            if proton_email and link_em != proton_email.lower():
                raise RuntimeError(
                    f"Verify link onno account-er ({link_em!r}), expected {proton_email.lower()!r}; navigate korchi na."
                )
        except RuntimeError:
            raise
        except Exception:
            log(f"[{src_tag}] verification link parse warning; direct navigate korchi...")

        # 9) Verify link Proton tab-e khuli ar page-er asol text dekhi
        try:
            page.send("Page.navigate", {"url": verify_href})
        except Exception as e:
            log(f"[proton] verify link navigate warning: {e}")
        v_state = "pending"
        v_url = ""
        v_txt = ""
        t0 = time.time()
        while time.time() - t0 < 45:
            pause = _net_pause_if_offline("Proton verify link page load")
            if pause:
                t0 += pause
            time.sleep(1.0)
            try:
                v_url = page.eval("location.href || ''") or ""
                v_txt = (page.eval("(document.body && document.body.innerText) || ''") or "")
            except Exception:
                continue
            low = v_txt.lower()
            if "account.proton.me" not in v_url.lower() and "verify-email" not in v_url.lower():
                continue
            if "verify-email" not in v_url.lower():
                # ekhono purono recovery page theke geche kina wait kori
                if time.time() - t0 < 12:
                    continue
            if any(
                k in low
                for k in (
                    "invalid",
                    "expired",
                    "failed",
                    "not valid",
                    "no longer valid",
                    "something went wrong",
                )
            ):
                v_state = "failed"
                break
            if any(
                k in low
                for k in (
                    "email verified",
                    "email address verified",
                    "recovery email verified",
                    "thank you for verifying",
                    "successfully verified",
                    "email verification successful",
                )
            ):
                v_state = "success"
                break
        v_snip = " ".join(v_txt.split())[:260]
        v_url_safe = v_url.split("#", 1)[0][:110]
        log(
            f"[verify] verify link page: state={v_state} url={v_url_safe!r} "
            f"txt={v_snip!r}"
        )
        if v_state != "success":
            try:
                ts = time.strftime("%Y%m%d_%H%M%S")
                (DEBUG_DIR / f"verify_link_fail_{ts}.txt").write_text(
                    f"URL: {v_url_safe}\n\n{v_txt[:4000]}", encoding="utf-8"
                )
            except Exception:
                pass
            continue

        # verify page 'Email verified' dekhaleo server-side confirm chara
        # dunia na — recovery status page refresh kore actual 'Verified' check
        time.sleep(2.5)
        last_status, status_snip = _recovery_status_check()
        if last_status == "verified":
            verified_ok = True
            log(f"[verify] Proton recovery email verified: OK -> {temp_email}")
            log("[verify] Recovery email status page: Verified OK")
            break
        log(
            f"[verify] verify page success dekhiechhe kintu recovery status page-e "
            f"Verified confirm hoyni (status={last_status}): {status_snip!r}"
        )

    if not verified_ok:
        raise RuntimeError(
            f"Proton recovery email verify confirm hoyni ({temp_email}, status={last_status})."
        )
    def _mail_acct_txt():
        try:
            return (
                (page.eval("document.title || ''") or "")
                + " "
                + ((page.eval("(document.body && document.body.innerText) || ''") or "")[:1800])
            ).lower()
        except Exception:
            return ""

    back_js = "document.querySelector('a[data-testid=\"account:back-to-app\"]')"
    back_clicked = False
    try:
        _raw_click_element(
            page,
            back_js,
            "Back to inbox",
            wait=1.5,
            verify_js="location.href.includes('mail.proton.me')",
            verify_timeout=5.0,
            attempts=2,
            required=False,
        )
        back_clicked = True
    except Exception as e:
        log(f"[proton] Back to inbox button click warning: {e}")
    u_now = ""
    t0 = time.time()
    while time.time() - t0 < 12:
        try:
            u_now = page.eval("location.href || ''") or ""
        except Exception:
            u_now = ""
        if "mail.proton.me" in u_now:
            break
        time.sleep(0.6)
    if "mail.proton.me" not in u_now and back_clicked:
        try:
            page.eval(
                "(()=>{const a=document.querySelector('a[data-testid=\"account:back-to-app\"]'); if(a) a.click();})()"
            )
        except Exception:
            pass
        t0 = time.time()
        while time.time() - t0 < 12:
            try:
                u_now = page.eval("location.href || ''") or ""
            except Exception:
                u_now = ""
            if "mail.proton.me" in u_now:
                break
            time.sleep(0.6)
    if "mail.proton.me" not in u_now:
        try:
            page.send("Page.navigate", {"url": "https://mail.proton.me/"})
        except Exception:
            pass
        t0 = time.time()
        while time.time() - t0 < 25:
            try:
                u_now = page.eval("location.href || ''") or ""
            except Exception:
                u_now = ""
            if "mail.proton.me" in u_now:
                break
            time.sleep(0.7)
    if "mail.proton.me" not in u_now:
        raise RuntimeError(f"Back to inbox-er por mail.proton.me-e pounchhano jayni (url: {u_now[:100]!r}).")

    # Back to inbox thik account-er inbox-e khulche kina niscit kori (multi-
    # account stale session-e purono account khule jete pare).
    if proton_email:
        ok_acct = False
        t0 = time.time()
        while time.time() - t0 < 20:
            if proton_email.lower() in _mail_acct_txt():
                ok_acct = True
                break
            time.sleep(1.0)
        if not ok_acct:
            log(
                f"[proton] Back to inbox-e expected account ({proton_email}) nei; "
                f"/u/N index khuje thik inbox khulchi..."
            )
            for idx in range(1, 7):
                try:
                    page.send("Page.navigate", {"url": f"https://mail.proton.me/u/{idx}/inbox"})
                except Exception:
                    pass
                time.sleep(4.0)
                try:
                    u_now = page.eval("location.href || ''") or ""
                except Exception:
                    u_now = ""
                if proton_email.lower() in _mail_acct_txt():
                    ok_acct = True
                    log(f"[verify] Thik inbox pawa gyeche: /u/{idx} -> {u_now[:90]}")
                    break
            if not ok_acct:
                raise RuntimeError(
                    f"Back to inbox-er por expected account ({proton_email}) pawa jayni "
                    f"(url: {u_now[:100]!r})."
                )
    log(f"[verify] Back to inbox click: OK -> {u_now[:90]} | account={proton_email}")
    return temp_email


def _find_captcha_outer(page):
    return page.eval(
        "(()=>{const f=[...document.querySelectorAll('iframe')].find(x=>(x.src||'').includes('/captcha?'));"
        " if(!f) return null; const r=f.getBoundingClientRect();"
        " return {x:r.x,y:r.y,w:r.width,h:r.height};})()"
    )


def _scroll_captcha_dialog(page, target_y=120):
    """Dialog-er scroll-inner adjust kore captcha iframe-ke emon jaygay ani jate
    puro canvas (piece + image + Next button) viewport-e dekha jay."""
    try:
        page.eval(
            "(()=>{const f=[...document.querySelectorAll('iframe')].find(x=>(x.src||'').includes('/captcha?'));"
            " const si=document.querySelector('.scroll-inner'); if(!f||!si) return;"
            " const r=f.getBoundingClientRect(); si.scrollTop += Math.round(r.y - " + str(int(target_y)) + ");"
            "})()"
        )
        time.sleep(0.75)
    except Exception:
        pass


def _captcha_click_continue(page):
    """Human Verification dialog-e 'final checks ... Click Continue to complete
    one more step' screen ele oi Continue button click kore True return kore.
    Ei screen main document-e ba captcha iframe-er bhitore thake (outer
    `captcha?` iframe / nested `captcha/v1/assets` iframe) — tai main doc +
    captcha frame dutoi khuje ber kori ar iframe offset add kore click kori."""
    find_js = (
        "(()=>{const txt=(document.body&&document.body.innerText)||'';"
        " if(!/final checks|complete one more step/i.test(txt)) return null;"
        " const vis=e=>{try{const r=e.getBoundingClientRect(); return r.width>0&&r.height>0;}catch(x){return false;}};"
        " const bs=[...document.querySelectorAll('button,[role=\"button\"]')]"
        "  .filter(b=>vis(b)&&/^continue$/i.test((b.innerText||'').trim()));"
        " if(!bs.length) return null; const b=bs[bs.length-1]; const r=b.getBoundingClientRect();"
        " let ox=0, oy=0;"
        " try{ if(window.parent!==window.top){ let w=window;"
        "  for(let i=0;i<4;i++){ let fe=null; try{fe=w.frameElement;}catch(e){break;}"
        "   if(!fe) break; let direct=false; try{direct=(w.parent===window.top);}catch(e){}"
        "   if(direct) break; let fr=null; try{fr=fe.getBoundingClientRect();}catch(e){break;}"
        "   if(!fr) break; ox+=fr.x; oy+=fr.y; try{w=w.parent;}catch(e){break;} } } }catch(e){}"
        " return {x:r.x+r.width/2, y:r.y+r.height/2, ox:ox, oy:oy};})()"
    )
    click_js = (
        "(()=>{const txt=(document.body&&document.body.innerText)||'';"
        " if(!/final checks|complete one more step/i.test(txt)) return false;"
        " const vis=e=>{try{const r=e.getBoundingClientRect(); return r.width>0&&r.height>0;}catch(x){return false;}};"
        " const bs=[...document.querySelectorAll('button,[role=\"button\"]')]"
        "  .filter(b=>vis(b)&&/^continue$/i.test((b.innerText||'').trim()));"
        " if(!bs.length) return false; bs[bs.length-1].click(); return true;})()"
    )

    def _try_click(info, ctx=None):
        tx = info["x"] + info.get("ox", 0)
        ty = info["y"] + info.get("oy", 0)
        try:
            page.click(tx, ty, human=True)
        except Exception:
            pass
        time.sleep(0.5)
        # Click kaj korle final-checks screen/button chole jabe; na gele JS click fallback
        try:
            still = page.eval(find_js, context_id=ctx) if ctx is not None else page.eval(find_js)
        except Exception:
            still = None
        if not still:
            return True
        try:
            js_ok = bool(page.eval(click_js, context_id=ctx) if ctx is not None else page.eval(click_js))
        except Exception:
            js_ok = False
        return js_ok

    # 1) main document
    try:
        btn = page.eval(find_js)
    except Exception:
        btn = None
    if btn:
        if _try_click(btn):
            log("[captcha] 'final checks' Continue button click kora holo...")
            return True

    # 2) captcha iframe gulor bhitore (outer captcha? iframe + nested assets iframe)
    try:
        outer = _find_captcha_outer(page)
    except Exception:
        outer = None
    off_x = float((outer or {}).get("x") or 0.0)
    off_y = float((outer or {}).get("y") or 0.0)
    seen = set()
    for sub in ("/captcha?", "captcha/v1/assets"):
        try:
            fid = page.frame_id(sub)
        except Exception:
            fid = None
        if not fid or fid in seen:
            continue
        seen.add(fid)
        try:
            ctx = page.isolated_world(fid)
        except Exception:
            continue
        try:
            info = page.eval(find_js, context_id=ctx)
        except Exception:
            info = None
        if info:
            info = dict(info)
            info["ox"] = off_x + float(info.get("ox") or 0.0)
            info["oy"] = off_y + float(info.get("oy") or 0.0)
            if _try_click(info, ctx=ctx):
                log("[captcha] 'final checks' Continue button (iframe) click kora holo...")
                return True
            continue
        # Text thakleo button rect na pawa gele JS click try kori
        try:
            if page.eval(click_js, context_id=ctx):
                log("[captcha] 'final checks' Continue button (iframe JS) click kora holo...")
                return True
        except Exception:
            pass
    return False


def solve_proton_captcha_raw(page, max_attempts=4):
    """Proton CAPTCHA tab-er drag-puzzle solve kore (OpenCV shape matching +
    human-like raw CDP drag + Next click). Success hole = piece shape-er sathe
    unrotated/unflipped best match (rotation/flip chara)."""
    try:
        import cv2
        import numpy as np
    except Exception as e:
        raise RuntimeError(f"OpenCV/numpy load fail: {e}")

    for attempt in range(1, max_attempts + 1):
        t_attempt = time.time()
        if _captcha_click_continue(page):
            for _ in range(12):
                time.sleep(0.8)
                if not _find_captcha_outer(page):
                    log("[captcha] verification complete (final checks Continue click).")
                    return True
            continue
        outer = _find_captcha_outer(page)
        if not outer:
            log("[captcha] captcha iframe nei — verification already passed dhora holo.")
            return True

        # Dialog scroll adjust kore puro captcha image viewport-e ani
        _scroll_captcha_dialog(page, 120)

        # Error/expired/retry screen hole Retry click
        for sub in ("captcha/v1/assets", "captcha?"):
            try:
                fid_chk = page.frame_id(sub)
                if not fid_chk:
                    continue
                ctx_chk = page.isolated_world(fid_chk)
                body_chk = (page.eval("document.body.innerText || ''", context_id=ctx_chk) or "").lower()
                if "retry" in body_chk or "try a different challenge" in body_chk:
                    # Coordinates diye CDP click na kore iframe-er bhitore direct
                    # JS click kori — nested OOPIF-e coordinate offset/scroll
                    # bhul hole-o Retry miss hoy na.
                    clicked_retry = page.eval(
                        "(()=>{const bs=[...document.querySelectorAll('button')].filter(b=>b.offsetWidth>0);"
                        " const b=bs.find(x=>/^retry$/i.test((x.innerText||'').trim())); if(!b) return false;"
                        " b.click(); return true;})()",
                        context_id=ctx_chk,
                    )
                    if clicked_retry:
                        log(f"[captcha] Retry button click korchi (attempt {attempt})...")
                        time.sleep(4.0)
                        outer = _find_captcha_outer(page)
                        _scroll_captcha_dialog(page, 120)
            except Exception:
                pass

        fid = None
        t0 = time.time()
        while time.time() - t0 < 15:
            fid = page.frame_id("captcha/v1/assets")
            if fid:
                break
            time.sleep(0.4)
        if not fid:
            log("[captcha] assets iframe pawa jayni (maybe verification passed/loading)...")
            time.sleep(1.2)
            if not _find_captcha_outer(page):
                return True
            continue
        ctx = page.isolated_world(fid)
        data = None
        img = None
        clicked_continue = False
        t_cv = time.time()
        last_blank_log = 0.0
        # Canvas toDataURL shuru-te blank/all-black return korte pare (image
        # ekhono load/paint hoyni). Tokhon attempt count na kore non-blank
        # image asa porjonto wait kori.
        while time.time() - t_cv < 40:
            if _captcha_click_continue(page):
                clicked_continue = True
                break
            try:
                data = page.eval(
                    "(()=>{const cv=document.querySelector('canvas'); if(!cv) return null;"
                    " const r=cv.getBoundingClientRect(); if(r.width<=0||r.height<=0) return null;"
                    " return cv.toDataURL('image/png');})()",
                    context_id=ctx,
                )
            except Exception:
                data = None
            if not data:
                time.sleep(0.5)
                continue
            try:
                png = base64.b64decode(data.split(",", 1)[1])
                img_try = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
            except Exception as e:
                img_try = None
                if time.time() - last_blank_log > 3:
                    last_blank_log = time.time()
                    log(f"[captcha] canvas decode wait ({attempt}): {e}")
            if img_try is not None:
                if int(img_try.max()) >= 10 and float(img_try.std()) >= 3.0:
                    img = img_try
                    break
                if time.time() - last_blank_log > 3:
                    last_blank_log = time.time()
                    log(
                        f"[captcha] canvas ekhono blank/load hocche... "
                        f"({int(time.time()-t_cv)}s wait, attempt {attempt})"
                    )
            time.sleep(0.6)
        if img is None:
            if clicked_continue:
                for _ in range(12):
                    time.sleep(0.8)
                    if not _find_captcha_outer(page):
                        log("[captcha] verification complete (final checks Continue click).")
                        return True
                time.sleep(1.0)
                continue
            log(
                f"[captcha] canvas ready/non-blank hoyni "
                f"(attempt {attempt}, {int(time.time()-t_cv)}s)"
            )
            time.sleep(1.0)
            continue

        # Canvas load howar por dialog layout/scroll abar adjust kori — Retry/new
        # challenge load-er somoy scroll-inner reset hoye iframe niche sore jay,
        # tai ekhane na korle drag-er coordinate ~100px off hoye jay.
        _scroll_captcha_dialog(page, 120)
        time.sleep(0.3)
        h, w = img.shape[:2]
        row_nonwhite = (np.any(img < 245, axis=2)).sum(axis=1)
        main_start = next(
            (y for y in range(20, min(120, h)) if row_nonwhite[y] > w * 0.7), 50
        )
        piece_area = img[:main_start, : int(w * 0.4)]
        pmask = (np.any(piece_area < 235, axis=2)).astype(np.uint8) * 255
        pc_list = cv2.findContours(pmask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
        if not pc_list:
            log(f"[captcha] piece contour pawa jayni (attempt {attempt})")
            time.sleep(1.0)
            continue
        pc = max(pc_list, key=cv2.contourArea)
        px, py, pw, ph = cv2.boundingRect(pc)
        piece_crop = pmask[py : py + ph, px : px + pw]
        p_cx, p_cy = px + pw / 2.0, py + ph / 2.0
        main = img[main_start:, :]
        gray = cv2.cvtColor(main, cv2.COLOR_BGR2GRAY)

        best = None
        seen_boxes = set()
        for thr in (70, 60, 85, 100, 55):
            dm = (gray < thr).astype(np.uint8) * 255
            n, labels, stats, _cents = cv2.connectedComponentsWithStats(dm, connectivity=4)
            for i in range(1, n):
                x, y, bw, bh, area = stats[i]
                if not (400 < area < 4500 and 30 < bw < 95 and 30 < bh < 95):
                    continue
                key = (int(x), int(y), int(bw), int(bh))
                if key in seen_boxes:
                    continue
                seen_boxes.add(key)
                hole_crop = (labels[y : y + bh, x : x + bw] == i).astype(np.uint8) * 255
                piece_res = cv2.resize(piece_crop, (bw, bh), interpolation=cv2.INTER_NEAREST)
                inter = np.logical_and(piece_res > 0, hole_crop > 0).sum()
                union = np.logical_or(piece_res > 0, hole_crop > 0).sum()
                iou = float(inter) / float(union) if union else 0.0
                # orientation-fixed (no rotate/flip) match; higher = correct hole
                if best is None or iou > best[0]:
                    best = (
                        iou,
                        x + bw / 2.0,
                        y + bh / 2.0 + main_start,
                        (x, y + main_start, int(bw), int(bh)),
                    )
        if not best:
            try:
                cap_path = DEBUG_DIR / f"captcha_nohole_{time.strftime('%Y%m%d_%H%M%S')}_{attempt}.png"
                cv2.imwrite(str(cap_path), img)
                gray_min = int(gray.min())
                log(
                    f"[captcha] debug canvas saved: {cap_path.name} "
                    f"(shape={img.shape[:2]}, main_start={main_start}, gray_min={gray_min})"
                )
            except Exception:
                pass
            log(f"[captcha] puzzle hole detect hoyni (attempt {attempt})")
            time.sleep(1.0)
            continue
        score, hx, hy, hbox = best
        log(
            f"[captcha] attempt {attempt}: piece_c=({p_cx:.0f},{p_cy:.0f}) "
            f"target_c=({hx:.0f},{hy:.0f}) match={score:.2f} hole={hbox}"
        )

        try:
            canvas_origin = page.eval(
                "(()=>{const cv=document.querySelector('canvas'); const r=cv.getBoundingClientRect();"
                " return {x:r.x,y:r.y};})()",
                context_id=ctx,
            )
        except Exception:
            canvas_origin = {"x": 0, "y": 0}
        outer = _find_captcha_outer(page)
        if not outer:
            return True
        sx = outer["x"] + canvas_origin["x"] + p_cx
        sy = outer["y"] + canvas_origin["y"] + p_cy
        ex = outer["x"] + canvas_origin["x"] + hx
        ey = outer["y"] + canvas_origin["y"] + hy

        # Human-like hold drag: physical OS mouse (pyautogui) primary —
        # background CDP synthetic drag Proton CAPTCHA reliable vabe accept kore na.
        off = None
        py_done = False
        try:
            _focus_opera_windows()
            off = _pyautogui_screen_offset(page, cv2, np)
            if off is not None:
                ox, oy = off
                log(
                    f"[captcha] real-mouse human-like hold drag: ({sx:.0f},{sy:.0f}) -> "
                    f"({ex:.0f},{ey:.0f}) [offset {ox},{oy}]..."
                )
                n_moves = _pyautogui_human_drag(ox + sx, oy + sy, ox + ex, oy + ey)
                log(f"[captcha] real-mouse hold drag complete ({n_moves} moves, natural trajectory)")
                py_done = True
        except Exception as e:
            log(f"[captcha] real-mouse drag fallback: {e}")

        if not py_done:
            log("[captcha] CDP synthetic hold drag fallback (background-safe)...")
            try:
                n_moves = _cdp_human_captcha_drag(page, sx, sy, ex, ey)
                log(f"[captcha] CDP hold drag complete ({n_moves} moves, natural trajectory)")
            except Exception as e:
                log(f"[captcha] CDP drag error: {e}; simple fallback...")
                try:
                    page.mouse_event("mouseMoved", sx, sy)
                    time.sleep(0.10)
                    page.mouse_event("mousePressed", sx, sy)
                    time.sleep(0.12)
                    page.mouse_event("mouseMoved", ex, ey, buttons=1)
                    time.sleep(0.10)
                    page.mouse_event("mouseReleased", ex, ey)
                except Exception:
                    pass
        time.sleep(0.40)

        # Next button click (age scroll kore Next button viewport-e ani)
        try:
            _scroll_captcha_dialog(page, 35)
            outer = _find_captcha_outer(page)
            fid2 = page.frame_id("captcha/v1/assets") or fid
            ctx2 = page.isolated_world(fid2)
            nb = page.eval(
                "(()=>{const bs=[...document.querySelectorAll('button')].filter(b=>b.offsetWidth>0);"
                " const b=bs.find(x=>/^next$/i.test((x.innerText||'').trim())); if(!b) return null;"
                " const r=b.getBoundingClientRect(); return {x:r.x+r.width/2,y:r.y+r.height/2,disabled:!!b.disabled};})()",
                context_id=ctx2,
            )
            if nb and not nb.get("disabled") and outer:
                clicked_next = False
                if py_done and off is not None:
                    try:
                        import pyautogui

                        ox, oy = off
                        tx = ox + outer["x"] + nb["x"]
                        ty = oy + outer["y"] + nb["y"]
                        # Human-er moto Next button-er dike curved move + hover pause
                        _pyautogui_move_human(
                            tx + random.uniform(-9, 9), ty + random.uniform(-7, 7),
                            speed="normal",
                        )
                        time.sleep(random.uniform(0.25, 0.55))
                        _pyautogui_move_human(tx, ty, speed="slow")
                        time.sleep(random.uniform(0.14, 0.32))
                        pyautogui.click(button="left")
                        clicked_next = True
                        time.sleep(random.uniform(0.08, 0.18))
                        log("[captcha] Next button real-mouse click kora holo; verification result-er wait korchi...")
                    except Exception as e:
                        log(f"[captcha] pyautogui Next click fallback: {e}")
                if not clicked_next:
                    page.click(outer["x"] + nb["x"], outer["y"] + nb["y"], human=False)
                    log("[captcha] Next click kora holo; verification result-er wait korchi...")
        except Exception as e:
            log(f"[captcha] Next click warning: {e}")

        # Wait result — majhe majhe 'final checks ... Continue' screen ashte
        # pare; seta ele Continue click kore tarpor result-er wait kori.
        t0 = time.time()
        passed = False
        last_cont_click = 0.0
        while time.time() - t0 < 25:
            time.sleep(0.8)
            if (time.time() - last_cont_click) > 4.0:
                try:
                    if _captcha_click_continue(page):
                        last_cont_click = time.time()
                        log("[captcha] final checks Continue click kora holo; result-er wait korchi...")
                except Exception:
                    pass
            has_iframe = bool(_find_captcha_outer(page))
            if not has_iframe:
                passed = True
                break
            # error/expired message check
            try:
                err_txt = ""
                for sub in ("captcha/v1/assets", "captcha?"):
                    fid_e = page.frame_id(sub)
                    if fid_e:
                        ctx_e = page.isolated_world(fid_e)
                        err_txt += (page.eval("document.body.innerText || ''", context_id=ctx_e) or "")
                low = err_txt.lower()
                if any(
                    k in low
                    for k in ("did not pass", "challenge expired", "please try again", "retry")
                ):
                    break
            except Exception:
                pass
        if passed:
            log(f"[captcha] CAPTCHA verification passed (attempt {attempt}) in {time.time()-t_attempt:.1f}s")
            return True
        # Failure diagnostics: canvas-er upor piece (red) + target (green) mark
        # kore save kori, jate coordinate/detection bhul dhora jay.
        try:
            vis = img.copy()
            cv2.circle(
                vis,
                (int(round(float(p_cx))), int(round(float(p_cy)))),
                7,
                (0, 0, 255),
                2,
            )
            cv2.circle(
                vis,
                (int(round(float(hx))), int(round(float(hy)))),
                7,
                (0, 255, 0),
                2,
            )
            fail_path = DEBUG_DIR / f"captcha_fail_{time.strftime('%Y%m%d_%H%M%S')}_{attempt}.png"
            cv2.imwrite(str(fail_path), vis)
            log(
                f"[captcha] failed canvas saved: {fail_path.name} | "
                f"drag ({sx:.0f},{sy:.0f}) -> ({ex:.0f},{ey:.0f})"
            )
        except Exception:
            pass
        log(f"[captcha] attempt {attempt} pass hoyni ({time.time()-t_attempt:.1f}s); abar try korchi...")
        time.sleep(random.uniform(0.8, 1.5))

    return bool(not _find_captcha_outer(page))


def _gmail_plus_tag(n):
    """Gmail '+' tag — alphabet + number mixed, length 2–3 chars (kokhono 3
    er beshi na; minimum 1 er niyom-o mene). Counter n onujayi unique:
    prothom 520 ta 2-char (letter+digit / digit+letter), tarpor 28080 ta
    3-char mixed class (letter+digit+alnum). Total 28600 unique tag,
    tarpor wrap kore."""
    L = "abcdefghijklmnopqrstuvwxyz"
    D = "0123456789"
    A = L + D
    n = int(n)
    if n < 1:
        n = 1
    n = ((n - 1) % 28600) + 1
    if n <= 520:
        i = n - 1
        block = i // 260
        j = i % 260
        pair = L[j % 26] + D[j // 26]
        return pair if block == 0 else pair[::-1]
    i = n - 521
    if i < 9360:
        return L[i % 26] + D[(i // 26) % 10] + A[(i // 260) % 36]
    i -= 9360
    if i < 9360:
        return D[i % 10] + L[(i // 10) % 26] + A[(i // 260) % 36]
    i -= 9360
    if i < 6760:
        return L[i % 26] + L[(i // 26) % 26] + D[(i // 676) % 10]
    i -= 6760
    return D[i % 10] + D[(i // 10) % 10] + L[(i // 100) % 26]


def next_gmail_alias():
    """<GMAIL_VERIFY_BASE>+<tag>@gmail.com — tag alphabet+number mixed, 2–3 chars
    (e.g. +b3, +k7, +a0c); counter file-e save hoy."""
    n = 0
    try:
        if GMAIL_COUNTER_FILE.exists():
            n = int((GMAIL_COUNTER_FILE.read_text(encoding="utf-8").strip() or "0"))
    except Exception:
        n = 0
    n += 1
    try:
        GMAIL_COUNTER_FILE.write_text(str(n), encoding="utf-8")
    except Exception as e:
        log(f"[gmail] counter save warning: {e}")
    tag = _gmail_plus_tag(n)
    addr = f"{GMAIL_VERIFY_BASE}+{tag}@gmail.com"
    log(f"[gmail] verification email alias select kora holo: {addr} (counter={n}, plus tag={tag})")
    return addr, n


GMAIL_ALIAS_METHODS = ("plus", "dot", "dot_tag", "dot_plus", "googlemail")


def _bump_counter_file(path):
    n = 0
    try:
        p = Path(path)
        if p.exists():
            n = int((p.read_text(encoding="utf-8").strip() or "0"))
    except Exception:
        n = 0
    n += 1
    try:
        Path(path).write_text(str(n), encoding="utf-8")
    except Exception as e:
        log(f"[gmail] counter save warning ({Path(path).name}): {e}")
    return n


def _dotted_local(base, pattern):
    """base local part-er majhe pattern-er bit onujayi dot bosai."""
    out = base[0]
    for i, ch in enumerate(base[1:]):
        if pattern & (1 << i):
            out += "."
        out += ch
    return out


def _load_preferred_gmail_alias_method():
    """Age je Gmail alias method kaj korechilo seta file theke pore."""
    try:
        p = Path(GMAIL_ALIAS_METHOD_FILE)
        if p.exists():
            m = (p.read_text(encoding="utf-8").strip() or "").lower()
            if m in GMAIL_ALIAS_METHODS:
                return m
    except Exception:
        pass
    return ""


def _save_preferred_gmail_alias_method(method):
    """Je method kaj korlo seta save kori — porer account-e prothome try hobe."""
    method = (method or "").strip().lower()
    if method not in GMAIL_ALIAS_METHODS:
        return
    try:
        Path(GMAIL_ALIAS_METHOD_FILE).write_text(method, encoding="utf-8")
    except Exception as e:
        log(f"[gmail] preferred alias method save warning: {e}")


def next_gmail_recovery_alias(method="plus"):
    """Recovery email-er jonno Gmail alias — method onujayi:
      plus       : <GMAIL_VERIFY_BASE>+<tag>@gmail.com (default, gmail_counter.txt)
      dot        : b.<GMAIL_VERIFY_BASE>@gmail.com ityadi (Gmail dot ignore kore — same inbox)
      dot_tag    : <GMAIL_VERIFY_BASE>.<tag>@gmail.com (e.g. <GMAIL_VERIFY_BASE>.f0@gmail.com)
      dot_plus   : b.<GMAIL_VERIFY_BASE>+<tag>@gmail.com (dot + plus combined)
      googlemail : <GMAIL_VERIFY_BASE>+<tag>@googlemail.com (same Gmail mailbox-er alias)
    <tag> = alphabet+number mixed, length 2–3 chars (`_gmail_plus_tag`).
    Return (address, info_string)."""
    base = (GMAIL_VERIFY_BASE or "").strip().lower()
    method = (method or "plus").strip().lower()
    if method == "dot":
        n = _bump_counter_file(GMAIL_DOT_COUNTER_FILE)
        gaps = max(1, len(base) - 1)
        max_pat = (1 << gaps) - 1
        pat = 1 + ((n - 1) % max_pat)
        addr = f"{_dotted_local(base, pat)}@gmail.com"
        info = f"dot method, counter={n}, pattern={pat}"
    elif method == "dot_tag":
        n = _bump_counter_file(GMAIL_DOTTAG_COUNTER_FILE)
        tag = _gmail_plus_tag(n)
        addr = f"{base}.{tag}@gmail.com"
        info = f"dot_tag method, counter={n}, tag={tag}"
    elif method == "dot_plus":
        n = _bump_counter_file(GMAIL_DOTPLUS_COUNTER_FILE)
        gaps = max(1, len(base) - 1)
        max_pat = (1 << gaps) - 1
        pat = 1 + ((n - 1) % max_pat)
        tag = _gmail_plus_tag(n)
        addr = f"{_dotted_local(base, pat)}+{tag}@gmail.com"
        info = f"dot+plus method, counter={n}, pattern={pat}, tag={tag}"
    elif method == "googlemail":
        n = _bump_counter_file(GMAIL_GOOGLEMAIL_COUNTER_FILE)
        tag = _gmail_plus_tag(n)
        addr = f"{base}+{tag}@googlemail.com"
        info = f"googlemail method, counter={n}, tag={tag}"
    else:
        method = "plus"
        addr, n = next_gmail_alias()
        tag = addr.split("+", 1)[1].split("@", 1)[0] if "+" in addr else ""
        info = f"plus method, counter={n}, tag={tag}"
    log(f"[gmail] verification email alias select kora holo: {addr} ({info})")
    return addr, f"{method}: {info}"


def extract_proton_code(text):
    if not text:
        return None
    flat = re.sub(r"\s+", " ", text)
    for m in re.finditer(
        r"(?:verification\s*code|verificatiecode|verifizierungscode|code\s+de\s+v[ée]rification|c[oó]digo)"
        r"[^0-9]{0,90}(\d{6})(?!\d)",
        flat,
        re.I,
    ):
        return m.group(1)
    for m in re.finditer(r"(?<!\d)(\d{6})(?!\d)", flat):
        cand = m.group(1)
        if not re.fullmatch(r"(?:19|20)\d{4}", cand):
            return cand
    return None


def _gmail_raw_tab(port):
    targets = _cdp_http_json(port, "/json/list")
    t = next(
        (
            x
            for x in targets
            if x.get("type") == "page" and "mail.google.com" in (x.get("url") or "")
        ),
        None,
    )
    if t is None:
        t = _cdp_http_json(
            port, f"/json/new?{urllib.parse.quote(GMAIL_URL, safe='')}", method="PUT"
        )
        time.sleep(2.0)
    ws_url = t.get("webSocketDebuggerUrl")
    if not ws_url:
        raise RuntimeError("Gmail tab-er CDP websocket URL pawa jayni.")
    gmail = RawCDP(ws_url)
    try:
        _cdp_http_json(port, f"/json/activate/{t['id']}")
    except Exception:
        pass
    return gmail


def get_proton_verification_code_from_gmail(port, verify_email, timeout=GMAIL_CODE_TIMEOUT):
    """Gmail e giye (already logged in Gmail account) oi verify_email-e
    asha Proton verification code pore."""
    log(f"[gmail] {GMAIL_URL}#inbox open kore Proton code khujchi (to:{verify_email})...")
    gmail = _gmail_raw_tab(port)
    code = None
    try:
        q = f"to:{verify_email}"
        search_url = "https://mail.google.com/mail/u/0/#search/" + urllib.parse.quote(
            q, safe=""
        )
        deadline = time.time() + timeout
        attempt = 0
        first = True
        while time.time() < deadline and not code:
            attempt += 1
            try:
                if first:
                    gmail.send("Page.navigate", {"url": search_url})
                    first = False
                else:
                    gmail.send("Page.reload", {})
            except Exception as e:
                log(f"[gmail] navigate warning: {e}")
            time.sleep(random.uniform(3.5, 4.5))

            rows = []
            login_prompted_at = 0.0
            for _ in range(12):
                try:
                    url_now = gmail.eval("location.href || ''") or ""
                except Exception:
                    url_now = ""
                if "accounts.google.com" in url_now or "ServiceLogin" in url_now:
                    if time.time() - login_prompted_at > 30:
                        login_prompted_at = time.time()
                        log(
                            "[gmail] Gmail login page dekhacche — Opera window-e Gmail account "
                            "diye manually login korun. Program wait korche..."
                        )
                    time.sleep(5)
                    continue
                if "mail.google.com" in url_now:
                    try:
                        rows = gmail.eval(
                            "(()=>[...document.querySelectorAll('div[role=\"main\"] tr.zA, tr.zA')]"
                            ".filter(r=>r.offsetWidth>0).map(r=>({txt:(r.textContent||'').replace(/\\s+/g,' ').slice(0,700)})))()"
                        ) or []
                    except Exception:
                        rows = []
                    if rows:
                        break
                time.sleep(1)

            for r in rows:
                txt = r.get("txt") or ""
                low = txt.lower()
                if "proton" in low or "verification" in low:
                    cand = extract_proton_code(txt)
                    if cand:
                        code = cand
                        log(f"[gmail] Proton verification code found: {code}")
                        log(
                            f"[verify] Proton verification mail for {verify_email}: OK "
                            f"(row: {txt[:120]!r})"
                        )
                        break
            if not code:
                remaining = max(0, int(deadline - time.time()))
                log(f"[gmail] Proton verification mail ekhono asheni (attempt {attempt}, {remaining}s baki)...")
                time.sleep(random.uniform(3, 5))
    finally:
        try:
            gmail.close()
        except Exception:
            pass
    if not code:
        raise RuntimeError(
            f"Gmail-e {verify_email}-er Proton verification code pawa jayni ({timeout}s-er moddhe)."
        )
    return code


def finish_proton_login_raw(page, expected_email, timeout=90):
    """CAPTCHA pass howar por:
    1) 'Secure your account' recovery phrase screen -> checkbox tick + Continue
    2) 'Set a display name' screen -> Continue
    3) mail.proton.me inbox-e login complete verify."""
    def _continue_btn():
        return page.eval(
            "(()=>{const bs=[...document.querySelectorAll('button')].filter(b=>b.offsetWidth>0);"
            " const b=bs.find(x=>/^continue$/i.test((x.innerText||'').trim())); if(!b) return null;"
            " if(b.disabled) return {disabled:true}; b.scrollIntoView({block:'center'});"
            " const r=b.getBoundingClientRect();"
            " return {x:r.x+r.width/2,y:r.y+r.height/2,disabled:false};})()"
        )

    # 1) Recovery phrase screen: checkbox + Continue
    log("[proton] recovery phrase screen-er wait korchi...")
    cb = None
    t0 = time.time()
    while time.time() - t0 < 40:
        # CAPTCHA-er pore 'final checks ... Continue' screen majhe majhe
        # recovery phrase screen-er ageo ashe — ele Continue click kori.
        try:
            _captcha_click_continue(page)
        except Exception:
            pass
        try:
            cb = page.eval(
                "(()=>{const e=document.querySelector('#understood-recovery-necessity'); if(!e) return null;"
                " e.scrollIntoView({block:'center'}); const r=e.getBoundingClientRect();"
                " if(r.width<=0||r.height<=0) return null;"
                " return {x:r.x+r.width/2,y:r.y+r.height/2,checked:!!e.checked};})()"
            )
        except Exception:
            cb = None
        if cb:
            break
        try:
            if "mail.proton.me" in (page.eval("location.href || ''") or ""):
                break
        except Exception:
            pass
        time.sleep(0.7)

    if cb:
        time.sleep(random.uniform(0.8, 1.4))
        cb = page.eval(
            "(()=>{const e=document.querySelector('#understood-recovery-necessity'); if(!e) return null;"
            " e.scrollIntoView({block:'center'}); const r=e.getBoundingClientRect();"
            " return {x:r.x+r.width/2,y:r.y+r.height/2,checked:!!e.checked};})()"
        ) or cb
        log(f"[proton] recovery checkbox click korchi (was checked={cb.get('checked')})...")
        page.click(cb["x"], cb["y"], human=False)
        time.sleep(random.uniform(0.6, 1.0))
        try:
            checked = bool(
                page.eval("!!(document.querySelector('#understood-recovery-necessity')||{}).checked")
            )
        except Exception:
            checked = False
        log(f"[verify] recovery checkbox checked: {checked}")
        cont = None
        t0 = time.time()
        while time.time() - t0 < 15:
            try:
                cand = _continue_btn()
                if cand and not cand.get("disabled"):
                    cont = cand
                    break
            except Exception:
                pass
            time.sleep(0.5)
        if cont:
            time.sleep(random.uniform(0.5, 0.9))
            cont = _continue_btn() or cont
            page.click(cont["x"], cont["y"], human=False)
            log("[verify] recovery phrase Continue click: OK")
            time.sleep(random.uniform(1.5, 2.5))
        else:
            log("[proton] recovery Continue button enable hoyni (skip).")
    else:
        log("[proton] recovery phrase screen dekhayni (skip).")

    # 2) Display name screen: keep prefilled (or fill) + Continue
    dn = None
    t0 = time.time()
    while time.time() - t0 < 30:
        try:
            dn = page.eval(
                "(()=>{const e=document.querySelector('#displayName'); if(!e) return null;"
                " const r=e.getBoundingClientRect(); if(r.width<=0||r.height<=0) return null;"
                " return {val:(e.value||''), x:r.x+r.width/2, y:r.y+r.height/2};})()"
            )
        except Exception:
            dn = None
        if dn is not None:
            break
        try:
            if "mail.proton.me" in (page.eval("location.href || ''") or ""):
                break
        except Exception:
            pass
        time.sleep(0.6)

    if dn is not None:
        val = (dn.get("val") or "").strip()
        log(f"[proton] display name screen: prefilled={val!r}; Continue click korchi...")
        if not val:
            part = expected_email.split("@")[0]
            page.click(dn["x"], dn["y"], human=False)
            time.sleep(0.3)
            try:
                page.clear_focused_with_ctrl_a()
            except Exception:
                pass
            time.sleep(0.15)
            page.type_text(part, delay_ms=55)
            time.sleep(0.5)
            got_dn = (
                page.eval("(document.querySelector('#displayName')||{}).value || ''") or ""
            ).strip()
            if got_dn != part:
                log("[proton] display name typing mismatch; insertText fallback...")
                try:
                    page.eval(
                        "(()=>{const e=document.querySelector('#displayName');"
                        " if(e){e.focus(); if(e.select)e.select();} return true;})()"
                    )
                    time.sleep(0.15)
                    page.send("Input.insertText", {"text": part})
                    time.sleep(0.5)
                    got_dn = (
                        page.eval("(document.querySelector('#displayName')||{}).value || ''") or ""
                    ).strip()
                except Exception as e:
                    log(f"[proton] display name insertText warning: {e}")
            if got_dn != part:
                try:
                    if _raw_fill_input(page, "#displayName", part):
                        log("[proton] display name DOM fallback OK")
                        got_dn = part
                except Exception as e:
                    log(f"[proton] display name DOM fallback warning: {e}")
            if got_dn == part:
                log("[verify] Proton display name field: OK")
            else:
                log(f"[proton] display name fill mismatch (len={len(got_dn or '')})")
            val = part
        cont = None
        t0 = time.time()
        while time.time() - t0 < 15:
            try:
                cand = _continue_btn()
                if cand and not cand.get("disabled"):
                    cont = cand
                    break
            except Exception:
                pass
            time.sleep(0.4)
        if cont:
            time.sleep(random.uniform(0.5, 0.9))
            cont = _continue_btn() or cont
            page.click(cont["x"], cont["y"], human=False)
            log("[verify] display name Continue click: OK")
            time.sleep(random.uniform(2.0, 3.0))
        else:
            log("[proton] display name Continue enable hoyni (skip).")
    else:
        log("[proton] display name screen dekhayni (skip).")

    # 3) Wait for Proton Mail inbox / login complete (URL stable, login redirect na)
    log("[proton] mail.proton.me inbox-e login complete-er wait korchi...")
    logged = False
    last_url = ""
    inbox_re = re.compile(r"mail\.proton\.me/u/\d+/inbox", re.I)
    stable_since = None
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            url_now = page.eval("location.href || ''") or ""
            title_now = page.eval("document.title || ''") or ""
            try:
                body_now = page.eval("(document.body && document.body.innerText) || ''") or ""
            except Exception:
                body_now = ""
            last_url = url_now or last_url
            acct_blob = (title_now + " " + body_now[:2000]).lower()
            ok_now = (
                bool(inbox_re.search(url_now))
                and "login" not in url_now.lower()
                and expected_email.lower() in acct_blob
            )
            if ok_now:
                if stable_since is None:
                    stable_since = time.time()
                elif time.time() - stable_since >= 2.5:
                    logged = True
                    break
            else:
                stable_since = None
        except Exception:
            pass
        time.sleep(0.8)
    if not logged:
        raise RuntimeError(
            f"Proton Mail login complete verify kora jayni (last url: {last_url!r})."
        )
    log(f"[verify] Proton Mail login complete: OK -> {expected_email} | {last_url}")
    time.sleep(2.0)
    return True


def finish_proton_onboarding_raw(page, timeout=75):
    """Proton Mail login-er por 'Welcome to Proton Mail' onboarding/welcome
    dialogs & banners complete/dismiss kore — jate inbox-e ar kono dialog na thake."""
    log("[proton] onboarding/welcome dialog complete korchi...")
    dismiss = re.compile(
        r"\b(maybe later|not now|no,?\s*thanks|later|skip tour|skip|dismiss|close tour|close)\b",
        re.I,
    )
    positive = re.compile(
        r"(let'?s get started|lets get started|get started|start tour|"
        r"go to inbox|take me to(?: my)? inbox|\buse this\b|\bapply\b|\bsave\b|"
        r"choose this|select this|\bnext\b|\bcontinue\b|got it|\bokay\b|\bok\b|\bdone\b|\bfinish\b)",
        re.I,
    )
    clicked = 0
    promo_clicks = 0
    t0 = time.time()
    idle_since = None
    last_click_sig = None
    logged_buttons_once = False
    while time.time() - t0 < timeout:
        try:
            st = page.eval(
                """(()=>{
                  const vis=e=>{try{const r=e.getBoundingClientRect(); const c=getComputedStyle(e);
                    return r.width>0&&r.height>0&&c.visibility!=='hidden'&&c.display!=='none'&&c.opacity!=='0';}catch(x){return false;}};
                  const modalSel='dialog[open],[role="dialog"],[aria-modal="true"],[class*="onboarding-modal" i],[class*="modal-two-dialog" i]';
                  const modals=[...document.querySelectorAll(modalSel)].filter(vis);
                  const cardSel=modalSel+',[class*="onboarding" i],[class*="welcome" i],[data-testid*="onboarding" i],[class*="promo" i],[class*="banner" i]';
                  const list=[...document.querySelectorAll('button,[role="button"],a.button')].filter(vis).map(e=>{
                    const r=e.getBoundingClientRect();
                    let inCard=!!(e.closest(cardSel)&&e.closest(cardSel)!==document.body);
                    if(!inCard){let a=e; for(let i=0;i<10&&a;i++){const t=(a.innerText||''); if(t.length<2500&&/bring your emails into proton mail/i.test(t)){inCard=true;break;} a=a.parentElement;}}
                    return {txt:(e.innerText||'').trim().replace(/\\s+/g,' ').slice(0,80),
                      aria:(e.getAttribute('aria-label')||'').trim().slice(0,80),
                      testid:(e.getAttribute('data-testid')||'').slice(0,80),
                      cls:(typeof e.className==='string'?e.className:'').slice(0,100),
                      x:r.x+r.width/2,y:r.y+r.height/2,
                      inModal:!!(e.closest(modalSel)&&e.closest(modalSel)!==document.body),
                      inCard:inCard,
                      disabled:!!e.disabled};
                  });
                  return {url:location.href, modals:modals.map(m=>({cls:(typeof m.className==='string'?m.className:'').slice(0,80), txt:(m.innerText||'').replace(/\\s+/g,' ').slice(0,220)})), buttons:list};
                })()"""
            )
        except Exception:
            time.sleep(0.8)
            continue
        modals = st.get("modals") or []
        buttons = st.get("buttons") or []

        # Inbox-er "Bring your emails into Proton Mail" promo card modal
        # selector-e dhora pore na; hybrid click (CDP primary -> DOM fallback).
        promo_find_js = (
            "(()=>{const vis=e=>{try{const r=e.getBoundingClientRect(); const c=getComputedStyle(e);"
            " return r.width>0&&r.height>0&&c.visibility!=='hidden'&&c.display!=='none'&&c.opacity!=='0';}catch(x){return false;}};"
            " const bs=[...document.querySelectorAll('button,[role=\"button\"],a')].filter(vis)"
            "  .filter(b=>/^maybe later$/i.test((b.innerText||'').trim()));"
            " for(const b of bs){let a=b; for(let i=0;i<10&&a;i++){"
            "  const t=(a.innerText||'');"
            "  if(t.length<2500&&/bring your emails into proton mail/i.test(t)){"
            "   return b;}}}" 
            " return null;})()"
        )
        promo_gone_js = (
            "!/(bring your emails into proton mail)/i"
            ".test((document.body&&document.body.innerText)||'')"
        )
        try:
            promo_present = bool(page.eval("!!(" + promo_find_js + ")"))
        except Exception:
            promo_present = False
        if promo_present and promo_clicks < 3:
            promo_clicks += 1
            clicked += 1
            log("[proton] onboarding: email import promo 'Maybe later' click korchi (dismiss)...")
            try:
                _raw_click_element(
                    page,
                    promo_find_js,
                    "Gmail import promo Maybe later",
                    wait=0.8,
                    verify_js=promo_gone_js,
                    verify_timeout=3.5,
                    attempts=2,
                )
            except Exception as e:
                log(f"[proton] onboarding promo dismiss warning: {e}")
            time.sleep(random.uniform(0.8, 1.3))
            last_click_sig = None
            continue

        def pick():
            scoped = [b for b in buttons if b.get("inModal")] if modals else []
            cards = [b for b in buttons if b.get("inCard")]
            pools = [p for p in (scoped, cards) if p]
            for pool in pools:
                for b in pool:
                    if b.get("disabled"):
                        continue
                    txt = (b.get("txt") or "").strip()
                    if not txt or txt.lower().startswith("go to panel"):
                        continue
                    if positive.search(txt) and not dismiss.search(txt):
                        return b, "positive"
                for b in pool:
                    if b.get("disabled"):
                        continue
                    txt = (b.get("txt") or "").strip()
                    aria = (b.get("aria") or "").strip()
                    testid = (b.get("testid") or "").lower()
                    if dismiss.search(txt) or aria.lower() == "close" or testid.endswith("close") or ":close" in testid:
                        return b, "dismiss"
            return None, None

        if modals and not logged_buttons_once:
            logged_buttons_once = True
            try:
                log(
                    "[proton] onboarding dialog buttons: "
                    + str([(b.get("txt"), b.get("aria"), b.get("testid")) for b in buttons if b.get("inModal")][:15])
                )
            except Exception:
                pass

        cand, kind = pick()
        if cand is None:
            # modal na thakle enough somoy wait kori (welcome dialog derite ashte pare)
            if idle_since is None:
                idle_since = time.time()
            idle_for = time.time() - idle_since
            if not modals:
                # fresh inbox-e welcome modal load hote 10-15s lagte pare
                if clicked == 0 and idle_for > 15.0:
                    break
                if clicked > 0 and idle_for > 6.0:
                    break
            elif idle_for > 12.0:
                break
            time.sleep(0.8)
            continue
        idle_since = None
        label = (cand.get("txt") or cand.get("aria") or cand.get("testid") or "?")[:50]
        sig = (label, kind, int(cand.get("x", 0)) // 20, int(cand.get("y", 0)) // 20)
        if sig == last_click_sig:
            time.sleep(1.0)
            continue
        last_click_sig = sig
        try:
            before_sig = "|".join((m.get("txt") or "")[:60] for m in modals)
            log(f"[proton] onboarding: '{label}' click korchi ({kind})...")
            page.click(cand["x"], cand["y"], human=False)
            clicked += 1
            time.sleep(random.uniform(1.1, 1.6))
            try:
                after_sig = page.eval(
                    """(()=>{const vis=e=>{try{const r=e.getBoundingClientRect(); const c=getComputedStyle(e);
                      return r.width>0&&r.height>0&&c.visibility!=='hidden'&&c.display!=='none'&&c.opacity!=='0';}catch(x){return false;}};
                      const modalSel='dialog[open],[role="dialog"],[aria-modal="true"],[class*="onboarding-modal" i],[class*="modal-two-dialog" i]';
                      return [...document.querySelectorAll(modalSel)].filter(vis).map(m=>(m.innerText||'').replace(/\\s+/g,' ').slice(0,60)).join('|');})()"""
                ) or ""
            except Exception:
                after_sig = ""
            if after_sig == before_sig and before_sig:
                log(f"[proton] onboarding click work koreni; '{label}' JS click fallback...")
                page.eval(
                    "(()=>{const txt=" + json.dumps(label) + ";"
                    " const els=[...document.querySelectorAll('button,[role=\"button\"],a.button,span,div')]"
                    ".filter(e=>{const r=e.getBoundingClientRect(); return r.width>0&&r.height>0&&(e.innerText||'').trim().replace(/\\s+/g,' ').slice(0,50)===txt;});"
                    " const e=els[els.length-1]; if(e) e.click();})()"
                )
                clicked += 1
                last_click_sig = None
                time.sleep(1.3)
        except Exception as e:
            log(f"[proton] onboarding click warning: {e}")
            time.sleep(0.8)

    # Final state check
    try:
        st = page.eval(
            """(()=>{const vis=e=>{const r=e.getBoundingClientRect(); const c=getComputedStyle(e);
              return r.width>0&&r.height>0&&c.visibility!=='hidden'&&c.display!=='none'&&c.opacity!=='0';};
              const modalSel='[role="dialog"],[aria-modal="true"],dialog,[data-testid*="modal" i],[class*="onboarding" i],[class*="welcome" i]';
              return [...document.querySelectorAll(modalSel)].filter(vis).map(m=>(m.innerText||'').replace(/\\s+/g,' ').slice(0,120));})()"""
        ) or []
    except Exception:
        st = []
    log(f"[verify] Proton onboarding complete: clicked={clicked} | remaining modals={len(st)} {st[:2]}")
    return True


def detect_proton_block(text):
    """Proton signup page-e IP/network block message kina check kore:
    'We are detecting potentially abusive traffic coming from your network and
    have blocked any further signups...'"""
    t = (text or "").lower()
    markers = (
        "potentially abusive traffic",
        "blocked any further signups",
        "blocked further signups",
        "appeal-abuse",
        "abusive traffic",
    )
    return any(m in t for m in markers)


def select_proton_free_plan_raw(page):
    """Proton signup page-e specifically Free plan card select kore verify kore.
    Default selected 'Proton Unlimited (Recommended)' thakleo text diye Free
    card khuje click kore, tarpor card-ta sotti selected (aria-pressed=true /
    border-primary) hoyeche kina double-check kore. Select na hoye gele
    exception dey ? Unlimited/paid plan-e proceed kore na."""
    # 1) Free plan card wait + select
    # NOTE: Proton page-e prothom card-ta Free na-o hote pare — "Proton Unlimited
    # (Recommended)" default selected thake. Tai text diye nirdisto Free card
    # (Free forever / Up to 1 GB, Unlimited/Mail Plus/Family na) khuje ber kori,
    # tar title/indicator-er upor click kori, ar click-er por card-ta sotti
    # selected (aria-pressed=true / border-primary) hoyeche kina double-check kori.
    free_card_js = (
        "(()=>{const cards=[...document.querySelectorAll('button.card-plan')].filter(x=>x.offsetWidth>0);"
        " const isFree=c=>{const t=(c.innerText||'').toLowerCase();"
        "  return /\\bfree\\b/.test(t) && /free forever|up to 1 gb|1 email address/.test(t)"
        "   && !/unlimited|mail plus|family|proton drive|vpn/.test(t);};"
        " return cards.find(isFree) || null;})()"
    )
    plan_cards_state_js = (
        "(()=>[...document.querySelectorAll('button.card-plan')].filter(x=>x.offsetWidth>0)"
        ".map(c=>({txt:(c.innerText||'').replace(/\\s+/g,' ').slice(0,100),"
        " pressed:(c.getAttribute('aria-pressed')||''), cls:(c.className||'')})))()"
    )

    def _plan_state():
        try:
            st = page.eval(plan_cards_state_js) or []
        except Exception:
            st = []
        sel = []
        for c in st:
            if (c.get("pressed") == "true") or ("border-primary" in (c.get("cls") or "")):
                sel.append((c.get("txt") or "").lower())
        free_ok = bool(sel) and all(
            ("free forever" in t or "up to 1 gb" in t)
            and "unlimited" not in t
            and "mail plus" not in t
            and "family" not in t
            for t in sel
        )
        return st, sel, free_ok

    def _free_click_point():
        return page.eval(
            "(()=>{const e=" + free_card_js + "; if(!e) return null;"
            " e.scrollIntoView({block:'center', inline:'center'});"
            " const b=e.getBoundingClientRect();"
            " const tgt=e.querySelector('strong') || e.querySelector('.card-plan-selected-indicator') || e;"
            " const tr=tgt.getBoundingClientRect();"
            " let x=tr.x+tr.width/2, y=tr.y+tr.height/2;"
            " if(!(x>4 && y>4 && x<innerWidth-4 && y<innerHeight-4) || !document.elementFromPoint(x,y)){"
            "  x=Math.min(innerWidth-8, Math.max(8, b.x+b.width/2));"
            "  y=Math.min(innerHeight-8, Math.max(8, b.y+Math.min(55, b.height*0.15)));"
            " }"
            " return {x:x, y:y, txt:(e.innerText||'').replace(/\\s+/g,' ').slice(0,120)};})()"
        )

    plan_selected = False
    free_rect = None
    st_now, sel_now = [], []
    t0 = time.time()
    while time.time() - t0 < 45:
        try:
            st_now, sel_now, free_chk = _plan_state()
        except Exception:
            st_now, sel_now, free_chk = [], [], False
        if st_now:
            # plan card gulo ache — Free selected na thakle card khuje click point ni
            if free_chk:
                log("[proton] Free plan agei selected ache — OK")
                plan_selected = True
                break
            try:
                free_rect = _free_click_point()
            except Exception:
                free_rect = None
            if free_rect:
                break
        else:
            # plan card nei — form already visible hole plan step skip
            try:
                if page.eval("!!document.querySelector('input#password')"):
                    log("[proton] Free plan step nei (form already visible) — skip.")
                    plan_selected = True
                    break
            except Exception:
                pass
        time.sleep(0.8)

    if free_rect:
        for sel_try in range(1, 5):
            r = _free_click_point()
            if not r:
                time.sleep(0.8)
                continue
            log(f"[proton] Free plan select korchi... ({r['txt'][:100]!r}) [try {sel_try}/4]")
            time.sleep(random.uniform(0.5, 1.0))
            try:
                page.click(r["x"], r["y"])
            except Exception as e:
                log(f"[proton] Free plan click warning: {e}")
            time.sleep(random.uniform(1.2, 2.0))
            st_now, sel_now, free_ok = _plan_state()
            if free_ok:
                log("[verify] Proton Free plan select: OK (Free card selected)")
                plan_selected = True
                break
            if not sel_now:
                log(f"[verify] Free plan select hoyni (try {sel_try}/4); kono card selected nei...")
            else:
                log(
                    f"[verify] Free plan select hoyni (try {sel_try}/4); ekhon selected: "
                    f"{[s[:40] for s in sel_now]!r}"
                )
            # JS click fallback (jodi coordinate click miss kore)
            try:
                js_clicked = page.eval(
                    "(()=>{const e=" + free_card_js + "; if(!e) return false; e.click(); return true;})()"
                )
            except Exception:
                js_clicked = False
            if js_clicked:
                time.sleep(random.uniform(1.0, 1.6))
                st_now, sel_now, free_ok = _plan_state()
                if free_ok:
                    log("[verify] Proton Free plan select: OK (Free card selected, JS click)")
                    plan_selected = True
                    break
            time.sleep(random.uniform(0.8, 1.4))
        if not plan_selected:
            raise RuntimeError(
                f"Proton-e Free plan select kora jayni (selected: {sel_now!r}). "
                "Unlimited/paid plan-e proceed korchi na."
            )
    else:
        st_now, sel_now, free_ok = _plan_state()
        if st_now and not free_ok:
            raise RuntimeError(
                f"Proton-e Free plan card pawa jayni ebong onno plan selected ache: {sel_now!r}."
            )
        log("[proton] Free plan card dekhacche na (maybe already selected) — skip.")
        plan_selected = bool(free_ok or not st_now)

    # Double-check: Start button click-er age abar dekhi Free plan-i selected ache
    st_final, sel_final, free_final = _plan_state()
    if st_final and not free_final:
        raise RuntimeError(
            f"Proton-e Free plan select hoyni (Start click-er age check; selected: {sel_final!r})."
        )



def start_proton_signup_raw(cdp, port):
    """Proton Mail signup first part — raw CDP diye (Playwright chara):
    Free plan -> username unique (icon-size-4 color-success) -> password/confirm
    -> Start using Proton Mail now -> No, thanks -> Human Verification Email
    option click."""
    page = cdp
    log("[proton] Proton Mail signup page ready korchi (raw CDP)...")
    human_look_around_raw = random.uniform(2.5, 4.5)
    log(f"[human] Proton signup page dekhe nicchi (~{human_look_around_raw:.1f}s)...")
    t_look = time.time() + human_look_around_raw
    while time.time() < t_look:
        time.sleep(random.uniform(0.4, 0.8))
        try:
            page.mouse_event("mouseWheel", 0, 0) if False else None
        except Exception:
            pass

    # Scroll helper via JS (already viewport-e thakle scroll kore na — smooth
    # scroll-er somoy stale coordinate problem avoid kore)
    def scroll_to(js_find_expr):
        page.eval(
            "(()=>{const e=(" + js_find_expr + "); if(!e) return;"
            " const r=e.getBoundingClientRect();"
            " if(r.x<0||r.y<0||r.right>innerWidth||r.bottom>innerHeight){ e.scrollIntoView({block:'center'}); }})()"
        )
        time.sleep(random.uniform(0.4, 0.75))

    def rect_of(js_find_expr):
        return page.eval(
            "(()=>{const e=(" + js_find_expr + "); if(!e) return null; const r=e.getBoundingClientRect();"
            " return {x:r.x+r.width/2, y:r.y+r.height/2, w:r.width, h:r.height, txt:(e.innerText||'').slice(0,80)};})()"
        )

    def fill_text_field(rect, selector, value, delay_ms, label, context_id=None):
        """Raw CDP typing + hidden-tab/focus fallback: Input.insertText, tarpor
        React-controlled field-e DOM native setter + events."""

        def cur():
            try:
                return (
                    page.eval(
                        "(document.querySelector(" + json.dumps(selector) + ")||{}).value || ''",
                        context_id=context_id,
                    )
                    or ""
                ).strip()
            except Exception:
                return ""

        page.click(rect["x"], rect["y"])
        time.sleep(random.uniform(0.2, 0.4))
        try:
            page.clear_focused_with_ctrl_a()
        except Exception:
            pass
        time.sleep(0.15)
        page.type_text(value, delay_ms=delay_ms)
        time.sleep(0.5)
        if cur() == value:
            return True
        # Trusted CDP insertText (hidden/background tab-e raw key miss hole)
        try:
            page.eval(
                "(()=>{const e=document.querySelector(" + json.dumps(selector) + ");"
                " if(e){e.focus(); if(e.select)e.select();} return true;})()",
                context_id=context_id,
            )
            time.sleep(0.15)
            page.send("Input.insertText", {"text": value})
            time.sleep(0.5)
        except Exception as e:
            log(f"[proton] {label} insertText fallback warning: {e}")
        if cur() == value:
            log(f"[proton] {label} Input.insertText fallback OK")
            return True
        # Last resort: DOM native setter + input/change events
        try:
            ok = page.eval(
                "(()=>{const e=document.querySelector(" + json.dumps(selector) + "); if(!e) return false;"
                " const proto=(e.tagName==='TEXTAREA')?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;"
                " const setter=Object.getOwnPropertyDescriptor(proto,'value').set;"
                " e.focus(); setter.call(e," + json.dumps(value) + ");"
                " e.dispatchEvent(new Event('input',{bubbles:true}));"
                " e.dispatchEvent(new Event('change',{bubbles:true})); return true;})()",
                context_id=context_id,
            )
            time.sleep(0.4)
            if ok and cur() == value:
                log(f"[proton] {label} DOM fallback OK")
                return True
        except Exception as e:
            log(f"[proton] {label} DOM fallback warning: {e}")
        log(f"[proton] {label} fill mismatch (got len={len(cur())})")
        return False

    # 1) Free plan card wait + select (helper function)
    select_proton_free_plan_raw(page)

    # 2) Start using Proton Mail now click
    start_expr = (
        "[...document.querySelectorAll('button')].find(x=>x.offsetWidth>0 && "
        "(/start using|begin proton|start using proton/i.test(x.innerText||'') || "
        "((x.className||'').includes('button-pill') && (x.className||'').includes('button-solid-norm'))))"
    )
    scroll_to(start_expr)
    start_rect = rect_of(start_expr)
    if not start_rect:
        raise RuntimeError("Proton 'Start using Proton Mail now' button pawa jayni.")
    log(f"[proton] 'Start using Proton Mail now' click korchi... ({start_rect['txt']!r})")
    time.sleep(random.uniform(0.4, 0.9))
    page.click(start_rect["x"], start_rect["y"])
    time.sleep(random.uniform(2.0, 3.0))

    # 3) Username iframe + unique check
    fid = None
    t0 = time.time()
    while time.time() - t0 < 35:
        fid = page.frame_id("name=email")
        if fid:
            break
        time.sleep(0.5)
    if not fid:
        raise RuntimeError("Proton username challenge iframe (Name=email) pawa jayni.")
    log("[verify] Proton username field pawa gyeche (iframe challenge): OK")
    ctx_id = page.isolated_world(fid)

    def iframe_rects():
        ifr = page.eval(
            "(()=>{const f=[...document.querySelectorAll('iframe')].find(x=>(x.src||'').includes('Name=email'));"
            " if(!f) return null; f.scrollIntoView({block:'center'}); const r=f.getBoundingClientRect();"
            " return {x:r.x,y:r.y,w:r.width,h:r.height};})()"
        )
        time.sleep(0.3)
        ifr = page.eval(
            "(()=>{const f=[...document.querySelectorAll('iframe')].find(x=>(x.src||'').includes('Name=email'));"
            " if(!f) return null; const r=f.getBoundingClientRect(); return {x:r.x,y:r.y,w:r.width,h:r.height};})()"
        )
        inr = page.eval(
            "(()=>{const e=document.querySelector('#username'); if(!e) return null; const r=e.getBoundingClientRect();"
            " return {x:r.x,y:r.y,w:r.width,h:r.height};})()",
            context_id=ctx_id,
        )
        return ifr, inr

    chosen = None
    for attempt in range(1, 9):
        cand = generate_username()
        log(f"[proton] username try {attempt}/8: {cand}")
        ifr, inr = iframe_rects()
        if not ifr or not inr:
            raise RuntimeError("Proton username input rect pawa jayni.")
        fill_text_field(
            {
                "x": ifr["x"] + inr["x"] + inr["w"] / 2,
                "y": ifr["y"] + inr["y"] + inr["h"] / 2,
            },
            "#username",
            cand,
            max(THINK_TYPE_MIN_DELAY_MS, 60),
            f"username {cand}",
            context_id=ctx_id,
        )

        ok = False
        t0 = time.time()
        while time.time() - t0 < 18:
            time.sleep(0.5)
            try:
                st = page.eval(
                    "(()=>{const inp=document.querySelector('#username');"
                    " const s=document.querySelector('.icon-size-4.color-success');"
                    " const r=s?s.getBoundingClientRect():null;"
                    " return {val: inp?inp.value:null, succ: !!(s && r.width>0 && r.height>0),"
                    " body:(document.body.innerText||'').slice(0,300)};})()",
                    context_id=ctx_id,
                )
            except Exception:
                st = None
            if st and st.get("succ") and (st.get("val") or "").strip().lower() == cand.lower():
                ok = True
                break
            if st and any(
                k in (st.get("body") or "").lower()
                for k in ("already", "not available", "unavailable", "taken", "try another", "invalid")
            ):
                log(f"[proton] username {cand!r} available na; abar chesta korchi...")
                break
        if ok:
            chosen = cand
            log(
                f"[verify] Proton username unique: OK -> {cand} "
                "(class 'icon-size-4 color-success' visible)"
            )
            break
        log(f"[proton] username {cand!r} unique hoyni; abar try korchi...")
        human_pause(0.6, 1.4)

    if not chosen:
        raise RuntimeError("Proton-e unique username pawa jayni (8 attempt-er poreo).")

    # 4) Password + confirm password
    pw_js = "document.querySelector('#password')"
    scroll_to(pw_js)
    pw_rect = rect_of(pw_js)
    if not pw_rect:
        raise RuntimeError("Proton password field (#password) pawa jayni.")
    log("[human] Proton password likhchi...")
    human_pause(1.0, 2.0)
    if not fill_text_field(
        pw_rect,
        "#password",
        PROTON_PASSWORD,
        max(THINK_TYPE_MIN_DELAY_MS, 65),
        "password",
    ):
        raise RuntimeError("Proton password field fill verify kora jayni.")
    time.sleep(random.uniform(0.8, 1.5))

    cf_rect = None
    t0 = time.time()
    while time.time() - t0 < 15:
        scroll_to("document.querySelector('#password-confirm')")
        cf_rect = rect_of("document.querySelector('#password-confirm')")
        if cf_rect and cf_rect["w"] > 0 and cf_rect["h"] > 0:
            break
        time.sleep(0.5)
    if not cf_rect:
        raise RuntimeError("Proton confirm password field (#password-confirm) pawa jayni.")
    log("[human] Proton confirm password likhchi...")
    human_pause(0.8, 1.8)
    if not fill_text_field(
        cf_rect,
        "#password-confirm",
        PROTON_PASSWORD,
        max(THINK_TYPE_MIN_DELAY_MS, 65),
        "confirm password",
    ):
        raise RuntimeError("Proton confirm password field fill verify kora jayni.")
    time.sleep(random.uniform(0.8, 1.5))
    vals = page.eval(
        "({pw:document.querySelector('#password').value, cf:document.querySelector('#password-confirm').value})"
    )
    if vals.get("pw") != PROTON_PASSWORD or vals.get("cf") != PROTON_PASSWORD:
        raise RuntimeError("Proton password/confirm password verify kora jayni.")
    log("[verify] Proton password + confirm password: OK (same, hidden)")

    # 5) Submit click
    log("[proton] 'Start using Proton Mail now' button click korchi...")
    scroll_to(start_expr)
    sr = rect_of(start_expr)
    if not sr:
        raise RuntimeError("Proton submit button pawa jayni.")
    human_pause(0.8, 1.6)
    page.click(sr["x"], sr["y"])
    time.sleep(random.uniform(2.5, 3.5))

    # 6) Offer dialog -> decline button
    # prefer text-matched decline; fallback first visible class button
    decline_js = (
        "(()=>{const els=[...document.querySelectorAll('button.w-full.button-large.button-ghost-norm')].filter(x=>x.offsetWidth>0);"
        " if(!els.length) return null;"
        " const e=els.find(x=>/no,?\\s*thanks|nee,?\\s*bedankt|nein,?\\s*danke|non,?\\s*merci|no,?\\s*gracias/i.test(x.innerText||'')) || els[0];"
        " e.scrollIntoView({block:'center'}); const r=e.getBoundingClientRect();"
        " return {x:r.x+r.width/2,y:r.y+r.height/2,txt:e.innerText};})()"
    )
    dr = None
    t0 = time.time()
    while time.time() - t0 < 25:
        dr = page.eval(decline_js)
        if dr:
            break
        time.sleep(0.5)
    if dr:
        log(f"[proton] decline button text: {dr['txt']!r}")
        time.sleep(random.uniform(1.2, 1.8))  # dialog animation settle
        dr2 = page.eval(decline_js)
        if dr2:
            dr = dr2
        page.click(dr["x"], dr["y"])
        log("[verify] dialog-er 'No, thanks'/'Nee, bedankt' click: OK")
        time.sleep(random.uniform(1.8, 2.6))
    else:
        log("[proton] decline dialog dekhacche na — skip korchi.")

    # 7a) CAPTCHA tab (drag puzzle) — email chara verification
    if PROTON_VERIFY_METHOD == "captcha":
        log("[captcha] Human Verification -> CAPTCHA drag-puzzle solve korchi...")
        cap_js = (
            "(()=>{const bs=[...document.querySelectorAll('button[role=\"tab\"]')].filter(b=>b.offsetWidth>0);"
            " let e=bs.find(b=>/captcha/i.test(b.getAttribute('data-testid')||''));"
            " if(!e) e=bs.find(b=>/captcha/i.test(b.innerText||''));"
            " return e||null;})()"
        )
        cap_info = None
        t0 = time.time()
        while time.time() - t0 < 45:
            cap_info = page.eval(
                "(()=>{const e=" + cap_js + "; if(!e) return null; const r=e.getBoundingClientRect();"
                " return {x:r.x+r.width/2,y:r.y+r.height/2,txt:(e.innerText||'').trim(),sel:e.getAttribute('aria-selected'),testid:e.getAttribute('data-testid')};})()"
            )
            if cap_info:
                break
            time.sleep(0.5)
        if not cap_info:
            raise RuntimeError("Human Verification dialog-e CAPTCHA tab pawa jayni.")
        if cap_info.get("sel") != "true":
            for attempt in range(1, 4):
                ri = page.eval(
                    "(()=>{const e=" + cap_js + "; if(!e) return null; const r=e.getBoundingClientRect();"
                    " return {x:r.x+r.width/2,y:r.y+r.height/2};})()"
                )
                if not ri:
                    break
                page.click(ri["x"], ri["y"], human=False)
                time.sleep(random.uniform(0.8, 1.3))
                sel = page.eval(
                    "(()=>{const e=" + cap_js + "; return !!(e && e.getAttribute('aria-selected')==='true');})()"
                )
                if sel:
                    break
                time.sleep(0.4)
        time.sleep(random.uniform(1.8, 2.6))
        ok_captcha = solve_proton_captcha_raw(page, max_attempts=4)
        if not ok_captcha:
            raise RuntimeError("Proton CAPTCHA verification pass koreni.")
        log("[verify] Proton CAPTCHA verification: OK")
        try:
            tail_txt = " ".join((page.eval("document.body.innerText") or "").split())
            log(f"[captcha] verification-er por page: {tail_txt[:350]!r}")
        except Exception:
            pass
        email = f"{chosen}@proton.me"
        # Recovery phrase screen -> display name -> Proton Mail inbox login
        finish_proton_login_raw(page, email)
        # Welcome/onboarding dialogs complete kore inbox clean kori
        try:
            finish_proton_onboarding_raw(page, timeout=75)
        except Exception as e:
            log(f"[proton] onboarding complete warning: {e}")
        # Recovery shuru korar age Proton account state save kori — jate
        # recovery majhpot-e network/onnanno somoshya hole-o resume detection
        # account-ta account_state.json theke chinte pare.
        try:
            save_state(
                email,
                password=PASSWORD,
                proton_username=chosen,
                proton_email=email,
                proton_step1_done=True,
                proton_captcha_done=True,
                proton_logged_in=True,
                proton_recovery_verified=False,
                flow_stage="PROTON_RECOVERY",
                flow_last_completed="Proton account create + login",
                flow_next_step="Proton recovery email add + verify",
                flow_detected_at=time.strftime("%Y-%m-%d %H:%M:%S"),
            )
        except Exception as e:
            log(f"[proton] intermediate state save warning: {e}")
        # Recovery email setup (Security center -> Account recovery -> Email verification)
        recovery_email = ""
        try:
            recovery_email = finish_proton_recovery_raw(page, port, PROTON_PASSWORD, proton_email=email)
        except Exception as e:
            log(f"[proton] recovery setup warning: {e}")
            raise
        try:
            final_url = page.eval("location.href || ''") or ""
        except Exception:
            final_url = ""
        log(f"[verify] Proton signup + login COMPLETE: OK -> {email} (inbox: {final_url})")
        return {
            "username": chosen,
            "email": email,
            "password": PROTON_PASSWORD,
            "captcha_verified": True,
            "proton_logged_in": True,
            "proton_recovery_email": recovery_email,
            "proton_recovery_verified": bool(recovery_email),
            "proton_inbox_url": final_url,
            "proton_step2_done": True,
        }

    # 7) Human Verification dialog -> Email option click (button[role=tab])
    log("[proton] Human Verification dialog-er Email option-er jonno wait korchi...")
    email_tab_find_js = (
        "(()=>{"
        " const buttons=[...document.querySelectorAll('button[role=\"tab\"]')].filter(b=>b.offsetWidth>0);"
        " let e=buttons.find(b=>/email/i.test(b.getAttribute('data-testid')||''));"
        " if(!e){ e=buttons.find(b=>{const s=b.querySelector('[data-title]');"
        "   const t=((s&&s.getAttribute('data-title'))||'')+' '+((s&&s.innerText)||b.innerText||'');"
        "   return /mail|correo|courriel/i.test(t);}); }"
        " if(!e){ const s=[...document.querySelectorAll('[data-title]')].find(x=>x.offsetWidth>0 &&"
        "   /mail|correo|courriel/i.test((x.getAttribute('data-title')||'')+' '+(x.innerText||'')));"
        "   if(s) e=s.closest('button')||s; }"
        " return e || null;"
        "})()"
    )
    email_info = None
    t0 = time.time()
    while time.time() - t0 < 45:
        email_info = page.eval(
            "(()=>{const e=" + email_tab_find_js + "; if(!e) return null;"
            " const r=e.getBoundingClientRect();"
            " return {x:r.x+r.width/2,y:r.y+r.height/2,txt:(e.innerText||'').trim(),"
            " sel:e.getAttribute('aria-selected'), testid:e.getAttribute('data-testid')};})()"
        )
        if email_info:
            break
        time.sleep(0.5)
    if not email_info:
        body_txt = " ".join((page.eval("document.body.innerText") or "").split())
        raise RuntimeError(
            "Human Verification dialog-e Email option pawa jayni. Page: " + body_txt[:400]
        )
    log(
        f"[proton] Email option text: {email_info['txt']!r} "
        f"(testid={email_info.get('testid')!r})"
    )

    clicked = False
    for attempt in range(1, 4):
        # Element visible viewport-e ache kina dekhe dorkar hole scroll kori,
        # tarpor fresh rect niye click kori (smooth scroll-er somoy stale
        # coordinate-e click hoye miss hoto).
        page.eval(
            "(()=>{const e=" + email_tab_find_js + "; if(!e) return;"
            " const r=e.getBoundingClientRect();"
            " if(r.x<0||r.y<0||r.right>innerWidth||r.bottom>innerHeight){ e.scrollIntoView({block:'center'}); }})()"
        )
        time.sleep(random.uniform(0.6, 1.0))
        rect = page.eval(
            "(()=>{const e=" + email_tab_find_js + "; if(!e) return null;"
            " const r=e.getBoundingClientRect();"
            " return {x:r.x+r.width/2,y:r.y+r.height/2,"
            " inView: r.x>=0 && r.y>=0 && r.right<=innerWidth && r.bottom<=innerHeight};})()"
        )
        if not rect:
            break
        log(
            f"[proton] Email tab click attempt {attempt}/3 at "
            f"({rect['x']:.0f},{rect['y']:.0f}) inView={rect['inView']}"
        )
        page.click(rect["x"], rect["y"])
        time.sleep(random.uniform(0.8, 1.3))
        state = page.eval(
            "(()=>{const e=" + email_tab_find_js + ";"
            " const aria=!!(e && e.getAttribute('aria-selected')==='true');"
            " const dlg=[...document.querySelectorAll('[role=\"dialog\"],[aria-modal=\"true\"],dialog')].find(d=>d.offsetWidth>0);"
            " let panel=false; if(dlg){ const txt=(dlg.innerText||'').toLowerCase();"
            " panel=/verification code|verificatiecode|verifizierungscode|code de v|código|code de vérification/i.test(txt); }"
            " return {aria, panel};})()"
        )
        if state and (state.get("aria") or state.get("panel")):
            clicked = True
            break
        log(f"[proton] Email tab click attempt {attempt} kaj koreni; abar chesta korchi...")
        time.sleep(0.5)

    if not clicked:
        # Fallback: focus + JS click (trusted mouse click fail korle)
        try:
            page.eval(
                "(()=>{const e=" + email_tab_find_js + "; if(e){ e.focus(); e.click(); }})()"
            )
            time.sleep(1.0)
            clicked = bool(
                page.eval(
                    "(()=>{const e=" + email_tab_find_js + "; return !!(e && e.getAttribute('aria-selected')==='true');})()"
                )
            )
        except Exception:
            pass
    if not clicked:
        raise RuntimeError(
            "Human Verification dialog-e Email tab click kaj koreni (Email tab active hoyni)."
        )
    time.sleep(random.uniform(0.8, 1.5))
    log("[verify] Human Verification dialog-e Email option click kora holo: OK (Email tab active)")

    # 8) Email address (<GMAIL_VERIFY_BASE>+1, +2, ...) + Get verification code
    verify_email, alias_no = next_gmail_alias()
    email_input_js = "document.querySelector('#email')"
    email_in_rect = None
    t0 = time.time()
    while time.time() - t0 < 20:
        scroll_to(email_input_js)
        email_in_rect = rect_of(email_input_js)
        if email_in_rect and email_in_rect["w"] > 0:
            break
        time.sleep(0.5)
    if not email_in_rect:
        raise RuntimeError("Proton verification email input (#email) pawa jayni.")
    log(f"[proton] verification email likhchi: {verify_email}")
    if not fill_text_field(
        email_in_rect,
        "#email",
        verify_email,
        max(THINK_TYPE_MIN_DELAY_MS, 55),
        "verification email",
    ):
        raise RuntimeError("Proton verification email field fill verify fail.")
    time.sleep(random.uniform(0.6, 1.0))
    got_email = page.eval("(document.querySelector('#email')||{}).value || ''")
    if got_email.strip().lower() != verify_email.lower():
        raise RuntimeError(f"Proton verification email field verify fail (got {got_email!r}).")
    log(f"[verify] Proton verification email field: OK -> {verify_email}")

    # 'Get verification code' button (class: button w-full button-large button-solid-norm mt-6)
    get_code_js = (
        "(()=>{const dlg=[...document.querySelectorAll('[role=\"dialog\"],[aria-modal=\"true\"],dialog')].find(d=>d.offsetWidth>0);"
        " if(!dlg) return null; const b=[...dlg.querySelectorAll('button')].find(b=>b.offsetWidth>0 &&"
        " (/^get verification code$|^verification code$|verificatiecode|verifizierungscode|envoyer.*code|send.*code/i.test((b.innerText||'').trim())"
        " || ((b.className||'').includes('button-solid-norm') && (b.className||'').includes('mt-6'))));"
        " if(!b) return null; b.scrollIntoView({block:'center'}); const r=b.getBoundingClientRect();"
        " return {x:r.x+r.width/2,y:r.y+r.height/2,txt:(b.innerText||'').trim()};})()"
    )
    gc_btn = None
    t0 = time.time()
    while time.time() - t0 < 20:
        gc_btn = page.eval(get_code_js)
        if gc_btn:
            break
        time.sleep(0.4)
    if not gc_btn:
        raise RuntimeError("Proton 'Get verification code' button pawa jayni.")
    time.sleep(random.uniform(0.6, 1.0))
    gc_btn = page.eval(get_code_js) or gc_btn
    log(f"[proton] '{gc_btn['txt']}' click korchi...")
    page.click(gc_btn["x"], gc_btn["y"])

    # Wait for verification code input (#verification, maxlength 6)
    t0 = time.time()
    ver_ready = False
    while time.time() - t0 < 30:
        try:
            ver_ready = bool(
                page.eval(
                    "(()=>{const e=document.querySelector('#verification'); if(!e) return false;"
                    " const r=e.getBoundingClientRect(); return r.width>0 && r.height>0;})()"
                )
            )
        except Exception:
            ver_ready = False
        if ver_ready:
            break
        time.sleep(0.5)
    if not ver_ready:
        body_txt = " ".join((page.eval("document.body.innerText") or "").split())
        raise RuntimeError("Proton verification code input (#verification) asheni. Page: " + body_txt[:300])
    log("[verify] Proton verification code input ready: OK")

    # 9) Gmail inbox theke code niye Proton-e verify
    code = get_proton_verification_code_from_gmail(port, verify_email)
    ver_js = "document.querySelector('#verification')"
    scroll_to(ver_js)
    vr = rect_of(ver_js)
    if not vr:
        raise RuntimeError("Proton #verification input rect pawa jayni.")
    if not fill_text_field(vr, "#verification", code, 75, "verification code"):
        raise RuntimeError("Proton verification code field fill verify fail.")
    time.sleep(random.uniform(0.7, 1.1))
    got_code = page.eval("(document.querySelector('#verification')||{}).value || ''")
    if got_code.strip() != code:
        raise RuntimeError(f"Proton verification code field verify fail (got {got_code!r}).")
    log(f"[verify] Proton verification code field: OK -> {code}")

    verify_btn_js = (
        "(()=>{const dlg=[...document.querySelectorAll('[role=\"dialog\"],[aria-modal=\"true\"],dialog')].find(d=>d.offsetWidth>0);"
        " if(!dlg) return null; const b=[...dlg.querySelectorAll('button')].find(b=>b.offsetWidth>0 &&"
        " /^(verify|verifi[eë]r|verifiëren|bestätigen|confirmer|verificar|conferma)$/i.test((b.innerText||'').trim()));"
        " if(!b) return null; const r=b.getBoundingClientRect();"
        " return {x:r.x+r.width/2,y:r.y+r.height/2,txt:(b.innerText||'').trim()};})()"
    )
    vb = page.eval(verify_btn_js)
    if not vb:
        raise RuntimeError("Proton 'Verify' button pawa jayni.")
    time.sleep(random.uniform(0.5, 0.9))
    vb = page.eval(verify_btn_js) or vb
    log(f"[proton] '{vb['txt']}' (code verify) click korchi...")
    page.click(vb["x"], vb["y"])
    time.sleep(random.uniform(2.0, 3.0))

    # Result check (error na thakle verified)
    err_ok = False
    result_body = ""
    for _ in range(12):
        time.sleep(0.7)
        try:
            result_body = page.eval("document.body.innerText || ''") or ""
            dlg_txt = page.eval(
                "(()=>{const dlg=[...document.querySelectorAll('[role=\"dialog\"],[aria-modal=\"true\"],dialog')].find(d=>d.offsetWidth>0);"
                " return dlg ? (dlg.innerText||'') : '';})()"
            ) or ""
        except Exception:
            result_body, dlg_txt = "", ""
        low = (result_body + " " + dlg_txt).lower()
        if any(
            k in low
            for k in (
                "email address already used",
                "address already used",
                "already in use",
                "already been used",
                "already used",
                "e-mailadres is al gebruikt",
            )
        ):
            raise RuntimeError(
                f"Proton verification email {verify_email} already used — next run-e next alias use hobe."
            )
        if any(
            k in low
            for k in (
                "verification successful",
                "email verified",
                "verified successfully",
                "creating your account",
                "account created",
                "welcome to proton",
                "add a recovery method",
                "recovery method",
            )
        ) or not (dlg_txt or "").strip():
            err_ok = True
            break
    if not err_ok:
        # error toast chara dialog theke gele o verified dhori; na gele check kori
        try:
            still = page.eval(
                "(()=>{const dlg=[...document.querySelectorAll('[role=\"dialog\"],[aria-modal=\"true\"],dialog')].find(d=>d.offsetWidth>0);"
                " return dlg ? (dlg.innerText||'').toLowerCase() : '';})()"
            ) or ""
        except Exception:
            still = ""
        if "verification code" in still and "verify" in still:
            raise RuntimeError(
                "Proton verification code accept hoyni (dialog ekhono verification code chaiche)."
            )
    log(f"[verify] Proton email verification: OK -> {verify_email} (code={code})")

    email = f"{chosen}@proton.me"
    log(f"[proton] first step complete: username={chosen} -> {email} | verify email={verify_email}")
    return {
        "username": chosen,
        "email": email,
        "password": PROTON_PASSWORD,
        "email_verification_clicked": True,
        "gmail_verification_email": verify_email,
        "gmail_alias_no": alias_no,
        "verification_code": code,
        "proton_step2_done": True,
    }


def _pm_mail_text(pm):
    """Proton Mail-er open conversation-er text — email body ta
    iframe[data-testid="content-iframe"]-er bhitore thake, tai main document
    + same-origin iframe dutor text-i niye return kori."""
    try:
        return (
            pm.eval(
                "(()=>{let t=(document.body&&document.body.innerText)||'';"
                " for(const f of document.querySelectorAll('iframe')){"
                "  try{const d=f.contentDocument; if(d&&d.body) t+='\\n'+(d.body.innerText||'');}"
                "  catch(e){}"
                " }"
                " return t;})()"
            )
            or ""
        )
    except Exception:
        return ""


def _pm_content_iframe_len(pm):
    try:
        return int(
            pm.eval(
                "(()=>{let n=0; for(const f of document.querySelectorAll('iframe')){"
                "  try{const d=f.contentDocument; if(d&&d.body) n+=(d.body.innerText||'').length;}"
                "  catch(e){}}"
                " return n;})()"
            )
            or 0
        )
    except Exception:
        return 0


def _pm_in_conversation(pm):
    try:
        return bool(
            pm.eval(
                "(()=>{const p=location.pathname||'';"
                " if(/\\/inbox\\/[A-Za-z0-9_=-]{12,}/.test(p)) return true;"
                " return !!document.querySelector('[data-testid=\"conversation-header\"]');})()"
            )
        )
    except Exception:
        return False


def _pm_inbox_url(pm):
    try:
        href = pm.eval(
            "(()=>{const a=document.querySelector('[data-testid=\"navigation-link:inbox\"]');"
            " if(a&&a.href) return a.href;"
            " const m=(location.pathname||'').match(/^\\/u\\/(\\d+)\\//);"
            " if(m) return 'https://mail.proton.me/u/'+m[1]+'/inbox';"
            " return 'https://mail.proton.me/';})()"
        )
        if href:
            return href
    except Exception:
        pass
    return "https://mail.proton.me/"


def _pm_refresh_inbox(pm, url=None):
    """Proton inbox refresh — sidebar refresh button click kori; na pawa gele
    (ba force reload dorkar hole) Page.reload / navigate kori, jate notun mail
    list-e ashe."""
    clicked = False
    if not url:
        try:
            clicked = bool(
                pm.eval(
                    "(()=>{const el=document.querySelector('[data-testid=\"navigation-link:refresh-folder\"]');"
                    " if(!el) return false;"
                    " const btn=el.closest('button,[role=\"button\"],a')||el;"
                    " btn.click(); return true;})()"
                )
            )
        except Exception:
            clicked = False
    if clicked:
        return "refresh-button"
    try:
        if url:
            pm.send("Page.navigate", {"url": url})
        else:
            pm.send("Page.reload", {})
        return "reload"
    except Exception:
        return "failed"


def wait_github_launch_code_in_proton_raw(port, timeout=GMAIL_CODE_TIMEOUT, proton_email=""):
    """Proton Mail inbox theke GitHub launch code mail khule content load
    (decrypt) howa porjonto wait kore code return kore. Email body ta
    content-iframe-er bhitore thake; tai iframe text o pora hoy. Mail khola
    matro refresh kora hoy na — content load-er somoy dewa hoy. GitHub mail
    Primary chara onno category (Social/Promotions/Newsletters)-e geleo
    category cycle kore khuje ber kora hoy."""
    t = _raw_page_target(port, "mail.proton.me") or _raw_page_target(port, "account.proton.me")
    if t is None:
        raise RuntimeError("Proton Mail tab pawa jayni (GitHub code padhte).")
    pm = RawCDP(t["webSocketDebuggerUrl"])
    try:
        try:
            _cdp_http_json(port, f"/json/activate/{t['id']}")
        except Exception:
            pass
        # Mail tab-i foreground-e rakhi — background tab-e Proton-er message
        # content iframe majhe majhe load/decrypt hoy na (0 chars).
        try:
            pm.send("Page.bringToFront", {})
        except Exception:
            pass
        inbox_url = "https://mail.proton.me/"
        # Prothome inbox list view te ensure kori (recovery page/conversation
        # view theke hole inbox-e niye asi)
        t0 = time.time()
        nav_tries = 0
        while time.time() - t0 < 45:
            pause = _net_pause_if_offline("Proton inbox navigation")
            if pause:
                t0 += pause
            try:
                u_now = pm.eval("location.href || ''") or ""
            except Exception:
                u_now = ""
            if "mail.proton.me" not in u_now:
                pm.send("Page.navigate", {"url": inbox_url})
                time.sleep(4.0)
                continue
            if _pm_in_conversation(pm):
                inbox_url = _pm_inbox_url(pm)
                pm.send("Page.navigate", {"url": inbox_url})
                time.sleep(3.0)
                continue
            try:
                ready = bool(
                    pm.eval(
                        "!!document.querySelector('[data-testid=\"message-list-loaded\"]') || "
                        "!!document.querySelector('[data-testid^=\"message-item:\"]')"
                    )
                )
            except Exception:
                ready = False
            if ready:
                inbox_url = _pm_inbox_url(pm)
                break
            nav_tries += 1
            if nav_tries > 12:
                break
            time.sleep(1.0)
        inbox_base = inbox_url.split("#", 1)[0].rstrip("/")
        if "/u/" not in inbox_base:
            inbox_base = "https://mail.proton.me/u/1/inbox"

        # Tab-e thik account-ta khula ache kina niscit kori — vul account-er
        # inbox hole GitHub mail kokhono ashe na.
        if proton_email:
            def _pm_acct_ok():
                try:
                    tt = (
                        (pm.eval("document.title || ''") or "")
                        + " "
                        + ((pm.eval("(document.body && document.body.innerText) || ''") or "")[:1800])
                    ).lower()
                except Exception:
                    tt = ""
                return proton_email.lower() in tt

            if not _pm_acct_ok():
                log(
                    f"[proton-mail] inbox-e expected account ({proton_email}) nei; "
                    f"thik /u/N inbox khuje ber korchi..."
                )
                found_acct = False
                for idx in range(1, 7):
                    try:
                        pm.send("Page.navigate", {"url": f"https://mail.proton.me/u/{idx}/inbox"})
                    except Exception:
                        pass
                    time.sleep(4.0)
                    if _pm_acct_ok():
                        inbox_base = f"https://mail.proton.me/u/{idx}/inbox"
                        found_acct = True
                        log(f"[proton-mail] thik account inbox pawa gyeche: /u/{idx}")
                        break
                if not found_acct:
                    raise RuntimeError(
                        f"Proton Mail tab-e expected account ({proton_email}) pawa jayni."
                    )

        deadline = time.time() + timeout
        attempt = 0
        last_log = 0.0
        last_cat_switch = 0.0
        cat_idx = 0
        refresh_count = 0
        while time.time() < deadline:
            pause = _net_pause_if_offline("GitHub launch code mail wait")
            if pause:
                deadline += pause
            attempt += 1
            # Conversation view already open? -> content load/decrypt er wait
            if _pm_in_conversation(pm):
                subj = ""
                try:
                    subj = (
                        pm.eval(
                            "(()=>{const e=document.querySelector('[data-testid=\"conversation-header:subject\"]');"
                            " return e?(e.innerText||''):'';})()"
                        )
                        or ""
                    )
                except Exception:
                    subj = ""
                log(f"[proton-mail] mail open: {subj[:90]!r}; content load-er wait korchi...")
                conv_t0 = time.time()
                wait_log = 0.0
                while time.time() - conv_t0 < 35:
                    pause = _net_pause_if_offline("Proton mail content load")
                    if pause:
                        conv_t0 += pause
                        deadline += pause
                    txt = _pm_mail_text(pm)
                    code = extract_launch_code(txt)
                    if code and re.fullmatch(r"[A-Za-z0-9]{6,8}", code) and re.search(r"\d", code):
                        log(f"[proton-mail] GitHub launch code found: {code}")
                        return code
                    if time.time() - wait_log > 5:
                        wait_log = time.time()
                        ilen = _pm_content_iframe_len(pm)
                        log(
                            f"[proton-mail] mail content load hocche... "
                            f"({int(time.time()-conv_t0)}s, iframe text {ilen} chars)"
                        )
                        if ilen == 0:
                            # Tab ta foreground-e niye iframe ta viewport-e ani —
                            # visible na hole Proton body lazy-load na korte pare.
                            try:
                                pm.send("Page.bringToFront", {})
                            except Exception:
                                pass
                            try:
                                pm.eval(
                                    "(()=>{const f=document.querySelector('iframe[data-testid=\"content-iframe\"]');"
                                    " if(f) f.scrollIntoView({block:'center'});})()"
                                )
                            except Exception:
                                pass
                    time.sleep(1.2)
                log(
                    "[proton-mail] 35s wait-er poro mail content/launch code pawa jayni; "
                    "inbox-e ferot jacchi..."
                )
                try:
                    pm.send("Page.navigate", {"url": inbox_base + "#category=primary"})
                except Exception:
                    pass
                time.sleep(3.5)
                continue

            # Inbox list view -> GitHub mail khuje ber kori
            try:
                items = pm.eval(
                    "(()=>[...document.querySelectorAll('[data-testid^=\"message-item:\"]')]"
                    ".filter(e=>{const r=e.getBoundingClientRect(); return r.width>0&&r.height>0;})"
                    ".map((e,i)=>{const r=e.getBoundingClientRect();"
                    " return {i, tid:e.getAttribute('data-testid')||'', txt:(e.innerText||'').replace(/\\s+/g,' ').slice(0,220),"
                    " x:r.x+r.width/2, y:r.y+r.height/2};}))()"
                ) or []
            except Exception:
                items = []
            matched = None
            # prefer newest "launch code" mail
            for it in items:
                blob = (it.get("tid", "") + " " + it.get("txt", "")).lower()
                if "github" in blob and "launch code" in blob:
                    matched = it
                    break
            if matched is None:
                for it in items:
                    blob = (it.get("tid", "") + " " + it.get("txt", "")).lower()
                    if "github" in blob and (
                        "verify" in blob or "code" in blob or "device" in blob
                    ):
                        matched = it
                        break
            if matched:
                log(f"[proton-mail] GitHub mail found: {matched['txt'][:130]!r}")
                try:
                    pm.send("Page.bringToFront", {})
                except Exception:
                    pass
                try:
                    pm.click(matched["x"], matched["y"], human=False)
                except Exception:
                    pass
                opened = False
                for _ in range(18):
                    time.sleep(0.8)
                    if _pm_in_conversation(pm):
                        opened = True
                        break
                if not opened:
                    # JS click fallback (data-testid diye)
                    try:
                        pm.eval(
                            "(()=>{const els=[...document.querySelectorAll('[data-testid^=\"message-item:\"]')];"
                            " const e=els.find(x=>/github/i.test(x.getAttribute('data-testid')||'') && /launch code/i.test(x.getAttribute('data-testid')||''))"
                            "   || els.find(x=>/github/i.test(x.getAttribute('data-testid')||''));"
                            " if(e){e.click(); return true;} return false;})()"
                        )
                    except Exception:
                        pass
                    for _ in range(12):
                        time.sleep(0.8)
                        if _pm_in_conversation(pm):
                            opened = True
                            break
                if opened:
                    log("[proton-mail] mail khola holo; content load-er wait korchi...")
                    continue
                log("[proton-mail] mail click-er por conversation open hoyni; abar try korbo...")
                time.sleep(2.0)
                continue

            # Matching mail nei. Proton inbox page ta refresh kori (refresh
            # button / page reload) jate notun GitHub mail list-e ashe; majhe
            # majhe category (Primary/Social/Promotions/Newsletters) o pala kori.
            now = time.time()
            if now - last_log > 10:
                last_log = now
                try:
                    cat_now = pm.eval("location.hash || ''") or ""
                except Exception:
                    cat_now = ""
                titles = [str(it.get("tid", ""))[:45] for it in items[:3]]
                rem = max(0, int(deadline - now))
                log(
                    f"[proton-mail] GitHub code mail-er wait... (cat={cat_now!r}, "
                    f"items={len(items)}, titles={titles}, {rem}s baki)"
                )
            if now - last_cat_switch > 8:
                last_cat_switch = now
                refresh_count += 1
                if refresh_count % 3 == 0:
                    try:
                        hrefs = pm.eval(
                            "(()=>[...document.querySelectorAll('[data-testid^=\"category-tab-\"]')]"
                            ".filter(e=>e.offsetWidth>0).map(e=>e.href||e.getAttribute('href')||'')"
                            ".filter(Boolean))()"
                        ) or []
                    except Exception:
                        hrefs = []
                    if not hrefs:
                        hrefs = [
                            inbox_base + "#category=primary",
                            inbox_base + "#category=social",
                            inbox_base + "#category=promotions",
                            inbox_base + "#category=newsletters",
                        ]
                    norm = []
                    for h in hrefs:
                        if h.startswith("/"):
                            h = "https://mail.proton.me" + h
                        if h.startswith("http"):
                            norm.append(h)
                    hrefs = norm or [
                        inbox_base + "#category=primary",
                        inbox_base + "#category=social",
                        inbox_base + "#category=promotions",
                        inbox_base + "#category=newsletters",
                    ]
                    cat_idx = (cat_idx + 1) % len(hrefs)
                    target = hrefs[cat_idx]
                    try:
                        pm.send("Page.navigate", {"url": target})
                    except Exception:
                        pass
                    time.sleep(1.0)
                    # hash-only navigate reload kore na, tai explicit reload
                    try:
                        pm.send("Page.reload", {})
                    except Exception:
                        pass
                    log(f"[proton-mail] category switch + reload -> {target.split('#')[-1]}")
                    time.sleep(4.0)
                else:
                    how = _pm_refresh_inbox(pm)
                    log(f"[proton-mail] inbox refresh ({how})")
                    time.sleep(4.0)
            time.sleep(2.0)

        # Timeout — Proton tab-er debug save kori
        try:
            ts = time.strftime("%Y%m%d_%H%M%S")
            url_last = pm.eval("location.href || ''") or ""
            title_last = pm.eval("document.title || ''") or ""
            body_last = _pm_mail_text(pm)
            txtp = DEBUG_DIR / f"proton_mail_timeout_{ts}.txt"
            txtp.write_text(
                f"URL: {url_last}\nTITLE: {title_last}\n\n{body_last}",
                encoding="utf-8",
            )
            pm.screenshot(str(DEBUG_DIR / f"proton_mail_timeout_{ts}.png"))
            log(f"[proton-mail] timeout debug saved: {txtp.name}")
        except Exception:
            pass
    finally:
        try:
            pm.close()
        except Exception:
            pass
    raise RuntimeError("Proton Mail-e GitHub launch code mail/code pawa jayni.")


def run_github_signup_with_proton_phase(port, proton_email, password):
    """Playwright (GitHub tab) diye GitHub signup kore, launch code Proton Mail
    (raw CDP) theke niye verify kore.

    NOTE: Code screen ready howar por Playwright connection-ta bondho kore
    dewa hoy — Playwright attached thakle Proton Mail-er message body
    (content-iframe) decrypt/load hoy na (0 chars theke jay, script shesh
    korle load hoy). Tai Playwright disconnect kore raw CDP diye Proton inbox
    theke code pori, tarpor abar Playwright reconnect kore code enter kori."""
    username = None
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=60000)
        context = browser.contexts[0] if browser.contexts else browser.new_context()
        gh_page = next(
            (pg for pg in context.pages if "github.com/signup" in (pg.url or "")),
            None,
        )
        if gh_page is None:
            gh_page = next(
                (pg for pg in context.pages if "github.com" in (pg.url or "")),
                None,
            )
        if gh_page is None:
            gh_page = context.new_page()
        gh_page.bring_to_front()
        log(f"[github] {proton_email}: GitHub signup shuru (Proton Mail code use korbo)...")
        ensure_github_logged_out(gh_page)
        if not open_github_signup(gh_page):
            raise RuntimeError("GitHub signup form load hoyni.")
        code_input, username = submit_signup_until_code(
            gh_page, proton_email, password, timeout=MANUAL_CAPTCHA_TIMEOUT
        )
        log(f"[github] code screen ready; username={username}")

    # Playwright disconnect — ekhon Proton Mail-er message body load/decrypt
    # hole content-iframe theke code pora jabe (Playwright attached thakle
    # Proton body load kore na).
    log("[github] Playwright disconnect kora holo (Proton Mail content load-er jonno); code khujchi...")
    time.sleep(1.0)
    code = wait_github_launch_code_in_proton_raw(
        port, timeout=GMAIL_CODE_TIMEOUT, proton_email=proton_email
    )
    time.sleep(0.6)
    with sync_playwright() as p2:
        browser2 = p2.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=60000)
        context2 = browser2.contexts[0] if browser2.contexts else browser2.new_context()
        gh_page2 = next(
            (pg for pg in context2.pages if "github.com" in (pg.url or "")),
            None,
        )
        if gh_page2 is None:
            gh_page2 = context2.new_page()
        gh_page2.bring_to_front()
        if not enter_launch_code(gh_page2, code):
            raise RuntimeError("GitHub launch code enter kora jayni.")
        time.sleep(2)
        save_state(
            proton_email,
            username=username,
            password=password,
            code=code,
            account_created=True,
            signup_done=True,
        )
        log(f"[verify] GitHub account CREATED (Proton Mail diye): OK -> {username} | {proton_email}")
        return username, code


def run_github_post_signup_setup(port, username, proton_email, password):
    """Proton Mail diye GitHub account toiri howar por ager moto baki kaj:
    login -> natural browse -> random order e (profile / repo+file) ->
    Jupyter Notebook codespace -> classic token. Playwright reconnect kore
    run_account_setup() chaliye tar result return kore."""
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=60000)
        context = browser.contexts[0] if browser.contexts else browser.new_context()
        t0 = time.time()
        while not context.pages and time.time() - t0 < 15:
            time.sleep(0.5)
        gh_page = None
        for pg in context.pages:
            try:
                if "github.com" in (pg.url or ""):
                    gh_page = pg
                    break
            except Exception:
                continue
        if gh_page is None:
            gh_page = context.new_page()
        gh_page.bring_to_front()
        log(
            f"[stage] {proton_email}: GitHub account toiri hoyeche — ekhon login -> browse -> "
            "(random order: profile / repo+file) -> codespace -> token shuru..."
        )
        return run_account_setup(gh_page, context, username, proton_email, password)


def _call_with_network_retry(fn, *args, label="stage", max_retries=5, **kwargs):
    """Network problem hole connection wait kore same stage abar call kori."""
    tries = 0
    while True:
        tries += 1
        try:
            return fn(*args, **kwargs)
        except Exception as e:
            if (
                flow_network is not None
                and (flow_network.looks_like_network_error(e) or not flow_network.is_online())
                and tries <= max_retries
            ):
                log(
                    f"[net] {label}-e network problem: {type(e).__name__}: {e}; "
                    "connection asha porjonto wait kore abar chesta korchi..."
                )
                try:
                    flow_network.wait_for_online(log_fn=log, label=label)
                except Exception as ne:
                    log(f"[net] {ne}")
                    raise e
                time.sleep(2.0)
                continue
            raise


def _cycle_end_cleanup(opera_exe, profile_dir, success, cycle_aborted, launch_fresh_after):
    """Cycle shesh: Gmail/Google login rekhe baki sob Opera data clear
    (clear_opera_profile_data) + loop rule onujayi Opera reopen/rest.
    Return: 0 = success, 2 = GitHub account toiri hoyeche kintu pore abort."""
    if success or cycle_aborted:
        try:
            cleared = clear_opera_profile_data(profile_dir)
            log(
                "[cleanup] Opera browser fresh kora holo — Gmail/Google login CHARA sob data "
                "(cookies, cache, history, sessions, storage, temp-mail data) clear; Gmail login rakha hoyeche."
                + (" [cycle aborted but cleaned]" if cycle_aborted and not success else "")
            )
            if cleared and not launch_fresh_after:
                log(
                    "[cleanup] Opera browser data clear + browser bondho kora holo. "
                    f"random {CYCLE_REST_RANGE[0]}-{CYCLE_REST_RANGE[1]} minute rest-er por "
                    "next cycle-e Opera abar open kore kaj shuru hobe."
                )
            elif cleared:
                try:
                    human_pause(0.5, 1.0)
                    launch_fresh_opera_window(opera_exe, profile_dir)
                    log("[cleanup] Opera notun fresh profile diye abar open kora holo (blank start page).")
                    time.sleep(3.0)
                    try:
                        maximize_opera_windows()
                    except Exception:
                        pass
                except Exception as e:
                    log(f"[cleanup] Fresh Opera open korte warning: {type(e).__name__}: {e}")
        except Exception as e:
            log(f"[cleanup] Opera fresh korte error: {type(e).__name__}: {e}")
    if cycle_aborted and not success:
        return 2
    return 0


def run_one_cycle(opera_exe, profile_dir, launch_fresh_after=True):
    """Ekta sompurno cycle (signup -> login -> browse -> profile/repo/file ->
    codespace -> token -> Opera fresh). Success hole 0, fail hole 1 return kore.

    launch_fresh_after=False hole cycle shesh e Opera data clear kore browser
    bondho rakhe (loop-er random 20-25 min rest-er jonno); porer cycle nijei abar open kore.
    """
    global LAST_CYCLE_ERROR
    LAST_CYCLE_ERROR = ""
    port = pick_free_port()
    # Protiti cycle shuru te Opera bondho kore Gmail/Google login CHARA sob
    # browser data clear kori (cookie, storage, history, cache, sessions,
    # saved logins, temp-mail data etc.) — shudhu Proton na, sob site.
    log("[opera] Cycle start: Opera bondho kore Gmail chara sob browser data clear korchi...")
    try:
        clear_opera_profile_data(profile_dir)
    except Exception as e:
        log(f"[opera] start cleanup warning: {e}")
    if opera_pids():
        log("[opera] Running Opera bondho kore notun kore open korchi...")
        if not close_running_opera():
            log(
                "[error] Running Opera bondho kora gelo na. Manually bondho kore "
                "abar run korun."
            )
            return 1

    # Purano tab gulo jate restore na hoy: saved session/tab file muchhe dao
    try:
        clear_opera_saved_tabs(profile_dir)
    except Exception as e:
        log(f"[opera] saved tab clear warning: {e}")

    try:
        proc = launch_opera(opera_exe, profile_dir, port)
    except Exception as e:
        log(f"[error] Opera launch failed: {e}")
        return 1

    log(f"[opera] launched (pid={proc.pid}), remote debugging port={port}")
    if not wait_for_cdp(port, timeout=60):
        log("[error] Opera remote debugging port open hoyni. Abar try korun.")
        return 1
    try:
        n_max = maximize_opera_windows()
        if n_max:
            log(f"[opera] window maximize kora holo ({n_max}) — fullscreen-er moto kaj korbe.")
            time.sleep(0.8)
    except Exception as e:
        log(f"[opera] maximize warning: {e}")
    # Ekadhik Opera window khule gele extra gulo bondho kore single window
    # maximized rakhi (2 ta Opera window / choto window problem fix).
    try:
        enforce_single_maximized_opera(port)
    except Exception as e:
        log(f"[opera] window enforce warning: {e}")

    # ------------------------------------------------------------------
    # Proton Mail signup phase: RAW CDP only (Playwright connect korle
    # Proton CDP automation detect kore "abusive traffic" block dey).
    # ------------------------------------------------------------------
    proton_cdp = None
    try:
        proton_cdp = prepare_fresh_tabs_raw(port)
        log("#" * 64)
        log("# NEW ACCOUNT: Proton Mail signup (raw CDP — no Playwright)")
        log("#" * 64)
        log("[stage] Proton Mail signup (Free plan) shuru korchi...")
        proton_info = start_proton_signup_raw(proton_cdp, port)
        try:
            proton_cdp.close()
        except Exception:
            pass
        proton_cdp = None
        log(
            f"[proton] Proton signup + login COMPLETE -> "
            f"username={proton_info['username']} | email={proton_info['email']} | "
            f"logged_in={proton_info.get('proton_logged_in')}"
        )
        try:
            save_state(
                proton_info["email"],
                password=proton_info["password"],
                proton_username=proton_info["username"],
                proton_email=proton_info["email"],
                proton_step1_done=True,
                gmail_verification_email=proton_info.get("gmail_verification_email") or "",
                gmail_alias_no=proton_info.get("gmail_alias_no") or 0,
                proton_captcha_done=bool(proton_info.get("captcha_verified")),
                proton_logged_in=bool(proton_info.get("proton_logged_in")),
                proton_recovery_email=proton_info.get("proton_recovery_email") or "",
                proton_recovery_verified=bool(proton_info.get("proton_recovery_verified")),
                proton_inbox_url=proton_info.get("proton_inbox_url") or "",
                proton_step2_done=bool(proton_info.get("proton_step2_done")),
            )
        except Exception as e:
            log(f"[proton] state save warning: {e}")
        proton_email = proton_info["email"]
        # Proton recovery email successfully add + verify + Back to inbox howar
        # por ekhon GitHub signup tab khuli (browser open-er somoy GitHub tab
        # open hoy na — tab shudhu ekhanei khole).
        try:
            gh_tab = _cdp_http_json(
                port,
                f"/json/new?{urllib.parse.quote(GITHUB_HOME_URL, safe='')}",
                method="PUT",
            )
            log(
                "[github] Proton recovery email add/verify complete — ekhon GitHub "
                "home tab khulchi (home theke Sign up click korbo)..."
            )
            if gh_tab and gh_tab.get("id"):
                try:
                    _cdp_http_json(port, f"/json/activate/{gh_tab['id']}")
                except Exception:
                    pass
            time.sleep(1.2)
        except Exception as te:
            log(f"[github] GitHub signup tab open warning: {te}")
        log(
            "[stage] Proton signup + login COMPLETE. Ekhon Proton Mail-er code diye "
            "GitHub account create korchi..."
        )
        gh_username = gh_code = None
        try:
            gh_username, gh_code = _call_with_network_retry(
                run_github_signup_with_proton_phase,
                port,
                proton_email,
                PASSWORD,
                label="GitHub signup",
                max_retries=4,
            )
            log(
                f"[verify] GitHub account create COMPLETE: username={gh_username} "
                f"| email={proton_email}"
            )
        except Exception as e:
            LAST_CYCLE_ERROR = f"{type(e).__name__}: {e}"
            log(f"[error] GitHub account create failed: {type(e).__name__}: {e}")
            try:
                gh_page = None
                with sync_playwright() as p2:
                    br = p2.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=30000)
                    ctx2 = br.contexts[0] if br.contexts else None
                    if ctx2:
                        gh_page = next((pg for pg in ctx2.pages if "github.com" in (pg.url or "")), None)
                        if gh_page is not None:
                            dump_debug(gh_page, "error_github_signup_proton")
            except Exception:
                pass
            log("Opera window khola rakha hoyeche; debug folder-er screenshot/text check korun.")
            return 1

        # GitHub account toiri hoye gyeche. Ekhon ager moto baki kaj:
        # login -> browse -> (random order: profile / repo+file) -> codespace -> token.
        # Ekhane kono somoshya hole baki sob skip kore browser data clear (cycle abort).
        success = False
        cycle_aborted = False
        try:
            (
                repo_url,
                blob_url,
                display_name,
                bio,
                codespace_name,
                token_note,
            ) = _call_with_network_retry(
                run_github_post_signup_setup,
                port,
                gh_username,
                proton_email,
                PASSWORD,
                label="GitHub post-signup setup",
                max_retries=5,
            )
            save_state(
                proton_email,
                username=gh_username,
                password=PASSWORD,
                account_ready=True,
                last_error="",
                last_done_at=time.strftime("%Y-%m-%d %H:%M:%S"),
            )
            profile_url = f"https://github.com/{gh_username}"
            log("")
            log("=" * 64)
            log("ALL DONE")
            log(f"  account email : {proton_email}")
            log(f"  proton inbox  : {proton_info.get('proton_inbox_url') or '-'}")
            log(f"  username      : {gh_username}")
            log("  password      : (hidden)")
            log(f"  name          : {display_name}")
            log(f"  bio           : {bio}")
            log(f"  profile       : {profile_url}")
            log(f"  repository    : {repo_url}")
            log(f"  program file  : {blob_url}")
            log(f"  codespace     : {codespace_name}")
            log(
                f"  token         : {token_note} (scope=codespace, No expiration, "
                f"saved in {TOKEN_FILE.name}, value hidden)"
            )
            log("=" * 64)
            log("Cycle complete. Opera browser data clear kore fresh kora hocche (Gmail login rakha hobe)...")
            success = True
        except Exception as setup_err:
            setup_err_text = f"{type(setup_err).__name__}: {setup_err}"
            LAST_CYCLE_ERROR = setup_err_text
            log(
                f"[error] GitHub account ({proton_email} / {gh_username}) toiri hoyeche, "
                f"kintu baki setup sompurno hoyni: {setup_err_text}"
            )
            log(
                "[skip] GitHub account-e somoshya dhore niye baki sob step skip korchi; "
                "ekhon browser data clear program-e jump korchi..."
            )
            cycle_aborted = True
            success = False
            try:
                with sync_playwright() as p3:
                    br3 = p3.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=30000)
                    ctx3 = br3.contexts[0] if br3.contexts else None
                    if ctx3:
                        gh_page3 = next(
                            (pg for pg in ctx3.pages if "github.com" in (pg.url or "")), None
                        )
                        if gh_page3 is not None:
                            dump_debug(gh_page3, "error_after_signup_github")
            except Exception:
                pass
            try:
                save_state(
                    proton_email,
                    username=gh_username,
                    password=PASSWORD,
                    account_created=True,
                    signup_done=True,
                    account_partial=True,
                    account_ready=False,
                    last_error=setup_err_text,
                    last_failed_at=time.strftime("%Y-%m-%d %H:%M:%S"),
                )
            except Exception:
                pass
            log(
                "[skip] Remaining steps skipped -> Opera data clear-er dike jacchi "
                "(browser fresh hobe, tarpor loop rule onujayi cholbe)..."
            )
        return _cycle_end_cleanup(
            opera_exe, profile_dir, success, cycle_aborted, launch_fresh_after
        )
    except Exception as e:
        LAST_CYCLE_ERROR = f"{type(e).__name__}: {e}"
        log(f"[error] Proton signup failed: {type(e).__name__}: {e}")
        body = ""
        try:
            if proton_cdp is not None:
                os.makedirs(str(DEBUG_DIR), exist_ok=True)
                stamp = time.strftime("%Y%m%d_%H%M%S")
                shot = DEBUG_DIR / f"error_proton_raw_{stamp}.png"
                txtp = DEBUG_DIR / f"error_proton_raw_{stamp}.txt"
                try:
                    proton_cdp.screenshot(str(shot))
                    log(f"[debug] saved {shot}")
                except Exception:
                    pass
                try:
                    body = proton_cdp.eval("document.body.innerText") or ""
                    txtp.write_text(body[:5000], encoding="utf-8")
                    log(f"[debug] saved {txtp}")
                except Exception:
                    pass
        except Exception:
            pass
        if detect_proton_block(body):
            log(
                "[proton] Proton IP block dhora porlo (potentially abusive traffic / "
                "blocked further signups)."
            )
            log(
                "[proton] Ei cycle-er baki sob step skip; GitHub-abort-er moto browser data "
                f"clear (Gmail login kept) kore {PROTON_BLOCK_REST_MINUTES} minute rest niye "
                "abar chesta korbo..."
            )
            try:
                if proton_cdp is not None:
                    proton_cdp.close()
            except Exception:
                pass
            proton_cdp = None
            try:
                clear_opera_profile_data(profile_dir)
            except Exception as ce:
                log(f"[cleanup] Proton block-er por cleanup warning: {ce}")
            return 4
        log("Opera window khola rakha hoyeche; debug folder-er screenshot/text check korun.")
        return 1

    # ------------------------------------------------------------------
    # Playwright-based flow (Proton full flow complete hole ekhane connect hobe)
    # ------------------------------------------------------------------
    proton_page = tm_page = gh_page = None
    account_email = None
    account_pw = PASSWORD
    alias_info = None
    success = False
    cycle_aborted = False

    try:
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(
                f"http://127.0.0.1:{port}", timeout=60000
            )
            context = browser.contexts[0] if browser.contexts else browser.new_context()
            # Real Opera nijei (remote debugging chara) navigator.webdriver false
            # rakhe; custom init script diye override korle seta detectable hote
            # pare — tai ekhon kono webdriver override inject kori na.

            t0 = time.time()
            while not context.pages and time.time() - t0 < 15:
                time.sleep(0.5)

            log("")
            log("#" * 64)
            log("# NEW ACCOUNT: Proton Mail signup (Free plan -> username -> password)")
            log("#" * 64)

            try:
                # 3 fresh tabs: account.proton.me/mail/signup, temp-mail.org/en/, github.com/signup
                proton_page, tm_page, gh_page = prepare_fresh_tabs(context)

                # 1) Proton Mail signup first step (Free plan + unique username + password/confirm)
                log("[stage] Proton Mail signup (Free plan) shuru korchi...")
                proton_info = start_proton_signup(proton_page)
                log(
                    f"[proton] Proton signup first step complete -> "
                    f"username={proton_info['username']} | email={proton_info['email']}"
                )
                try:
                    save_state(
                        proton_info["email"],
                        password=proton_info["password"],
                        proton_username=proton_info["username"],
                        proton_email=proton_info["email"],
                        proton_step1_done=True,
                    )
                except Exception as e:
                    log(f"[proton] state save warning: {e}")

                # Ekhanei stop: Proton signup-er baki step gulo ekhono add kora hoyni.
                log(
                    "[stage] Proton first step done. Porer step gulo ekhono add kora hoyni; "
                    "ei cycle ekhanei thamche (Opera khola rakha holo)."
                )
                return 3

                # --- Purono mail.thc.org forwarding alias flow (ekhon unreachable) ---
                # 1) Create forwarding alias handle@revil.org -> temp-mail address
                log("[stage] mail.thc.org + temp-mail diye forwarding alias toiri korchi...")
                alias_info = create_forwarding_alias(proton_page, tm_page)
                account_email = alias_info["email"]
                account_pw = PASSWORD
                log(
                    f"[alias] signup email ready: {account_email} "
                    f"(destination temp-mail: {alias_info['temp_email']})"
                )
                save_state(
                    account_email,
                    password=account_pw,
                    uses_temp_alias=True,
                    alias_email=account_email,
                    alias_handle=alias_info["handle"],
                    alias_domain=alias_info["domain"],
                    temp_email=alias_info["temp_email"],
                    alias_created=True,
                )

                # 2) GitHub signup with handle@revil.org, launch code from temp-mail
                log(f"[stage] {account_email}: GitHub account signup shuru...")
                ensure_github_logged_out(gh_page)
                username, _code = run_signup(gh_page, tm_page, account_email, account_pw)
                save_state(
                    account_email,
                    username=username,
                    password=account_pw,
                    account_created=True,
                    uses_temp_alias=True,
                )

                # 3) Login -> browse -> random order e profile / repo+file -> codespace -> token
                # GitHub account toiri hoye gele pore kono step somoshya korle baki sob
                # skip kore browser data clear-er dike jabo (cycle abort, cleanup hobe).
                cyc_aborted = False
                gh_page.bring_to_front()
                log(
                    f"[stage] {account_email}: login -> browse -> (random order: profile / "
                    "repo+file) -> codespace -> token shuru..."
                )
                try:
                    (
                        repo_url,
                        blob_url,
                        display_name,
                        bio,
                        codespace_name,
                        token_note,
                    ) = run_account_setup(
                        gh_page, context, username, account_email, account_pw
                    )
                except Exception as setup_err:
                    setup_err_text = f"{type(setup_err).__name__}: {setup_err}"
                    log(
                        f"[error] GitHub account ({account_email} / {username}) toiri hoyeche, "
                        f"kintu baki setup sompurno hoyni: {setup_err_text}"
                    )
                    log(
                        "[skip] GitHub account-e somoshya dhore niye baki sob step skip korchi; "
                        "ekhon browser data clear program-e jump korchi..."
                    )
                    cyc_aborted = True
                    cycle_aborted = True
                    success = False
                    for label, pg in (
                        ("proton", proton_page),
                        ("tempmail", tm_page),
                        ("github", gh_page),
                    ):
                        if pg is not None:
                            try:
                                dump_debug(pg, f"error_after_signup_{label}")
                            except Exception:
                                pass
                    try:
                        save_state(
                            account_email,
                            username=username,
                            password=account_pw,
                            account_created=True,
                            account_partial=True,
                            account_ready=False,
                            last_error=setup_err_text,
                            last_failed_at=time.strftime("%Y-%m-%d %H:%M:%S"),
                        )
                    except Exception:
                        pass
                    log(
                        "[skip] Remaining steps skipped -> Opera data clear-er dike jacchi "
                        "(browser fresh hobe, tarpor loop rule onujayi cholbe)..."
                    )
                if not cyc_aborted:
                    save_state(
                        account_email,
                        username=username,
                        password=account_pw,
                        account_ready=True,
                        uses_temp_alias=True,
                        last_error="",
                        last_done_at=time.strftime("%Y-%m-%d %H:%M:%S"),
                    )
                    profile_url = f"https://github.com/{username}"
                    log("")
                    log("=" * 64)
                    log("ALL DONE")
                    log(f"  account email : {account_email}")
                    log(f"  temp-mail     : {alias_info['temp_email']}")
                    log(f"  username      : {username}")
                    log(f"  password      : {account_pw}")
                    log(f"  name          : {display_name}")
                    log(f"  bio           : {bio}")
                    log(f"  profile       : {profile_url}")
                    log(f"  repository    : {repo_url}")
                    log(f"  program file  : {blob_url}")
                    log(f"  codespace     : {codespace_name}")
                    log(
                        f"  token         : {token_note} (scope=codespace, No expiration, "
                        f"saved in {TOKEN_FILE.name}, value hidden)"
                    )
                    log("=" * 64)
                    log("Cycle complete. Opera browser data clear kore fresh kora hocche (Gmail login rakha hobe)...")
                    success = True

            except Exception as e:
                log(f"[error] Account creation failed: {type(e).__name__}: {e}")
                for label, pg in (
                    ("proton", proton_page),
                    ("tempmail", tm_page),
                    ("github", gh_page),
                ):
                    if pg is not None:
                        dump_debug(pg, f"error_{label}")
                if account_email:
                    try:
                        save_state(
                            account_email,
                            last_error=f"{type(e).__name__}: {e}",
                            last_failed_at=time.strftime("%Y-%m-%d %H:%M:%S"),
                        )
                    except Exception:
                        pass
                log("Opera window khola rakha hoyeche; debug folder-er screenshot/text check korun.")
                return 1
    except Exception as e:
        log(f"[error] Playwright/CDP connection problem: {type(e).__name__}: {e}")
        return 1

    return _cycle_end_cleanup(
        opera_exe, profile_dir, success, cycle_aborted, launch_fresh_after
    )


def main():
    """Modular flow entry point (flow/cli.py -> detector/runner/network).

    - Open Opera-te choloman flow thakle state detect kore resume kore.
    - Na thakle normal fresh cycle chaliye loop/rest rule mane.
    """
    try:
        from flow import cli as flow_cli
    except Exception as e:
        log(f"[error] flow module load fail: {type(e).__name__}: {e}")
        return 1
    return flow_cli.main(sys.modules[__name__])

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        log("Interrupted by user.")
        raise SystemExit(130)
