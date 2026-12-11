import sqlite3

from app import create_app
from app.database import get_db, init_db


class DatabaseConfig:
    TESTING = True
    SECRET_KEY = "test-secret"
    DEBUG = False
    DATABASE = ":memory:"


def test_database_initialization_creates_core_tables():
    app = create_app(DatabaseConfig)
    with app.app_context():
        init_db()
        names = {row[0] for row in get_db().execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )}
    assert {"users", "departments", "wards", "complaints", "complaint_history", "notifications"} <= names


def test_database_enforces_unique_user_email():
    app = create_app(DatabaseConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES (?, ?, ?)", ("A", "a@example.com", "hash"))
        try:
            db.execute("INSERT INTO users (full_name, email, password_hash) VALUES (?, ?, ?)", ("B", "A@example.com", "hash"))
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError("Duplicate email should be rejected")
