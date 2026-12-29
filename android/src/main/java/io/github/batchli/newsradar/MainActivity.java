// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;

import org.json.JSONObject;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends Activity {
    private static final String ORIGIN = "https://reader.newsradar.invalid/";
    private final ExecutorService tasks = Executors.newSingleThreadExecutor();
    private final ExecutorService updates = Executors.newSingleThreadExecutor();
    private final ExecutorService translations = Executors.newSingleThreadExecutor();
    private final Network translationNetwork = new Network();
    private AppUpdater updater;
    private volatile String pendingVersion;
    private final Network network = new Network();
    private WebView browser;
    private ReaderStore store;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        store = new ReaderStore(this);
        updater = new AppUpdater(this);
        if (state!=null) pendingVersion=state.getString("updateVersion");
        browser = new WebView(this);
        FrameLayout frame = new FrameLayout(this);
        frame.setBackgroundColor(Color.WHITE);
        frame.addView(browser, new FrameLayout.LayoutParams(-1, -1));
        browser.setBackgroundColor(Color.WHITE);
        browser.setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        if (Build.VERSION.SDK_INT >= 35) {
            frame.setOnApplyWindowInsetsListener((v, w) -> {
                var i = w.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(i.left, i.top, i.right, i.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        WebSettings settings = browser.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        browser.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest request) {
                return true;
            }

            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest request) {
                String url = request.getUrl().toString();
                if (!url.startsWith(ORIGIN)) return blocked();
                String name = url.substring(ORIGIN.length());
                try {
                    if (name.equals("charts.json")) {
                        String json = new Network().get("https://batch-li.github.io/NewsRadar/charts.json");
                        return new WebResourceResponse("application/json", "utf-8",
                                new ByteArrayInputStream(json.getBytes(StandardCharsets.UTF_8)));
                    }
                    String type = switch (name) {
                        case "index.html" -> "text/html";
                        case "mobile.js", "charts.js", "phone.js", "translate.js", "changes.js", "app.js" -> "application/javascript";
                        case "style.css", "phone.css" -> "text/css";
                        case "icon.svg", "landscape.svg" -> "image/svg+xml";
                        default -> null;
                    };
                    if (type != null) return new WebResourceResponse(type, "utf-8", getAssets().open(name));
                } catch (IOException ignored) {}
                return blocked();
            }
        });
        browser.addJavascriptInterface(new Bridge(), "Reader");
        setContentView(frame);
        browser.loadUrl(ORIGIN + "index.html");
    }

    private static WebResourceResponse blocked() {
        return new WebResourceResponse("text/plain", "utf-8", 503, "Unavailable", null,
                new ByteArrayInputStream(new byte[0]));
    }

    private void external(String action, JSONObject input) {
        try {
            String text = input.optString("text");
            if (action.equals("copy")) {
                getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("NewsRadar", text));
            } else if (action.equals("share")) {
                Intent share = new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text);
                startActivity(Intent.createChooser(share, "NewsRadar"));
            } else {
                Uri link = Uri.parse(input.optString("url"));
                if (("https".equals(link.getScheme()) || "http".equals(link.getScheme())) &&
                        link.getHost() != null && link.getUserInfo() == null)
                    startActivity(new Intent(Intent.ACTION_VIEW, link).addCategory(Intent.CATEGORY_BROWSABLE));
            }
        } catch (android.content.ActivityNotFoundException e) {
            android.widget.Toast.makeText(this, "请安装可打开此内容的应用", android.widget.Toast.LENGTH_SHORT).show();
        }
    }

    public final class Bridge {
        @JavascriptInterface public void cancel() { network.cancel(); }

        @JavascriptInterface public void request(int id, String action, String payload) {
            if (tasks.isShutdown()) return;
            boolean update="checkUpdate".equals(action) || "installUpdate".equals(action);
            boolean automatic="autoTranslate".equals(action);
            (update?updates:automatic?translations:tasks).execute(() -> {
                JSONObject result = new JSONObject();
                try {
                    JSONObject args = new JSONObject(payload);
                    Object value = switch (action) {
                        case "checkUpdate" -> updater.check(args.optBoolean("automatic"));
                        case "installUpdate" -> {
                            pendingVersion=args.getString("version");
                            updater.install(pendingVersion,false);
                            yield true;
                        }
                        case "open", "copy", "share" -> {
                            runOnUiThread(() -> external(action, args));
                            yield true;
                        }
                        case "model" -> store.model(network, args.put("test",true));
                        case "translate", "autoTranslate" -> {
                            var items=args.getJSONArray("items");
                            int length=0;
                            for (int i=0;i<items.length();i++) length+=items.getJSONObject(i).getString("text").length();
                            if (items.length()<1 || items.length()>30 || length>5000)
                                throw new ReaderStore.Notice("请缩小翻译范围。");
                            yield store.model(automatic?translationNetwork:network,args.put("test",false).put("automatic",automatic));
                        }
                        case "charts" -> PublicCharts.load(network, args.getJSONArray("sources"));
                        case "startAnalysis" -> AnalysisService.start(MainActivity.this, args);
                        case "analysis" -> AnalysisService.status();
                        case "stopAnalysis" -> AnalysisService.cancelJob(args.getLong("id"));
                        case "save" -> {
                            if (AnalysisService.running()) throw new ReaderStore.Notice("请等本次分析完成后保存设置。");
                            yield store.run(action,args);
                        }
                        case "feed" -> network.get(args.getString("url"));
                        case "state" -> {
                            JSONObject state=(JSONObject)store.run(action,args);
                            state.put("analysis",AnalysisService.status());
                            state.put("openDigest",getIntent().getBooleanExtra("openDigest",false));
                            yield state;
                        }
                        default -> store.run(action, args);
                    };
                    result.put("value", value);
                } catch (Exception e) {
                    String reason = e instanceof ReaderStore.Notice ? e.getMessage() :
                            update ? ("checkUpdate".equals(action)?"暂时无法检查更新":AppUpdater.failure(e)) :
                            (e instanceof IOException ? "连接失败，请检查网络和服务地址。" : "操作未完成，请检查设置。");
                    try { result.put("error", reason); } catch (Exception ignored) {}
                }
                String js = "window.readerReply(" + id + ",JSON.parse(" + JSONObject.quote(result.toString()) + "))";
                runOnUiThread(() -> {
                    if (!isDestroyed()) browser.evaluateJavascript(js, null);
                });
            });
        }
    }

    void updateProgress(String text) {
        browser.evaluateJavascript("window.readerUpdateProgress?.("+JSONObject.quote(text)+")",null);
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        state.putString("updateVersion",pendingVersion);
        super.onSaveInstanceState(state);
    }

    @Override protected void onActivityResult(int request,int result,Intent data) {
        super.onActivityResult(request,result,data);
        if (request!=AppUpdater.PERMISSION || pendingVersion==null) return;
        String version=pendingVersion;
        pendingVersion=null;
        if (!getPackageManager().canRequestPackageInstalls()) {
            updater.toast("尚未允许安装应用");
            return;
        }
        updateProgress("正在下载并校验…");
        updates.execute(()->{
            try { updater.install(version,true); }
            catch (Exception e) {
                String message=AppUpdater.failure(e);
                runOnUiThread(()->{
                    if (!isDestroyed()) browser.evaluateJavascript("window.readerUpdateFailure?.("+JSONObject.quote(message)+")",null);
                });
            }
            finally { runOnUiThread(()->{if (!isDestroyed()) updateProgress("");}); }
        });
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (intent.getBooleanExtra("openDigest",false))
            browser.evaluateJavascript("window.openLatestDigest && window.openLatestDigest()",null);
    }

    @Override public void onBackPressed() {
        browser.evaluateJavascript("window.mobileBack && window.mobileBack()", handled -> {
            if (!"true".equals(handled)) finish();
        });
    }

    @Override protected void onDestroy() {
        tasks.shutdownNow();
        translations.shutdownNow();
        translationNetwork.cancel();
        updates.shutdownNow();
        updater.close();
        network.cancel();
        browser.removeJavascriptInterface("Reader");
        browser.destroy();
        super.onDestroy();
    }
}
