// Copyright © 2026 Batch-Li
package io.github.batchli.newsradar;

import android.app.Activity;
import android.app.Dialog;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.TimeUnit;

import org.json.JSONArray;
import org.json.JSONObject;
import org.jsoup.Jsoup;
import org.jsoup.nodes.Element;

/** A platform document never runs in the reader WebView and has no native JS interface. */
final class PlatformSearch {
    private final Activity activity;
    private final Handler main=new Handler(Looper.getMainLooper());
    private final Set<Page> pages=new HashSet<>();
    private volatile boolean cancelled;

    PlatformSearch(Activity activity) { this.activity=activity; }

    static String address(String site,String word) throws Exception {
        if (word.trim().isEmpty() || word.length()>64) throw new IllegalArgumentException();
        String q=URLEncoder.encode(word,"UTF-8").replace("+","%20");
        return switch(site) {
            case "weibo" -> "https://s.weibo.com/weibo?q="+q;
            case "zhihu" -> "https://www.zhihu.com/search?type=content&q="+q;
            case "bilibili" -> "https://search.bilibili.com/all?keyword="+q;
            case "douyin" -> "https://www.douyin.com/search/"+q+"?type=video";
            case "baidu" -> "https://www.baidu.com/s?tn=news&word="+q;
            case "toutiao" -> "https://so.toutiao.com/search?keyword="+q+"&pd=information&dvpf=pc";
            default -> throw new IllegalArgumentException();
        };
    }

    static JSONArray videos(String html) throws Exception {
        JSONArray rows=new JSONArray();
        Set<String> seen=new HashSet<>();
        for (Element a:Jsoup.parse(html,"https://search.bilibili.com/").select("a[href*=/video/BV]")) {
            String url=a.absUrl("href").split("[?#]",2)[0].replaceFirst("/$","");
            if (!url.matches("https://(?:www\\.)?bilibili\\.com/video/BV[0-9a-zA-Z]+")) continue;
            Element title=a.selectFirst("h3");
            if (title==null) title=a.closest("h3");
            if (title==null || title.text().isEmpty() || !seen.add(url)) continue;
            rows.put(new JSONObject().put("title",title.text()).put("url",url));
            if (rows.length()>=10) break;
        }
        return rows;
    }

    JSONObject query(Network network,String site,String word,boolean interactive) throws Exception {
        String url=address(site,word);
        if ("bilibili".equals(site)&&!interactive) {
            try {
                JSONArray rows=videos(network.chart(url,"https://search.bilibili.com/"));
                if (rows.length()>0) return new JSONObject().put("status","ok").put("items",rows).put("query",word);
            } catch (Exception ignored) { /* Try the rendered search page. */ }
        }
        String script;
        try (InputStream in=activity.getAssets().open("search-page.js");
             ByteArrayOutputStream out=new ByteArrayOutputStream()) {
            byte[] buffer=new byte[4096];
            int count;
            while ((count=in.read(buffer))!=-1) out.write(buffer,0,count);
            script=new String(out.toByteArray(),StandardCharsets.UTF_8)+"("+JSONObject.quote(site)+")";
        }
        Page page=new Page(site,url,script,interactive);
        main.post(page::start);
        try {
            return page.done.get(interactive?300:16,TimeUnit.SECONDS);
        } catch (java.util.concurrent.TimeoutException expired) {
            return new JSONObject().put("status","timeout");
        } finally {
            main.post(page::close);
        }
    }

    void close() {
        cancelled=true;
        for (Page page:new HashSet<>(pages)) page.close();
    }

    private final class Page {
        final String domain,url,script;
        final boolean interactive;
        final CompletableFuture<JSONObject> done=new CompletableFuture<>();
        WebView view;
        Dialog dialog;
        TextView host;
        boolean closed;

        Page(String site,String url,String script,boolean interactive) {
            this.domain=site+".com";
            this.url=url;
            this.script=script;
            this.interactive=interactive;
        }

        void finish(String status) {
            try { done.complete(new JSONObject().put("status",status)); }
            catch (Exception e) { done.completeExceptionally(e); }
        }

        boolean allowed(Uri uri) {
            String h=uri.getHost();
            return "https".equals(uri.getScheme())&&h!=null&&uri.getUserInfo()==null&&uri.getPort()==-1
                    &&(h.equals(domain)||h.endsWith("."+domain)
                    ||(domain.equals("weibo.com")&&(h.equals("login.sina.com.cn")||h.equals("passport.weibo.cn"))));
        }

        void start() {
            if (closed||cancelled||activity.isFinishing()||activity.isDestroyed()) { finish("cancelled");return; }
            pages.add(this);
            try {
                view=new WebView(activity);
                WebSettings s=view.getSettings();
                s.setAllowFileAccess(false);
                s.setAllowContentAccess(false);
                s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
                boolean temporary=activity instanceof SelectionActivity;
                s.setDomStorageEnabled(!temporary);
                if (temporary) s.setCacheMode(WebSettings.LOAD_NO_CACHE);
                s.setJavaScriptEnabled(true);
                s.setUseWideViewPort(true);
                s.setLoadWithOverviewMode(true);
                s.setBuiltInZoomControls(true);
                s.setDisplayZoomControls(false);
                // Request the same desktop layout in both the sign-in and result views.
                String agent=s.getUserAgentString();
                s.setUserAgentString(agent.replace("Mobile","").replace("Android","Linux"));
                view.setWebViewClient(new WebViewClient() {
                    @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest request) {
                        if (!request.isForMainFrame()) return !"https".equals(request.getUrl().getScheme());
                        if (allowed(request.getUrl())) return false;
                        if (!interactive) finish("restricted");
                        return true;
                    }
                    @Override public void onPageStarted(WebView v,String address,android.graphics.Bitmap icon) {
                        Uri uri=Uri.parse(address);
                        if (!allowed(uri)) { v.stopLoading();finish("restricted");return; }
                        if (host!=null) host.setText(uri.getHost());
                    }
                });
                if (interactive) show();
                else {
                    view.measure(android.view.View.MeasureSpec.makeMeasureSpec(1200,android.view.View.MeasureSpec.EXACTLY),
                            android.view.View.MeasureSpec.makeMeasureSpec(1600,android.view.View.MeasureSpec.EXACTLY));
                    view.layout(0,0,1200,1600);
                    main.postDelayed(this::read,550);
                }
                view.loadUrl(url);
            } catch (Exception e) { done.completeExceptionally(e); }
        }

        void show() {
            dialog=new Dialog(activity,android.R.style.Theme_Material_Light_NoActionBar);
            LinearLayout body=new LinearLayout(activity), bar=new LinearLayout(activity);
            body.setOrientation(LinearLayout.VERTICAL);
            host=new TextView(activity);
            host.setText(Uri.parse(url).getHost());
            host.setSingleLine(true);
            Button cancel=new Button(activity,null,android.R.attr.borderlessButtonStyle);
            Button retry=new Button(activity,null,android.R.attr.borderlessButtonStyle);
            cancel.setTextColor(0xff096cc9);
            retry.setTextColor(0xff096cc9);
            cancel.setText("取消");
            retry.setText("完成并检索");
            cancel.setOnClickListener(v->finish("cancelled"));
            retry.setOnClickListener(v->finish("retry"));
            bar.setGravity(android.view.Gravity.CENTER_VERTICAL);
            bar.addView(cancel);
            bar.addView(host,new LinearLayout.LayoutParams(0,-2,1));
            bar.addView(retry);
            body.addView(bar);
            body.addView(view,new LinearLayout.LayoutParams(-1,0,1));
            if (android.os.Build.VERSION.SDK_INT>=35) {
                body.setOnApplyWindowInsetsListener((v,w)->{
                    var i=w.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout()|WindowInsets.Type.ime());
                    v.setPadding(i.left,i.top,i.right,i.bottom);
                    return WindowInsets.CONSUMED;
                });
            }
            dialog.setContentView(body);
            dialog.setOnCancelListener(d->finish("cancelled"));
            dialog.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
            dialog.show();
        }

        void read() {
            if (closed||done.isDone()) return;
            if (view.getUrl()==null||!allowed(Uri.parse(view.getUrl()))) {
                main.postDelayed(this::read,450);
                return;
            }
            view.evaluateJavascript(script,value->{
                if (closed||done.isDone()) return;
                try {
                    if (value!=null&&value.startsWith("{")&&value.length()<64000) {
                        JSONObject data=new JSONObject(value);
                        if (!"wait".equals(data.optString("status"))) { done.complete(data);return; }
                    }
                } catch (Exception ignored) { /* Navigation in progress. */ }
                main.postDelayed(this::read,450);
            });
        }

        void close() {
            if (closed) return;
            closed=true;
            pages.remove(this);
            finish("cancelled");
            if (dialog!=null) dialog.dismiss();
            if (view!=null) {
                if (view.getParent() instanceof ViewGroup group) group.removeView(view);
                view.stopLoading();
                view.destroy();
            }
        }
    }
}
