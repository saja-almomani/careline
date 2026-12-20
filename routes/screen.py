"""
routes/screen.py - CareLine (M3)
Member 4: Waiting-room screen (Arabic, view only, no patient names)
FR-28 to FR-33, NFR-13, NFR-14, NFR-27, NFR-28
"""
from flask import Blueprint, abort, jsonify, render_template

from database import get_db
from models import queue_manager as qm

screen_bp = Blueprint("screen", __name__)

UPCOMING_COUNT = 5


def marks(t):
    """FR-31: priority and transferred marks."""
    return {"isPriority": bool(t["isPriority"]), "isTransferred": qm.is_transferred(t)}


def screen_data(db, clinic_id):
    clinic = qm.get_clinic(db, clinic_id)
    if clinic is None:
        return None
    clinic = qm.refresh_pause(db, clinic)
    waiting = qm.waiting_list(db, clinic_id)
    current = qm.current_ticket(db, clinic_id)

    # FR-32: explanatory messages
    message = None
    if clinic["isClosed"]:
        message = "العيادة مغلقة اليوم"
    elif clinic["isPaused"]:
        until = qm.parse_time(clinic["pauseUntil"])
        message = "الدور متوقف مؤقتاً" + (f" حتى الساعة {until.strftime('%H:%M')}" if until else "")
    elif not qm.is_registration_open(clinic):
        message = "انتهى وقت التسجيل لهذا اليوم"

    expected_new = qm.calculate_expected_time(db, clinic, len(waiting))
    return {
        "ok": True,
        "clinic": qm.arabic_name(clinic),
        "letter": clinic["letter"],
        # numbers only, never names (NFR-14)
        "current": dict(number=current["ticketNumber"], **marks(current)) if current else None,
        "upcoming": [dict(number=t["ticketNumber"], **marks(t)) for t in waiting[:UPCOMING_COUNT]],
        "waitingCount": len(waiting),
        "expectedNew": expected_new.strftime("%H:%M"),
        "message": message,
        "time": qm.now().strftime("%H:%M"),
    }


@screen_bp.route("/screen/<int:clinic_id>")
def screen_page(clinic_id):
    """FR-28: one view-only screen for each clinic (NFR-13: no buttons)."""
    db = get_db()
    data = screen_data(db, clinic_id)
    db.close()
    if data is None:
        abort(404)
    return render_template("screen.html", clinic_id=clinic_id, d=data)


@screen_bp.route("/api/screen/<int:clinic_id>")
def screen_api(clinic_id):
    """FR-33: the screen calls this every 5 seconds."""
    db = get_db()
    data = screen_data(db, clinic_id)
    db.close()
    if data is None:
        return jsonify({"ok": False}), 404
    return jsonify(data)
