# CareLine – Smart Queue Management System for Hospital Outpatient Clinics

CIS 240 – Introduction to Software Engineering | Yarmouk University | Dr. Iyad Alazzam
Team: **DevEngine** | Milestone 3 – Development & Implementation

## About
CareLine manages the walk-in queue of four outpatient clinics (Internal Medicine, Pediatrics,
Dentistry, Ophthalmology). Clinic staff register patients and print a ticket with a QR code,
call patients in order, and the patient follows the queue from the tracking page or the
waiting-room screen. The hospital administrator monitors all clinics.

## Technologies
- Python 3 + Flask (web server, Blueprints)
- SQLite (`careline.db`)
- HTML, CSS, JavaScript
- werkzeug password hashing, qrcode library
- GitHub for version control (NFR-25)

## Project Structure

    careline/
    ├── app.py                  # starts the app and connects all parts
    ├── database.py             # creates the tables (ERD) and sample data
    ├── models/
    │   └── queue_manager.py    # QueueManager: shared queue rules
    ├── routes/
    │   ├── auth.py             # login / logout (staff & admin)
    │   ├── admin.py            # admin dashboard
    │   ├── registration.py     # patient registration, printed ticket, search
    │   ├── queue.py            # staff queue management
    │   ├── tracking.py         # patient tracking page (QR)
    │   └── screen.py           # waiting-room screen
    └── templates/              # HTML pages

## How to Run
1. Install the libraries:

        py -m pip install flask "qrcode[pil]"

2. Run the app:

        py app.py

3. Open the browser at: `http://127.0.0.1:5000`

The database `careline.db` and the sample data are created automatically on the first run.
Registration is open during clinic hours only (08:00–15:30 in the sample data).

## Test Accounts
| Role | Username | Password |
|------|----------|----------|
| Hospital Administrator | admin | admin123 |
| Staff – Internal Medicine | staff_im | 1234 |
| Staff – Pediatrics | staff_pd | 1234 |
| Staff – Dentistry | staff_dn | 1234 |
| Staff – Ophthalmology | staff_op | 1234 |

## Main Pages
| Page | URL | User |
|------|-----|------|
| Login | `/login` | Staff, Administrator |
| Admin Dashboard | `/admin` | Administrator |
| Register Patient | `/staff/register` | Staff |
| Queue Management | `/staff/queue` | Staff |
| Search / Reprint | `/staff/search` | Staff |
| Printed Ticket | `/ticket/<id>` | Staff |
| Patient Tracking | `/track/<qr_code>` | Patient (no login) |
| Waiting-Room Screen | `/screen/<clinic_id>` | Patient (view only) |

## Team Members
| # | Name | Student ID | Part |
|---|------|-----------|------|
| 1 | Saja Ahmad Almomani (Team Leader) | 2025901117 | Database, login, admin, integration |
| 2 | Sura Ahmad Almomani | 2025901116 | |
| 3 | Israa Akram AlQawasmeh | 2025903114 | |
| 4 | Raneem Abdul Rahman Rababa'a | 2024905141 | |
| 5 | Shahed Miqdad | 2023905303 | |
