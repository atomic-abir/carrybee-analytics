"""CarryBee Express — Operations Intelligence backend (Flask, read-only SQLite)."""
from __future__ import annotations

from flask import Flask, send_from_directory

from .config import PUBLIC_DIR
from .routes import api
from .utils import ApiError, error


CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'")


def create_app(serve_static: bool = True) -> Flask:
    """serve_static=True lets `python run.py` serve the frontend locally.
    On Vercel, files in public/ are served by the CDN and only /api/* reaches Flask."""
    app = Flask(__name__, static_folder=None)
    app.json.sort_keys = False
    app.register_blueprint(api)

    @app.errorhandler(ApiError)
    def _api_error(e: ApiError):
        return error(e.message, e.status)

    @app.errorhandler(404)
    def _not_found(_):
        return error("Resource not found.", 404)

    @app.errorhandler(405)
    def _method(_):
        return error("Method not allowed. This API is read-only.", 405)

    @app.errorhandler(Exception)
    def _unhandled(e):
        app.logger.exception(e)
        return error("Internal server error.", 500)

    @app.after_request
    def _security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Content-Security-Policy", CSP)
        return resp

    if serve_static:
        @app.get("/")
        def _index():
            return send_from_directory(PUBLIC_DIR, "index.html")

        @app.get("/<path:path>")
        def _static(path):
            if path.startswith("api/"):
                return error("Resource not found.", 404)
            target = PUBLIC_DIR / path
            if target.is_dir():
                return send_from_directory(target, "index.html")
            if not target.exists() and (PUBLIC_DIR / f"{path}.html").exists():
                return send_from_directory(PUBLIC_DIR, f"{path}.html")
            return send_from_directory(PUBLIC_DIR, path)

    return app
