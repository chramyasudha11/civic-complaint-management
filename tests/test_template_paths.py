from app import create_app


def test_app_uses_repository_level_template_and_static_directories():
    app = create_app()
    assert app.jinja_loader.searchpath[0].endswith("templates")
    assert app.static_folder.endswith("static")
    response = app.test_client().get("/")
    assert response.status_code == 200
    assert b"Report a civic issue" in response.data
