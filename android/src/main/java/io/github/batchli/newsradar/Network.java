// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import javax.net.ssl.HttpsURLConnection;

final class Network {
    private final Set<HttpsURLConnection> active = ConcurrentHashMap.newKeySet();

    static URL secure(String value) throws IOException {
        URL url = new URL(value);
        if (!"https".equals(url.getProtocol()) || url.getHost().isEmpty() || url.getUserInfo() != null
                || url.getRef() != null || value.contains("\\") || value.matches(".*\\s+.*"))
            throw new IOException("Invalid endpoint");
        return url;
    }

    void cancel() {
        for (HttpsURLConnection connection : active) connection.disconnect();
    }

    String get(String url) throws IOException {
        try { return request(url, null, null); }
        catch (ReaderStore.Notice e) { throw new IOException(); }
    }

    String request(String url, String json, String key) throws IOException, ReaderStore.Notice {
        return request(url,json,key,false,null);
    }

    String chart(String url, String referer) throws IOException, ReaderStore.Notice {
        return request(url,null,null,true,referer);
    }

    private String request(String url, String json, String key, boolean chart, String referer)
            throws IOException, ReaderStore.Notice {
        HttpsURLConnection conn = (HttpsURLConnection) secure(url).openConnection();
        active.add(conn);
        try {
            conn.setConnectTimeout(chart ? 4500 : 10000);
            conn.setReadTimeout(chart ? 5500 : json == null ? 16000 : 90000);
            conn.setUseCaches(false);
            conn.setInstanceFollowRedirects(false);
            conn.setRequestProperty("User-Agent", "NewsRadar/" + BuildConfig.VERSION_NAME + " (Android)");
            if (chart) {
                conn.setRequestProperty("Accept","application/json");
                conn.setRequestProperty("Cache-Control","no-cache");
                conn.setRequestProperty("User-Agent","Mozilla/5.0 (compatible; NewsRadar/"+BuildConfig.VERSION_NAME+")");
                if (referer!=null) conn.setRequestProperty("Referer",referer);
            }
            if (key != null) conn.setRequestProperty("Authorization", "Bearer " + key);
            if (json != null) {
                conn.setRequestMethod("POST");
                conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                conn.setDoOutput(true);
                byte[] body = json.getBytes(StandardCharsets.UTF_8);
                conn.setFixedLengthStreamingMode(body.length);
                try (var output = conn.getOutputStream()) { output.write(body); }
            }
            int status = conn.getResponseCode();
            if (status < 200 || status >= 300)
                throw new ReaderStore.Notice("服务请求失败（HTTP " + status + "）");
            try (InputStream input = conn.getInputStream(); ByteArrayOutputStream buffer = new ByteArrayOutputStream()) {
                byte[] window = new byte[8192];
                int count;
                while ((count = input.read(window)) != -1) {
                    if (buffer.size() + count > 4_194_304) throw new IOException("Response too large");
                    buffer.write(window, 0, count);
                }
                return buffer.toString("UTF-8");
            }
        } finally {
            active.remove(conn);
            conn.disconnect();
        }
    }
}
