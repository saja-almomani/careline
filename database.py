# database.py - CareLine
# This file creates the database tables (same names as the ERD in M2)
# and adds sample data for testing.

import sqlite3
from werkzeug.security import generate_password_hash

DB_NAME = "careline.db"


def get_db():
    """Open a connection to the database. Rows can be read by column name."""
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def create_tables():
    """Create the 5 tables from the ERD."""
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS Clinic (
        clinicId INTEGER PRIMARY KEY AUTOINCREMENT,
        name VARCHAR(50) NOT NULL,
        letter CHAR(2) NOT NULL,
        workingHours VARCHAR(50),
        breakTimes VARCHAR(100),
        lastRegistrationTime TIME,
        standardDuration INT DEFAULT 10,
        isPaused BOOLEAN DEFAULT 0,
        pauseUntil DATETIME,
        isClosed BOOLEAN DEFAULT 0
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS Staff (
        staffId INTEGER PRIMARY KEY AUTOINCREMENT,
        username VARCHAR(50) UNIQUE NOT NULL,
        passwordHash VARCHAR(255) NOT NULL,
        isActive BOOLEAN DEFAULT 1,
        failedAttempts INT DEFAULT 0,
        lockedUntil DATETIME,
        clinicId INT NOT NULL,
        FOREIGN KEY (clinicId) REFERENCES Clinic(clinicId)
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS Administrator (
        adminId INTEGER PRIMARY KEY AUTOINCREMENT,
        username VARCHAR(50) UNIQUE NOT NULL,
        passwordHash VARCHAR(255) NOT NULL,
        failedAttempts INT DEFAULT 0,
        lockedUntil DATETIME
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS Ticket (
        ticketId INTEGER PRIMARY KEY AUTOINCREMENT,
        ticketNumber VARCHAR(10) NOT NULL,
        patientName VARCHAR(100) NOT NULL,
        phone VARCHAR(15),
        isPriority BOOLEAN DEFAULT 0,
        status VARCHAR(15) DEFAULT 'waiting',
        registrationTime DATETIME,
        callTime DATETIME,
        completionTime DATETIME,
        cancelReason VARCHAR(50),
        absentCount INT DEFAULT 0,
        qrCode VARCHAR(64) UNIQUE,
        clinicId INT NOT NULL,
        originalTicketId INT,
        FOREIGN KEY (clinicId) REFERENCES Clinic(clinicId),
        FOREIGN KEY (originalTicketId) REFERENCES Ticket(ticketId)
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS Settings (
        settingsId INTEGER PRIMARY KEY AUTOINCREMENT,
        priorityPosition INT DEFAULT 2,
        absenceDelay INT DEFAULT 3,
        patientAlertTime INT DEFAULT 10,
        elderlyAgeThreshold INT DEFAULT 65,
        longWaitThreshold INT DEFAULT 20,
        autoExtensionDuration INT DEFAULT 5
    )""")

    conn.commit()
    conn.close()


def add_sample_data():
    """Add sample clinics, accounts and settings (only if the tables are empty)."""
    conn = get_db()
    cur = conn.cursor()

    # 4 clinics
    if cur.execute("SELECT COUNT(*) FROM Clinic").fetchone()[0] == 0:
        clinics = [
            ("Internal Medicine", "IM"),
            ("Pediatrics", "PD"),
            ("Dentistry", "DN"),
            ("Ophthalmology", "OP"),
        ]
        for name, letter in clinics:
            cur.execute("""INSERT INTO Clinic
                (name, letter, workingHours, breakTimes, lastRegistrationTime, standardDuration)
                VALUES (?, ?, '08:00-16:00', '12:00-12:30', '15:30', 10)""", (name, letter))

    # one staff account for each clinic (password: 1234)
    if cur.execute("SELECT COUNT(*) FROM Staff").fetchone()[0] == 0:
        staff = [("staff_im", 1), ("staff_pd", 2), ("staff_dn", 3), ("staff_op", 4)]
        for username, clinic_id in staff:
            cur.execute("INSERT INTO Staff (username, passwordHash, clinicId) VALUES (?, ?, ?)",
                        (username, generate_password_hash("1234"), clinic_id))

    # administrator account (password: admin123)
    if cur.execute("SELECT COUNT(*) FROM Administrator").fetchone()[0] == 0:
        cur.execute("INSERT INTO Administrator (username, passwordHash) VALUES (?, ?)",
                    ("admin", generate_password_hash("admin123")))

    # default settings
    if cur.execute("SELECT COUNT(*) FROM Settings").fetchone()[0] == 0:
        cur.execute("INSERT INTO Settings DEFAULT VALUES")

    conn.commit()
    conn.close()


if __name__ == "__main__":
    create_tables()
    add_sample_data()
    print("Database ready: careline.db")
