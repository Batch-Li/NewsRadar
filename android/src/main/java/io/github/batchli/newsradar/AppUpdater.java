// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.widget.Toast;
import androidx.core.content.FileProvider;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.concurrent.TimeUnit;
import javax.net.ssl.HttpsURLConnection;

/** Only public GitHub metadata and the installed application's own signer are trusted. */
final class AppUpdater {
    static final int PERMISSION=101;
    private final Activity activity;
    private final SharedPreferences cache;
    private final Network network=new Network();
    private volatile HttpsURLConnection transfer;
    private ReleaseInfo candidate;

    AppUpdater(Activity activity) {
        this.activity=activity;
        cache=activity.getSharedPreferences("releases",Context.MODE_PRIVATE);
    }

    JSONObject check(boolean automatic) throws Exception {
        long now=System.currentTimeMillis(), age=now-cache.getLong("checked",0);
        String cached=cache.getString("metadata","");
        if (automatic && !cached.isEmpty() && age>=0 && age<TimeUnit.DAYS.toMillis(1)) {
            candidate=new ReleaseInfo(new JSONObject(cached),BuildConfig.VERSION_NAME);
        } else {
            String response=network.get(ReleaseInfo.LATEST);
            candidate=new ReleaseInfo(new JSONObject(response),BuildConfig.VERSION_NAME);
            cache.edit().putString("metadata",response).putLong("checked",now).apply();
        }
        return new JSONObject().put("available",candidate.newer).put("version",candidate.version)
                .put("size",candidate.size).put("notes",candidate.notes);
    }

    void close() {
        network.cancel();
        HttpsURLConnection current=transfer;
        if (current!=null) current.disconnect();
    }

    private void download(ReleaseInfo info,File output) throws Exception {
        URL target=new URL(info.url);
        for (int i=0;i<4;i++) {
            if (Thread.currentThread().isInterrupted()) throw new IOException();
            HttpsURLConnection conn=(HttpsURLConnection)target.openConnection();
            transfer=conn;
            try {
                conn.setConnectTimeout(10000);
                conn.setReadTimeout(20000);
                conn.setUseCaches(false);
                conn.setInstanceFollowRedirects(false);
                conn.setRequestProperty("User-Agent","NewsRadar/"+BuildConfig.VERSION_NAME+" (Android)");
                int status=conn.getResponseCode();
                if (status==301 || status==302 || status==303 || status==307 || status==308) {
                    target=new URL(conn.getHeaderField("Location"));
                    if (!ReleaseInfo.allowedRedirect(target)) throw new IOException();
                    continue;
                }
                if (status!=200) throw new IOException();
                MessageDigest digest=MessageDigest.getInstance("SHA-256");
                int count=0;
                try (InputStream input=conn.getInputStream(); FileOutputStream stream=new FileOutputStream(output)) {
                    byte[] bytes=new byte[32768];
                    for (int n;(n=input.read(bytes))!=-1;) {
                        count+=n;
                        if (count>info.size || Thread.currentThread().isInterrupted()) throw new IOException();
                        digest.update(bytes,0,n);
                        stream.write(bytes,0,n);
                    }
                }
                if (!info.matches(count,digest.digest())) throw new ReaderStore.Notice("安装包校验失败");
                return;
            } finally {
                conn.disconnect();
                transfer=null;
            }
        }
        throw new IOException();
    }

    @SuppressWarnings("deprecation")
    private static Signature[] signers(PackageInfo info) {
        if (Build.VERSION.SDK_INT<28) return info.signatures;
        return info.signingInfo==null?null:info.signingInfo.getApkContentsSigners();
    }

    @SuppressWarnings("deprecation")
    private boolean compatible(ReleaseInfo release,File file) throws Exception {
        PackageManager manager=activity.getPackageManager();
        int flags=Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES;
        PackageInfo apk=manager.getPackageArchiveInfo(file.getAbsolutePath(),flags);
        PackageInfo installed=manager.getPackageInfo(activity.getPackageName(),flags);
        if (apk==null || !installed.packageName.equals(apk.packageName) || !release.version.equals(apk.versionName)
                || (Build.VERSION.SDK_INT>=28?apk.getLongVersionCode()<=installed.getLongVersionCode()
                                              :apk.versionCode<=installed.versionCode)) return false;
        Signature[] trusted=signers(installed);
        return trusted!=null && trusted.length>0 && Arrays.equals(trusted,signers(apk));
    }

    // The bridge accepts a version for confirmation, never a caller-supplied URL or path.
    void install(String version,boolean resume) throws Exception {
        if (AnalysisService.running()) throw new ReaderStore.Notice("请在简报分析完成后安装更新");
        if (resume) candidate=new ReleaseInfo(new JSONObject(cache.getString("metadata","")),BuildConfig.VERSION_NAME);
        ReleaseInfo info=candidate;
        if (info==null || !info.newer || !info.version.equals(version))
            throw new ReaderStore.Notice("请重新检查更新");
        if (!activity.getPackageManager().canRequestPackageInstalls()) {
            if (resume) throw new ReaderStore.Notice("尚未允许安装应用");
            activity.runOnUiThread(()->{
                if (activity.isDestroyed() || activity.isFinishing()) return;
                try {
                    activity.startActivityForResult(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                            Uri.parse("package:"+activity.getPackageName())),PERMISSION);
                } catch (RuntimeException denied) { toast("请在系统设置中允许 NewsRadar 安装应用"); }
            });
            return;
        }
        File folder=new File(activity.getCacheDir(),"updates");
        if (!folder.isDirectory() && !folder.mkdirs()) throw new IOException();
        File file=new File(folder,"NewsRadar.apk");
        download(info,file);
        if (!compatible(info,file)) throw new ReaderStore.Notice("安装包版本或签名不匹配");
        Uri uri=FileProvider.getUriForFile(activity,activity.getPackageName()+".updates",file);
        Intent intent=new Intent(Intent.ACTION_VIEW).setDataAndType(uri,"application/vnd.android.package-archive")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        activity.runOnUiThread(()->{
            if (activity.isDestroyed() || activity.isFinishing()) return;
            try { activity.startActivity(intent); }
            catch (RuntimeException denied) { toast("请从发布页安装更新"); }
        });
    }

    void toast(String text) {
        Toast.makeText(activity,text,Toast.LENGTH_SHORT).show();
    }
}
