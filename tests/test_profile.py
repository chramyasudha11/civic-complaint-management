from app import create_app
from app.database import get_db, init_db


def test_user_can_update_own_profile(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "profile.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        get_db().execute("INSERT INTO users (full_name, email, password_hash) VALUES ('Old Name', 'old@example.com', 'x')")
        get_db().commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.post("/account/profile", data={"full_name": "New Name", "email": "NEW@example.com"})
    assert response.status_code == 302
    with app.app_context():
        row = get_db().execute("SELECT full_name, email FROM users WHERE id = 1").fetchone()
    assert row["full_name"] == "New Name"
    assert row["email"] == "new@example.com"


def test_profile_update_rejects_another_users_email(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "profile-duplicate.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('One', 'one@example.com', 'x')")
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('Two', 'two@example.com', 'x')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.post("/account/profile", data={"full_name": "One", "email": "two@example.com"}, follow_redirects=True)
    assert b"already in use" in response.data
    with app.app_context():
        assert get_db().execute("SELECT email FROM users WHERE id = 1").fetchone()[0] == "one@example.com"
