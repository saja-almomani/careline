# app.py - CareLine main file
# Starts the Flask app and connects all parts (blueprints) together.

from flask import Flask, redirect, url_for
from database import create_tables, add_sample_data

from routes.auth import auth_bp                   # Team Leader: login / logout
from routes.admin import admin_bp                 # Team Leader: admin dashboard
from routes.registration import registration_bp   # Member 1: registration + ticket
from routes.queue import queue_bp                 # Member 2: queue management
from routes.tracking import tracking_bp           # Member 3: patient tracking page
from routes.screen import screen_bp               # Member 4: waiting-room screen

app = Flask(__name__)
app.secret_key = "careline-devengine-2026"   # needed for login sessions

# make sure the database and sample data exist
create_tables()
add_sample_data()

for bp in (auth_bp, admin_bp, registration_bp, queue_bp, tracking_bp, screen_bp):
    app.register_blueprint(bp)


@app.route("/")
def home():
    # the home page opens the login page
    return redirect(url_for("auth.login"))


if __name__ == "__main__":
    # host="0.0.0.0" lets a phone on the same Wi-Fi open the tracking page
    app.run(debug=True, host="0.0.0.0")
