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
    assert b"Water supply" not in response.data
    assert b"Private issue" not in response.data
