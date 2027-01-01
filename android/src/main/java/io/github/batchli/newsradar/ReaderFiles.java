// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import android.content.Context;
import android.net.Uri;
import android.util.AtomicFile;

import org.json.JSONArray;
import org.json.JSONObject;
import org.json.JSONTokener;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URI;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/** SAF documents carry reading data only. Credentials, endpoints and service settings stay local. */
final class ReaderFiles {
    private static final Object TRACKING_LOCK=new Object();
    private static final int MAX_TRACKING=6*1024*1024;
    private static final int MAX_LIBRARY=2_000_000, MAX_BACKUP=32*1024*1024;
    private static final String FORMAT="NewsRadar-1";
    private static final List<String> SEARCH_SITES=Arrays.asList("weibo","zhihu","bilibili","douyin","baidu","toutiao","cctv");
    private final Context context;
    private final ReaderStore store;
    private final File file,history;

    ReaderFiles(Context context,ReaderStore store) {
        this.context=context.getApplicationContext();
        this.store=store;
        this.file=new File(context.getFilesDir(),"reader.json");
        this.history=new File(context.getFilesDir(),"history");
    }

    static void write(File file,byte[] bytes) throws Exception {
        AtomicFile dest=new AtomicFile(file);
        FileOutputStream out=dest.startWrite();
        try {
            out.write(bytes);
            dest.finishWrite(out);
        } catch (Exception e) {
            dest.failWrite(out);
            throw e;
        }
    }

    private static void require(boolean valid) throws ReaderStore.Notice {
        if (!valid) throw new ReaderStore.Notice("阅读数据格式或大小不符合要求。");
    }

    private static long integer(JSONObject row,String field,long min,long max) throws Exception {
        Object raw=row.opt(field);
        require(raw instanceof Number);
        long value=((Number)raw).longValue();
        require(((Number)raw).doubleValue()==value&&value>=min&&value<=max);
        return value;
    }

    private static String text(JSONObject row,String field,int limit) throws Exception {
        Object raw=row.opt(field);
        require(raw instanceof String&&((String)raw).length()<=limit);
        return (String)raw;
    }

    private static void fields(JSONObject row,String... names) throws Exception {
        List<String> allowed=Arrays.asList(names);
        for (Iterator<String> it=row.keys();it.hasNext();) require(allowed.contains(it.next()));
    }

    private static JSONArray array(JSONObject row,String field,int max) throws Exception {
        JSONArray values=row.optJSONArray(field);
        require(values!=null&&values.length()<=max);
        return values;
    }

    // The reading cursor and its reference must survive an immediate process exit together.
    // This private store stays outside the library export and Android backup.
    static byte[] tracking(String payload) throws Exception {
        require(payload!=null&&payload.length()<=MAX_TRACKING);
        byte[] bytes=payload.getBytes(StandardCharsets.UTF_8);
        require(bytes.length<=MAX_TRACKING);
        JSONTokener parser=new JSONTokener(payload);
        JSONObject data=new JSONObject(parser);
        require(parser.nextClean()==0);
        fields(data,"topics");
        JSONArray topics=array(data,"topics",16);
        Set<String> ids=new HashSet<>();
        for(int i=0;i<topics.length();i++) {
            JSONObject topic=topics.getJSONObject(i);
            String id=text(topic,"id",11);
            require(id.matches("r[0-9]{1,10}")&&ids.add(id)&&!text(topic,"query",64).trim().isEmpty());
            if(topic.has("read")) integer(topic,"read",0,9_007_199_254_740_991L);
            if(topic.has("seen")) array(topic,"seen",1600);
            if(topic.has("ignored")) array(topic,"ignored",32);
            JSONArray stories=array(topic,"stories",24);
            Set<Long> seqs=new HashSet<>();
            for(int k=0;k<stories.length();k++) {
                JSONObject story=stories.getJSONObject(k);
                require(seqs.add(integer(story,"seq",1,9_007_199_254_740_991L)));
                require(!text(story,"title",500).trim().isEmpty());
                integer(story,"at",1,9_007_199_254_740_991L);
                if(story.has("sources")) array(story,"sources",12);
            }
        }
        return bytes;
    }

    private File trackingFile() {
        return new File(context.getNoBackupFilesDir(),"tracking.json");
    }

    String loadTracking() throws Exception {
        synchronized(TRACKING_LOCK) {
            File file=trackingFile();
            require(file.length()<=MAX_TRACKING);
            try {
                String value=new String(new AtomicFile(file).readFully(),StandardCharsets.UTF_8);
                tracking(value);
                return value;
            } catch(FileNotFoundException missing) {
                if(file.exists()||new File(file+".bak").exists()) throw missing;
                return "";
            }
        }
    }

    void saveTracking(String payload) throws Exception {
        byte[] bytes=tracking(payload);
        synchronized(TRACKING_LOCK) {
            File file=trackingFile();
            write(file,bytes);
            // Some API levels only log a failed final rename.
            require(Arrays.equals(bytes,new AtomicFile(file).readFully()));
        }
    }

    private static void version(JSONObject row) throws Exception {
        require(!text(row,"title",500).trim().isEmpty());
        if (row.has("translated")) text(row,"translated",500);
        if (row.has("excerpt")) text(row,"excerpt",240);
        integer(row,"updatedAt",0,8640000000000000L);
        if (!row.isNull("rank")) integer(row,"rank",1,Integer.MAX_VALUE);
        require(text(row,"status",16).matches("direct|snapshot|cached|published|delayed|partial"));
    }

    // Older libraries may include retired providers. Keep each keyword without granting new access.
    private static JSONObject filterSearchSites(JSONObject data) throws Exception {
        JSONArray follows=data.optJSONArray("follows");
        if (follows==null) return data;
        for (int i=0;i<follows.length();i++) {
            JSONObject row=follows.getJSONObject(i);
            if (!row.has("sites")) continue;
            JSONArray sites=array(row,"sites",SEARCH_SITES.size()), allowed=new JSONArray();
            for (int j=0;j<sites.length();j++) {
                Object site=sites.opt(j);
                require(site instanceof String);
                if (SEARCH_SITES.contains(site)) allowed.put(site);
            }
            if (allowed.length()!=sites.length()) {
                row.remove("active");
                if (allowed.length()==0) row.remove("sites");
                else row.put("sites",allowed);
            }
        }
        return data;
    }

    static byte[] library(JSONObject data) throws Exception {
        fields(data,"version","seq","items","rules","follows");
        integer(data,"version",1,1);
        if (!data.isNull("seq")) integer(data,"seq",0,999999999999L);
        for (String type:new String[]{"rules","follows"}) {
            JSONArray entries=array(data,type,100);
            for (int i=0;i<entries.length();i++) {
                JSONObject row=entries.getJSONObject(i);
                require(!text(row,"keyword",64).trim().isEmpty());
                if (type.equals("rules")) {
                    fields(row,"keyword","mode");
                    require(text(row,"mode",6).matches("block|reduce"));
                } else {
                    fields(row,"keyword","category","muted","active","sites");
                    if (row.has("sites")) {
                        JSONArray selected=array(row,"sites",SEARCH_SITES.size());
                        for (int j=0;j<selected.length();j++)
                            require(SEARCH_SITES.contains(selected.opt(j)));
                    }
                    if (row.has("active")) require(row.opt("active") instanceof Boolean);
                    if (row.has("category")) text(row,"category",32);
                    if (row.has("muted")) require(row.opt("muted") instanceof Boolean);
                }
            }
        }
        JSONArray items=array(data,"items",1600);
        Set<String> ids=new HashSet<>();
        for (int i=0;i<items.length();i++) {
            JSONObject row=items.getJSONObject(i);
            fields(row,"id","platform","url","public","firstSeen","read","saved","split","analyzed","title","translated","excerpt","rank","updatedAt","status","history");
            String id=text(row,"id",9);
            require(id.matches("l[0-9a-z]{1,8}")&&ids.add(id));
            String platform=text(row,"platform",40);
            require(platform.matches("[a-z_]+"));
            URI link=URI.create(text(row,"url",2048));
            require(("https".equals(link.getScheme())||"http".equals(link.getScheme()))&&link.getHost()!=null&&link.getUserInfo()==null);
            for (String field:new String[]{"public","saved","split","read","analyzed"})
                if (row.has(field)) require(row.opt(field) instanceof Boolean);
            require(row.optBoolean("public")||row.optBoolean("saved"));
            // Search bookmarks contain article links only. Public boards have their own link formats.
            if (!row.optBoolean("public")) {
                if ("baidu".equals(platform)) require(link.toString().matches("https://baijiahao\\.baidu\\.com/s\\?id=[0-9]{1,20}"));
                if ("toutiao".equals(platform)) require(link.toString().matches("https://www\\.toutiao\\.com/article/[0-9]{1,20}"));
            }
            version(row);
            integer(row,"firstSeen",0,row.getLong("updatedAt"));
            if (row.has("history")) {
                JSONArray entries=array(row,"history",8);
                for (int j=0;j<entries.length();j++) {
                    JSONObject prior=entries.getJSONObject(j);
                    fields(prior,"title","translated","excerpt","rank","updatedAt","status");
                    version(prior);
                }
            }
        }
        byte[] bytes=data.toString().getBytes(StandardCharsets.UTF_8);
        require(bytes.length<=MAX_LIBRARY);
        return bytes;
    }

    JSONObject load() throws Exception {
        synchronized (ReaderFiles.class) {
            if (!file.exists()) return new JSONObject();
            require(file.length()<=MAX_LIBRARY);
            return filterSearchSites(new JSONObject(new String(new AtomicFile(file).readFully(),StandardCharsets.UTF_8)));
        }
    }

    void save(JSONObject data) throws Exception {
        byte[] bytes=library(data);
        synchronized (ReaderFiles.class) { write(file,bytes); }
    }

    private static JSONObject prefs(JSONObject settings) throws Exception {
        return new JSONObject().put("take",settings.optInt("take",30)).put("limit",settings.optInt("limit",6))
                .put("threshold",settings.optInt("threshold",5));
    }

    private String[] names() {
        String[] names=history.list((dir,id)->id.matches("[0-9]{13}-(quick|ai)"));
        return names==null?new String[0]:names;
    }

    private String read(String name) throws Exception {
        File entry=new File(history,name);
        require(entry.length()<=4_000_000);
        String markdown=new String(new AtomicFile(entry).readFully(),StandardCharsets.UTF_8);
        require(!markdown.trim().isEmpty()&&markdown.length()<=1_000_000);
        return markdown;
    }

    private static void append(ByteArrayOutputStream bytes,String value) throws Exception {
        byte[] next=value.getBytes(StandardCharsets.UTF_8);
        require(bytes.size()+next.length<=MAX_BACKUP);
        bytes.write(next);
    }

    void writeBackup(Uri uri) throws Exception {
        require("content".equals(uri.getScheme()));
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        synchronized (ReaderFiles.class) {
            JSONObject data=load();
            if (data.length()==0) data.put("version",1).put("seq",0).put("items",new JSONArray())
                    .put("rules",new JSONArray()).put("follows",new JSONArray());
            library(data);
            append(bytes,"{\"format\":\""+FORMAT+"\",\"library\":"+data+",\"preferences\":"+prefs(store.settings())+",\"history\":[");
            String[] entries=names();
            require(entries.length<=5000);
            for (int i=0;i<entries.length;i++) {
                String id=entries[i];
                JSONObject row=new JSONObject().put("time",Long.parseLong(id.substring(0,13)))
                        .put("kind",id.endsWith("-ai")?"digest":"quick").put("markdown",read(id));
                append(bytes,(i==0?"":",")+row);
            }
            append(bytes,"]}");
        }
        try (OutputStream out=context.getContentResolver().openOutputStream(uri,"wt")) {
            require(out!=null);
            bytes.writeTo(out);
        }
    }

    static JSONObject parse(InputStream input) throws Exception {
        require(input!=null);
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        byte[] buffer=new byte[16384];
        for (int n;(n=input.read(buffer))!=-1;) {
            require(n<=MAX_BACKUP-bytes.size());
            bytes.write(buffer,0,n);
        }
        String source=StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes.toByteArray())).toString();
        JSONTokener tokener=new JSONTokener(source);
        Object decoded;
        try { decoded=tokener.nextValue(); }
        catch (StackOverflowError deep) { throw new ReaderStore.Notice("备份结构过于复杂。"); }
        require(decoded instanceof JSONObject && tokener.nextClean()==0);
        JSONObject data=(JSONObject)decoded;
        require(FORMAT.equals(data.opt("format")));
        library(filterSearchSites(data.getJSONObject("library")));
        JSONObject values=data.getJSONObject("preferences");
        integer(values,"take",1,50);
        integer(values,"limit",1,20);
        integer(values,"threshold",0,10);
        JSONArray entries=array(data,"history",5000);
        for (int i=0;i<entries.length();i++) {
            JSONObject row=entries.getJSONObject(i);
            integer(row,"time",1000000000000L,9999999999999L);
            require(text(row,"kind",6).matches("quick|digest"));
            require(!text(row,"markdown",1_000_000).trim().isEmpty());
        }
        return data;
    }

    static String fingerprint(String markdown) throws Exception {
        byte[] text=markdown.replace("\r\n","\n").trim().getBytes(StandardCharsets.UTF_8);
        return new java.math.BigInteger(1,MessageDigest.getInstance("SHA-256").digest(text)).toString(16);
    }

    static String freshId(long time,String kind,Set<String> names) throws Exception {
        String suffix=kind.equals("digest")?"-ai":"-quick";
        while (time<=9999999999999L) {
            String id=String.format(Locale.ROOT,"%013d",time++)+suffix;
            if (names.add(id)) return id;
        }
        throw new ReaderStore.Notice("备份中的简报时间超出范围。");
    }

    // Search permissions must be granted again on the receiving device.
    static JSONObject importedLibrary(JSONObject data) throws Exception {
        JSONObject restored=data.getJSONObject("library");
        JSONArray follows=restored.getJSONArray("follows");
        for (int i=0;i<follows.length();i++) {
            follows.getJSONObject(i).remove("active");
            follows.getJSONObject(i).remove("sites");
        }
        return restored;
    }

    void restore(Uri uri) throws Exception {
        require("content".equals(uri.getScheme()));
        JSONObject data;
        try (InputStream input=context.getContentResolver().openInputStream(uri)) {
            data=parse(input);
        }
        synchronized (ReaderFiles.class) {
            Set<String> names=new HashSet<>(Arrays.asList(names())),seen=new HashSet<>();
            for (String name:names) seen.add(fingerprint(read(name)));
            JSONArray entries=data.getJSONArray("history");
            List<File> added=new ArrayList<>();
            JSONObject before=prefs(store.settings());
            try {
                for (int i=0;i<entries.length();i++) {
                    JSONObject row=entries.getJSONObject(i);
                    String markdown=row.getString("markdown");
                    if (!seen.add(fingerprint(markdown))) continue;
                    String id=freshId(row.getLong("time"),row.getString("kind"),names);
                    store.archive(id,markdown);
                    added.add(new File(history,id));
                }
                store.restorePreferences(data.getJSONObject("preferences"));
                save(importedLibrary(data));
            } catch (Exception failure) {
                // Only remove files that this failed transaction created.
                for (File entry:added) new AtomicFile(entry).delete();
                store.restorePreferences(before);
                throw failure;
            }
        }
    }
}
