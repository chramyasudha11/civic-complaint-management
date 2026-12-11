from datetime import datetime, timedelta
import sqlite3

from app import create_app
from app.database import get_db, init_db


def test_database_migration_adds_due_date_column(tmp_path):
    database_path = str(tmp_path / "migration.sqlite3")
    connection = sqlite3.connect(database_path)
    connection.execute("CREATE TABLE complaints (id INTEGER PRIMARY KEY, title TEXT, updated_at TEXT)")
    connection.commit()
    connection.close()
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = database_path
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        columns = {row["name"] for row in get_db().execute("PRAGMA table_info(complaints)")}
    assert "due_at" in columns


def test_new_complaint_receives_configured_sla_deadline(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "sla.sqlite3")
        COMPLAINT_SLA_HOURS = 48
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        get_db().execute("INSERT INTO users (full_name, email, password_hash) VALUES ('Citizen', 'citizen@example.com', 'x')")
        get_db().commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    before = datetime.utcnow()
    response = client.post("/citizen/complaints/new", data={"title": "Broken street light", "category": "Street lighting", "description": "The street light outside the school has stopped working."})
    assert response.status_code == 302
    with app.app_context():
        due_at = datetime.fromisoformat(get_db().execute("SELECT due_at FROM complaints").fetchone()[0])
    assert before + timedelta(hours=47, minutes=59) <= due_at <= datetime.utcnow() + timedelta(hours=48, minutes=1)
