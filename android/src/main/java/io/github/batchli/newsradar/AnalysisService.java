// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import android.Manifest;
import android.app.Activity;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.IBinder;
import org.json.JSONObject;

import java.io.IOException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** A single user-initiated job, independent of the activity and its WebView. */
public final class AnalysisService extends Service {
    private static final String CHANNEL="analysis";
    private static final int NOTIFICATION=42;
    private static final Object LOCK=new Object();
    private static Job current;
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private Job owned;
    private NotificationManager notifications;

    private static final class Job {
        final long id=System.currentTimeMillis();
        final Network network=new Network();
        JSONObject request;
        String digestId;
        String state="running", label="正在整理热点";
        boolean cancelled, publishing;
        Thread runner;

        Job(JSONObject data) { request=data; }

        void check() throws InterruptedException {
            synchronized (LOCK) {
                if (cancelled || current!=this || Thread.currentThread().isInterrupted())
                    throw new InterruptedException();
            }
        }
        void finish(String result, String message) {
            synchronized (LOCK) {
                state=result;
                label=message;
                request=null;
                runner=null;
            }
        }
    }

    static boolean running() {
        synchronized (LOCK) {
            return current!=null && "running".equals(current.state);
        }
    }

    static JSONObject status() throws Exception {
        synchronized (LOCK) {
            if (current==null) return new JSONObject();
            return new JSONObject().put("id",current.id).put("state",current.state)
                    .put("label",current.label).put("cancelable",running() && !current.publishing && !current.cancelled);
        }
    }

    static JSONObject start(Activity activity, JSONObject request) throws Exception {
        synchronized (LOCK) {
            if (running()) throw new ReaderStore.Notice("已有简报正在分析。");
            if (request.getJSONArray("items").length()==0) throw new ReaderStore.Notice("请先刷新热榜。");
            current=new Job(request);
            try {
                activity.startForegroundService(new Intent(activity,AnalysisService.class).putExtra("id",current.id));
            } catch (RuntimeException denied) {
                current=null;
                throw new ReaderStore.Notice("请返回应用后重新开始分析。");
            }
            if (Build.VERSION.SDK_INT>=33 &&
                    activity.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED) {
                activity.runOnUiThread(()->{
                    if (!activity.isFinishing() && !activity.isDestroyed())
                        activity.requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},42);
                });
            }
            return status();
        }
    }

    static boolean cancelJob(long id) {
        Job job;
        synchronized (LOCK) {
            if (!running() || current.id!=id || current.publishing) return false;
            job=current;
            job.cancelled=true;
            job.label="正在取消";
            if (job.runner!=null) job.runner.interrupt();
        }
        job.network.cancel();
        return true;
    }

    @Override public IBinder onBind(Intent intent) { return null; }

    @Override public void onCreate() {
        super.onCreate();
        notifications=getSystemService(NotificationManager.class);
        notifications.createNotificationChannel(new NotificationChannel(
                CHANNEL,"简报分析",NotificationManager.IMPORTANCE_LOW));
    }

    private Notification notification(Job job, boolean active) {
        int flags=PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT;
        Intent open=new Intent(this,MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP)
                .putExtra("openDigest",!active && "done".equals(job.state));
        if (!active && job.digestId!=null) open.putExtra("digestId",job.digestId);
        PendingIntent tap=PendingIntent.getActivity(this,42,open,flags);
        Notification.Builder builder=new Notification.Builder(this,CHANNEL)
                .setSmallIcon(R.drawable.ic_analysis).setContentTitle("追闻 · 每日简报")
                .setContentText(job.label).setContentIntent(tap).setOnlyAlertOnce(true)
                .setOngoing(active).setAutoCancel(!active).setVisibility(Notification.VISIBILITY_PRIVATE);
        if (active) {
            builder.setProgress(0,0,true);
            if (!job.publishing) {
                Intent cancel=new Intent(this,AnalysisService.class).setAction("cancel").putExtra("id",job.id);
                builder.addAction(new Notification.Action.Builder(null,"取消",
                        PendingIntent.getService(this,(int)job.id,cancel,flags)).build());
            }
        }
        return builder.build();
    }

    @Override public int onStartCommand(Intent intent,int flags,int startId) {
        long id=intent==null ? -1 : intent.getLongExtra("id",-1);
        if (intent!=null && "cancel".equals(intent.getAction())) {
            cancelJob(id);
            if (!running()) stopSelf(startId);
            return START_NOT_STICKY;
        }
        synchronized (LOCK) {
            if (!running() || id!=current.id) {
                if (!running()) stopSelf(startId);
                return START_NOT_STICKY;
            }
            Job job=current;
            owned=job;
            try {
                startForeground(NOTIFICATION,notification(job,true));
                worker.execute(()->runJob(job));
            } catch (RuntimeException denied) {
                job.finish("error","后台分析启动失败，请重试。");
                stopSelf();
            }
        }
        return START_NOT_STICKY;
    }

    private void update(Job job,String text) throws InterruptedException {
        synchronized (LOCK) {
            job.check();
            job.label=text;
            notifications.notify(NOTIFICATION,notification(job,true));
        }
    }

    private void runJob(Job job) {
        synchronized (LOCK) { job.runner=Thread.currentThread(); }
        String result="error", message="分析未完成，请检查模型配置。";
        try {
            job.check();
            ReaderStore store=new ReaderStore(this);
            boolean deliver=job.request.optBoolean("deliver");
            String markdown=DigestEngine.generate(job.request,(prompt,titles)->{
                job.check();
                String reply=store.model(job.network,new JSONObject().put("instruction",prompt).put("items",titles));
                job.check();
                return reply;
            },label->update(job,label));
            synchronized (LOCK) {
                job.check();
                job.publishing=true;
            }
            update(job,"正在保存简报");
            job.digestId=store.archive(System.currentTimeMillis()+"-ai",markdown);
            result="done";
            message="简报已生成";
            if (deliver) {
                update(job,"正在推送");
                try { message=store.deliver(job.network,markdown); }
                catch (Exception failed) { message="简报已保存，请检查推送设置。"; }
            }
        } catch (ReaderStore.Notice | DigestEngine.Failure e) {
            message=e.getMessage();
        } catch (IOException e) {
            message="模型连接失败，请检查网络后重试。";
        } catch (Exception ignored) {
            // Keep server replies, credentials and titles out of notifications.
        } finally {
            job.network.cancel();
            synchronized (LOCK) {
                if (current==job) {
                    if (job.cancelled) job.finish("cancelled","分析已取消");
                    else job.finish(result,message);
                    stopForeground(STOP_FOREGROUND_REMOVE);
                    if (!job.cancelled && notifications.areNotificationsEnabled())
                        notifications.notify(NOTIFICATION,notification(job,false));
                    stopSelf();
                }
            }
        }
    }

    @Override public void onTimeout(int startId,int fgsType) {
        if (owned!=null) cancelJob(owned.id);
        stopSelf();
    }

    @Override public void onDestroy() {
        if (owned!=null) cancelJob(owned.id);
        worker.shutdownNow();
        super.onDestroy();
    }
}
