// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.AtomicFile;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.time.Instant;
import java.time.ZoneId;
import java.util.Arrays;
import java.util.Comparator;
import java.util.Locale;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

final class ReaderStore {
    static final class Notice extends Exception {
        Notice(String message) { super(message); }
    }

    private final SharedPreferences prefs;
    private final Context context;
    private final File history;
    private static final String ALIAS = "NewsRadar.secrets.v1";

    ReaderStore(Context context) {
        this.context = context.getApplicationContext();
        prefs = context.getSharedPreferences("reader", Context.MODE_PRIVATE);
        history = new File(context.getFilesDir(), "history");
        history.mkdirs();
    }

    private SecretKey key() throws Exception {
        KeyStore store = KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        if (store.containsAlias(ALIAS)) return (SecretKey) store.getKey(ALIAS, null);
        KeyGenerator gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        gen.init(new KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());
        return gen.generateKey();
    }

    private String scope(JSONObject settings, String type) {
        return type + ":" + settings.optString(type.equals("key") ? "endpoint" : "platform");
    }

    private void storeSecret(SharedPreferences.Editor editor, String scope, String value) throws Exception {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key());
        cipher.updateAAD(scope.getBytes(StandardCharsets.UTF_8));
        byte[] encrypted = cipher.doFinal(value.getBytes(StandardCharsets.UTF_8));
        editor.putString(scope, Base64.encodeToString(cipher.getIV(), Base64.NO_WRAP) + "." +
                Base64.encodeToString(encrypted, Base64.NO_WRAP));
    }

    private String secret(JSONObject settings, String type) throws Exception {
        String scope = scope(settings, type);
        String value = prefs.getString(scope, "");
        if (value.isEmpty()) throw new Notice(type.equals("key") ? "请先填写 API Key。" : "请配置群机器人。");
        int sep = value.indexOf('.');
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, key(), new GCMParameterSpec(128, Base64.decode(value.substring(0, sep), 0)));
        cipher.updateAAD(scope.getBytes(StandardCharsets.UTF_8));
        return new String(cipher.doFinal(Base64.decode(value.substring(sep + 1), 0)), StandardCharsets.UTF_8);
    }

    static boolean upgradeSources(JSONObject settings) throws Exception {
        JSONArray selected=settings.optJSONArray("sources");
        JSONArray current=LocalEdition.selectedSources(selected);
        if (selected!=null&&selected.toString().equals(current.toString())) return false;
        settings.put("sources",current);
        return true;
    }

    JSONObject settings() throws Exception {
        synchronized (ReaderStore.class) {
            JSONObject current=new JSONObject(prefs.getString("configuration", "{}"));
            if (upgradeSources(current)) {
                if (!prefs.edit().putString("configuration",current.toString()).commit())
                    throw new Notice("信息源设置升级失败。");
            }
            return current;
        }
    }

    void restorePreferences(JSONObject values) throws Exception {
        JSONObject current=settings();
        for (String field:new String[]{"take","limit","threshold"}) current.put(field,values.getInt(field));
        if (!prefs.edit().putString("configuration",current.toString()).commit()) throw new Notice("阅读偏好保存失败。");
    }

    private JSONObject state() throws Exception {
        JSONObject settings = settings();
        JSONObject stored = new JSONObject();
        for (String type : new String[]{"key", "hook"}) stored.put(type, prefs.contains(scope(settings, type)));
        return new JSONObject().put("version",BuildConfig.VERSION_NAME)
                .put("prefs", settings).put("stored", stored).put("history", list(""))
                .put("usage",UsageMeter.read(prefs));
    }

    private String endpoint(JSONObject settings) throws Exception {
        String base = settings.getString("endpoint").trim().replaceFirst("/+$", "").replaceFirst("/chat/completions$", "");
        if (Network.secure(base).getQuery() != null) throw new Notice("请检查 Base URL。");
        settings.put("endpoint", base);
        return base + "/chat/completions";
    }

    private JSONObject save(JSONObject args) throws Exception {
        JSONObject settings = args.getJSONObject("prefs");
        upgradeSources(settings);
        endpoint(settings);
        UsageMeter.validate(settings);
        ReaderJobs.validate(settings);
        if (settings.getString("model").trim().isEmpty()) throw new Notice("请填写模型名。");
        JSONObject secrets = args.optJSONObject("secrets");
        SharedPreferences.Editor edit = prefs.edit();
        for (String type : new String[]{"key", "hook"}) {
            settings.remove(type);
            String supplied = secrets == null ? "" : secrets.optString(type).trim();
            if (supplied.isEmpty()) {
                if (type.equals("hook") && settings.optBoolean("webhook") && !prefs.contains(scope(settings, type)))
                    throw new Notice("请填写 Webhook 地址。");
                continue;
            }
            if (supplied.contains("\r") || supplied.contains("\n")) throw new Notice("请检查凭据格式。");
            if (type.equals("hook")) Network.secure(supplied);
            storeSecret(edit, scope(settings, type), supplied);
        }
        if (!edit.putString("configuration", settings.toString()).commit())
            throw new Notice("保存设置失败。");
        ReaderJobs.schedule(context,settings);
        return state();
    }

    private JSONObject forget(String field) throws Exception {
        if (!field.equals("key")&&!field.equals("hook")) throw new Notice("请选择已配置的服务。");
        JSONObject cfg=settings();
        if (field.equals("hook")) cfg.put("webhook",false);
        else cfg.put("autoTranslate","ask");
        if (!prefs.edit().remove(scope(cfg,field)).putString("configuration",cfg.toString()).commit())
            throw new Notice("移除失败，请重试。");
        return state();
    }

    String model(Network network, JSONObject args) throws Exception {
        boolean test = args.optBoolean("test");
        JSONObject cfg = test ? args.getJSONObject("prefs") : settings();
        if (args.optBoolean("automatic") && (!"on".equals(cfg.optString("autoTranslate"))
                || !cfg.optString("model").equals(args.optString("model"))
                || !cfg.optString("endpoint").equals(args.optString("endpoint"))))
            throw new Notice("自动翻译设置已更改");
        String url = endpoint(cfg);
        String token = test ? args.optString("key").trim() : "";
        if (token.isEmpty()) token = secret(cfg, "key");
        JSONArray messages = new JSONArray();
        if (test) {
            messages.put(new JSONObject().put("role","user").put("content","Reply with OK."));
        } else {
            String instruction = args.getString("instruction");
            messages.put(new JSONObject().put("role","system").put("content",instruction));
            messages.put(new JSONObject().put("role","user").put("content",args.getJSONArray("items").toString()));
        }
        JSONObject request = new JSONObject().put("model",cfg.getString("model")).put("messages",messages);
        if (cfg.getString("model").toLowerCase(Locale.ROOT).matches("(.*/)?deepseek-(v4(\\.1)?-)?(flash|pro)(-.*)?"))
            request.put("thinking",new JSONObject().put("type","disabled"));
        // A connection test may use an edited endpoint, but cannot lift a saved daily cap.
        JSONObject limits=cfg;
        if (test) {
            JSONObject saved=settings();
            limits=new JSONObject(cfg.toString());
            for (String field:new String[]{"dailyCalls","dailyBudget"}) {
                double cap=saved.optDouble(field,0), draft=cfg.optDouble(field,0);
                if (cap>0&&(draft<=0||draft>cap)) limits.put(field,cap);
            }
            if (saved.optDouble("dailyBudget",0)>0)
                for (String field:new String[]{"inputPrice","outputPrice"})
                    limits.put(field,Math.max(saved.optDouble(field,0),cfg.optDouble(field,0)));
        }
        UsageMeter meter=UsageMeter.reserve(prefs,limits,request,test);
        JSONObject response=new JSONObject(network.request(url, request.toString(), token));
        meter.finish(prefs,response.optJSONObject("usage"));
        return response.getJSONArray("choices").getJSONObject(0).getJSONObject("message").getString("content");
    }

    String deliver(Network network, String text) throws Exception {
        JSONObject cfg = settings();
        if (!cfg.optBoolean("webhook")) throw new Notice("请开启消息推送。");
        String platform = cfg.getString("platform");
        String hook = secret(cfg, "hook");
        int sent = 0;
        try {
            while (!text.isEmpty()) {
                int end = Math.min(1500, text.length());
                if (end < text.length()) {
                    int newline = text.lastIndexOf('\n', end-1);
                    if (newline > 0) end = newline+1;
                    if (Character.isHighSurrogate(text.charAt(end-1))) end--;
                }
                String part = text.substring(0,end);
                JSONObject body = switch (platform) {
                    case "feishu", "lark" -> new JSONObject().put("msg_type","text")
                            .put("content",new JSONObject().put("text",part));
                    case "wecom", "dingtalk" -> new JSONObject().put("msgtype","text")
                            .put("text",new JSONObject().put("content",part));
                    case "discord" -> new JSONObject().put("content",part)
                            .put("allowed_mentions",new JSONObject().put("parse",new JSONArray()));
                    default -> new JSONObject().put("text",part);
                };
                String reply = network.request(hook, body.toString(), null).trim();
                if (reply.startsWith("{")) {
                    JSONObject data = new JSONObject(reply);
                    if (data.optInt("errcode",0)!=0 || data.optInt("code",0)!=0 ||
                            data.optInt("StatusCode",0)!=0 || !data.optBoolean("ok",true)) break;
                }
                text = text.substring(end);
                sent++;
            }
        } catch (Exception ignored) { /* Never surface webhook URLs or server responses. */ }
        return text.isEmpty() ? "简报已推送" : "简报已保存，已发送 " + sent + " 段，推送未完成。";
    }

    private File file(String id) throws Notice {
        if (!id.matches("[0-9]{13}-(quick|ai)")) throw new Notice("请选择简报。");
        return new File(history, id);
    }

    private String read(String id) throws Exception {
        synchronized (ReaderFiles.class) {
            return new String(new AtomicFile(file(id)).readFully(), StandardCharsets.UTF_8);
        }
    }

    private String digestTitle(String id) throws Exception {
        try (FileInputStream input=new AtomicFile(file(id)).openRead()) {
            byte[] header=new byte[16];
            int count=input.read(header);
            String text=new String(header,0,Math.max(0,count),StandardCharsets.UTF_8);
            if (text.startsWith("# 晨报\n")) return "晨报";
            if (text.startsWith("# 晚报\n")) return "晚报";
            if (text.startsWith("# 本机简报\n")) return "本机简报";
        }
        return "每日简报";
    }

    private JSONArray list(String query) throws Exception {
        synchronized (ReaderFiles.class) {
            return historyEntries(query);
        }
    }

    private JSONArray historyEntries(String query) throws Exception {
        JSONArray entries = new JSONArray();
        String[] names = history.list((dir,name) -> name.matches("[0-9]{13}-(quick|ai)"));
        if (names == null) return entries;
        Arrays.sort(names, Comparator.reverseOrder());
        String needle = query.trim().toLowerCase(Locale.ROOT);
        for (String id : names) {
            Instant instant = Instant.ofEpochMilli(Long.parseLong(id.substring(0,13)));
            String localDate = instant.atZone(ZoneId.systemDefault()).toLocalDate().toString();
            boolean quick = id.endsWith("-quick");
            String title = quick ? "本地速览" : digestTitle(id);
            if (!localDate.contains(needle) && !title.contains(needle) && !read(id).toLowerCase(Locale.ROOT).contains(needle))
                continue;
            entries.put(new JSONObject().put("id",id).put("time",instant.toString()).put("title",title)
                    .put("kind",quick ? "quick" : "digest"));
        }
        return entries;
    }

    String archive(String id,String text) throws Exception {
        if (text.isEmpty() || text.length()>1_000_000) throw new Notice("请检查简报内容。");
        synchronized (ReaderFiles.class) {
            while (file(id).exists()) {
                if (text.equals(read(id))) return id;
                id=(Long.parseLong(id.substring(0,13))+1)+id.substring(13);
            }
            ReaderFiles.write(file(id),text.getBytes(StandardCharsets.UTF_8));
            return id;
        }
    }

    Object run(String action, JSONObject args) throws Exception {
        return switch(action) {
            case "state" -> {
                ReaderJobs.schedule(context,settings());
                yield state();
            }
            case "save" -> save(args);
            case "usage" -> UsageMeter.read(prefs);
            case "forget" -> forget(args.getString("field"));
            case "removeEntry" -> {
                synchronized (ReaderFiles.class) {
                    File entry=file(args.getString("id"));
                    new AtomicFile(entry).delete();
                    if (entry.exists()) throw new Notice("未能移除这篇简报。");
                }
                yield list("");
            }
            case "history" -> list(args.optString("query"));
            case "read" -> read(args.getString("id"));
            case "saveBrief" -> {
                String text=args.getString("markdown");
                if (!text.startsWith("# 本机简报\n")) throw new Notice("简报格式错误。");
                // The digest suffix is shared by daily editions, imports and model summaries.
                String saved=archive(System.currentTimeMillis()+"-ai",text);
                yield new JSONObject().put("id",saved).put("history",list(""));
            }
            case "archive" -> {
                String id = System.currentTimeMillis() + (args.optBoolean("ai") ? "-ai" : "-quick");
                archive(id,args.getString("markdown"));
                yield list("");
            }
            default -> throw new Notice("操作不可用。");
        };
    }
}
