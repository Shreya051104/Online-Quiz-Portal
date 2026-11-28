"""Online Quiz Portal: Flask routes, authentication, and quiz scoring."""
import hmac
import os
import secrets
import sqlite3
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

from database import close_db, get_db, init_and_seed


MAX_LOGIN_ATTEMPTS = 3
CHOICES = {"A", "B", "C", "D"}
POINTS_PER_QUESTION = 4


def create_app(test_config=None):
    """Build and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-this-secret"),
        DATABASE=str(Path(app.root_path) / "quiz.db"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "").lower() == "true",
    )
    if test_config:
        app.config.update(test_config)
    app.teardown_appcontext(close_db)

    @app.before_request
    def ensure_csrf_token():
        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_urlsafe(32)

    @app.context_processor
    def inject_template_values():
        return {"csrf_token": session.get("_csrf_token", "")}

    @app.route("/", methods=["GET", "POST"])
    def login():
        if session.get("user_id"):
            return redirect(url_for("dashboard"))
        logged_out = request.args.get("logged_out") == "1"
        if request.method == "POST":
            if not valid_csrf_token():
                abort(400, description="Your form expired. Please try again.")

            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            if not username or not password or len(username) > 80:
                flash("Enter both your username and password.", "error")
                return render_template("login.html", logged_out=logged_out), 400

            db = get_db()
            user = db.execute(
                "SELECT * FROM users WHERE username = ?", (username,)
            ).fetchone()
            if user is None:
                flash("Incorrect username or password.", "error")
            elif user["is_locked"]:
                flash("This account is locked after 3 failed attempts. Contact your teacher.", "error")
            elif not check_password_hash(user["password_hash"], password):
                attempts = min(user["failed_attempts"] + 1, MAX_LOGIN_ATTEMPTS)
                locked = int(attempts >= MAX_LOGIN_ATTEMPTS)
                db.execute(
                    "UPDATE users SET failed_attempts = ?, is_locked = ? WHERE id = ?",
                    (attempts, locked, user["id"]),
                )
                db.commit()
                if locked:
                    flash("Account locked after 3 failed attempts. Contact your teacher.", "error")
                else:
                    flash("Incorrect username or password.", "error")
            else:
                db.execute(
                    "UPDATE users SET failed_attempts = 0 WHERE id = ?", (user["id"],)
                )
                db.commit()
                session.clear()
                session["user_id"] = user["id"]
                session["username"] = user["username"]
                session["role"] = user["role"]
                session["_csrf_token"] = secrets.token_urlsafe(32)
                flash("Welcome back, {}.".format(user["username"]), "success")
                return redirect(url_for("dashboard"))
        return render_template("login.html", logged_out=logged_out)

    @app.route("/dashboard")
    @login_required
    def dashboard():
        if session["role"] == "teacher":
            return redirect(url_for("teacher_dashboard"))
        return redirect(url_for("student_dashboard"))

    @app.route("/student")
    @role_required("student")
    def student_dashboard():
        db = get_db()
        quizzes = db.execute(
            """SELECT q.id, q.title, q.description, COUNT(qu.id) AS question_count,
                      a.id AS attempt_id
               FROM quizzes q
               LEFT JOIN questions qu ON qu.quiz_id = q.id
               LEFT JOIN attempts a ON a.quiz_id = q.id AND a.student_id = ?
               GROUP BY q.id
               ORDER BY q.id""",
            (session["user_id"],),
        ).fetchall()
        attempts = db.execute(
            """SELECT a.*, q.title AS quiz_title
               FROM attempts a JOIN quizzes q ON q.id = a.quiz_id
               WHERE a.student_id = ? ORDER BY a.attempted_at DESC, a.id DESC""",
            (session["user_id"],),
        ).fetchall()
        total_quizzes = len(quizzes)
        attempted_count = len(attempts)
        return render_template(
            "student_dashboard.html",
            quizzes=quizzes,
            attempts=attempts,
            total_quizzes=total_quizzes,
            attempted_count=attempted_count,
            remaining_count=total_quizzes - attempted_count,
        )

    @app.route("/teacher")
    @role_required("teacher")
    def teacher_dashboard():
        db = get_db()
        students = db.execute(
            "SELECT id, username FROM users WHERE role = 'student' ORDER BY username"
        ).fetchall()
        quizzes = db.execute(
            """SELECT q.id, q.title, q.description, COUNT(qu.id) AS question_count
               FROM quizzes q LEFT JOIN questions qu ON qu.quiz_id = q.id
               GROUP BY q.id ORDER BY q.id"""
        ).fetchall()
        report_rows = db.execute(
            """SELECT s.id AS student_id, s.username, q.id AS quiz_id, q.title,
                      a.score, a.percentage, a.grade, a.attempted_at
               FROM users s CROSS JOIN quizzes q
               LEFT JOIN attempts a ON a.student_id = s.id AND a.quiz_id = q.id
               WHERE s.role = 'student'
               ORDER BY s.username, q.title"""
        ).fetchall()
        return render_template(
            "teacher_dashboard.html",
            students=students,
            quizzes=quizzes,
            report_rows=report_rows,
        )

    @app.route("/quiz/<int:quiz_id>", methods=["GET", "POST"])
    @role_required("student")
    def attempt_quiz(quiz_id):
        db = get_db()
        quiz = db.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
        if quiz is None:
            abort(404)
        existing_attempt = db.execute(
            "SELECT id FROM attempts WHERE student_id = ? AND quiz_id = ?",
            (session["user_id"], quiz_id),
        ).fetchone()
        if existing_attempt:
            flash("You have already submitted this quiz. Each quiz can only be attempted once.", "error")
            return redirect(url_for("result", attempt_id=existing_attempt["id"]))

        # Correct-answer data is deliberately excluded from the student query.
        questions = db.execute(
            """SELECT id, question_text, option_a, option_b, option_c, option_d
               FROM questions WHERE quiz_id = ? ORDER BY id""",
            (quiz_id,),
        ).fetchall()
        if not questions:
            abort(404, description="This quiz does not contain any questions.")

        if request.method == "POST":
            if not valid_csrf_token():
                abort(400, description="Your form expired. Please try again.")
            answers_by_id = {}
            for question in questions:
                selected = request.form.get("question_{}".format(question["id"]), "")
                if selected:
                    if selected not in CHOICES:
                        abort(400, description="An answer contained an invalid option.")
                    answers_by_id[question["id"]] = selected
            if not answers_by_id:
                flash("Please answer at least one question before submitting.", "error")
                return render_template("quiz.html", quiz=quiz, questions=questions), 400

            try:
                db.execute("BEGIN IMMEDIATE")
                # Re-check inside the write transaction to prevent concurrent submissions.
                prior_attempt = db.execute(
                    "SELECT id FROM attempts WHERE student_id = ? AND quiz_id = ?",
                    (session["user_id"], quiz_id),
                ).fetchone()
                if prior_attempt:
                    db.rollback()
                    flash("This quiz has already been submitted.", "error")
                    return redirect(url_for("result", attempt_id=prior_attempt["id"]))
                correct_answers = {
                    row["id"]: row["correct_answer"]
                    for row in db.execute(
                        "SELECT id, correct_answer FROM questions WHERE quiz_id = ?",
                        (quiz_id,),
                    ).fetchall()
                }
                correct_count = sum(
                    answers_by_id.get(question_id) == correct_answer
                    for question_id, correct_answer in correct_answers.items()
                )
                wrong_count = sum(
                    question_id in answers_by_id
                    and answers_by_id[question_id] != correct_answer
                    for question_id, correct_answer in correct_answers.items()
                )
                unanswered_count = len(correct_answers) - len(answers_by_id)
                score = max(0, correct_count * POINTS_PER_QUESTION - wrong_count)
                total_marks = len(correct_answers) * POINTS_PER_QUESTION
                percentage = (score / total_marks) * 100
                grade = calculate_grade(percentage)
                cursor = db.execute(
                    """INSERT INTO attempts
                       (student_id, quiz_id, score, percentage, grade, correct_count,
                        wrong_count, unanswered_count)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        session["user_id"],
                        quiz_id,
                        score,
                        percentage,
                        grade,
                        correct_count,
                        wrong_count,
                        unanswered_count,
                    ),
                )
                attempt_id = cursor.lastrowid
                db.executemany(
                    """INSERT INTO answers (attempt_id, question_id, selected_answer)
                       VALUES (?, ?, ?)""",
                    [
                        (attempt_id, question["id"], answers_by_id.get(question["id"]))
                        for question in questions
                    ],
                )
                db.commit()
            except sqlite3.IntegrityError:
                db.rollback()
                flash("This quiz has already been submitted.", "error")
                prior_attempt = db.execute(
                    "SELECT id FROM attempts WHERE student_id = ? AND quiz_id = ?",
                    (session["user_id"], quiz_id),
                ).fetchone()
                if prior_attempt:
                    return redirect(url_for("result", attempt_id=prior_attempt["id"]))
                raise
            return redirect(url_for("result", attempt_id=attempt_id))

        return render_template("quiz.html", quiz=quiz, questions=questions)

    @app.route("/result/<int:attempt_id>")
    @login_required
    def result(attempt_id):
        db = get_db()
        attempt = db.execute(
            """SELECT a.*, q.title AS quiz_title, u.username
               FROM attempts a JOIN quizzes q ON q.id = a.quiz_id
               JOIN users u ON u.id = a.student_id WHERE a.id = ?""",
            (attempt_id,),
        ).fetchone()
        if attempt is None:
            abort(404)
        if session["role"] == "student" and attempt["student_id"] != session["user_id"]:
            abort(403)
        return render_template("result.html", attempt=attempt)

    @app.route("/logout", methods=["POST"])
    @login_required
    def logout():
        if not valid_csrf_token():
            abort(400, description="Your form expired. Please try again.")
        session.clear()
        return redirect(url_for("login", logged_out="1"))

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("error.html", code=403, message="You do not have permission to view this page."), 403

    @app.errorhandler(404)
    def not_found(error):
        message = getattr(error, "description", "The page you requested could not be found.")
        return render_template("error.html", code=404, message=message), 404

    @app.errorhandler(400)
    def bad_request(error):
        message = getattr(error, "description", "The submitted request was invalid.")
        return render_template("error.html", code=400, message=message), 400

    if app.config.get("AUTO_INIT_DB"):
        with app.app_context():
            init_and_seed()
    return app


def login_required(view_function):
    """Redirect visitors to login before they reach a protected page."""
    @wraps(view_function)
    def wrapped_view(**kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))
        return view_function(**kwargs)

    return wrapped_view


def role_required(role):
    """Require authentication and a specific account role."""
    def decorator(view_function):
        @wraps(view_function)
        @login_required
        def wrapped_view(**kwargs):
            if session.get("role") != role:
                abort(403)
            return view_function(**kwargs)

        return wrapped_view

    return decorator


def valid_csrf_token():
    """Validate form submissions against the token stored in the session."""
    submitted_token = request.form.get("csrf_token", "")
    expected_token = session.get("_csrf_token", "")
    return bool(submitted_token and expected_token and hmac.compare_digest(submitted_token, expected_token))


def calculate_grade(percentage):
    """Return the letter grade for a percentage."""
    if percentage >= 80:
        return "A"
    if percentage >= 60:
        return "B"
    if percentage >= 40:
        return "C"
    return "Fail"


app = create_app()


if __name__ == "__main__":
    if not os.environ.get("SECRET_KEY"):
        print("Warning: set SECRET_KEY to a long random value before deployment.")
    with app.app_context():
        init_and_seed()
    app.run(debug=os.environ.get("FLASK_DEBUG", "").lower() == "true")
