// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import javax.net.ssl.HttpsURLConnection;

final class Network {
    private volatile HttpsURLConnection active;

    static URL secure(String value) throws IOException {
        URL url = new URL(value);
        if (!"https".equals(url.getProtocol()) || url.getHost().isEmpty() || url.getUserInfo() != null
                || url.getRef() != null || value.contains("\\") || value.matches(".*\\s+.*"))
            throw new IOException("Invalid endpoint");
        return url;
    }

    void cancel() {
        HttpsURLConnection connection = active;
        if (connection != null) connection.disconnect();
    }

    String get(String url) throws IOException {
        try { return request(url, null, null); }
        catch (ReaderStore.Notice e) { throw new IOException(); }
    }

    String request(String url, String json, String key) throws IOException, ReaderStore.Notice {
        HttpsURLConnection conn = (HttpsURLConnection) secure(url).openConnection();
        active = conn;
        try {
            conn.setConnectTimeout(10000);
            conn.setReadTimeout(json == null ? 16000 : 90000);
            conn.setUseCaches(false);
            conn.setInstanceFollowRedirects(false);
            conn.setRequestProperty("User-Agent", "NewsRadar/0.2.0 (Android)");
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
            active = null;
            conn.disconnect();
        }
    }
}
