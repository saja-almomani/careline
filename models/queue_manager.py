# models/queue_manager.py - CareLine
# QueueManager: the shared queue rules used by all pages (Class Diagram in M2).
# FR-38, FR-39, FR-41, FR-42, NFR-22, NFR-24

from datetime import datetime, timedelta

TIME_FORMAT = "%Y-%m-%d %H:%M:%S.%f"   # with microseconds so the queue order is exact

# Arabic clinic names for the patient pages (NFR-28)
ARABIC_NAMES = {"IM": "الباطنية", "PD": "الأطفال", "DN": "الأسنان", "OP": "العيون"}

# The six ticket statuses (FR-35) with an Arabic label
STATUS_AR = {
    "waiting": "بالانتظار",
    "called": "عند الطبيب",
    "completed": "مكتملة",
    "cancelled": "ملغاة",
    "transferred": "محوّلة",
    "absent": "غائب",
}


def now():
    return datetime.now()


def now_str():
    return now().strftime(TIME_FORMAT)


def today():
    return now().strftime("%Y-%m-%d")


def parse_time(value):
    """Read a time saved in the database (with or without microseconds)."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("T", " "))
    except ValueError:
        return None


def clock_today(hhmm):
    """Turn 'HH:MM' into today's datetime."""
    h, m = [int(x) for x in hhmm.strip().split(":")[:2]]
    return now().replace(hour=h, minute=m, second=0, microsecond=0)


def arabic_name(clinic):
    return ARABIC_NAMES.get(clinic["letter"], clinic["name"])


def get_settings(db):
    return db.execute("SELECT * FROM Settings ORDER BY settingsId LIMIT 1").fetchone()


def get_clinic(db, clinic_id):
    return db.execute("SELECT * FROM Clinic WHERE clinicId = ?", (clinic_id,)).fetchone()


def is_registration_open(clinic):
    """Clinic.isRegistrationOpen() - FR-44."""
    if clinic["isClosed"]:
        return False
    try:
        start = clock_today(clinic["workingHours"].split("-")[0])
        last = clock_today(clinic["lastRegistrationTime"])
    except (AttributeError, ValueError, IndexError):
        return True
    return start <= now() <= last


def closing_time(clinic):
    try:
        return clock_today(clinic["workingHours"].split("-")[1])
    except (AttributeError, ValueError, IndexError):
        return None


def waiting_list(db, clinic_id):
    """Clinic.getWaitingList() - today's waiting tickets in queue order (FR-38)."""
    return db.execute(
        "SELECT * FROM Ticket WHERE clinicId = ? AND status = 'waiting' "
        "AND date(registrationTime) = ? "
        "ORDER BY replace(registrationTime, 'T', ' '), ticketId",
        (clinic_id, today())).fetchall()


def current_ticket(db, clinic_id):
    """The ticket being served now (status = called)."""
    return db.execute(
        "SELECT * FROM Ticket WHERE clinicId = ? AND status = 'called' "
        "ORDER BY callTime DESC LIMIT 1", (clinic_id,)).fetchone()


def is_transferred(ticket):
    return ticket["originalTicketId"] is not None


def next_ticket_number(db, clinic):
    """FR-34: clinic letter + 101, 102 ... (starts again every day)."""
    count = db.execute(
        "SELECT COUNT(*) FROM Ticket WHERE clinicId = ? AND date(registrationTime) = ?",
        (clinic["clinicId"], today())).fetchone()[0]
    return f"{clinic['letter']}-{101 + count}"


def place_in_queue_time(db, clinic_id, special):
    """QueueManager.placeInQueue() - FR-38, FR-39.
    Normal ticket -> end of the queue (now).
    Priority / transferred ticket -> after 'priorityPosition' waiting patients
    (and after the special tickets already waiting).
    The queue is ordered by registrationTime, so we give the ticket a time
    between the two tickets where it must stand."""
    if not special:
        return now_str()

    settings = get_settings(db)
    position = settings["priorityPosition"] if settings else 2
    waiting = waiting_list(db, clinic_id)

    index = position
    for i, t in enumerate(waiting):
        if t["isPriority"] or is_transferred(t):
            index = max(index, i + 1)

    if index >= len(waiting):
        return now_str()

    after = parse_time(waiting[index]["registrationTime"])
    if index == 0:
        new_time = after - timedelta(microseconds=1)
    else:
        before = parse_time(waiting[index - 1]["registrationTime"])
        new_time = before + (after - before) / 2
        if new_time <= before:
            new_time = before + timedelta(microseconds=1)
    return new_time.strftime(TIME_FORMAT)


def move_back(db, ticket_id, clinic_id, places):
    """Move a waiting ticket back 'places' positions (first absence, FR-41)."""
    others = [t for t in waiting_list(db, clinic_id) if t["ticketId"] != ticket_id]
    if places <= 0 or not others:
        return 0
    if places >= len(others):
        new_time = parse_time(others[-1]["registrationTime"]) + timedelta(microseconds=1)
        moved = len(others)
    else:
        a = parse_time(others[places - 1]["registrationTime"])
        b = parse_time(others[places]["registrationTime"])
        new_time = a + (b - a) / 2
        if new_time <= a:
            new_time = a + timedelta(microseconds=1)
        moved = places
    db.execute("UPDATE Ticket SET registrationTime = ? WHERE ticketId = ?",
               (new_time.strftime(TIME_FORMAT), ticket_id))
    return moved


def remaining_minutes(db, clinic):
    """Remaining time of the current patient (0 if nobody is with the doctor).
    If the current patient passes the standard duration we keep adding
    'autoExtensionDuration' minutes (FR-43)."""
    duration = clinic["standardDuration"] or 10
    cur = current_ticket(db, clinic["clinicId"])
    if not cur:
        return 0
    called_at = parse_time(cur["callTime"])
    if not called_at:
        return 0
    passed = (now() - called_at).total_seconds() / 60
    if passed < duration:
        return duration - passed
    settings = get_settings(db)
    return settings["autoExtensionDuration"] if settings else 5


def pause_minutes(clinic):
    """Extra minutes while the queue is paused (FR-11)."""
    if not clinic["isPaused"]:
        return 0
    until = parse_time(clinic["pauseUntil"])
    if until and until > now():
        return (until - now()).total_seconds() / 60
    return 0


def calculate_expected_time(db, clinic, ahead):
    """Clinic.calculateExpectedTime() - FR-42 (always shown as approximate, NFR-22):
    remaining time of the current patient + (patients ahead x standardDuration)."""
    duration = clinic["standardDuration"] or 10
    minutes = pause_minutes(clinic) + remaining_minutes(db, clinic) + ahead * duration
    return now() + timedelta(minutes=minutes)


def position_of(db, ticket):
    """How many waiting patients are before this ticket."""
    ahead = 0
    for t in waiting_list(db, ticket["clinicId"]):
        if t["ticketId"] == ticket["ticketId"]:
            return ahead
        ahead += 1
    return ahead


def wait_minutes(ticket):
    reg = parse_time(ticket["registrationTime"])
    if not reg:
        return 0
    return max(0, int((now() - reg).total_seconds() // 60))


def refresh_pause(db, clinic):
    """Resume the queue automatically when the pause duration is over (FR-11).
    Returns the clinic row as it is now."""
    if clinic["isPaused"]:
        until = parse_time(clinic["pauseUntil"])
        if until and until <= now():
            db.execute("UPDATE Clinic SET isPaused = 0, pauseUntil = NULL WHERE clinicId = ?",
                       (clinic["clinicId"],))
            db.commit()
            return get_clinic(db, clinic["clinicId"])
    return clinic
