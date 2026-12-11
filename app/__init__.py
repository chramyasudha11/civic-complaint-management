from flask import Flask, jsonify, render_template
from config import Config
from app.database import init_app as init_database


def create_app(config_class=Config):
    app = Flask(__name__, template_folder='../templates', static_folder='../static')
    app.config.from_object(config_class)
    init_database(app)

    from app.auth import auth
    from app.citizen import citizen
    from app.staff import staff
    from app.admin import admin
    from app.notifications import notifications
    from app.attachments import attachments
    from app.profile import profile
    app.register_blueprint(auth)
    app.register_blueprint(citizen)
    app.register_blueprint(staff)
    app.register_blueprint(admin)
    app.register_blueprint(notifications)
    app.register_blueprint(attachments)
    app.register_blueprint(profile)

    @app.get("/")
    def index():
        return render_template("index.html", title="Civic Complaint Management")

    @app.get("/health")
    def health():
        return jsonify(status="ok", application="civic-complaint-management")

    return app
