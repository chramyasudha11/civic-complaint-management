from flask import Flask, jsonify, render_template
from config import Config
from app.database import init_app as init_database, init_db


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    init_database(app)

    from app.auth import auth
    from app.citizen import citizen
    app.register_blueprint(auth)
    app.register_blueprint(citizen)

    @app.cli.command("init-db")
    def init_db_command():
        init_db()
        app.logger.info("Initialized the civic complaint database.")

    @app.get("/")
    def index():
        return render_template("index.html", title="Civic Complaint Management")

    @app.get("/health")
    def health():
        return jsonify(status="ok", application="civic-complaint-management")

    return app
