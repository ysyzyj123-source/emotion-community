"""Public Android update endpoints: latest version metadata and APK download."""
import os

from flask import Blueprint, jsonify, request, send_file

from .. import db
from ..models import AppRelease
from ..services.app_release_service import MIME, release_dir, serialize_release

app_release_bp = Blueprint("app_release", __name__)


def _ok(data=None, msg="success"):
    return jsonify({"code": 0, "msg": msg, "data": data})


def _fail(msg, status=400):
    return jsonify({"code": 1, "msg": msg}), status


@app_release_bp.get("/version/latest")
def latest_version():
    """Current Android release; clients compare the integer versionCode."""
    platform = request.args.get("platform", "android")
    current = request.args.get("currentVersionCode", type=int)
    latest = (AppRelease.query.filter_by(platform=platform, is_latest=True)
              .order_by(AppRelease.version_code.desc()).first())
    if not latest:
        return _ok({"has_update": False, "current_version_code": current, "latest": None})
    has_update = current is None or current < latest.version_code
    return _ok({"has_update": bool(has_update), "current_version_code": current,
                "latest": serialize_release(latest)})


@app_release_bp.get("/releases/<int:release_id>/download")
def download_release(release_id):
    release = db.session.get(AppRelease, release_id)
    if not release:
        return _fail("版本不存在", 404)
    path = os.path.join(release_dir(), os.path.basename(release.filename))
    if not os.path.isfile(path):
        return _fail("安装包文件不存在", 404)
    response = send_file(path, mimetype=MIME, as_attachment=True,
                         download_name=f"Empathia-{release.version_name}.apk",
                         conditional=True, max_age=0)
    response.headers["Cache-Control"] = "no-store"
    return response
