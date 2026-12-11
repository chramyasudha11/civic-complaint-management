from app import create_app
from app.database import get_db, init_db


def make_client(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "notifications.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('User One', 'one@example.com', 'x')")
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('User Two', 'two@example.com', 'x')")
        db.execute("INSERT INTO notifications (user_id, message) VALUES (1, 'Your complaint was assigned.')")
        db.execute("INSERT INTO notifications (user_id, message) VALUES (2, 'Private notification.')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    return client, app


def test_notification_inbox_shows_only_current_users_items(tmp_path):
    client, _app = make_client(tmp_path)
    response = client.get("/notifications/")
    assert response.status_code == 200
    assert b"Your complaint was assigned" in response.data
    assert b"Private notification" not in response.data


def test_user_can_mark_own_notification_as_read(tmp_path):
    client, app = make_client(tmp_path)
    response = client.post("/notifications/1/read")
    assert response.status_code == 302
    with app.app_context():
        assert get_db().execute("SELECT is_read FROM notifications WHERE id = 1").fetchone()[0] == 1


def test_user_cannot_mark_another_users_notification_as_read(tmp_path):
    client, app = make_client(tmp_path)
    client.post("/notifications/2/read")
    with app.app_context():
        assert get_db().execute("SELECT is_read FROM notifications WHERE id = 2").fetchone()[0] == 0


def test_notification_inbox_filters_unread_and_read_items(tmp_path):
    client, _app = make_client(tmp_path)
    client.post("/notifications/1/read")
    unread = client.get("/notifications/?state=unread")
    assert b"Your complaint was assigned" not in unread.data
    read = client.get("/notifications/?state=read")
    assert b"Your complaint was assigned" in read.data
    assert b"Private notification" not in read.data


def test_invalid_notification_filter_shows_all_own_items(tmp_path):
    client, _app = make_client(tmp_path)
    response = client.get("/notifications/?state=unknown")
    assert b"Your complaint was assigned" in response.data
    assert b"Private notification" not in response.data


def test_user_can_search_notifications_by_message_and_complaint_reference(tmp_path):
    client, app = make_client(tmp_path)
    with app.app_context():
        db = get_db()
        db.execute("INSERT INTO complaints (citizen_id, title, category, description) VALUES (1, 'Broken street lamp', 'Street lighting', 'Street lamp is broken near the crossing.')")
        db.execute("INSERT INTO notifications (user_id, complaint_id, message) VALUES (1, 1, 'Your street lighting complaint was received.')")
        db.commit()
    response = client.get("/notifications/?q=street")
    assert b"Your street lighting complaint was received" in response.data
    assert b"Private notification" not in response.data


def test_notification_search_respects_read_state_filter(tmp_path):
    client, app = make_client(tmp_path)
    client.post("/notifications/1/read")
    response = client.get("/notifications/?q=complaint&state=unread")
    assert b"Your complaint was assigned" not in response.data
