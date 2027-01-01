// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ComponentName;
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
import java.util.Collections;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends Activity {
    private static final String ORIGIN = "https://reader.newsradar.invalid/";
    private final ExecutorService tasks = Executors.newSingleThreadExecutor();
    private final PlatformSearch platformSearch = new PlatformSearch(this);
    private final Network searchNetwork = new Network();
    private final ExecutorService searches = Executors.newFixedThreadPool(2);
    private final ExecutorService updates = Executors.newSingleThreadExecutor();
    private final ExecutorService translations = Executors.newSingleThreadExecutor();
    private final Network translationNetwork = new Network();
    private AppUpdater updater;
    private volatile String pendingVersion;
    private final Network network = new Network();
    private final SharedNews sharedNews = new SharedNews();
    private WebView browser;
    private ReaderStore store;
    private ReaderFiles files;
    private static final int EXPORT=202, IMPORT=203;
    private int documentRequest;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        Intent launch=getIntent();
        if (Intent.ACTION_SEND.equals(launch.getAction())) {
            // Keep external extras out of notification routing and activity recreation.
            setIntent(new Intent(this,MainActivity.class));
            if (state==null) receiveNews(launch);
        }
        store = new ReaderStore(this);
        files = new ReaderFiles(this,store);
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
                    if (name.equals("charts.json") ||
                            name.matches("charts/(weibo|zhihu|bilibili|douyin|baidu|toutiao)\\.json")) {
                        String json = new Network().get("https://batch-li.github.io/NewsRadar/" + name);
                        return new WebResourceResponse("application/json", "utf-8",
                                new ByteArrayInputStream(json.getBytes(StandardCharsets.UTF_8)));
                    }
                    String type = switch (name) {
                        case "index.html" -> "text/html";
                        case "public-chains.json" -> "application/json";
                        case "mobile.js", "charts.js", "context.js", "prior-evidence.js", "context-ui.js", "brief.js", "continuation.js", "phone.js", "translate.js", "changes.js",
                             "library.js", "reader.js", "signal-model.js", "signal-facts.js", "signal-event.js", "signal-links.js",
                             "radar.js", "radar-ui.js", "app.js" -> "application/javascript";
                        case "style.css", "phone.css", "reader.css", "radar.css" -> "text/css";
                        case "icon.svg", "landscape.svg" -> "image/svg+xml";
                        default -> name.matches("brands/[a-z_]+\\.png") ? "image/png" :
                                name.matches("brands/[a-z_]+\\.svg") ? "image/svg+xml" : null;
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
                getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("追闻", text));
            } else if (action.equals("share")) {
                Intent share = new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text);
                startActivity(Intent.createChooser(share, "追闻")
                        .putExtra(Intent.EXTRA_EXCLUDE_COMPONENTS,new ComponentName[]{getComponentName()}));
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

    private void reply(int id, JSONObject result) {
        String js = "window.readerReply(" + id + ",JSON.parse(" + JSONObject.quote(result.toString()) + "))";
        runOnUiThread(() -> {
            if (!isDestroyed()) browser.evaluateJavascript(js, null);
        });
    }

    private void chooseDocument(int id,boolean save) {
        if (documentRequest!=0) { reply(id,new JSONObject()); return; }
        Intent intent=new Intent(save?Intent.ACTION_CREATE_DOCUMENT:Intent.ACTION_OPEN_DOCUMENT)
                .setType("application/json").addCategory(Intent.CATEGORY_OPENABLE);
        if (save) intent.putExtra(Intent.EXTRA_TITLE,"NewsRadar-"+java.time.LocalDate.now()+".json");
        try {
            documentRequest=id;
            startActivityForResult(intent,save?EXPORT:IMPORT);
        } catch (android.content.ActivityNotFoundException e) {
            documentRequest=0;
            updater.toast("请安装系统文件选择器");
            reply(id,new JSONObject());
        }
    }

    private void requestNotifications(JSONObject prefs) {
        if (Build.VERSION.SDK_INT>=33 && (prefs.optBoolean("morning")||prefs.optBoolean("evening")||prefs.optBoolean("alerts"))
                && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=android.content.pm.PackageManager.PERMISSION_GRANTED)
            runOnUiThread(()->requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},204));
    }

    private static String requestedDigest(Intent intent) {
        if (!intent.getBooleanExtra("openDigest",false)) return null;
        // Notifications from previous versions did not carry an archive ID.
        if (!intent.hasExtra("digestId")) return "";
        String id=intent.getStringExtra("digestId");
        return id!=null&&id.matches("[0-9]{13}-ai")?id:null;
    }

    public final class Bridge {
        @JavascriptInterface public String loadTracking() {
            if(tasks.isShutdown()) return null;
            try { return files.loadTracking(); }
            catch(Exception failure) { return null; }
        }
        @JavascriptInterface public boolean saveTracking(String payload) {
            if(tasks.isShutdown()) return false;
            try { files.saveTracking(payload); return true; }
            catch(Exception failure) { return false; }
        }
        @JavascriptInterface public void cancel() { network.cancel(); }

        @JavascriptInterface public void request(int id, String action, String payload) {
            if (tasks.isShutdown()) return;
            if ("takeSharedNews".equals(action)) {
                // The local inbox must remain responsive during a network refresh.
                runOnUiThread(()->{
                    if (!isDestroyed()) reply(id,new JSONObject(Collections.singletonMap("value",sharedNews.take())));
                });
                return;
            }
            if ("readerExport".equals(action)||"readerImport".equals(action)) {
                runOnUiThread(()->chooseDocument(id,"readerExport".equals(action)));
                return;
            }
            boolean update="checkUpdate".equals(action) || "installUpdate".equals(action);
            boolean automatic="autoTranslate".equals(action);
            ("searchNews".equals(action)||"openSearch".equals(action)?searches:update?updates:automatic?translations:tasks).execute(() -> {
                JSONObject result = new JSONObject();
                try {
                    JSONObject args = new JSONObject(payload);
                    Object value = switch (action) {
                        case "searchNews","openSearch" -> {
                            String site=args.optString("site","cctv"),word=args.getString("keyword");
                            if ("cctv".equals(site)) yield NewsSearch.query(searchNetwork,word);
                            yield platformSearch.query(searchNetwork,site,word,"openSearch".equals(action));
                        }
                        case "readerLoad" -> files.load();
                        case "readerSave" -> { files.save(args); yield true; }
                        case "deliver" -> {
                            String text=args.getString("text").trim();
                            if (text.isEmpty() || text.length()>100000) throw new ReaderStore.Notice("请检查推送正文");
                            yield store.deliver(network,text);
                        }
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
                            Object saved=store.run(action,args);
                            requestNotifications(args.getJSONObject("prefs"));
                            yield saved;
                        }
                        case "feed" -> network.get(args.getString("url"));
                        case "state" -> {
                            JSONObject state=(JSONObject)store.run(action,args);
                            state.put("analysis",AnalysisService.status());
                            Intent launch=getIntent();
                            String digestId=requestedDigest(launch);
                            state.put("openFollows",launch.getBooleanExtra("openFollows",false));
                            state.put("openDigest",digestId!=null);
                            if (digestId!=null) state.put("digestId",digestId);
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
                reply(id,result);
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
        if (request==EXPORT || request==IMPORT) {
            int id=documentRequest;
            documentRequest=0;
            if (id==0) return;
            Uri uri=data==null?null:data.getData();
            if (result!=RESULT_OK || uri==null || !"content".equals(uri.getScheme())) { reply(id,new JSONObject()); return; }
            tasks.execute(()->{
                JSONObject response=new JSONObject();
                try {
                    if (request==EXPORT) files.writeBackup(uri);
                    else {
                        if (AnalysisService.running()) throw new ReaderStore.Notice("请等分析结束后恢复备份");
                        files.restore(uri);
                    }
                    response.put("value",true);
                } catch(Exception e) {
                    try { response.put("error",e instanceof ReaderStore.Notice?e.getMessage():"请检查备份文件和访问权限"); }
                    catch(Exception ignored) {}
                }
                reply(id,response);
            });
            return;
        }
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

    private boolean receiveNews(Intent intent) {
        if (!"text/plain".equalsIgnoreCase(intent.getType())
                || (intent.getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY)!=0) return false;
        try {
            // Never resolve shared URIs, streams, rich content or additional intents.
            sharedNews.offer(intent.getCharSequenceExtra(Intent.EXTRA_TEXT));
            return true;
        } catch (ReaderStore.Notice e) {
            android.widget.Toast.makeText(this,e.getMessage(),android.widget.Toast.LENGTH_SHORT).show();
        } catch (RuntimeException malformed) {
            android.widget.Toast.makeText(this,"请重新分享纯文本",android.widget.Toast.LENGTH_SHORT).show();
        }
        return false;
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (Intent.ACTION_SEND.equals(intent.getAction())) {
            if (receiveNews(intent)) browser.evaluateJavascript("window.onSharedNews?.()",null);
            return;
        }
        String digestId=requestedDigest(intent);
        if (digestId!=null) {
            // A second tap may arrive before the WebView has registered its callbacks.
            setIntent(intent);
            browser.evaluateJavascript("window.openLatestDigest?.("+JSONObject.quote(digestId)+")",null);
        } else if (intent.getBooleanExtra("openFollows",false)) {
            setIntent(intent);
            browser.evaluateJavascript("window.openFollows && window.openFollows()",null);
        }
    }

    @Override public void onBackPressed() {
        browser.evaluateJavascript("window.mobileBack && window.mobileBack()", handled -> {
            if (!"true".equals(handled)) finish();
        });
    }

    @Override protected void onDestroy() {
        platformSearch.close();
        searches.shutdownNow();
        searchNetwork.cancel();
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
