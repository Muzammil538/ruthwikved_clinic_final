import json, os, secrets
from datetime import datetime, timedelta
from flask import request, session, redirect, url_for, flash, render_template, jsonify, abort
from werkzeug.security import generate_password_hash

def register_booking(app, db, role_required, parse_dt):
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    with db() as con:
        con.execute("CREATE TABLE IF NOT EXISTS doctor_hours (doctor_id INTEGER PRIMARY KEY, days TEXT, start TEXT, end TEXT, length INTEGER)")
        con.execute("CREATE TABLE IF NOT EXISTS signals (id INTEGER PRIMARY KEY AUTOINCREMENT, appt INTEGER, sender TEXT, data TEXT)")
        email = "jprabhuchaitanya@gmail.com"
        password = os.environ.get("PRABHU_PASSWORD", "")
        if len(password) >= 12 and not con.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            now = datetime.now().isoformat(timespec="seconds")
            uid = con.execute("INSERT INTO users (name,email,phone,password_hash,role,created_at) VALUES (?,?,?,?,'doctor',?)",
                              ("Prabhu Chaitanya", email, "+917981020297", generate_password_hash(password), now)).lastrowid
            con.execute("INSERT INTO doctor_profiles (user_id,name,specialization,experience_years,bio,qualification,phone,profile_image,consultation_fee,created_at) VALUES (?,?,?,?,?,?,?,?,499,?)",
                        (uid, "Prabhu Chaitanya", "Yoga Trainer & Therapist", 21, "Founder of Divyasanathan Yoga Kendra in Warangal. Yoga sessions are not a substitute for medical consultation.",
                         "M.Sc. in Yoga", "+917981020297", "prabhu-chaitanya.jpeg", now))

    def hours(doctor):
        with db() as con:
            r = con.execute("SELECT * FROM doctor_hours WHERE doctor_id=?", (doctor,)).fetchone()
        return dict(r) if r else {"days": "0,1,2,3,4,5", "start": "10:00", "end": "17:00", "length": 30}

    def free_slots(doctor, day):
        h = hours(doctor)
        try:
            t = datetime.strptime(f"{day} {h['start']}", "%Y-%m-%d %H:%M")
            end = datetime.strptime(f"{day} {h['end']}", "%Y-%m-%d %H:%M")
        except ValueError:
            return []
        if str(t.weekday()) not in h["days"].split(","):
            return []
        with db() as con:
            taken = {r["time_slot"] for r in con.execute("SELECT time_slot FROM appointments WHERE doctor_id=? AND appointment_date=? AND status!='Cancelled'", (doctor, day))}
        out = []
        step = timedelta(minutes=h["length"])
        while t + step <= end:
            if t > datetime.now() and t.strftime("%H:%M") not in taken:
                out.append(t.strftime("%H:%M"))
            t += step
        return out

    @app.route("/slots")
    def slots():
        doctor, day = request.args.get("doctor", type=int), request.args.get("date", "")
        with db() as con:
            p = con.execute("SELECT name, is_available FROM doctor_profiles WHERE user_id=?", (doctor,)).fetchone()
        if not p or not p["is_available"]:
            return jsonify(times=[], message=f"{p['name'] if p else 'This doctor'} is not available for booking now. Please choose another doctor.")
        times = free_slots(doctor, day) if day else []
        h = hours(doctor)
        names = ", ".join(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][int(d)] for d in h["days"].split(","))
        message = f"{p['name']} is not available on this date. Available {names}, {h['start']} to {h['end']}." if day and not times else ""
        return jsonify(times=times, message=message)

    @app.route("/unavailable-doctors")
    def unavailable_doctors():
        with db() as con:
            return jsonify([dict(r) for r in con.execute("SELECT user_id AS id, name FROM doctor_profiles WHERE status='Active' AND is_available=0")])

    @app.context_processor
    def dashboard_calls():
        role = session.get("role")
        if request.endpoint not in ("patient_dashboard", "doctor_dashboard"):
            return {}
        other = "doctor_id" if role == "patient" else "patient_id"
        with db() as con:
            rows = con.execute(f"SELECT a.*, u.name AS other, p.patient_code FROM appointments a JOIN users u ON u.id=a.{other} JOIN users p ON p.id=a.patient_id WHERE a.{role}_id=? AND a.appointment_type='Online Video Consultation' AND a.status!='Cancelled' ORDER BY a.appointment_date, a.time_slot", (session["user_id"],)).fetchall()
        calls = []
        for a in rows:
            try:
                start = parse_dt(a["appointment_date"], a["time_slot"])
            except ValueError:
                continue
            wait = ("Waiting for the doctor to accept" if a["status"] != "Confirmed"
                    else "Waiting for payment to be marked" if a["payment_status"] != "Paid"
                    else "")
            calls.append(dict(a, wait=wait))
        return {"calls": calls}

    @app.before_request
    def check_slot():
        if request.method == "POST" and request.endpoint in ("book_consultation", "video_book"):
            f = request.form
            if f.get("doctor_id", "").isdigit() and f.get("time_slot") not in free_slots(int(f["doctor_id"]), f.get("appointment_date", "")):
                flash("That time is not available. Please choose another.", "error")
                return redirect(url_for("book_consultation"))

    @app.route("/doctor/availability", methods=["GET", "POST"])
    @role_required("doctor")
    def my_availability():
        uid = session["user_id"]
        if request.method == "POST":
            f = request.form
            days = ",".join(d for d in f.getlist("days") if d in set("0123456"))
            start, end = f.get("start", ""), f.get("end", "")
            length = f.get("length", 30, type=int)
            if not days or not start or start >= end or length not in (15, 30, 45, 60):
                flash("Choose at least one day and an end time after the start time.", "error")
            else:
                with db() as con:
                    con.execute("INSERT OR REPLACE INTO doctor_hours VALUES (?,?,?,?,?)", (uid, days, start, end, length))
                    con.execute("UPDATE doctor_profiles SET is_available=? WHERE user_id=?", (1 if f.get("open") else 0, uid))
                flash("Availability saved.", "success")
        with db() as con:
            p = con.execute("SELECT is_available FROM doctor_profiles WHERE user_id=?", (uid,)).fetchone()
        return render_template("schedule.html", view="hours", h=hours(uid), open=p and p["is_available"])

    @app.route("/appointments")
    def my_appointments():
        role, uid = session.get("role"), session.get("user_id")
        if role not in ("doctor", "patient"):
            return redirect(url_for("login"))
        mine, other = ("doctor_id", "patient_id") if role == "doctor" else ("patient_id", "doctor_id")
        with db() as con:
            rows = con.execute(f"SELECT a.*, u.name AS other FROM appointments a LEFT JOIN users u ON u.id=a.{other} WHERE a.{mine}=? ORDER BY a.appointment_date, a.time_slot", (uid,)).fetchall()
        groups = {"Upcoming": [], "Completed": [], "Cancelled": []}
        for a in rows:
            key = a["status"] if a["status"] in ("Completed", "Cancelled") else "Upcoming"
            groups[key].append(a)
        return render_template("schedule.html", view="list", groups=groups, role=role)

    @app.route("/appointments/<int:aid>/<action>", methods=["POST"])
    @role_required("doctor")
    def act_on_appointment(aid, action):
        sql = {"accept": "status='Confirmed'", "decline": "status='Cancelled'", "paid": "payment_status='Paid'"}.get(action)
        if action == "complete":
            sql = "status=CASE WHEN status='Confirmed' THEN 'Completed' ELSE status END"
        if not sql:
            abort(404)
        with db() as con:
            con.execute(f"UPDATE appointments SET {sql} WHERE id=? AND doctor_id=?", (aid, session["user_id"]))
        flash({"accept": "Appointment accepted.", "decline": "Appointment declined.", "paid": "Payment marked as received.", "complete": "Appointment marked as completed."}[action], "success")
        nxt = request.form.get("next", "")
        local = nxt.startswith("/") and not nxt.startswith("//") and "\\" not in nxt
        return redirect(nxt if local else url_for("my_appointments"))

    @app.route("/call/<int:aid>/signal", methods=["GET", "POST"])
    def signal(aid):
        role, uid = session.get("role"), session.get("user_id")
        with db() as con:
            a = con.execute("SELECT * FROM appointments WHERE id=?", (aid,)).fetchone()
        if not a or role not in ("doctor", "patient") or a[f"{role}_id"] != uid or a["status"] != "Confirmed" or a["payment_status"] != "Paid":
            abort(403)
        with db() as con:
            if request.method == "POST":
                con.execute("INSERT INTO signals (appt,sender,data) VALUES (?,?,?)", (aid, role, json.dumps(request.get_json())))
                return "", 204
            after = request.args.get("after", type=int)
            if after is None:
                return jsonify(last=con.execute("SELECT COALESCE(MAX(id),0) FROM signals").fetchone()[0], items=[])
            rows = con.execute("SELECT * FROM signals WHERE appt=? AND id>? AND sender!=? ORDER BY id", (aid, after, role)).fetchall()
        return jsonify(last=rows[-1]["id"] if rows else after, items=[json.loads(r["data"]) for r in rows])
