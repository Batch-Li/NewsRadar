// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.PersistableBundle;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.Instant;
import java.time.LocalTime;
import java.time.ZonedDateTime;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

/** Local summaries use public boards only, with no model, WebView or webhook dependency. */
public final class ReaderJobs extends JobService {
    private static final String[] KEYS={"morning","evening","alerts"};
    private static final int FIRST_ID=730;
    private static final long WINDOW=4*60*60_000L;
    private static final String CHANNEL="reader";
    private final Handler main=new Handler(Looper.getMainLooper());
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private final Map<Integer,Work> running=new HashMap<>();

    private static String at(JSONObject prefs,String key) {
        return prefs.optString(key+"Time",key.equals("morning")?"08:00":"18:00");
    }

    static void validate(JSONObject prefs) throws ReaderStore.Notice {
        for (String key:KEYS) if (!key.equals("alerts")&&prefs.optBoolean(key)
                &&!at(prefs,key).matches("(?:[01]\\d|2[0-3]):[0-5]\\d"))
            throw new ReaderStore.Notice("请填写有效的晨报和晚报时间。");
    }

    static long next(ZonedDateTime now,String time) {
        ZonedDateTime target=now.toLocalDate().atTime(LocalTime.parse(time)).atZone(now.getZone());
        if (!target.isAfter(now)) target=now.toLocalDate().plusDays(1).atTime(LocalTime.parse(time)).atZone(now.getZone());
        return target.toInstant().toEpochMilli();
    }

    static void schedule(Context context,JSONObject prefs) {
        schedule(context,prefs,-1);
    }

    private static synchronized void schedule(Context context,JSONObject prefs,int completed) {
        JobScheduler scheduler=context.getSystemService(JobScheduler.class);
        if (scheduler==null) return;
        ZonedDateTime now=ZonedDateTime.now();
        for (int i=0;i<KEYS.length;i++) {
            String key=KEYS[i];
            int id=FIRST_ID+i;
            JobInfo old=scheduler.getPendingJob(id);
            if (!prefs.optBoolean(key)) {
                if (old!=null) scheduler.cancel(id);
                continue;
            }
            JobInfo.Builder job=new JobInfo.Builder(id,new ComponentName(context,ReaderJobs.class))
                    .setPersisted(true).setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY);
            if (key.equals("alerts")) {
                if (old!=null) continue;
                job.setPeriodic(30*60_000L);
            } else {
                String time=at(prefs,key);
                long target;
                try { target=next(now,time); }
                catch (java.time.DateTimeException invalid) { continue; }
                long ms=now.toInstant().toEpochMilli();
                if (old!=null&&id!=completed) {
                    PersistableBundle previous=old.getExtras();
                    long due=previous.getLong("due");
                    if (due==target || (time.equals(previous.getString("time"))&&due<=ms&&ms-due<WINDOW)) continue;
                }
                PersistableBundle extra=new PersistableBundle();
                extra.putLong("due",target);
                extra.putString("time",time);
                job.setExtras(extra).setMinimumLatency(target-ms)
                        .setBackoffCriteria(15*60_000L,JobInfo.BACKOFF_POLICY_LINEAR);
            }
            scheduler.schedule(job.build());
        }
    }

    private final class Work implements Runnable {
        final JobParameters params;
        Future<?> future;
        Work(JobParameters params) { this.params=params; }
        @Override public void run() {
            boolean retry;
            try { retry=!runJob(params); }
            catch (Exception interrupted) { retry=true; }
            boolean again=retry&&!key(params).equals("alerts");
            main.post(()->{
                if (!running.remove(params.getJobId(),this)) return;
                jobFinished(params,again);
                if (!again&&!key(params).equals("alerts")) {
                    try { schedule(ReaderJobs.this,new ReaderStore(ReaderJobs.this).settings(),params.getJobId()); }
                    catch (Exception ignored) { /* Recover schedules on the next launch. */ }
                }
            });
        }
    }

    @Override public boolean onStartJob(JobParameters params) {
        Work work=new Work(params);
        running.put(params.getJobId(),work);
        work.future=worker.submit(work);
        return true;
    }

    @Override public boolean onStopJob(JobParameters params) {
        Work work=running.remove(params.getJobId());
        if (work!=null) work.future.cancel(true);
        return true;
    }

    @Override public void onDestroy() {
        worker.shutdownNow();
        super.onDestroy();
    }

    private static String key(JobParameters params) { return KEYS[params.getJobId()-FIRST_ID]; }

    private boolean runJob(JobParameters params) throws Exception {
        ReaderStore store=new ReaderStore(this);
        ReaderFiles files=new ReaderFiles(this,store);
        JSONObject prefs=store.settings();
        String key=key(params);
        boolean alerts=key.equals("alerts");
        if (!prefs.optBoolean(key)) return true;
        SharedPreferences done=getSharedPreferences("localEditions",MODE_PRIVATE);
        long due=params.getExtras().getLong("due");
        ZonedDateTime now=ZonedDateTime.now();
        String date=now.toLocalDate().toString();
        if (!alerts && (date.equals(done.getString(key,"")) || !at(prefs,key).equals(params.getExtras().getString("time"))
                || !Instant.ofEpochMilli(due).atZone(now.getZone()).toLocalDate().equals(now.toLocalDate())
                || System.currentTimeMillis()-due>WINDOW)) return true;
        if (alerts && (!canNotify()||!LocalEdition.hasFollows(files.load()))) return true;
        JSONArray sources=LocalEdition.sources(prefs);
        if (sources.length()==0) return true;
        JSONArray boards=PublicCharts.load(new Network(),sources).getJSONArray("boards");
        if (Thread.currentThread().isInterrupted()) throw new InterruptedException();
        if (boards.length()==0) return false;
        if (!prefs.toString().equals(store.settings().toString())) return false;
        LocalEdition edition=LocalEdition.select(boards,prefs,files.load(),System.currentTimeMillis());
        if (Thread.currentThread().isInterrupted()) throw new InterruptedException();
        if (alerts) {
            JSONObject seen=new JSONObject(done.getString("seen","{}"));
            String message=edition.alerts(seen,System.currentTimeMillis());
            if (!message.isEmpty()) notify(params.getJobId(),"关注更新",message,null);
            done.edit().putString("seen",seen.toString()).commit();
        } else {
            String label=key.equals("morning")?"晨报":"晚报";
            String markdown=edition.markdown(label,date);
            if (markdown.isEmpty()) return false;
            // Stable per-slot IDs make a system retry idempotent after an interrupted archive.
            String digestId=store.archive((due+(key.equals("morning")?1:2))+"-ai",markdown);
            if (done.edit().putString(key,date).commit()) notify(params.getJobId(),label,"本地简报已整理，轻点阅读",digestId);
        }
        return true;
    }

    private boolean canNotify() {
        return (Build.VERSION.SDK_INT<33||checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)==PackageManager.PERMISSION_GRANTED)
                &&getSystemService(NotificationManager.class).areNotificationsEnabled();
    }

    private void notify(int id,String title,String message,String digestId) {
        if (!canNotify()) return;
        NotificationManager manager=getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(CHANNEL,"晨晚报与关注提醒",NotificationManager.IMPORTANCE_DEFAULT));
        Intent intent=new Intent(this,MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP);
        if (digestId==null) intent.putExtra("openFollows",true);
        else intent.putExtra("openDigest",true).putExtra("digestId",digestId);
        PendingIntent open=PendingIntent.getActivity(this,id,intent,PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
        manager.notify(id,new Notification.Builder(this,CHANNEL).setSmallIcon(R.drawable.ic_analysis)
                .setContentTitle("追闻 · "+title).setContentText(message).setContentIntent(open)
                .setAutoCancel(true).setVisibility(Notification.VISIBILITY_PRIVATE).build());
    }
}
