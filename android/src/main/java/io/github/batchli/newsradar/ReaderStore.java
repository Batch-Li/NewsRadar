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
import java.io.FileOutputStream;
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
    private final File history;
    private static final String ALIAS = "NewsRadar.secrets.v1";

    ReaderStore(Context context) {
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

    private JSONObject settings() throws Exception {
        return new JSONObject(prefs.getString("configuration", "{}"));
    }

    private JSONObject state() throws Exception {
        JSONObject settings = settings();
        JSONObject stored = new JSONObject();
        for (String type : new String[]{"key", "hook"}) stored.put(type, prefs.contains(scope(settings, type)));
        return new JSONObject().put("version",BuildConfig.VERSION_NAME)
                .put("prefs", settings).put("stored", stored).put("history", list(""));
    }

    private String endpoint(JSONObject settings) throws Exception {
        String base = settings.getString("endpoint").trim().replaceFirst("/+$", "").replaceFirst("/chat/completions$", "");
        if (Network.secure(base).getQuery() != null) throw new Notice("请检查 Base URL。");
        settings.put("endpoint", base);
        return base + "/chat/completions";
    }

    private JSONObject save(JSONObject args) throws Exception {
        JSONObject settings = args.getJSONObject("prefs");
        endpoint(settings);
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
        if (!edit.putString("configuration", settings.toString()).commit()) throw new Notice("保存设置失败。");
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
        String response = network.request(url, request.toString(), token);
        return new JSONObject(response).getJSONArray("choices").getJSONObject(0).getJSONObject("message").getString("content");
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
        return new String(new AtomicFile(file(id)).readFully(), StandardCharsets.UTF_8);
    }

    private JSONArray list(String query) throws Exception {
        JSONArray entries = new JSONArray();
        String[] names = history.list((dir,name) -> name.matches("[0-9]{13}-(quick|ai)"));
        if (names == null) return entries;
        Arrays.sort(names, Comparator.reverseOrder());
        String needle = query.trim().toLowerCase(Locale.ROOT);
        for (String id : names) {
            Instant instant = Instant.ofEpochMilli(Long.parseLong(id.substring(0,13)));
            String localDate = instant.atZone(ZoneId.systemDefault()).toLocalDate().toString();
            boolean quick = id.endsWith("-quick");
            String title = quick ? "本地速览" : "每日简报";
            if (!localDate.contains(needle) && !title.contains(needle) && !read(id).toLowerCase(Locale.ROOT).contains(needle))
                continue;
            entries.put(new JSONObject().put("id",id).put("time",instant.toString()).put("title",title)
                    .put("kind",quick ? "quick" : "digest"));
        }
        return entries;
    }

    Object run(String action, JSONObject args) throws Exception {
        return switch(action) {
            case "state" -> state();
            case "save" -> save(args);
            case "history" -> list(args.optString("query"));
            case "read" -> read(args.getString("id"));
            case "archive" -> {
                String text = args.getString("markdown");
                if (text.isEmpty() || text.length()>1_000_000) throw new Notice("请检查简报内容。");
                String id = System.currentTimeMillis() + (args.optBoolean("ai") ? "-ai" : "-quick");
                AtomicFile dest = new AtomicFile(file(id));
                FileOutputStream out = dest.startWrite();
                try {
                    out.write(text.getBytes(StandardCharsets.UTF_8));
                    dest.finishWrite(out);
                } catch (Exception e) {
                    dest.failWrite(out);
                    throw e;
                }
                yield list("");
            }
            default -> throw new Notice("操作不可用。");
        };
    }
}
