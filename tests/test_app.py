import os
import tempfile
import unittest

from app import calculate_grade, create_app
from database import init_and_seed


class QuizPortalTests(unittest.TestCase):
    def setUp(self):
        handle, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret",
                "DATABASE": self.db_path,
            }
        )
        with self.app.app_context():
            init_and_seed()
        self.client = self.app.test_client()

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def csrf_token(self):
        with self.client.session_transaction() as session:
            token = session.get("_csrf_token")
        if token is None:
            response = self.client.get("/")
            self.assertEqual(response.status_code, 200)
            with self.client.session_transaction() as session:
                token = session["_csrf_token"]
        return token

    def login(self, username="student1", password="Student@123"):
        token = self.csrf_token()
        return self.client.post(
            "/",
            data={"username": username, "password": password, "csrf_token": token},
            follow_redirects=True,
        )

    def quiz_question_ids(self, quiz_id=1):
        with self.app.app_context():
            from database import get_db

            return [
                row["id"]
                for row in get_db()
                .execute("SELECT id FROM questions WHERE quiz_id = ? ORDER BY id", (quiz_id,))
                .fetchall()
            ]

    def quiz_questions(self, quiz_id):
        with self.app.app_context():
            from database import get_db

            return get_db().execute(
                "SELECT id, correct_answer FROM questions WHERE quiz_id = ? ORDER BY id",
                (quiz_id,),
            ).fetchall()

    def test_incorrect_login_message_and_success_resets_failed_attempts(self):
        token = self.csrf_token()
        response = self.client.post(
            "/",
            data={"username": "student1", "password": "wrong", "csrf_token": token},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Incorrect username or password.", response.data)

        for _ in range(1):
            token = self.csrf_token()
            self.client.post(
                "/",
                data={"username": "student1", "password": "wrong", "csrf_token": token},
            )
        with self.app.app_context():
            from database import get_db

            user = get_db().execute(
                "SELECT failed_attempts, password_hash FROM users WHERE username = 'student1'"
            ).fetchone()
            self.assertEqual(user["failed_attempts"], 2)
            self.assertNotEqual(user["password_hash"], "Student@123")

        self.login()
        with self.app.app_context():
            from database import get_db

            user = get_db().execute(
                "SELECT failed_attempts, is_locked FROM users WHERE username = 'student1'"
            ).fetchone()
            self.assertEqual(user["failed_attempts"], 0)
            self.assertEqual(user["is_locked"], 0)

    def test_correct_and_wrong_answers_score_and_save_result(self):
        self.login()
        questions = self.quiz_question_ids()
        response = self.client.post(
            "/quiz/1",
            data={
                "csrf_token": self.csrf_token(),
                "question_{}".format(questions[0]): "B",
                "question_{}".format(questions[1]): "A",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b">3<", response.data)
        self.assertIn(b"Correct", response.data)
        with self.app.app_context():
            from database import get_db

            result = get_db().execute("SELECT * FROM attempts").fetchone()
            self.assertEqual(result["correct_count"], 1)
            self.assertEqual(result["wrong_count"], 1)
            self.assertEqual(result["unanswered_count"], 3)
            self.assertEqual(result["score"], 3)
            self.assertEqual(result["percentage"], 15.0)
            self.assertEqual(result["grade"], "Fail")

    def test_exact_persisted_scores_and_grade_boundaries(self):
        self.login()
        boundary_cases = [
            (1, 4, 16, 80.0, "A"),
            (2, 3, 12, 60.0, "B"),
            (3, 2, 8, 40.0, "C"),
        ]
        for quiz_id, correct_to_select, expected_score, expected_percentage, expected_grade in boundary_cases:
            data = {"csrf_token": self.csrf_token()}
            questions = self.quiz_questions(quiz_id)
            for question in questions[:correct_to_select]:
                data["question_{}".format(question["id"])] = question["correct_answer"]
            response = self.client.post(
                "/quiz/{}".format(quiz_id), data=data, follow_redirects=True
            )
            self.assertEqual(response.status_code, 200)

            with self.app.app_context():
                from database import get_db

                attempt = get_db().execute(
                    "SELECT * FROM attempts WHERE quiz_id = ?", (quiz_id,)
                ).fetchone()
                self.assertEqual(attempt["score"], expected_score)
                self.assertEqual(attempt["percentage"], expected_percentage)
                self.assertEqual(attempt["grade"], expected_grade)
                self.assertEqual(attempt["correct_count"], correct_to_select)
                self.assertEqual(
                    attempt["unanswered_count"], len(questions) - correct_to_select
                )

    def test_score_never_goes_below_zero_and_grade_boundaries(self):
        self.login()
        question_ids = self.quiz_question_ids()
        data = {"csrf_token": self.csrf_token()}
        for question_id in question_ids:
            data["question_{}".format(question_id)] = "A"
        response = self.client.post("/quiz/1", data=data, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        with self.app.app_context():
            from database import get_db

            result = get_db().execute("SELECT score, grade FROM attempts").fetchone()
            self.assertEqual(result["score"], 0)
            self.assertEqual(result["grade"], "Fail")
        self.assertEqual(calculate_grade(80), "A")
        self.assertEqual(calculate_grade(60), "B")
        self.assertEqual(calculate_grade(40), "C")
        self.assertEqual(calculate_grade(39.99), "Fail")

    def test_login_lockout_and_successful_login(self):
        for _ in range(3):
            token = self.csrf_token()
            self.client.post(
                "/",
                data={"username": "student1", "password": "wrong", "csrf_token": token},
            )
        with self.app.app_context():
            from database import get_db

            user = get_db().execute(
                "SELECT failed_attempts, is_locked FROM users WHERE username = 'student1'"
            ).fetchone()
            self.assertEqual(user["failed_attempts"], 3)
            self.assertEqual(user["is_locked"], 1)
        response = self.login()
        self.assertIn(b"locked", response.data.lower())

    def test_protected_routes_role_access_and_logout(self):
        self.assertEqual(self.client.get("/student").status_code, 302)
        self.login()
        self.assertEqual(self.client.get("/teacher").status_code, 403)
        self.client.post(
            "/logout", data={"csrf_token": self.csrf_token()}
        )
        self.login("teacher1", "Teacher@123")
        self.assertEqual(self.client.get("/teacher").status_code, 200)
        self.assertEqual(self.client.get("/quiz/1").status_code, 403)
        response = self.client.post(
            "/logout", data={"csrf_token": self.csrf_token()}
        )
        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction() as session:
            self.assertEqual(dict(session), {})
        login_page = self.client.get(response.headers["Location"])
        self.assertIn(b"You have been logged out.", login_page.data)
        self.assertEqual(self.client.get("/student").status_code, 302)

    def test_student_quiz_list_all_unanswered_duplicate_and_teacher_block(self):
        self.login()
        dashboard = self.client.get("/student")
        self.assertIn(b"Available", dashboard.data)
        quiz_page = self.client.get("/quiz/1")
        self.assertEqual(quiz_page.status_code, 200)
        self.assertNotIn(b'name="correct_answer"', quiz_page.data)
        question_ids = self.quiz_question_ids()
        response = self.client.post(
            "/quiz/1",
            data={"csrf_token": self.csrf_token()},
        )
        self.assertEqual(response.status_code, 400)
        with self.app.app_context():
            from database import get_db

            self.assertEqual(
                get_db().execute("SELECT COUNT(*) FROM attempts").fetchone()[0], 0
            )
        data = {"csrf_token": self.csrf_token(), "question_{}".format(question_ids[0]): "B"}
        self.assertEqual(self.client.post("/quiz/1", data=data).status_code, 302)
        duplicate = self.client.post("/quiz/1", data=data)
        self.assertEqual(duplicate.status_code, 302)
        with self.app.app_context():
            from database import get_db

            self.assertEqual(
                get_db().execute("SELECT COUNT(*) FROM attempts").fetchone()[0], 1
            )
            answers = get_db().execute(
                "SELECT selected_answer FROM answers ORDER BY id"
            ).fetchall()
            self.assertEqual(len(answers), 5)
            self.assertEqual(
                sum(answer["selected_answer"] is None for answer in answers), 4
            )
        student_dashboard = self.client.get("/student")
        self.assertEqual(student_dashboard.status_code, 200)
        self.assertIn(b"Attempted", student_dashboard.data)
        self.assertIn(b"Python Fundamentals", student_dashboard.data)
        self.assertIn(b"Past attempts", student_dashboard.data)
        self.assertIn(b">4<", student_dashboard.data)
        self.assertIn(b"20.0%", student_dashboard.data)
        self.assertIn(b"Fail", student_dashboard.data)
        with self.client.session_transaction() as session:
            session.clear()
        self.login("teacher1", "Teacher@123")
        teacher_page = self.client.get("/teacher")
        self.assertEqual(teacher_page.status_code, 200)
        self.assertIn(b"Not Attempted", teacher_page.data)
        self.assertIn(b"student1", teacher_page.data)
        self.assertIn(b"student2", teacher_page.data)
        self.assertIn(b"Python Fundamentals", teacher_page.data)
        self.assertIn(b"Web and Flask Basics", teacher_page.data)
        self.assertIn(b"Database Essentials", teacher_page.data)
        self.assertIn(b"Submitted", teacher_page.data)
        self.assertIn(b">4<", teacher_page.data)
        self.assertIn(b"20.0%", teacher_page.data)
        self.assertIn(b"Fail", teacher_page.data)
        self.assertEqual(self.client.post("/quiz/2").status_code, 403)
        self.assertEqual(self.client.get("/quiz/2").status_code, 403)

    def test_students_cannot_view_another_students_result(self):
        self.login("student1", "Student@123")
        question_id = self.quiz_question_ids()[0]
        self.client.post(
            "/quiz/1",
            data={
                "csrf_token": self.csrf_token(),
                "question_{}".format(question_id): "B",
            },
        )
        with self.app.app_context():
            from database import get_db

            attempt_id = get_db().execute(
                "SELECT id FROM attempts WHERE student_id = "
                "(SELECT id FROM users WHERE username = 'student1')"
            ).fetchone()["id"]

        self.client.post("/logout", data={"csrf_token": self.csrf_token()})
        self.login("student2", "Student@123")
        self.assertEqual(self.client.get("/result/{}".format(attempt_id)).status_code, 403)

    def test_teacher_report_lists_all_students_before_any_attempts(self):
        self.login("teacher1", "Teacher@123")
        response = self.client.get("/teacher")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data.count(b"Not Attempted"), 6)
        for username in (b"student1", b"student2"):
            self.assertIn(username, response.data)
        for quiz_title in (
            b"Python Fundamentals",
            b"Web and Flask Basics",
            b"Database Essentials",
        ):
            self.assertIn(quiz_title, response.data)
        with self.app.app_context():
            from database import get_db

            self.assertEqual(
                get_db().execute("SELECT COUNT(*) FROM attempts").fetchone()[0], 0
            )


if __name__ == "__main__":
    unittest.main()
