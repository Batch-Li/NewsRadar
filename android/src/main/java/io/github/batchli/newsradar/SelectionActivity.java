// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Set;

/** A read-only, transient lookup over the calling app's selected plain text. */
public final class SelectionActivity extends Activity {
    private static final String ORIGIN="https://selection.invalid/";
    private static final String[] PUBLIC_FIELDS={"id","platform","url","public","firstSeen",
            "title","translated","excerpt","rank","updatedAt","status","history"};
    private static final String POLICY="default-src 'none'; script-src 'self'; style-src 'self'; "
            +"base-uri 'none'; form-action 'none'; frame-ancestors 'none'";
    private WebView browser;
    private volatile String selection="";
    private boolean resumed;
    private Lookup pending;
    private JSONArray reports;
    private String reportSite;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        setResult(RESULT_CANCELED);
        if (Build.VERSION.SDK_INT>=33) setRecentsScreenshotEnabled(false);
        Intent request=getIntent();
        setIntent(new Intent(this,SelectionActivity.class));
        // Neither editable text nor a recreated task is a reason to write back to the caller.
        if (state!=null || !Intent.ACTION_PROCESS_TEXT.equals(request.getAction())
                || !"text/plain".equalsIgnoreCase(request.getType())
                || (request.getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY)!=0) {
            finish();
            return;
        }
        try {
            CharSequence chosen=request.getCharSequenceExtra(Intent.EXTRA_PROCESS_TEXT);
            if (chosen!=null&&chosen.length()>8000)
                throw new ReaderStore.Notice("请选择 8000 字以内的新闻文字");
            SharedNews input=new SharedNews();
            input.offer(chosen);
            selection=input.take().optString("text");
            if (selection.codePoints().anyMatch(c -> c>=0xd800&&c<=0xdfff ||
                    Character.isISOControl(c)&&c!='\r'&&c!='\n'&&c!='\t') ||
                    selection.codePoints().allMatch(c -> Character.isWhitespace(c)||
                            Character.isSpaceChar(c)||Character.getType(c)==Character.FORMAT))
                throw new ReaderStore.Notice("请选择有效的新闻文字");
        } catch (ReaderStore.Notice e) {
            Toast.makeText(this,e.getMessage(),Toast.LENGTH_SHORT).show();
            finish();
            return;
        } catch (RuntimeException malformed) {
            finish();
            return;
        }

        FrameLayout frame=new FrameLayout(this);
        frame.setBackgroundColor(Color.TRANSPARENT);
        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        if (Build.VERSION.SDK_INT>=35) {
            frame.setOnApplyWindowInsetsListener((v,w)->{
                var bars=w.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(bars.left,bars.top,bars.right,bars.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        browser=new WebView(this);
        browser.setBackgroundColor(Color.TRANSPARENT);
        browser.setSaveEnabled(false);
        browser.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        browser.setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        WebSettings settings=browser.getSettings();
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setBlockNetworkLoads(true);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        settings.setDomStorageEnabled(false);
        settings.setGeolocationEnabled(false);
        settings.setJavaScriptEnabled(true);
        browser.setWebViewClient(new LocalPage());
        browser.addJavascriptInterface(new Bridge(),"SelectionReader");
        frame.addView(browser,new FrameLayout.LayoutParams(-1,-1));
        setContentView(frame);
        browser.loadUrl(ORIGIN+"selection.html");
    }

    private final class LocalPage extends WebViewClient {
        @Override public void onPageFinished(WebView view, String url) {
            if (!(ORIGIN+"selection.html").equals(url)||view!=browser||isFinishing()||isDestroyed()) return;
            // Mark the local lookup ready only after WebView has committed its
            // DOM. Android records the startup interval without the selection.
            view.postVisualStateCallback(1, new WebView.VisualStateCallback() {
                @Override public void onComplete(long id) {
                    if (view==browser&&!isFinishing()&&!isDestroyed()) reportFullyDrawn();
                }
            });
        }
        @Override public boolean shouldOverrideUrlLoading(WebView view,WebResourceRequest request) {
            return true;
        }
        @Override public WebResourceResponse shouldInterceptRequest(WebView view,WebResourceRequest request) {
            String url=request.getUrl().toString();
            if (!url.startsWith(ORIGIN)||!"GET".equals(request.getMethod())) return blocked();
            String name=url.substring(ORIGIN.length());
            if (request.isForMainFrame()!=name.equals("selection.html")) return blocked();
            String type=switch (name) {
                case "selection.html" -> "text/html";
                case "selection.css" -> "text/css";
                case "selection.js","signal-model.js","signal-facts.js", "signal-event.js", "signal-links.js","radar.js","context.js",
                     "prior-evidence.js","brief.js","library.js" -> "application/javascript";
                default -> null;
            };
            if (type==null) return blocked();
            try {
                HashMap<String,String> headers=new HashMap<>();
                headers.put("Cache-Control","no-store");
                headers.put("Content-Security-Policy",POLICY);
                return new WebResourceResponse(type,"utf-8",200,"OK",headers,getAssets().open(name));
            } catch (IOException missing) {
                return blocked();
            }
        }
        private WebResourceResponse blocked() {
            return new WebResourceResponse("text/plain","utf-8",403,"Forbidden",null,
                    new ByteArrayInputStream(new byte[0]));
        }
    }

    // Snapshot only configured public charts. The reader applies its existing text filters
    // to both this projection and the tracked stories, including historical versions.
    private String publicLibrary(ReaderFiles files) throws Exception {
        JSONObject data=files.load();
        if (data.length()>0) ReaderFiles.library(data);
        JSONObject config=new JSONObject(getSharedPreferences("reader",MODE_PRIVATE)
                .getString("configuration","{}"));
        JSONArray allowed=LocalEdition.sources(config);
        Set<String> sources=new HashSet<>();
        for (int i=0;i<allowed.length();i++) sources.add(allowed.getString(i));
        JSONArray global=config.optJSONArray("publicFeeds");
        if (global==null) {
            if (!config.optString("xUsers").isEmpty()||!config.optString("xKeywords").isEmpty())
                sources.remove("twitter");
            if (!config.optString("redditUsers").isEmpty()) sources.remove("reddit");
        } else {
            Set<String> selected=new HashSet<>();
            for (int i=0;i<global.length();i++) selected.add(global.getString(i));
            if (!selected.contains("hackernews")) sources.remove("hackernews");
        }
        JSONArray ids=new JSONArray();
        for (int i=0;i<allowed.length();i++)
            if (sources.contains(allowed.getString(i))) ids.put(allowed.getString(i));
        JSONArray items=data.optJSONArray("items"),records=new JSONArray();
        for (int i=0;items!=null&&i<items.length();i++) {
            JSONObject item=items.getJSONObject(i);
            if (item.optBoolean("public")&&sources.contains(item.getString("platform")))
                records.put(new JSONObject(item,PUBLIC_FIELDS));
        }
        JSONArray rules=data.optJSONArray("rules");
        JSONObject prefs=new JSONObject().put("sources",ids).put("publicFeeds",ids);
        return new JSONObject().put("records",records).put("rules",rules==null?new JSONArray():rules)
                .put("prefs",prefs).toString();
    }

    private boolean active() {
        return resumed&&!isFinishing()&&!isDestroyed()&&!selection.isEmpty();
    }

    private void deliver(JSONObject result) {
        if (browser==null||isFinishing()||isDestroyed()) return;
        reports=result.optJSONArray("items");
        reportSite=result.optString("site");
        browser.evaluateJavascript("window.onLookup(JSON.parse("+JSONObject.quote(result.toString())+"))",null);
    }

    // One prompt and at most one worker per request. Only the positive button starts I/O.
    private final class Lookup {
        final String site,word;
        final AlertDialog prompt;
        final Network net=new Network();
        final PlatformSearch search=new PlatformSearch(SelectionActivity.this);
        Thread worker;

        Lookup(String site,String word) {
            this.site=site;
            this.word=word;
            prompt=new AlertDialog.Builder(SelectionActivity.this,android.R.style.Theme_Material_Light_Dialog_Alert)
                    .setTitle("发往"+SelectionSearch.label(site)+"的检索词").setMessage(word)
                    .setNegativeButton("取消",(d,i)->cancel()).setOnCancelListener(d->cancel())
                    .setPositiveButton("检索一次",(d,i)->start()).create();
        }

        void start() {
            if (pending!=this||worker!=null) return;
            if (!active()||!prompt.isShowing()||!prompt.getWindow().getDecorView().hasWindowFocus()) {
                cancel();
                return;
            }
            worker=new Thread(()->{
                if (Thread.currentThread().isInterrupted()) return;
                JSONObject result=SelectionSearch.query(net,search,site,word);
                runOnUiThread(()->complete(result));
            },"selection-search");
            worker.start();
        }

        void complete(JSONObject result) {
            if (pending!=this) return;
            pending=null;
            if (prompt.isShowing()) prompt.dismiss();
            deliver(result);
        }

        void cancel() {
            if (pending!=this) return;
            if (worker!=null) {
                worker.interrupt();
                search.close();
                net.cancel();
            }
            complete(SelectionSearch.response(site,word,"cancelled",null));
        }
    }

    public final class Bridge {
        // These two reads run on the WebView bridge thread. No ReaderStore or secret is needed.
        private final ReaderFiles files=new ReaderFiles(getApplicationContext(),null);
        private String snapshot;
        @JavascriptInterface public String text() { return selection; }
        @JavascriptInterface public synchronized String library() {
            if (selection.isEmpty()) return "";
            if (snapshot==null) {
                try { snapshot=publicLibrary(files); }
                catch (Exception unavailable) { snapshot=""; }
            }
            return snapshot;
        }
        @JavascriptInterface public String tracking() {
            if (library().isEmpty()) return "";
            try { return files.loadTracking(); }
            catch (Exception unavailable) { return ""; }
        }
        @JavascriptInterface public void ask(String site,String keyword) { runOnUiThread(()->{
            if (pending!=null) return;
            reports=null;
            if (SelectionSearch.label(site).isEmpty()||!SelectionSearch.valid(keyword)) {
                deliver(SelectionSearch.response("","","failed",null));
                return;
            }
            if (!active()||!hasWindowFocus()) {
                deliver(SelectionSearch.response(site,keyword,"cancelled",null));
                return;
            }
            pending=new Lookup(site,keyword);
            try { pending.prompt.show(); }
            catch (WindowManager.BadTokenException unavailable) { pending.cancel(); }
        }); }
        @JavascriptInterface public void openReport(int index) { runOnUiThread(()->{
            if (!active()||!hasWindowFocus()||reports==null||index<0||index>=reports.length()) return;
            String url=reports.optJSONObject(index).optString("url");
            if (!SelectionSearch.article(reportSite,url)) return;
            try {
                startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(url)).addCategory(Intent.CATEGORY_BROWSABLE));
            } catch (ActivityNotFoundException|SecurityException unavailable) {
                Toast.makeText(SelectionActivity.this,"无法打开原文",Toast.LENGTH_SHORT).show();
            }
        }); }
        @JavascriptInterface public void close() { runOnUiThread(()->finish()); }
        @JavascriptInterface public void collect() { runOnUiThread(()->{
            if (isFinishing()||isDestroyed()||!hasWindowFocus()||selection.isEmpty()) return;
            // No text, target, URI or flags are accepted from the page or copied from the caller.
            Intent review=new Intent(SelectionActivity.this,MainActivity.class)
                    .setAction(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT,selection)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP|Intent.FLAG_ACTIVITY_SINGLE_TOP);
            selection="";
            startActivity(review);
            finish();
        }); }
    }

    @Override protected void onPause() {
        resumed=false;
        if (pending!=null) pending.cancel();
        // Older Android versions do not offer per-activity task-preview controls.
        if (browser!=null && Build.VERSION.SDK_INT<33) browser.setVisibility(View.INVISIBLE);
        super.onPause();
    }

    @Override protected void onResume() {
        super.onResume();
        resumed=true;
        if (browser!=null && Build.VERSION.SDK_INT<33) browser.setVisibility(View.VISIBLE);
    }

    @Override protected void onDestroy() {
        selection="";
        if (pending!=null) pending.cancel();
        reports=null;
        if (browser!=null) {
            browser.removeJavascriptInterface("SelectionReader");
            browser.stopLoading();
            if (browser.getParent() instanceof FrameLayout frame) frame.removeView(browser);
            browser.destroy();
            browser=null;
        }
        super.onDestroy();
    }
}
