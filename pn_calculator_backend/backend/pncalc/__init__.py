from flask import Flask, jsonify, make_response, request
from .config import Config
from .extensions import db, migrate, jwt
from .routes import api_bp
from .ui_blueprint import ui_bp

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)

    # register routes
    app.register_blueprint(api_bp)
    app.register_blueprint(ui_bp)

    @app.before_request
    def handle_options():
        if request.method == "OPTIONS":
            return make_response("", 204)

    @app.after_request
    def add_cors_headers(response):
        allow_origin = app.config.get("CORS_ALLOW_ORIGIN", "*")
        origin = request.headers.get("Origin")
        if allow_origin == "*":
            response.headers["Access-Control-Allow-Origin"] = "*"
        elif origin and origin in {o.strip() for o in allow_origin.split(",")}:
            response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type, X-User-Id"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        return response

    # consistent error format
    @app.errorhandler(400)
    @app.errorhandler(401)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(409)
    def handle_http_error(err):
        return jsonify({"error": getattr(err, "description", "error")}), getattr(err, "code", 500)

    return app
