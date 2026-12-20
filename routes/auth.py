# routes/auth.py - CareLine
# Login and logout for Clinic Staff and Hospital Administrator
# FR-01, FR-14, NFR-08, NFR-09, NFR-10, NFR-11

from datetime import datetime, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, session
from werkzeug.security import check_password_hash
from database import get_db

auth_bp = Blueprint("auth", __name__)

MAX_FAILED_ATTEMPTS = 5      # NFR-11: lock after 5 wrong tries
LOCK_MINUTES = 15
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def is_locked(user):
    """Return True if the account is still locked."""
    if user["lockedUntil"]:
        locked_until = datetime.strptime(user["lockedUntil"], TIME_FORMAT)
        if datetime.now() < locked_until:
            return True
    return False


def check_login(conn, table, id_column, username, password):
    """Check username and password in one table (Staff or Administrator).
    Returns (user, error_message)."""
    user = conn.execute(f"SELECT * FROM {table} WHERE username = ?", (username,)).fetchone()
    if user is None:
        return None, None  # not in this table

    if is_locked(user):
        return None, "الحساب مقفل مؤقتاً بسبب محاولات خاطئة كثيرة. حاول لاحقاً."

    if table == "Staff" and not user["isActive"]:
        return None, "هذا الحساب غير مفعّل."

    if check_password_hash(user["passwordHash"], password):
        # correct password: reset failed attempts
        conn.execute(f"UPDATE {table} SET failedAttempts = 0, lockedUntil = NULL WHERE {id_column} = ?",
                     (user[id_column],))
        conn.commit()
        return user, None

    # wrong password: add one failed attempt, lock after 5
    attempts = user["failedAttempts"] + 1
    locked_until = None
    if attempts >= MAX_FAILED_ATTEMPTS:
        locked_until = (datetime.now() + timedelta(minutes=LOCK_MINUTES)).strftime(TIME_FORMAT)
        attempts = 0
    conn.execute(f"UPDATE {table} SET failedAttempts = ?, lockedUntil = ? WHERE {id_column} = ?",
                 (attempts, locked_until, user[id_column]))
    conn.commit()
    return None, "اسم المستخدم أو كلمة المرور غير صحيحة."


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        conn = get_db()

        # 1) try Clinic Staff
        staff, error = check_login(conn, "Staff", "staffId", username, password)
        if staff:
            session.clear()
            session["role"] = "staff"
            session["staff_id"] = staff["staffId"]
            session["clinic_id"] = staff["clinicId"]   # NFR-16: own clinic only
            session["username"] = staff["username"]
            conn.close()
            return redirect("/staff/queue")

        # 2) try Hospital Administrator
        if error is None:
            admin, error = check_login(conn, "Administrator", "adminId", username, password)
            if admin:
                session.clear()
                session["role"] = "admin"
                session["admin_id"] = admin["adminId"]
                session["username"] = admin["username"]
                conn.close()
                return redirect(url_for("admin.dashboard"))

        conn.close()
        if error is None:
            error = "اسم المستخدم أو كلمة المرور غير صحيحة."

    return render_template("login.html", error=error)


@auth_bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
