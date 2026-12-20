"""
routes/queue.py - CareLine (M3)
Member 2: Queue management for Clinic Staff
FR-02, FR-06, FR-07, FR-08, FR-09, FR-10, FR-11, FR-35, FR-37, FR-40, FR-41, FR-48
NFR-01 (one click), NFR-16 (own clinic only), NFR-20 (every action saved at once)
"""
import secrets
from datetime import timedelta

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from database import get_db
from models import queue_manager as qm

queue_bp = Blueprint("queue", __name__)

CANCEL_REASONS = ["طلب المريض", "خطأ في التسجيل", "غادر المستشفى", "سبب آخر"]


def staff_required():
    return session.get("role") == "staff" and session.get("clinic_id")


def own_ticket(db, ticket_id):
    """Get a ticket only if it belongs to the staff member's clinic (NFR-16)."""
    return db.execute("SELECT * FROM Ticket WHERE ticketId = ? AND clinicId = ?",
                      (ticket_id, session["clinic_id"])).fetchone()


def back():
    return redirect(url_for("queue.queue_page"))


@queue_bp.route("/staff/queue")
def queue_page():
    """Staff Page: current patient + waiting list of the staff member's own clinic (FR-02)."""
    if not staff_required():
        return redirect(url_for("auth.login"))

    db = get_db()
    clinic = qm.refresh_pause(db, qm.get_clinic(db, session["clinic_id"]))
    settings = qm.get_settings(db)
    long_wait = settings["longWaitThreshold"] if settings else 20

    current = qm.current_ticket(db, clinic["clinicId"])
    current_info = None
    if current:
        called = qm.parse_time(current["callTime"])
        current_info = dict(current, minutes=int((qm.now() - called).total_seconds() // 60) if called else 0)

    waiting = []
    for i, t in enumerate(qm.waiting_list(db, clinic["clinicId"])):
        minutes = qm.wait_minutes(t)
        waiting.append(dict(
            t,
            position=i + 1,
            time=qm.parse_time(t["registrationTime"]).strftime("%H:%M"),
            minutes=minutes,
            is_long=minutes > long_wait,              # FR-48
            transferred=qm.is_transferred(t),
        ))

    completed_today = db.execute(
        "SELECT COUNT(*) FROM Ticket WHERE clinicId = ? AND status = 'completed' "
        "AND date(completionTime) = ?", (clinic["clinicId"], qm.today())).fetchone()[0]
    other_clinics = db.execute(
        "SELECT * FROM Clinic WHERE clinicId != ? AND isClosed = 0", (clinic["clinicId"],)).fetchall()
    db.close()

    pause_until = qm.parse_time(clinic["pauseUntil"])
    return render_template(
        "queue.html",
        clinic=clinic, clinic_ar=qm.arabic_name(clinic), username=session.get("username"),
        current=current_info, waiting=waiting, completed_today=completed_today,
        long_count=sum(1 for w in waiting if w["is_long"]), long_wait=long_wait,
        other_clinics=[dict(c, ar=qm.arabic_name(c)) for c in other_clinics],
        reasons=CANCEL_REASONS,
        pause_until=pause_until.strftime("%H:%M") if pause_until else None,
    )


@queue_bp.route("/staff/call-next", methods=["POST"])
def call_next():
    """QueueManager.callNextPatient() - FR-06: first waiting ticket -> called."""
    if not staff_required():
        return redirect(url_for("auth.login"))
    db = get_db()
    clinic = qm.refresh_pause(db, qm.get_clinic(db, session["clinic_id"]))
    if clinic["isPaused"]:
        flash("الدور متوقف مؤقتاً. استأنف الدور أولاً.", "error")
    elif qm.current_ticket(db, clinic["clinicId"]):
        flash("في مريض حالياً عند الطبيب. أنهِ تذكرته أو سجّل غيابه أولاً.", "error")
    else:
        waiting = qm.waiting_list(db, clinic["clinicId"])
        if not waiting:
            flash("ما في مرضى بالانتظار.", "error")
        else:
            nxt = waiting[0]
            db.execute("UPDATE Ticket SET status = 'called', callTime = ? WHERE ticketId = ?",
                       (qm.now_str(), nxt["ticketId"]))       # FR-37: call time
            db.commit()
            flash(f"تم نداء {nxt['ticketNumber']}.", "ok")
    db.close()
    return back()


@queue_bp.route("/staff/complete/<int:ticket_id>", methods=["POST"])
def complete(ticket_id):
    """QueueManager.completeTicket() - FR-07: called -> completed + completionTime."""
    if not staff_required():
        return redirect(url_for("auth.login"))
    db = get_db()
    t = own_ticket(db, ticket_id)
    if t is None or t["status"] != "called":
        flash("بتقدر تنهي تذكرة المريض الحالي بس.", "error")
    else:
        db.execute("UPDATE Ticket SET status = 'completed', completionTime = ? WHERE ticketId = ?",
                   (qm.now_str(), ticket_id))
        db.commit()
        flash(f"تم إنهاء {t['ticketNumber']}.", "ok")
    db.close()
    return back()


@queue_bp.route("/staff/absent/<int:ticket_id>", methods=["POST"])
def absent(ticket_id):
    """QueueManager.markAbsent() - FR-08, FR-41:
    1st absence -> back to waiting and moved back 'absenceDelay' places.
    2nd absence -> status absent (removed from the queue)."""
    if not staff_required():
        return redirect(url_for("auth.login"))
    db = get_db()
    t = own_ticket(db, ticket_id)
    if t is None or t["status"] != "called":
        flash("بتقدر تسجّل غياب المريض المنادى عليه بس.", "error")
    elif (t["absentCount"] or 0) == 0:
        settings = qm.get_settings(db)
        delay = settings["absenceDelay"] if settings else 3
        db.execute("UPDATE Ticket SET status = 'waiting', absentCount = 1, callTime = NULL "
                   "WHERE ticketId = ?", (ticket_id,))
        moved = qm.move_back(db, ticket_id, t["clinicId"], delay)
        db.commit()
        flash(f"{t['ticketNumber']} غائب لأول مرة: رجع للدور وتأخر {moved} أماكن.", "ok")
    else:
        db.execute("UPDATE Ticket SET status = 'absent', absentCount = 2 WHERE ticketId = ?",
                   (ticket_id,))
        db.commit()
        flash(f"{t['ticketNumber']} غائب للمرة الثانية: انشال من الدور.", "ok")
    db.close()
    return back()


@queue_bp.route("/staff/cancel/<int:ticket_id>", methods=["POST"])
def cancel(ticket_id):
    """QueueManager.cancelTicket() - FR-09: cancelled + cancelReason."""
    if not staff_required():
        return redirect(url_for("auth.login"))
    reason = request.form.get("reason", "").strip()[:50]
    db = get_db()
    t = own_ticket(db, ticket_id)
    if not reason:
        flash("لازم تختار سبب الإلغاء.", "error")
    elif t is None or t["status"] not in ("waiting", "called"):
        flash("هاي التذكرة مش فعّالة، ما بتنلغي.", "error")
    else:
        db.execute("UPDATE Ticket SET status = 'cancelled', cancelReason = ? WHERE ticketId = ?",
                   (reason, ticket_id))
        db.commit()
        flash(f"تم إلغاء {t['ticketNumber']} ({reason}).", "ok")
    db.close()
    return back()


@queue_bp.route("/staff/transfer/<int:ticket_id>", methods=["POST"])
def transfer(ticket_id):
    """QueueManager.transferPatient() - FR-10, FR-40:
    the original ticket becomes 'transferred' and a new ticket linked to it
    (originalTicketId) is created in the target clinic."""
    if not staff_required():
        return redirect(url_for("auth.login"))
    db = get_db()
    t = own_ticket(db, ticket_id)
    target = qm.get_clinic(db, request.form.get("target", type=int) or 0)
    if t is None or t["status"] not in ("waiting", "called"):
        flash("هاي التذكرة مش فعّالة، ما بتنحوّل.", "error")
    elif target is None or target["clinicId"] == t["clinicId"] or target["isClosed"]:
        flash("اختر عيادة مفتوحة ثانية.", "error")
    else:
        db.execute("UPDATE Ticket SET status = 'transferred' WHERE ticketId = ?", (ticket_id,))
        number = qm.next_ticket_number(db, target)
        db.execute(
            "INSERT INTO Ticket (ticketNumber, patientName, phone, isPriority, status, "
            "registrationTime, absentCount, qrCode, clinicId, originalTicketId) "
            "VALUES (?, ?, ?, ?, 'waiting', ?, 0, ?, ?, ?)",
            (number, t["patientName"], t["phone"], t["isPriority"],
             qm.place_in_queue_time(db, target["clinicId"], special=True),   # FR-39
             secrets.token_urlsafe(16), target["clinicId"], ticket_id))
        db.commit()
        flash(f"تم تحويل {t['ticketNumber']} إلى عيادة {qm.arabic_name(target)} برقم جديد {number}.", "ok")
    db.close()
    return back()


@queue_bp.route("/staff/pause", methods=["POST"])
def pause():
    """QueueManager.pauseQueue() - FR-11 (with or without a duration)."""
    if not staff_required():
        return redirect(url_for("auth.login"))
    minutes = request.form.get("minutes", type=int)
    until = (qm.now() + timedelta(minutes=minutes)).strftime(qm.TIME_FORMAT) if minutes else None
    db = get_db()
    db.execute("UPDATE Clinic SET isPaused = 1, pauseUntil = ? WHERE clinicId = ?",
               (until, session["clinic_id"]))
    db.commit()
    db.close()
    flash("تم إيقاف الدور مؤقتاً" + (f" لمدة {minutes} دقيقة." if minutes else "."), "ok")
    return back()


@queue_bp.route("/staff/resume", methods=["POST"])
def resume():
    """QueueManager.resumeQueue() - FR-11."""
    if not staff_required():
        return redirect(url_for("auth.login"))
    db = get_db()
    db.execute("UPDATE Clinic SET isPaused = 0, pauseUntil = NULL WHERE clinicId = ?",
               (session["clinic_id"],))
    db.commit()
    db.close()
    flash("تم استئناف الدور.", "ok")
    return back()
