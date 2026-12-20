"""
routes/registration.py - CareLine (M3)
Member 1: Patient registration + printed ticket + search / reprint
FR-03, FR-04, FR-05, FR-13, FR-34, FR-36, FR-37, FR-39, FR-44, FR-45

Uses the same tables and columns as the ERD in M2 (Clinic, Ticket, Settings).
The clinic is taken from the logged-in staff member: session["clinic_id"] (NFR-16).
"""
import base64
import io
import re
import secrets

import qrcode
from flask import Blueprint, abort, redirect, render_template, request, session, url_for

from database import get_db
from models import queue_manager as qm

registration_bp = Blueprint("registration", __name__)

PRIORITIES = {                # form value : Arabic label
    "normal": "عادي",
    "senior": "كبار السن",
    "disability": "ذوو الإعاقة",
}


def staff_required():
    """Only logged-in Clinic Staff can use these pages (NFR-08, NFR-09)."""
    return session.get("role") == "staff" and session.get("clinic_id")


def make_qr(data):
    """Ticket.generateQRCode() - returns a PNG image ready for <img src="...">."""
    img = qrcode.make(data)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def validate(name, phone, priority):
    errors = []
    if len(name) < 3:
        errors.append("الاسم لازم يكون 3 أحرف على الأقل.")
    if phone and not re.fullmatch(r"0\d{9}", phone):     # phone is optional
        errors.append("رقم التلفون لازم 10 أرقام ويبدأ بصفر.")
    if priority not in PRIORITIES:
        errors.append("الأولوية غير صحيحة.")
    return errors


@registration_bp.route("/staff/register", methods=["GET", "POST"])
def register():
    """QueueManager.registerPatient(clinicId, name, phone, isPriority) - FR-03, FR-04."""
    if not staff_required():
        return redirect(url_for("auth.login"))

    db = get_db()
    clinic = qm.get_clinic(db, session["clinic_id"])
    is_open = qm.is_registration_open(clinic)
    ctx = dict(clinic=clinic, clinic_ar=qm.arabic_name(clinic), priorities=PRIORITIES,
               errors=[], form={}, open=is_open, last_time=clinic["lastRegistrationTime"])

    if request.method == "GET":
        db.close()
        return render_template("register.html", **ctx)

    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    priority = request.form.get("priority", "normal")
    ctx["form"] = dict(name=name, phone=phone, priority=priority)

    # FR-44: no registration after the last registration time
    if not is_open:
        ctx["errors"] = [f"التسجيل مغلق. آخر وقت للتسجيل الساعة {clinic['lastRegistrationTime']}."]
        db.close()
        return render_template("register.html", **ctx)

    errors = validate(name, phone, priority)
    if errors:
        ctx["errors"] = errors
        db.close()
        return render_template("register.html", **ctx)

    try:
        # same phone + same clinic and still waiting today -> open the old ticket
        if phone:
            dup = db.execute(
                "SELECT ticketId FROM Ticket WHERE phone = ? AND clinicId = ? "
                "AND status = 'waiting' AND date(registrationTime) = ?",
                (phone, clinic["clinicId"], qm.today())).fetchone()
            if dup:
                return redirect(url_for("registration.ticket", ticket_id=dup["ticketId"], dup=1))

        is_priority = 1 if priority != "normal" else 0
        reg_time = qm.place_in_queue_time(db, clinic["clinicId"], special=is_priority)

        cur = db.execute(
            "INSERT INTO Ticket (ticketNumber, patientName, phone, isPriority, status, "
            "registrationTime, absentCount, qrCode, clinicId) "
            "VALUES (?, ?, ?, ?, 'waiting', ?, 0, ?, ?)",
            (qm.next_ticket_number(db, clinic), name, phone or None, is_priority, reg_time,
             secrets.token_urlsafe(16),          # NFR-12: hard-to-guess tracking code
             clinic["clinicId"]))
        db.commit()                              # NFR-20: saved immediately
        new_id = cur.lastrowid
    finally:
        db.close()

    return redirect(url_for("registration.ticket", ticket_id=new_id))


@registration_bp.route("/ticket/<int:ticket_id>")
def ticket(ticket_id):
    """QueueManager.printTicket() - FR-05, FR-36, FR-45."""
    if not staff_required():
        return redirect(url_for("auth.login"))

    db = get_db()
    try:
        t = db.execute("SELECT * FROM Ticket WHERE ticketId = ? AND clinicId = ?",
                       (ticket_id, session["clinic_id"])).fetchone()
        if t is None:
            abort(404)
        clinic = qm.get_clinic(db, t["clinicId"])
        ahead = qm.position_of(db, t) if t["status"] == "waiting" else 0
        expected = qm.calculate_expected_time(db, clinic, ahead)
    finally:
        db.close()

    # FR-45: warn if the patient is not expected to be served before closing
    close = qm.closing_time(clinic)
    late_warning = t["status"] == "waiting" and close is not None and expected > close

    track_url = request.host_url.rstrip("/") + "/track/" + t["qrCode"]
    # priority / transferred tickets have an adjusted queue time, so it is not printed
    special = t["isPriority"] or t["originalTicketId"] is not None
    reg_time = None if special else qm.parse_time(t["registrationTime"])
    return render_template(
        "ticket.html",
        t=t,
        clinic_ar=qm.arabic_name(clinic),
        reg_time=reg_time.strftime("%H:%M") if reg_time else None,
        ahead=ahead,
        expected=expected.strftime("%H:%M"),
        late_warning=late_warning,
        qr=make_qr(track_url),
        duplicate=request.args.get("dup") == "1",
    )


@registration_bp.route("/staff/search")
def search():
    """QueueManager.searchPatient() - FR-13: search and reprint the same number."""
    if not staff_required():
        return redirect(url_for("auth.login"))

    q = request.args.get("q", "").strip()
    results = []
    if q:
        db = get_db()
        try:
            like = f"%{q}%"
            rows = db.execute(
                "SELECT * FROM Ticket WHERE clinicId = ? AND date(registrationTime) = ? "
                "AND (patientName LIKE ? OR phone LIKE ? OR ticketNumber LIKE ?) "
                "ORDER BY ticketId DESC LIMIT 20",
                (session["clinic_id"], qm.today(), like, like, like)).fetchall()
            results = [dict(r, status_ar=qm.STATUS_AR.get(r["status"], r["status"])) for r in rows]
        finally:
            db.close()
    return render_template("search.html", q=q, results=results)
