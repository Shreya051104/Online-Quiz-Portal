"""SQLite connection, schema initialization, and demo data helpers."""

import sqlite3
from pathlib import Path

from flask import current_app, g
from werkzeug.security import generate_password_hash


def get_db():
    """Return one SQLite connection per request, enabling foreign keys."""
    if "db" not in g:
        db_path = current_app.config["DATABASE"]
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        g.db = sqlite3.connect(db_path, timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error=None):
    """Close the request-scoped connection, if one was opened."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create all application tables and indexes."""
    db = get_db()
    schema_path = Path(current_app.root_path) / "schema.sql"
    db.executescript(schema_path.read_text(encoding="utf-8"))
    db.commit()


def seed_demo_data():
    """Insert repeatable demo accounts and quizzes when the database is empty."""
    db = get_db()
    users = [
        ("student1", generate_password_hash("Student@123"), "student"),
        ("student2", generate_password_hash("Student@123"), "student"),
        ("teacher1", generate_password_hash("Teacher@123"), "teacher"),
    ]
    db.executemany(
        "INSERT OR IGNORE INTO users (username, password_hash, role) VALUES (?, ?, ?)",
        users,
    )

    quiz_count = db.execute("SELECT COUNT(*) FROM quizzes").fetchone()[0]
    if quiz_count == 0:
        quiz_data = [
            (
                "Python Fundamentals",
                "Core Python syntax, data types, and control flow.",
                [
                    ("Which keyword defines a function in Python?", "func", "def", "function", "lambda", "B"),
                    ("Which data type is immutable?", "List", "Dictionary", "Set", "Tuple", "D"),
                    ("What does len('quiz') return?", "3", "4", "5", "Error", "B"),
                    ("Which symbol starts a single-line comment?", "//", "/*", "#", "--", "C"),
                    ("What is the result of 3 ** 2?", "6", "8", "9", "Error", "C"),
                ],
            ),
            (
                "Web and Flask Basics",
                "A short introduction to HTTP, Flask, and templates.",
                [
                    ("Which HTTP method is commonly used to submit form data?", "GET", "POST", "TRACE", "HEAD", "B"),
                    ("Which Flask helper renders a template?", "render_template", "make_page", "show_html", "template", "A"),
                    ("What does HTTP status code 404 mean?", "Success", "Forbidden", "Not Found", "Redirect", "C"),
                    ("Which file convention stores Flask templates?", "views/", "templates/", "pages/", "html/", "B"),
                    ("What is Flask's default template engine?", "Mako", "Jinja", "Django", "Chameleon", "B"),
                ],
            ),
            (
                "Database Essentials",
                "Practice basic relational database concepts.",
                [
                    ("What uniquely identifies a row in a table?", "Foreign key", "Index", "Primary key", "View", "C"),
                    ("Which SQL command reads rows?", "GET", "SELECT", "FETCH TABLE", "OPEN", "B"),
                    ("What does a foreign key represent?", "A password", "A relationship to another table", "A file path", "A duplicate row", "B"),
                    ("Which clause filters grouped results?", "WHERE", "ORDER BY", "HAVING", "LIMIT", "C"),
                    ("Which SQLite type is suitable for text?", "TEXT", "STRING()", "CHARACTER LARGE", "WORDS", "A"),
                ],
            ),
        ]
        for title, description, questions in quiz_data:
            cursor = db.execute(
                "INSERT INTO quizzes (title, description) VALUES (?, ?)",
                (title, description),
            )
            db.executemany(
                """INSERT INTO questions
                   (quiz_id, question_text, option_a, option_b, option_c, option_d, correct_answer)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [
                    (cursor.lastrowid, question, a, b, c, d, answer)
                    for question, a, b, c, d, answer in questions
                ],
            )
    db.commit()


def init_and_seed():
    """Create schema and add demo data."""
    init_db()
    seed_demo_data()
