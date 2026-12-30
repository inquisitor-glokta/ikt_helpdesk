import os
import re
import time
import socket
import subprocess
import ipaddress
import secrets
import sqlite3
import logging
import smtplib
import threading
import configparser
from io import BytesIO
from collections import defaultdict, deque
from datetime import datetime, date, timedelta
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutTimeout
from functools import wraps
from email.message import EmailMessage
from urllib.parse import urlparse
from logging.handlers import RotatingFileHandler
from xml.sax.saxutils import escape as xml_escape

from flask import (g, Flask, render_template, request, redirect, url_for, flash,
                   session, abort, send_file, jsonify, send_from_directory)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from sqlalchemy.orm import selectinload, joinedload
from flask_login import (LoginManager, UserMixin, login_user, logout_user,
                         login_required, current_user)
from werkzeug.security import generate_password_hash, check_password_hash
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "ikt_helpdesk.db")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
BACKUP_DIR = os.path.join(BASE_DIR, "backups")
LOG_DIR = os.path.join(BASE_DIR, "logs")
for _d in (UPLOAD_DIR, BACKUP_DIR, LOG_DIR):
    os.makedirs(_d, exist_ok=True)

# ----------------------------------------------------------------- KONFIGURACIJA
cfg = configparser.ConfigParser()
cfg.read(os.path.join(BASE_DIR, "config.ini"), encoding="utf-8")


def cget(section, key, default=""):
    return cfg.get(section, key, fallback=str(default)).strip()


def cint(section, key, default):
    try:
        return int(cget(section, key, default))
    except ValueError:
        return int(default)


def cbool(section, key, default):
    return cget(section, key, default).lower() in ("1", "true", "yes", "da", "on")


OLD_DEFAULT_CATEGORIES = ["Hardver", "Štampači i skeneri", "Mreža i Internet",
                          "Softver i aplikacije", "Nalozi i pristupi", "Ostalo"]
DEFAULT_CATEGORIES = [
    "Instalacija OS-a i priprema računara",
    "Instalacija aplikacija",
    "Problem sa lokalnim aplikacijama / OS-om",
    "Izrada aplikacija",
    "Administracija korisnika (otvaranje / gašenje naloga)",
    "Reset lozinke / otključavanje naloga",
    "Administracija pristupa i dozvola (folderi, AD, VPN)",
    "Upravljanje sertifikatima i tokenima (PKI / Smart kartice)",
    "Zamena opreme (računar, monitor, štampač, skener)",
    "Kvar i zamena hardvera",
    "Nadogradnja opreme (Upgrade)",
    "Podešavanje i servis štampača / skenera",
    "Službeni telefoni i mobilni uređaji (MDM)",
    "Audio/Video oprema i sale za sastanke",
    "Rešavanje mrežnih problema",
    "Umrežavanje i kabliranje",
    "Konfiguracija rutera i switcheva",
    "Problem na serveru / Active Directory-ju",
    "Backup i oporavak podataka (Restore)",
    "IP telefonija",
    "TETRA radio stanice",
    "Kriptovana komunikacija",
    "Instalacija i podešavanje video nadzora",
    "Skidanje (eksport) snimaka sa video nadzora",
    "Wazuh SIEM – praćenje i analiza incidenata",
    "Endpoint Security (Antivirus / EDR)",
    "Phishing napad / sumnjiv mejl",
    "Bezbednosni incident (Incident Response)",
    "Sajber bezbednost – ostali zahtevi",
    "Preventivno održavanje i redovne provere",
    "Inventarisanje i rashodovanje opreme",
    "Obuka korisnika",
    "Ostalo / Opšti IT zahtev",
]
STATUSES = ["Otvoren", "U radu", "Rešen"]
PRIORITIES = ["Nizak", "Normalan", "Visok", "Kritičan"]
PRIORITY_CLASS = {"Nizak": "secondary", "Normalan": "info", "Visok": "warning", "Kritičan": "danger"}
PRIORITY_RANK = {"Nizak": 1, "Normalan": 2, "Visok": 3, "Kritičan": 4}
ROLES = {"admin": "Sistem administrator", "tehnicar": "IKT tehničar"}
DEFAULT_DEPARTMENTS = ["Uprava", "Računovodstvo", "Kadrovska služba", "Pravna služba", "Arhiva"]

SLA_HOURS = {"Kritičan": cint("sla", "kritican", 4), "Visok": cint("sla", "visok", 8),
             "Normalan": cint("sla", "normalan", 24), "Nizak": cint("sla", "nizak", 72)}
LOGIN_MAX = cint("security", "login_max_attempts", 5)
LOGIN_WINDOW = cint("security", "login_window_seconds", 300)
TICKET_MAX = cint("security", "ticket_max", 5)
TICKET_WINDOW = cint("security", "ticket_window_seconds", 600)
MAX_FILE_BYTES = cint("uploads", "max_file_mb", 5) * 1024 * 1024
MAX_FILES = cint("uploads", "max_files_per_upload", 3)
ALLOWED_EXT = {"png", "jpg", "jpeg", "gif", "bmp", "pdf", "txt", "log", "doc", "docx",
               "xls", "xlsx", "csv", "zip"}
IMAGE_EXT = {"png", "jpg", "jpeg", "gif", "bmp"}
BACKUP_ENABLED = cbool("backup", "enabled", "true")
BACKUP_HOUR = cint("backup", "hour", 2)
BACKUP_KEEP = cint("backup", "keep", 14)
PER_PAGE = 20
MIN_PW = 8


def load_secret_key():
    path = os.path.join(BASE_DIR, "secret_key.txt")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(secrets.token_hex(32))
    with open(path, "r", encoding="utf-8") as f:
        return f.read().strip()


app = Flask(__name__)
app.config["SECRET_KEY"] = load_secret_key()
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + DB_PATH
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Prijavite se da biste pristupili ovoj stranici."
login_manager.login_message_category = "warning"

# ----------------------------------------------------------------- LOGOVANJE
log = logging.getLogger("helpdesk")


def setup_logging():
    handler = RotatingFileHandler(os.path.join(LOG_DIR, "helpdesk.log"),
                                  maxBytes=1_000_000, backupCount=5, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    for name in ("helpdesk", "waitress"):
        lg = logging.getLogger(name)
        lg.setLevel(logging.INFO)
        if not any(isinstance(h, RotatingFileHandler) for h in lg.handlers):
            lg.addHandler(handler)
    if not any(isinstance(h, RotatingFileHandler) for h in app.logger.handlers):
        app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)


setup_logging()


# ----------------------------------------------------------------- POMOĆNE FUNKCIJE
def fmt_dur_py(td):
    if td is None:
        return "—"
    total = int(td.total_seconds())
    d, rem = divmod(total, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    parts = []
    if d:
        parts.append(f"{d} d")
    if h or d:
        parts.append(f"{h} h")
    parts.append(f"{m} min")
    return " ".join(parts)


# ----------------------------------------------------------------- MODELI
class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False)
    full_name = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="tehnicar")
    password_hash = db.Column(db.String(256), nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=True)
    must_change_password = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, default=datetime.now)

    @property
    def is_active(self):
        return bool(self.active)

    @property
    def is_admin(self):
        return self.role == "admin"

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)


class Department(db.Model):
    __tablename__ = "departments"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=True)
    tickets = db.relationship("Ticket", backref="department", lazy=True)

    @property
    def path_names(self):
        return dept_path(self.id)

    @property
    def full_name(self):
        return " › ".join(dept_path(self.id))

    @property
    def parents_label(self):
        return " › ".join(dept_path(self.id)[:-1])


def dept_cache():
    if "dept_cache" not in g:
        g.dept_cache = {d.id: (d.name, d.parent_id) for d in Department.query.all()}
    return g.dept_cache


def dept_path(dept_id):
    cache = dept_cache()
    names, seen = [], set()
    while dept_id in cache and dept_id not in seen and len(names) < 20:
        seen.add(dept_id)
        name, parent = cache[dept_id]
        names.append(name)
        dept_id = parent
    return list(reversed(names))


def dept_tree():
    depts = Department.query.order_by(Department.id).all()
    children = defaultdict(list)
    for d in depts:
        children[d.parent_id].append(d)
    return depts, children


def flatten_tree(children, parent=None, depth=0):
    out = []
    for d in children.get(parent, []):
        out.append((d, depth))
        out.extend(flatten_tree(children, d.id, depth + 1))
    return out


def descendant_ids(children, root_id):
    out = []
    for d in children.get(root_id, []):
        out.append(d.id)
        out.extend(descendant_ids(children, d.id))
    return out


def dept_options(exclude_ids=()):
    _, children = dept_tree()
    return [(d.id, "\u00a0\u00a0\u00a0" * depth + ("└ " if depth else "") + d.name)
            for d, depth in flatten_tree(children) if d.id not in exclude_ids]


def dept_json():
    depts, children = dept_tree()
    return {"children": {str(pid if pid else 0): [{"id": d.id, "name": d.name} for d in lst]
                         for pid, lst in children.items()},
            "parent": {str(d.id): d.parent_id for d in depts}}


class Pager:
    def __init__(self, items, page, per_page):
        self.total = len(items)
        self.per_page = per_page
        self.pages = max(1, (self.total + per_page - 1) // per_page)
        self.page = min(max(page, 1), self.pages)
        start = (self.page - 1) * per_page
        self.items = items[start:start + per_page]
        self.first = start + 1 if self.total else 0
        self.last = start + len(self.items)

    @property
    def has_prev(self):
        return self.page > 1

    @property
    def has_next(self):
        return self.page < self.pages

    @property
    def prev_num(self):
        return self.page - 1

    @property
    def next_num(self):
        return self.page + 1

    def iter_pages(self, left_edge=1, right_edge=1, left_current=2, right_current=2):
        last = 0
        for num in range(1, self.pages + 1):
            if (num <= left_edge or self.page - left_current <= num <= self.page + right_current
                    or num > self.pages - right_edge):
                if last + 1 != num:
                    yield None
                yield num
                last = num


ORG_TREE = [
    ("Policijska uprava u Zaječaru", [
        ("Odeljenje kriminalističke policije", [
            "Grupa za suzbijanje ekološkog kriminala i zaštite životne sredine",
            "Odsek za operativnu forenziku",
            "Odsek za suzbijanje opšteg kriminala",
            "Odsek za suzbijanje privrednog kriminala"]),
        ("Odeljenje policije", ["Policijska ispostava Zaječar"]),
        ("Odeljenje saobraćajne policije", [
            "Odsek za saobraćajno tehničke poslove",
            "Saobraćajna policijska ispostava Zaječar"]),
        ("Odsek za analitiku", [
            "Grupa za kriminalističku analitiku",
            "Grupa za stratešku i statističku analitiku i kriminalističko operativne evidencije"]),
        ("Odsek za logistiku", ["Grupa za ljudske resurse", "Grupa za logistiku"]),
        "Odsek za strance i suzbijanje iregularnih migracija",
        "Odsek za upravne poslove",
        "PO Salaš"]),
    ("Odeljenje za vanredne situacije u Zaječaru", [
        "Odsek za civilnu zaštitu i upravljanje rizikom",
        "Odsek za preventivnu zaštitu od požara i eksplozija",
        ("Vatrogasno-spasilački bataljon Zaječar", [
            "Operativni centar",
            "Vatrogasno-spasilačka četa Zaječar",
            "Vatrogasno-spasilačko odeljenje Boljevac",
            "Vatrogasno-spasilačko odeljenje Knjaževac",
            "Vatrogasno-spasilačko odeljenje Sokobanja"])]),
    "SGP Vrška Čuka",
    ("PS Knjaževac", ["Grupa za upravne poslove", "Odsek za suzbijanje kriminala",
                      "Policijska ispostava Knjaževac", "PO Minićevo", "PO Kalna", "PO Babin Zub"]),
    ("PS Boljevac", ["Grupa za upravne poslove", "Grupa za suzbijanje kriminala",
                     "Policijska ispostava Boljevac"]),
    ("PS Sokobanja", ["Grupa za upravne poslove", "Grupa za suzbijanje kriminala",
                      "Policijska ispostava Sokobanja"]),
]


def seed_structure():
    created = 0

    def add(node, parent_id):
        nonlocal created
        name, kids = (node, []) if isinstance(node, str) else node
        d = Department.query.filter(db.func.lower(Department.name) == name.lower(),
                                    Department.parent_id == parent_id if parent_id else Department.parent_id.is_(None)).first()
        if not d:
            d = Department(name=name, parent_id=parent_id)
            db.session.add(d)
            db.session.flush()
            created += 1
        for k in kids:
            add(k, d.id)

    for n in ORG_TREE:
        add(n, None)
    db.session.commit()
    return created


class Category(db.Model):
    __tablename__ = "categories"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), unique=True, nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=True)


def active_category_names():
    return [c.name for c in Category.query.filter_by(active=True).order_by(Category.id).all()]


def all_category_names(tickets=()):
    names = [c.name for c in Category.query.order_by(Category.id).all()]
    for t in tickets:
        if t.category not in names:
            names.append(t.category)
    return names


class Ticket(db.Model):
    __tablename__ = "tickets"
    id = db.Column(db.Integer, primary_key=True)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=False)
    office = db.Column(db.String(32), nullable=False)
    phone = db.Column(db.String(32), nullable=False)
    category = db.Column(db.String(64), nullable=False)
    priority = db.Column(db.String(20), nullable=False, default="Normalan")
    description = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Otvoren")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)
    closed_at = db.Column(db.DateTime, nullable=True)
    ip_address = db.Column(db.String(64))
    hostname = db.Column(db.String(255))
    resolved_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    assigned_to_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    resolver = db.relationship("User", foreign_keys=[resolved_by_id])
    assignee = db.relationship("User", foreign_keys=[assigned_to_id])
    logs = db.relationship("WorkLog", backref="ticket", lazy=True,
                           order_by="WorkLog.created_at", cascade="all, delete-orphan")
    attachments = db.relationship("Attachment", backref="ticket", lazy=True,
                                  order_by="Attachment.uploaded_at", cascade="all, delete-orphan")

    @property
    def sla_hours(self):
        return SLA_HOURS.get(self.priority, 24)

    @property
    def sla_deadline(self):
        return self.created_at + timedelta(hours=self.sla_hours)

    @property
    def sla_breached(self):
        end = self.closed_at if (self.status == "Rešen" and self.closed_at) else datetime.now()
        return end > self.sla_deadline

    @property
    def sla_state(self):
        if self.status == "Rešen":
            return "breach" if self.sla_breached else "ok"
        remaining = self.sla_deadline - datetime.now()
        if remaining.total_seconds() < 0:
            return "breach"
        if remaining.total_seconds() < self.sla_hours * 3600 * 0.25:
            return "warn"
        return "ok"

    @property
    def sla_label(self):
        if self.status == "Rešen":
            return "SLA probijen" if self.sla_breached else "SLA ispoštovan"
        remaining = self.sla_deadline - datetime.now()
        if remaining.total_seconds() >= 0:
            return "Ističe za " + fmt_dur_py(remaining)
        return "Probijen za " + fmt_dur_py(-remaining)


class WorkLog(db.Model):
    __tablename__ = "work_logs"
    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey("tickets.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    tech_name = db.Column(db.String(128), nullable=False)
    note = db.Column(db.Text, nullable=False)
    internal = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)


class Attachment(db.Model):
    __tablename__ = "attachments"
    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey("tickets.id"), nullable=False)
    original_name = db.Column(db.String(200), nullable=False)
    stored_name = db.Column(db.String(100), nullable=False)
    size = db.Column(db.Integer, nullable=False, default=0)
    uploaded_by = db.Column(db.String(128))
    uploaded_at = db.Column(db.DateTime, nullable=False, default=datetime.now)

    @property
    def ext(self):
        return os.path.splitext(self.stored_name)[1].lower().lstrip(".")

    @property
    def is_image(self):
        return self.ext in IMAGE_EXT


@login_manager.user_loader
def load_user(user_id):
    u = db.session.get(User, int(user_id))
    return u if u and u.active else None


# ----------------------------------------------------------------- OGRANIČENJA (rate limit)
_rl_lock = threading.Lock()
_login_fails = defaultdict(list)
_ticket_hits = defaultdict(deque)


def login_locked_seconds(key):
    with _rl_lock:
        now = time.time()
        fails = [t for t in _login_fails[key] if now - t < LOGIN_WINDOW]
        _login_fails[key] = fails
        if len(fails) >= LOGIN_MAX:
            return int(LOGIN_WINDOW - (now - fails[-LOGIN_MAX])) + 1
    return 0


def login_register_fail(key):
    with _rl_lock:
        _login_fails[key].append(time.time())


def login_clear(key):
    with _rl_lock:
        _login_fails.pop(key, None)


def ticket_spam_blocked(ip):
    with _rl_lock:
        now = time.time()
        dq = _ticket_hits[ip]
        while dq and now - dq[0] > TICKET_WINDOW:
            dq.popleft()
        return len(dq) >= TICKET_MAX


def ticket_register_hit(ip):
    with _rl_lock:
        _ticket_hits[ip].append(time.time())


# ----------------------------------------------------------------- ĆIRILICA / LATINICA
_DIGRAPHS = {"Lj": "Љ", "LJ": "Љ", "lj": "љ", "Nj": "Њ", "NJ": "Њ", "nj": "њ",
             "Dž": "Џ", "DŽ": "Џ", "dž": "џ"}
_DIGRAPH_RE = re.compile("|".join(_DIGRAPHS.keys()))
_SINGLE = str.maketrans({
    "a": "а", "b": "б", "c": "ц", "č": "ч", "ć": "ћ", "d": "д", "đ": "ђ", "e": "е", "f": "ф",
    "g": "г", "h": "х", "i": "и", "j": "ј", "k": "к", "l": "л", "m": "м", "n": "н", "o": "о",
    "p": "п", "r": "р", "s": "с", "š": "ш", "t": "т", "u": "у", "v": "в", "z": "з", "ž": "ж",
    "A": "А", "B": "Б", "C": "Ц", "Č": "Ч", "Ć": "Ћ", "D": "Д", "Đ": "Ђ", "E": "Е", "F": "Ф",
    "G": "Г", "H": "Х", "I": "И", "J": "Ј", "K": "К", "L": "Л", "M": "М", "N": "Н", "O": "О",
    "P": "П", "R": "Р", "S": "С", "Š": "Ш", "T": "Т", "U": "У", "V": "В", "Z": "З", "Ž": "Ж",
})
_TAG_RE = re.compile(r"(<!--.*?-->|<script\b.*?</script>|<style\b.*?</style>|<[^>]+>)", re.S | re.I)
_ENT_RE = re.compile(r"(&#?\w+;)")
_ATTR_RE = re.compile(r'(\b(?:placeholder|title|alt|aria-label)=")([^"]*)(")')


def _cyr_plain(s):
    s = _DIGRAPH_RE.sub(lambda m: _DIGRAPHS[m.group(0)], s)
    return s.translate(_SINGLE)


def _cyr_text(s):
    parts = _ENT_RE.split(s)
    return "".join(p if i % 2 else _cyr_plain(p) for i, p in enumerate(parts))


def to_cyrillic_html(html):
    out = []
    for i, p in enumerate(_TAG_RE.split(html)):
        if i % 2 == 0:
            out.append(_cyr_text(p))
        elif p.startswith("<") and not p.startswith("<!--") and not p[:7].lower().startswith(("<script", "<style")):
            out.append(_ATTR_RE.sub(lambda m: m.group(1) + _cyr_text(m.group(2)) + m.group(3), p))
        else:
            out.append(p)
    return "".join(out)


# ----------------------------------------------------------------- HOOKS
def admin_required(f):
    @wraps(f)
    @login_required
    def wrapper(*a, **kw):
        if not current_user.is_admin:
            abort(403)
        return f(*a, **kw)
    return wrapper


@app.before_request
def guards():
    if request.method == "POST":
        token = session.get("_csrf")
        if not token or token != request.form.get("csrf_token"):
            abort(400, description="Neispravan bezbednosni token. Osvežite stranicu i pokušajte ponovo.")
    if (current_user.is_authenticated and current_user.must_change_password
            and request.endpoint not in ("change_password", "logout", "static", "set_script")):
        return redirect(url_for("change_password"))


@app.after_request
def after(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "SAMEORIGIN"
    resp.headers["Referrer-Policy"] = "same-origin"
    if (request.cookies.get("script") == "cyr" and resp.mimetype == "text/html"
            and not resp.direct_passthrough):
        resp.set_data(to_cyrillic_html(resp.get_data(as_text=True)))
    return resp


@app.context_processor
def inject_globals():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return dict(csrf_token=session["_csrf"], CATEGORIES=active_category_names(), STATUSES=STATUSES,
                PRIORITIES=PRIORITIES, PRIORITY_CLASS=PRIORITY_CLASS, ROLES=ROLES,
                script_mode=request.cookies.get("script", "lat"))


@app.template_filter("dt")
def fmt_dt(v):
    return v.strftime("%d.%m.%Y %H:%M") if v else "—"


@app.template_filter("dur")
def fmt_dur(td):
    return fmt_dur_py(td)


@app.template_filter("status_class")
def status_class(s):
    return {"Otvoren": "danger", "U radu": "warning", "Rešen": "success"}.get(s, "secondary")


@app.template_filter("sla_class")
def sla_class(s):
    return {"ok": "success", "warn": "warning", "breach": "danger"}.get(s, "secondary")


@app.template_filter("filesize")
def filesize(n):
    n = n or 0
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / 1024 / 1024:.1f} MB"


def client_ip():
    xff = request.headers.get("X-Forwarded-For", "")
    if xff:
        return xff.split(",")[0].strip()
    return request.remote_addr or ""


BAD_HOSTS = {"localhost", "host.docker.internal", "gateway.docker.internal", "kubernetes.docker.internal"}


def bad_host(name):
    n = (name or "").strip().lower()
    return (not n) or n in BAD_HOSTS or n.endswith(".docker.internal") or n.endswith(".internal")


def short_host(name):
    return name.strip().rstrip(".").split(".")[0].upper()


def _run_cmd(cmd, timeout=3):
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=timeout,
                             creationflags=0x08000000 if os.name == "nt" else 0)
        return out.stdout.decode("utf-8", errors="ignore")
    except Exception:
        return ""


def _by_dns(ip):
    out = _run_cmd(["nslookup", ip])
    m = (re.search(r"^\s*(?:Name|Ime)\s*:\s*(\S+)", out, re.M | re.I)
         or re.search(r"name\s*=\s*(\S+)", out, re.I))
    return m.group(1) if m else None


def _by_netbios(ip):
    if os.name != "nt":
        return None
    out = _run_cmd(["nbtstat", "-A", ip])
    m = re.search(r"^\s*(\S+)\s+<00>", out, re.M)
    return m.group(1) if m else None


def _by_socket(ip):
    try:
        return socket.gethostbyaddr(ip)[0]
    except Exception:
        return None


def _local_ips():
    ips = {"127.0.0.1", "::1"}
    try:
        ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            ips.add(info[4][0])
    except Exception:
        pass
    return ips


def resolve_hostname(ip):
    if not ip:
        return None
    ip = ip.strip()
    if ip.lower().startswith("::ffff:"):
        ip = ip[7:]
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return None
    if addr.is_loopback or ip in _local_ips():
        return short_host(socket.gethostname())
    ex = ThreadPoolExecutor(max_workers=3)
    try:
        futs = [ex.submit(f, ip) for f in (_by_dns, _by_netbios, _by_socket)]
        deadline = time.time() + 4
        for f in futs:
            try:
                r = f.result(timeout=max(0.1, deadline - time.time()))
            except Exception:
                continue
            if r and not bad_host(r) and r.strip() != ip:
                return short_host(r)
        return None
    finally:
        ex.shutdown(wait=False)


def safe_next(target):
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return None


def safe_cell(v):
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        return "'" + v
    return v


# ----------------------------------------------------------------- EMAIL
def send_mail_async(subject, body):
    if not cbool("email", "enabled", "false"):
        return
    to_addrs = [a.strip() for a in cget("email", "to_addrs").split(",") if a.strip()]
    if not to_addrs:
        return

    def _send():
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = cget("email", "from_addr", "helpdesk@localhost")
            msg["To"] = ", ".join(to_addrs)
            msg.set_content(body)
            with smtplib.SMTP(cget("email", "host", "localhost"), cint("email", "port", 25), timeout=10) as s:
                if cbool("email", "use_tls", "false"):
                    s.starttls()
                if cget("email", "username"):
                    s.login(cget("email", "username"), cget("email", "password"))
                s.send_message(msg)
            log.info("Email poslat: %s", subject)
        except Exception as e:
            log.error("Slanje emaila nije uspelo: %s", e)

    threading.Thread(target=_send, daemon=True).start()


# ----------------------------------------------------------------- PRILOZI
def clean_filename(name):
    name = os.path.basename(name or "")
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).strip()
    return name[:150] or "fajl"


def save_attachments(ticket, files, uploader):
    saved = 0
    files = [f for f in files if f and f.filename][:MAX_FILES]
    for f in files:
        ext = os.path.splitext(f.filename)[1].lower().lstrip(".")
        if ext not in ALLOWED_EXT:
            flash(f"Fajl „{clean_filename(f.filename)}“ nije dozvoljenog tipa.", "warning")
            continue
        stored = secrets.token_hex(16) + "." + ext
        path = os.path.join(UPLOAD_DIR, stored)
        f.save(path)
        size = os.path.getsize(path)
        if size > MAX_FILE_BYTES:
            os.remove(path)
            flash(f"Fajl „{clean_filename(f.filename)}“ je veći od {MAX_FILE_BYTES // 1024 // 1024} MB.", "warning")
            continue
        db.session.add(Attachment(ticket_id=ticket.id, original_name=clean_filename(f.filename),
                                  stored_name=stored, size=size, uploaded_by=uploader))
        saved += 1
    return saved


@app.route("/attachments/<int:att_id>")
@login_required
def attachment(att_id):
    a = db.session.get(Attachment, att_id)
    if not a:
        abort(404)
    return send_from_directory(UPLOAD_DIR, a.stored_name, as_attachment=not a.is_image,
                               download_name=a.original_name)


# ----------------------------------------------------------------- JAVNE RUTE
@app.route("/")
def index():
    counts = {s: Ticket.query.filter_by(status=s).count() for s in STATUSES}
    counts["Ukupno"] = Ticket.query.count()
    counts["Kritični"] = Ticket.query.filter(Ticket.priority == "Kritičan", Ticket.status != "Rešen").count()
    if not current_user.is_authenticated:
        counts = None
    return render_template("index.html", counts=counts)


@app.route("/set-script/<s>")
def set_script(s):
    target = "/"
    ref = request.referrer
    if ref:
        u = urlparse(ref)
        target = safe_next(u.path + ("?" + u.query if u.query else "")) or "/"
    resp = redirect(target)
    resp.set_cookie("script", "cyr" if s == "cyr" else "lat", max_age=365 * 86400, samesite="Lax")
    return resp


@app.route("/tickets/new", methods=["GET", "POST"])
def new_ticket():
    if request.method == "POST":
        if request.form.get("website"):
            return redirect(url_for("index"))
        dept_id = request.form.get("department_id", type=int)
        office = request.form.get("office", "").strip()
        phone = request.form.get("phone", "").strip()
        category = request.form.get("category", "")
        priority = request.form.get("priority", "Normalan")
        description = request.form.get("description", "").strip()
        dept = db.session.get(Department, dept_id) if dept_id else None
        if not current_user.is_authenticated and ticket_spam_blocked(request.remote_addr):
            flash("Prijavili ste previše tiketa u kratkom roku. Pokušajte ponovo za nekoliko minuta.", "danger")
            return render_template("new_ticket.html", dept_data=dept_json(), form=request.form)
        if (not dept or not office or not phone or category not in active_category_names()
                or priority not in PRIORITIES or not description):
            flash("Popunite sva obavezna polja ispravno.", "danger")
            return render_template("new_ticket.html", dept_data=dept_json(), form=request.form)
        ip = client_ip()
        t = Ticket(department_id=dept.id, office=office[:32], phone=phone[:32], category=category,
                   priority=priority, description=description, ip_address=ip[:64],
                   hostname=resolve_hostname(ip) or "")
        db.session.add(t)
        db.session.flush()
        save_attachments(t, request.files.getlist("files"), "Prijavilac")
        db.session.commit()
        ticket_register_hit(request.remote_addr)
        log.info("Novi tiket #%s (%s, %s) sa %s", t.id, dept.full_name, priority, ip)
        prefix = "[KRITIČNO] " if priority == "Kritičan" else ""
        send_mail_async(f"{prefix}Novi tiket #{t.id} – {dept.full_name}",
                        f"Tiket #{t.id}\nJedinica: {dept.full_name}\nKancelarija: {t.office}\nTelefon: {t.phone}\n"
                        f"Kategorija: {t.category}\nPrioritet: {t.priority}\nIP/host: {t.ip_address} / {t.hostname or '-'}\n\n"
                        f"{t.description}\n\n{request.host_url}tickets/{t.id}")
        if current_user.is_authenticated:
            flash(f"Tiket #{t.id} je uspešno prijavljen.", "success")
            return redirect(url_for("ticket_detail", ticket_id=t.id))
        session["submitted_id"] = t.id
        return redirect(url_for("ticket_submitted"))
    return render_template("new_ticket.html", dept_data=dept_json(), form={})


_lookup_hits = defaultdict(deque)


def lookup_blocked(ip):
    with _rl_lock:
        now = time.time()
        dq = _lookup_hits[ip]
        while dq and now - dq[0] > 300:
            dq.popleft()
        if len(dq) >= 30:
            return True
        dq.append(now)
        return False


def public_view(t):
    if t.status == "Rešen":
        text_ = "Problem je rešen."
        if t.closed_at:
            text_ += " Zatvoren: " + t.closed_at.strftime("%d.%m.%Y %H:%M") + "."
    elif t.status == "U radu":
        text_ = "Tiket je preuzet i IKT odsek radi na njemu."
    else:
        text_ = "Tiket je primljen i čeka da ga neko preuzme."
    return {"id": t.id, "status": t.status, "text": text_, "category": t.category,
            "assignee": t.assignee.full_name if t.assignee else None,
            "created_at": t.created_at, "closed_at": t.closed_at}


@app.route("/status")
def ticket_status():
    q = request.args.get("id", "").strip().lstrip("#")
    result, error = None, None
    if q:
        if lookup_blocked(request.remote_addr):
            error = "Previše provera u kratkom roku. Pokušajte ponovo za nekoliko minuta."
        elif q.isdigit() and len(q) < 10:
            t = db.session.get(Ticket, int(q))
            if t:
                result = public_view(t)
            else:
                error = "Tiket sa tim brojem nije pronađen."
        else:
            error = "Unesite broj tiketa (npr. 125)."
    return render_template("status.html", q=q, result=result, error=error)


@app.route("/tickets/prijavljeno")
def ticket_submitted():
    tid = session.get("submitted_id")
    if not tid:
        return redirect(url_for("index"))
    return render_template("ticket_submitted.html", ticket_id=tid)


@app.route("/tickets")
@login_required
def tickets():
    status = request.args.get("status", "")
    prio = request.args.get("priority", "")
    dept_id = request.args.get("department_id", type=int)
    q = request.args.get("q", "").strip()
    sort = request.args.get("sort", "new")
    mine = request.args.get("mine") == "1" and current_user.is_authenticated
    unassigned = request.args.get("unassigned") == "1" and current_user.is_authenticated
    page = request.args.get("page", 1, type=int)

    query = Ticket.query
    if status in STATUSES:
        query = query.filter_by(status=status)
    if prio in PRIORITIES:
        query = query.filter_by(priority=prio)
    if dept_id:
        _, _ch = dept_tree()
        query = query.filter(Ticket.department_id.in_([dept_id] + descendant_ids(_ch, dept_id)))
    if mine:
        query = query.filter(Ticket.assigned_to_id == current_user.id)
    if unassigned:
        query = query.filter(Ticket.assigned_to_id.is_(None), Ticket.status != "Rešen")
    if q:
        like = f"%{q}%"
        conds = [Ticket.description.like(like), Ticket.office.like(like), Ticket.phone.like(like)]
        if q.isdigit():
            conds.append(Ticket.id == int(q))
        query = query.filter(db.or_(*conds))
    if sort == "priority":
        rank = db.case(*[(Ticket.priority == k, v) for k, v in PRIORITY_RANK.items()], else_=0)
        query = query.order_by(db.case((Ticket.status == "Rešen", 1), else_=0), rank.desc(), Ticket.created_at)
    else:
        query = query.order_by(Ticket.created_at.desc())
    per_page = request.args.get("per_page", PER_PAGE, type=int)
    if per_page not in (10, 20, 50, 100):
        per_page = PER_PAGE
    query = query.options(joinedload(Ticket.department), joinedload(Ticket.assignee),
                          selectinload(Ticket.attachments))
    pagination = query.paginate(page=max(page, 1), per_page=per_page, error_out=False)
    qargs = {k: v for k, v in request.args.items() if k != "page" and v}
    return render_template("tickets.html", pagination=pagination, dept_opts=dept_options(), qargs=qargs,
                           f_status=status, f_dept=dept_id, f_q=q, f_prio=prio, f_sort=sort,
                           f_mine=mine, f_unassigned=unassigned, f_per=per_page)


def add_log(t, text_, internal=False):
    db.session.add(WorkLog(ticket_id=t.id, user_id=current_user.id, tech_name=current_user.full_name,
                           note=text_, internal=internal, created_at=datetime.now()))


@app.route("/tickets/<int:ticket_id>", methods=["GET", "POST"])
@login_required
def ticket_detail(ticket_id):
    t = db.session.get(Ticket, ticket_id)
    if not t:
        abort(404)
    techs = User.query.filter_by(active=True).order_by(User.full_name).all()
    if request.method == "POST":
        if not current_user.is_authenticated:
            abort(403)
        new_status = request.form.get("status", t.status)
        new_prio = request.form.get("priority", t.priority)
        new_cat = request.form.get("category", t.category)
        note = request.form.get("note", "").strip()
        internal = request.form.get("internal") == "1"
        assignee_id = request.form.get("assigned_to", type=int) or 0
        if new_status not in STATUSES or new_prio not in PRIORITIES or new_cat not in (active_category_names() + [t.category]):
            abort(400)
        changes = []
        if new_status != t.status:
            changes.append(f"Status: {t.status} → {new_status}")
        if new_prio != t.priority:
            changes.append(f"Prioritet: {t.priority} → {new_prio}")
            t.priority = new_prio
        if new_cat != t.category:
            changes.append(f"Kategorija: {t.category} → {new_cat}")
            t.category = new_cat
        if assignee_id != (t.assigned_to_id or 0):
            target = db.session.get(User, assignee_id) if assignee_id else None
            if assignee_id and (not target or not target.active):
                abort(400)
            changes.append(f"Dodeljen: {target.full_name if target else 'niko'}")
            t.assigned_to_id = target.id if target else None
        elif new_status == "U radu" and t.status != "U radu" and not t.assigned_to_id:
            t.assigned_to_id = current_user.id
            changes.append(f"Dodeljen: {current_user.full_name}")
        if new_status != t.status:
            t.status = new_status
            if new_status == "Rešen":
                t.closed_at = datetime.now()
                t.resolved_by_id = current_user.id
            else:
                t.closed_at = None
                t.resolved_by_id = None
        files = [f for f in request.files.getlist("files") if f and f.filename]
        if not changes and not note and not files:
            flash("Unesite opis rada, priložite fajl ili promenite podatke tiketa.", "warning")
            return redirect(url_for("ticket_detail", ticket_id=t.id))
        if changes:
            entry = "[" + "; ".join(changes) + "]"
            if note and not internal:
                entry += " " + note
            add_log(t, entry, False)
        if note and (internal or not changes):
            add_log(t, note, internal)
        if files:
            n = save_attachments(t, files, current_user.full_name)
            if n:
                add_log(t, f"Priloženo fajlova: {n}", False)
        db.session.commit()
        log.info("Tiket #%s izmenio %s: %s", t.id, current_user.username, "; ".join(changes) or "napomena/prilog")
        flash("Izmene su sačuvane.", "success")
        return redirect(url_for("ticket_detail", ticket_id=t.id))
    if (current_user.is_authenticated and t.ip_address
            and (t.hostname is None or (t.hostname and bad_host(t.hostname)))):
        t.hostname = resolve_hostname(t.ip_address) or ""
        db.session.commit()
    logs = [l for l in t.logs if current_user.is_authenticated or not l.internal]
    return render_template("ticket_detail.html", t=t, logs=logs, techs=techs)


@app.route("/tickets/<int:ticket_id>/take", methods=["POST"])
@login_required
def take_ticket(ticket_id):
    t = db.session.get(Ticket, ticket_id)
    if not t:
        abort(404)
    parts = [f"Dodeljen: {current_user.full_name}"]
    t.assigned_to_id = current_user.id
    if t.status == "Otvoren":
        parts.append("Status: Otvoren → U radu")
        t.status = "U radu"
    add_log(t, "[" + "; ".join(parts) + "] Tiket preuzet.", False)
    db.session.commit()
    log.info("Tiket #%s preuzeo %s", t.id, current_user.username)
    flash("Tiket je preuzet.", "success")
    return redirect(url_for("ticket_detail", ticket_id=t.id))


@app.route("/api/tickets/latest")
@login_required
def api_latest():
    mx = db.session.query(db.func.max(Ticket.id)).scalar() or 0
    resp = jsonify(max_id=mx, open=Ticket.query.filter_by(status="Otvoren").count(),
                   unassigned=Ticket.query.filter(Ticket.assigned_to_id.is_(None), Ticket.status != "Rešen").count())
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ----------------------------------------------------------------- PDF RADNI NALOG
_pdf_fonts = {}


def pdf_fonts():
    if _pdf_fonts:
        return _pdf_fonts["regular"], _pdf_fonts["bold"]
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    pairs = [
        (os.path.join(BASE_DIR, "static", "fonts", "DejaVuSans.ttf"), os.path.join(BASE_DIR, "static", "fonts", "DejaVuSans-Bold.ttf")),
        (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
        (r"C:\Windows\Fonts\calibri.ttf", r"C:\Windows\Fonts\calibrib.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for reg, bold in pairs:
        if os.path.exists(reg):
            pdfmetrics.registerFont(TTFont("AppFont", reg))
            pdfmetrics.registerFont(TTFont("AppFontBold", bold if os.path.exists(bold) else reg))
            _pdf_fonts.update(regular="AppFont", bold="AppFontBold")
            return "AppFont", "AppFontBold"
    _pdf_fonts.update(regular="Helvetica", bold="Helvetica-Bold")
    return "Helvetica", "Helvetica-Bold"


@app.route("/tickets/<int:ticket_id>/pdf")
@login_required
def ticket_pdf(ticket_id):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    t = db.session.get(Ticket, ticket_id)
    if not t:
        abort(404)
    fr, fb = pdf_fonts()
    st = ParagraphStyle("n", fontName=fr, fontSize=10, leading=14)
    sb = ParagraphStyle("b", fontName=fb, fontSize=10, leading=14)
    h1 = ParagraphStyle("h1", fontName=fb, fontSize=16, leading=20, spaceAfter=6)
    h2 = ParagraphStyle("h2", fontName=fb, fontSize=12, leading=16, spaceBefore=10, spaceAfter=4)

    def P(s, style=st):
        return Paragraph(xml_escape(str(s)).replace("\n", "<br/>"), style)

    rows = [
        [P("Jedinica", sb), P(t.department.full_name), P("Kancelarija", sb), P(t.office)],
        [P("Telefon / lokal", sb), P(t.phone), P("Kategorija", sb), P(t.category)],
        [P("Prioritet", sb), P(t.priority), P("Status", sb), P(t.status)],
        [P("Prijavljen", sb), P(fmt_dt(t.created_at)), P("Zatvoren", sb), P(fmt_dt(t.closed_at))],
        [P("Dodeljen", sb), P(t.assignee.full_name if t.assignee else "—"), P("SLA rok", sb), P(fmt_dt(t.sla_deadline))],
        [P("IP adresa", sb), P(t.ip_address or "—"), P("Hostname", sb), P(t.hostname or "—")],
    ]
    tbl = Table(rows, colWidths=[35 * mm, 55 * mm, 30 * mm, 50 * mm])
    tbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                             ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
                             ("BACKGROUND", (2, 0), (2, -1), colors.whitesmoke),
                             ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story = [P(f"Radni nalog – tiket #{t.id}", h1), tbl, P("Opis problema", h2), P(t.description)]
    story.append(P("Evidencija rada IKT odseka", h2))
    pub = [l for l in t.logs if not l.internal]
    if pub:
        for l in pub:
            story.append(P(f"{fmt_dt(l.created_at)} – {l.tech_name}", sb))
            story.append(P(l.note))
            story.append(Spacer(1, 4))
    else:
        story.append(P("Nema evidentiranih intervencija."))
    story.append(Spacer(1, 30))
    sig = Table([[P("Potpis tehničara: ______________________"), P("Potpis korisnika: ______________________")]],
                colWidths=[85 * mm, 85 * mm])
    story.append(sig)
    buf = BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                      bottomMargin=18 * mm, title=f"Radni nalog #{t.id}").build(story)
    buf.seek(0)
    return send_file(buf, mimetype="application/pdf", download_name=f"radni_nalog_{t.id}.pdf")


# ----------------------------------------------------------------- AUTENTIFIKACIJA
@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        key = (request.remote_addr, username.lower())
        wait = login_locked_seconds(key)
        if wait:
            flash(f"Previše neuspelih pokušaja prijave. Pokušajte ponovo za {wait} s.", "danger")
            log.warning("Blokirana prijava za '%s' sa %s", username, request.remote_addr)
            return render_template("login.html")
        u = User.query.filter_by(username=username).first()
        if u and u.check_password(password):
            if not u.active:
                flash("Nalog je deaktiviran. Obratite se administratoru.", "danger")
                log.warning("Pokušaj prijave na deaktiviran nalog '%s'", username)
            else:
                login_clear(key)
                login_user(u)
                log.info("Prijava: %s sa %s", u.username, request.remote_addr)
                flash(f"Dobrodošli, {u.full_name}.", "success")
                return redirect(safe_next(request.args.get("next")) or url_for("index"))
        else:
            login_register_fail(key)
            log.warning("Neuspela prijava za '%s' sa %s", username, request.remote_addr)
            flash("Pogrešno korisničko ime ili lozinka.", "danger")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    log.info("Odjava: %s", current_user.username)
    logout_user()
    flash("Uspešno ste se odjavili.", "info")
    return redirect(url_for("index"))


@app.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        old = request.form.get("old_password", "")
        new = request.form.get("new_password", "")
        conf = request.form.get("confirm_password", "")
        if not current_user.check_password(old):
            flash("Trenutna lozinka nije ispravna.", "danger")
        elif len(new) < MIN_PW:
            flash(f"Nova lozinka mora imati najmanje {MIN_PW} karaktera.", "danger")
        elif new == old or new.lower() == current_user.username.lower():
            flash("Nova lozinka mora biti drugačija od stare i od korisničkog imena.", "danger")
        elif new != conf:
            flash("Nova lozinka i potvrda se ne poklapaju.", "danger")
        else:
            current_user.set_password(new)
            current_user.must_change_password = False
            db.session.commit()
            log.info("Promena lozinke: %s", current_user.username)
            flash("Lozinka je uspešno promenjena.", "success")
            return redirect(url_for("index"))
    return render_template("change_password.html", forced=current_user.must_change_password, min_pw=MIN_PW)


# ----------------------------------------------------------------- KORISNICI
@app.route("/users", methods=["GET", "POST"])
@admin_required
def users():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        full_name = request.form.get("full_name", "").strip()
        role = request.form.get("role", "")
        password = request.form.get("password", "")
        if not username or not full_name or role not in ROLES or len(password) < MIN_PW:
            flash(f"Popunite sva polja (lozinka najmanje {MIN_PW} karaktera).", "danger")
        elif User.query.filter_by(username=username).first():
            flash("Korisničko ime već postoji.", "danger")
        else:
            u = User(username=username, full_name=full_name, role=role, active=True, must_change_password=True)
            u.set_password(password)
            db.session.add(u)
            db.session.commit()
            log.info("Admin %s dodao korisnika %s (%s)", current_user.username, username, role)
            flash(f"Korisnik „{username}“ je dodat. Pri prvoj prijavi mora promeniti lozinku.", "success")
        return redirect(url_for("users"))
    page = request.args.get("page", 1, type=int)
    pagination = User.query.order_by(User.full_name).paginate(page=max(page, 1), per_page=20, error_out=False)
    return render_template("users.html", users=pagination.items, pagination=pagination, min_pw=MIN_PW)


@app.route("/users/<int:user_id>/reset-password", methods=["POST"])
@admin_required
def reset_password(user_id):
    u = db.session.get(User, user_id)
    if not u:
        abort(404)
    pw = request.form.get("password", "")
    if len(pw) < MIN_PW:
        flash(f"Lozinka mora imati najmanje {MIN_PW} karaktera.", "danger")
    else:
        u.set_password(pw)
        u.must_change_password = True
        db.session.commit()
        log.info("Admin %s resetovao lozinku korisniku %s", current_user.username, u.username)
        flash(f"Lozinka za korisnika „{u.username}“ je promenjena (korisnik je mora promeniti pri prijavi).", "success")
    return redirect(url_for("users"))


@app.route("/users/<int:user_id>/role", methods=["POST"])
@admin_required
def change_role(user_id):
    u = db.session.get(User, user_id)
    if not u:
        abort(404)
    role = request.form.get("role", "")
    if role not in ROLES:
        abort(400)
    if u.role == role:
        return redirect(url_for("users"))
    if u.is_admin and (u.id == current_user.id
                       or User.query.filter_by(role="admin", active=True).count() <= 1):
        flash("Ne možete ukloniti ulogu sistem administratora sebi niti poslednjem aktivnom administratoru.", "danger")
    else:
        u.role = role
        db.session.commit()
        log.info("Admin %s promenio radno mesto korisniku %s u %s", current_user.username, u.username, role)
        flash(f"Radno mesto korisnika „{u.username}“ je promenjeno: {ROLES[role]}.", "success")
    return redirect(url_for("users"))


@app.route("/users/<int:user_id>/toggle", methods=["POST"])
@admin_required
def toggle_user(user_id):
    u = db.session.get(User, user_id)
    if not u:
        abort(404)
    if u.id == current_user.id:
        flash("Ne možete deaktivirati sopstveni nalog.", "danger")
    elif u.active and u.is_admin and User.query.filter_by(role="admin", active=True).count() <= 1:
        flash("Ne možete deaktivirati poslednjeg aktivnog administratora.", "danger")
    else:
        u.active = not u.active
        db.session.commit()
        log.info("Admin %s: nalog %s %s", current_user.username, u.username, "aktiviran" if u.active else "deaktiviran")
        flash(f"Nalog „{u.username}“ je {'aktiviran' if u.active else 'deaktiviran'}.", "success")
    return redirect(url_for("users"))


# ----------------------------------------------------------------- ODSECI
@app.route("/departments", methods=["GET", "POST"])
@login_required
def departments():
    if request.method == "POST":
        name = request.form.get("name", "").strip()[:128]
        parent_id = request.form.get("parent_id", type=int) or None
        parent = db.session.get(Department, parent_id) if parent_id else None
        dup = Department.query.filter(db.func.lower(Department.name) == name.lower(),
                                      Department.parent_id == parent_id if parent_id else Department.parent_id.is_(None)).first()
        if not name:
            flash("Unesite naziv jedinice.", "danger")
        elif parent_id and not parent:
            flash("Nadređena jedinica ne postoji.", "danger")
        elif dup:
            flash("Jedinica sa tim nazivom već postoji na tom nivou.", "danger")
        else:
            db.session.add(Department(name=name, parent_id=parent_id))
            db.session.commit()
            log.info("%s dodao jedinicu '%s'", current_user.username, name)
            flash(f"Jedinica „{name}“ je dodata.", "success")
        return redirect(url_for("departments"))
    depts, children = dept_tree()
    own = dict(db.session.query(Ticket.department_id, db.func.count(Ticket.id)).group_by(Ticket.department_id).all())
    total = {}

    def roll(d):
        total[d.id] = own.get(d.id, 0) + sum(roll(c) for c in children.get(d.id, []))
        return total[d.id]

    for r in children.get(None, []):
        roll(r)
    rows = [{"d": d, "depth": depth, "own": own.get(d.id, 0), "total": total.get(d.id, 0),
             "kids": len(children.get(d.id, []))} for d, depth in flatten_tree(children)]
    page = request.args.get("page", 1, type=int)
    pagination = Pager(rows, page, 50)
    return render_template("departments.html", rows=pagination.items, pagination=pagination,
                           parent_opts=dept_options(), has_data=bool(depts))


@app.route("/departments/<int:dept_id>/edit", methods=["GET", "POST"])
@login_required
def edit_department(dept_id):
    d = db.session.get(Department, dept_id)
    if not d:
        abort(404)
    _, children = dept_tree()
    banned = set([d.id] + descendant_ids(children, d.id))
    if request.method == "POST":
        name = request.form.get("name", "").strip()[:128]
        parent_id = request.form.get("parent_id", type=int) or None
        dup = Department.query.filter(db.func.lower(Department.name) == name.lower(), Department.id != d.id,
                                      Department.parent_id == parent_id if parent_id else Department.parent_id.is_(None)).first()
        if not name:
            flash("Unesite naziv jedinice.", "danger")
        elif parent_id in banned or (parent_id and not db.session.get(Department, parent_id)):
            flash("Nevažeća nadređena jedinica.", "danger")
        elif dup:
            flash("Jedinica sa tim nazivom već postoji na tom nivou.", "danger")
        else:
            d.name, d.parent_id = name, parent_id
            db.session.commit()
            log.info("%s izmenio jedinicu #%s -> '%s'", current_user.username, d.id, name)
            flash("Jedinica je izmenjena.", "success")
            return redirect(url_for("departments"))
    return render_template("department_edit.html", d=d, parent_opts=dept_options(banned))


@app.route("/departments/<int:dept_id>/delete", methods=["POST"])
@login_required
def delete_department(dept_id):
    d = db.session.get(Department, dept_id)
    if not d:
        abort(404)
    if Ticket.query.filter_by(department_id=d.id).count():
        flash("Jedinica koja ima tikete ne može biti obrisana.", "danger")
    elif Department.query.filter_by(parent_id=d.id).count():
        flash("Jedinica ima podređene jedinice. Prvo ih obrišite ili premestite.", "danger")
    else:
        db.session.delete(d)
        db.session.commit()
        flash("Jedinica je obrisana.", "success")
    return redirect(url_for("departments"))


@app.route("/departments/seed", methods=["POST"])
@admin_required
def seed_departments():
    n = seed_structure()
    log.info("%s učitao strukturu jedinica (%s novih)", current_user.username, n)
    flash(f"Struktura PU Zaječar je učitana ({n} novih jedinica).", "success")
    return redirect(url_for("departments"))


# ----------------------------------------------------------------- STATISTIKA
def parse_period():
    if request.args.get("all") == "1":
        return None, None, True, None, None
    today = date.today()
    try:
        d_from = datetime.strptime(request.args.get("from", ""), "%Y-%m-%d").date()
    except ValueError:
        d_from = today.replace(day=1)
    try:
        d_to = datetime.strptime(request.args.get("to", ""), "%Y-%m-%d").date()
    except ValueError:
        d_to = today
    if d_to < d_from:
        d_from, d_to = d_to, d_from
    start = datetime.combine(d_from, datetime.min.time())
    end = datetime.combine(d_to + timedelta(days=1), datetime.min.time())
    return start, end, False, d_from, d_to


def period_tickets(start, end):
    q = Ticket.query
    if start:
        q = q.filter(Ticket.created_at >= start, Ticket.created_at < end)
    q = q.options(selectinload(Ticket.logs), joinedload(Ticket.department),
                  joinedload(Ticket.assignee), joinedload(Ticket.resolver))
    return q.order_by(Ticket.created_at).all()


def compute_stats(tickets):
    summary = {"total": len(tickets),
               "open": sum(1 for t in tickets if t.status == "Otvoren"),
               "progress": sum(1 for t in tickets if t.status == "U radu"),
               "resolved": sum(1 for t in tickets if t.status == "Rešen")}
    durs = [t.closed_at - t.created_at for t in tickets if t.status == "Rešen" and t.closed_at]
    summary["avg"] = sum(durs, timedelta()) / len(durs) if durs else None
    resolved = [t for t in tickets if t.status == "Rešen"]
    in_sla = sum(1 for t in resolved if not t.sla_breached)
    summary["sla_pct"] = round(100 * in_sla / len(resolved), 1) if resolved else None
    summary["overdue_open"] = sum(1 for t in tickets if t.status != "Rešen" and t.sla_breached)
    summary["unassigned"] = sum(1 for t in tickets if t.status != "Rešen" and not t.assigned_to_id)

    depts, children = dept_tree()
    own = {d.id: {"total": 0, "open": 0, "progress": 0, "resolved": 0} for d in depts}
    for t in tickets:
        r = own[t.department_id]
        r["total"] += 1
        r[{"Otvoren": "open", "U radu": "progress", "Rešen": "resolved"}[t.status]] += 1
    rolled = {}

    def roll(d):
        acc = dict(own[d.id])
        for c in children.get(d.id, []):
            sub = roll(c)
            for k in acc:
                acc[k] += sub[k]
        rolled[d.id] = acc
        return acc

    for root in children.get(None, []):
        roll(root)
    dept_rows = []

    def walk(parent, depth):
        for d in children.get(parent, []):
            if rolled[d.id]["total"] > 0:
                dept_rows.append({"name": d.name, "depth": depth, "own": own[d.id]["total"], **rolled[d.id]})
                walk(d.id, depth + 1)

    walk(None, 0)

    cat_rows = []
    for c in all_category_names(tickets):
        sub = [t for t in tickets if t.category == c]
        if sub:
            cat_rows.append({"name": c, "total": len(sub), "resolved": sum(1 for t in sub if t.status == "Rešen")})

    prio_rows = []
    for p in PRIORITIES:
        sub = [t for t in tickets if t.priority == p]
        prio_rows.append({"name": p, "total": len(sub), "resolved": sum(1 for t in sub if t.status == "Rešen"),
                          "breached": sum(1 for t in sub if t.sla_breached)})

    techs = {u.id: {"name": u.full_name, "interventions": 0, "resolved": 0}
             for u in User.query.order_by(User.full_name).all()}
    for t in tickets:
        for l in t.logs:
            techs[l.user_id]["interventions"] += 1
        if t.status == "Rešen" and t.resolved_by_id in techs:
            techs[t.resolved_by_id]["resolved"] += 1
    tech_rows = [r for r in techs.values() if r["interventions"] or r["resolved"]]
    return summary, dept_rows, cat_rows, tech_rows, prio_rows


def chart_data(tickets, summary, cat_rows, d_from, d_to):
    created = defaultdict(int)
    closed = defaultdict(int)
    for t in tickets:
        created[t.created_at.date()] += 1
        if t.closed_at:
            closed[t.closed_at.date()] += 1
    if d_from and d_to:
        lo, hi = d_from, d_to
    elif tickets:
        lo, hi = tickets[0].created_at.date(), max(date.today(), tickets[-1].created_at.date())
    else:
        lo = hi = date.today()
    if (hi - lo).days > 366:
        lo = hi - timedelta(days=366)
    days = [lo + timedelta(days=i) for i in range((hi - lo).days + 1)]
    return {
        "days": [d.strftime("%d.%m.") for d in days],
        "created": [created.get(d, 0) for d in days],
        "closed": [closed.get(d, 0) for d in days],
        "cats": [r["name"] for r in cat_rows],
        "cat_vals": [r["total"] for r in cat_rows],
        "status_vals": [summary["open"], summary["progress"], summary["resolved"]],
    }


@app.route("/stats")
@login_required
def stats():
    start, end, show_all, d_from, d_to = parse_period()
    tickets = period_tickets(start, end)
    summary, dept_rows, cat_rows, tech_rows, prio_rows = compute_stats(tickets)
    return render_template("stats.html", summary=summary, dept_rows=dept_rows, cat_rows=cat_rows,
                           tech_rows=tech_rows, prio_rows=prio_rows, show_all=show_all,
                           d_from=d_from, d_to=d_to, charts=chart_data(tickets, summary, cat_rows, d_from, d_to))


@app.route("/stats/export")
@login_required
def stats_export():
    start, end, show_all, d_from, d_to = parse_period()
    tickets = period_tickets(start, end)
    summary, dept_rows, _, _, prio_rows = compute_stats(tickets)

    wb = Workbook()
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="1F3A5F")

    def write_header(ws, row, headers):
        for i, h in enumerate(headers, 1):
            c = ws.cell(row=row, column=i, value=h)
            c.font, c.fill = head_font, head_fill
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    ws1 = wb.active
    ws1.title = "Zbirna statistika"
    period = "Ukupno (svi tiketi)" if show_all else f"{d_from.strftime('%d.%m.%Y')} – {d_to.strftime('%d.%m.%Y')}"
    ws1["A1"] = "IKT Helpdesk – zbirna statistika po odsecima"
    ws1["A1"].font = Font(bold=True, size=14)
    ws1["A2"] = f"Period: {period}"
    ws1["A3"] = "Prosečno vreme rešavanja: " + (fmt_dur_py(summary["avg"]) if summary["avg"] else "—")
    ws1["A4"] = "SLA ispunjenost (rešeni): " + (f"{summary['sla_pct']} %" if summary["sla_pct"] is not None else "—")
    write_header(ws1, 6, ["Organizaciona jedinica (zbirovi uključuju podređene)", "Ukupno", "Otvoreni", "U radu", "Rešeni"])
    r = 7
    for row in dept_rows:
        ws1.append(["    " * row["depth"] + row["name"], row["total"], row["open"], row["progress"], row["resolved"]])
        r += 1
    ws1.append(["UKUPNO", summary["total"], summary["open"], summary["progress"], summary["resolved"]])
    for c in ws1[r]:
        c.font = Font(bold=True)
    r += 2
    write_header(ws1, r, ["Prioritet", "Ukupno", "Rešeni", "SLA probijen", ""])
    for p in prio_rows:
        ws1.append([p["name"], p["total"], p["resolved"], p["breached"]])
    for i, w in enumerate([60, 12, 12, 14, 12], 1):
        ws1.column_dimensions[get_column_letter(i)].width = w

    ws2 = wb.create_sheet("Lista tiketa")
    headers = ["ID", "Datum prijave", "Organizaciona jedinica", "Kancelarija", "Telefon/lokal", "Kategorija", "Prioritet",
               "Status", "Dodeljen", "Opis problema", "Intervencije IKT odseka", "Zatvoren",
               "Vreme rešavanja", "SLA rok", "SLA", "IP adresa", "Hostname"]
    write_header(ws2, 1, headers)
    for t in tickets:
        logs = "\n".join(f"[{l.created_at.strftime('%d.%m.%Y %H:%M')}] {l.tech_name}"
                         f"{' (interno)' if l.internal else ''}: {l.note}" for l in t.logs)
        dur = fmt_dur_py(t.closed_at - t.created_at) if t.closed_at else ""
        ws2.append([t.id, t.created_at.strftime("%d.%m.%Y %H:%M"), safe_cell(t.department.full_name),
                    safe_cell(t.office), safe_cell(t.phone), t.category, t.priority, t.status,
                    t.assignee.full_name if t.assignee else "", safe_cell(t.description), safe_cell(logs),
                    t.closed_at.strftime("%d.%m.%Y %H:%M") if t.closed_at else "", dur,
                    t.sla_deadline.strftime("%d.%m.%Y %H:%M"), t.sla_label,
                    t.ip_address or "", t.hostname or ""])
    for i, w in enumerate([7, 17, 50, 12, 14, 22, 11, 11, 22, 50, 60, 17, 16, 17, 22, 15, 25], 1):
        ws2.column_dimensions[get_column_letter(i)].width = w
    for row in ws2.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(vertical="top", wrap_text=True)
    ws2.freeze_panes = "A2"

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, as_attachment=True,
                     download_name=f"ikt_izvestaj_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ----------------------------------------------------------------- KATEGORIJE
@app.route("/categories", methods=["GET", "POST"])
@login_required
def categories():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            flash("Unesite naziv kategorije.", "danger")
        elif Category.query.filter(db.func.lower(Category.name) == name.lower()).first():
            flash("Kategorija sa tim nazivom već postoji.", "danger")
        else:
            db.session.add(Category(name=name[:64], active=True))
            db.session.commit()
            log.info("%s dodao kategoriju '%s'", current_user.username, name)
            flash(f"Kategorija „{name}“ je dodata.", "success")
        return redirect(url_for("categories"))
    counts = dict(db.session.query(Ticket.category, db.func.count(Ticket.id)).group_by(Ticket.category).all())
    rows = [(c, counts.get(c.name, 0)) for c in Category.query.order_by(Category.id).all()]
    return render_template("categories.html", rows=rows)


def seed_categories():
    existing = {c.name.lower() for c in Category.query.all()}
    added = 0
    for n in DEFAULT_CATEGORIES:
        if n.lower() not in existing:
            db.session.add(Category(name=n, active=True))
            added += 1
    db.session.flush()
    for c in Category.query.filter(Category.name.in_(OLD_DEFAULT_CATEGORIES)).all():
        if Ticket.query.filter_by(category=c.name).count():
            c.active = False
        else:
            db.session.delete(c)
    db.session.commit()
    return added


@app.route("/categories/seed", methods=["POST"])
@admin_required
def seed_category_list():
    n = seed_categories()
    log.info("%s učitao standardnu listu kategorija (%s novih)", current_user.username, n)
    flash(f"Standardna lista kategorija je učitana ({n} novih). Stare kategorije bez tiketa su uklonjene, a one sa tiketima sakrivene.", "success")
    return redirect(url_for("categories"))


@app.route("/categories/<int:cid>/toggle", methods=["POST"])
@login_required
def category_toggle(cid):
    c = db.session.get(Category, cid)
    if not c:
        abort(404)
    if c.active and Category.query.filter_by(active=True).count() <= 1:
        flash("Mora ostati bar jedna aktivna kategorija.", "danger")
    else:
        c.active = not c.active
        db.session.commit()
        log.info("%s: kategorija '%s' %s", current_user.username, c.name, "aktivirana" if c.active else "sakrivena")
        flash(f"Kategorija „{c.name}“ je {'aktivirana' if c.active else 'sakrivena iz forme za prijavu'}.", "success")
    return redirect(url_for("categories"))


@app.route("/categories/<int:cid>/rename", methods=["POST"])
@login_required
def category_rename(cid):
    c = db.session.get(Category, cid)
    if not c:
        abort(404)
    name = request.form.get("name", "").strip()[:64]
    other = Category.query.filter(db.func.lower(Category.name) == name.lower(), Category.id != c.id).first()
    if not name:
        flash("Unesite naziv kategorije.", "danger")
    elif other:
        flash("Kategorija sa tim nazivom već postoji.", "danger")
    elif name != c.name:
        old = c.name
        Ticket.query.filter_by(category=old).update({"category": name})
        c.name = name
        db.session.commit()
        log.info("%s preimenovao kategoriju '%s' u '%s'", current_user.username, old, name)
        flash(f"Kategorija je preimenovana u „{name}“ (i na postojećim tiketima).", "success")
    return redirect(url_for("categories"))


@app.route("/categories/<int:cid>/delete", methods=["POST"])
@login_required
def category_delete(cid):
    c = db.session.get(Category, cid)
    if not c:
        abort(404)
    if Ticket.query.filter_by(category=c.name).count():
        flash("Kategorija ima tikete i ne može se obrisati. Sakrijte je umesto toga.", "danger")
    elif c.active and Category.query.filter_by(active=True).count() <= 1:
        flash("Mora ostati bar jedna aktivna kategorija.", "danger")
    else:
        db.session.delete(c)
        db.session.commit()
        log.info("%s obrisao kategoriju '%s'", current_user.username, c.name)
        flash("Kategorija je obrisana.", "success")
    return redirect(url_for("categories"))


# ----------------------------------------------------------------- BEKAP
BACKUP_RE = re.compile(r"^ikt_helpdesk_\d{8}_\d{6}\.db$")


def list_backups():
    files = sorted((f for f in os.listdir(BACKUP_DIR) if BACKUP_RE.match(f)), reverse=True)
    out = []
    for f in files:
        p = os.path.join(BACKUP_DIR, f)
        out.append({"name": f, "size": os.path.getsize(p), "time": datetime.fromtimestamp(os.path.getmtime(p))})
    return out


def make_backup():
    dest = os.path.join(BACKUP_DIR, "ikt_helpdesk_%s.db" % datetime.now().strftime("%Y%m%d_%H%M%S"))
    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(dest)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    for old in [b["name"] for b in list_backups()][BACKUP_KEEP:]:
        try:
            os.remove(os.path.join(BACKUP_DIR, old))
        except OSError:
            pass
    log.info("Bekap baze napravljen: %s", dest)
    return os.path.basename(dest)


def backup_loop():
    while True:
        try:
            now = datetime.now()
            existing = list_backups()
            today = now.strftime("%Y%m%d")
            has_today = any(b["name"].startswith("ikt_helpdesk_" + today) for b in existing)
            if not has_today and (now.hour >= BACKUP_HOUR or not existing):
                make_backup()
        except Exception as e:
            log.error("Automatski bekap nije uspeo: %s", e)
        time.sleep(600)


@app.route("/backup")
@admin_required
def backup_page():
    return render_template("backup.html", backups=list_backups(), keep=BACKUP_KEEP, hour=BACKUP_HOUR,
                           enabled=BACKUP_ENABLED)


@app.route("/backup/create", methods=["POST"])
@admin_required
def backup_create():
    try:
        name = make_backup()
        flash(f"Bekap je napravljen: {name}", "success")
    except Exception as e:
        log.error("Bekap nije uspeo: %s", e)
        flash("Bekap nije uspeo. Pogledajte log fajl.", "danger")
    return redirect(url_for("backup_page"))


@app.route("/backup/download/<name>")
@admin_required
def backup_download(name):
    if not BACKUP_RE.match(name):
        abort(404)
    return send_from_directory(BACKUP_DIR, name, as_attachment=True)


# ----------------------------------------------------------------- GREŠKE
def error_page(code, msg):
    return render_template("error.html", code=code, msg=msg), code


@app.errorhandler(400)
def err400(e):
    return error_page(400, getattr(e, "description", "Neispravan zahtev."))


@app.errorhandler(403)
def err403(e):
    return error_page(403, "Nemate dozvolu za ovu radnju. Prijavite se odgovarajućim nalogom.")


@app.errorhandler(404)
def err404(e):
    return error_page(404, "Tražena stranica ne postoji.")


@app.errorhandler(413)
def err413(e):
    return error_page(413, "Priloženi fajlovi su preveliki (maksimalno 25 MB ukupno).")


@app.errorhandler(500)
def err500(e):
    log.exception("Interna greška: %s", e)
    return error_page(500, "Došlo je do interne greške. Greška je zabeležena u log fajlu.")


# ----------------------------------------------------------------- INICIJALIZACIJA
def migrate_departments():
    con = sqlite3.connect(DB_PATH)
    con.isolation_level = None
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(departments)")}
        if not cols:
            return
        uniq_name = False
        for idx in con.execute("PRAGMA index_list(departments)").fetchall():
            if idx[2]:
                info = [r[2] for r in con.execute("PRAGMA index_info('%s')" % idx[1])]
                if info == ["name"]:
                    uniq_name = True
        if uniq_name:
            con.execute("PRAGMA foreign_keys=OFF")
            con.execute("BEGIN")
            try:
                con.execute("CREATE TABLE departments_new (id INTEGER NOT NULL PRIMARY KEY, "
                            "name VARCHAR(128) NOT NULL, parent_id INTEGER REFERENCES departments(id))")
                sel = "id, name, parent_id" if "parent_id" in cols else "id, name, NULL"
                con.execute("INSERT INTO departments_new (id, name, parent_id) SELECT %s FROM departments" % sel)
                con.execute("DROP TABLE departments")
                con.execute("ALTER TABLE departments_new RENAME TO departments")
                con.execute("COMMIT")
            except Exception:
                con.execute("ROLLBACK")
                raise
            finally:
                con.execute("PRAGMA foreign_keys=ON")
            log.info("Šema: tabela departments je prebačena na hijerarhijsku strukturu")
        elif "parent_id" not in cols:
            con.execute("ALTER TABLE departments ADD COLUMN parent_id INTEGER REFERENCES departments(id)")
            log.info("Šema: dodata kolona departments.parent_id")
    finally:
        con.close()


def ensure_schema():
    wanted = {
        "tickets": [("priority", "VARCHAR(20) NOT NULL DEFAULT 'Normalan'"), ("assigned_to_id", "INTEGER")],
        "users": [("must_change_password", "BOOLEAN NOT NULL DEFAULT 0")],
        "work_logs": [("internal", "BOOLEAN NOT NULL DEFAULT 0")],
    }
    for table, cols in wanted.items():
        have = {r[1] for r in db.session.execute(text(f"PRAGMA table_info({table})"))}
        for name, ddl in cols:
            if name not in have:
                db.session.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
                log.info("Šema: dodata kolona %s.%s", table, name)
    db.session.commit()


def init_db():
    with app.app_context():
        db.create_all()
        db.session.remove()
        db.engine.dispose()
        migrate_departments()
        ensure_schema()
        if not User.query.filter_by(username="admin").first():
            a = User(username="admin", full_name="Administrator", role="admin", active=True,
                     must_change_password=True)
            a.set_password("admin123")
            db.session.add(a)
        if Category.query.count() == 0:
            names = list(DEFAULT_CATEGORIES)
            for (n,) in db.session.query(Ticket.category).distinct().all():
                if n and n not in names:
                    names.append(n)
            for n in names:
                db.session.add(Category(name=n, active=True))
        elif ({c.name for c in Category.query.all()} == set(OLD_DEFAULT_CATEGORIES)
              and Ticket.query.count() == 0):
            Category.query.delete()
            db.session.commit()
            for n in DEFAULT_CATEGORIES:
                db.session.add(Category(name=n, active=True))
        db.session.commit()
        if Department.query.count() == 0:
            seed_structure()
        elif ({d.name for d in Department.query.all()} == set(DEFAULT_DEPARTMENTS)
              and Ticket.query.count() == 0):
            Department.query.delete()
            db.session.commit()
            seed_structure()


init_db()


def start_background():
    if BACKUP_ENABLED:
        threading.Thread(target=backup_loop, daemon=True).start()


if __name__ == "__main__":
    from waitress import serve
    host = cget("server", "host", "0.0.0.0")
    port = cint("server", "port", 8080)
    start_background()
    log.info("IKT Helpdesk pokrenut na %s:%s", host, port)
    print(f"IKT Helpdesk pokrenut na http://{host}:{port}")
    serve(app, host=host, port=port, threads=cint("server", "threads", 8))
