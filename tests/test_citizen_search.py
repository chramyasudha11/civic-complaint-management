from app import create_app
from app.database import get_db, init_db


def test_citizen_can_search_and_filter_own_complaints(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "citizen-search.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('One', 'one@example.com', 'x')")
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('Two', 'two@example.com', 'x')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description, status) VALUES (1, 'Pothole road', 'Road and potholes', 'Large pothole near the market.', 'submitted')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description, status) VALUES (1, 'Water supply', 'Water supply', 'Water stopped in the whole street.', 'resolved')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description) VALUES (2, 'Private issue', 'Other', 'This belongs to another citizen account.')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.get("/citizen/complaints?q=Pothole&status=submitted")
    assert b"Pothole road" in response.data
    assert b"<td>Water supply</td>" not in response.data
    assert b"Private issue" not in response.data


def test_citizen_can_filter_own_complaints_by_category_and_priority(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "citizen-category-priority.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('One', 'one@example.com', 'x')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description, priority) VALUES (1, 'Urgent road', 'Road and potholes', 'A dangerous pothole is near the school entrance.', 'urgent')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description, priority) VALUES (1, 'Water leak', 'Water supply', 'Water is leaking across the street.', 'low')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.get("/citizen/complaints?category=Road+and+potholes&priority=urgent")
    assert b"Urgent road" in response.data
    assert b"Water leak" not in response.data


def test_invalid_citizen_status_does_not_expose_other_complaints(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "citizen-invalid-status.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('One', 'one@example.com', 'x')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description) VALUES (1, 'My issue', 'Other', 'A detailed description of my civic issue.')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.get("/citizen/complaints?status=invalid")
    assert b"My issue" in response.data


def test_citizen_can_filter_complaints_by_submission_date_range(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "citizen-date-filter.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('One', 'one@example.com', 'x')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description, created_at) VALUES (1, 'Earlier issue', 'Other', 'An earlier civic issue description.', '2026-01-05 09:00:00')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description, created_at) VALUES (1, 'Recent issue', 'Other', 'A recent civic issue description.', '2026-02-10 09:00:00')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.get("/citizen/complaints?date_from=2026-02-01&date_to=2026-02-28")
    assert b"Recent issue" in response.data
    assert b"Earlier issue" not in response.data


def test_invalid_citizen_date_filter_is_ignored(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "citizen-invalid-date.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('One', 'one@example.com', 'x')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description) VALUES (1, 'My issue', 'Other', 'A detailed description of my civic issue.')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.get("/citizen/complaints?date_from=not-a-date")
    assert b"My issue" in response.data
