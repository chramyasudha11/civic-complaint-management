from app import create_app
from app.database import get_db, init_db


def test_citizen_complaint_list_paginates_and_clamps_page_number(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "pagination.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('Citizen', 'citizen@example.com', 'x')")
        for number in range(23):
            db.execute("INSERT INTO complaints (citizen_id, title, category, description) VALUES (1, ?, 'Other', 'This is a sufficiently detailed complaint description.')", (f"Issue {number:02d}",))
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    first = client.get("/citizen/complaints?page=1")
    second = client.get("/citizen/complaints?page=2")
    last = client.get("/citizen/complaints?page=999")
    assert first.status_code == second.status_code == last.status_code == 200
    assert b"Issue 22" in first.data
    assert b"Issue 12" in second.data
    assert b"Page 3 of 3" in last.data
