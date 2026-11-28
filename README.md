<<<<<<< HEAD
# Online Quiz Portal

A beginner-friendly Flask and SQLite quiz portal for students and teachers. Students can attempt each multiple-choice quiz once; answers are scored automatically using +4 for correct, -1 for wrong, and 0 for unanswered, with a final score floor of zero. Teachers can review all students and quiz results.

## Architecture

- `app.py`: Flask application factory, authentication, role-protected routes, quiz submission, and grading.
- `database.py` and `schema.sql`: SQLite access, schema creation, foreign keys, and repeatable demo seed data.
- `templates/`: separate Jinja pages for login, student/teacher dashboards, quiz, results, and errors.
- `static/css/style.css`: responsive interface styles.
- `tests/test_app.py`: focused integration tests using temporary SQLite databases.

## Database design

`users` stores a unique username, Werkzeug password hash, role, failed-login count, and lock state. `quizzes` has many `questions`. Each student's `attempts` row records the score, percentage, grade, answer counts, and timestamp. A unique constraint on `(student_id, quiz_id)` prevents a second submission. `answers` stores each selected option and references its attempt and question. SQLite foreign keys and checks guard relationships and valid values. Correct answers are not included in the question data sent to student templates.

## Setup on Windows

Python 3.10+ is recommended. Flask is the only external runtime dependency; SQLite and Werkzeug are included/installed with Flask.

```powershell
cd online_quiz_portal
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python init_db.py
python app.py
```

Open `http://127.0.0.1:5000`.

The app also initializes/seeds the default database when run directly. `python init_db.py` is useful for a separate, explicit setup step. Demo data is inserted only when its matching user or quiz is absent.

## Demo accounts

| Role | Username | Password |
|---|---|---|
| Student | `student1` | `Student@123` |
| Student | `student2` | `Student@123` |
| Teacher | `teacher1` | `Teacher@123` |

Three consecutive wrong passwords lock that existing account; the lock state is persisted in SQLite. For a local demonstration, clear `failed_attempts` and `is_locked` in the `users` table to unlock it. Do not use demo credentials in production.

## Security and production notes

Passwords are hashed with Werkzeug. Forms use a session CSRF token, login sessions are cleared on login/logout, role checks protect routes, and submissions are rechecked inside a SQLite write transaction. Set a random `SECRET_KEY` environment variable before deployment; set `COOKIE_SECURE=true` when serving exclusively over HTTPS. The built-in Flask development server is for local demonstration only.

## Tests

```powershell
python -m unittest discover -s tests -v
```
=======
# Online-Quiz-Portal
Online MCQ Quiz Portal using Python, Flask and SQLite
>>>>>>> 4df5641dd97bc6fd54b9b779fee58541c6cc74c4
