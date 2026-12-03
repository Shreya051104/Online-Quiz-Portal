# Online Quiz Portal

A Flask and SQLite web application for students and teachers. Students can attempt each multiple-choice quiz once, receive automatic scoring, and review their results. Teachers can review student attempts and quiz results.

## Features

- Student and teacher roles with separate dashboards.
- Multiple-choice quizzes with one attempt per student per quiz.
- Automatic scoring: **+4** for a correct answer, **−1** for a wrong answer, and **0** for an unanswered question; final scores have a floor of zero.
- Teacher view of students, quizzes, and results.
- Account lockout after three consecutive incorrect password attempts.
- Password hashing, session handling, CSRF protection, and role-protected routes.
- SQLite storage with foreign-key constraints and repeatable demo seed data.

## Technology stack

- Python 3.10+
- Flask 3.1
- SQLite
- Jinja2 templates
- HTML, CSS, and JavaScript
- Werkzeug security utilities

## Repository structure

- `app.py` — Flask application, authentication, role-protected routes, quiz submission, and grading.
- `database.py` and `schema.sql` — SQLite access and database schema.
- `init_db.py` — explicit database initialization and demo seed setup.
- `templates/` — login, dashboards, quiz, results, and error pages.
- `static/css/style.css` — responsive interface styles.
- `tests/test_app.py` — integration tests using temporary SQLite databases.

## Run locally on Windows

1. Clone the repository:

   ```powershell
   git clone https://github.com/Shreya051104/flask-online-quiz-portal.git
   cd flask-online-quiz-portal
   ```

2. Create and activate a virtual environment:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. Install dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

4. Initialize the database and start the app:

   ```powershell
   python init_db.py
   python app.py
   ```

5. Open [http://127.0.0.1:5000](http://127.0.0.1:5000).

The application also initializes and seeds its default database when run directly. Running `python init_db.py` first is an explicit setup option.

## Demo accounts

| Role | Username | Password |
|---|---|---|
| Student | `student1` | `Student@123` |
| Student | `student2` | `Student@123` |
| Teacher | `teacher1` | `Teacher@123` |

These credentials are for local demonstration only. Do not use them in a deployed application.

Three consecutive incorrect passwords lock an existing account. For a local demo reset, clear `failed_attempts` and `is_locked` in the `users` table.

## Tests

Run the integration tests with:

```powershell
python -m unittest discover -s tests -v
```

## Security and production notes

- Passwords are hashed using Werkzeug.
- Forms use a session CSRF token.
- Login sessions are cleared on login and logout.
- Role checks protect application routes.
- Quiz submissions are rechecked inside a SQLite write transaction.
- Set a strong, random `SECRET_KEY` environment variable before deployment.
- Set `COOKIE_SECURE=true` when serving exclusively over HTTPS.
- The built-in Flask development server is intended for local demonstration, not production hosting.

## Author

**Shreya Tripathi**

- [GitHub](https://github.com/Shreya051104)
- [LinkedIn](https://www.linkedin.com/in/shreya-tripathi-570468358)
- [Portfolio](https://shreya-tripathi.vercel.app)
