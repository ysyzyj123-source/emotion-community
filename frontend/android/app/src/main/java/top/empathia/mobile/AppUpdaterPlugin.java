package top.empathia.mobile;

import android.content.ClipData;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

import androidx.core.content.FileProvider;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicReference;

/** Native helper for downloading a signed APK and handing it to Android's package installer. */
@CapacitorPlugin(name = "AppUpdater")
public class AppUpdaterPlugin extends Plugin {
    private static class Download {
        volatile boolean cancelled;
        volatile HttpURLConnection connection;

        void checkCancelled() throws IOException {
            if (cancelled) throw new IOException("已取消下载");
        }
    }

    private final AtomicReference<Download> currentDownload = new AtomicReference<>();

    @PluginMethod
    public void cancelDownload(PluginCall call) {
        Download task = currentDownload.get();
        if (task != null) {
            task.cancelled = true;
            HttpURLConnection connection = task.connection;
            if (connection != null) new Thread(connection::disconnect, "CancelApkDownload").start();
        }
        call.resolve();
    }

    @PluginMethod
    public void getVersionInfo(PluginCall call) {
        try {
            Context context = getContext();
            PackageManager pm = context.getPackageManager();
            PackageInfo info = pm.getPackageInfo(context.getPackageName(), 0);
            long code = Build.VERSION.SDK_INT >= 28 ? info.getLongVersionCode() : info.versionCode;
            JSObject ret = new JSObject();
            ret.put("versionCode", code);
            ret.put("versionName", info.versionName == null ? "" : info.versionName);
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("无法读取当前版本信息");
        }
    }

    @PluginMethod
    public void hasInstallPermission(PluginCall call) {
        JSObject ret = new JSObject();
        ret.put("granted", canInstall());
        call.resolve(ret);
    }

    private boolean canInstall() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return true;
        return getContext().getPackageManager().canRequestPackageInstalls();
    }

    @PluginMethod
    public void download(PluginCall call) {
        JSObject options = call.getData();
        final String url = options.optString("url", "");
        final String expectedSha = options.optString("sha256", "").toLowerCase(Locale.ROOT);
        final int versionCode = options.optInt("versionCode", 0);
        final long expectedSize = options.optLong("size", 0L);
        if (url == null || url.isEmpty() || !url.startsWith("https://")) {
            call.reject("更新地址无效，必须使用 HTTPS");
            return;
        }
        if (versionCode <= 0) {
            call.reject("版本号无效");
            return;
        }
        if (!expectedSha.matches("[0-9a-f]{64}") || expectedSize <= 0) {
            call.reject("更新校验信息无效");
            return;
        }
        Download task = new Download();
        if (!currentDownload.compareAndSet(null, task)) {
            call.reject("已有下载正在进行");
            return;
        }
        new Thread(() -> {
            HttpURLConnection connection = null;
            File partial = null;
            JSObject result = null;
            String error = null;
            try {
                File dir = new File(getContext().getCacheDir(), "updates");
                if (!dir.exists() && !dir.mkdirs()) throw new IOException("无法创建更新缓存目录");
                File target = new File(dir, "empathia-" + versionCode + ".apk");
                partial = new File(dir, target.getName() + ".part");
                if (partial.exists() && !partial.delete()) throw new IOException("无法清理未完成的下载");
                task.checkCancelled();
                if (target.isFile() && target.length() == expectedSize &&
                        expectedSha.equals(hashFile(target, task))) {
                    result = downloadResult(target, expectedSize, expectedSha);
                    return;
                }
                if (target.exists() && !target.delete()) throw new IOException("无法清理旧安装包");

                connection = (HttpURLConnection) new URL(url).openConnection();
                task.connection = connection;
                task.checkCancelled();
                connection.setConnectTimeout(15000);
                connection.setReadTimeout(30000);
                connection.setInstanceFollowRedirects(true);
                connection.setRequestProperty("Accept-Encoding", "identity");
                connection.setRequestProperty("Cache-Control", "no-cache");
                int status = connection.getResponseCode();
                if (status != HttpURLConnection.HTTP_OK) throw new IOException("下载服务返回 HTTP " + status);
                long total = expectedSize;
                long received = 0L;
                long lastEmit = 0L;
                MessageDigest digest = MessageDigest.getInstance("SHA-256");
                try (InputStream in = new BufferedInputStream(connection.getInputStream());
                     OutputStream out = new FileOutputStream(partial)) {
                    byte[] buffer = new byte[16384];
                    int read;
                    while ((read = in.read(buffer)) != -1) {
                        task.checkCancelled();
                        if (received + read > expectedSize) throw new IOException("安装包大小超过预期");
                        out.write(buffer, 0, read);
                        digest.update(buffer, 0, read);
                        received += read;
                        long now = System.currentTimeMillis();
                        if (now - lastEmit >= 120) {
                            emitProgress(total > 0 ? (int) Math.min(100, received * 100L / total) : 0, received, total);
                            lastEmit = now;
                        }
                    }
                }
                task.checkCancelled();
                if (received != expectedSize) {
                    throw new IOException("安装包大小校验失败（可能下载不完整）");
                }
                String actualSha = hex(digest.digest());
                if (!expectedSha.equals(actualSha)) {
                    throw new IOException("安装包校验失败（SHA-256 不一致），请重试");
                }
                if (!partial.renameTo(target)) throw new IOException("无法保存安装包");
                File[] outdated = dir.listFiles(file -> !file.equals(target) &&
                        file.getName().matches("empathia-[0-9]+\\.apk(\\.part)?"));
                if (outdated != null) {
                    for (File file : outdated) file.delete();
                }
                emitProgress(100, received, total);
                result = downloadResult(target, received, actualSha);
            } catch (Exception e) {
                error = e.getMessage();
            } finally {
                if (connection != null) connection.disconnect();
                if (partial != null && partial.exists()) partial.delete();
                currentDownload.compareAndSet(task, null);
                if (task.cancelled) rejectOnUi(call, "已取消下载");
                else if (result != null) resolveOnUi(call, result);
                else rejectOnUi(call, error == null ? "下载失败，请重试" : error);
            }
        }, "EmpathiaApkDownload").start();
    }

    private static String hashFile(File file, Download task) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream in = new BufferedInputStream(new java.io.FileInputStream(file))) {
            byte[] buffer = new byte[16384];
            int read;
            while ((read = in.read(buffer)) != -1) {
                task.checkCancelled();
                digest.update(buffer, 0, read);
            }
        }
        return hex(digest.digest());
    }

    private static JSObject downloadResult(File file, long size, String sha256) {
        JSObject result = new JSObject();
        result.put("filePath", file.getAbsolutePath());
        result.put("size", size);
        result.put("sha256", sha256);
        return result;
    }

    @PluginMethod
    public void install(PluginCall call) {
        String filePath = call.getData().optString("filePath", "");
        if (filePath == null || filePath.isEmpty()) {
            call.reject("缺少安装包路径");
            return;
        }
        File file = new File(filePath);
        if (!file.isFile()) {
            call.reject("安装包不存在，请重新下载");
            return;
        }
        if (!canInstall()) {
            try {
                Intent settings = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:" + getContext().getPackageName()));
                settings.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                getActivity().startActivity(settings);
            } catch (Exception e) {
                call.reject("无法打开“安装未知应用”设置，请手动在系统设置中授权");
                return;
            }
            JSObject ret = new JSObject();
            ret.put("permissionRequired", true);
            ret.put("started", false);
            call.resolve(ret);
            return;
        }
        try {
            Context context = getContext();
            Uri uri = FileProvider.getUriForFile(context, context.getPackageName() + ".fileprovider", file);
            Intent intent = new Intent(Intent.ACTION_VIEW);
            intent.setDataAndType(uri, "application/vnd.android.package-archive");
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
            intent.setClipData(ClipData.newRawUri("apk", uri));
            getActivity().startActivity(intent);
            JSObject ret = new JSObject();
            ret.put("permissionRequired", false);
            ret.put("started", true);
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("无法调起系统安装界面：" + (e.getMessage() == null ? "未知错误" : e.getMessage()));
        }
    }

    private void emitProgress(int percent, long received, long total) {
        JSObject data = new JSObject();
        data.put("percent", percent);
        data.put("received", received);
        data.put("total", total);
        if (getActivity() != null) {
            getActivity().runOnUiThread(() -> notifyListeners("downloadProgress", data));
        }
    }

    private void resolveOnUi(PluginCall call, JSObject result) {
        if (getActivity() != null) getActivity().runOnUiThread(() -> call.resolve(result));
        else call.resolve(result);
    }

    private void rejectOnUi(PluginCall call, String message) {
        if (getActivity() != null) getActivity().runOnUiThread(() -> call.reject(message));
        else call.reject(message);
    }

    private static String hex(byte[] bytes) {
        StringBuilder sb = new StringBuilder(bytes.length * 2);
        for (byte b : bytes) sb.append(String.format(Locale.ROOT, "%02x", b & 0xff));
        return sb.toString();
    }
}
