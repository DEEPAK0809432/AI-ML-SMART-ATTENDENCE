"""
Authentication module for AttendAI multi-tenant platform.
Handles user registration, login, logout, and session management.
"""

import uuid
import bcrypt
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user

import database

# Flask-Login setup
login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please log in to access this page."
login_manager.login_message_category = "danger"

auth_bp = Blueprint("auth", __name__)


# ------------------------------------------------------------------
# User class for Flask-Login
# ------------------------------------------------------------------

class User(UserMixin):
    def __init__(self, user_doc):
        self.id = user_doc.get("user_id") or str(user_doc.get("_id", ""))
        self.user_id = self.id
        self.email = user_doc["email"]
        self.name = user_doc["name"]
        self.role = user_doc["role"]
        self.org_id = user_doc["org_id"]


@login_manager.user_loader
def load_user(user_id):
    doc = database.get_user_by_id(user_id)
    if doc:
        return User(doc)
    return None


def get_current_org_id():
    """Helper to get the current logged-in user's org_id."""
    if current_user.is_authenticated:
        return current_user.org_id
    return None


# ------------------------------------------------------------------
# Routes
# ------------------------------------------------------------------

@auth_bp.route("/")
def landing():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return render_template("landing.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user_doc = database.get_user_by_email(email)
        if not user_doc:
            flash("Invalid email or password.", "danger")
            return redirect(url_for("auth.login"))

        if not bcrypt.checkpw(password.encode("utf-8"), user_doc["password_hash"].encode("utf-8")):
            flash("Invalid email or password.", "danger")
            return redirect(url_for("auth.login"))

        user = User(user_doc)
        login_user(user, remember=True)
        flash(f"Welcome back, {user.name}!", "success")

        next_page = request.args.get("next")
        return redirect(next_page or url_for("dashboard"))

    return render_template("login.html")


@auth_bp.route("/signup", methods=["GET", "POST"])
def signup():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        org_name = request.form.get("org_name", "").strip()
        org_type = request.form.get("org_type", "College")
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        # Validation
        if not all([org_name, name, email, password]):
            flash("All fields are required.", "danger")
            return redirect(url_for("auth.signup"))

        if password != confirm:
            flash("Passwords do not match.", "danger")
            return redirect(url_for("auth.signup"))

        if len(password) < 6:
            flash("Password must be at least 6 characters.", "danger")
            return redirect(url_for("auth.signup"))

        if database.get_user_by_email(email):
            flash("An account with this email already exists.", "danger")
            return redirect(url_for("auth.signup"))

        # Determine member label based on org type
        member_labels = {
            "College": "Students",
            "School": "Students",
            "Office": "Employees",
            "Workplace": "Employees",
            "Job Site": "Workers",
        }
        member_label = member_labels.get(org_type, "Members")

        # Create organization
        org_id = str(uuid.uuid4())[:12]
        database.create_organization(org_id, org_name, org_type, member_label)

        # Create admin user
        user_id = str(uuid.uuid4())[:12]
        password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        database.create_user(user_id, email, password_hash, name, "admin", org_id)

        # Log them in
        user_doc = database.get_user_by_email(email)
        user = User(user_doc)
        login_user(user, remember=True)

        flash(f"Welcome to AttendAI! Your organization '{org_name}' has been created.", "success")
        return redirect(url_for("dashboard"))

    return render_template("signup.html")


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.landing"))


@auth_bp.route("/manage-users")
@login_required
def manage_users():
    if current_user.role != "admin":
        flash("Only admins can manage users.", "danger")
        return redirect(url_for("dashboard"))

    org = database.get_organization(current_user.org_id)
    users = database.get_users_by_org(current_user.org_id)
    return render_template("manage_users.html", org=org, users=users)


@auth_bp.route("/users/add", methods=["POST"])
@login_required
def add_user():
    if current_user.role != "admin":
        flash("Only admins can add users.", "danger")
        return redirect(url_for("dashboard"))

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    role = request.form.get("role", "staff")

    if not all([name, email, password]):
        flash("All fields are required.", "danger")
        return redirect(url_for("auth.manage_users"))

    if database.get_user_by_email(email):
        flash("An account with this email already exists.", "danger")
        return redirect(url_for("auth.manage_users"))

    user_id = str(uuid.uuid4())[:12]
    password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    database.create_user(user_id, email, password_hash, name, role, current_user.org_id)

    flash(f"User '{name}' has been added as {role}.", "success")
    return redirect(url_for("auth.manage_users"))


@auth_bp.route("/users/delete/<user_id>", methods=["POST"])
@login_required
def delete_user(user_id):
    if current_user.role != "admin":
        flash("Only admins can delete users.", "danger")
        return redirect(url_for("dashboard"))

    if user_id == current_user.user_id:
        flash("You cannot delete your own account.", "danger")
        return redirect(url_for("auth.manage_users"))

    database.delete_user(user_id, current_user.org_id)
    flash("User has been deleted.", "success")
    return redirect(url_for("auth.manage_users"))
