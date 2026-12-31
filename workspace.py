"""Doctor and patient workspace: dashboard, messages, edit profile and Google Meet links."""
import io, json, logging, os, re, secrets, urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timedelta
from flask import (request, session, redirect, url_for, flash, render_template,
                   send_from_directory, abort, jsonify)

log = logging.getLogger(__name__)
VIDEO = "Online Video Consultation"
MEET_RE = re.compile(r"^https://meet\.google\.com/[A-Za-z0-9_\-/?=&.]{3,120}$")
PHONE_RE = re.compile(r"^\+?\d{10,14}$")
PHOTO_TYPES = ("jpg", "jpeg", "png", "webp")
GENDERS = ("Female", "Male", "Other")


# ---------------------------------------------------------------- Google Meet
def meet_configured():
    return all(os.environ.get(k) for k in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REFRESH_TOKEN"))


def create_meet_link(start, summary, guests, minutes=30, description=""):
    """Create a Google Calendar event with a new Meet room and return the Meet link.

    Returns None when Google is not set up in .env. Raises on API errors.
    The guests are invited, so Google also emails them the calendar invite.
    """
    if not meet_configured():
        return None

    def post(url, data, headers):
        req = urllib.request.Request(url, data, headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            log.error("Google API %s returned %s: %s", url.split("?")[0], e.code, e.read()[:400])
            raise

    token = post("https://oauth2.googleapis.com/token", urllib.parse.urlencode({
        "client_id": os.environ["GOOGLE_CLIENT_ID"], "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode(), {})["access_token"]
    when = lambda t: {"dateTime": t.isoformat(), "timeZone": "Asia/Kolkata"}
    event = {
        "summary": summary, "description": description,
        "start": when(start), "end": when(start + timedelta(minutes=minutes)),
        "attendees": [{"email": g} for g in dict.fromkeys(g for g in guests if g)],
        "guestsCanModify": False, "guestsCanInviteOthers": False,
        "conferenceData": {"createRequest": {"requestId": secrets.token_hex(8),
                                             "conferenceSolutionKey": {"type": "hangoutsMeet"}}},
    }
    result = post("https://www.googleapis.com/calendar/v3/calendars/primary/events?conferenceDataVersion=1&sendUpdates=all",
                  json.dumps(event).encode(), {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    link = result.get("hangoutLink")
    if not link:
        for ep in result.get("conferenceData", {}).get("entryPoints", []):
            if ep.get("entryPointType") == "video":
                link = ep.get("uri")
    return link


# ------------------------------------------------------------------ helpers
def initials(name):
    parts = [p for p in re.split(r"\s+", (name or "").replace(".", " ").strip()) if p and p.lower() != "dr"]
    return ("".join(p[0] for p in parts[:2]) or "?").upper()


def when_label(raw):
    """Show a stored message time as '3:05 PM' today or '16 Dec, 3:05 PM' otherwise. Old rows keep their text."""
    try:
        t = datetime.fromisoformat(raw)
    except (TypeError, ValueError):
        return raw or ""
    clock = t.strftime("%I:%M %p").lstrip("0")
    return clock if t.date() == date.today() else f"{t.day} {t.strftime('%b')}, {clock}"


def clean_photo(file_storage):
    """Validate an uploaded image, fix its rotation, crop it square and return JPEG bytes."""
    from PIL import Image, ImageOps
    Image.open(file_storage.stream).verify()
    file_storage.stream.seek(0)
    img = ImageOps.exif_transpose(Image.open(file_storage.stream)).convert("RGB")
    img = ImageOps.fit(img, (600, 600), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88, optimize=True)
    return out.getvalue()


def register_workspace(app, db, parse_dt, UPLOAD_DIR):
    with db() as con:
        con.execute("CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, sender INTEGER, receiver INTEGER, body TEXT, created_at TEXT, seen INTEGER DEFAULT 0)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_messages_pair ON messages (sender, receiver)")
        con.execute("CREATE TABLE IF NOT EXISTS profile_extra (user_id INTEGER PRIMARY KEY, dob TEXT, gender TEXT, address TEXT, photo TEXT, meet_link TEXT)")
        if "meet_link" not in [r[1] for r in con.execute("PRAGMA table_info(appointments)")]:
            con.execute("ALTER TABLE appointments ADD COLUMN meet_link TEXT")
        con.execute("UPDATE users SET name=(SELECT name FROM doctor_profiles WHERE user_id=users.id) WHERE role='doctor' AND id IN (SELECT user_id FROM doctor_profiles)")

    def me():
        if session.get("role") not in ("doctor", "patient"):
            abort(403)
        return session["user_id"], session["role"]

    def safe_next(default):
        nxt = request.form.get("next", "")
        return nxt if nxt.startswith("/") and not nxt.startswith("//") and "\\" not in nxt else default

    def contacts(uid, role):
        mine, other = ("doctor_id", "patient_id") if role == "doctor" else ("patient_id", "doctor_id")
        with db() as con:
            return con.execute(f"SELECT DISTINCT u.id, u.name, u.patient_code, u.role FROM appointments a JOIN users u ON u.id=a.{other} WHERE a.{mine}=? ORDER BY u.name", (uid,)).fetchall()

    def chat_contacts(uid, role):
        with db() as con:
            if role == "doctor":
                return con.execute("SELECT id, name, patient_code, role FROM users WHERE role='patient' OR (id!=? AND id IN (SELECT user_id FROM doctor_profiles WHERE status='Active')) ORDER BY name", (uid,)).fetchall()
            return con.execute("SELECT u.id, u.name, u.patient_code, u.role FROM users u JOIN doctor_profiles p ON p.user_id=u.id WHERE p.status='Active' ORDER BY u.name").fetchall()

    def photo_src(uid):
        with db() as con:
            d = con.execute("SELECT profile_image FROM doctor_profiles WHERE user_id=?", (uid,)).fetchone()
            x = con.execute("SELECT photo FROM profile_extra WHERE user_id=?", (uid,)).fetchone()
        if d and d["profile_image"]:
            return url_for("static", filename="images/" + d["profile_image"])
        if x and x["photo"]:
            return url_for("my_photo", v=x["photo"])
        return None

    def count_unread(uid):
        with db() as con:
            return con.execute("SELECT COUNT(*) FROM messages WHERE receiver=? AND seen=0", (uid,)).fetchone()[0]

    # ------------------------------------------------------- template context
    @app.context_processor
    def portal_context():
        uid, role = session.get("user_id"), session.get("role")
        if not uid or role not in ("doctor", "patient"):
            return {}
        with db() as con:
            d = con.execute("SELECT specialization FROM doctor_profiles WHERE user_id=?", (uid,)).fetchone()
            u = con.execute("SELECT name, patient_code FROM users WHERE id=?", (uid,)).fetchone()
        name = u["name"] if u else session.get("name", "")
        sub = (d and d["specialization"]) or ("Doctor" if role == "doctor" else (u and u["patient_code"]) or "Patient")
        return {"unread": count_unread(uid), "me_card": {"name": name, "sub": sub, "src": photo_src(uid), "initial": initials(name)},
                "meet_auto": meet_configured()}

    # ------------------------------------------------------------ meet links
    def ensure_meet_link(aid, force=False):
        """Create and store a Meet link once an online appointment is confirmed AND paid.

        The invite email goes out only then, so patients cannot skip the payment step.
        Returns (link, problem). problem is None, 'not_ready', 'not_configured' or 'failed'.
        """
        with db() as con:
            a = con.execute("SELECT a.*, p.email AS patient_email, p.name AS patient_name, d.email AS doctor_email, d.name AS doctor_name "
                            "FROM appointments a JOIN users p ON p.id=a.patient_id LEFT JOIN users d ON d.id=a.doctor_id WHERE a.id=?", (aid,)).fetchone()
            length = a and con.execute("SELECT length FROM doctor_hours WHERE doctor_id=?", (a["doctor_id"],)).fetchone()
        if not a or a["appointment_type"] != VIDEO or a["status"] != "Confirmed" or a["payment_status"] != "Paid":
            return None, "not_ready"
        if a["meet_link"] and not force:
            return a["meet_link"], None
        if not meet_configured():
            return None, "not_configured"
        try:
            start = parse_dt(a["appointment_date"], a["time_slot"])
            link = create_meet_link(start, f"Ruthwikved consultation: {a['patient_name']} with {a['doctor_name']}",
                                    [a["patient_email"], a["doctor_email"]], length["length"] if length else 30,
                                    "Online consultation booked through Ruthwikved Clinic.")
        except Exception:
            app.logger.exception("Google Meet link failed for appointment %s", aid)
            return None, "failed"
        if not link:
            return None, "failed"
        with db() as con:
            con.execute("UPDATE appointments SET meet_link=? WHERE id=?", (link, aid))
        return link, None

    @app.before_request
    def intercept():
        role, uid = session.get("role"), session.get("user_id")
        if request.endpoint == f"{role}_dashboard" and not request.args.get("full"):
            return dashboard(uid, role)
        if request.endpoint == "appointment_video" and role in ("doctor", "patient"):
            aid = request.view_args["appointment_id"]
            with db() as con:
                a = con.execute(f"SELECT * FROM appointments WHERE id=? AND {role}_id=? AND status='Confirmed' AND payment_status='Paid' AND appointment_type=?", (aid, uid, VIDEO)).fetchone()
                p = a and con.execute("SELECT meet_link FROM profile_extra WHERE user_id=?", (a["doctor_id"],)).fetchone()
                length = a and con.execute("SELECT length FROM doctor_hours WHERE doctor_id=?", (a["doctor_id"],)).fetchone()
            if not a:
                return None
            try:
                start = parse_dt(a["appointment_date"], a["time_slot"])
            except ValueError:
                return None
            minutes = (length["length"] if length else 30) + 30
            if not start - timedelta(minutes=10) <= datetime.now() <= start + timedelta(minutes=minutes):
                return None  # the built-in page explains when the call opens
            link = a["meet_link"] or ensure_meet_link(aid)[0] or (p and p["meet_link"])
            return None  # built-in call, so it can be recorded

    @app.after_request
    def add_meet(response):
        if request.endpoint in ("act_on_appointment", "update_appointment", "confirm_appointment") \
                and session.get("role") == "doctor" and response.status_code == 302:
            args = request.view_args or {}
            aid = args.get("aid") or args.get("appointment_id")
            if aid and ensure_meet_link(aid)[1] == "failed":
                flash("Google Meet link could not be created. Use Create Meet link in the appointment menu to try again; the built-in video call works meanwhile.", "error")
        return response

    @app.route("/appointments/<int:aid>/meet", methods=["POST"])
    def create_meet(aid):
        uid, role = me()
        if role != "doctor":
            abort(403)
        with db() as con:
            owned = con.execute("SELECT 1 FROM appointments WHERE id=? AND doctor_id=?", (aid, uid)).fetchone()
        if not owned:
            abort(404)
        problem = ensure_meet_link(aid)[1]
        flash({None: "Google Meet link is ready.",
               "not_ready": "A Meet link is created once the video appointment is accepted and marked paid.",
               "not_configured": "Google Meet is not connected yet. See GOOGLE_MEET_SETUP.md.",
               "failed": "Google could not create the Meet link. Please try again in a minute."}[problem],
              "error" if problem else "success")
        return redirect(safe_next(url_for("doctor_dashboard")))

    # ------------------------------------------------------------- dashboard
    def build_rows(uid, role, history=False):
        mine, other = ("doctor_id", "patient_id") if role == "doctor" else ("patient_id", "doctor_id")
        today = "" if history else date.today().isoformat()
        with db() as con:
            rows = con.execute(f"SELECT a.*, u.id AS other_id, u.name AS other, p.patient_code FROM appointments a "
                               f"JOIN users u ON u.id=a.{other} JOIN users p ON p.id=a.patient_id "
                               f"WHERE a.{mine}=? AND a.appointment_date>=? AND a.status!='Cancelled' "
                               f"ORDER BY a.appointment_date, a.time_slot", (uid, today)).fetchall()
            lengths = {r["doctor_id"]: r["length"] for r in con.execute("SELECT doctor_id, length FROM doctor_hours")}
        out, now = [], datetime.now()
        fmt = lambda t: t.strftime("%I:%M %p").lstrip("0")
        for r in rows:
            a = dict(r)
            a["initial"] = initials(a["other"])
            a["video"] = a["appointment_type"] == VIDEO
            a["programme"] = "Video consultation" if a["video"] else "Clinic visit"
            a["status_label"] = "Scheduled" if a["status"] == "Confirmed" else a["status"]
            a["status_tone"] = {"Confirmed": "ok", "Requested": "warn", "Completed": "info"}.get(a["status"], "muted")
            a["unpaid"] = a["payment_status"] == "Pending" and a["status"] != "Completed"
            try:
                start = parse_dt(a["appointment_date"], a["time_slot"])
                end = start + timedelta(minutes=lengths.get(a["doctor_id"], 30))
                a["time_label"] = f"{fmt(start)} - {fmt(end)}"
                a["day_label"] = f"{start.day} {start.strftime('%b %Y')}"
                a["opens_at"] = fmt(start - timedelta(minutes=10))
                a["open_now"] = start - timedelta(minutes=10) <= now <= end + timedelta(minutes=30)
            except ValueError:
                a.update(time_label=a["time_slot"] or "-", day_label=a["appointment_date"], opens_at="", open_now=True)
            ready = a["video"] and a["status"] == "Confirmed" and a["payment_status"] == "Paid"
            a["join_ready"] = ready
            a["open_now"] = a["open_now"] or ready
            a["meet_text"] = re.sub(r"^https://", "", a["meet_link"]) if a["meet_link"] and ready else None
            a["meeting_note"] = ("" if not a["video"] else "Waiting for acceptance" if a["status"] == "Requested"
                                 else "Waiting for payment" if a["payment_status"] != "Paid" and a["status"] == "Confirmed" else "")
            out.append(a)
        return out

    def dashboard(uid, role):
        today = date.today().isoformat()
        rows = build_rows(uid, role)
        todays = [r for r in rows if r["appointment_date"] == today and r["status"] != "Completed"]
        later = [r for r in rows if r["appointment_date"] > today and r["status"] != "Completed"]
        people = contacts(uid, role)
        every = build_rows(uid, role, history=True)
        pending = [r for r in every if r["status"] in ("Requested", "Confirmed")]
        done = [r for r in every if r["status"] == "Completed"][::-1]
        files = []
        if role == "patient":
            with db() as con:
                found = [(r["filename"], r["created_at"][:10]) for r in con.execute("SELECT filename, created_at FROM patient_files WHERE patient_id=? ORDER BY id DESC", (uid,))]
                for r in con.execute("SELECT reports, created_at FROM appointments WHERE patient_id=? AND COALESCE(reports,'')!='' ORDER BY id DESC", (uid,)):
                    found += [(n, r["created_at"][:10]) for n in r["reports"].split("|") if n]
            # stored names start with patient id and a timestamp
            files = [{"filename": n, "date": d, "label": re.sub(r"^\d+_[0-9a-f]+_", "", n)} for n, d in found]
        if role == "doctor":
            cutoff = (date.today() - timedelta(days=90)).isoformat()
            gap = (date.today() - timedelta(days=14)).isoformat()
            with db() as con:
                active = con.execute("SELECT COUNT(DISTINCT patient_id) FROM appointments WHERE doctor_id=? AND status!='Cancelled' AND appointment_date>=?", (uid, cutoff)).fetchone()[0]
                last = con.execute("SELECT patient_id, MAX(appointment_date) AS d FROM appointments WHERE doctor_id=? AND status IN ('Confirmed','Completed') GROUP BY patient_id", (uid,)).fetchall()
                booked = {r[0] for r in con.execute("SELECT patient_id FROM appointments WHERE doctor_id=? AND status!='Cancelled' AND appointment_date>=?", (uid, today))}
            follow = sum(1 for r in last if r["d"] <= gap and r["patient_id"] not in booked)
            stats = [("Today's consultations", len(todays), "calendar"), ("Active patients", active, "users"),
                     ("Pending follow-ups", follow, "clock"), ("Unread messages", count_unread(uid), "message")]
        else:
            stats = [("Today's consultations", len(todays), "calendar"), ("My doctors", len(people), "users"),
                     ("Upcoming", len(later), "clock"), ("Unread messages", count_unread(uid), "message")]
        return render_template("workspace.html", inline_header=True, today_iso=date.today().isoformat(), view="dashboard", pending=pending, done=done, files=files, stats=stats, todays=todays, later=later, role=role,
                               requests=sum(r["status"] == "Requested" for r in rows))

    # -------------------------------------------------------------- messages
    def thread_json(m, uid):
        return {"id": m["id"], "mine": m["sender"] == uid, "body": m["body"], "time": when_label(m["created_at"])}

    @app.route("/messages", methods=["GET", "POST"])
    def messages():
        uid, role = me()
        people = chat_contacts(uid, role)
        other = request.args.get("with", type=int)
        if other and other not in [p["id"] for p in people]:
            abort(403)
        wants_json = request.headers.get("X-Requested-With") == "fetch"
        if request.method == "POST":
            body = request.form.get("body", "").strip()[:2000]
            if not (other and body):
                return (jsonify(ok=False), 400) if wants_json else redirect(url_for("messages", **{"with": other}))
            with db() as con:
                cur = con.execute("INSERT INTO messages (sender,receiver,body,created_at) VALUES (?,?,?,?)", (uid, other, body, datetime.now().isoformat(timespec="seconds")))
                m = con.execute("SELECT * FROM messages WHERE id=?", (cur.lastrowid,)).fetchone()
            return jsonify(ok=True, message=thread_json(m, uid)) if wants_json else redirect(url_for("messages", **{"with": other}))
        cards = []
        with db() as con:
            if other:
                con.execute("UPDATE messages SET seen=1 WHERE receiver=? AND sender=?", (uid, other))
            for p in people:
                last = con.execute("SELECT * FROM messages WHERE (sender=? AND receiver=?) OR (sender=? AND receiver=?) ORDER BY id DESC LIMIT 1", (uid, p["id"], p["id"], uid)).fetchone()
                n = con.execute("SELECT COUNT(*) FROM messages WHERE receiver=? AND sender=? AND seen=0", (uid, p["id"])).fetchone()[0]
                sub = "Doctor" if p["role"] == "doctor" else f"Patient {p['patient_code'] or ''}".strip()
                cards.append({"id": p["id"], "name": p["name"], "sub": sub, "initial": initials(p["name"]),
                              "preview": (("You: " if last["sender"] == uid else "") + last["body"]) if last else f"{sub} \u00b7 no messages yet",
                              "time": when_label(last["created_at"]) if last else "", "unread": n, "order": last["id"] if last else 0})
            thread, last_id = [], 0
            if other:
                thread = [thread_json(m, uid) for m in con.execute("SELECT * FROM messages WHERE (sender=? AND receiver=?) OR (sender=? AND receiver=?) ORDER BY id", (uid, other, other, uid))]
                last_id = thread[-1]["id"] if thread else 0
        cards.sort(key=lambda c: (-c["order"], c["name"].lower()))
        current = next((c for c in cards if c["id"] == other), None)
        return render_template("workspace.html", inline_header=True, today_iso=date.today().isoformat(), view="messages", cards=cards, other=other, current=current, thread=thread, last_id=last_id, role=role)

    @app.route("/messages/poll")
    def messages_poll():
        uid, role = me()
        other, after = request.args.get("with", type=int), request.args.get("after", 0, type=int)
        out = []
        if other and other in [p["id"] for p in chat_contacts(uid, role)]:
            with db() as con:
                con.execute("UPDATE messages SET seen=1 WHERE receiver=? AND sender=? AND id>?", (uid, other, after))
                out = [thread_json(m, uid) for m in con.execute("SELECT * FROM messages WHERE id>? AND ((sender=? AND receiver=?) OR (sender=? AND receiver=?)) ORDER BY id", (after, uid, other, other, uid))]
        return jsonify(messages=out, unread=count_unread(uid))

    # --------------------------------------------------------------- profile
    def validate_profile(role):
        keys = ("name", "dob", "phone", "gender", "address", "specialization", "qualification", "experience_years", "bio", "clinic_address", "meet_link")
        v = {k: request.form.get(k, "").strip() for k in keys}
        errors = {}
        v["phone"] = re.sub(r"[\s\-()]", "", v["phone"])
        if not 2 <= len(v["name"]) <= 80:
            errors["name"] = "Enter your full name (2 to 80 characters)."
        try:
            born = datetime.strptime(v["dob"], "%Y-%m-%d").date()
            if not date(1900, 1, 1) <= born <= date.today():
                raise ValueError
        except ValueError:
            errors["dob"] = "Choose a valid date of birth."
        if not PHONE_RE.match(v["phone"]):
            errors["phone"] = "Enter a phone number with 10 to 14 digits."
        if v["gender"] and v["gender"] not in GENDERS:
            errors["gender"] = "Choose one of the listed options."
        if len(v["address"]) > 300:
            errors["address"] = "Keep the address under 300 characters."
        if role == "doctor":
            if v["experience_years"] and not (v["experience_years"].isdigit() and int(v["experience_years"]) <= 70):
                errors["experience_years"] = "Enter years as a number from 0 to 70."
            for k, n in (("specialization", 120), ("qualification", 160), ("clinic_address", 300), ("bio", 1500)):
                if len(v[k]) > n:
                    errors[k] = f"Keep this under {n} characters."
            if v["meet_link"] and not MEET_RE.match(v["meet_link"]):
                errors["meet_link"] = "Paste a link that starts with https://meet.google.com/"
        pic = request.files.get("photo")
        if pic and pic.filename:
            if pic.filename.rsplit(".", 1)[-1].lower() not in PHOTO_TYPES:
                errors["photo"] = "Use a JPG, PNG or WEBP photo."
            else:
                pic.stream.seek(0, 2)
                size = pic.stream.tell()
                pic.stream.seek(0)
                if size > 6 * 1024 * 1024:
                    errors["photo"] = "Photo must be smaller than 6 MB."
        return v, errors

    @app.route("/profile", methods=["GET", "POST"])
    def edit_profile():
        uid, role = me()
        with db() as con:
            user = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
            extra = dict(con.execute("SELECT * FROM profile_extra WHERE user_id=?", (uid,)).fetchone() or {})
            doc = dict(con.execute("SELECT * FROM doctor_profiles WHERE user_id=?", (uid,)).fetchone() or {}) if role == "doctor" else {}
        form = {"name": user["name"], "phone": user["phone"], "dob": extra.get("dob"), "gender": extra.get("gender"),
                "address": extra.get("address"), "meet_link": extra.get("meet_link"),
                **{k: doc.get(k) for k in ("specialization", "qualification", "experience_years", "bio", "clinic_address")}}
        errors = {}
        if request.method == "POST":
            form, errors = validate_profile(role)
            pic, data = request.files.get("photo"), None
            has_new_photo = bool(pic and pic.filename)
            if not errors and has_new_photo:
                try:
                    data = clean_photo(pic)
                except Exception:
                    errors["photo"] = "That file is not a readable image. Try another photo."
            if not errors:
                photo, old_photo, folder = extra.get("photo"), extra.get("photo"), None
                if has_new_photo:
                    photo = f"profile-{uid}-{secrets.token_hex(4)}.jpg"
                    folder = os.path.join(app.static_folder, "images") if role == "doctor" else UPLOAD_DIR
                    with open(os.path.join(folder, photo), "wb") as fh:
                        fh.write(data)
                with db() as con:
                    con.execute("UPDATE users SET name=?, phone=? WHERE id=?", (form["name"], form["phone"], uid))
                    con.execute("INSERT OR REPLACE INTO profile_extra (user_id,dob,gender,address,photo,meet_link) VALUES (?,?,?,?,?,?)",
                                (uid, form["dob"], form["gender"], form["address"], photo, form["meet_link"] if role == "doctor" else None))
                    if role == "doctor":
                        con.execute("UPDATE doctor_profiles SET name=?, phone=?, specialization=?, qualification=?, experience_years=?, bio=?, clinic_address=?, profile_image=COALESCE(?, profile_image) WHERE user_id=?",
                                    (form["name"], form["phone"], form["specialization"], form["qualification"],
                                     int(form["experience_years"]) if form["experience_years"] else None, form["bio"], form["clinic_address"],
                                     photo if has_new_photo else None, uid))
                if has_new_photo and old_photo and old_photo.startswith(f"profile-{uid}-"):
                    try:
                        os.remove(os.path.join(folder, old_photo))  # only our own earlier uploads, never the site's original images
                    except OSError:
                        pass
                session.update(name=form["name"], phone=form["phone"])
                flash("Profile updated.", "success")
                return redirect(url_for("edit_profile"))
        return render_template("workspace.html", inline_header=True, today_iso=date.today().isoformat(), view="profile", user=user, form=form, errors=errors, role=role,
                               src=photo_src(uid), initial=initials(form.get("name") or user["name"]))

    @app.route("/profile/photo")
    def my_photo():
        uid, _ = me()
        with db() as con:
            row = con.execute("SELECT photo FROM profile_extra WHERE user_id=?", (uid,)).fetchone()
        if not row or not row["photo"]:
            abort(404)
        resp = send_from_directory(UPLOAD_DIR, row["photo"])
        resp.headers["Cache-Control"] = "private, max-age=86400"
        return resp
