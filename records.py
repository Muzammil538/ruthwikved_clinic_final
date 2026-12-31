"""Call recordings, automatic login history and the admin records page."""
import os, re
from datetime import datetime
from flask import abort, render_template, request, send_from_directory, session, Response


def register_records(app, db, UPLOAD_DIR):
    folder = os.path.join(UPLOAD_DIR, "recordings")
    os.makedirs(folder, exist_ok=True)
    with db() as con:
        con.execute("CREATE TABLE IF NOT EXISTS login_log (id INTEGER PRIMARY KEY, user_id INTEGER, at TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS recordings (filename TEXT PRIMARY KEY, appt INTEGER, created_at TEXT)")

    def now():
        return datetime.now().isoformat(sep=" ", timespec="seconds")

    def mine():
        role = session.get("role")
        if role not in ("doctor", "patient"):
            return []
        with db() as con:
            return con.execute(f"SELECT r.*, a.appointment_date, a.time_slot, p.name AS patient, d.name AS doctor FROM recordings r JOIN appointments a ON a.id=r.appt JOIN users p ON p.id=a.patient_id JOIN users d ON d.id=a.doctor_id WHERE a.{role}_id=? ORDER BY r.created_at DESC", (session["user_id"],)).fetchall()

    @app.context_processor
    def recording_context():
        return {"recordings": mine()}

    @app.after_request
    def log_login(response):
        if request.endpoint == "login" and request.method == "POST" and response.status_code == 302 and session.get("user_id"):
            with db() as con:
                con.execute("INSERT INTO login_log (user_id, at) VALUES (?,?)", (session["user_id"], now()))
        return response

    @app.route("/call/<int:aid>/record", methods=["POST"])
    def record_part(aid):
        rid = request.args.get("rid", "")
        ext = "mp4" if request.mimetype == "video/mp4" else "webm"
        with db() as con:
            a = con.execute("SELECT * FROM appointments WHERE id=? AND doctor_id=? AND status IN ('Confirmed','Completed')", (aid, session.get("user_id"))).fetchone()
        if not a or session.get("role") != "doctor" or not request.mimetype.startswith("video/") or not re.fullmatch(r"\d{10,16}", rid):
            abort(403)
        name = f"{aid}-{rid}.{ext}"
        with open(os.path.join(folder, name), "ab") as fh:
            fh.write(request.get_data())
        with db() as con:
            con.execute("INSERT OR IGNORE INTO recordings VALUES (?,?,?)", (name, aid, now()))
        return "", 204

    @app.route("/recordings")
    def my_recordings():
        if session.get("role") not in ("doctor", "patient"):
            abort(403)
        return render_template("records.html", view="recordings")

    @app.route("/recordings/<name>")
    def recording_file(name):
        if name not in [r["filename"] for r in mine()]:
            abort(403)
        return send_from_directory(folder, name, conditional=True)

    @app.route("/admin/records")
    def admin_records():
        admin = os.environ.get("DOCTOR_EMAIL", "sridevi.madadi@ruthwikvedclinic.in").strip().lower()
        if session.get("role") != "doctor" or session.get("email") != admin:
            abort(403)
        with db() as con:
            logins = con.execute("SELECT u.name, u.role, l.at FROM login_log l JOIN users u ON u.id=l.user_id ORDER BY l.id DESC LIMIT 200").fetchall()
            reports = con.execute("SELECT u.name, f.filename, f.created_at FROM patient_files f JOIN users u ON u.id=f.patient_id ORDER BY f.id DESC LIMIT 200").fetchall()
        return render_template("records.html", view="admin", logins=logins, reports=reports)

    @app.route("/messages/<int:other>/download")
    def download_chat(other):
        uid = session.get("user_id")
        if not uid:
            abort(403)
        with db() as con:
            rows = con.execute("SELECT m.created_at, u.name, m.body FROM messages m JOIN users u ON u.id=m.sender WHERE (m.sender=? AND m.receiver=?) OR (m.sender=? AND m.receiver=?) ORDER BY m.id", (uid, other, other, uid)).fetchall()
        text = "\n".join(f"[{r['created_at']}] {r['name']}: {r['body']}" for r in rows)
        return Response(text, mimetype="text/plain; charset=utf-8", headers={"Content-Disposition": "attachment; filename=chat.txt"})
