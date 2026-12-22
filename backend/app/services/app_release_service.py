"""Android APK release helpers: storage paths, metadata extraction, serialization."""
import glob
import hashlib
import os
import re
import subprocess
import zipfile

from flask import current_app

MIME = "application/vnd.android.package-archive"


def release_dir():
    path = current_app.config.get("APP_RELEASE_DIR") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "app_data", "app_releases")
    os.makedirs(path, exist_ok=True)
    return path


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _build_tools():
    """Locate Android build-tools (optional; used to validate APK metadata/signature)."""
    candidates = []
    configured = os.getenv("ANDROID_BUILD_TOOLS")
    if configured:
        candidates.append(configured)
    for key in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        base = os.getenv(key)
        if base:
            candidates.extend(sorted(glob.glob(os.path.join(base, "build-tools", "*")), reverse=True))
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    local = os.path.join(root, ".tmp", "android-build", "sdk", "build-tools")
    candidates.extend(sorted(glob.glob(os.path.join(local, "*")), reverse=True))
    for candidate in candidates:
        if os.path.isfile(os.path.join(candidate, "aapt2.exe")) or os.path.isfile(os.path.join(candidate, "aapt2")):
            return candidate
    return None


def _run(args):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)


def _java_env():
    """apksigner.bat needs a JRE; the web process may not inherit JAVA_HOME."""
    env = os.environ.copy()
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    candidates = [env.get("JAVA_HOME")] + sorted(
        glob.glob(os.path.join(root, ".tmp", "android-build", "jdk", "*")), reverse=True)
    for jdk in candidates:
        if jdk and os.path.isfile(os.path.join(jdk, "bin", "java.exe")):
            env["JAVA_HOME"] = jdk
            env["PATH"] = os.path.join(jdk, "bin") + os.pathsep + env.get("PATH", "")
            break
    return env


def _run_tool(path, *args):
    if os.name == "nt" and path.lower().endswith((".bat", ".cmd")):
        return subprocess.run(["cmd", "/c", path, *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=90, env=_java_env())
    return subprocess.run([path, *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=90, env=_java_env())


def inspect_apk(path):
    """Read package/version/signing cert from an APK when Android build-tools is available.

    Always verifies the archive is a real ZIP with AndroidManifest.xml. Returns a dict
    with None values for fields that could not be read (tools not installed).
    """
    if not zipfile.is_zipfile(path):
        raise ValueError("文件不是有效的 APK（ZIP 格式校验失败）")
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            if "AndroidManifest.xml" not in names:
                raise ValueError("文件不是有效的 APK（缺少 AndroidManifest.xml）")
    except zipfile.BadZipFile:
        raise ValueError("文件不是有效的 APK（ZIP 格式校验失败）")

    info = {"package": None, "version_code": None, "version_name": None, "signer_sha256": None}
    tools = _build_tools()
    if not tools:
        return info
    aapt = os.path.join(tools, "aapt2.exe" if os.name == "nt" else "aapt2")
    if os.path.isfile(aapt):
        result = _run_tool(aapt, "dump", "badging", path)
        match = re.search(r"package:\s+name='([^']+)'\s+versionCode='(\d+)'\s+versionName='([^']*)'", result.stdout or "")
        if result.returncode != 0 or not match:
            raise ValueError("无法解析 APK 的包信息（aapt2 校验失败）")
        info["package"] = match.group(1)
        info["version_code"] = int(match.group(2))
        info["version_name"] = match.group(3)
        signer = os.path.join(tools, "apksigner.bat" if os.name == "nt" else "apksigner")
        if os.path.isfile(signer):
            verify = _run_tool(signer, "verify", "--print-certs", path)
            cert = re.search(r"Signer #1 certificate SHA-256 digest:\s*([0-9a-fA-F:]+)", verify.stdout or "")
            if verify.returncode != 0 or not cert:
                raise ValueError("APK 签名校验失败，请上传已签名的正式包")
            info["signer_sha256"] = cert.group(1).replace(":", "").lower()
    return info


def download_filename(release):
    return f"empathia-{release.sha256}.apk"


def download_url(release):
    base = (current_app.config.get("PUBLIC_BASE_URL") or "").rstrip("/")
    return f"{base}/api/app/releases/{release.id}/{download_filename(release)}"


def serialize_release(release, *, admin=False):
    url = download_url(release)
    data = {
        "id": release.id,
        "platform": release.platform,
        "version_code": release.version_code,
        "version_name": release.version_name,
        "size": release.size,
        "sha256": release.sha256,
        "notes": release.notes or "",
        "force": bool(release.force),
        "is_latest": bool(release.is_latest),
        "created_at": release.created_at.isoformat() + "Z" if release.created_at else None,
        "url": url,
        "download_url": url,
    }
    if admin:
        data["filename"] = release.filename
        data["signer_sha256"] = release.signer_sha256
        data["created_by"] = release.created_by
    return data
