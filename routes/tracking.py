"""
routes/tracking.py - CareLine (M3)
Member 3: Patient tracking page (Arabic), opened from the QR code on the ticket
FR-23 to FR-27, FR-47, NFR-12, NFR-17, NFR-22, NFR-28, NFR-29
No login is needed; the page shows only the patient's own ticket.
"""
from flask import Blueprint, jsonify, render_template

from database import get_db
from models import queue_manager as qm

tracking_bp = Blueprint("tracking", __name__)

# FR-25: explanatory message for each status
STATUS_MESSAGES = {
    "waiting": "أنت في قائمة الانتظار",
    "called": "حان دورك! تفضل بالدخول إلى العيادة",
    "completed": "انتهت زيارتك. نتمنى لك الشفاء العاجل",
    "cancelled": "تم إلغاء تذكرتك. راجع موظف العيادة",
    "transferred": "تم تحويلك إلى عيادة أخرى",
    "absent": "تم تسجيلك غائباً. راجع موظف العيادة",
}


def get_ticket_status(db, qr_code):
    """QueueManager.getTicketStatus(qrCode) - returns the data of one ticket only (NFR-17)."""
    t = db.execute("SELECT * FROM Ticket WHERE qrCode = ?", (qr_code,)).fetchone()
    if t is None:
        return None

    clinic = qm.refresh_pause(db, qm.get_clinic(db, t["clinicId"]))
    settings = qm.get_settings(db)
    alert_time = settings["patientAlertTime"] if settings else 10

    current = qm.current_ticket(db, clinic["clinicId"])
    data = {
        "ok": True,
        "ticketNumber": t["ticketNumber"],
        "clinic": qm.arabic_name(clinic),
        "status": t["status"],
        "message": STATUS_MESSAGES.get(t["status"], ""),
        "currentNumber": current["ticketNumber"] if current else "-",
        "isPriority": bool(t["isPriority"]),
        "isPaused": bool(clinic["isPaused"]),
        "ahead": None,
        "expected": None,
        "near": False,
        "newTicketUrl": None,
    }

    if t["status"] == "waiting":
        ahead = qm.position_of(db, t)
        expected = qm.calculate_expected_time(db, clinic, ahead)
        minutes_left = (expected - qm.now()).total_seconds() / 60
        data["ahead"] = ahead
        data["expected"] = expected.strftime("%H:%M")
        data["near"] = minutes_left <= alert_time          # FR-27, FR-47

    if t["status"] == "transferred":
        new_t = db.execute("SELECT qrCode, ticketNumber FROM Ticket WHERE originalTicketId = ?",
                           (t["ticketId"],)).fetchone()
        if new_t:
            data["message"] += f" - رقمك الجديد {new_t['ticketNumber']}"
            data["newTicketUrl"] = "/track/" + new_t["qrCode"]
    return data


@tracking_bp.route("/track/<qr_code>")
def track_page(qr_code):
    """FR-23: the page opened from the QR code (no login)."""
    db = get_db()
    data = get_ticket_status(db, qr_code)
    db.close()
    if data is None:
        return render_template("tracking.html", qr_code=qr_code, invalid=True), 404
    return render_template("tracking.html", qr_code=qr_code, invalid=False, d=data)


@tracking_bp.route("/api/track/<qr_code>")
def track_api(qr_code):
    """FR-26: the page calls this every 5 seconds to refresh itself."""
    db = get_db()
    data = get_ticket_status(db, qr_code)
    db.close()
    if data is None:
        return jsonify({"ok": False, "error": "رمز التذكرة غير صحيح"}), 404
    return jsonify(data)
