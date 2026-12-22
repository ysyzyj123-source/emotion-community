"""Serve built Empathia frontend and API from one local production origin."""
from pathlib import Path
from threading import BoundedSemaphore
from time import perf_counter
from flask import abort, g, request, send_from_directory

from app import create_app
from config import Config

DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


class PublicConfig(Config):
    DEBUG = False
    TESTING = False
    AUTO_CREATE_TABLES = False
    CORS_ORIGINS = ["https://empathia.top"]


def create_public_app():
    if not (DIST / "index.html").is_file():
        raise RuntimeError("Frontend build missing. Run npm run build in frontend.")
    app = create_app(PublicConfig)
    publish_slots = BoundedSemaphore(3)

    @app.before_request
    def reserve_publish_capacity():
        # Publishing can wait on image review and multiple AI services. Keep
        # those requests from occupying all workers needed for browsing/login.
        if request.method == "POST" and request.endpoint in ("post.create_post", "reply.create_reply"):
            if not publish_slots.acquire(blocking=False):
                return {"code": 1, "msg": "发布任务较多，请稍后重试。"}, 503
            g.publish_slot = True
            g.publish_started = perf_counter()

    @app.teardown_request
    def release_publish_capacity(error):
        if g.pop("publish_slot", False):
            publish_slots.release()

    @app.after_request
    def secure_response(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        if request.path == "/api" or request.path.startswith("/api/"):
            is_apk = (
                request.endpoint == "app_release.download_release"
                and response.status_code in (200, 206, 304)
            )
            if not is_apk:
                response.headers["Cache-Control"] = "private, no-store"
        if hasattr(g, "publish_started"):
            app.logger.warning("Publish %s status=%s bytes=%s duration_ms=%d",
                               request.endpoint, response.status_code, request.content_length or 0,
                               (perf_counter() - g.publish_started) * 1000)
        return response

    @app.get("/assets/<path:filename>")
    def frontend_asset(filename):
        return send_from_directory(DIST / "assets", filename, max_age=3600)

    @app.get("/")
    @app.get("/<path:route>")
    def frontend(route=""):
        # Unknown API endpoints must keep their real HTTP error.
        if route == "api" or route.startswith(("api/", "assets/")):
            abort(404)
        response = send_from_directory(DIST, "index.html")
        response.headers["Cache-Control"] = "no-store"
        return response

    return app


if __name__ == "__main__":
    from waitress import serve
    serve(create_public_app(), host="127.0.0.1", port=8080, threads=12,
          inbuf_overflow=2 * 1024 * 1024, outbuf_overflow=2 * 1024 * 1024,
          max_request_body_size=32 * 1024 * 1024)
