// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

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
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.net.SocketTimeoutException;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.concurrent.TimeUnit;
import javax.net.ssl.HttpsURLConnection;

/** Only public GitHub metadata and the installed application's own signer are trusted. */
final class AppUpdater {
    static final int PERMISSION=101;
    private final MainActivity activity;
    private final SharedPreferences cache;
    private final Network network=new Network();
    private volatile HttpsURLConnection transfer;
    private ReleaseInfo candidate;

    AppUpdater(MainActivity activity) {
        this.activity=activity;
        cache=activity.getSharedPreferences("releases",Context.MODE_PRIVATE);
    }

    JSONObject check(boolean automatic) throws Exception {
        long now=System.currentTimeMillis(), age=now-cache.getLong("checked",0);
        String cached=cache.getString("metadata","");
        if (automatic && !cached.isEmpty() && age>=0 && age<TimeUnit.DAYS.toMillis(1)) {
            candidate=new ReleaseInfo(new JSONObject(cached),BuildConfig.VERSION_NAME);
        } else {
            String response=null;
            for (String location:new String[]{ReleaseInfo.LATEST,ReleaseInfo.DOWNLOADS+"latest.json",
                    ReleaseInfo.CDN+"latest.json",ReleaseInfo.RAW+"latest.json"}) {
                if (Thread.currentThread().isInterrupted()) throw new IOException();
                try {
                    String data=network.chart(location,null);
                    ReleaseInfo parsed=new ReleaseInfo(new JSONObject(data),BuildConfig.VERSION_NAME);
                    response=data;
                    candidate=parsed;
                    if (parsed.newer || location.equals(ReleaseInfo.LATEST)) break;
                } catch (IOException | org.json.JSONException | ReaderStore.Notice unavailable) {
                    // Continue with an independently reachable origin.
                }
            }
            if (response==null) throw new ReaderStore.Notice("更新站点暂时无法连接");
            cache.edit().putString("metadata",response).putLong("checked",now).apply();
        }
        return new JSONObject().put("available",candidate.newer).put("version",candidate.version)
                .put("size",candidate.size).put("notes",candidate.notes).put("mirror",candidate.mirror)
                .put("download",candidate.url).put("browser",candidate.downloadUrls()[0]);
    }

    void close() {
        network.cancel();
        HttpsURLConnection current=transfer;
        if (current!=null) current.disconnect();
    }

    private void progress(String text) {
        activity.runOnUiThread(()->{
            if (!activity.isDestroyed()) activity.updateProgress(text);
        });
    }

    private void download(ReleaseInfo info,File output) throws Exception {
        String[] urls=info.downloadUrls();
        if (output.length()==info.size && verified(info,output)) return;
        for(int i=0;i<urls.length;i++){
            progress("下载线路 "+(i+1)+" / "+urls.length);
            try {
                downloadFrom(info,urls[i],output);
                return;
            } catch (IOException | ReaderStore.Notice unavailable) {
                if(Thread.currentThread().isInterrupted() || i==urls.length-1)throw unavailable;
            }
        }
    }

    private static boolean verified(ReleaseInfo info, File file) throws Exception {
        if(file.length()!=info.size)return false;
        MessageDigest digest=MessageDigest.getInstance("SHA-256");
        try(FileInputStream input=new FileInputStream(file)){
            byte[] block=new byte[32768];
            for(int n;(n=input.read(block))!=-1;)digest.update(block,0,n);
        }
        return info.matches((int)file.length(),digest.digest());
    }

    private void downloadFrom(ReleaseInfo info,String source,File output) throws Exception {
        URL target=new URL(source);
        for (int i=0;i<4;i++) {
            if (Thread.currentThread().isInterrupted()) throw new IOException();
            HttpsURLConnection conn=(HttpsURLConnection)target.openConnection();
            transfer=conn;
            try {
                conn.setConnectTimeout(8000);
                conn.setReadTimeout(25000);
                long offset=output.length();
                if(offset>0 && offset<info.size)conn.setRequestProperty("Range","bytes="+offset+"-");
                conn.setUseCaches(false);
                conn.setRequestProperty("Accept-Encoding","identity");
                conn.setInstanceFollowRedirects(false);
                conn.setRequestProperty("User-Agent","NewsRadar/"+BuildConfig.VERSION_NAME+" (Android)");
                int status=conn.getResponseCode();
                if (status==301 || status==302 || status==303 || status==307 || status==308) {
                    String location=conn.getHeaderField("Location");
                    if (location==null) throw new IOException();
                    target=new URL(location);
                    if (!ReleaseInfo.allowedRedirect(target)) throw new ReaderStore.Notice("下载地址校验失败");
                    continue;
                }
                boolean append=status==206&&ReleaseInfo.canAppend(conn.getHeaderField("Content-Range"),offset,info.size);
                if (status!=200&&!append) throw new ReaderStore.Notice("下载服务异常（HTTP "+status+"）");
                if(conn.getContentType()!=null&&conn.getContentType().startsWith("text/html"))
                    throw new ReaderStore.Notice("下载站点未返回安装包");
                int count=append?(int)offset:0,reported=-1;
                try (InputStream input=conn.getInputStream(); FileOutputStream stream=new FileOutputStream(output,append)) {
                    byte[] bytes=new byte[32768];
                    for (int n;(n=input.read(bytes))!=-1;) {
                        count+=n;
                        if (Thread.currentThread().isInterrupted()) throw new IOException();
                        if (count>info.size) throw new ReaderStore.Notice("安装包大小不符");
                        stream.write(bytes,0,n);
                        int percent=(int)(count*100L/info.size);
                        if (percent>=reported+5) {
                            progress("正在下载 "+percent+"%");
                            reported=percent;
                        }
                    }
                }
                if (count!=info.size) throw new ReaderStore.Notice("下载中断，安装包不完整");
                progress("正在校验安装包…");
                if (!verified(info,output)) throw new ReaderStore.Notice("安装包校验失败");
                return;
            } finally {
                conn.disconnect();
                transfer=null;
            }
        }
        throw new IOException();
    }

    static String failure(Exception e) {
        if (e instanceof ReaderStore.Notice) return e.getMessage();
        if (e instanceof SocketTimeoutException) return "下载超时，请切换网络后重试";
        if (e instanceof java.net.UnknownHostException) return "无法连接下载站点";
        if (e instanceof java.io.FileNotFoundException) return "无法保存安装包，请检查存储空间";
        return "下载中断，请重试";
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
        if (!folder.isDirectory() && !folder.mkdirs()) throw new ReaderStore.Notice("无法创建下载目录");
        if (folder.getUsableSpace()<info.size) throw new ReaderStore.Notice("存储空间不足");
        File file=new File(folder,"NewsRadar-"+info.version+".apk");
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
