import io, os, re, secrets
from datetime import datetime
from flask import request, session, redirect, url_for, flash, render_template, send_file, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

CATEGORIES = ["Ayurveda article", "Diet & nutrition", "Yoga", "Daily routine", "Women's health", "Joint care", "Other"]

def register_features(app, db, role_required, UPLOAD_DIR, allowed_file):
    app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024
    hub_dir = os.path.join(app.static_folder, "hub")
    os.makedirs(hub_dir, exist_ok=True)
    with db() as con:
        con.execute("CREATE TABLE IF NOT EXISTS patient_files (id INTEGER PRIMARY KEY, patient_id INTEGER, filename TEXT, created_at TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS hub_posts (id INTEGER PRIMARY KEY, doctor_id INTEGER, title TEXT, category TEXT, body TEXT, filename TEXT, youtube TEXT, created_at TEXT)")

    with db() as con:
        con.execute("CREATE TABLE IF NOT EXISTS report_required (patient_id INTEGER PRIMARY KEY)")

    def now():
        return datetime.now().isoformat(timespec="seconds")

    def save_uploads(field):
        files = [f for f in request.files.getlist(field) if f and f.filename]
        if not all(allowed_file(f.filename) for f in files):
            flash("Reports must be PDF, PNG, JPG, JPEG or WEBP files.", "error")
            return []
        names = []
        for f in files:
            name = f"{session['user_id']}_{secrets.token_hex(6)}_{secure_filename(f.filename)}"
            f.save(os.path.join(UPLOAD_DIR, name))
            names.append(name)
        return names

    def mine(uid):
        with db() as con:
            return [r["filename"] for r in con.execute("SELECT filename FROM patient_files WHERE patient_id=? ORDER BY id", (uid,))]

    def needs_report(uid):
        with db() as con:
            return con.execute("SELECT 1 FROM report_required WHERE patient_id=?", (uid,)).fetchone() is not None

    @app.before_request
    def reports_first():
        if session.get("role") == "patient" and request.endpoint in ("patient_dashboard", "book_consultation", "video_book") and needs_report(session["user_id"]):
            flash("Please upload your health reports to continue.", "error")
            return redirect(url_for("my_reports"))

    @app.context_processor
    def hub():
        if request.endpoint != "health_blog":
            return {}
        with db() as con:
            return {"posts": con.execute("SELECT h.*, u.name AS author FROM hub_posts h JOIN users u ON u.id=h.doctor_id ORDER BY h.id DESC").fetchall()}

    @app.route("/patient/reports", methods=["GET", "POST"])
    @role_required("patient")
    def my_reports():
        uid = session["user_id"]
        if request.method == "POST":
            names = save_uploads("files")
            appt = request.form.get("appointment_id")
            with db() as con:
                if names and appt:
                    row = con.execute("SELECT reports FROM appointments WHERE id=? AND patient_id=?", (appt, uid)).fetchone()
                    if not row:
                        abort(404)
                    con.execute("UPDATE appointments SET reports=? WHERE id=?", ("|".join(filter(None, [row["reports"], *names])), appt))
                elif names:
                    con.executemany("INSERT INTO patient_files (patient_id, filename, created_at) VALUES (?,?,?)", [(uid, n, now()) for n in names])
                    con.execute("DELETE FROM report_required WHERE patient_id=?", (uid,))
            if names:
                flash("Files uploaded.", "success")
                return redirect(url_for("my_reports" if appt else "patient_dashboard"))
        with db() as con:
            appts = con.execute("SELECT * FROM appointments WHERE patient_id=? ORDER BY id DESC", (uid,)).fetchall()
        return render_template("portal.html", view="reports", required=needs_report(uid), files=mine(uid), appts=appts)

    @app.route("/doctor/records")
    @role_required("doctor")
    def doctor_records():
        with db() as con:
            appts = con.execute("SELECT a.*, u.name AS patient FROM appointments a JOIN users u ON u.id=a.patient_id WHERE a.doctor_id=? ORDER BY a.id DESC", (session["user_id"],)).fetchall()
            earlier = {}
            for a in appts:
                rows = con.execute("SELECT reports FROM appointments WHERE patient_id=? AND id<?", (a["patient_id"], a["id"])).fetchall()
                earlier[a["id"]] = mine(a["patient_id"]) + [f for r in rows for f in (r["reports"] or "").split("|") if f]
        return render_template("portal.html", view="records", appts=appts, earlier=earlier)

    @app.route("/doctor/bookings.xlsx")
    @role_required("doctor")
    def bookings_excel():
        from openpyxl import Workbook
        cols = ["id", "patient", "email", "phone", "appointment_type", "appointment_date", "time_slot", "price", "payment_status", "status", "complaints", "past_history", "current_drugs", "drug_allergies", "associated_complaints", "appetite", "sleep", "constipation", "reports", "created_at"]
        with db() as con:
            rows = con.execute("SELECT a.*, u.name AS patient, u.email, u.phone FROM appointments a JOIN users u ON u.id=a.patient_id WHERE a.doctor_id=? ORDER BY a.id", (session["user_id"],)).fetchall()
        wb = Workbook()
        ws = wb.active
        ws.title = "Bookings"
        ws.append([c.replace("_", " ").title() for c in cols])
        for r in rows:
            ws.append([r[c] for c in cols])
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str):
                    cell.data_type = "s"  # patient text must never run as a formula
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = 22
        out = io.BytesIO()
        wb.save(out)
        out.seek(0)
        return send_file(out, as_attachment=True, download_name="bookings.xlsx")

    @app.route("/doctor/hub", methods=["GET", "POST"])
    @role_required("doctor")
    def doctor_hub():
        uid = session["user_id"]
        if request.method == "POST":
            form = request.form
            if form.get("delete"):
                with db() as con:
                    con.execute("DELETE FROM hub_posts WHERE id=? AND doctor_id=?", (form["delete"], uid))
                return redirect(url_for("doctor_hub"))
            f, name = request.files.get("file"), None
            link = form.get("youtube", "").strip()
            yt = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([\w-]{11})", link)
            ext = f.filename.rsplit(".", 1)[-1].lower() if f and f.filename else ""
            if not form.get("title", "").strip() or form.get("category") not in CATEGORIES:
                flash("Add a title and choose the article type.", "error")
            elif ext and ext not in ("mp4", "webm", "pdf"):
                flash("Upload an MP4, WEBM or PDF file.", "error")
            elif link and not yt:
                flash("That YouTube link is not valid.", "error")
            else:
                if ext:
                    name = f"{secrets.token_hex(8)}.{ext}"
                    f.save(os.path.join(hub_dir, name))
                with db() as con:
                    con.execute("INSERT INTO hub_posts (doctor_id,title,category,body,filename,youtube,created_at) VALUES (?,?,?,?,?,?,?)",
                                (uid, form["title"].strip(), form["category"], form.get("body", "").strip(), name, yt[1] if yt else None, now()))
                flash("Published in AyurAura Knowledge Hub.", "success")
                return redirect(url_for("health_blog"))
        with db() as con:
            posts = con.execute("SELECT * FROM hub_posts WHERE doctor_id=? ORDER BY id DESC", (uid,)).fetchall()
        return render_template("portal.html", view="hub", posts=posts, categories=CATEGORIES)

    @app.route("/account/password", methods=["GET", "POST"])
    @role_required("doctor")
    def change_password():
        if request.method == "POST":
            old, new, again = (request.form.get(k, "") for k in ("old", "new", "again"))
            with db() as con:
                user = con.execute("SELECT password_hash FROM users WHERE id=?", (session["user_id"],)).fetchone()
                if not check_password_hash(user["password_hash"], old):
                    flash("Current password is wrong.", "error")
                elif len(new) < 10 or new != again:
                    flash("New passwords must match and have at least 10 characters.", "error")
                else:
                    con.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(new), session["user_id"]))
                    flash("Password changed.", "success")
                    return redirect(url_for("doctor_dashboard"))
        return render_template("portal.html", view="password")
