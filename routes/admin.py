# routes/admin.py - CareLine
# Admin Dashboard: current status of all clinics + today's statistics
# FR-15, FR-16, NFR-09, NFR-15 (numbers only, no patient names)

from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, session
from database import get_db

admin_bp = Blueprint("admin", __name__)


def admin_required():
    """NFR-09: only the Hospital Administrator can open admin pages."""
    return session.get("role") == "admin"


@admin_bp.route("/admin")
def dashboard():
    if not admin_required():
        return redirect(url_for("auth.login"))

    conn = get_db()
    today = datetime.now().strftime("%Y-%m-%d")

    clinics = []
    for clinic in conn.execute("SELECT * FROM Clinic ORDER BY clinicId").fetchall():
        cid = clinic["clinicId"]

        # number of patients waiting now
        waiting = conn.execute(
            "SELECT COUNT(*) FROM Ticket WHERE clinicId = ? AND status = 'waiting' "
            "AND date(registrationTime) = ?", (cid, today)).fetchone()[0]

        # ticket being served now (last called)
        current = conn.execute(
            "SELECT ticketNumber FROM Ticket WHERE clinicId = ? AND status = 'called' "
            "AND date(registrationTime) = ? ORDER BY callTime DESC LIMIT 1", (cid, today)).fetchone()

        # clinic state
        if clinic["isClosed"]:
            state = "مغلقة"
        elif clinic["isPaused"]:
            state = "متوقفة مؤقتاً"
        else:
            state = "تعمل"

        clinics.append({
            "name": clinic["name"],
            "letter": clinic["letter"],
            "waiting": waiting,
            "current": current["ticketNumber"] if current else "-",
            "state": state,
        })

    # today's totals for all clinics (numbers only)
    def count(status=None):
        if status:
            return conn.execute("SELECT COUNT(*) FROM Ticket WHERE status = ? AND date(registrationTime) = ?",
                                (status, today)).fetchone()[0]
        return conn.execute("SELECT COUNT(*) FROM Ticket WHERE date(registrationTime) = ?",
                            (today,)).fetchone()[0]

    # average waiting time in minutes (registration -> call) for called/completed tickets
    avg_row = conn.execute(
        "SELECT AVG((julianday(callTime) - julianday(registrationTime)) * 24 * 60) "
        "FROM Ticket WHERE callTime IS NOT NULL AND date(registrationTime) = ?", (today,)).fetchone()[0]

    stats = {
        "total": count(),
        "completed": count("completed"),
        "cancelled": count("cancelled"),
        "absent": count("absent"),
        "transferred": count("transferred"),
        "avg_wait": round(avg_row) if avg_row else 0,
    }

    conn.close()
    return render_template("admin.html", clinics=clinics, stats=stats,
                           username=session.get("username"), today=today)