"""Admin tools for the primary doctor: doctor accounts and the home page gallery."""
import os, secrets, sqlite3
from datetime import datetime
from flask import abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import generate_password_hash
from workspace import clean_photo

FIELDS = ("name", "specialization", "qualification", "experience_years", "consultation_fee", "bio")


def register_admin(app, db):
    admin_email = os.environ.get("DOCTOR_EMAIL", "sridevi.madadi@ruthwikvedclinic.in").strip().lower()
    images = os.path.join(app.static_folder, "images")
    os.makedirs(os.path.join(images, "gallery"), exist_ok=True)
    with db() as con:
        con.execute("CREATE TABLE IF NOT EXISTS gallery (id INTEGER PRIMARY KEY, filename TEXT, caption TEXT)")

    def is_admin():
        return session.get("role") == "doctor" and session.get("email") == admin_email

    @app.context_processor
    def admin_context():
        with db() as con:
            photos = con.execute("SELECT * FROM gallery ORDER BY id DESC").fetchall()
        return {"is_admin": is_admin(), "gallery_photos": photos,
                "admin_token": session.setdefault("admin_token", secrets.token_hex(16))}

    # must run before the dashboard interceptor in workspace.py
    def guard():
        if request.endpoint == "create_doctor_account" and not is_admin():
            abort(403)
        if session.get("role") == "doctor" and request.endpoint not in ("static", "logout"):
            with db() as con:
                p = con.execute("SELECT status FROM doctor_profiles WHERE user_id=?", (session["user_id"],)).fetchone()
            if p and p["status"] != "Active":
                session.clear()
                flash("This doctor account is disabled. Contact the clinic admin.", "error")
                return redirect(url_for("login"))

    app.before_request_funcs.setdefault(None, []).insert(0, guard)

    def check():
        if not is_admin():
            abort(403)
        if request.method == "POST" and request.form.get("token") != session.get("admin_token"):
            abort(400)

    def read_photo():
        pic = request.files.get("photo")
        return clean_photo(pic) if pic and pic.filename else None

    def save(folder, data):
        name = f"{secrets.token_hex(8)}.jpg"
        with open(os.path.join(images, folder, name), "wb") as fh:
            fh.write(data)
        return name

    def save_doctor(doctor_id):
        f = {k: request.form.get(k, "").strip() for k in FIELDS}
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        years = int(f["experience_years"]) if f["experience_years"] else None
        fee = int(f["consultation_fee"] or 499)
        if not f["name"] or (years is not None and not 0 <= years <= 80) or not 0 <= fee <= 100000:
            raise ValueError("Check the name, experience and fee.")
        if (password or not doctor_id) and len(password) < 10:
            raise ValueError("Password must be at least 10 characters.")
        try:
            photo = read_photo()
        except Exception:
            raise ValueError("That photo could not be read. Try another image.")
        with db() as con:
            if doctor_id:
                uid = con.execute("SELECT user_id FROM doctor_profiles WHERE id=?", (doctor_id,)).fetchone()["user_id"]
            else:
                old = con.execute("SELECT u.id, p.id AS pid, p.status FROM users u LEFT JOIN doctor_profiles p ON p.user_id=u.id WHERE u.email=?", (email,)).fetchone()
                if not email or (old and old["status"] != "Removed"):
                    raise ValueError("Enter an email that is not already registered.")
                now = datetime.now().isoformat(timespec="seconds")
                if old:  # bring a removed doctor back
                    uid, doctor_id = old["id"], old["pid"]
                    con.execute("UPDATE doctor_profiles SET status='Active' WHERE id=?", (doctor_id,))
                else:
                    uid = con.execute("INSERT INTO users (name,email,phone,password_hash,role,created_at) VALUES (?,?,'','','doctor',?)", (f["name"], email, now)).lastrowid
                    doctor_id = con.execute("INSERT INTO doctor_profiles (user_id,name,created_at) VALUES (?,?,?)", (uid, f["name"], now)).lastrowid
            con.execute("UPDATE users SET name=? WHERE id=?", (f["name"], uid))
            if password:
                con.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(password), uid))
            con.execute("UPDATE doctor_profiles SET name=?, specialization=?, qualification=?, experience_years=?, consultation_fee=?, bio=? WHERE id=?",
                        (f["name"], f["specialization"] or "Ayurvedic Practitioner", f["qualification"], years, fee, f["bio"], doctor_id))
            if photo:
                con.execute("UPDATE doctor_profiles SET profile_image=? WHERE id=?", (save("", photo), doctor_id))

    @app.route("/admin/doctors", methods=["GET", "POST"])
    def manage_doctors():
        check()
        if request.method == "POST":
            doctor_id = request.form.get("id", type=int)
            action = request.form.get("action")
            if action in ("Active", "Inactive", "Removed"):
                with db() as con:
                    con.execute("UPDATE doctor_profiles SET status=? WHERE id=? AND user_id!=?", (action, doctor_id, session["user_id"]))
                flash("Doctor updated.", "success")
            else:
                try:
                    save_doctor(doctor_id)
                    flash("Doctor profile saved.", "success")
                except (ValueError, sqlite3.IntegrityError) as e:
                    flash(str(e), "error")
            return redirect(url_for("manage_doctors"))
        with db() as con:
            rows = con.execute("SELECT p.*, u.email FROM doctor_profiles p JOIN users u ON u.id=p.user_id WHERE p.status!='Removed' ORDER BY p.id").fetchall()
        edit = next((r for r in rows if r["id"] == request.args.get("edit", type=int)), None)
        return render_template("admin.html", view="doctors", rows=rows, edit=edit)

    @app.route("/admin/gallery", methods=["GET", "POST"])
    def manage_gallery():
        check()
        if request.method == "POST":
            delete = request.form.get("delete", type=int)
            if delete:
                with db() as con:
                    row = con.execute("SELECT filename FROM gallery WHERE id=?", (delete,)).fetchone()
                    con.execute("DELETE FROM gallery WHERE id=?", (delete,))
                if row:
                    try:
                        os.remove(os.path.join(images, "gallery", row["filename"]))
                    except OSError:
                        pass
                flash("Photo removed.", "success")
            else:
                try:
                    data = read_photo()
                    if not data:
                        raise ValueError
                    with db() as con:
                        con.execute("INSERT INTO gallery (filename,caption) VALUES (?,?)", (save("gallery", data), request.form.get("caption", "").strip()[:120]))
                    flash("Photo added to the home page.", "success")
                except Exception:
                    flash("Choose a readable JPG, PNG or WEBP image.", "error")
            return redirect(url_for("manage_gallery"))
        return render_template("admin.html", view="gallery")
