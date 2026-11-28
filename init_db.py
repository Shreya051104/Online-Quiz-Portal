"""Initialize the local quiz database and load demo accounts and quizzes."""

from app import create_app
from database import init_and_seed


if __name__ == "__main__":
    application = create_app()
    with application.app_context():
        init_and_seed()
    print("Database initialized with demo users and quizzes.")
