"""Delete and restore, for the primary doctor only. Nothing is erased from disk."""
import json, os
from datetime import datetime
from flask import abort, flash, redirect, render_template, request, session, url_for

# kind: (heading, table, key column, list query)
KINDS = {
    "account": ("Logins (accounts)", "users", "id",
                "SELECT id AS ref, name || ' (' || role || ') ' || email AS label FROM users WHERE password_hash!='!' AND email!=?"),
    "history": ("Login history", "login_log", "id",
                "SELECT l.id AS ref, u.name || ', ' || l.at AS label FROM login_log l JOIN users u ON u.id=l.user_id ORDER BY l.id DESC LIMIT 100"),
    "recording": ("Video recordings", "recordings", "filename",
                  "SELECT filename AS ref, filename || ', ' || created_at AS label FROM recordings ORDER BY created_at DESC"),
    "report": ("Patient reports", "patient_files", "id",
               "SELECT f.id AS ref, u.name || ': ' || f.filename AS label FROM patient_files f JOIN users u ON u.id=f.patient_id ORDER BY f.id DESC"),
}


def register_trash(app, db):
    admin = os.environ.get("DOCTOR_EMAIL", "sridevi.madadi@ruthwikvedclinic.in").strip().lower()
    with db() as con:
        con.execute("CREATE TABLE IF NOT EXISTS trash (id INTEGER PRIMARY KEY, kind TEXT, ref TEXT, label TEXT, data TEXT, at TEXT)")

    @app.before_request
    def end_deleted_sessions():
        if session.get("user_id"):
            with db() as con:
                user = con.execute("SELECT password_hash FROM users WHERE id=?", (session["user_id"],)).fetchone()
                if not user or user["password_hash"] == "!":
                    session.clear()
                    if request.endpoint not in ("static", "login"):
                        flash("Please sign in again.", "warning")
                        return redirect(url_for("login"))

    def delete(con, kind, ref):
        _, table, key, query = KINDS[kind]
        args = (admin,) if kind == "account" else ()
        label = next((r["label"] for r in con.execute(query, args) if str(r["ref"]) == ref), None)
        if label is None:  # also protects the admin's own login
            abort(404)
        row = dict(con.execute(f"SELECT * FROM {table} WHERE {key}=?", (ref,)).fetchone())
        if kind == "account":
            p = con.execute("SELECT status FROM doctor_profiles WHERE user_id=?", (ref,)).fetchone()
            row = {"password_hash": row["password_hash"], "status": p["status"] if p else None}
            con.execute("UPDATE users SET password_hash='!' WHERE id=?", (ref,))
            con.execute("UPDATE doctor_profiles SET status='Removed' WHERE user_id=?", (ref,))
        else:
            con.execute(f"DELETE FROM {table} WHERE {key}=?", (ref,))
        con.execute("INSERT INTO trash (kind,ref,label,data,at) VALUES (?,?,?,?,?)",
                    (kind, ref, label, json.dumps(row), datetime.now().isoformat(sep=" ", timespec="seconds")))

    def restore(con, trash_id):
        t = con.execute("SELECT * FROM trash WHERE id=?", (trash_id,)).fetchone()
        if not t:
            abort(404)
        row = json.loads(t["data"])
        if t["kind"] == "account":
            con.execute("UPDATE users SET password_hash=? WHERE id=?", (row["password_hash"], t["ref"]))
            if row["status"]:
                con.execute("UPDATE doctor_profiles SET status=? WHERE user_id=?", (row["status"], t["ref"]))
        else:
            table = KINDS[t["kind"]][1]
            con.execute(f"INSERT INTO {table} ({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values()))
        con.execute("DELETE FROM trash WHERE id=?", (trash_id,))

    @app.route("/admin/trash", methods=["GET", "POST"])
    def admin_trash():
        if session.get("role") != "doctor" or session.get("email") != admin:
            abort(403)
        if request.method == "POST":
            if request.form.get("token") != session.get("admin_token"):
                abort(400)
            with db() as con:
                if request.form.get("restore"):
                    restore(con, request.form["restore"])
                    flash("Restored.", "success")
                else:
                    kind = request.form.get("kind")
                    if kind not in KINDS:
                        abort(400)
                    delete(con, kind, request.form.get("ref", ""))
                    flash("Deleted. You can restore it from Recently deleted.", "success")
            return redirect(url_for("admin_trash"))
        with db() as con:
            groups = [(k, v[0], con.execute(v[3], (admin,) if k == "account" else ()).fetchall()) for k, v in KINDS.items()]
            gone = con.execute("SELECT * FROM trash ORDER BY id DESC").fetchall()
        return render_template("trash.html", groups=groups, gone=gone)
