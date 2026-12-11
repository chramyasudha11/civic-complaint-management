from app import create_app
from app.database import get_db, init_db


def make_admin(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "admin.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        get_db().execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Admin', 'admin@example.com', 'x', 'admin')")
        get_db().commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    return client, app


def test_admin_can_create_ward_and_department(tmp_path):
    client, app = make_admin(tmp_path)
    assert client.post("/admin/wards", data={"name": "Ward 12", "area": "North"}).status_code == 302
    assert client.post("/admin/departments", data={"name": "Public Works", "description": "Road and drainage maintenance"}).status_code == 302
    with app.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM wards").fetchone()[0] == 1
        assert get_db().execute("SELECT COUNT(*) FROM departments").fetchone()[0] == 1


def test_duplicate_ward_is_rejected_without_duplicate_record(tmp_path):
    client, app = make_admin(tmp_path)
    client.post("/admin/wards", data={"name": "Ward 12"})
    response = client.post("/admin/wards", data={"name": "ward 12"}, follow_redirects=True)
    assert b"already exists" in response.data
    with app.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM wards").fetchone()[0] == 1


def test_citizen_cannot_manage_wards(tmp_path):
    client, app = make_admin(tmp_path)
    with app.app_context():
        get_db().execute("UPDATE users SET role = 'citizen' WHERE id = 1")
        get_db().commit()
    assert client.post("/admin/wards", data={"name": "Ward 3"}).status_code == 403
