"""Android APK release/update API regression (SQLite, no network)."""
import io
import os
import shutil
import tempfile
import zipfile
from unittest import TestCase
from unittest.mock import patch

from flask_jwt_extended import create_access_token

from app import create_app, db
from app.models import Admin, AppRelease, User
from app.utils.auth_util import admin_session_version
from test_engineering import TestConfig


class AppReleaseTests(TestCase):
    def setUp(self):
        self.release_dir = tempfile.mkdtemp(prefix="apprelease-")
        test_config = type("AppReleaseTestConfig", (TestConfig,), {"APP_RELEASE_DIR": self.release_dir})
        self.app = create_app(test_config)
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.session.add_all([Admin(username="testadmin", password="unused"), User(nickname="student1", password="unused")])
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.ctx.pop()
        shutil.rmtree(self.release_dir, ignore_errors=True)

    def headers(self, role="admin"):
        if role == "admin":
            admin = db.session.get(Admin, 1)
            token = create_access_token(identity="admin:1", additional_claims={"version": admin_session_version(admin)})
        else:
            token = create_access_token(identity="student:1")
        return {"Authorization": "Bearer " + token}

    @staticmethod
    def apk(name="Empathia-1.0.12.apk"):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("AndroidManifest.xml", b"manifest")
            zf.writestr("classes.dex", b"dex")
        buf.seek(0)
        return buf, name

    def meta(self, code=13, name="1.0.12", signer=None, package="top.empathia.mobile"):
        return {"package": package, "version_code": code, "version_name": name,
                "signer_sha256": self.app.config["APP_SIGNER_SHA256"] if signer is None else signer}

    def upload(self, code=13, name="1.0.12", notes="更新说明", force="0", meta=None, filename="Empathia-1.0.12.apk",
               include_version=True):
        meta = meta or self.meta(code=code, name=name)
        data = {"file": self.apk(filename), "notes": notes, "force": force}
        if include_version:
            data.update({"versionCode": str(code), "versionName": name})
        with patch("app.services.app_release_service.inspect_apk", return_value=meta):
            return self.client.post("/api/admin/app-releases", headers=self.headers(),
                                    content_type="multipart/form-data", data=data)

    def test_upload_only_needs_apk_file(self):
        """管理端只上传 APK 时，服务端自动读取 versionCode/versionName 并发布。"""
        res = self.upload(13, "1.0.12", notes="", include_version=False)
        self.assertEqual(res.status_code, 200, res.get_json())
        data = res.get_json()["data"]
        self.assertEqual((data["version_code"], data["version_name"], data["force"], data["is_latest"]),
                         (13, "1.0.12", False, True))
        again = self.upload(13, "1.0.12", notes="", include_version=False)
        self.assertEqual(again.status_code, 400)
        self.assertIn("当前最新已是 13", again.get_json()["msg"])

    def test_upload_latest_download_and_activate(self):
        res = self.upload(13, "1.0.12", notes="修复与优化", force="1")
        self.assertEqual(res.status_code, 200, res.get_json())
        data = res.get_json()["data"]
        self.assertEqual((data["version_code"], data["version_name"], data["is_latest"], data["force"]),
                         (13, "1.0.12", True, True))
        self.assertEqual(os.listdir(self.release_dir), ["empathia-13-" + data["sha256"][:8] + ".apk"])

        latest = self.client.get("/api/app/version/latest?platform=android&currentVersionCode=12").get_json()["data"]
        self.assertTrue(latest["has_update"])
        self.assertEqual(latest["latest"]["version_code"], 13)
        self.assertEqual(latest["latest"]["version_name"], "1.0.12")
        self.assertEqual(latest["latest"]["notes"], "修复与优化")
        download_path = "/api/app/releases/1/empathia-" + data["sha256"] + ".apk"
        self.assertTrue(latest["latest"]["url"].endswith(download_path))
        meta = self.client.get("/api/app/version/latest")
        self.assertEqual(meta.headers["Cache-Control"], "private, no-store")
        wrong = self.client.get("/api/app/releases/1/empathia-wrong.apk")
        self.assertEqual(wrong.status_code, 404)
        self.assertEqual(wrong.headers["Cache-Control"], "private, no-store")
        self.assertFalse(self.client.get("/api/app/version/latest?platform=android&currentVersionCode=13").get_json()["data"]["has_update"])
        self.assertFalse(self.client.get("/api/app/version/latest?platform=android&currentVersionCode=14").get_json()["data"]["has_update"])

        legacy = self.client.get("/api/app/releases/1/download")
        self.assertEqual(legacy.status_code, 302)
        self.assertEqual(legacy.location, download_path)
        self.assertEqual(legacy.headers["Cache-Control"], "private, no-store")
        dl = self.client.get(download_path)
        self.assertEqual(dl.headers["Cache-Control"], "public, max-age=300, s-maxage=86400")
        partial = self.client.get(download_path, headers={"Range": "bytes=0-9"})
        self.assertEqual(partial.status_code, 206)
        self.assertEqual(partial.data, dl.data[:10])
        partial.close()
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(dl.mimetype, "application/vnd.android.package-archive")
        self.assertTrue(dl.data.startswith(b"PK"))
        self.assertIn("Empathia-1.0.12.apk", dl.headers.get("Content-Disposition", ""))

        dl.close()

        # 第二个版本成为最新；把旧版本设为最新可回滚。
        res2 = self.upload(14, "1.0.13", notes="第二次更新")
        self.assertEqual(res2.status_code, 200, res2.get_json())
        self.assertEqual(db.session.get(AppRelease, 2).is_latest, True)
        self.assertEqual(db.session.get(AppRelease, 1).is_latest, False)
        act = self.client.post("/api/admin/app-releases/1/activate", headers=self.headers())
        self.assertEqual(act.status_code, 200, act.get_json())
        self.assertEqual(db.session.get(AppRelease, 1).is_latest, True)
        self.assertEqual(db.session.get(AppRelease, 2).is_latest, False)
        latest = self.client.get("/api/app/version/latest?platform=android&currentVersionCode=12").get_json()["data"]
        self.assertEqual((latest["has_update"], latest["latest"]["version_code"]), (True, 13))

        listing = self.client.get("/api/admin/app-releases", headers=self.headers()).get_json()["data"]
        self.assertEqual([x["version_code"] for x in listing["items"]], [14, 13])
        self.assertEqual(listing["latest"]["version_code"], 13)

    def test_upload_validation(self):
        self.assertEqual(self.upload(13, "1.0.12").status_code, 200)
        # versionCode 必须递增
        bad = self.upload(13, "1.0.12", meta=self.meta(code=13, name="1.0.12"))
        self.assertEqual(bad.status_code, 400)
        # 表单值与 APK 实际值不一致
        bad = self.upload(14, "1.0.13", meta=self.meta(code=15, name="1.0.13"))
        self.assertEqual(bad.status_code, 400)
        # 包名错误、签名不一致
        self.assertEqual(self.upload(15, "1.1.0", meta=self.meta(code=15, name="1.1.0", package="other.app")).status_code, 400)
        self.assertEqual(self.upload(16, "1.1.1", meta=self.meta(code=16, name="1.1.1", signer="f" * 64)).status_code, 400)
        # 非 APK 扩展名；空文件；非 ZIP
        self.assertEqual(self.upload(17, "1.1.2", filename="notes.txt").status_code, 400)
        r = self.client.post("/api/admin/app-releases", headers=self.headers(), content_type="multipart/form-data",
                             data={"file": (io.BytesIO(b"not a zip"), "x.apk"), "versionCode": "18", "versionName": "1.1.3"})
        self.assertEqual(r.status_code, 400)
        # 权限：只有管理员可访问
        self.assertEqual(self.client.get("/api/admin/app-releases", headers=self.headers("student")).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/app-releases").status_code, 401)
        self.assertEqual(len(os.listdir(self.release_dir)), 1)

    def test_no_release_public_endpoint(self):
        body = self.client.get("/api/app/version/latest?platform=android&currentVersionCode=12").get_json()["data"]
        self.assertEqual(body, {"has_update": False, "current_version_code": 12, "latest": None})
