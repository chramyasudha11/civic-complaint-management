from app import create_app
from app.database import get_db, init_db


def test_mark_all_read_updates_only_current_users_notifications(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "read-all.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('One', 'one@example.com', 'x')")
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('Two', 'two@example.com', 'x')")
        db.execute("INSERT INTO notifications (user_id, message) VALUES (1, 'One unread')")
        db.execute("INSERT INTO notifications (user_id, message) VALUES (1, 'Another unread')")
        db.execute("INSERT INTO notifications (user_id, message) VALUES (2, 'Other user unread')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.post("/notifications/read-all")
    assert response.status_code == 302
    with app.app_context():
        rows = get_db().execute("SELECT user_id, is_read FROM notifications ORDER BY id").fetchall()
    assert [row["is_read"] for row in rows] == [1, 1, 0]
