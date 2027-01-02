import gzip
import click
from flask import Flask, jsonify, request
from config import Config
from .db import close_db, init_db
from .rate_limit import register_rate_limiter
from .seed import seed_db
from .security import load_token_user


_COMPRESSIBLE_TYPES = ("application/json", "text/csv", "text/plain")


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    app.teardown_appcontext(close_db)
    app.before_request(load_token_user)
    register_rate_limiter(app)

    @app.after_request
    def add_cors_headers(response):
        origin = request.headers.get("Origin")
        allowed = app.config.get("CORS_ORIGINS", [])
        if origin and ("*" in allowed or origin in allowed):
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Vary"] = "Origin"
        elif not origin and "*" in allowed:
            response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"

        # Lightweight gzip compression for compressible responses > 512 bytes
        if (
            not response.direct_passthrough
            and "Content-Encoding" not in response.headers
            and 200 <= response.status_code < 300
            and response.status_code != 204
            and response.mimetype in _COMPRESSIBLE_TYPES
            and "gzip" in request.headers.get("Accept-Encoding", "").lower()
        ):
            data = response.get_data()
            if len(data) > 512:
                compressed = gzip.compress(data, compresslevel=6)
                response.set_data(compressed)
                response.headers["Content-Encoding"] = "gzip"
                response.headers["Content-Length"] = str(len(compressed))
                existing_vary = [v.strip() for v in response.headers.get("Vary", "").split(",") if v.strip()]
                if not any(v.lower() == "accept-encoding" for v in existing_vary):
                    existing_vary.append("Accept-Encoding")
                response.headers["Vary"] = ", ".join(existing_vary)

        return response

    @app.before_request
    def handle_preflight():
        if request.method == "OPTIONS":
            return "", 204

    @app.errorhandler(404)
    def not_found(_e):
        return jsonify({"error": "Endpoint not found."}), 404

    @app.errorhandler(405)
    def method_not_allowed(_e):
        return jsonify({"error": "Method not allowed."}), 405

    @app.errorhandler(500)
    def internal_error(_e):
        return jsonify({"error": "Internal server error."}), 500

    from .routes.api import bp as api_bp
    from .routes.prd_api import bp as prd_api_bp
    app.register_blueprint(api_bp, url_prefix="/api")
    app.register_blueprint(prd_api_bp, url_prefix="/api")

    @app.route("/")
    def health():
        return jsonify({
            "service": app.config["APP_NAME"],
            "short_name": app.config["APP_SHORT_NAME"],
            "status": "ok",
            "api_prefix": "/api",
        })

    @app.cli.command("seed-demo")
    def seed_demo_command():
        """Seed sample wards, beds, patients, and staff accounts."""
        generated = seed_db()
        if not generated:
            click.echo("Seed skipped (users already exist) or all demo passwords came from env vars.")
        else:
            click.echo("Demo data seeded with generated one-time passwords:")
            for username, pw in generated.items():
                click.echo(f"  {username}: {pw}")

    with app.app_context():
        init_db()
        if app.config.get("AUTO_SEED_DEMO"):
            seed_db()

    return app
