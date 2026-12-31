
import os
import sqlite3
import secrets
from datetime import datetime, date, timedelta
from functools import wraps
from io import BytesIO
from contextlib import contextmanager

from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, send_from_directory, send_file, abort
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

try:
    from telegram_notifier import telegram
except ImportError:
    telegram = None


# =========================================================
# CONFIGURATION
# =========================================================

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATA_DIR = os.environ.get("DATA_DIR", BASE_DIR)  # persistent disk on Render
DB_PATH = os.path.join(DATA_DIR, "clinic.db")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")

os.makedirs(UPLOAD_DIR, exist_ok=True)

ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "webp"}

CONSULTATION_TYPES = {
    "Online Video Consultation",
    "In-Person Consultation",
}

APPOINTMENT_STATUSES = {
    "Requested", "Confirmed", "Completed", "Cancelled"
}

PAYMENT_STATUSES = {"Pending", "Paid", "Refunded"}

from dotenv import load_dotenv
load_dotenv()

app = Flask(__name__)
if os.environ.get("RENDER"):
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
    app.config["SESSION_COOKIE_SECURE"] = True

app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY",
    "change-this-secret-key-before-deployment"
)
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = UPLOAD_DIR


# =========================================================
# DATABASE
# =========================================================

@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")

    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with db() as con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                phone TEXT,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'patient',
                patient_code TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS doctor_profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER UNIQUE,
                name TEXT NOT NULL,
                specialization TEXT,
                experience_years INTEGER,
                bio TEXT,
                qualification TEXT,
                phone TEXT,
                clinic_address TEXT,
                profile_image TEXT,
                consultation_fee INTEGER DEFAULT 499,
                status TEXT DEFAULT 'Active',
                is_available BOOLEAN DEFAULT 1,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                doctor_id INTEGER,
                appointment_type TEXT NOT NULL,
                appointment_date TEXT NOT NULL,
                time_slot TEXT NOT NULL,
                price INTEGER NOT NULL,
                payment_status TEXT NOT NULL DEFAULT 'Pending',
                status TEXT NOT NULL DEFAULT 'Requested',
                complaints TEXT,
                past_history TEXT,
                current_drugs TEXT,
                drug_allergies TEXT,
                associated_complaints TEXT,
                appetite TEXT,
                sleep TEXT,
                constipation TEXT,
                reports TEXT,
                doctor_notes TEXT,
                video_room TEXT,
                notification_preparation TEXT,
                doctor_arrival TEXT,
                post_consultation_notes TEXT,
                patient_satisfaction_score INTEGER,
                created_at TEXT NOT NULL,
                FOREIGN KEY(patient_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS doctor_schedules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doctor_id INTEGER NOT NULL,
                workday TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                is_available BOOLEAN DEFAULT 1,
                created_at TEXT NOT NULL,
                FOREIGN KEY(doctor_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS time_slots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                schedule_id INTEGER NOT NULL,
                date TEXT NOT NULL,
                time_slot TEXT NOT NULL,
                is_booked BOOLEAN DEFAULT 0,
                booking_appointment_id INTEGER,
                created_at TEXT NOT NULL,
                FOREIGN KEY(schedule_id) REFERENCES doctor_schedules(id) ON DELETE CASCADE,
                UNIQUE(schedule_id, date, time_slot)
            );

            CREATE TABLE IF NOT EXISTS question_templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                template_name TEXT NOT NULL,
                template_content TEXT NOT NULL,
                category TEXT,
                is_active BOOLEAN DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                subject TEXT NOT NULL,
                question TEXT NOT NULL,
                answer TEXT,
                status TEXT NOT NULL DEFAULT 'Open',
                created_at TEXT NOT NULL,
                FOREIGN KEY(patient_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS templates_email_campaigns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                campaign_name TEXT NOT NULL,
                campaign_type TEXT NOT NULL,
                subject TEXT NOT NULL,
                content TEXT NOT NULL,
                scheduled_for TEXT,
                sent_at TEXT,
                sent_count INTEGER DEFAULT 0,
                click_count INTEGER DEFAULT 0,
                bounces INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)

        user_cols = {
            r["name"] for r in
            con.execute("PRAGMA table_info(users)").fetchall()
        }

        if "patient_code" not in user_cols:
            con.execute(
                "ALTER TABLE users ADD COLUMN patient_code TEXT"
            )

        appointment_cols = {
            r["name"] for r in
            con.execute("PRAGMA table_info(appointments)").fetchall()
        }

        if "doctor_id" not in appointment_cols:
            con.execute(
                "ALTER TABLE appointments ADD COLUMN doctor_id INTEGER"
            )

        if "video_room" not in appointment_cols:
            con.execute(
                "ALTER TABLE appointments ADD COLUMN video_room TEXT"
            )

        patients = con.execute("""
            SELECT id FROM users
            WHERE role = 'patient'
              AND (patient_code IS NULL OR patient_code = '')
        """).fetchall()

        for patient in patients:
            con.execute(
                "UPDATE users SET patient_code = ? WHERE id = ?",
                (f"RWC-P{patient['id']:05d}", patient["id"])
            )

        doctor_email = os.environ.get(
            "DOCTOR_EMAIL",
            "sridevi.madadi@ruthwikvedclinic.in"
        ).strip().lower()

        doctor_password = os.environ.get(
            "DOCTOR_PASSWORD",
            ""
        )

        if len(doctor_password) < 12:
            raise RuntimeError(
                "DOCTOR_PASSWORD must contain at least 12 characters."
            )

        existing = con.execute(
            "SELECT id, role FROM users WHERE email = ?",
            (doctor_email,)
        ).fetchone()

        if existing and existing["role"] != "doctor":
            raise RuntimeError(
                "DOCTOR_EMAIL belongs to a non-doctor account. "
                "Configure a different DOCTOR_EMAIL."
            )

        password_hash = generate_password_hash(doctor_password)
        now = datetime.now().isoformat(timespec="seconds")

        if existing:
            con.execute("""
                UPDATE users
                SET name = ?
                WHERE id = ?
            """, (
                "Dr. Sridevi Madadi",
                existing["id"]
            ))
        else:
            old_doctor = con.execute("""
                SELECT id FROM users
                WHERE role = 'doctor'
                ORDER BY id LIMIT 1
            """).fetchone()

            if old_doctor:
                con.execute("""
                    UPDATE users
                    SET name = ?, email = ?, password_hash = ?
                    WHERE id = ?
                """, (
                    "Dr. Sridevi Madadi",
                    doctor_email,
                    password_hash,
                    old_doctor["id"]
                ))
            else:
                con.execute("""
                    INSERT INTO users (
                        name, email, phone, password_hash,
                        role, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    "Dr. Sridevi Madadi",
                    doctor_email,
                    "",
                    password_hash,
                    "doctor",
                    now
                ))

        doctors = con.execute("""
            SELECT id, name, phone, email
            FROM users
            WHERE role = 'doctor'
        """).fetchall()

        for doctor in doctors:
            profile = con.execute("""
                SELECT id FROM doctor_profiles WHERE user_id = ?
            """, (doctor["id"],)).fetchone()

            if profile:
                continue

            is_primary_doctor = doctor["email"].lower() == doctor_email
            con.execute("""
                INSERT INTO doctor_profiles (
                    user_id, name, specialization, experience_years,
                    bio, qualification, phone, profile_image,
                    consultation_fee, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                doctor["id"],
                doctor["name"],
                "Ayurvedic & Integrated Practitioner"
                if is_primary_doctor else "Ayurvedic Practitioner",
                25 if is_primary_doctor else None,
                "Experienced practitioner offering Ayurvedic consultations "
                "and individualised care guidance."
                if is_primary_doctor else "",
                "B.A.M.S." if is_primary_doctor else "",
                doctor["phone"],
                "dr-sridevi.jpeg" if is_primary_doctor else None,
                499,
                now
            ))



def seed_vijaya_rani():
    """Create Dr. Vijaya Rani's login and profile once (password comes from .env)."""
    email = os.environ.get("VIJAYA_EMAIL", "vijayarani@ruthwikvedclinic.in").strip().lower()
    password = os.environ.get("VIJAYA_PASSWORD", "")
    with db() as con:
        if con.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            return
        if len(password) < 12:
            return
        now = datetime.now().isoformat(timespec="seconds")
        name = "Dr. Vijaya Rani Neeli"
        user_id = con.execute(
            "INSERT INTO users (name, email, phone, password_hash, role, created_at) "
            "VALUES (?, ?, '', ?, 'doctor', ?)",
            (name, email, generate_password_hash(password), now)).lastrowid
        con.execute(
            "INSERT INTO doctor_profiles (user_id, name, specialization, bio, qualification, "
            "phone, profile_image, consultation_fee, created_at) "
            "VALUES (?, ?, ?, ?, ?, '', ?, 499, ?)",
            (user_id, name, "Ayurveda, Yoga & Nutrition",
             "Ayurvedic consultations with yoga and nutrition guidance.",
             "B.A.M.S., Diploma in Yoga, Nutritionist", "dr-vijaya-rani.jpg", now))


# =========================================================
# HELPERS
# =========================================================

def current_user_id():
    return session.get("user_id")


def make_video_room():
    return "Ruthwikved-" + secrets.token_urlsafe(24)


def get_active_doctors():
    with db() as con:
        return con.execute("""
            SELECT dp.*, u.name AS account_name, u.email
            FROM doctor_profiles dp
            JOIN users u ON u.id = dp.user_id
            WHERE dp.status = 'Active'
              AND dp.is_available = 1
              AND u.role = 'doctor'
            ORDER BY dp.id
        """).fetchall()


def allowed_file(filename):
    return (
        bool(filename)
        and "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def parse_appointment_datetime(appointment_date, time_slot):
    formats = [
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d %I:%M %p",
        "%d-%m-%Y %H:%M",
        "%d-%m-%Y %I:%M %p",
        "%Y-%m-%dT%H:%M",
    ]

    candidates = [
        f"{appointment_date} {time_slot}",
        f"{appointment_date}T{time_slot}",
    ]

    for candidate in candidates:
        for fmt in formats:
            try:
                return datetime.strptime(candidate, fmt)
            except ValueError:
                continue

    raise ValueError("Unsupported appointment date or time format.")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user_id():
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user_id():
                flash("Please sign in to continue.", "warning")
                return redirect(url_for("login"))

            if session.get("role") != role:
                abort(403)

            return view(*args, **kwargs)
        return wrapped
    return decorator


DOCTOR_LANGUAGES = {
    "Dr. Sridevi": "English, Hindi, Telugu",
    "Dr. Madhavi": "English, Hindi, Telugu, Marathi",
    "Dr. Vijaya": "English, Hindi, Telugu",
}


def doctor_languages(name):
    return next((v for k, v in DOCTOR_LANGUAGES.items() if name.startswith(k)), "")


def seed_madhavi():
    """Add Dr. Madhavi B to the directory once. Set MADHAVI_PASSWORD to enable her login."""
    email = os.environ.get("MADHAVI_EMAIL", "madhavi@ruthwikvedclinic.in").strip().lower()
    password = os.environ.get("MADHAVI_PASSWORD", "")
    if len(password) < 12:
        password = secrets.token_urlsafe(32)  # nobody can sign in until one is set
    with db() as con:
        if con.execute("SELECT 1 FROM users WHERE email = ? OR name LIKE 'Dr. Madhavi%'", (email,)).fetchone():
            return
        now = datetime.now().isoformat(timespec="seconds")
        uid = con.execute(
            "INSERT INTO users (name, email, phone, password_hash, role, created_at) VALUES (?, ?, '', ?, 'doctor', ?)",
            ("Dr. Madhavi B", email, generate_password_hash(password), now)).lastrowid
        con.execute(
            "INSERT INTO doctor_profiles (user_id, name, specialization, bio, qualification, phone, consultation_fee, created_at) "
            "VALUES (?, 'Dr. Madhavi B', 'Ayurvedic Practitioner', '', '', '', 499, ?)", (uid, now))


@app.context_processor
def inject_globals():
    return {
        "current_user_name": session.get("name"),
        "current_role": session.get("role"),
        "doctor_languages": doctor_languages,
    }


# =========================================================
# HOME
# =========================================================

@app.route("/")
def home():
    doctors = get_active_doctors()
    return render_template(
        "home.html",
        doctors=doctors,
        featured_doctor=next((d for d in doctors if d["name"].startswith("Dr. Vijaya")), doctors[0] if doctors else None),
        starting_fee=min(
            (doctor["consultation_fee"] for doctor in doctors),
            default=499
        )
    )


# =========================================================
# REGISTER
# =========================================================

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        if not name or not email or not password:
            flash("Please fill in all required fields.", "error")

        elif password != confirm:
            flash("Passwords do not match.", "error")

        elif len(password) < 8:
            flash("Use a password with at least 8 characters.", "error")

        else:
            try:
                with db() as con:
                    cursor = con.execute("""
                        INSERT INTO users (
                            name, email, phone, password_hash,
                            role, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        name,
                        email,
                        phone,
                        generate_password_hash(password),
                        "patient",
                        datetime.now().isoformat(timespec="seconds")
                    ))

                    patient_id = cursor.lastrowid

                    con.execute(
                        "UPDATE users SET patient_code = ? WHERE id = ?",
                        (f"RWC-P{patient_id:05d}", patient_id)
                    )
                    con.execute("INSERT INTO report_required (patient_id) VALUES (?)", (patient_id,))

                session.clear()
                session.update(user_id=patient_id, name=name, email=email, phone=phone,
                               role="patient", patient_code=f"RWC-P{patient_id:05d}")
                return redirect(url_for("my_reports"))

            except sqlite3.IntegrityError:
                flash("An account with this email already exists.", "error")

    return render_template("register.html")


# =========================================================
# LOGIN
# =========================================================

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        with db() as con:
            user = con.execute(
                "SELECT * FROM users WHERE email = ?",
                (email,)
            ).fetchone()

        chosen = request.form.get("login_as")
        ok = user and check_password_hash(user["password_hash"], password)
        if ok and chosen and chosen != user["role"]:
            flash(f"This is a {user['role']} account. Choose the {user['role'].title()} login.", "error")
            return render_template("login.html")

        if ok:
            session.clear()
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["email"] = user["email"]
            session["role"] = user["role"]
            session["phone"] = user["phone"]
            session["patient_code"] = user["patient_code"]

            welcome_message = f"Welcome back, {user['name']}."
            flash(welcome_message, "success")

            if telegram and user["role"] == "patient":
                telegram_message = telegram.format_login_notification({
                    "name": user["name"],
                    "email": user["email"],
                    "phone": user["phone"],
                    "patient_code": user["patient_code"],
                    "role": user["role"],
                })
                telegram.send_message(telegram_message)

            if user["role"] == "doctor":
                return redirect(url_for("doctor_dashboard"))

            return redirect(url_for("patient_dashboard"))

        flash("Invalid email or password.", "error")

    return render_template("login.html")


# =========================================================
# LOGOUT
# =========================================================

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("home"))


# =========================================================
# PATIENT DASHBOARD
# =========================================================

@app.route("/patient/dashboard")
@role_required("patient")
def patient_dashboard():
    with db() as con:
        appointments = con.execute("""
            SELECT * FROM appointments
            WHERE patient_id = ?
            ORDER BY id DESC
        """, (session["user_id"],)).fetchall()

        questions = con.execute("""
            SELECT * FROM questions
            WHERE patient_id = ?
            ORDER BY id DESC
        """, (session["user_id"],)).fetchall()

        patient = con.execute("""
            SELECT patient_code FROM users WHERE id = ?
        """, (session["user_id"],)).fetchone()

    patient_code = (
        patient["patient_code"]
        if patient and patient["patient_code"]
        else f"RWC-P{session['user_id']:05d}"
    )

    return render_template(
        "patient_dashboard.html",
        appointments=appointments,
        questions=questions,
        patient_code=patient_code
    )


# =========================================================
# DOCTOR DASHBOARD
# =========================================================

@app.route("/doctor/dashboard")
@role_required("doctor")
def doctor_dashboard():
    period = request.args.get("period", "all")
    today = date.today()

    if period == "day":
        start_date = today.isoformat()
        end_date = today.isoformat()

    elif period == "week":
        start_date = (
            today - timedelta(days=today.weekday())
        ).isoformat()
        end_date = (
            today + timedelta(days=6 - today.weekday())
        ).isoformat()

    elif period == "month":
        start_date = today.replace(day=1).isoformat()
        next_month = (
            today.replace(day=28) + timedelta(days=4)
        ).replace(day=1)
        end_date = (next_month - timedelta(days=1)).isoformat()

    else:
        start_date = end_date = None

    with db() as con:
        sql = """
            SELECT a.*,
                   u.name AS patient_name,
                   u.email AS patient_email,
                   u.phone AS patient_phone,
                   u.patient_code
            FROM appointments a
            JOIN users u ON u.id = a.patient_id
        """

        params = []

        if start_date:
            sql += " WHERE a.appointment_date BETWEEN ? AND ?"
            params.extend([start_date, end_date])

        sql += """
            ORDER BY a.appointment_date DESC, a.time_slot DESC
        """

        appointments = con.execute(sql, params).fetchall()

        patients = con.execute("""
            SELECT COUNT(*) AS n FROM users WHERE role = 'patient'
        """).fetchone()["n"]

        pending = con.execute("""
            SELECT COUNT(*) AS n FROM appointments
            WHERE status IN ('Requested', 'Confirmed')
        """).fetchone()["n"]

        questions = con.execute("""
            SELECT q.*, u.name AS patient_name
            FROM questions q
            JOIN users u ON u.id = q.patient_id
            ORDER BY q.id DESC
        """).fetchall()

        doctors = con.execute("""
            SELECT id, name, email FROM users
            WHERE role = 'doctor'
            ORDER BY name
        """).fetchall()

    return render_template(
        "doctor_dashboard.html",
        appointments=appointments,
        patients=patients,
        pending=pending,
        questions=questions,
        doctors=doctors,
        period=period
    )


# =========================================================
# DOCTOR VIDEO APPOINTMENTS
# =========================================================

@app.route(
    "/doctor/video-appointments",
    methods=["GET"],
    endpoint="doctor_video_appointments"
)
@role_required("doctor")
def doctor_video_appointments():
    with db() as con:
        appointments = con.execute("""
            SELECT a.*,
                   u.name AS patient_name,
                   u.email AS patient_email,
                   u.phone AS patient_phone,
                   u.patient_code,
                   d.name AS doctor_name,
                   d.email AS doctor_email
            FROM appointments a
            JOIN users u ON u.id = a.patient_id
            LEFT JOIN users d ON d.id = a.doctor_id
            WHERE LOWER(a.appointment_type) LIKE '%video%'
               OR LOWER(a.appointment_type) LIKE '%online%'
               OR LOWER(a.appointment_type) LIKE '%virtual%'
            ORDER BY a.appointment_date DESC, a.time_slot DESC
        """).fetchall()

    return render_template(
        "doctor_video_appointments.html",
        appointments=appointments
    )


# =========================================================
# PATIENT VIDEO APPOINTMENTS
# =========================================================

@app.route(
    "/patient/video-appointments",
    methods=["GET"],
    endpoint="patient_video_appointments"
)
@role_required("patient")
def patient_video_appointments():
    with db() as con:
        appointments = con.execute("""
            SELECT a.*,
                   u.name AS patient_name,
                   u.patient_code,
                   d.name AS doctor_name,
                   d.email AS doctor_email
            FROM appointments a
            JOIN users u ON u.id = a.patient_id
            LEFT JOIN users d ON d.id = a.doctor_id
            WHERE a.patient_id = ?
              AND (
                  LOWER(a.appointment_type) LIKE '%video%'
                  OR LOWER(a.appointment_type) LIKE '%online%'
                  OR LOWER(a.appointment_type) LIKE '%virtual%'
              )
            ORDER BY a.appointment_date DESC, a.time_slot DESC
        """, (session["user_id"],)).fetchall()

    return render_template(
        "patient_video_appointments.html",
        appointments=appointments
    )


# =========================================================
# CREATE ADDITIONAL DOCTOR ACCOUNT
# =========================================================

@app.route("/doctor/create-account", methods=["POST"])
@role_required("doctor")
def create_doctor_account():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    specialization = request.form.get("specialization", "").strip()
    qualification = request.form.get("qualification", "").strip()
    bio = request.form.get("bio", "").strip()
    experience_raw = request.form.get("experience_years", "").strip()
    fee_raw = request.form.get("consultation_fee", "499").strip()
    image = request.files.get("profile_image")

    if not name or not email or len(password) < 10:
        flash(
            "Enter a name, email and password of at least 10 characters.",
            "error"
        )
        return redirect(url_for("doctor_dashboard"))

    try:
        experience_years = int(experience_raw) if experience_raw else None
        consultation_fee = int(fee_raw)
    except ValueError:
        flash("Enter a valid experience and consultation fee.", "error")
        return redirect(url_for("doctor_dashboard"))

    if experience_years is not None and not 0 <= experience_years <= 80:
        flash("Experience must be between 0 and 80 years.", "error")
        return redirect(url_for("doctor_dashboard"))

    if not 0 <= consultation_fee <= 100000:
        flash("Enter a valid consultation fee.", "error")
        return redirect(url_for("doctor_dashboard"))

    image_filename = None
    image_path = None
    if image and image.filename:
        if not image.filename.rsplit(".", 1)[-1].lower() in {
            "png", "jpg", "jpeg", "webp"
        }:
            flash("Doctor photos must be PNG, JPG, JPEG or WEBP images.",
                  "error")
            return redirect(url_for("doctor_dashboard"))

        safe_name = secure_filename(image.filename)
        image_filename = (
            f"doctor_{secrets.token_hex(8)}_{safe_name}"
        )
        image_path = os.path.join(
            BASE_DIR, "static", "images", image_filename
        )
        image.save(image_path)

    try:
        with db() as con:
            cursor = con.execute("""
                INSERT INTO users (
                    name, email, phone, password_hash,
                    role, patient_code, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                name,
                email,
                "",
                generate_password_hash(password),
                "doctor",
                None,
                datetime.now().isoformat(timespec="seconds")
            ))

            con.execute("""
                INSERT INTO doctor_profiles (
                    user_id, name, specialization, experience_years,
                    bio, qualification, profile_image,
                    consultation_fee, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                cursor.lastrowid,
                name,
                specialization or "Ayurvedic Practitioner",
                experience_years,
                bio,
                qualification,
                image_filename,
                consultation_fee,
                datetime.now().isoformat(timespec="seconds")
            ))

        flash("Doctor account created successfully.", "success")

    except sqlite3.IntegrityError:
        if image_path and os.path.exists(image_path):
            os.remove(image_path)
        flash("That email is already registered.", "error")

    return redirect(url_for("doctor_dashboard"))


# =========================================================
# CONSULTATION BOOKING PROCESS
# =========================================================

def process_consultation_booking():
    appointment_type = request.form.get(
        "appointment_type", ""
    ).strip()

    if appointment_type not in CONSULTATION_TYPES:
        flash("Please select Online Video or In-Person Consultation.",
              "error")
        return redirect(url_for("book_consultation"))

    patient_name = session.get("name", "N/A")
    patient_email = session.get("email", "N/A")
    patient_phone = session.get("phone", "N/A")

    doctor_id_raw = request.form.get("doctor_id", "").strip()
    if not doctor_id_raw.isdigit():
        flash("Please select an available doctor.", "error")
        return render_template(
            "book_consultation.html",
            doctors=get_active_doctors(),
            min_date=date.today().isoformat()
        )

    doctor_id = int(doctor_id_raw)
    with db() as con:
        doctor = con.execute("""
            SELECT dp.user_id, dp.name AS doctor_name,
                   dp.consultation_fee, u.email AS doctor_email
            FROM doctor_profiles dp
            JOIN users u ON u.id = dp.user_id
            WHERE dp.user_id = ?
              AND dp.status = 'Active'
              AND dp.is_available = 1
        """, (doctor_id,)).fetchone()

    if not doctor:
        flash("Please select an available doctor.", "error")
        return render_template(
            "book_consultation.html",
            doctors=get_active_doctors(),
            min_date=date.today().isoformat()
        )

    price = (
        doctor["consultation_fee"]
        if appointment_type == "Online Video Consultation"
        else 1999
    )

    appointment_date = request.form.get(
        "appointment_date", ""
    ).strip()
    time_slot = request.form.get("time_slot", "").strip()
    complaints = request.form.get("complaints", "").strip()

    past_history = request.form.get("past_history", "").strip()
    current_drugs = request.form.get("current_drugs", "").strip()
    drug_allergies = request.form.get("drug_allergies", "").strip()
    associated = request.form.get(
        "associated_complaints", ""
    ).strip()
    appetite = request.form.get("appetite", "").strip()
    sleep = request.form.get("sleep", "").strip()
    constipation = request.form.get("constipation", "").strip()

    if not appointment_date or not time_slot or not complaints:
        flash("Enter your preferred date, time and present complaints.",
              "error")
        return render_template(
            "book_consultation.html",
            doctors=get_active_doctors(),
            min_date=date.today().isoformat()
        )

    try:
        appointment_start = parse_appointment_datetime(
            appointment_date, time_slot
        )
    except ValueError:
        flash("Enter a valid appointment date and time.", "error")
        return render_template(
            "book_consultation.html",
            doctors=get_active_doctors(),
            min_date=date.today().isoformat()
        )

    if appointment_start < datetime.now():
        flash("Please choose a future appointment date and time.", "error")
        return render_template(
            "book_consultation.html",
            doctors=get_active_doctors(),
            min_date=date.today().isoformat()
        )

    saved_files = []

    for uploaded_file in request.files.getlist("reports"):
        if not uploaded_file or not uploaded_file.filename:
            continue

        if not allowed_file(uploaded_file.filename):
            flash(
                "Reports must be PDF, PNG, JPG, JPEG or WEBP files.",
                "error"
            )
            return render_template(
                "book_consultation.html",
                doctors=get_active_doctors(),
                min_date=date.today().isoformat()
            )

        safe_name = secure_filename(uploaded_file.filename)
        stored_name = (
            f"{session['user_id']}_"
            f"{datetime.now().strftime('%Y%m%d%H%M%S%f')}_"
            f"{safe_name}"
        )

        uploaded_file.save(os.path.join(UPLOAD_DIR, stored_name))
        saved_files.append(stored_name)

    video_room = (
        make_video_room()
        if appointment_type == "Online Video Consultation"
        else None
    )

    try:
        with db() as con:
            con.execute("""\
                INSERT INTO appointments (
                    patient_id, doctor_id, appointment_type, appointment_date,
                    time_slot, price, complaints, past_history,
                    current_drugs, drug_allergies, associated_complaints,
                    appetite, sleep, constipation, reports,
                    video_room, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                session["user_id"],
                doctor_id,
                appointment_type,
                appointment_date,
                time_slot,
                price,
                complaints,
                past_history,
                current_drugs,
                drug_allergies,
                associated,
                appetite,
                sleep,
                constipation,
                "|".join(saved_files),
                video_room,
                datetime.now().isoformat(timespec="seconds")
            ))
    except Exception:
        for filename in saved_files:
            try:
                os.remove(os.path.join(UPLOAD_DIR, filename))
            except OSError:
                pass
        raise

    flash(
        "Appointment request submitted. Payment is pending clinic verification.",
        "success"
    )

    if telegram and appointment_type == "Online Video Consultation":
        appointment_data = {
            'patient_name': patient_name,
            'patient_code': session.get("patient_code", "N/A"),
            'patient_email': patient_email,
            'patient_phone': patient_phone,
            'doctor_name': doctor["doctor_name"],
            'doctor_email': doctor["doctor_email"],
            'appointment_type': appointment_type,
            'appointment_date': appointment_date,
            'time_slot': time_slot,
            'price': price,
            'status': "Requested"
        }

        telegram_message = telegram.format_appointment_notification(
            appointment_data
        )
        telegram.send_message(telegram_message)

    return redirect(url_for("patient_dashboard"))


@app.route("/consultation/book", methods=["GET", "POST"])
@role_required("patient")
def book_consultation():
    if request.method == "POST":
        return process_consultation_booking()

    return render_template(
        "book_consultation.html",
        doctors=get_active_doctors(),
        min_date=date.today().isoformat(),
        selected_doctor_id=request.args.get("doctor_id", "")
    )


# Compatibility alias for templates using url_for('video_book')
@app.route(
    "/video-book",
    methods=["GET", "POST"],
    endpoint="video_book"
)
@role_required("patient")
def video_book():
    if request.method == "POST":
        return process_consultation_booking()

    return render_template(
        "book_consultation.html",
        doctors=get_active_doctors(),
        min_date=date.today().isoformat(),
        selected_doctor_id=request.args.get("doctor_id", "")
    )


# =========================================================
# UPDATE APPOINTMENT, PAYMENT AND DOCTOR ASSIGNMENT
# =========================================================

@app.route(
    "/doctor/appointment/<int:appointment_id>/update",
    methods=["POST"]
)
@role_required("doctor")
def update_appointment(appointment_id):
    status = request.form.get("status", "Requested")
    payment_status = request.form.get("payment_status", "Pending")
    notes = request.form.get("doctor_notes", "").strip()
    doctor_id_raw = request.form.get("doctor_id", "").strip()

    if status not in APPOINTMENT_STATUSES:
        abort(400)

    if payment_status not in PAYMENT_STATUSES:
        abort(400)

    with db() as con:
        appointment = con.execute(
            "SELECT id FROM appointments WHERE id = ?",
            (appointment_id,)
        ).fetchone()

        if not appointment:
            abort(404)

        if doctor_id_raw:
            if not doctor_id_raw.isdigit():
                abort(400)

            doctor_id = int(doctor_id_raw)

            assigned = con.execute("""
                SELECT id FROM users
                WHERE id = ? AND role = 'doctor'
            """, (doctor_id,)).fetchone()

            if not assigned:
                flash("Please select a valid doctor.", "error")
                return redirect(url_for("doctor_dashboard"))
        else:
            doctor_id = session["user_id"]

        con.execute("""
            UPDATE appointments
            SET status = ?,
                payment_status = ?,
                doctor_notes = ?,
                doctor_id = ?
            WHERE id = ?
        """, (
            status, payment_status, notes, doctor_id, appointment_id
        ))

    flash("Appointment updated successfully.", "success")
    return redirect(url_for("doctor_dashboard"))


# =========================================================
# PATIENT MEDICAL RECORD
# =========================================================

@app.route("/doctor/patient/<int:patient_id>")
@role_required("doctor")
def patient_record(patient_id):
    with db() as con:
        patient = con.execute("""
            SELECT id, name, email, phone, created_at, patient_code
            FROM users
            WHERE id = ? AND role = 'patient'
        """, (patient_id,)).fetchone()

        if not patient:
            abort(404)

        appointments = con.execute("""
            SELECT * FROM appointments
            WHERE patient_id = ?
            ORDER BY id DESC
        """, (patient_id,)).fetchall()

    return render_template(
        "patient_record.html",
        patient=patient,
        appointments=appointments
    )


# =========================================================
# APPOINTMENT BILL PDF
# =========================================================

@app.route("/appointment/<int:appointment_id>/bill.pdf")
@login_required
def appointment_bill(appointment_id):
    with db() as con:
        row = con.execute("""
            SELECT a.*,
                   p.name AS patient_name,
                   p.email AS patient_email,
                   p.phone AS patient_phone,
                   p.patient_code,
                   d.name AS doctor_name
            FROM appointments a
            JOIN users p ON p.id = a.patient_id
            LEFT JOIN users d ON d.id = a.doctor_id
            WHERE a.id = ?
        """, (appointment_id,)).fetchone()

    if not row:
        abort(404)

    role = session.get("role")

    if role == "patient":
        if row["patient_id"] != session["user_id"]:
            abort(404)
    elif role != "doctor":
        abort(403)

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    y = height - 65

    pdf.setTitle(f"Ruthwikved Clinic Bill {appointment_id}")
    pdf.setFont("Helvetica-Bold", 20)
    pdf.drawString(55, y, "RUTHWIKVED CLINIC")

    y -= 25
    pdf.setFont("Helvetica", 10)
    pdf.drawString(
        55, y,
        "Integrated Ayurvedic Care | Consultation Receipt / Bill"
    )

    y -= 35
    pdf.setFont("Helvetica-Bold", 13)
    pdf.drawString(55, y, f"Bill No: RWC-B{appointment_id:06d}")

    y -= 25
    pdf.setFont("Helvetica", 11)

    lines = [
        f"Patient ID: {row['patient_code'] or 'Pending'}",
        f"Patient: {row['patient_name']}",
        f"Email: {row['patient_email']}",
        f"Phone: {row['patient_phone'] or 'Not provided'}",
        f"Doctor: {row['doctor_name'] or 'Clinic doctor'}",
        f"Appointment: {row['appointment_date']} at {row['time_slot']}",
        f"Service: {row['appointment_type']}",
        f"Appointment status: {row['status']}",
        f"Payment status: {row['payment_status']}",
        f"Amount: INR {row['price']}",
    ]

    for line in lines:
        pdf.drawString(55, y, line[:105])
        y -= 22

    y -= 15
    pdf.setFont("Helvetica-Oblique", 9)
    pdf.drawString(
        55, y,
        "This bill reflects the current booking and payment status."
    )
    y -= 18
    pdf.drawString(
        55, y,
        "It is not proof of payment unless marked Paid."
    )

    pdf.showPage()
    pdf.save()
    buffer.seek(0)

    return send_file(
        buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"Ruthwikved_Bill_{appointment_id}.pdf"
    )


# =========================================================
# VIDEO CONSULTATION
# =========================================================

@app.route("/appointment/<int:appointment_id>/video")
@login_required
def appointment_video(appointment_id):
    user_id = int(session["user_id"])
    role = session.get("role", "").lower()

    with db() as con:
        appointment = con.execute("""
            SELECT * FROM appointments WHERE id = ?
        """, (appointment_id,)).fetchone()

    if not appointment:
        abort(404)

    is_patient = (
        role == "patient"
        and appointment["patient_id"] == user_id
    )

    is_doctor = (
        role == "doctor"
        and appointment["doctor_id"] == user_id
    )

    if not (is_patient or is_doctor):
        abort(403)

    if appointment["appointment_type"] != "Online Video Consultation":
        abort(403, description="This is not an online video consultation.")

    if appointment["status"] != "Confirmed":
        abort(403, description="The appointment has not been confirmed.")

    if appointment["payment_status"] != "Paid":
        abort(403, description="Payment must be verified before joining.")

    try:
        start = parse_appointment_datetime(
            appointment["appointment_date"],
            appointment["time_slot"]
        )
    except ValueError:
        abort(500, description="Appointment date/time format is invalid.")

    end = start + timedelta(minutes=30)
    now = datetime.now()

    room = appointment["video_room"]

    if not room:
        room = make_video_room()
        with db() as con:
            con.execute("""
                UPDATE appointments SET video_room = ? WHERE id = ?
            """, (room, appointment_id))

    # Get doctor name
    with db() as con:
        doctor_info = con.execute("""
            SELECT name FROM users
            WHERE id = ? AND role = 'doctor'
        """, (appointment["doctor_id"],)).fetchone()

        doctor_name = doctor_info["name"] if doctor_info else "Doctor"

    return render_template(
        "video_room_v2.html",
        appointment=appointment,
        room_name=room,
        end=end,
        doc_name=doctor_name
    )


# =========================================================
# PATIENT REPORT DOWNLOADS
# =========================================================

@app.route("/reports/<path:filename>")
@login_required
def download_report(filename):
    safe_name = os.path.basename(filename)
    role = session.get("role")

    with db() as con:
        if role == "doctor":
            found = con.execute("""
                SELECT id FROM appointments
                WHERE '|' || COALESCE(reports, '') || '|'
                      LIKE ?
            """, (f"%|{safe_name}|%",)).fetchone()

        elif role == "patient":
            found = con.execute("""
                SELECT id FROM appointments
                WHERE patient_id = ?
                  AND '|' || COALESCE(reports, '') || '|'
                      LIKE ?
            """, (
                session["user_id"],
                f"%|{safe_name}|%"
            )).fetchone()

        else:
            abort(403)

    if not found:
        with db() as con:
            found = con.execute(
                "SELECT id FROM patient_files WHERE filename = ? AND (? = 'doctor' OR patient_id = ?)",
                (safe_name, role, session["user_id"])).fetchone()
    if not found:
        abort(404)

    return send_from_directory(
        UPLOAD_DIR,
        safe_name,
        as_attachment=True
    )


# =========================================================
# PATIENT QUESTIONS
# =========================================================

@app.route("/ask-question", methods=["GET", "POST"])
@role_required("patient")
def ask_question():
    if request.method == "POST":
        subject = request.form.get("subject", "").strip()
        question = request.form.get("question", "").strip()

        if subject and question:
            with db() as con:
                con.execute("""
                    INSERT INTO questions (
                        patient_id, subject, question, created_at
                    ) VALUES (?, ?, ?, ?)
                """, (
                    session["user_id"],
                    subject,
                    question,
                    datetime.now().isoformat(timespec="seconds")
                ))

            flash("Your question has been sent to the clinic.", "success")
            return redirect(url_for("patient_dashboard"))

        flash("Please enter a subject and question.", "error")

    return render_template("ask_question.html")


# =========================================================
# DOCTOR ANSWERS QUESTIONS
# =========================================================

@app.route(
    "/doctor/question/<int:question_id>/answer",
    methods=["POST"]
)
@role_required("doctor")
def answer_question(question_id):
    answer = request.form.get("answer", "").strip()

    if not answer:
        flash("Please enter a response.", "error")
        return redirect(url_for("doctor_dashboard"))

    with db() as con:
        question = con.execute(
            "SELECT id FROM questions WHERE id = ?",
            (question_id,)
        ).fetchone()

        if not question:
            abort(404)

        con.execute("""
            UPDATE questions
            SET answer = ?, status = 'Answered'
            WHERE id = ?
        """, (answer, question_id))

    flash("Response saved successfully.", "success")
    return redirect(url_for("doctor_dashboard"))


# =========================================================
# DOCTOR PROFILES
# =========================================================

@app.route("/doctors")
def doctors():
    with db() as con:
        doctors = con.execute("""
            SELECT dp.*, u.email, u.phone
            FROM doctor_profiles dp
            JOIN users u ON dp.user_id = u.id
            WHERE dp.status = 'Active' AND dp.is_available = 1
        """).fetchall()

    return render_template("doctors.html", doctors=doctors)

@app.route("/doctors/<int:doctor_id>")
def doctor_profile(doctor_id):
    with db() as con:
        doctor = con.execute("""
            SELECT dp.*, u.email, u.phone, u.name as user_name, u.patient_code
            FROM doctor_profiles dp
            JOIN users u ON dp.user_id = u.id
            WHERE dp.id = ?
              AND dp.status = 'Active'
              AND dp.is_available = 1
        """, (doctor_id,)).fetchone()

        if not doctor:
            abort(404)
        row = con.execute("SELECT * FROM profile_extra WHERE user_id = ?", (doctor["user_id"],)).fetchone()

    admin = os.environ.get("DOCTOR_EMAIL", "sridevi.madadi@ruthwikvedclinic.in").strip().lower()
    uid = session.get("user_id")
    return render_template(
        "doctor_profile.html",
        doctor=doctor,
        extra=dict(row) if row else {},
        current_user_id=uid,
        private=session.get("role") == "doctor" and (uid == doctor["user_id"] or session.get("email") == admin)
    )

# =========================================================
# DOCTOR SCHEDULING
# =========================================================

@app.route("/doctors/<int:doctor_id>/availability")
@role_required("doctor")
def doctor_availability(doctor_id):
    if session["user_id"] != doctor_id:
        abort(403)

    with db() as con:
        # Get doctor's schedules
        schedules = con.execute("""
            SELECT * FROM doctor_schedules
            WHERE doctor_id = ?
            ORDER BY workday
        """, (doctor_id,)).fetchall()

    return render_template("doctor_availability.html", schedules=schedules)

@app.route("/doctor/appointment/<int:appointment_id>/confirm", methods=["POST"])
@role_required("doctor")
def confirm_appointment(appointment_id):
    # Status already exists but we need to add proper confirmation logic
    status = request.form.get("status", "Confirmed")
    payment_status = request.form.get("payment_status", "Paid")
    notes = request.form.get("doctor_notes", "").strip()
    arrival_time = request.form.get("arrival_time", "")

    if status not in APPOINTMENT_STATUSES:
        abort(400)

    if payment_status not in PAYMENT_STATUSES:
        abort(400)

    with db() as con:
        con.execute("""
            UPDATE appointments
            SET status = ?,
                payment_status = ?,
                doctor_notes = ?,
                doctor_arrival = ?
            WHERE id = ? AND doctor_id = ?
        """, (status, payment_status, notes, arrival_time, appointment_id, session["user_id"]))

    flash("Appointment updated successfully.", "success")
    return redirect(url_for("doctor_dashboard"))

# =========================================================
# PUBLIC INFORMATION PAGES
# =========================================================

@app.route("/health-blog")
def health_blog():
    return render_template("health_blog.html")


@app.route("/find-doctor")
def find_doctor():
    return render_template("find_doctor.html")


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/plans")
def plans():
    return render_template("plans.html")


# =========================================================
# ERROR HANDLERS
# =========================================================

@app.errorhandler(403)
def forbidden(error):
    return render_template(
        "message.html",
        title="Access restricted",
        message=(
            "This page is available only to the appropriate account type."
        )
    ), 403


@app.errorhandler(404)
def not_found(error):
    return render_template(
        "message.html",
        title="Page not found",
        message="The requested page or record could not be found."
    ), 404


@app.errorhandler(413)
def too_large(error):
    return render_template(
        "message.html",
        title="File too large",
        message="Each request must be no larger than 12 MB."
    ), 413


# =========================================================
# START APPLICATION
# =========================================================

init_db()
from features import register_features
register_features(app, db, role_required, UPLOAD_DIR, allowed_file)
from booking import register_booking
register_booking(app, db, role_required, parse_appointment_datetime)
from workspace import register_workspace
register_workspace(app, db, parse_appointment_datetime, UPLOAD_DIR)
from trash import register_trash
register_trash(app, db)
seed_vijaya_rani()
seed_madhavi()
from admin import register_admin
register_admin(app, db)
from records import register_records
register_records(app, db, UPLOAD_DIR)

if __name__ == "__main__":
    app.run(debug=True)
