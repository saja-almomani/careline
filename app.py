# app.py - CareLine main file
# Starts the Flask app and connects all parts (blueprints) together.

from flask import Flask, redirect, url_for
from database import create_tables, add_sample_data

app = Flask(__name__)
app.secret_key = "careline-devengine-2026"   # needed for login sessions

# make sure the database and sample data exist
create_tables()
add_sample_data()

# ---- Team Leader parts ----
from routes.auth import auth_bp
from routes.admin import admin_bp
app.register_blueprint(auth_bp)
app.register_blueprint(admin_bp)

# ---- Team members' parts ----
# Each part is loaded only if its file exists, so the app runs
# even before all parts are added.
try:
    from routes.registration import registration_bp   # Member 1
    app.register_blueprint(registration_bp)
except ImportError as e:
    print("Registration part not added yet:", e)

try:
    from routes.queue import queue_bp                 # Member 2
    app.register_blueprint(queue_bp)
except ImportError as e:
    print("Queue part not added yet:", e)

try:
    from routes.tracking import tracking_bp           # Member 3
    app.register_blueprint(tracking_bp)
except ImportError as e:
    print("Tracking part not added yet:", e)

try:
    from routes.screen import screen_bp               # Member 4
    app.register_blueprint(screen_bp)
except ImportError as e:
    print("Screen part not added yet:", e)


@app.route("/")
def home():
    # the home page opens the login page
    return redirect(url_for("auth.login"))


if __name__ == "__main__":
    app.run(debug=True)